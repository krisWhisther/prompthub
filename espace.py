"""PromptHub : l'espace personnel d'un membre.

Ce module regroupe tout ce qui est "mon espace" :
  - la page de profil façon Facebook (/mon-profil et ses onglets) ;
  - la page des notifications personnelles (/notifications) ;
  - les pages du menu latéral (/espace/<page>), dont beaucoup sont encore des pages d'attente ;
  - l'API qui alimente ces pages (/api/espace/...).

Il est autonome : il crée lui-même ses petites tables (voir creer_tables) et s'ajoute à
app.py avec deux lignes seulement (voir enregistrer_espace tout en bas). Il lit les
tables déjà existantes (utilisateurs, prompts, favoris, notes, commentaires, tags)
sans jamais les modifier.
"""

import json
import re
import sqlite3
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, session

# Même dossier que app.py : c'est là que vit la base prompthub.db.
DOSSIER = Path(__file__).resolve().parent
CHEMIN_BASE = DOSSIER / "prompthub.db"

espace = Blueprint("espace", __name__)


# ============================================================
# 1. Le menu latéral et les pages d'attente
# ============================================================
# Une seule liste décrit le menu : la bande (templates/_entete.html) la reçoit par
# injecter_menu() plus bas, et les pages /espace/<page> en sont déduites. Pour ajouter
# une ligne au menu : ajoute une entrée ici, c'est tout.

PAGES_ESPACE = {}


def _page(slug, titre, icone, resume, prevu=(), paragraphes=(), questions=(), connecte=True, bientot=True):
    """Déclare une page /espace/<slug> et renvoie la ligne de menu qui y mène."""
    PAGES_ESPACE[slug] = {
        "slug": slug,
        "titre": titre,
        "icone": icone,
        "resume": resume,
        "prevu": list(prevu),
        "paragraphes": list(paragraphes),
        "questions": [{"question": q, "reponse": r} for q, r in questions],
        "connecte": connecte,
        "bientot": bientot,
    }
    return {"titre": titre, "url": "/espace/" + slug, "icone": icone, "connecte": connecte, "bientot": bientot}


def _lien(titre, url, icone, connecte=False, protege=False):
    """Une ligne de menu qui mène vers une page qui existe déjà."""
    return {"titre": titre, "url": url, "icone": icone, "connecte": connecte, "protege": protege, "bientot": False}


def _groupe(identifiant, titre, icone, liens, ouvert=False):
    # Un groupe dont tous les liens sont réservés aux membres reste caché aux visiteurs.
    return {
        "id": identifiant,
        "titre": titre,
        "icone": icone,
        "liens": liens,
        "ouvert": ouvert,
        "connecte": all(lien["connecte"] for lien in liens),
    }


MENU_LATERAL = [
    _groupe("explorer", "Explorer", "boussole", [
        _lien("Accueil", "/", "maison"),
        _lien("Bibliothèque", "/bibliotheque", "livre", protege=True),
        _lien("Messagerie", "/messagerie", "message", connecte=True, protege=True),
        _lien("Comment ça marche", "/#comment-ca-marche", "info"),
    ], ouvert=True),
    _groupe("mon-espace", "Mon espace", "utilisateur", [
        _lien("Mon profil", "/mon-profil", "utilisateur", connecte=True),
        _lien("Tableau de bord", "/tableau-de-bord", "tableau", connecte=True),
        _lien("À propos de moi", "/mon-profil/a-propos", "document", connecte=True),
        _lien("Mes prompts", "/mon-profil/prompts", "livre", connecte=True),
        _lien("Mes favoris", "/mon-profil/favoris", "etoile", connecte=True),
        _lien("Mes vidéos", "/mon-profil/videos", "video", connecte=True),
        _lien("Mes amis", "/mon-profil/amis", "amis", connecte=True),
    ]),
    _groupe("communaute", "Communauté", "amis", [
        _lien("Notifications", "/notifications", "cloche", connecte=True),
        _page(
            "invitations", "Invitations d'amis", "invitation",
            "Envoie, accepte ou refuse des invitations d'amis.",
            [
                "Inviter un membre depuis son profil",
                "Accepter ou refuser les invitations reçues",
                "Voir le nombre de tes amis sur ton profil",
            ],
        ),
        _page(
            "groupes", "Groupes", "amis",
            "Retrouve les groupes de discussion auxquels tu participes.",
            [
                "La liste de tes groupes de messagerie",
                "Des groupes publics autour d'un thème (code, marketing, photo...)",
                "Inviter des amis dans un groupe",
            ],
        ),
        _page(
            "membres", "Annuaire des membres", "recherche",
            "Trouve un membre par son pseudo et découvre son profil.",
            [
                "Recherche par pseudo ou centre d'intérêt",
                "Bouton pour écrire ou inviter en un clic",
                "Les membres les plus actifs de la semaine",
            ],
        ),
    ]),
    _groupe("outils", "Outils IA", "etincelle", [
        _lien("Générateur de prompts", "/generateur", "etincelle", protege=True),
        _page(
            "idees", "Idées de prompts", "ampoule",
            "Un flux d'idées pour ne jamais manquer d'inspiration.",
            [
                "Une idée du moment par catégorie",
                "Les tendances de la communauté",
                "Transformer une idée en prompt en un clic",
            ],
        ),
    ]),
    _groupe("reglages", "Paramètres et confidentialité", "reglages", [
        _page(
            "parametres", "Paramètres du compte", "reglages",
            "Modifie ton pseudo, ton e-mail et tes préférences.",
            [
                "Changer de pseudo et d'adresse e-mail",
                "Choisir les notifications que tu veux recevoir",
                "Supprimer ton compte",
            ],
        ),
        _page(
            "confidentialite", "Confidentialité", "bouclier",
            "Choisis ce que les autres membres peuvent voir de toi.",
            [
                "Qui peut voir ton profil et tes vidéos",
                "Qui peut t'écrire ou t'inviter",
                "Télécharger ou effacer tes données",
            ],
        ),
        _page(
            "securite", "Sécurité du compte", "cadenas",
            "Protège ton compte.",
            [
                "Voir les connexions récentes",
                "Se déconnecter de tous les appareils",
            ],
            bientot=False,
        ),
        _page(
            "langue", "Langue", "globe",
            "PromptHub est en français pour l'instant.",
            [
                "D'autres langues pourront être proposées plus tard",
                "Le choix sera retenu sur ton compte",
            ],
            connecte=False,
        ),
    ]),
    _groupe("aide", "Aide et assistance", "aide", [
        _page(
            "aide", "Centre d'aide", "aide",
            "Les réponses aux questions les plus fréquentes.",
            questions=[
                (
                    "Comment publier un prompt ?",
                    "Ouvre la bibliothèque, remplis le formulaire de publication (titre, contenu, catégorie, tags) et valide. "
                    "Tu pourras le modifier ou le supprimer plus tard depuis « Mes prompts ».",
                ),
                (
                    "Comment mettre un prompt en favori ?",
                    "Clique sur le cœur d'un prompt dans la bibliothèque. Tu retrouves tous tes favoris dans l'onglet « Favoris » "
                    "de ton profil.",
                ),
                (
                    "Comment écrire à un membre ?",
                    "Utilise le bouton « Message » sous un prompt, ou ouvre la messagerie depuis l'icône de la bande.",
                ),
                (
                    "Je ne vois pas mes notifications.",
                    "Elles apparaissent dès qu'un membre commente, note ou met en favori l'un de tes prompts. "
                    "Ouvre l'icône en forme de cloche, puis « Tout marquer comme lu » pour les effacer.",
                ),
            ],
            connecte=False,
            bientot=False,
        ),
        _page(
            "statut", "Statut du compte", "verifie",
            "L'état de ton compte en un coup d'œil.",
            connecte=True,
            bientot=False,
        ),
        _page(
            "signaler", "Signaler un problème", "drapeau",
            "Un bug, un contenu abusif, une idée ? Dis-le-nous.",
            [
                "Un formulaire court avec capture d'écran facultative",
                "Le suivi de tes signalements",
            ],
            connecte=False,
        ),
        _page(
            "a-propos", "À propos de PromptHub", "info",
            "Une bibliothèque de prompts IA à copier, partager et noter.",
            paragraphes=[
                "PromptHub est né comme un exercice d'apprentissage (HTML, CSS, JavaScript, Python, SQL et Java) "
                "et grandit pas à pas en vrai projet : comptes, bibliothèque, favoris, notes, commentaires, messagerie en direct.",
                "Prochaines étapes : un profil complet, la génération intelligente de prompts à partir de mots-clés, "
                "puis la mise en ligne.",
            ],
            connecte=False,
            bientot=False,
        ),
        _lien("Règles et conditions", "/regles", "document"),
    ]),
]


# ============================================================
# 2. Base de données : les tables propres à l'espace
# ============================================================
def creer_tables():
    """Crée les tables de l'espace si elles n'existent pas encore (sans toucher aux autres)."""
    connexion = sqlite3.connect(CHEMIN_BASE)
    try:
        connexion.executescript(
            """
            -- Les informations du profil (section "À propos"), en un seul bloc JSON par membre :
            -- ajouter un champ plus tard ne demande aucune migration (voir CHAMPS_TEXTE).
            CREATE TABLE IF NOT EXISTS profils_espace (
                utilisateur_id INTEGER PRIMARY KEY REFERENCES utilisateurs(id),
                donnees        TEXT NOT NULL DEFAULT '{}',
                maj_le         TEXT
            );

            -- Les vidéos publiées par un membre pour illustrer l'efficacité d'un prompt.
            -- genre : youtube, vimeo ou fichier ; reference : l'identifiant de la vidéo
            -- (ou l'adresse du fichier).
            CREATE TABLE IF NOT EXISTS videos_espace (
                id             INTEGER PRIMARY KEY,
                utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
                titre          TEXT    NOT NULL,
                description    TEXT    NOT NULL DEFAULT '',
                url            TEXT    NOT NULL,
                genre          TEXT    NOT NULL,
                reference      TEXT    NOT NULL,
                prompt_id      INTEGER REFERENCES prompts(id),
                cree_le        TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            -- Le moment où le membre a ouvert ses notifications pour la dernière fois :
            -- tout ce qui est plus récent compte comme "non lu".
            CREATE TABLE IF NOT EXISTS notifications_lues (
                utilisateur_id INTEGER PRIMARY KEY REFERENCES utilisateurs(id),
                vu_le          TEXT NOT NULL
            );
            """
        )
        connexion.commit()
    finally:
        connexion.close()


def db():
    """Ouvre la base une seule fois par requête (comme get_db dans app.py)."""
    if "db_espace" not in g:
        g.db_espace = sqlite3.connect(CHEMIN_BASE)
        g.db_espace.row_factory = sqlite3.Row
    return g.db_espace


@espace.teardown_app_request
def fermer_db(erreur=None):
    connexion = g.pop("db_espace", None)
    if connexion is not None:
        connexion.close()


def maintenant():
    """L'heure UTC au même format que CURRENT_TIMESTAMP de SQLite."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# ============================================================
# 3. Accès : qui est connecté ?
# ============================================================
def membre_connecte():
    """La ligne du membre connecté, ou None."""
    if "utilisateur_id" not in session:
        return None
    return db().execute(
        "SELECT id, nom_utilisateur, nom, prenom, email, email_verifie, fournisseur, est_admin, cree_le "
        "FROM utilisateurs WHERE id = ?",
        (session["utilisateur_id"],),
    ).fetchone()


def page_reservee(vue):
    """Décorateur pour une page : sans compte, on renvoie vers la connexion."""

    @wraps(vue)
    def protegee(*args, **kwargs):
        if membre_connecte() is None:
            return redirect("/connexion")
        return vue(*args, **kwargs)

    return protegee


def api_reservee(vue):
    """Décorateur pour l'API : sans compte, réponse 401 comme le reste du site."""

    @wraps(vue)
    def protegee(*args, **kwargs):
        if membre_connecte() is None:
            return jsonify({"erreur": "Connecte-toi pour continuer."}), 401
        return vue(*args, **kwargs)

    return protegee


@espace.app_context_processor
def injecter_menu():
    """Rend le menu latéral disponible dans tous les gabarits (voir _entete.html)."""
    return {"menu_lateral": MENU_LATERAL}


# ============================================================
# 4. Les pages
# ============================================================
ONGLETS_PROFIL = ("tout", "a-propos", "prompts", "favoris", "videos", "amis")


@espace.get("/mon-profil")
@espace.get("/mon-profil/<onglet>")
@page_reservee
def page_mon_profil(onglet="tout"):
    if onglet not in ONGLETS_PROFIL:
        abort(404)
    membre = membre_connecte()
    return render_template(
        "profil_perso.html",
        pseudo=membre["nom_utilisateur"],
        est_admin=bool(membre["est_admin"]),
        onglet_initial=onglet,
    )


@espace.get("/notifications")
@page_reservee
def page_notifications():
    return render_template("notifications.html")


@espace.get("/espace")
def page_espace():
    return redirect("/mon-profil")


# Des pages de l'espace devenues de vraies pages ailleurs : les anciens liens continuent de marcher.
REDIRECTIONS_PAGES = {"conditions": "/regles/conditions"}


@espace.get("/espace/<slug>")
def page_menu(slug):
    if slug in REDIRECTIONS_PAGES:
        return redirect(REDIRECTIONS_PAGES[slug])
    page = PAGES_ESPACE.get(slug)
    if page is None:
        abort(404)
    if page["connecte"] and membre_connecte() is None:
        return redirect("/connexion")

    compte = None
    securite = None
    if slug == "securite":
        # Un compte créé avec un réseau social n'a pas de mot de passe PromptHub à changer.
        membre = membre_connecte()
        ligne = db().execute("SELECT mot_de_passe_hash FROM utilisateurs WHERE id = ?", (membre["id"],)).fetchone()
        securite = {
            "a_mot_de_passe": ligne is not None and ligne["mot_de_passe_hash"] is not None,
            "reseau": (membre["fournisseur"] or "").capitalize(),
        }
    if slug == "statut":
        membre = membre_connecte()
        compte = {
            "pseudo": membre["nom_utilisateur"],
            "email": membre["email"] or "Aucune adresse e-mail enregistrée",
            "email_verifie": bool(membre["email_verifie"]),
            "connexion": (membre["fournisseur"] or "").capitalize() or "E-mail et mot de passe",
            "role": "Administrateur" if membre["est_admin"] else "Membre",
            "cree_le": membre["cree_le"],
        }
    return render_template("espace_page.html", page=page, compte=compte, securite=securite)


# ============================================================
# 5. Le profil : les champs de la section "À propos"
# ============================================================
# nom du champ -> longueur maximale. Pour ajouter un champ : l'ajouter ici (et dans
# profil-perso.js, la liste SECTIONS_APROPOS).
CHAMPS_TEXTE = {
    "bio": 300,
    "titre": 80,
    "ville": 80,
    "langues": 120,
    "site_web": 200,
    "lien_reseau": 200,
    "centres_interet": 240,
    "metier": 80,
    "entreprise": 80,
    "formation": 120,
    "ecole": 120,
    "contact_public": 120,
}
CHAMPS_LIEN = ("site_web", "lien_reseau")
NB_COULEURS_COUVERTURE = 6
MAX_CENTRES_INTERET = 12


def nettoyer(valeur):
    """Le texte sans espaces autour, ou '' si ce n'est pas du texte."""
    return valeur.strip() if isinstance(valeur, str) else ""


# Un lien n'a ni espace, ni guillemet, ni chevron, ni apostrophe, ni accent grave, ni antislash.
CARACTERES_INTERDITS_DANS_UN_LIEN = r"[\s\"'<>`\\]"


def valider_lien(brut):
    """Une adresse web http(s) propre, ou ValueError."""
    lien = nettoyer(brut)
    if not lien:
        return ""
    if not re.match(r"^https?://", lien, re.IGNORECASE):
        lien = "https://" + lien
    analyse = urlparse(lien)
    if not analyse.hostname or "." not in analyse.hostname or re.search(CARACTERES_INTERDITS_DANS_UN_LIEN, lien):
        raise ValueError("Cette adresse web n'a pas l'air valide.")
    return lien


def valider_centres_interet(brut):
    """'code, photo ,IA' -> 'code, photo, IA' (12 au plus, 30 caractères chacun)."""
    morceaux = re.split(r"[,\n;]+", nettoyer(brut))
    resultat = []
    vus = set()
    for morceau in morceaux:
        mot = re.sub(r"\s+", " ", morceau).strip()
        if not mot or mot.lower() in vus:
            continue
        if len(mot) > 30:
            raise ValueError("Chaque centre d'intérêt doit faire 30 caractères au plus.")
        vus.add(mot.lower())
        resultat.append(mot)
    if len(resultat) > MAX_CENTRES_INTERET:
        raise ValueError("12 centres d'intérêt au plus.")
    return ", ".join(resultat)


def valider_date_naissance(brut):
    texte = nettoyer(brut)
    if not texte:
        return ""
    try:
        date = datetime.strptime(texte, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date de naissance invalide.")
    if date.year < 1900 or date > datetime.now():
        raise ValueError("Date de naissance invalide.")
    return texte


def valider_champ(nom, valeur):
    """Renvoie la valeur nettoyée du champ, ou ValueError avec un message à afficher."""
    if nom == "couverture":
        if isinstance(valeur, bool) or not isinstance(valeur, int) or not 0 <= valeur < NB_COULEURS_COUVERTURE:
            raise ValueError("Ambiance de couverture inconnue.")
        return valeur
    if nom == "date_naissance":
        return valider_date_naissance(valeur)
    if nom not in CHAMPS_TEXTE:
        raise KeyError(nom)
    texte = nettoyer(valeur)
    if nom == "centres_interet":
        texte = valider_centres_interet(texte)
    elif nom in CHAMPS_LIEN:
        texte = valider_lien(texte)
    if len(texte) > CHAMPS_TEXTE[nom]:
        raise ValueError("Texte trop long (maximum " + str(CHAMPS_TEXTE[nom]) + " caractères).")
    return texte


def lire_donnees_profil(utilisateur_id):
    ligne = db().execute(
        "SELECT donnees FROM profils_espace WHERE utilisateur_id = ?", (utilisateur_id,)
    ).fetchone()
    if ligne is None:
        return {}
    try:
        donnees = json.loads(ligne["donnees"])
    except ValueError:
        return {}
    return donnees if isinstance(donnees, dict) else {}


def ecrire_donnees_profil(utilisateur_id, donnees):
    db().execute(
        "INSERT INTO profils_espace (utilisateur_id, donnees, maj_le) VALUES (?, ?, ?) "
        "ON CONFLICT(utilisateur_id) DO UPDATE SET donnees = excluded.donnees, maj_le = excluded.maj_le",
        (utilisateur_id, json.dumps(donnees, ensure_ascii=False), maintenant()),
    )
    db().commit()


# ============================================================
# 6. Les prompts, favoris et statistiques du profil
# ============================================================
def tags_par_prompt(identifiants):
    """{prompt_id: [tags]} pour une liste de prompts."""
    if not identifiants:
        return {}
    marques = ",".join("?" * len(identifiants))
    lignes = db().execute(
        "SELECT pt.prompt_id, t.nom FROM prompts_tags pt JOIN tags t ON t.id = pt.tag_id "
        "WHERE pt.prompt_id IN (" + marques + ") ORDER BY t.nom",
        list(identifiants),
    ).fetchall()
    resultat = {}
    for ligne in lignes:
        resultat.setdefault(ligne["prompt_id"], []).append(ligne["nom"])
    return resultat


REQUETE_PROMPT = """
    SELECT p.id, p.titre, p.contenu, p.categorie, p.cree_le, u.nom_utilisateur AS auteur,
           (SELECT COUNT(*) FROM favoris f WHERE f.prompt_id = p.id) AS nb_favoris,
           (SELECT COUNT(*) FROM commentaires c WHERE c.prompt_id = p.id) AS nb_commentaires,
           (SELECT AVG(n.etoiles) FROM notes n WHERE n.prompt_id = p.id) AS moyenne,
           (SELECT COUNT(*) FROM notes n WHERE n.prompt_id = p.id) AS nb_notes
    FROM prompts p
    LEFT JOIN utilisateurs u ON u.id = p.auteur_id
"""


def prompts_en_liste(lignes):
    tags = tags_par_prompt([ligne["id"] for ligne in lignes])
    return [
        {
            "id": ligne["id"],
            "titre": ligne["titre"],
            "contenu": ligne["contenu"],
            "categorie": ligne["categorie"],
            "cree_le": ligne["cree_le"],
            "auteur": ligne["auteur"] or "PromptHub",
            "nb_favoris": ligne["nb_favoris"],
            "nb_commentaires": ligne["nb_commentaires"],
            "moyenne": round(ligne["moyenne"], 1) if ligne["moyenne"] is not None else None,
            "nb_notes": ligne["nb_notes"],
            "tags": tags.get(ligne["id"], []),
        }
        for ligne in lignes
    ]


def statistiques(utilisateur_id):
    base = db()
    mes_prompts = base.execute(
        "SELECT COUNT(*) FROM prompts WHERE auteur_id = ?", (utilisateur_id,)
    ).fetchone()[0]
    favoris_recus = base.execute(
        "SELECT COUNT(*) FROM favoris f JOIN prompts p ON p.id = f.prompt_id "
        "WHERE p.auteur_id = ? AND f.utilisateur_id != ?",
        (utilisateur_id, utilisateur_id),
    ).fetchone()[0]
    favoris_faits = base.execute(
        "SELECT COUNT(*) FROM favoris WHERE utilisateur_id = ?", (utilisateur_id,)
    ).fetchone()[0]
    commentaires_ecrits = base.execute(
        "SELECT COUNT(*) FROM commentaires WHERE utilisateur_id = ?", (utilisateur_id,)
    ).fetchone()[0]
    notes = base.execute(
        "SELECT AVG(n.etoiles), COUNT(*) FROM notes n JOIN prompts p ON p.id = n.prompt_id "
        "WHERE p.auteur_id = ? AND n.utilisateur_id != ?",
        (utilisateur_id, utilisateur_id),
    ).fetchone()
    return {
        "prompts": mes_prompts,
        "favoris_recus": favoris_recus,
        "favoris_faits": favoris_faits,
        "commentaires_ecrits": commentaires_ecrits,
        "moyenne_recue": round(notes[0], 1) if notes[0] is not None else None,
        "notes_recues": notes[1],
        # Les amis arrivent avec les invitations (voir /espace/invitations).
        "amis": 0,
    }


@espace.get("/api/espace/profil")
@api_reservee
def lire_profil():
    membre = membre_connecte()
    identifiant = membre["id"]

    mes_prompts = db().execute(
        REQUETE_PROMPT + " WHERE p.auteur_id = ? ORDER BY p.cree_le DESC, p.id DESC LIMIT 100",
        (identifiant,),
    ).fetchall()
    mes_favoris = db().execute(
        REQUETE_PROMPT + " JOIN favoris fav ON fav.prompt_id = p.id WHERE fav.utilisateur_id = ? "
        "ORDER BY fav.cree_le DESC LIMIT 100",
        (identifiant,),
    ).fetchall()

    return jsonify(
        {
            "compte": {
                "id": identifiant,
                "pseudo": membre["nom_utilisateur"],
                "prenom": membre["prenom"] or "",
                "nom": membre["nom"] or "",
                "email": membre["email"] or "",
                "est_admin": bool(membre["est_admin"]),
                "cree_le": membre["cree_le"],
            },
            "infos": lire_donnees_profil(identifiant),
            "statistiques": statistiques(identifiant),
            "prompts": prompts_en_liste(mes_prompts),
            "favoris": prompts_en_liste(mes_favoris),
            "videos": lister_videos(identifiant),
        }
    )


@espace.put("/api/espace/profil")
@api_reservee
def modifier_profil():
    corps = request.get_json(silent=True)
    if not isinstance(corps, dict) or not corps:
        return jsonify({"erreur": "Rien à enregistrer."}), 400

    identifiant = session["utilisateur_id"]
    donnees = lire_donnees_profil(identifiant)
    for nom, valeur in corps.items():
        try:
            donnees[nom] = valider_champ(nom, valeur)
        except KeyError:
            continue  # champ inconnu : ignoré
        except ValueError as erreur:
            return jsonify({"erreur": str(erreur)}), 400

    ecrire_donnees_profil(identifiant, donnees)
    return jsonify({"infos": donnees})


# ============================================================
# 7. Les vidéos du profil
# ============================================================
MAX_VIDEOS = 30
IDENTIFIANT_YOUTUBE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def analyser_lien_video(brut):
    """Reconnaît un lien YouTube, Vimeo ou un fichier vidéo https.

    Renvoie (genre, reference, lien_propre) ou lève ValueError avec un message à afficher.
    """
    lien = nettoyer(brut)
    if not lien:
        raise ValueError("Colle le lien de ta vidéo.")
    if re.search(CARACTERES_INTERDITS_DANS_UN_LIEN, lien):
        raise ValueError("Ce lien contient des caractères non autorisés.")
    if not re.match(r"^https?://", lien, re.IGNORECASE):
        lien = "https://" + lien
    analyse = urlparse(lien)
    hote = (analyse.hostname or "").lower()
    if hote.startswith("www."):
        hote = hote[4:]

    if hote in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"):
        identifiant = ""
        if hote == "youtu.be":
            identifiant = analyse.path.lstrip("/")[:11]
        elif analyse.path == "/watch":
            identifiant = parse_qs(analyse.query).get("v", [""])[0]
        else:
            correspondance = re.match(r"^/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})", analyse.path)
            identifiant = correspondance.group(1) if correspondance else ""
        if not IDENTIFIANT_YOUTUBE.match(identifiant):
            raise ValueError("Ce lien YouTube n'a pas l'air d'une vidéo.")
        return "youtube", identifiant, "https://www.youtube.com/watch?v=" + identifiant

    if hote in ("vimeo.com", "player.vimeo.com"):
        correspondance = re.search(r"/(\d{6,12})(?:$|[/?])", analyse.path)
        if not correspondance:
            raise ValueError("Ce lien Vimeo n'a pas l'air d'une vidéo.")
        return "vimeo", correspondance.group(1), "https://vimeo.com/" + correspondance.group(1)

    if analyse.path.lower().endswith((".mp4", ".webm", ".ogg")):
        if analyse.scheme != "https":
            raise ValueError("Le lien du fichier vidéo doit commencer par https://.")
        return "fichier", lien, lien

    raise ValueError("Colle un lien YouTube, Vimeo ou un fichier vidéo (.mp4, .webm, .ogg).")


def video_en_dict(ligne):
    genre = ligne["genre"]
    reference = ligne["reference"]
    if genre == "youtube":
        integration = "https://www.youtube-nocookie.com/embed/" + reference
        miniature = "https://i.ytimg.com/vi/" + reference + "/hqdefault.jpg"
    elif genre == "vimeo":
        integration = "https://player.vimeo.com/video/" + reference
        miniature = ""
    else:
        integration = reference
        miniature = ""
    return {
        "id": ligne["id"],
        "titre": ligne["titre"],
        "description": ligne["description"],
        "url": ligne["url"],
        "genre": genre,
        "integration": integration,
        "miniature": miniature,
        "prompt_id": ligne["prompt_id"],
        "prompt_titre": ligne["prompt_titre"],
        "cree_le": ligne["cree_le"],
    }


def lister_videos(utilisateur_id):
    lignes = db().execute(
        "SELECT v.id, v.titre, v.description, v.url, v.genre, v.reference, v.prompt_id, v.cree_le, "
        "       p.titre AS prompt_titre "
        "FROM videos_espace v LEFT JOIN prompts p ON p.id = v.prompt_id "
        "WHERE v.utilisateur_id = ? ORDER BY v.cree_le DESC, v.id DESC",
        (utilisateur_id,),
    ).fetchall()
    return [video_en_dict(ligne) for ligne in lignes]


@espace.post("/api/espace/videos")
@api_reservee
def publier_video():
    corps = request.get_json(silent=True) or {}
    identifiant = session["utilisateur_id"]

    titre = nettoyer(corps.get("titre"))
    description = nettoyer(corps.get("description"))
    if not titre:
        return jsonify({"erreur": "Donne un titre à ta vidéo."}), 400
    if len(titre) > 100:
        return jsonify({"erreur": "Le titre est trop long (100 caractères au plus)."}), 400
    if len(description) > 400:
        return jsonify({"erreur": "La description est trop longue (400 caractères au plus)."}), 400
    try:
        genre, reference, lien = analyser_lien_video(corps.get("url"))
    except ValueError as erreur:
        return jsonify({"erreur": str(erreur)}), 400

    prompt_id = corps.get("prompt_id")
    if prompt_id in (None, "", 0):
        prompt_id = None
    else:
        proprietaire = db().execute(
            "SELECT 1 FROM prompts WHERE id = ? AND auteur_id = ?", (prompt_id, identifiant)
        ).fetchone() if isinstance(prompt_id, int) else None
        if proprietaire is None:
            return jsonify({"erreur": "Tu ne peux illustrer que l'un de tes propres prompts."}), 400

    total = db().execute(
        "SELECT COUNT(*) FROM videos_espace WHERE utilisateur_id = ?", (identifiant,)
    ).fetchone()[0]
    if total >= MAX_VIDEOS:
        return jsonify({"erreur": "Tu as atteint la limite de " + str(MAX_VIDEOS) + " vidéos."}), 400

    curseur = db().execute(
        "INSERT INTO videos_espace (utilisateur_id, titre, description, url, genre, reference, prompt_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (identifiant, titre, description, lien, genre, reference, prompt_id),
    )
    db().commit()
    ligne = db().execute(
        "SELECT v.id, v.titre, v.description, v.url, v.genre, v.reference, v.prompt_id, v.cree_le, "
        "       p.titre AS prompt_titre "
        "FROM videos_espace v LEFT JOIN prompts p ON p.id = v.prompt_id WHERE v.id = ?",
        (curseur.lastrowid,),
    ).fetchone()
    return jsonify(video_en_dict(ligne)), 201


@espace.delete("/api/espace/videos/<int:video_id>")
@api_reservee
def supprimer_video(video_id):
    curseur = db().execute(
        "DELETE FROM videos_espace WHERE id = ? AND utilisateur_id = ?",
        (video_id, session["utilisateur_id"]),
    )
    db().commit()
    if curseur.rowcount == 0:
        return jsonify({"erreur": "Vidéo introuvable."}), 404
    return jsonify({"ok": True})


# ============================================================
# 8. Les notifications
# ============================================================
# Elles sont déduites de ce qui existe déjà : un commentaire, une note ou un favori
# laissé par un autre membre sur l'un de tes prompts, ou une sanction reçue (voir
# sanctions.py). Rien à enregistrer à chaque événement ; seule la date de dernière
# lecture est gardée (table notifications_lues).
# Les invitations d'amis viendront s'ajouter ici le moment venu.
REQUETE_NOTIFICATIONS = """
    SELECT 'commentaire' AS type, c.cree_le AS date, u.nom_utilisateur AS acteur,
           p.id AS prompt_id, p.titre AS titre, c.contenu AS extrait
    FROM commentaires c
    JOIN prompts p ON p.id = c.prompt_id
    JOIN utilisateurs u ON u.id = c.utilisateur_id
    WHERE p.auteur_id = :moi AND c.utilisateur_id != :moi
    UNION ALL
    SELECT 'favori', f.cree_le, u.nom_utilisateur, p.id, p.titre, ''
    FROM favoris f
    JOIN prompts p ON p.id = f.prompt_id
    JOIN utilisateurs u ON u.id = f.utilisateur_id
    WHERE p.auteur_id = :moi AND f.utilisateur_id != :moi
    UNION ALL
    SELECT 'note', n.cree_le, u.nom_utilisateur, p.id, p.titre, CAST(n.etoiles AS TEXT)
    FROM notes n
    JOIN prompts p ON p.id = n.prompt_id
    JOIN utilisateurs u ON u.id = n.utilisateur_id
    WHERE p.auteur_id = :moi AND n.utilisateur_id != :moi
    UNION ALL
    SELECT 'sanction', REPLACE(REPLACE(s.cree_le, 'T', ' '), 'Z', ''), 'PromptHub', s.id, s.motif,
           CASE WHEN s.type = 'suppression' THEN 'suppression_' || COALESCE(s.objet, 'contenu') ELSE s.type END
    FROM sanctions s
    WHERE s.utilisateur_id = :moi
    UNION ALL
    SELECT 'sanction_levee', REPLACE(REPLACE(s.leve_le, 'T', ' '), 'Z', ''), 'PromptHub', s.id, s.motif, s.type
    FROM sanctions s
    WHERE s.utilisateur_id = :moi AND s.leve_le IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM examens e WHERE e.sanction_id = s.id AND e.statut = 'accepte')
    UNION ALL
    SELECT 'examen', REPLACE(REPLACE(e.decide_le, 'T', ' '), 'Z', ''), 'PromptHub', e.sanction_id, s.motif, e.statut
    FROM examens e
    JOIN sanctions s ON s.id = e.sanction_id
    WHERE e.utilisateur_id = :moi AND e.decide_le IS NOT NULL
    UNION ALL
    SELECT 'signalement', REPLACE(REPLACE(r.decide_le, 'T', ' '), 'Z', ''), 'PromptHub', r.id, r.objet, r.statut
    FROM signalements r
    WHERE r.signaleur_id = :moi AND r.decide_le IS NOT NULL
    UNION ALL
    SELECT 'groupe_modere', REPLACE(REPLACE(c.gele_le, 'T', ' '), 'Z', ''), 'PromptHub', c.id, c.titre, 'gele'
    FROM conversations c
    JOIN membres_conversation m ON m.conversation_id = c.id
    WHERE m.utilisateur_id = :moi AND c.gele_le IS NOT NULL AND c.dissous_le IS NULL
    UNION ALL
    SELECT 'groupe_modere', REPLACE(REPLACE(c.dissous_le, 'T', ' '), 'Z', ''), 'PromptHub', c.id, c.titre, 'dissous'
    FROM conversations c
    JOIN membres_conversation m ON m.conversation_id = c.id
    WHERE m.utilisateur_id = :moi AND c.dissous_le IS NOT NULL
    ORDER BY date DESC
    LIMIT 100
"""


def derniere_lecture(utilisateur_id):
    """Quand le membre a lu ses notifications pour la dernière fois.

    La première fois, on prend "maintenant" : l'histoire déjà écrite ne compte pas comme
    non lue, seules les nouveautés à partir de là feront apparaître une pastille.
    """
    ligne = db().execute(
        "SELECT vu_le FROM notifications_lues WHERE utilisateur_id = ?", (utilisateur_id,)
    ).fetchone()
    if ligne is not None:
        return ligne["vu_le"]
    vu_le = maintenant()
    db().execute(
        "INSERT OR IGNORE INTO notifications_lues (utilisateur_id, vu_le) VALUES (?, ?)",
        (utilisateur_id, vu_le),
    )
    db().commit()
    return vu_le


def lister_notifications(membre):
    vu_le = derniere_lecture(membre["id"])
    lignes = db().execute(REQUETE_NOTIFICATIONS, {"moi": membre["id"]}).fetchall()
    notifications = [
        {
            "type": ligne["type"],
            "date": ligne["date"],
            "acteur": ligne["acteur"],
            "prompt_id": ligne["prompt_id"],
            "titre": ligne["titre"],
            "extrait": ligne["extrait"],
            "nouvelle": ligne["date"] > vu_le,
        }
        for ligne in lignes
    ]
    # Le message de bienvenue ouvre toujours la liste (il est le plus ancien).
    notifications.append(
        {
            "type": "bienvenue",
            "date": membre["cree_le"],
            "acteur": "PromptHub",
            "prompt_id": None,
            "titre": "",
            "extrait": "",
            "nouvelle": membre["cree_le"] > vu_le,
        }
    )
    notifications.sort(key=lambda notification: notification["date"], reverse=True)
    return notifications, vu_le


@espace.get("/api/espace/notifications")
@api_reservee
def lire_notifications():
    notifications, vu_le = lister_notifications(membre_connecte())
    return jsonify(
        {
            "notifications": notifications,
            "vu_le": vu_le,
            "non_lues": sum(1 for notification in notifications if notification["nouvelle"]),
        }
    )


@espace.get("/api/espace/notifications/compteur")
@api_reservee
def compter_notifications():
    notifications, _ = lister_notifications(membre_connecte())
    return jsonify({"non_lues": sum(1 for notification in notifications if notification["nouvelle"])})


@espace.post("/api/espace/notifications/lues")
@api_reservee
def marquer_notifications_lues():
    db().execute(
        "INSERT INTO notifications_lues (utilisateur_id, vu_le) VALUES (?, ?) "
        "ON CONFLICT(utilisateur_id) DO UPDATE SET vu_le = excluded.vu_le",
        (session["utilisateur_id"], maintenant()),
    )
    db().commit()
    return jsonify({"non_lues": 0})


# ============================================================
# 9. Branchement sur l'application (deux lignes dans app.py)
# ============================================================
def enregistrer_espace(application):
    """À appeler une fois dans app.py : crée les tables et active toutes les routes ci-dessus."""
    creer_tables()
    application.register_blueprint(espace)
    