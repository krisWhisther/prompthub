"""PromptHub : la messagerie (conversations privées et de groupe, en temps réel).

Tout ce qui concerne la messagerie vit dans ce fichier, pour ne pas alourdir app.py :
app.py n'a besoin que d'une ligne pour l'activer (voir installer_messagerie tout en
bas, appelée depuis app.py).

Comment ça marche :
- Les ACTIONS (envoyer un message, créer un groupe, marquer comme lu...) passent par
  des routes HTTP classiques, comme le reste du site : en cas d'erreur, le serveur
  répond clairement ("Tu n'es pas membre de cette conversation.").
- Les NOUVEAUTÉS arrivent instantanément par un WebSocket : une connexion qui reste
  ouverte entre le navigateur et le serveur, et par laquelle le serveur peut pousser un
  événement ("nouveau message", "lu", "en train d'écrire...") sans que le navigateur
  ait à demander (voir flux_messagerie plus bas).

Attention pour la mise en ligne (phase 6) : la liste des connexions ouvertes
(connexions) vit en mémoire dans UN seul processus Python. Il faudra donc lancer le
site avec un seul processus (plusieurs threads, mais pas plusieurs workers), sinon un
message envoyé depuis un processus n'arriverait pas aux membres connectés à un autre.
"""

import json
import secrets
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse

from flask import Blueprint, g, jsonify, redirect, render_template, request, send_from_directory, session, url_for
from flask_sock import Sock

DOSSIER = Path(__file__).resolve().parent
CHEMIN_BASE = DOSSIER / "prompthub.db"
DOSSIER_IMAGES = DOSSIER / "televersements" / "messages"

LONGUEUR_MAX_MESSAGE = 2000
TAILLE_MAX_IMAGE = 5 * 1024 * 1024
MEMBRES_MAX_GROUPE = 50
MESSAGES_PAR_PAGE = 30
RESULTATS_MAX_ANNUAIRE = 40
# Anti-spam : au plus 15 messages toutes les 10 secondes par membre.
ENVOIS_MAX = 15
FENETRE_ENVOIS_SECONDES = 10

messagerie = Blueprint("messagerie", __name__)
sock = Sock()


# ---------- Base de données et petits outils ----------
def get_db():
    """Ouvre la base une seule fois par requête (comme get_db dans app.py)."""
    if "db_messagerie" not in g:
        g.db_messagerie = sqlite3.connect(CHEMIN_BASE, timeout=10)
        g.db_messagerie.row_factory = sqlite3.Row
    return g.db_messagerie


@messagerie.teardown_app_request
def fermer_db(erreur=None):
    db = g.pop("db_messagerie", None)
    if db is not None:
        db.close()


def connexion_requise(vue):
    """Décorateur : bloque une route si personne n'est connecté (comme dans app.py)."""

    @wraps(vue)
    def route_protegee(*args, **kwargs):
        if "utilisateur_id" not in session:
            return jsonify({"erreur": "Connecte-toi pour continuer."}), 401
        return vue(*args, **kwargs)

    return route_protegee


def maintenant():
    """L'heure actuelle en UTC, au format "2026-11-22T20:03:00Z"."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def nettoyer(valeur):
    """Renvoie le texte sans espaces autour, ou '' si ce n'est pas du texte."""
    return valeur.strip() if isinstance(valeur, str) else ""


def entier_ou_none(valeur):
    """Transforme "12" en 12 ; renvoie None si ce n'est pas un nombre entier."""
    if isinstance(valeur, bool):
        return None
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None


def liste_d_ids(valeur):
    """Nettoie une liste d'identifiants reçue du navigateur : nombres entiers, sans doublon."""
    if not isinstance(valeur, list):
        return []
    ids = []
    for element in valeur:
        identifiant = entier_ou_none(element)
        if identifiant is not None and identifiant not in ids:
            ids.append(identifiant)
    return ids


def lire_donnees_requete():
    """Les données envoyées : un formulaire (quand une image est jointe) ou du JSON."""
    if request.mimetype in ("multipart/form-data", "application/x-www-form-urlencoded"):
        return request.form
    donnees = request.get_json(silent=True)
    return donnees if isinstance(donnees, dict) else {}


# Anti-spam : les heures d'envoi récentes de chaque membre (voir envoi_autorise).
envois_recents = {}
verrou_envois = threading.Lock()


def envoi_autorise(utilisateur_id):
    """Faux si le membre vient d'envoyer trop de messages d'affilée."""
    instant = time.monotonic()
    with verrou_envois:
        file = envois_recents.setdefault(utilisateur_id, deque())
        while file and instant - file[0] > FENETRE_ENVOIS_SECONDES:
            file.popleft()
        if len(file) >= ENVOIS_MAX:
            return False
        file.append(instant)
        return True


@messagerie.app_errorhandler(413)
def fichier_trop_lourd(erreur):
    return jsonify({"erreur": "Fichier trop volumineux (5 Mo maximum pour une image)."}), 413


# ---------- Connexions en direct (WebSocket) ----------
# connexions : pour chaque membre connecté, ses connexions ouvertes (une par onglet).
# Chaque connexion a son verrou : deux threads ne doivent pas écrire en même temps
# sur le même WebSocket.
connexions = {}
verrou_connexions = threading.Lock()


def ajouter_connexion(utilisateur_id, ws, verrou):
    """Enregistre une connexion. Renvoie True s'il s'agit de la première du membre."""
    with verrou_connexions:
        existantes = connexions.setdefault(utilisateur_id, {})
        premiere = len(existantes) == 0
        existantes[ws] = verrou
        return premiere


def retirer_connexion(utilisateur_id, ws):
    """Retire une connexion. Renvoie True si c'était la dernière du membre."""
    with verrou_connexions:
        existantes = connexions.get(utilisateur_id)
        if not existantes or ws not in existantes:
            return False
        del existantes[ws]
        if not existantes:
            del connexions[utilisateur_id]
            return True
        return False


def est_en_ligne(utilisateur_id):
    with verrou_connexions:
        return bool(connexions.get(utilisateur_id))


def envoyer_a(utilisateur_id, evenement):
    """Pousse un événement (un dictionnaire) à tous les onglets ouverts d'un membre."""
    texte = json.dumps(evenement)
    with verrou_connexions:
        cibles = list(connexions.get(utilisateur_id, {}).items())

    for ws, verrou in cibles:
        try:
            with verrou:
                ws.send(texte)
        except Exception:
            # Connexion déjà fermée : on l'oublie, le navigateur se reconnectera.
            retirer_connexion(utilisateur_id, ws)


def diffuser(utilisateurs_ids, evenement):
    for utilisateur_id in set(utilisateurs_ids):
        envoyer_a(utilisateur_id, evenement)


# ---------- Conversations : accès et mise en forme ----------
def trouver_appartenance(conversation_id, utilisateur_id, db):
    """La ligne qui prouve que ce membre fait partie de la conversation (ou None)."""
    return db.execute(
        "SELECT role, depuis_message_id FROM membres_conversation "
        "WHERE conversation_id = ? AND utilisateur_id = ?",
        (conversation_id, utilisateur_id),
    ).fetchone()


def membres_de(conversation_id, db):
    lignes = db.execute(
        "SELECT utilisateur_id FROM membres_conversation WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchall()
    return [ligne["utilisateur_id"] for ligne in lignes]


def apercu_message(contenu, image, supprime):
    """Le petit texte affiché sous le nom d'une conversation dans la liste."""
    if supprime:
        return "Message supprimé"
    if contenu:
        return " ".join(contenu.split())[:80]
    return "📷 Photo" if image else ""


def membre_en_dict(ligne):
    return {
        "id": ligne["id"],
        "nom_utilisateur": ligne["nom_utilisateur"],
        "est_admin": bool(ligne["est_admin"]),
        "role": ligne["role"],
        "en_ligne": est_en_ligne(ligne["id"]),
        "derniere_vue": ligne["derniere_vue"],
    }


def conversation_en_dict(conversation_id, utilisateur_id, db):
    """Tout ce que la page de messagerie doit savoir d'une conversation, vue par ce
    membre : ses participants, le dernier message (qu'il a le droit de voir) et le
    nombre de messages qu'il n'a pas encore lus."""
    conversation = db.execute(
        "SELECT id, type, titre, cree_par, activite_le, gele_le FROM conversations WHERE id = ?",
        (conversation_id,),
    ).fetchone()
    appartenance = trouver_appartenance(conversation_id, utilisateur_id, db)

    membres = db.execute(
        "SELECT utilisateurs.id, utilisateurs.nom_utilisateur, utilisateurs.est_admin, "
        "utilisateurs.derniere_vue, membres_conversation.role "
        "FROM membres_conversation JOIN utilisateurs ON utilisateurs.id = membres_conversation.utilisateur_id "
        "WHERE membres_conversation.conversation_id = ? "
        "ORDER BY membres_conversation.rejoint_le, utilisateurs.nom_utilisateur",
        (conversation_id,),
    ).fetchall()

    dernier = db.execute(
        "SELECT messages.id, messages.auteur_id, messages.contenu, messages.image, messages.supprime, "
        "messages.cree_le, utilisateurs.nom_utilisateur AS auteur "
        "FROM messages JOIN utilisateurs ON utilisateurs.id = messages.auteur_id "
        "WHERE messages.conversation_id = ? AND messages.id > ? "
        "ORDER BY messages.id DESC LIMIT 1",
        (conversation_id, appartenance["depuis_message_id"]),
    ).fetchone()

    non_lus = db.execute(
        "SELECT COUNT(*) AS nombre FROM accuses_messages "
        "WHERE conversation_id = ? AND utilisateur_id = ? AND lu_le IS NULL",
        (conversation_id, utilisateur_id),
    ).fetchone()["nombre"]

    return {
        "id": conversation["id"],
        "type": conversation["type"],
        "titre": conversation["titre"],
        "cree_par": conversation["cree_par"],
        "activite_le": conversation["activite_le"],
        # Gelé par l'équipe (signalements.py) : on peut lire, plus écrire.
        "gelee": bool(conversation["gele_le"]),
        "mon_role": appartenance["role"],
        "membres": [membre_en_dict(membre) for membre in membres],
        "dernier_message": None
        if dernier is None
        else {
            "id": dernier["id"],
            "auteur_id": dernier["auteur_id"],
            "auteur": dernier["auteur"],
            "apercu": apercu_message(dernier["contenu"], dernier["image"], dernier["supprime"]),
            "cree_le": dernier["cree_le"],
        },
        "non_lus": non_lus,
    }


def notifier_conversation(conversation_id, destinataires, db):
    """Envoie à chaque destinataire la version à jour de la conversation (nouveau groupe,
    membre ajouté, titre changé...). Chacun reçoit SA version : le nombre de non-lus
    n'est pas le même pour tout le monde."""
    for utilisateur_id in destinataires:
        envoyer_a(
            utilisateur_id,
            {"type": "conversation", "conversation": conversation_en_dict(conversation_id, utilisateur_id, db)},
        )


# ---------- Messages : mise en forme et images ----------
REQUETE_MESSAGES = (
    "SELECT messages.id, messages.conversation_id, messages.auteur_id, messages.contenu, messages.image, "
    "messages.prompt_id, messages.supprime, messages.cree_le, "
    "utilisateurs.nom_utilisateur AS auteur, prompts.titre AS prompt_titre "
    "FROM messages JOIN utilisateurs ON utilisateurs.id = messages.auteur_id "
    "LEFT JOIN prompts ON prompts.id = messages.prompt_id "
)


def messages_en_dicts(lignes, utilisateur_id, db):
    """Transforme des lignes de messages en dictionnaires pour la page. Pour MES messages
    seulement, on y joint les accusés de chaque destinataire (remis ? lu ? à quelle
    heure ?), de quoi afficher les coches et la fenêtre "Infos du message"."""
    ids_miens = [ligne["id"] for ligne in lignes if ligne["auteur_id"] == utilisateur_id]
    accuses = {}
    if ids_miens:
        marques = ",".join("?" * len(ids_miens))
        for accuse in db.execute(
            "SELECT message_id, utilisateur_id, livre_le, lu_le FROM accuses_messages "
            f"WHERE message_id IN ({marques})",
            ids_miens,
        ):
            accuses.setdefault(accuse["message_id"], []).append(
                {"utilisateur_id": accuse["utilisateur_id"], "livre_le": accuse["livre_le"], "lu_le": accuse["lu_le"]}
            )

    resultat = []
    for ligne in lignes:
        supprime = bool(ligne["supprime"])
        prompt = None
        if ligne["prompt_id"] is not None and not supprime:
            # prompt_titre vaut None si le prompt a été supprimé depuis : la page
            # affichera alors "Prompt supprimé".
            prompt = {"id": ligne["prompt_id"], "titre": ligne["prompt_titre"]}

        resultat.append(
            {
                "id": ligne["id"],
                "conversation_id": ligne["conversation_id"],
                "auteur_id": ligne["auteur_id"],
                "auteur": ligne["auteur"],
                "contenu": "" if supprime else ligne["contenu"],
                "a_image": bool(ligne["image"]) and not supprime,
                "prompt": prompt,
                "supprime": supprime,
                "cree_le": ligne["cree_le"],
                "accuses": accuses.get(ligne["id"], []) if ligne["auteur_id"] == utilisateur_id else None,
            }
        )
    return resultat


def detecter_extension_image(octets):
    """Reconnaît une vraie image d'après ses premiers octets (et non d'après le nom du
    fichier, que n'importe qui peut falsifier). Renvoie l'extension, ou None."""
    if octets.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if octets.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if octets[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if octets[:4] == b"RIFF" and octets[8:12] == b"WEBP":
        return ".webp"
    return None


def enregistrer_image(fichier):
    """Enregistre l'image jointe dans televersements/messages/ sous un nom aléatoire.
    Renvoie (nom_du_fichier, erreur) : erreur vaut None si tout va bien."""
    octets = fichier.stream.read(TAILLE_MAX_IMAGE + 1)
    if len(octets) > TAILLE_MAX_IMAGE:
        return None, "L'image est trop lourde (5 Mo maximum)."

    extension = detecter_extension_image(octets)
    if extension is None:
        return None, "Format d'image non accepté (PNG, JPEG, GIF ou WebP)."

    DOSSIER_IMAGES.mkdir(parents=True, exist_ok=True)
    nom = secrets.token_hex(16) + extension
    (DOSSIER_IMAGES / nom).write_bytes(octets)
    return nom, None


# ---------- Pages ----------
@messagerie.get("/messagerie")
def page_messagerie():
    """La messagerie est réservée aux membres connectés (comme la bibliothèque)."""
    if "utilisateur_id" not in session:
        return redirect(url_for("page_connexion"))
    return render_template("messagerie.html")


@messagerie.get("/membre/<int:membre_id>")
def page_profil(membre_id):
    """Le profil public d'un membre : la page demande ensuite ses infos à l'API."""
    if "utilisateur_id" not in session:
        return redirect(url_for("page_connexion"))
    return render_template("profil.html", membre_id=membre_id)


# ---------- API : conversations ----------
@messagerie.get("/api/conversations")
@connexion_requise
def lister_conversations():
    """Mes conversations, la plus récente en haut. Une conversation privée qu'on m'a
    ouverte mais où personne n'a encore rien écrit reste invisible pour moi : elle
    n'apparaît chez moi qu'au premier message (comme sur WhatsApp)."""
    utilisateur_id = session["utilisateur_id"]
    db = get_db()
    lignes = db.execute(
        "SELECT conversations.id FROM conversations "
        "JOIN membres_conversation ON membres_conversation.conversation_id = conversations.id "
        "WHERE membres_conversation.utilisateur_id = ? AND conversations.dissous_le IS NULL "
        "AND (conversations.type = 'groupe' OR conversations.cree_par = ? "
        "OR EXISTS (SELECT 1 FROM messages WHERE messages.conversation_id = conversations.id)) "
        "ORDER BY conversations.activite_le DESC, conversations.id DESC",
        (utilisateur_id, utilisateur_id),
    ).fetchall()
    return jsonify([conversation_en_dict(ligne["id"], utilisateur_id, db) for ligne in lignes])


@messagerie.get("/api/conversations/<int:conversation_id>")
@connexion_requise
def detail_conversation(conversation_id):
    db = get_db()
    if trouver_appartenance(conversation_id, session["utilisateur_id"], db) is None:
        return jsonify({"erreur": "Conversation introuvable."}), 404
    return jsonify(conversation_en_dict(conversation_id, session["utilisateur_id"], db))


@messagerie.post("/api/conversations/prive")
@connexion_requise
def ouvrir_conversation_privee():
    """Ouvre la conversation privée avec un membre, en la créant si elle n'existe pas
    encore (cliquer deux fois sur "Message" ramène donc à la même conversation)."""
    utilisateur_id = session["utilisateur_id"]
    donnees = request.get_json(silent=True)
    autre_id = entier_ou_none(donnees.get("utilisateur_id")) if isinstance(donnees, dict) else None

    if autre_id is None:
        return jsonify({"erreur": "Données invalides."}), 400
    if autre_id == utilisateur_id:
        return jsonify({"erreur": "Tu ne peux pas t'écrire à toi-même."}), 400

    db = get_db()
    if db.execute("SELECT 1 FROM utilisateurs WHERE id = ? AND supprime_le IS NULL", (autre_id,)).fetchone() is None:
        return jsonify({"erreur": "Ce membre n'existe pas."}), 404

    cle = f"{min(utilisateur_id, autre_id)}-{max(utilisateur_id, autre_id)}"
    existante = db.execute("SELECT id FROM conversations WHERE cle_privee = ?", (cle,)).fetchone()
    nouvelle = existante is None

    if nouvelle:
        instant = maintenant()
        try:
            curseur = db.execute(
                "INSERT INTO conversations (type, cle_privee, cree_par, cree_le, activite_le) "
                "VALUES ('prive', ?, ?, ?, ?)",
                (cle, utilisateur_id, instant, instant),
            )
            conversation_id = curseur.lastrowid
            for membre_id in (utilisateur_id, autre_id):
                db.execute(
                    "INSERT INTO membres_conversation (conversation_id, utilisateur_id, rejoint_le) VALUES (?, ?, ?)",
                    (conversation_id, membre_id, instant),
                )
            db.commit()
        except sqlite3.IntegrityError:
            # Quelqu'un vient de la créer à l'instant : on prend la sienne.
            db.rollback()
            existante = db.execute("SELECT id FROM conversations WHERE cle_privee = ?", (cle,)).fetchone()
            conversation_id = existante["id"]
            nouvelle = False
    else:
        conversation_id = existante["id"]

    return jsonify({"conversation": conversation_en_dict(conversation_id, utilisateur_id, db), "nouvelle": nouvelle})


@messagerie.post("/api/conversations/groupe")
@connexion_requise
def creer_groupe():
    utilisateur_id = session["utilisateur_id"]
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    titre = nettoyer(donnees.get("titre"))
    if not 2 <= len(titre) <= 60:
        return jsonify({"erreur": "Le nom du groupe doit faire entre 2 et 60 caractères."}), 400

    autres = [identifiant for identifiant in liste_d_ids(donnees.get("membres")) if identifiant != utilisateur_id]
    if not autres:
        return jsonify({"erreur": "Choisis au moins un autre membre."}), 400
    if len(autres) + 1 > MEMBRES_MAX_GROUPE:
        return jsonify({"erreur": f"Un groupe peut compter {MEMBRES_MAX_GROUPE} membres au maximum."}), 400

    db = get_db()
    marques = ",".join("?" * len(autres))
    existants = db.execute(f"SELECT id FROM utilisateurs WHERE id IN ({marques}) AND supprime_le IS NULL", autres).fetchall()
    if len(existants) != len(autres):
        return jsonify({"erreur": "Un des membres choisis n'existe pas."}), 400

    instant = maintenant()
    curseur = db.execute(
        "INSERT INTO conversations (type, titre, cree_par, cree_le, activite_le) VALUES ('groupe', ?, ?, ?, ?)",
        (titre, utilisateur_id, instant, instant),
    )
    conversation_id = curseur.lastrowid
    db.execute(
        "INSERT INTO membres_conversation (conversation_id, utilisateur_id, role, rejoint_le) "
        "VALUES (?, ?, 'admin', ?)",
        (conversation_id, utilisateur_id, instant),
    )
    for membre_id in autres:
        db.execute(
            "INSERT INTO membres_conversation (conversation_id, utilisateur_id, rejoint_le) VALUES (?, ?, ?)",
            (conversation_id, membre_id, instant),
        )
    db.commit()

    notifier_conversation(conversation_id, autres, db)
    return jsonify(conversation_en_dict(conversation_id, utilisateur_id, db)), 201


def charger_groupe_administre(conversation_id, db):
    """Vérifie que la conversation est un groupe dont le membre connecté est administrateur.
    Renvoie (None, réponse_d_erreur) sinon."""
    appartenance = trouver_appartenance(conversation_id, session["utilisateur_id"], db)
    if appartenance is None:
        return None, (jsonify({"erreur": "Conversation introuvable."}), 404)

    conversation = db.execute("SELECT type FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if conversation["type"] != "groupe":
        return None, (jsonify({"erreur": "Cette action concerne seulement les groupes."}), 400)
    if appartenance["role"] != "admin":
        return None, (jsonify({"erreur": "Seul un administrateur du groupe peut faire ça."}), 403)
    return appartenance, None


@messagerie.patch("/api/conversations/<int:conversation_id>")
@connexion_requise
def renommer_groupe(conversation_id):
    db = get_db()
    appartenance, erreur = charger_groupe_administre(conversation_id, db)
    if erreur:
        return erreur

    donnees = request.get_json(silent=True)
    titre = nettoyer(donnees.get("titre")) if isinstance(donnees, dict) else ""
    if not 2 <= len(titre) <= 60:
        return jsonify({"erreur": "Le nom du groupe doit faire entre 2 et 60 caractères."}), 400

    db.execute("UPDATE conversations SET titre = ? WHERE id = ?", (titre, conversation_id))
    db.commit()

    notifier_conversation(conversation_id, membres_de(conversation_id, db), db)
    return jsonify(conversation_en_dict(conversation_id, session["utilisateur_id"], db))


@messagerie.post("/api/conversations/<int:conversation_id>/membres")
@connexion_requise
def ajouter_membres(conversation_id):
    db = get_db()
    appartenance, erreur = charger_groupe_administre(conversation_id, db)
    if erreur:
        return erreur

    donnees = request.get_json(silent=True)
    demandes = liste_d_ids(donnees.get("membres")) if isinstance(donnees, dict) else []
    deja = set(membres_de(conversation_id, db))
    nouveaux = [identifiant for identifiant in demandes if identifiant not in deja]
    if not nouveaux:
        return jsonify({"erreur": "Choisis au moins un nouveau membre."}), 400
    if len(deja) + len(nouveaux) > MEMBRES_MAX_GROUPE:
        return jsonify({"erreur": f"Un groupe peut compter {MEMBRES_MAX_GROUPE} membres au maximum."}), 400

    marques = ",".join("?" * len(nouveaux))
    existants = db.execute(f"SELECT id FROM utilisateurs WHERE id IN ({marques}) AND supprime_le IS NULL", nouveaux).fetchall()
    if len(existants) != len(nouveaux):
        return jsonify({"erreur": "Un des membres choisis n'existe pas."}), 400

    # Les nouveaux ne verront que les messages écrits à partir de maintenant.
    dernier_id = db.execute(
        "SELECT COALESCE(MAX(id), 0) AS dernier FROM messages WHERE conversation_id = ?", (conversation_id,)
    ).fetchone()["dernier"]
    instant = maintenant()
    for membre_id in nouveaux:
        db.execute(
            "INSERT INTO membres_conversation (conversation_id, utilisateur_id, depuis_message_id, rejoint_le) "
            "VALUES (?, ?, ?, ?)",
            (conversation_id, membre_id, dernier_id, instant),
        )
    db.commit()

    notifier_conversation(conversation_id, membres_de(conversation_id, db), db)
    return jsonify(conversation_en_dict(conversation_id, session["utilisateur_id"], db))


@messagerie.delete("/api/conversations/<int:conversation_id>/membres/<int:membre_id>")
@connexion_requise
def retirer_membre(conversation_id, membre_id):
    """Quitter un groupe (membre_id = soi-même) ou en retirer quelqu'un (administrateur)."""
    utilisateur_id = session["utilisateur_id"]
    db = get_db()

    appartenance = trouver_appartenance(conversation_id, utilisateur_id, db)
    if appartenance is None:
        return jsonify({"erreur": "Conversation introuvable."}), 404

    conversation = db.execute("SELECT type FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if conversation["type"] != "groupe":
        return jsonify({"erreur": "On ne quitte pas une conversation privée."}), 400
    if membre_id != utilisateur_id and appartenance["role"] != "admin":
        return jsonify({"erreur": "Seul un administrateur du groupe peut retirer un membre."}), 403
    if trouver_appartenance(conversation_id, membre_id, db) is None:
        return jsonify({"erreur": "Ce membre ne fait pas partie du groupe."}), 404

    db.execute(
        "DELETE FROM membres_conversation WHERE conversation_id = ? AND utilisateur_id = ?",
        (conversation_id, membre_id),
    )
    # Ses accusés disparaissent aussi : sinon un message qu'il n'a jamais lu
    # resterait "non lu par tous" pour toujours chez les autres.
    db.execute(
        "DELETE FROM accuses_messages WHERE conversation_id = ? AND utilisateur_id = ?",
        (conversation_id, membre_id),
    )

    restants = membres_de(conversation_id, db)
    if restants:
        a_un_admin = db.execute(
            "SELECT 1 FROM membres_conversation WHERE conversation_id = ? AND role = 'admin'",
            (conversation_id,),
        ).fetchone()
        if a_un_admin is None:
            # Le dernier administrateur est parti : le membre le plus ancien prend le relais.
            plus_ancien = db.execute(
                "SELECT utilisateur_id FROM membres_conversation WHERE conversation_id = ? "
                "ORDER BY rejoint_le, utilisateur_id LIMIT 1",
                (conversation_id,),
            ).fetchone()
            db.execute(
                "UPDATE membres_conversation SET role = 'admin' WHERE conversation_id = ? AND utilisateur_id = ?",
                (conversation_id, plus_ancien["utilisateur_id"]),
            )
    db.commit()

    envoyer_a(membre_id, {"type": "conversation_quittee", "conversation_id": conversation_id})
    notifier_conversation(conversation_id, restants, db)
    return jsonify({"ok": True})


# ---------- API : messages ----------
@messagerie.get("/api/conversations/<int:conversation_id>/messages")
@connexion_requise
def lister_messages(conversation_id):
    """Les messages d'une conversation, par pages de 30 en remontant dans le temps :
    "avant" = l'id du plus ancien message déjà affiché."""
    utilisateur_id = session["utilisateur_id"]
    db = get_db()
    appartenance = trouver_appartenance(conversation_id, utilisateur_id, db)
    if appartenance is None:
        return jsonify({"erreur": "Conversation introuvable."}), 404

    requete = REQUETE_MESSAGES + "WHERE messages.conversation_id = ? AND messages.id > ?"
    parametres = [conversation_id, appartenance["depuis_message_id"]]

    avant = entier_ou_none(request.args.get("avant"))
    if avant is not None:
        requete += " AND messages.id < ?"
        parametres.append(avant)

    requete += " ORDER BY messages.id DESC LIMIT ?"
    parametres.append(MESSAGES_PAR_PAGE + 1)

    lignes = db.execute(requete, parametres).fetchall()
    il_y_en_a_plus = len(lignes) > MESSAGES_PAR_PAGE
    lignes = list(reversed(lignes[:MESSAGES_PAR_PAGE]))

    return jsonify(
        {"messages": messages_en_dicts(lignes, utilisateur_id, db), "il_y_en_a_plus": il_y_en_a_plus}
    )


@messagerie.post("/api/conversations/<int:conversation_id>/messages")
@connexion_requise
def envoyer_message(conversation_id):
    utilisateur_id = session["utilisateur_id"]
    db = get_db()
    if trouver_appartenance(conversation_id, utilisateur_id, db) is None:
        return jsonify({"erreur": "Conversation introuvable."}), 404
    if not envoi_autorise(utilisateur_id):
        return jsonify({"erreur": "Doucement : tu envoies trop de messages d'affilée."}), 429

    donnees = lire_donnees_requete()
    # Un formulaire envoyé par le navigateur transforme chaque retour à la ligne en
    # "\r\n" : on revient à un simple "\n".
    contenu = nettoyer(donnees.get("contenu")).replace("\r\n", "\n")
    if len(contenu) > LONGUEUR_MAX_MESSAGE:
        return jsonify({"erreur": f"Un message fait {LONGUEUR_MAX_MESSAGE} caractères au maximum."}), 400

    prompt_id = entier_ou_none(donnees.get("prompt_id"))
    if prompt_id is not None and db.execute("SELECT 1 FROM prompts WHERE id = ?", (prompt_id,)).fetchone() is None:
        prompt_id = None

    nom_image = None
    fichier = request.files.get("image")
    if fichier is not None and fichier.filename:
        nom_image, erreur = enregistrer_image(fichier)
        if erreur:
            return jsonify({"erreur": erreur}), 400

    if not contenu and nom_image is None:
        return jsonify({"erreur": "Écris un message ou joins une image."}), 400

    instant = maintenant()
    curseur = db.execute(
        "INSERT INTO messages (conversation_id, auteur_id, contenu, image, prompt_id, cree_le) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (conversation_id, utilisateur_id, contenu, nom_image, prompt_id, instant),
    )
    message_id = curseur.lastrowid

    destinataires = [membre for membre in membres_de(conversation_id, db) if membre != utilisateur_id]
    for destinataire in destinataires:
        db.execute(
            "INSERT INTO accuses_messages (message_id, utilisateur_id, conversation_id) VALUES (?, ?, ?)",
            (message_id, destinataire, conversation_id),
        )
    db.execute("UPDATE conversations SET activite_le = ? WHERE id = ?", (instant, conversation_id))

    # Un destinataire déjà connecté à la messagerie reçoit le message dans la seconde :
    # on le marque "remis" tout de suite.
    connectes = [destinataire for destinataire in destinataires if est_en_ligne(destinataire)]
    for destinataire in connectes:
        db.execute(
            "UPDATE accuses_messages SET livre_le = ? WHERE conversation_id = ? AND utilisateur_id = ? "
            "AND message_id <= ? AND livre_le IS NULL",
            (instant, conversation_id, destinataire, message_id),
        )
    db.commit()

    ligne = db.execute(REQUETE_MESSAGES + "WHERE messages.id = ?", (message_id,)).fetchone()
    pour_auteur = messages_en_dicts([ligne], utilisateur_id, db)[0]
    pour_les_autres = messages_en_dicts([ligne], None, db)[0]

    envoyer_a(utilisateur_id, {"type": "message", "message": pour_auteur})
    diffuser(destinataires, {"type": "message", "message": pour_les_autres})
    for destinataire in connectes:
        envoyer_a(
            utilisateur_id,
            {
                "type": "accuse",
                "conversation_id": conversation_id,
                "utilisateur_id": destinataire,
                "etat": "livre",
                "jusqu_a_id": message_id,
                "le": instant,
            },
        )

    return jsonify(pour_auteur), 201


@messagerie.post("/api/conversations/<int:conversation_id>/lu")
@connexion_requise
def marquer_conversation_lue(conversation_id):
    """Appelé quand le membre regarde la conversation : tous ses messages en attente
    passent à "lu", et les autres membres en sont prévenus (les coches deviennent bleues)."""
    utilisateur_id = session["utilisateur_id"]
    db = get_db()
    if trouver_appartenance(conversation_id, utilisateur_id, db) is None:
        return jsonify({"erreur": "Conversation introuvable."}), 404

    dernier = db.execute(
        "SELECT MAX(message_id) AS dernier FROM accuses_messages "
        "WHERE conversation_id = ? AND utilisateur_id = ? AND lu_le IS NULL",
        (conversation_id, utilisateur_id),
    ).fetchone()["dernier"]

    if dernier is not None:
        instant = maintenant()
        db.execute(
            "UPDATE accuses_messages SET livre_le = COALESCE(livre_le, ?), lu_le = ? "
            "WHERE conversation_id = ? AND utilisateur_id = ? AND lu_le IS NULL",
            (instant, instant, conversation_id, utilisateur_id),
        )
        db.commit()
        # Aussi envoyé à moi-même : mes autres onglets font disparaître leur pastille.
        diffuser(
            membres_de(conversation_id, db),
            {
                "type": "accuse",
                "conversation_id": conversation_id,
                "utilisateur_id": utilisateur_id,
                "etat": "lu",
                "jusqu_a_id": dernier,
                "le": instant,
            },
        )
    return jsonify({"ok": True})


@messagerie.delete("/api/messages/<int:message_id>")
@connexion_requise
def supprimer_message(message_id):
    """Supprime MON message pour tout le monde : il reste dans le fil, vidé, sous la
    forme "Ce message a été supprimé"."""
    utilisateur_id = session["utilisateur_id"]
    db = get_db()
    ligne = db.execute(
        "SELECT conversation_id, auteur_id, image FROM messages WHERE id = ?", (message_id,)
    ).fetchone()
    if ligne is None or trouver_appartenance(ligne["conversation_id"], utilisateur_id, db) is None:
        return jsonify({"erreur": "Message introuvable."}), 404
    if ligne["auteur_id"] != utilisateur_id:
        return jsonify({"erreur": "Tu ne peux supprimer que tes propres messages."}), 403

    db.execute(
        "UPDATE messages SET supprime = 1, contenu = '', image = NULL, prompt_id = NULL WHERE id = ?",
        (message_id,),
    )
    db.commit()

    if ligne["image"]:
        (DOSSIER_IMAGES / ligne["image"]).unlink(missing_ok=True)

    diffuser(
        membres_de(ligne["conversation_id"], db),
        {"type": "message_supprime", "conversation_id": ligne["conversation_id"], "message_id": message_id},
    )
    return jsonify({"ok": True})


@messagerie.get("/api/messages/<int:message_id>/image")
@connexion_requise
def image_du_message(message_id):
    """L'image d'un message. Servie par cette route (et non depuis static/) pour que
    seuls les membres de la conversation puissent la voir."""
    db = get_db()
    ligne = db.execute(
        "SELECT conversation_id, image FROM messages WHERE id = ? AND supprime = 0", (message_id,)
    ).fetchone()
    if ligne is None or not ligne["image"]:
        return jsonify({"erreur": "Image introuvable."}), 404

    appartenance = trouver_appartenance(ligne["conversation_id"], session["utilisateur_id"], db)
    if appartenance is None or message_id <= appartenance["depuis_message_id"]:
        return jsonify({"erreur": "Image introuvable."}), 404

    reponse = send_from_directory(DOSSIER_IMAGES, ligne["image"], max_age=3600)
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Cache-Control"] = "private, max-age=3600"
    return reponse


@messagerie.get("/api/messagerie/non-lus")
def total_non_lus():
    """Le nombre total de messages non lus : sert à la pastille du menu.

    Pas de @connexion_requise ici : la pastille est aussi demandée par l'accueil, que les
    visiteurs voient. Un visiteur a 0 message, et répondre 401 remplirait sa console de
    navigateur d'erreurs rouges pour rien."""
    if "utilisateur_id" not in session:
        return jsonify({"total": 0})
    total = get_db().execute(
        "SELECT COUNT(*) AS nombre FROM accuses_messages WHERE utilisateur_id = ? AND lu_le IS NULL",
        (session["utilisateur_id"],),
    ).fetchone()["nombre"]
    return jsonify({"total": total})


# ---------- API : annuaire et profils des membres ----------
@messagerie.get("/api/membres")
@connexion_requise
def lister_membres():
    """L'annuaire des membres (sans moi), filtré par le début ou un morceau du pseudo."""
    recherche = nettoyer(request.args.get("q"))
    # On neutralise les caractères joker du LIKE : un "_" ou un "%" tapé par le
    # visiteur doit être cherché tel quel.
    motif = "%" + recherche.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"

    lignes = get_db().execute(
        "SELECT id, nom_utilisateur, est_admin, derniere_vue FROM utilisateurs "
        "WHERE id != ? AND supprime_le IS NULL AND nom_utilisateur LIKE ? ESCAPE '\\' "
        "ORDER BY nom_utilisateur COLLATE NOCASE LIMIT ?",
        (session["utilisateur_id"], motif, RESULTATS_MAX_ANNUAIRE),
    ).fetchall()

    return jsonify(
        [
            {
                "id": ligne["id"],
                "nom_utilisateur": ligne["nom_utilisateur"],
                "est_admin": bool(ligne["est_admin"]),
                "en_ligne": est_en_ligne(ligne["id"]),
                "derniere_vue": ligne["derniere_vue"],
            }
            for ligne in lignes
        ]
    )


@messagerie.get("/api/membres/<int:membre_id>")
@connexion_requise
def profil_membre(membre_id):
    """Le profil public d'un membre : seulement ce que n'importe qui peut voir sur
    le site (jamais son e-mail, ni son nom et prénom)."""
    db = get_db()
    membre = db.execute(
        "SELECT id, nom_utilisateur, est_admin, cree_le, derniere_vue FROM utilisateurs WHERE id = ? AND supprime_le IS NULL",
        (membre_id,),
    ).fetchone()
    if membre is None:
        return jsonify({"erreur": "Membre introuvable."}), 404

    nombre_prompts = db.execute(
        "SELECT COUNT(*) AS nombre FROM prompts WHERE auteur_id = ?", (membre_id,)
    ).fetchone()["nombre"]
    favoris_recus = db.execute(
        "SELECT COUNT(*) AS nombre FROM favoris JOIN prompts ON prompts.id = favoris.prompt_id "
        "WHERE prompts.auteur_id = ?",
        (membre_id,),
    ).fetchone()["nombre"]
    notes = db.execute(
        "SELECT COUNT(*) AS nombre, AVG(notes.etoiles) AS moyenne FROM notes "
        "JOIN prompts ON prompts.id = notes.prompt_id WHERE prompts.auteur_id = ?",
        (membre_id,),
    ).fetchone()
    prompts = db.execute(
        "SELECT id, titre, categorie, contenu FROM prompts WHERE auteur_id = ? ORDER BY id DESC LIMIT 30",
        (membre_id,),
    ).fetchall()

    return jsonify(
        {
            "id": membre["id"],
            "nom_utilisateur": membre["nom_utilisateur"],
            "est_admin": bool(membre["est_admin"]),
            "est_moi": membre["id"] == session["utilisateur_id"],
            # cree_le vient de CURRENT_TIMESTAMP ("2026-11-22 20:03:00", en UTC) : on le met
            # au même format que les autres dates de la messagerie.
            "membre_depuis": membre["cree_le"].replace(" ", "T") + "Z",
            "en_ligne": est_en_ligne(membre["id"]),
            "derniere_vue": membre["derniere_vue"],
            "nombre_prompts": nombre_prompts,
            "favoris_recus": favoris_recus,
            "nombre_notes": notes["nombre"],
            "moyenne_etoiles": round(notes["moyenne"], 1) if notes["moyenne"] is not None else None,
            "prompts": [dict(prompt) for prompt in prompts],
        }
    )


# ---------- Le flux en direct (WebSocket) ----------
def origine_autorisee():
    """Refuse un WebSocket ouvert depuis une AUTRE page web que PromptHub : sans ça,
    un site malveillant pourrait ouvrir une connexion avec le compte d'un visiteur
    connecté. (Les navigateurs envoient toujours l'en-tête Origin.)"""
    origine = request.headers.get("Origin")
    if not origine:
        return True
    return urlparse(origine).netloc == request.host


def marquer_remis_a_la_connexion(utilisateur_id, db):
    """Le membre vient de se connecter : tous les messages reçus pendant son absence
    passent à "remis", et leurs auteurs voient leurs coches se doubler."""
    lignes = db.execute(
        "SELECT conversation_id, MAX(message_id) AS dernier FROM accuses_messages "
        "WHERE utilisateur_id = ? AND livre_le IS NULL GROUP BY conversation_id",
        (utilisateur_id,),
    ).fetchall()
    if not lignes:
        return

    instant = maintenant()
    db.execute(
        "UPDATE accuses_messages SET livre_le = ? WHERE utilisateur_id = ? AND livre_le IS NULL",
        (instant, utilisateur_id),
    )
    db.commit()

    for ligne in lignes:
        autres = [membre for membre in membres_de(ligne["conversation_id"], db) if membre != utilisateur_id]
        diffuser(
            autres,
            {
                "type": "accuse",
                "conversation_id": ligne["conversation_id"],
                "utilisateur_id": utilisateur_id,
                "etat": "livre",
                "jusqu_a_id": ligne["dernier"],
                "le": instant,
            },
        )


def annoncer_presence(utilisateur_id, en_ligne, db):
    """Prévient les membres qui partagent une conversation avec lui qu'il vient
    d'arriver ou de partir (le petit point vert à côté de son nom)."""
    voisins = db.execute(
        "SELECT DISTINCT utilisateur_id FROM membres_conversation WHERE utilisateur_id != ? AND conversation_id IN "
        "(SELECT conversation_id FROM membres_conversation WHERE utilisateur_id = ?)",
        (utilisateur_id, utilisateur_id),
    ).fetchall()

    derniere_vue = db.execute(
        "SELECT derniere_vue FROM utilisateurs WHERE id = ?", (utilisateur_id,)
    ).fetchone()["derniere_vue"]

    diffuser(
        [ligne["utilisateur_id"] for ligne in voisins],
        {"type": "presence", "utilisateur_id": utilisateur_id, "en_ligne": en_ligne, "derniere_vue": derniere_vue},
    )


def relayer_frappe(utilisateur_id, donnees, db):
    """Un membre est en train d'écrire : on le fait savoir aux autres membres de la
    conversation ("Awa est en train d'écrire...")."""
    conversation_id = entier_ou_none(donnees.get("conversation_id"))
    if conversation_id is None or trouver_appartenance(conversation_id, utilisateur_id, db) is None:
        return

    autres = [membre for membre in membres_de(conversation_id, db) if membre != utilisateur_id]
    diffuser(
        autres,
        {
            "type": "frappe",
            "conversation_id": conversation_id,
            "utilisateur_id": utilisateur_id,
            "nom_utilisateur": session.get("nom_utilisateur", ""),
        },
    )


@sock.route("/ws/messagerie")
def flux_messagerie(ws):
    """Le WebSocket de la messagerie : ouvert par chaque onglet de la page /messagerie
    et gardé ouvert tant que la page l'est. Le navigateur n'y envoie que "je suis en
    train d'écrire" ; tout le reste (nouveaux messages, lu, présence) descend du serveur."""
    if "utilisateur_id" not in session or not origine_autorisee():
        ws.close(reason=1008, message="Non autorisé")
        return

    utilisateur_id = session["utilisateur_id"]
    db = get_db()
    verrou = threading.Lock()
    premiere = ajouter_connexion(utilisateur_id, ws, verrou)

    try:
        marquer_remis_a_la_connexion(utilisateur_id, db)
        if premiere:
            annoncer_presence(utilisateur_id, True, db)

        with verrou:
            ws.send(json.dumps({"type": "pret"}))

        while True:
            texte = ws.receive()
            if texte is None:
                continue
            try:
                donnees = json.loads(texte)
            except ValueError:
                continue
            if isinstance(donnees, dict) and donnees.get("type") == "frappe":
                relayer_frappe(utilisateur_id, donnees, db)
    finally:
        if retirer_connexion(utilisateur_id, ws):
            try:
                db.execute(
                    "UPDATE utilisateurs SET derniere_vue = ? WHERE id = ?", (maintenant(), utilisateur_id)
                )
                db.commit()
                annoncer_presence(utilisateur_id, False, db)
            except Exception:
                pass


# ---------- Mise en route (appelée depuis app.py) ----------
def installer_messagerie(app):
    """Branche la messagerie sur l'application Flask (voir app.py)."""
    # Un peu plus que la taille maximale d'une image : le reste du formulaire.
    # (Flask déclare déjà cette clé, à None : il faut donc la tester, setdefault ne
    # suffirait pas.)
    if app.config.get("MAX_CONTENT_LENGTH") is None:
        app.config["MAX_CONTENT_LENGTH"] = TAILLE_MAX_IMAGE + 1024 * 1024
    # Un "ping" toutes les 25 secondes garde la connexion ouverte et détecte les
    # onglets disparus.
    app.config.setdefault("SOCK_SERVER_OPTIONS", {"ping_interval": 25})
    app.register_blueprint(messagerie)
    sock.init_app(app)
    