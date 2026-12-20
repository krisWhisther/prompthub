"""PromptHub : les signalements et la modération des groupes (étape 1c de la tour de contrôle).

Ce module s'ajoute au reste sans le réécrire : il importe les outils de admin.py (base de données,
journal), de sanctions.py (droits, mot de passe, e-mails) et de messagerie.py (groupes), et s'active
avec une seule ligne dans app.py (voir enregistrer_signalements tout en bas).

Ce qu'il fait :
- un membre SIGNALE un prompt, une vidéo, un commentaire, un profil, un message privé, une
  conversation privée, un groupe de discussion, ou « autre chose » (un problème libre). Il choisit une
  règle (celles de regles.py) et peut ajouter un message ;
- au moment du signalement, une COPIE de ce qui est signalé est gardée (c'est la preuve : l'auteur peut
  supprimer son contenu ensuite). Pour un message privé, une conversation ou un groupe, la copie
  contient la conversation entière (les 500 derniers messages que le signaleur pouvait lire).
  Les messages privés ne sont JAMAIS lus autrement : l'équipe ne voit que ce qui a été signalé, chaque
  consultation est écrite dans le journal, et la copie est effacée 90 jours après la décision ;
- l'équipe traite les signalements dans la FILE de la tour de contrôle : classer sans suite, ou agir (les
  sanctions de sanctions.py sont réutilisées : avertir, restreindre, suspendre, bannir, retirer un
  contenu) ; pour un commentaire : le supprimer ; pour un groupe : le GELER (on peut lire mais plus
  écrire), le DISSOUDRE (propriétaire seulement) ou AVERTIR ses administrateurs (un vrai avertissement,
  avec des instructions) ;
- le membre qui a signalé reçoit une seule notification de remerciement quand l'équipe a décidé (traité ou classé : le même
  message dans les deux cas, il ne connaît jamais la décision) ; elle mène à /assistance/signalements/<n> (assistance.py) ;
- elle affiche aussi les AVIS donnés par les membres dans leur tableau de bord (table avis_moderation).

Attention pour la mise en ligne (phase 6) : comme la messagerie, l'information « ce groupe est gelé »
est poussée en direct seulement aux connexions du processus Python courant (la base, elle, est partagée).
"""

import json
import secrets
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import Blueprint, g, jsonify, request, send_from_directory, session

import admin as tour
import messagerie as msg
import regles
import sanctions as san
from admin import api_admin_requise

signal = Blueprint("signal", __name__)

DOSSIER_PREUVES = Path(__file__).resolve().parent / "televersements" / "signalements"

LIBELLES_OBJETS = {
    "prompt": "Prompt",
    "video": "Vidéo",
    "commentaire": "Commentaire",
    "profil": "Profil",
    "message": "Message",
    "conversation": "Conversation privée",
    "groupe": "Groupe de discussion",
    "autre": "Autre problème",
}
OBJETS_PRIVES = ("message", "conversation", "groupe")

DETAILS_MAX = 500
DETAILS_MIN_AUTRE = 10
SIGNALEMENTS_PAR_JOUR = 10
MESSAGES_COPIES_MAX = 500
IMAGES_COPIEES_MAX = 12
CONSERVATION_JOURS = 90
PAR_PAGE = 20

DECISIONS = {
    "sans_suite": "Classé sans suite",
    "avertissement": "Avertissement",
    "restriction": "Restriction",
    "suspension": "Suspension",
    "bannissement": "Bannissement",
    "contenu_retire": "Contenu supprimé",
    "commentaire_supprime": "Commentaire supprimé",
    "groupe_gele": "Groupe gelé",
    "groupe_degele": "Groupe dégelé",
    "groupe_dissous": "Groupe dissous",
    "groupe_averti": "Administrateurs du groupe avertis",
}

NOUVELLES_ACTIONS = {
    "signalement_cree": ("compte", "info", "a envoyé un signalement"),
    "signalement_consulte": ("admin", "info", "a consulté les éléments d'un signalement"),
    "signalement_classe": ("admin", "info", "a classé un signalement sans suite"),
    "commentaire_modere": ("admin", "attention", "a supprimé un commentaire signalé"),
    "groupe_gele": ("admin", "attention", "a gelé un groupe de discussion"),
    "groupe_degele": ("admin", "info", "a dégelé un groupe de discussion"),
    "groupe_dissous": ("admin", "alerte", "a dissous un groupe de discussion"),
    "groupe_averti": ("admin", "attention", "a averti les administrateurs d'un groupe"),
}

# Les routes de la messagerie qui écrivent dans un groupe gelé, et celles qui lisent un groupe dissous.
ECRITURES_REFUSEES_SI_GELE = ("messagerie.envoyer_message", "messagerie.ajouter_membres", "messagerie.renommer_groupe")


class ErreurSignalement(Exception):
    def __init__(self, message, statut=400):
        super().__init__(message)
        self.message = message
        self.statut = statut


# ============================================================
# 1. Les tables
# ============================================================
def creer_tables():
    connexion = sqlite3.connect(tour.CHEMIN_BASE, isolation_level=None)
    try:
        # signalements : une ligne par signalement.
        # objet / objet_id : ce qui est signalé (prompt, video, commentaire, profil, message, conversation, groupe,
        #   autre) et son numéro. cible_id / cible_nom : le membre concerné (l'auteur du contenu, l'autre
        #   personne d'une conversation privée), vide pour un groupe ou un problème libre.
        # conversation_id : pour un message, une conversation ou un groupe.
        # resume : une ligne pour la file (titre du prompt, début du message...).
        # preuve : la copie (JSON) prise au moment du signalement ; vidée 90 jours après la décision pour
        #   les messages privés.
        # statut : ouvert, traite (une mesure a été prise) ou classe (sans suite).
        # actions : la liste (JSON) de tout ce que l'équipe a fait. L'équipe peut continuer d'agir après la
        #   première décision (par exemple geler un groupe puis avertir ses administrateurs).
        connexion.executescript(
            """
            CREATE TABLE IF NOT EXISTS signalements (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                signaleur_id    INTEGER,
                signaleur_nom   TEXT    NOT NULL,
                objet           TEXT    NOT NULL,
                objet_id        INTEGER,
                cible_id        INTEGER,
                cible_nom       TEXT,
                conversation_id INTEGER,
                motif_cle       TEXT    NOT NULL,
                details         TEXT,
                resume          TEXT,
                preuve          TEXT,
                statut          TEXT    NOT NULL DEFAULT 'ouvert' CHECK (statut IN ('ouvert', 'traite', 'classe')),
                decision        TEXT,
                note            TEXT,
                decide_par_nom  TEXT,
                decide_le       TEXT,
                sanction_id     INTEGER,
                actions         TEXT,
                cree_le         TEXT    NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_signalements_statut ON signalements(statut, id);
            CREATE INDEX IF NOT EXISTS idx_signalements_objet ON signalements(objet, objet_id, statut);
            """
        )
        # Un groupe gelé (on peut lire, plus écrire) ou dissous : deux colonnes de plus dans conversations.
        colonnes = {ligne[1] for ligne in connexion.execute("PRAGMA table_info(conversations)")}
        for colonne in ("gele_le", "gele_motif", "gele_par", "dissous_le"):
            if colonne not in colonnes:
                connexion.execute(f"ALTER TABLE conversations ADD COLUMN {colonne} TEXT")
    finally:
        connexion.close()


# ============================================================
# 2. Petits outils
# ============================================================
def membre_requis(vue):
    @wraps(vue)
    def route(*args, **kwargs):
        if "utilisateur_id" not in session:
            return jsonify({"erreur": "Connecte-toi pour continuer."}), 401
        return vue(*args, **kwargs)

    return route


def court(texte, taille=90):
    texte = " ".join(str(texte or "").split())
    return texte if len(texte) <= taille else texte[: taille - 1].rstrip() + "…"


# Une phrase d'exemple sous chaque règle, dans la fenêtre « Signaler » (les textes complets des règles sont trop longs pour cela).
EXEMPLES_MOTIFS = {
    "regles": "Un autre comportement qui ne respecte pas les règles générales de la communauté.",
    "spam": "Publicité répétée, contenu trompeur, liens douteux, messages en masse.",
    "harcelement": "Insultes, moqueries, menaces, acharnement contre un membre.",
    "contenu": "Contenu choquant, violent, sexuel ou qui met quelqu'un en danger.",
    "usurpation": "Quelqu'un se fait passer pour une autre personne ou pour l'équipe.",
    "fraude": "Arnaque, tentative de tromper des membres ou de détourner le site.",
    "droits_auteur": "Contenu copié ou publié sans l'accord de son auteur.",
    "vie_privee": "Informations personnelles exposées, ou propos qui rabaissent publiquement une personne.",
    "autre": "Un problème qui ne rentre dans aucune des autres cases.",
}


def motifs_pour_la_page():
    resultat = []
    for cle, libelle in san.MOTIFS.items():
        regle = regles.REGLES.get(cle, {})
        resultat.append({"cle": cle, "libelle": regle.get("titre") or libelle, "resume": EXEMPLES_MOTIFS.get(cle) or regle.get("court", "")})
    return resultat


def json_ou_vide(texte):
    if not texte:
        return None
    try:
        return json.loads(texte)
    except ValueError:
        return None


def entier(valeur):
    return valeur if isinstance(valeur, int) and not isinstance(valeur, bool) else None


# ============================================================
# 3. La copie de ce qui est signalé (la preuve)
# ============================================================
def copier_messages(db, conversation_id, depuis_id):
    """Les 500 derniers messages que le signaleur pouvait lire, du plus ancien au plus récent. Les images
    récentes sont copiées à part : si l'auteur supprime son message ensuite, la preuve reste."""
    lignes = db.execute(
        "SELECT m.id, m.auteur_id, m.contenu, m.image, m.supprime, m.cree_le, u.nom_utilisateur AS auteur "
        "FROM messages m JOIN utilisateurs u ON u.id = m.auteur_id "
        "WHERE m.conversation_id = ? AND m.id > ? ORDER BY m.id DESC LIMIT ?",
        (conversation_id, depuis_id, MESSAGES_COPIES_MAX),
    ).fetchall()
    messages = []
    images = 0
    for ligne in lignes:  # du plus récent au plus ancien : les images récentes d'abord
        copie = None
        if ligne["image"] and not ligne["supprime"] and images < IMAGES_COPIEES_MAX:
            source = san.DOSSIER_IMAGES / ligne["image"]
            if source.is_file() and source.resolve().parent == san.DOSSIER_IMAGES.resolve():
                DOSSIER_PREUVES.mkdir(parents=True, exist_ok=True)
                copie = secrets.token_hex(12) + source.suffix.lower()
                shutil.copyfile(source, DOSSIER_PREUVES / copie)
                images += 1
        messages.append(
            {
                "id": ligne["id"],
                "auteur_id": ligne["auteur_id"],
                "auteur": ligne["auteur"],
                "contenu": "" if ligne["supprime"] else ligne["contenu"],
                "supprime": bool(ligne["supprime"]),
                "a_image": bool(ligne["image"]) and not ligne["supprime"],
                "copie_image": copie,
                "cree_le": ligne["cree_le"],
            }
        )
    messages.reverse()
    return messages


def infos_conversation(db, conversation_id):
    conversation = db.execute(
        "SELECT id, type, titre, cree_par, cree_le, gele_le, dissous_le FROM conversations WHERE id = ?", (conversation_id,)
    ).fetchone()
    membres = db.execute(
        "SELECT u.id, u.nom_utilisateur, m.role FROM membres_conversation m JOIN utilisateurs u ON u.id = m.utilisateur_id "
        "WHERE m.conversation_id = ? ORDER BY m.rejoint_le, u.nom_utilisateur",
        (conversation_id,),
    ).fetchall()
    return conversation, [{"id": m["id"], "nom": m["nom_utilisateur"], "role": m["role"]} for m in membres]


def preparer_preuve(db, objet, objet_id, moi, pseudo, details):
    """Vérifie que le membre peut voir ce qu'il signale et prend la copie. Renvoie un dictionnaire :
    cible_id, cible_nom, conversation_id, resume, preuve. Lève ErreurSignalement sinon."""
    resultat = {"cible_id": None, "cible_nom": None, "conversation_id": None, "resume": "", "preuve": {}}

    if objet == "prompt":
        ligne = db.execute(
            "SELECT p.id, p.titre, p.contenu, p.categorie, p.auteur_id, p.cree_le, u.nom_utilisateur AS auteur "
            "FROM prompts p LEFT JOIN utilisateurs u ON u.id = p.auteur_id WHERE p.id = ?",
            (objet_id,),
        ).fetchone()
        if ligne is None:
            raise ErreurSignalement("Ce prompt n'existe plus.", 404)
        tags = [t["nom"] for t in db.execute("SELECT t.nom FROM tags t JOIN prompts_tags pt ON pt.tag_id = t.id WHERE pt.prompt_id = ?", (objet_id,))]
        resultat.update(
            cible_id=ligne["auteur_id"], cible_nom=ligne["auteur"], resume=ligne["titre"],
            preuve={"titre": ligne["titre"], "texte": ligne["contenu"], "categorie": ligne["categorie"], "tags": tags, "cree_le": ligne["cree_le"]},
        )
    elif objet == "video":
        ligne = db.execute(
            "SELECT v.id, v.utilisateur_id, v.titre, v.description, v.url, v.cree_le, u.nom_utilisateur AS auteur "
            "FROM videos_espace v JOIN utilisateurs u ON u.id = v.utilisateur_id WHERE v.id = ?",
            (objet_id,),
        ).fetchone()
        if ligne is None:
            raise ErreurSignalement("Cette vidéo n'existe plus.", 404)
        resultat.update(
            cible_id=ligne["utilisateur_id"], cible_nom=ligne["auteur"], resume=ligne["titre"],
            preuve={"titre": ligne["titre"], "texte": ligne["description"], "url": ligne["url"], "cree_le": ligne["cree_le"]},
        )
    elif objet == "commentaire":
        ligne = db.execute(
            "SELECT c.id, c.contenu, c.utilisateur_id, c.prompt_id, c.cree_le, u.nom_utilisateur AS auteur, p.titre AS prompt "
            "FROM commentaires c JOIN utilisateurs u ON u.id = c.utilisateur_id LEFT JOIN prompts p ON p.id = c.prompt_id WHERE c.id = ?",
            (objet_id,),
        ).fetchone()
        if ligne is None:
            raise ErreurSignalement("Ce commentaire n'existe plus.", 404)
        resultat.update(
            cible_id=ligne["utilisateur_id"], cible_nom=ligne["auteur"], resume=court(ligne["contenu"]),
            preuve={"texte": ligne["contenu"], "prompt_id": ligne["prompt_id"], "prompt_titre": ligne["prompt"], "cree_le": ligne["cree_le"]},
        )
    elif objet == "profil":
        ligne = db.execute("SELECT id, nom_utilisateur, est_admin, cree_le FROM utilisateurs WHERE id = ? AND supprime_le IS NULL", (objet_id,)).fetchone()
        if ligne is None:
            raise ErreurSignalement("Ce membre n'existe plus.", 404)
        profil = db.execute("SELECT donnees FROM profils_espace WHERE utilisateur_id = ?", (objet_id,)).fetchone()
        prompts = db.execute("SELECT COUNT(*) AS n FROM prompts WHERE auteur_id = ?", (objet_id,)).fetchone()["n"]
        resultat.update(
            cible_id=ligne["id"], cible_nom=ligne["nom_utilisateur"], resume="Profil de " + ligne["nom_utilisateur"],
            preuve={"pseudo": ligne["nom_utilisateur"], "membre_depuis": ligne["cree_le"], "prompts": prompts, "a_propos": json_ou_vide(profil["donnees"]) if profil else None},
        )
    elif objet in ("message", "conversation", "groupe"):
        if objet == "message":
            ligne = db.execute(
                "SELECT m.id, m.conversation_id, m.auteur_id, m.contenu, m.supprime, u.nom_utilisateur AS auteur "
                "FROM messages m JOIN utilisateurs u ON u.id = m.auteur_id WHERE m.id = ?",
                (objet_id,),
            ).fetchone()
            if ligne is None or ligne["supprime"]:
                raise ErreurSignalement("Ce message n'existe plus.", 404)
            conversation_id = ligne["conversation_id"]
        else:
            conversation_id = objet_id
        appartenance = msg.trouver_appartenance(conversation_id, moi, db) if db.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() else None
        if appartenance is None:
            raise ErreurSignalement("Conversation introuvable.", 404)
        if objet == "message" and ligne["id"] <= appartenance["depuis_message_id"]:
            raise ErreurSignalement("Ce message n'existe plus.", 404)
        conversation, membres = infos_conversation(db, conversation_id)
        if objet == "groupe" and conversation["type"] != "groupe":
            raise ErreurSignalement("Ce n'est pas un groupe de discussion.", 400)
        if objet == "conversation" and conversation["type"] != "prive":
            raise ErreurSignalement("Ce n'est pas une conversation privée.", 400)
        if conversation["dissous_le"]:
            raise ErreurSignalement("Cette conversation n'existe plus.", 404)
        resultat["conversation_id"] = conversation_id
        preuve = {
            "conversation": {"id": conversation_id, "type": conversation["type"], "titre": conversation["titre"], "cree_le": conversation["cree_le"], "membres": membres},
            "messages": copier_messages(db, conversation_id, appartenance["depuis_message_id"]),
            "message_vise": objet_id if objet == "message" else None,
        }
        if conversation["type"] == "prive":
            autre = next((m for m in membres if m["id"] != moi), None)
            if autre:
                resultat["cible_id"], resultat["cible_nom"] = autre["id"], autre["nom"]
        if objet == "message":
            # La personne à sanctionner est l'auteur du message signalé.
            resultat["cible_id"], resultat["cible_nom"] = ligne["auteur_id"], ligne["auteur"]
            resultat["resume"] = court(ligne["contenu"]) or "Message avec une image"
        elif objet == "conversation":
            resultat["resume"] = "Conversation privée avec " + (resultat["cible_nom"] or "un membre")
        else:
            resultat["resume"] = "Groupe « " + court(conversation["titre"], 60) + " »"
        resultat["preuve"] = preuve
    elif objet == "autre":
        if len(details) < DETAILS_MIN_AUTRE:
            raise ErreurSignalement(f"Décris le problème en au moins {DETAILS_MIN_AUTRE} caractères.", 400)
        if pseudo:
            ligne = db.execute("SELECT id, nom_utilisateur FROM utilisateurs WHERE nom_utilisateur = ? COLLATE NOCASE", (pseudo,)).fetchone()
            if ligne is not None:
                resultat["cible_id"], resultat["cible_nom"] = ligne["id"], ligne["nom_utilisateur"]
        resultat["resume"] = court(details)
        resultat["preuve"] = {"pseudo_indique": pseudo or None}
    else:
        raise ErreurSignalement("On ne peut pas signaler cela.", 400)

    if resultat["cible_id"] is not None and resultat["cible_id"] == moi:
        raise ErreurSignalement("Tu ne peux pas te signaler toi-même.", 400)
    return resultat


# ============================================================
# 4. Côté membre : signaler
# ============================================================
@signal.get("/api/signalements/motifs")
@membre_requis
def api_motifs():
    return jsonify({"motifs": motifs_pour_la_page(), "details_max": DETAILS_MAX, "details_min_autre": DETAILS_MIN_AUTRE})


@signal.post("/api/signalements")
@membre_requis
def api_signaler():
    donnees = tour.lire_json(request)
    objet = donnees.get("objet")
    if objet not in LIBELLES_OBJETS:
        return jsonify({"erreur": "On ne peut pas signaler cela."}), 400
    objet_id = entier(donnees.get("objet_id"))
    if objet != "autre" and objet_id is None:
        return jsonify({"erreur": "Il manque ce qu'il faut signaler."}), 400
    motif_cle = donnees.get("motif")
    if motif_cle not in san.MOTIFS:
        return jsonify({"erreur": "Choisis la règle qui n'est pas respectée."}), 400
    details = str(donnees.get("details") or "").strip()
    if len(details) > DETAILS_MAX:
        return jsonify({"erreur": f"Ton message fait {DETAILS_MAX} caractères au maximum."}), 400
    pseudo = str(donnees.get("pseudo") or "").strip()[:60]

    db = tour.db()
    moi = session["utilisateur_id"]
    debut_du_jour = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    deja = db.execute("SELECT COUNT(*) AS n FROM signalements WHERE signaleur_id = ? AND cree_le >= ?", (moi, debut_du_jour)).fetchone()["n"]
    if deja >= SIGNALEMENTS_PAR_JOUR:
        return jsonify({"erreur": f"Tu as déjà envoyé {SIGNALEMENTS_PAR_JOUR} signalements aujourd'hui. Réessaie demain."}), 429
    if objet != "autre" and db.execute(
        "SELECT 1 FROM signalements WHERE signaleur_id = ? AND objet = ? AND objet_id = ? AND statut = 'ouvert'", (moi, objet, objet_id)
    ).fetchone():
        return jsonify({"erreur": "Tu as déjà signalé cela : l'équipe va l'examiner."}), 409

    try:
        preuve = preparer_preuve(db, objet, objet_id, moi, pseudo, details)
    except ErreurSignalement as erreur:
        return jsonify({"erreur": erreur.message}), erreur.statut

    curseur = db.execute(
        "INSERT INTO signalements (signaleur_id, signaleur_nom, objet, objet_id, cible_id, cible_nom, conversation_id, motif_cle, details, resume, preuve, cree_le) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            moi, session.get("nom_utilisateur") or "?", objet, objet_id, preuve["cible_id"], preuve["cible_nom"], preuve["conversation_id"],
            motif_cle, details or None, preuve["resume"], json.dumps(preuve["preuve"], ensure_ascii=False), tour.maintenant(),
        ),
    )
    db.commit()
    tour.journaliser("signalement_cree", cible_type="signalement", cible_id=curseur.lastrowid, detail=f"{LIBELLES_OBJETS[objet]} : {san.MOTIFS[motif_cle]}")
    return jsonify({"ok": True, "message": "Merci. Ton signalement a été transmis à l'équipe de PromptHub, qui va l'examiner avec attention."}), 201


# ============================================================
# 5. Côté équipe : la file, le détail, la décision
# ============================================================
def compter_ouverts(db):
    return db.execute(
        "SELECT COUNT(*) AS n FROM signalements r WHERE r.statut = 'ouvert' AND "
        "(r.objet = 'autre' OR r.id = (SELECT MIN(x.id) FROM signalements x WHERE x.statut = 'ouvert' AND x.objet = r.objet AND x.objet_id IS r.objet_id))"
    ).fetchone()["n"]


def ligne_de_file(ligne, nombre):
    return {
        "id": ligne["id"],
        "objet": ligne["objet"],
        "objet_libelle": LIBELLES_OBJETS[ligne["objet"]],
        "resume": ligne["resume"],
        "motif_cle": ligne["motif_cle"],
        "motif": san.MOTIFS.get(ligne["motif_cle"], ligne["motif_cle"]),
        "cible_id": ligne["cible_id"],
        "cible_nom": ligne["cible_nom"],
        "signaleur_nom": ligne["signaleur_nom"],
        "nombre": nombre,
        "statut": ligne["statut"],
        "decision": DECISIONS.get(ligne["decision"], ligne["decision"]),
        "decide_par_nom": ligne["decide_par_nom"],
        "decide_le": ligne["decide_le"],
        "cree_le": ligne["cree_le"],
    }


@signal.get("/api/admin/signalements")
@api_admin_requise
def api_file():
    purger_preuves()
    db = tour.db()
    statut = request.args.get("statut", "ouvert")
    page = max(1, entier_arg(request.args.get("page"), 1))
    if statut == "ouvert":
        condition = (
            "r.statut = 'ouvert' AND (r.objet = 'autre' OR r.id = (SELECT MIN(x.id) FROM signalements x "
            "WHERE x.statut = 'ouvert' AND x.objet = r.objet AND x.objet_id IS r.objet_id))"
        )
        ordre = "r.id ASC"
    else:
        condition = "r.statut != 'ouvert'"
        ordre = "r.decide_le DESC, r.id DESC"
    total = db.execute(f"SELECT COUNT(*) AS n FROM signalements r WHERE {condition}").fetchone()["n"]
    lignes = db.execute(
        f"SELECT r.* FROM signalements r WHERE {condition} ORDER BY {ordre} LIMIT ? OFFSET ?", (PAR_PAGE, (page - 1) * PAR_PAGE)
    ).fetchall()
    elements = []
    for ligne in lignes:
        nombre = 1
        if statut == "ouvert" and ligne["objet"] != "autre":
            nombre = db.execute(
                "SELECT COUNT(*) AS n FROM signalements WHERE statut = 'ouvert' AND objet = ? AND objet_id IS ?", (ligne["objet"], ligne["objet_id"])
            ).fetchone()["n"]
        elements.append(ligne_de_file(ligne, nombre))
    return jsonify({"signalements": elements, "total": total, "page": page, "par_page": PAR_PAGE})


def entier_arg(texte, defaut):
    try:
        return int(texte)
    except (TypeError, ValueError):
        return defaut


@signal.get("/api/admin/signalements/compteur")
@api_admin_requise
def api_compteur():
    return jsonify({"ouverts": compter_ouverts(tour.db())})


def signalement_ou_404(signalement_id):
    return tour.db().execute("SELECT * FROM signalements WHERE id = ?", (signalement_id,)).fetchone()


def infos_cible(ligne):
    """Le membre concerné, vu par l'administrateur connecté : son rôle, son état, ce qu'on peut faire."""
    if ligne["cible_id"] is None:
        return None
    cible = san.trouver_cible(ligne["cible_id"])
    if cible is None:
        return {"id": ligne["cible_id"], "nom": ligne["cible_nom"], "existe": False}
    droits, raison = san.droits_sur(g.membre_admin, cible)
    bloquante = san.sanction_bloquante(cible["id"])
    return {
        "id": cible["id"],
        "nom": cible["nom_utilisateur"],
        "existe": True,
        "role": tour.role_de(cible),
        "etat": bloquante["type"] if bloquante is not None else "actif",
        "droits": droits,
        "raison": raison,
    }


def infos_groupe(ligne):
    if ligne["conversation_id"] is None:
        return None
    db = tour.db()
    existe = db.execute("SELECT 1 FROM conversations WHERE id = ?", (ligne["conversation_id"],)).fetchone()
    if not existe:
        return None
    conversation, membres = infos_conversation(db, ligne["conversation_id"])
    if conversation["type"] != "groupe":
        return None
    administrateurs = []
    for membre in membres:
        if membre["role"] != "admin":
            continue
        cible = san.trouver_cible(membre["id"])
        droits, _ = san.droits_sur(g.membre_admin, cible) if cible is not None else ({"avertir": False}, "")
        administrateurs.append({"id": membre["id"], "nom": membre["nom"], "peut_avertir": bool(droits["avertir"])})
    return {
        "id": conversation["id"],
        "titre": conversation["titre"],
        "gele_le": conversation["gele_le"],
        "dissous_le": conversation["dissous_le"],
        "membres": len(membres),
        "administrateurs": administrateurs,
        "peut_dissoudre": tour.role_de(g.membre_admin) == "proprietaire",
    }


def contenu_retirable(ligne):
    """Le prompt ou la vidéo signalé(e), s'il (elle) existe encore et que l'équipe peut le (la) retirer."""
    if ligne["objet"] not in ("prompt", "video") or ligne["cible_id"] is None or ligne["objet_id"] is None:
        return None
    if san.copie_du_contenu(ligne["objet"], ligne["objet_id"], ligne["cible_id"]) is None:
        return None
    return {"objet": ligne["objet"], "id": ligne["objet_id"]}


@signal.get("/api/admin/signalements/<int:signalement_id>")
@api_admin_requise
def api_detail(signalement_id):
    ligne = signalement_ou_404(signalement_id)
    if ligne is None:
        return jsonify({"erreur": "Signalement introuvable."}), 404
    db = tour.db()
    # Une consultation = une ouverture de la page ; le simple rafraîchissement après une action (?rafraichir=1) n'est pas noté.
    if ligne["objet"] in OBJETS_PRIVES and request.args.get("rafraichir") != "1":
        tour.journaliser("signalement_consulte", cible_type="signalement", cible_id=ligne["id"], detail=f"{LIBELLES_OBJETS[ligne['objet']]} signalé par {ligne['signaleur_nom']}")
    memes = db.execute(
        "SELECT id, signaleur_nom, motif_cle, details, cree_le, statut FROM signalements WHERE id = ? OR (objet != 'autre' AND objet = ? AND objet_id IS ?) ORDER BY id",
        (ligne["id"], ligne["objet"], ligne["objet_id"]),
    ).fetchall()
    stats = db.execute(
        "SELECT COUNT(*) AS total, SUM(CASE WHEN statut = 'classe' THEN 1 ELSE 0 END) AS classes FROM signalements WHERE signaleur_id IS ? AND id != ?",
        (ligne["signaleur_id"], ligne["id"]),
    ).fetchone()
    preuve = json_ou_vide(ligne["preuve"])
    commentaire_existe = ligne["objet"] == "commentaire" and db.execute("SELECT 1 FROM commentaires WHERE id = ?", (ligne["objet_id"],)).fetchone() is not None
    resume = ligne_de_file(ligne, len(memes))
    resume.update(
        {
            "details": ligne["details"],
            "note": ligne["note"],
            "sanction_id": ligne["sanction_id"],
            "actions": json_ou_vide(ligne["actions"]) or [],
            "preuve_effacee": preuve is None and ligne["objet"] in OBJETS_PRIVES,
        }
    )
    return jsonify(
        {
            "signalement": resume,
            "memes": [
                {"id": m["id"], "signaleur_nom": m["signaleur_nom"], "motif": san.MOTIFS.get(m["motif_cle"], m["motif_cle"]), "details": m["details"], "cree_le": m["cree_le"], "statut": m["statut"]}
                for m in memes
            ],
            "signaleur": {"nom": ligne["signaleur_nom"], "autres": stats["total"] or 0, "classes": stats["classes"] or 0},
            "preuve": preuve,
            "cible": infos_cible(ligne),
            "groupe": infos_groupe(ligne),
            "contenu": contenu_retirable(ligne),
            "commentaire_existe": commentaire_existe,
            "motifs": motifs_pour_la_page(),
            "limites": {"message": [san.MESSAGE_MIN, san.MESSAGE_MAX]},
        }
    )


def noter_action(signalement, decision, detail, sanction_id=None):
    """Écrit une action de l'équipe dans le signalement (et dans ceux, ouverts, qui concernent la même
    chose). Le premier signalement traité est clos : les signaleurs sont remerciés une seule fois."""
    db = tour.db()
    acteur = g.membre_admin
    maintenant = tour.maintenant()
    if signalement["objet"] == "autre":
        lignes = [signalement]
    else:
        lignes = db.execute(
            "SELECT * FROM signalements WHERE id = ? OR (statut = 'ouvert' AND objet = ? AND objet_id IS ?)",
            (signalement["id"], signalement["objet"], signalement["objet_id"]),
        ).fetchall()
    action = {"le": maintenant, "par": acteur["nom_utilisateur"], "decision": decision, "libelle": DECISIONS.get(decision, decision), "detail": detail, "sanction_id": sanction_id}
    for ligne in lignes:
        actions = json_ou_vide(ligne["actions"]) or []
        actions.append(action)
        if ligne["statut"] == "ouvert":
            statut = "classe" if decision == "sans_suite" else "traite"
            db.execute(
                "UPDATE signalements SET statut = ?, decision = ?, decide_par_nom = ?, decide_le = ?, sanction_id = ?, actions = ?, note = COALESCE(?, note) WHERE id = ?",
                (statut, decision, acteur["nom_utilisateur"], maintenant, sanction_id, json.dumps(actions, ensure_ascii=False), detail if decision == "sans_suite" and detail else None, ligne["id"]),
            )
        else:
            db.execute("UPDATE signalements SET actions = ? WHERE id = ?", (json.dumps(actions, ensure_ascii=False), ligne["id"]))
    db.commit()


def clore_apres_sanction(signalement_id, decision, sanction_id):
    """Appelée par sanctions.py quand une sanction vient d'un signalement (signalement_id dans la requête)."""
    ligne = signalement_ou_404(signalement_id)
    if ligne is None:
        return
    noter_action(ligne, decision, "", sanction_id)


@signal.post("/api/admin/signalements/<int:signalement_id>/classer")
@api_admin_requise
def api_classer(signalement_id):
    ligne = signalement_ou_404(signalement_id)
    if ligne is None:
        return jsonify({"erreur": "Signalement introuvable."}), 404
    if ligne["statut"] != "ouvert":
        return jsonify({"erreur": "Ce signalement est déjà traité."}), 409
    donnees = tour.lire_json(request)
    note = str(donnees.get("note") or "").strip()[:300]
    noter_action(ligne, "sans_suite", note)
    tour.journaliser("signalement_classe", cible_type="signalement", cible_id=ligne["id"], detail=f"{LIBELLES_OBJETS[ligne['objet']]} : {ligne['resume']}")
    return jsonify({"ok": True})


@signal.post("/api/admin/signalements/<int:signalement_id>/commentaire/supprimer")
@api_admin_requise
def api_supprimer_commentaire(signalement_id):
    ligne = signalement_ou_404(signalement_id)
    if ligne is None or ligne["objet"] != "commentaire":
        return jsonify({"erreur": "Signalement introuvable."}), 404
    db = tour.db()
    commentaire = db.execute("SELECT id, utilisateur_id, contenu FROM commentaires WHERE id = ?", (ligne["objet_id"],)).fetchone()
    if commentaire is None:
        return jsonify({"erreur": "Ce commentaire n'existe plus."}), 404
    donnees = tour.lire_json(request)
    prevenir = bool(donnees.get("prevenir"))
    sanction_id = None
    if prevenir:
        cible = san.trouver_cible(commentaire["utilisateur_id"])
        if cible is None:
            return jsonify({"erreur": "L'auteur n'existe plus."}), 404
        droits, raison = san.droits_sur(g.membre_admin, cible)
        if not droits["avertir"]:
            return jsonify({"erreur": raison or "Tu n'as pas le droit d'avertir ce membre."}), 403
        motif_cle = donnees.get("motif") if donnees.get("motif") in san.MOTIFS else ligne["motif_cle"]
        message = san.texte_propre(donnees.get("message"), san.MESSAGE_MIN, san.MESSAGE_MAX)
        if message is None:
            return jsonify({"erreur": f"Écris un message de {san.MESSAGE_MIN} à {san.MESSAGE_MAX} caractères : le membre le lira."}), 400
        sanction_id = creer_avertissement(cible, motif_cle, message, "commentaire")
    db.execute("DELETE FROM votes_commentaires WHERE commentaire_id = ?", (commentaire["id"],))
    db.execute("DELETE FROM commentaires WHERE id = ?", (commentaire["id"],))
    db.commit()
    tour.journaliser("commentaire_modere", cible_type="signalement", cible_id=ligne["id"], detail=court(commentaire["contenu"], 80))
    noter_action(ligne, "commentaire_supprime", "avec avertissement" if prevenir else "", sanction_id)
    return jsonify({"ok": True})


def creer_avertissement(cible, motif_cle, message, objet=None):
    """Un vrai avertissement (fenêtre « J'ai compris », notification, e-mail), comme celui de la fiche du
    membre. Renvoie le numéro de la sanction."""
    db = tour.db()
    acteur = g.membre_admin
    motif = san.MOTIFS[motif_cle]
    curseur = db.execute(
        "INSERT INTO sanctions (utilisateur_id, nom_utilisateur, type, motif, message, par_id, par_nom, cree_le, motif_cle, objet) "
        "VALUES (?, ?, 'avertissement', ?, ?, ?, ?, ?, ?, ?)",
        (cible["id"], cible["nom_utilisateur"], motif, message, acteur["id"], acteur["nom_utilisateur"], tour.maintenant(), motif_cle, objet),
    )
    sanction_id = curseur.lastrowid
    db.commit()
    envoye = san.prevenir_par_email(
        cible["email"], "Avertissement sur ton compte PromptHub", san.texte_email("avertissement", cible["nom_utilisateur"], motif, message, None)
    )
    db.execute("UPDATE sanctions SET email_envoye = ? WHERE id = ?", (envoye, sanction_id))
    db.commit()
    tour.journaliser("sanction_avertissement", cible_type="membre", cible_id=cible["id"], detail=f"{cible['nom_utilisateur']} : {motif}")
    return sanction_id


# ---------- Les groupes ----------
def groupe_du_signalement(ligne):
    if ligne is None or ligne["conversation_id"] is None:
        return None, (jsonify({"erreur": "Ce signalement ne concerne pas un groupe."}), 400)
    conversation = tour.db().execute("SELECT id, type, titre, gele_le, dissous_le FROM conversations WHERE id = ?", (ligne["conversation_id"],)).fetchone()
    if conversation is None or conversation["type"] != "groupe":
        return None, (jsonify({"erreur": "Ce groupe n'existe plus."}), 404)
    return conversation, None


@signal.post("/api/admin/signalements/<int:signalement_id>/groupe")
@api_admin_requise
def api_groupe(signalement_id):
    ligne = signalement_ou_404(signalement_id)
    if ligne is None:
        return jsonify({"erreur": "Signalement introuvable."}), 404
    conversation, erreur = groupe_du_signalement(ligne)
    if erreur:
        return erreur
    donnees = tour.lire_json(request)
    action = donnees.get("action")
    if action not in ("geler", "degeler", "dissoudre", "avertir"):
        return jsonify({"erreur": "Action inconnue."}), 400
    acteur = g.membre_admin
    db = tour.db()
    titre = conversation["titre"] or "Sans titre"
    destinataires = msg.membres_de(conversation["id"], db)

    if action == "avertir":
        choisis = donnees.get("membres")
        if not isinstance(choisis, list) or not choisis or any(entier(m) is None for m in choisis):
            return jsonify({"erreur": "Choisis au moins un administrateur du groupe à avertir."}), 400
        motif_cle = donnees.get("motif")
        if motif_cle not in san.MOTIFS:
            return jsonify({"erreur": "Choisis un motif."}), 400
        message = san.texte_propre(donnees.get("message"), san.MESSAGE_MIN, san.MESSAGE_MAX)
        if message is None:
            return jsonify({"erreur": f"Écris un message de {san.MESSAGE_MIN} à {san.MESSAGE_MAX} caractères : les administrateurs le liront."}), 400
        administrateurs = {
            m["utilisateur_id"] for m in db.execute("SELECT utilisateur_id FROM membres_conversation WHERE conversation_id = ? AND role = 'admin'", (conversation["id"],))
        }
        cibles = []
        for membre_id in choisis:
            cible = san.trouver_cible(membre_id)
            if membre_id not in administrateurs or cible is None:
                return jsonify({"erreur": "Seuls les administrateurs du groupe peuvent être avertis ici."}), 400
            droits, raison = san.droits_sur(acteur, cible)
            if not droits["avertir"]:
                return jsonify({"erreur": f"{cible['nom_utilisateur']} : {raison or 'tu ne peux pas avertir ce membre.'}"}), 403
            cibles.append(cible)
        numeros = [creer_avertissement(cible, motif_cle, message, "groupe") for cible in cibles]
        noms = ", ".join(c["nom_utilisateur"] for c in cibles)
        tour.journaliser("groupe_averti", cible_type="signalement", cible_id=ligne["id"], detail=f"Groupe « {titre[:60]} » : {noms}")
        noter_action(ligne, "groupe_averti", noms, numeros[0])
        return jsonify({"ok": True})

    if action == "degeler":
        if not conversation["gele_le"]:
            return jsonify({"erreur": "Ce groupe n'est pas gelé."}), 409
        db.execute("UPDATE conversations SET gele_le = NULL, gele_motif = NULL, gele_par = NULL WHERE id = ?", (conversation["id"],))
        db.commit()
        msg.notifier_conversation(conversation["id"], destinataires, db)
        tour.journaliser("groupe_degele", cible_type="signalement", cible_id=ligne["id"], detail=f"Groupe « {titre[:60]} »")
        noter_action(ligne, "groupe_degele", "")
        return jsonify({"ok": True})

    if conversation["dissous_le"]:
        return jsonify({"erreur": "Ce groupe est déjà dissous."}), 409
    if action == "dissoudre" and tour.role_de(acteur) != "proprietaire":
        return jsonify({"erreur": "Seul le propriétaire du site peut dissoudre un groupe."}), 403
    if action == "geler" and conversation["gele_le"]:
        return jsonify({"erreur": "Ce groupe est déjà gelé."}), 409
    refus = san.verifier_mot_de_passe(acteur, donnees)
    if refus:
        return refus
    raison = str(donnees.get("message") or "").strip()[:300]
    if action == "geler":
        db.execute("UPDATE conversations SET gele_le = ?, gele_motif = ?, gele_par = ? WHERE id = ?", (tour.maintenant(), raison or None, acteur["nom_utilisateur"], conversation["id"]))
        db.commit()
        msg.notifier_conversation(conversation["id"], destinataires, db)
        tour.journaliser("groupe_gele", cible_type="signalement", cible_id=ligne["id"], detail=f"Groupe « {titre[:60]} »")
        noter_action(ligne, "groupe_gele", raison)
    else:
        db.execute("UPDATE conversations SET dissous_le = ? WHERE id = ?", (tour.maintenant(), conversation["id"]))
        db.commit()
        for membre_id in destinataires:
            msg.envoyer_a(membre_id, {"type": "conversation_quittee", "conversation_id": conversation["id"]})
        tour.journaliser("groupe_dissous", cible_type="signalement", cible_id=ligne["id"], detail=f"Groupe « {titre[:60]} »")
        noter_action(ligne, "groupe_dissous", raison)
    return jsonify({"ok": True})


# ---------- Les images de la preuve ----------
@signal.get("/api/admin/signalements/<int:signalement_id>/image/<nom>")
@api_admin_requise
def api_image_preuve(signalement_id, nom):
    ligne = signalement_ou_404(signalement_id)
    preuve = json_ou_vide(ligne["preuve"]) if ligne is not None else None
    # Seules les images de la copie de CE signalement sont servies (le nom vient de la base, pas de la requête).
    noms = {m.get("copie_image") for m in (preuve or {}).get("messages", [])}
    if nom not in noms or (DOSSIER_PREUVES / nom).resolve().parent != DOSSIER_PREUVES.resolve():
        return jsonify({"erreur": "Image introuvable."}), 404
    reponse = send_from_directory(DOSSIER_PREUVES, nom, max_age=0)
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Cache-Control"] = "private, no-store"
    return reponse


# ---------- Les avis du tableau de bord ----------
@signal.get("/api/admin/avis")
@api_admin_requise
def api_avis():
    db = tour.db()
    page = max(1, entier_arg(request.args.get("page"), 1))
    resume = db.execute("SELECT COUNT(*) AS n, AVG(note) AS moyenne FROM avis_moderation").fetchone()
    repartition = {ligne["note"]: ligne["n"] for ligne in db.execute("SELECT note, COUNT(*) AS n FROM avis_moderation GROUP BY note")}
    lignes = db.execute(
        "SELECT a.id, a.note, a.commentaire, a.cree_le, a.sanction_id, s.type AS sanction_type, s.nom_utilisateur AS membre "
        "FROM avis_moderation a LEFT JOIN sanctions s ON s.id = a.sanction_id ORDER BY a.id DESC LIMIT ? OFFSET ?",
        (PAR_PAGE, (page - 1) * PAR_PAGE),
    ).fetchall()
    return jsonify(
        {
            "total": resume["n"],
            "moyenne": round(resume["moyenne"], 1) if resume["moyenne"] is not None else None,
            "repartition": {str(note): repartition.get(note, 0) for note in range(1, 6)},
            "avis": [dict(ligne) for ligne in lignes],
            "page": page,
            "par_page": PAR_PAGE,
        }
    )


# ============================================================
# 6. Les groupes gelés ou dissous : le garde
# ============================================================
@signal.before_app_request
def garde_des_groupes():
    """Un groupe dissous n'existe plus (404) ; un groupe gelé se lit mais ne reçoit plus rien."""
    endpoint = request.endpoint or ""
    if not endpoint.startswith("messagerie.") or not request.view_args or "conversation_id" not in request.view_args:
        return None
    ligne = tour.db().execute(
        "SELECT gele_le, dissous_le FROM conversations WHERE id = ?", (request.view_args["conversation_id"],)
    ).fetchone()
    if ligne is None:
        return None
    if ligne["dissous_le"]:
        return jsonify({"erreur": "Conversation introuvable."}), 404
    if ligne["gele_le"] and endpoint in ECRITURES_REFUSEES_SI_GELE:
        return jsonify({"erreur": "Ce groupe est gelé par l'équipe PromptHub : tu peux lire les messages, mais plus en écrire.", "gele": True}), 423
    return None


# ============================================================
# 7. Ménage : les copies de messages privés ne sont pas gardées
# ============================================================
def purger_preuves():
    """Efface la copie des messages privés (et des images copiées) 90 jours après la décision. Le signalement
    lui-même (règle, décision, dates) reste dans l'historique."""
    limite = (datetime.now(timezone.utc) - timedelta(days=CONSERVATION_JOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    db = tour.db()
    lignes = db.execute(
        "SELECT id, preuve FROM signalements WHERE statut != 'ouvert' AND decide_le < ? AND preuve IS NOT NULL "
        "AND objet IN ('message', 'conversation', 'groupe')",
        (limite,),
    ).fetchall()
    for ligne in lignes:
        preuve = json_ou_vide(ligne["preuve"]) or {}
        for message in preuve.get("messages", []):
            if message.get("copie_image"):
                try:
                    (DOSSIER_PREUVES / message["copie_image"]).unlink()
                except OSError:
                    pass
        db.execute("UPDATE signalements SET preuve = NULL WHERE id = ?", (ligne["id"],))
    if lignes:
        db.commit()


# ============================================================
# 8. Mise en route (appelée depuis app.py)
# ============================================================
def enregistrer_signalements(application):
    """À appeler une fois dans app.py, APRÈS enregistrer_sanctions et installer_messagerie."""
    tour.CATALOGUE.update(NOUVELLES_ACTIONS)
    creer_tables()
    san.RAPPEL_SIGNALEMENT = clore_apres_sanction
    application.register_blueprint(signal)
    with application.app_context():
        purger_preuves()
        