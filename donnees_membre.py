"""PromptHub : « Vos données » et la fermeture d'un compte en deux temps (étape 1d-1).

Ce module s'ajoute au reste sans le modifier beaucoup : il s'active avec une seule ligne dans app.py
(voir enregistrer_donnees tout en bas).

1. « VOS DONNÉES » : un membre peut télécharger une copie de tout ce que PromptHub garde sur lui, dans une
   archive ZIP qui contient :
       lisez-moi.html   la même chose, lisible comme une page web (ouvre-la dans ton navigateur) ;
       donnees.json     les mêmes données, pour un autre logiciel ;
       images/          les images que le membre a envoyées ou reçues dans ses conversations.
   Contenu : le compte, le profil, les prompts, favoris, notes, commentaires, vidéos, les conversations ENTIÈRES
   (les messages des autres membres y sont aussi), les décisions de modération reçues, les signalements envoyés
   (jamais la décision prise : voir assistance.py) et l'historique d'activité.
   Le téléchargement est possible même quand le compte est suspendu, banni ou fermé (voir CHEMINS_LIBRES dans
   sanctions.py), demande le mot de passe, et est limité à quelques fois par jour.

2. LA FERMETURE D'UN COMPTE EN DEUX TEMPS (c'est ce que fait le bouton « Supprimer le compte » de la tour de contrôle) :
       Temps 1 : l'archive est préparée et gardée sur le serveur ; un lien personnel est envoyé par e-mail ;
                 les données du compte sont effacées du site ; le compte ne peut plus rien faire sauf télécharger
                 ses données (page /compte-supprime).
       Temps 2 : 30 jours plus tard, tout est effacé pour de bon : le compte, l'archive et le lien.
   La ligne du compte reste donc 30 jours dans la table des comptes (avec le pseudo, l'e-mail et le mot de
   passe chiffré) : c'est ce qui permet au membre de se reconnecter pour télécharger ses données. Les colonnes
   supprime_le et purge_le de la table utilisateurs la marquent « en suppression ».
   Le propriétaire peut aussi tout effacer tout de suite, ou renvoyer le lien par e-mail.

Ce qui reste après l'effacement définitif : les prompts écrits par le compte (sans auteur), et l'historique de
modération de l'équipe (sanctions, signalements, journal) avec le pseudo mais sans numéro de compte.

Attention pour la mise en ligne (phase 6) : les archives sont des fichiers dans televersements/archives/ (à ne
jamais servir comme fichiers publics, et à exclure de Git : voir .gitignore).
"""

import hashlib
import json
import re
import secrets
import sqlite3
import tempfile
import threading
import time
import zipfile
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, abort, g, jsonify, make_response, redirect, render_template, request, send_file, session
from werkzeug.security import check_password_hash

import admin as tour
import sanctions as san
import supprimer_compte
import tableau_bord as tb
from admin import api_admin_requise
from assistance import description_de_la_cible
from signalements import LIBELLES_OBJETS

donnees = Blueprint("donnees", __name__)

DOSSIER_ARCHIVES = Path(__file__).resolve().parent / "televersements" / "archives"
DOSSIER_IMAGES = san.DOSSIER_IMAGES

# Le temps laissé pour télécharger ses données après la fermeture du compte.
DELAI_FERMETURE = timedelta(days=30)
# Nombre de téléchargements permis par membre et par jour, et par lien reçu par e-mail.
TELECHARGEMENTS_PAR_JOUR = 3
TELECHARGEMENTS_PAR_LIEN = 10
# Mot de passe saisi sur la page : 5 erreurs en 15 minutes bloquent la page un moment.
ECHECS_MAX = 5
FENETRE_ECHECS = 15 * 60
ECHECS = {}
VERROU_ECHECS = threading.Lock()
# L'historique d'activité mis dans l'archive : les plus récents événements.
JOURNAL_MAX = 1000
# Les comptes dont le délai est passé sont effacés au plus une fois par heure.
INTERVALLE_PURGE = 3600
PURGE = {"prochaine": 0.0}
VERROU_PURGE = threading.Lock()

NOUVELLES_ACTIONS = {
    "donnees_telechargees": ("compte", "info", "a téléchargé ses données"),
    "membre_ferme": ("admin", "alerte", "a fermé le compte d'un membre (effacement dans 30 jours)"),
    "lien_donnees_renvoye": ("admin", "attention", "a renvoyé à un membre le lien pour télécharger ses données"),
    "compte_efface_maintenant": ("admin", "alerte", "a effacé définitivement un compte fermé, avant les 30 jours"),
    "compte_purge": ("admin", "info", "Compte effacé définitivement (30 jours écoulés)"),
}

LIBELLES_SANCTIONS = {
    "avertissement": "Avertissement",
    "suspension": "Suspension",
    "restriction": "Restriction de fonctionnalités",
    "suppression": "Contenu supprimé",
    "bannissement": "Bannissement",
}
LIBELLES_PROFIL = {
    "bio": "Biographie",
    "titre": "Titre",
    "ville": "Ville",
    "langues": "Langues",
    "site_web": "Site web",
    "lien_reseau": "Lien de réseau social",
    "centres_interet": "Centres d'intérêt",
    "metier": "Métier",
    "entreprise": "Entreprise",
    "formation": "Formation",
    "ecole": "École",
    "contact_public": "Contact public",
}
LIBELLES_CONNEXION = {"google": "Google", "github": "GitHub", "facebook": "Facebook", "linkedin": "LinkedIn"}


# ============================================================
# 1. Les tables
# ============================================================
def creer_tables():
    """Deux colonnes de plus dans la table des comptes (supprime_le : quand le compte a été fermé ; purge_le : quand
    il sera effacé pour de bon) et la table des archives. Sans danger si on la relance."""
    connexion = sqlite3.connect(tour.CHEMIN_BASE)
    try:
        colonnes = {ligne[1] for ligne in connexion.execute("PRAGMA table_info(utilisateurs)")}
        for nom in ("supprime_le", "purge_le"):
            if nom not in colonnes:
                connexion.execute(f"ALTER TABLE utilisateurs ADD COLUMN {nom} TEXT")
        # archives_donnees : une archive gardée pour un compte fermé. jeton_hash : l'empreinte du jeton du lien
        # envoyé par e-mail (le jeton lui-même n'est jamais gardé). fichier : le nom du ZIP dans
        # televersements/archives/. email_envoye : 1 si l'e-mail est parti, 0 s'il a échoué, vide sans adresse.
        connexion.executescript(
            """
            CREATE TABLE IF NOT EXISTS archives_donnees (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                utilisateur_id INTEGER NOT NULL,
                jeton_hash     TEXT    NOT NULL UNIQUE,
                fichier        TEXT    NOT NULL,
                taille         INTEGER NOT NULL DEFAULT 0,
                cree_le        TEXT    NOT NULL,
                expire_le      TEXT    NOT NULL,
                telechargements INTEGER NOT NULL DEFAULT 0,
                email_envoye   INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_archives_membre ON archives_donnees(utilisateur_id);
            """
        )
        connexion.commit()
    finally:
        connexion.close()


# ============================================================
# 2. Petits outils
# ============================================================
def hacher(jeton):
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


def dans(delai):
    return san.iso(datetime.now(timezone.utc) + delai)


def joli(texte):
    """« 2026-12-15T08:30:00Z » ou « 2026-12-15 08:30:00 » -> « 15/12/2026 à 08:30 (UTC) »."""
    for forme in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(texte, forme).strftime("%d/%m/%Y à %H:%M") + " (UTC)"
        except (TypeError, ValueError):
            continue
    return texte or ""


def ouvrir_base():
    base = sqlite3.connect(tour.CHEMIN_BASE, timeout=10)
    base.row_factory = sqlite3.Row
    return base


def compte_ferme(identifiant):
    """La ligne (supprime_le, purge_le) d'un compte fermé, ou None si le compte est normal ou inconnu."""
    return san.compte_ferme(identifiant)


def archive_du_compte(base, membre_id):
    return base.execute("SELECT * FROM archives_donnees WHERE utilisateur_id = ? ORDER BY id DESC LIMIT 1", (membre_id,)).fetchone()


def nom_de_fichier(pseudo):
    propre = re.sub(r"[^A-Za-z0-9_-]", "", pseudo or "") or "membre"
    return f"prompthub-donnees-{propre}-{datetime.now(timezone.utc):%Y%m%d}.zip"


def telechargements_du_jour(membre_id):
    depuis = san.iso(datetime.now(timezone.utc) - timedelta(hours=24))
    return tour.db().execute(
        "SELECT COUNT(*) FROM journal_activite WHERE utilisateur_id = ? AND action = 'donnees_telechargees' AND cree_le >= ?",
        (membre_id, depuis),
    ).fetchone()[0]


# ============================================================
# 3. L'archive : tout ce que le site garde sur un membre
# ============================================================
def liste_de(valeur):
    if isinstance(valeur, list):
        return ", ".join(str(element) for element in valeur)
    return "" if valeur is None else str(valeur)


def rassembler(base, membre_id):
    """Les données du membre sous forme de dictionnaire, et la liste des images à joindre à l'archive.
    Rien d'autre que ce que le membre pouvait voir ou écrire lui-même : jamais le mot de passe, jamais le travail
    interne de l'équipe (nom de l'administrateur, décision prise sur un signalement)."""
    membre = base.execute("SELECT * FROM utilisateurs WHERE id = ?", (membre_id,)).fetchone()
    pseudo = membre["nom_utilisateur"]
    reseau = LIBELLES_CONNEXION.get((membre["fournisseur"] or "").lower(), (membre["fournisseur"] or "").capitalize())
    resultat = {
        "genere_le": tour.maintenant(),
        "compte": {
            "pseudo": pseudo,
            "prenom": membre["prenom"],
            "nom": membre["nom"],
            "email": membre["email"],
            "email_confirme": bool(membre["email_verifie"]),
            "connexion": reseau or "E-mail et mot de passe",
            "cree_le": membre["cree_le"],
        },
    }

    ligne = base.execute("SELECT donnees FROM profils_espace WHERE utilisateur_id = ?", (membre_id,)).fetchone()
    profil = {}
    if ligne is not None:
        try:
            profil = json.loads(ligne["donnees"]) or {}
        except ValueError:
            profil = {}
    resultat["profil"] = [
        {"champ": LIBELLES_PROFIL.get(cle, cle), "valeur": liste_de(valeur)}
        for cle, valeur in profil.items()
        if liste_de(valeur) != ""
    ]

    resultat["prompts"] = [
        {
            "titre": ligne["titre"],
            "contenu": ligne["contenu"],
            "categorie": ligne["categorie"],
            "tags": [t["nom"] for t in base.execute(
                "SELECT t.nom FROM tags t JOIN prompts_tags pt ON pt.tag_id = t.id WHERE pt.prompt_id = ? ORDER BY t.nom", (ligne["id"],)
            )],
            "likes": ligne["likes"],
            "cree_le": ligne["cree_le"],
        }
        for ligne in base.execute("SELECT * FROM prompts WHERE auteur_id = ? ORDER BY id", (membre_id,))
    ]
    resultat["favoris"] = [
        {"prompt": ligne["titre"], "ajoute_le": ligne["cree_le"]}
        for ligne in base.execute(
            "SELECT p.titre, f.cree_le FROM favoris f JOIN prompts p ON p.id = f.prompt_id WHERE f.utilisateur_id = ? ORDER BY f.cree_le",
            (membre_id,),
        )
    ]
    resultat["notes"] = [
        {"prompt": ligne["titre"], "etoiles": ligne["etoiles"], "cree_le": ligne["cree_le"]}
        for ligne in base.execute(
            "SELECT p.titre, n.etoiles, n.cree_le FROM notes n JOIN prompts p ON p.id = n.prompt_id WHERE n.utilisateur_id = ? ORDER BY n.cree_le",
            (membre_id,),
        )
    ]
    resultat["commentaires"] = [
        {"prompt": ligne["titre"], "contenu": ligne["contenu"], "cree_le": ligne["cree_le"]}
        for ligne in base.execute(
            "SELECT p.titre, c.contenu, c.cree_le FROM commentaires c LEFT JOIN prompts p ON p.id = c.prompt_id "
            "WHERE c.utilisateur_id = ? ORDER BY c.id",
            (membre_id,),
        )
    ]
    resultat["videos"] = [
        {"titre": ligne["titre"], "description": ligne["description"], "adresse": ligne["url"], "prompt": ligne["prompt"], "cree_le": ligne["cree_le"]}
        for ligne in base.execute(
            "SELECT v.titre, v.description, v.url, v.cree_le, p.titre AS prompt FROM videos_espace v "
            "LEFT JOIN prompts p ON p.id = v.prompt_id WHERE v.utilisateur_id = ? ORDER BY v.id",
            (membre_id,),
        )
    ]

    # Les conversations ENTIÈRES, comme le membre les voyait : les messages des autres y sont aussi.
    images = []
    conversations = []
    appartenances = base.execute(
        "SELECT c.id, c.type, c.titre, c.cree_le, m.role, m.depuis_message_id, m.rejoint_le "
        "FROM membres_conversation m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE m.utilisateur_id = ? ORDER BY c.activite_le DESC, c.id DESC",
        (membre_id,),
    ).fetchall()
    for conversation in appartenances:
        autres = [
            ligne["nom_utilisateur"]
            for ligne in base.execute(
                "SELECT u.nom_utilisateur FROM membres_conversation m JOIN utilisateurs u ON u.id = m.utilisateur_id "
                "WHERE m.conversation_id = ? AND m.utilisateur_id != ? ORDER BY u.nom_utilisateur COLLATE NOCASE",
                (conversation["id"], membre_id),
            )
        ]
        messages = []
        for message in base.execute(
            "SELECT m.id, m.auteur_id, u.nom_utilisateur AS auteur, m.contenu, m.image, m.supprime, m.cree_le, p.titre AS prompt "
            "FROM messages m LEFT JOIN utilisateurs u ON u.id = m.auteur_id LEFT JOIN prompts p ON p.id = m.prompt_id "
            "WHERE m.conversation_id = ? AND m.id > ? ORDER BY m.id",
            (conversation["id"], conversation["depuis_message_id"]),
        ):
            chemin_image = None
            if message["image"] and not message["supprime"]:
                nom = Path(message["image"]).name
                if (DOSSIER_IMAGES / nom).is_file():
                    chemin_image = "images/" + nom
                    if nom not in images:
                        images.append(nom)
            messages.append(
                {
                    "auteur": message["auteur"] or "Compte supprimé",
                    "moi": message["auteur_id"] == membre_id,
                    "contenu": message["contenu"],
                    "image": chemin_image,
                    "a_une_image": bool(message["image"]) and not message["supprime"],
                    "prompt": message["prompt"],
                    "supprime": bool(message["supprime"]),
                    "cree_le": message["cree_le"],
                }
            )
        conversations.append(
            {
                "type": "Conversation privée" if conversation["type"] == "prive" else "Groupe",
                "titre": conversation["titre"] if conversation["type"] == "groupe" else "Avec " + (autres[0] if autres else "un ancien membre"),
                "membres": autres,
                "role": "Administrateur du groupe" if conversation["role"] == "admin" and conversation["type"] == "groupe" else "",
                "rejoint_le": conversation["rejoint_le"],
                "messages": messages,
            }
        )
    resultat["conversations"] = conversations

    sanctions = []
    for ligne in base.execute("SELECT * FROM sanctions WHERE utilisateur_id = ? ORDER BY id", (membre_id,)):
        copie = san.contenu_en_dict(ligne["contenu"])
        sanctions.append(
            {
                "type": LIBELLES_SANCTIONS.get(ligne["type"], ligne["type"]),
                "cree_le": ligne["cree_le"],
                "motif": ligne["motif"],
                "message": ligne["message"],
                "fin_le": ligne["fin_le"],
                "leve_le": ligne["leve_le"],
                "fonctions": [san.FONCTIONS.get(cle, cle) for cle in san.fonctions_en_liste(ligne["fonctions"])],
                "contenu_supprime": {"titre": copie.get("titre"), "texte": copie.get("texte")} if copie else None,
            }
        )
    examens = [
        {"cree_le": ligne["cree_le"], "message": ligne["message"], "statut": {"attente": "En cours d'examen", "accepte": "Acceptée", "refuse": "Refusée"}[ligne["statut"]],
         "reponse": ligne["reponse"], "decide_le": ligne["decide_le"]}
        for ligne in base.execute("SELECT * FROM examens WHERE utilisateur_id = ? ORDER BY id", (membre_id,))
    ]
    avis = [
        {"cree_le": ligne["cree_le"], "note": ligne["note"], "commentaire": ligne["commentaire"]}
        for ligne in base.execute("SELECT * FROM avis_moderation WHERE utilisateur_id = ? ORDER BY id", (membre_id,))
    ]
    resultat["moderation"] = {"decisions": sanctions, "demandes_d_examen": examens, "avis_donnes": avis}

    # Les signalements envoyés : ce qui a été signalé et pourquoi, jamais la décision de l'équipe.
    resultat["signalements"] = [
        {
            "cree_le": ligne["cree_le"],
            "type": LIBELLES_OBJETS.get(ligne["objet"], ligne["objet"]),
            "cible": description_de_la_cible(ligne),
            "motif": san.MOTIFS.get(ligne["motif_cle"], ligne["motif_cle"]),
            "details": ligne["details"] or "",
        }
        for ligne in base.execute(
            "SELECT id, objet, resume, cible_nom, motif_cle, details, cree_le FROM signalements WHERE signaleur_id = ? ORDER BY id", (membre_id,)
        )
    ]

    journal = []
    for ligne in base.execute(
        "SELECT cree_le, action, detail, adresse_ip FROM journal_activite WHERE utilisateur_id = ? ORDER BY id DESC LIMIT ?",
        (membre_id, JOURNAL_MAX),
    ):
        phrase = tour.CATALOGUE.get(ligne["action"], (None, None, ligne["action"]))[2]
        journal.append(
            {
                "cree_le": ligne["cree_le"],
                # « a créé un compte » devient « Kris a créé un compte » ; « Échec de connexion » reste tel quel.
                "evenement": phrase if phrase[:1].isupper() else f"{pseudo} {phrase}",
                "detail": ligne["detail"] or "",
                "adresse_ip": ligne["adresse_ip"] or "",
            }
        )
    resultat["historique"] = journal
    return resultat, images


def ecrire_archive(destination, membre_id, base):
    """Écrit le ZIP du membre dans `destination` (un chemin ou un fichier ouvert) et renvoie les données."""
    contenu, images = rassembler(base, membre_id)
    page = render_template("donnees_archive.html", d=contenu, joli=joli)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("lisez-moi.html", page)
        archive.writestr("donnees.json", json.dumps(contenu, ensure_ascii=False, indent=4))
        for nom in images:
            archive.write(DOSSIER_IMAGES / nom, "images/" + nom)
    return contenu


# ============================================================
# 4. Fermer un compte (temps 1) et l'effacer pour de bon (temps 2)
# ============================================================
class ErreurFermeture(Exception):
    def __init__(self, message, statut=400):
        super().__init__(message)
        self.message = message
        self.statut = statut


def texte_email_lien(pseudo, purge_le, lien):
    return (
        f"Bonjour {pseudo},\n\n"
        "Ton compte PromptHub a été fermé : tu ne peux plus utiliser le site avec ce compte.\n\n"
        "Tes données (profil, prompts, conversations, historique...) sont réunies dans une archive que tu peux "
        f"télécharger jusqu'au {san.date_lisible(purge_le)}, avec ce lien personnel :\n\n{lien}\n\n"
        "Après cette date, ton compte et cette archive sont effacés définitivement : il ne sera plus possible de "
        "récupérer quoi que ce soit.\n"
        "Ce lien est personnel : ne le partage avec personne."
    )


def nouveau_lien(base, membre_id, pseudo, email, purge_le, lien_base):
    """Crée un nouveau jeton pour l'archive du compte (l'ancien lien cesse de marcher), envoie le lien par
    e-mail et note le résultat. Renvoie 1 (envoyé), 0 (échec) ou None (pas d'adresse e-mail)."""
    jeton = secrets.token_urlsafe(32)
    base.execute("UPDATE archives_donnees SET jeton_hash = ? WHERE utilisateur_id = ?", (hacher(jeton), membre_id))
    base.commit()
    lien = lien_base.rstrip("/") + "/donnees/" + jeton
    envoye = san.prevenir_par_email(email, "Ton compte PromptHub est fermé : télécharge tes données", texte_email_lien(pseudo, purge_le, lien))
    base.execute("UPDATE archives_donnees SET email_envoye = ? WHERE utilisateur_id = ?", (envoye, membre_id))
    base.commit()
    return envoye


def fermer_compte(membre_id, lien_base):
    """Le temps 1. Appelée par le bouton « Supprimer le compte » (sanctions.py). Renvoie
    {"purge_le": ..., "email": 1 / 0 / None}, ou lève ErreurFermeture."""
    base = ouvrir_base()
    fichier = None
    try:
        membre = base.execute("SELECT id, nom_utilisateur, email, supprime_le FROM utilisateurs WHERE id = ?", (membre_id,)).fetchone()
        if membre is None:
            raise ErreurFermeture("Membre introuvable.", 404)
        if membre["supprime_le"]:
            raise ErreurFermeture("Ce compte est déjà fermé : il sera effacé définitivement à la fin des 30 jours.", 409)
        tables = supprimer_compte.tables_existantes(base)
        maintenant = tour.maintenant()
        purge_le = dans(DELAI_FERMETURE)

        # 1. L'archive, avant d'effacer quoi que ce soit.
        DOSSIER_ARCHIVES.mkdir(parents=True, exist_ok=True)
        fichier = DOSSIER_ARCHIVES / f"{membre_id}-{secrets.token_hex(8)}.zip"
        ecrire_archive(fichier, membre_id, base)

        # 2. Tout en une fois : si quelque chose échoue, rien n'est changé.
        images = san.images_a_effacer(base, membre_id)
        supprimer_compte.passer_les_groupes(base, membre_id)
        base.execute(
            "INSERT INTO archives_donnees (utilisateur_id, jeton_hash, fichier, taille, cree_le, expire_le) VALUES (?, ?, ?, ?, ?, ?)",
            (membre_id, hacher(secrets.token_urlsafe(32)), fichier.name, fichier.stat().st_size, maintenant, purge_le),
        )
        supprimer_compte.effacer_donnees(base, membre_id, tables)
        base.execute("UPDATE utilisateurs SET supprime_le = ?, purge_le = ? WHERE id = ?", (maintenant, purge_le, membre_id))
        base.commit()
    except ErreurFermeture:
        raise
    except Exception:
        base.rollback()
        if fichier is not None:
            fichier.unlink(missing_ok=True)
        raise
    finally:
        base.close()

    san.fermer_connexions_directes(membre_id)
    for nom in images:
        try:
            (DOSSIER_IMAGES / Path(nom).name).unlink()
        except OSError:
            pass

    base = ouvrir_base()
    try:
        # Le vrai jeton n'est créé qu'ici : c'est lui qui part dans l'e-mail (la base n'en garde que l'empreinte).
        email = nouveau_lien(base, membre_id, membre["nom_utilisateur"], membre["email"], purge_le, lien_base)
    finally:
        base.close()
    return {"purge_le": purge_le, "email": email}


def purger_compte(membre_id):
    """Le temps 2 : le compte, ses archives (fichiers compris) et tout ce qui le rattache sont supprimés pour de bon.
    Sans danger si on la relance : elle efface aussi ce que les 30 jours de vie du compte ont pu rattacher à lui."""
    base = ouvrir_base()
    try:
        fichiers = [ligne["fichier"] for ligne in base.execute("SELECT fichier FROM archives_donnees WHERE utilisateur_id = ?", (membre_id,))]
        tables = supprimer_compte.tables_existantes(base)
        supprimer_compte.supprimer(base, membre_id, tables)
        base.commit()
    except Exception:
        base.rollback()
        raise
    finally:
        base.close()
    for nom in fichiers:
        (DOSSIER_ARCHIVES / Path(nom).name).unlink(missing_ok=True)
    san.fermer_connexions_directes(membre_id)


def purger_les_comptes_expires():
    """Efface définitivement les comptes fermés dont les 30 jours sont passés, puis les archives sans compte.
    Renvoie le nombre de comptes effacés."""
    base = ouvrir_base()
    try:
        expires = base.execute(
            "SELECT id, nom_utilisateur FROM utilisateurs WHERE purge_le IS NOT NULL AND purge_le <= ?", (tour.maintenant(),)
        ).fetchall()
    finally:
        base.close()
    for compte in expires:
        purger_compte(compte["id"])
        tour.journaliser("compte_purge", utilisateur_id=None, nom="PromptHub", detail=compte["nom_utilisateur"], ip="")
    # Un fichier d'archive qui n'a plus de ligne (compte supprimé avec le script supprimer_compte.py) est retiré.
    if DOSSIER_ARCHIVES.is_dir():
        base = ouvrir_base()
        try:
            gardees = {ligne["fichier"] for ligne in base.execute("SELECT fichier FROM archives_donnees")}
        finally:
            base.close()
        for chemin in DOSSIER_ARCHIVES.glob("*.zip"):
            if chemin.name not in gardees:
                chemin.unlink(missing_ok=True)
    return len(expires)


@donnees.before_app_request
def purge_paresseuse():
    """Au plus une fois par heure, une requête ordinaire efface les comptes dont les 30 jours sont passés :
    pas besoin d'une tâche planifiée."""
    if request.endpoint in (None, "static") or time.monotonic() < PURGE["prochaine"]:
        return None
    if not VERROU_PURGE.acquire(blocking=False):
        return None
    try:
        PURGE["prochaine"] = time.monotonic() + INTERVALLE_PURGE
        purger_les_comptes_expires()
    except Exception as erreur:  # le ménage ne doit jamais casser une page
        tour.signaler_erreur(erreur)
    finally:
        VERROU_PURGE.release()
    return None


# ============================================================
# 5. Côté membre : télécharger ses données
# ============================================================
def contexte_de_la_page(membre):
    """Ce dont a besoin une page du compte (rond de profil, en-tête réduit quand le compte est suspendu ou fermé)."""
    contexte = tb.contexte_membre()
    ferme = compte_ferme(membre["id"])
    contexte["compte_ferme"] = ferme is not None
    contexte["suspendu"] = contexte["suspendu"] or ferme is not None
    return contexte, ferme


def echecs_recents(membre_id):
    maintenant = time.monotonic()
    with VERROU_ECHECS:
        file = ECHECS.setdefault(membre_id, deque())
        while file and maintenant - file[0] > FENETRE_ECHECS:
            file.popleft()
        return len(file)


def page_vos_donnees(membre, erreur="", statut=200):
    contexte, ferme = contexte_de_la_page(membre)
    base = tour.db()
    a_mot_de_passe = bool(base.execute("SELECT mot_de_passe_hash FROM utilisateurs WHERE id = ?", (membre["id"],)).fetchone()["mot_de_passe_hash"])
    archive = archive_du_compte(base, membre["id"]) if ferme else None
    if ferme:
        retour_url, retour_texte = "/compte-supprime", "Retour"
    elif contexte["suspendu"]:
        retour_url, retour_texte = "/compte-suspendu", "Retour à ma suspension"
    else:
        retour_url, retour_texte = "/espace/securite", "Retour"
    contexte.update(
        titre_page="Vos données",
        retour_url=retour_url,
        retour_texte=retour_texte,
        a_mot_de_passe=a_mot_de_passe,
        erreur=erreur,
        ferme=ferme,
        archive=archive,
        restant=max(0, TELECHARGEMENTS_PAR_JOUR - telechargements_du_jour(membre["id"])),
        par_jour=TELECHARGEMENTS_PAR_JOUR,
    )
    reponse = make_response(render_template("donnees_page.html", **contexte), statut)
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@donnees.get("/mes-donnees")
def page_mes_donnees():
    identifiant = session.get("utilisateur_id")
    membre = tour.db().execute("SELECT id FROM utilisateurs WHERE id = ?", (identifiant,)).fetchone() if identifiant else None
    if membre is None:
        return redirect("/connexion")
    return page_vos_donnees(membre)


@donnees.post("/mes-donnees/telecharger")
def telecharger_mes_donnees():
    identifiant = session.get("utilisateur_id")
    ligne = (
        tour.db().execute("SELECT id, nom_utilisateur, mot_de_passe_hash, supprime_le FROM utilisateurs WHERE id = ?", (identifiant,)).fetchone()
        if identifiant
        else None
    )
    if ligne is None:
        return redirect("/connexion")
    membre = {"id": ligne["id"]}
    if echecs_recents(ligne["id"]) >= ECHECS_MAX:
        return page_vos_donnees(membre, "Trop d'erreurs de mot de passe. Réessaie dans quelques minutes.", 429)
    if ligne["mot_de_passe_hash"]:
        saisi = request.form.get("mot_de_passe", "")
        if not saisi or len(saisi) > 200 or not check_password_hash(ligne["mot_de_passe_hash"], saisi):
            with VERROU_ECHECS:
                ECHECS.setdefault(ligne["id"], deque()).append(time.monotonic())
            tour.journaliser("admin_mot_de_passe_refuse", detail="vos données")
            return page_vos_donnees(membre, "Mot de passe incorrect.", 403)
    elif request.form.get("confirmation") != "oui":
        return page_vos_donnees(membre, "Coche la case pour confirmer.", 400)
    with VERROU_ECHECS:
        ECHECS.pop(ligne["id"], None)
    if telechargements_du_jour(ligne["id"]) >= TELECHARGEMENTS_PAR_JOUR:
        return page_vos_donnees(membre, f"Tu as déjà téléchargé tes données {TELECHARGEMENTS_PAR_JOUR} fois aujourd'hui. Réessaie demain.", 429)

    if ligne["supprime_le"]:
        archive = archive_du_compte(tour.db(), ligne["id"])
        chemin = DOSSIER_ARCHIVES / archive["fichier"] if archive is not None else None
        if chemin is None or not chemin.is_file():
            return page_vos_donnees(membre, "Ton archive est introuvable. Contacte l'équipe de PromptHub.", 404)
        tour.db().execute("UPDATE archives_donnees SET telechargements = telechargements + 1 WHERE id = ?", (archive["id"],))
        tour.db().commit()
        tour.journaliser("donnees_telechargees", detail="archive du compte fermé")
        return envoyer(open(chemin, "rb"), ligne["nom_utilisateur"])

    base = ouvrir_base()
    fichier = tempfile.TemporaryFile()
    try:
        ecrire_archive(fichier, ligne["id"], base)
    finally:
        base.close()
    fichier.seek(0)
    tour.journaliser("donnees_telechargees", detail="archive demandée depuis le compte")
    return envoyer(fichier, ligne["nom_utilisateur"])


def envoyer(fichier, pseudo):
    reponse = send_file(fichier, mimetype="application/zip", as_attachment=True, download_name=nom_de_fichier(pseudo))
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@donnees.get("/compte-supprime")
def page_compte_supprime():
    identifiant = session.get("utilisateur_id")
    ligne = tour.db().execute("SELECT nom_utilisateur, supprime_le, purge_le FROM utilisateurs WHERE id = ?", (identifiant,)).fetchone() if identifiant else None
    if ligne is None:
        return redirect("/connexion")
    if not ligne["supprime_le"]:
        return redirect("/")
    nom = ligne["nom_utilisateur"]
    reponse = make_response(
        render_template(
            "compte_supprime.html",
            nom=nom,
            initiale=(nom[:1] or "?").upper(),
            teinte=san.teinte_de(nom),
            depuis=ligne["supprime_le"],
            depuis_texte=san.date_lisible(ligne["supprime_le"]),
            jusqu=ligne["purge_le"],
            jusqu_texte=san.date_lisible(ligne["purge_le"]),
        )
    )
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


# ============================================================
# 6. Le lien reçu par e-mail (sans être connecté)
# ============================================================
def archive_du_jeton(jeton):
    """(archive, pseudo) si le lien est bon, valable et pas trop utilisé, sinon (None, None)."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,80}", jeton):
        return None, None
    ligne = tour.db().execute(
        "SELECT a.*, u.nom_utilisateur FROM archives_donnees a JOIN utilisateurs u ON u.id = a.utilisateur_id WHERE a.jeton_hash = ?",
        (hacher(jeton),),
    ).fetchone()
    if ligne is None or ligne["expire_le"] <= tour.maintenant() or ligne["telechargements"] >= TELECHARGEMENTS_PAR_LIEN:
        return None, None
    return ligne, ligne["nom_utilisateur"]


@donnees.get("/donnees/<jeton>")
def page_lien_donnees(jeton):
    """Un simple GET n'utilise pas le lien (les messageries l'ouvrent parfois pour en faire un aperçu) :
    c'est le bouton de la page qui télécharge."""
    archive, pseudo = archive_du_jeton(jeton)
    if archive is None:
        reponse = make_response(render_template("donnees_lien.html", valide=False, jeton=""), 404)
    else:
        reponse = make_response(
            render_template("donnees_lien.html", valide=True, jeton=jeton, nom=pseudo, jusqu=archive["expire_le"], jusqu_texte=san.date_lisible(archive["expire_le"]))
        )
    reponse.headers["Cache-Control"] = "no-store"
    reponse.headers["Referrer-Policy"] = "no-referrer"
    return reponse


@donnees.post("/donnees/<jeton>/telecharger")
def telecharger_par_lien(jeton):
    archive, pseudo = archive_du_jeton(jeton)
    if archive is None:
        abort(404)
    chemin = DOSSIER_ARCHIVES / Path(archive["fichier"]).name
    if not chemin.is_file():
        abort(404)
    tour.db().execute("UPDATE archives_donnees SET telechargements = telechargements + 1 WHERE id = ?", (archive["id"],))
    tour.db().commit()
    tour.journaliser("donnees_telechargees", utilisateur_id=archive["utilisateur_id"], nom=pseudo, detail="par le lien reçu par e-mail")
    return envoyer(open(chemin, "rb"), pseudo)


# ============================================================
# 7. Côté administrateur : renvoyer le lien, effacer tout de suite
# ============================================================
def membre_ferme_ou_erreur(membre_id):
    """(cible, None) si le membre est fermé et que l'administrateur a le droit de le supprimer, sinon (None, réponse)."""
    cible, erreur = san.preparer(membre_id, "supprimer")
    if erreur:
        return None, erreur
    if not compte_ferme(membre_id):
        return None, (jsonify({"erreur": "Ce compte n'est pas en cours de suppression."}), 409)
    return cible, None


@donnees.post("/api/admin/membres/<int:membre_id>/renvoyer-lien")
@api_admin_requise
def api_renvoyer_lien(membre_id):
    cible, erreur = membre_ferme_ou_erreur(membre_id)
    if erreur:
        return erreur
    if not cible["email"]:
        return jsonify({"erreur": "Ce compte n'a pas d'adresse e-mail : le lien ne peut pas être envoyé."}), 400
    base = ouvrir_base()
    try:
        archive = archive_du_compte(base, membre_id)
        if archive is None:
            return jsonify({"erreur": "L'archive de ce compte est introuvable."}), 404
        envoye = nouveau_lien(base, membre_id, cible["nom_utilisateur"], cible["email"], archive["expire_le"], request.host_url)
    finally:
        base.close()
    tour.journaliser("lien_donnees_renvoye", cible_type="membre", cible_id=membre_id, detail=cible["nom_utilisateur"])
    return jsonify({"ok": True, "email": envoye})


@donnees.post("/api/admin/membres/<int:membre_id>/effacer")
@api_admin_requise
def api_effacer_maintenant(membre_id):
    donnees_json = tour.lire_json(request)
    cible, erreur = membre_ferme_ou_erreur(membre_id)
    if erreur:
        return erreur
    if donnees_json.get("confirmation") != cible["nom_utilisateur"]:
        return jsonify({"erreur": "Retape exactement le pseudo du membre pour confirmer."}), 400
    refus = san.verifier_mot_de_passe(g.membre_admin, donnees_json)
    if refus:
        return refus
    purger_compte(membre_id)
    # Pas de cible_id : le numéro du compte effacé peut être réattribué à un futur inscrit.
    tour.journaliser("compte_efface_maintenant", detail=cible["nom_utilisateur"])
    return jsonify({"ok": True})


# ============================================================
# 8. Branchement sur l'application (une ligne dans app.py)
# ============================================================
def enregistrer_donnees(application):
    """À appeler une fois dans app.py, APRÈS enregistrer_sanctions et enregistrer_signalements : crée les tables,
    ajoute les nouvelles actions au journal, branche la fermeture de compte sur le bouton « Supprimer le compte »,
    efface les comptes dont les 30 jours sont passés et active les routes ci-dessus."""
    tour.CATALOGUE.update(NOUVELLES_ACTIONS)
    creer_tables()
    san.FERMER_COMPTE = fermer_compte
    application.register_blueprint(donnees)
    with application.app_context():
        try:
            purger_les_comptes_expires()
        except Exception as erreur:  # un souci ici ne doit jamais empêcher le site de démarrer
            tour.signaler_erreur(erreur)
            