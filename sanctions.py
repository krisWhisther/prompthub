"""PromptHub : les sanctions (étapes 1b et « tableau de bord » de la tour de contrôle).

Ce module s'ajoute à admin.py sans le modifier : il importe ses outils (base de données,
journal, rôles) et s'active avec une seule ligne dans app.py (voir enregistrer_sanctions
tout en bas).

Ce qu'il fait :
- AVERTIR un membre : un message qu'il doit lire dans une fenêtre qui ne se ferme qu'avec
  « J'ai compris », en plus d'une notification dans le site et d'un e-mail ;
- SUSPENDRE un membre (24 h, 7 jours, 30 jours ou sans fin) : à chaque requête, un garde
  vérifie en base si le compte est suspendu ou banni. Si oui, tout est refusé sauf la page
  « Compte suspendu » (qui explique pourquoi et propose « Demander un examen ») et la
  déconnexion. Ses connexions en direct (messagerie) sont coupées à l'instant de la sanction ;
- RESTREINDRE un membre (24 h, 7 jours, 30 jours ou sans fin) : il garde l'accès au site mais perd
  certaines fonctionnalités (publier des prompts, partager des vidéos, le générateur, l'outil d'idées,
  la copie des prompts). Le garde les refuse à chaque requête ; la copie est bloquée par la page ;
- SUPPRIMER UN CONTENU (une vidéo ou un prompt) avec un motif : une copie du contenu est gardée dans
  la sanction pour que le membre en voie l'aperçu dans son tableau de bord ;
- BANNIR un membre : même page, sans fin ni examen. Son e-mail et son compte de réseau social
  sont bloqués pour toute nouvelle inscription (la base ne garde qu'une empreinte) ;
- LEVER une sanction, SUPPRIMER un compte (en deux temps : voir donnees_membre.py), NOMMER ou RETIRER un administrateur ;
- traiter les DEMANDES D'EXAMEN (« Faire appel ») envoyées par les membres : un appel accepté lève la
  sanction (pour une restriction, l'administrateur choisit les fonctionnalités rendues) mais ne remet
  JAMAIS un contenu supprimé en ligne.
  
- une sanction peut venir d'un SIGNALEMENT (signalements.py) : la requête porte alors signalement_id, et le
  signalement est noté et clos (voir lier_au_signalement).

Qui peut faire quoi :
- le PROPRIÉTAIRE (l'e-mail de admin_config.json) peut tout, sauf toucher à son propre compte ;
- un ADMINISTRATEUR nommé peut seulement avertir et suspendre un membre ordinaire, lever ces
  sanctions et répondre aux demandes d'examen ;
- personne ne peut toucher au propriétaire, ni à soi-même.

Les actions graves (suspendre, bannir, supprimer, nommer, lever...) demandent de retaper son
mot de passe : une session laissée ouverte sur un ordinateur ne suffit pas. Tout est écrit dans
le journal de la tour de contrôle (les actions des administrateurs ne sont jamais effacées).

Attention pour la mise en ligne (phase 6) : comme la messagerie, la coupure des connexions en
direct ne concerne que le processus Python courant.
"""

import hashlib
import hmac
import json
import re
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, g, jsonify, make_response, redirect, render_template, request, session
from werkzeug.security import check_password_hash

import admin as tour
from admin import api_admin_requise

moderation = Blueprint("moderation", __name__)

# Appelée pour prévenir un membre par e-mail : courrier(adresse, sujet, texte) -> True/False.
# app.py la donne à enregistrer_sanctions (ce module n'importe jamais app.py).
COURRIER = None
# Appelée quand une sanction vient d'un signalement : rappel(signalement_id, decision, sanction_id).
# signalements.py la branche au démarrage (ce module n'importe pas signalements.py).
RAPPEL_SIGNALEMENT = None
# Appelée par « Supprimer le compte » : fermer_compte(membre_id, lien_base) -> {"purge_le", "email"}.
# donnees_membre.py la branche au démarrage (ce module n'importe pas donnees_membre.py).
FERMER_COMPTE = None
CLE = b"prompthub"
DOSSIER_IMAGES = Path(__file__).resolve().parent / "televersements" / "messages"

TYPES = ("avertissement", "suspension", "restriction", "suppression", "bannissement")
# Les types qu'on crée avec /sanction (la suppression d'un contenu a sa propre route).
TYPES_DIRECTS = ("avertissement", "suspension", "restriction", "bannissement")
DROIT_DU_TYPE = {
    "avertissement": "avertir",
    "suspension": "suspendre",
    "restriction": "restreindre",
    "suppression": "retirer_contenu",
    "bannissement": "bannir",
}
# Les fonctionnalités qu'une restriction peut retirer (clé -> nom affiché au membre).
FONCTIONS = {
    "publier": "Publier des prompts",
    "videos": "Partager des vidéos",
    "generateur": "Générateur de prompts",
    "idees": "Idées de prompts",
    "copier": "Copier des prompts",
}
# Pour chaque fonctionnalité : l'endpoint Flask (request.endpoint) qui est refusé tant qu'elle est retirée.
ENDPOINTS_RESTREINTS = {
    "creer_prompt": "publier",
    "modifier_prompt": "publier",
    "espace.publier_video": "videos",
    "generateur.api_generateur": "generateur",
    "une_idee": "idees",
}
# Ce que le membre lit quand une fonctionnalité lui est refusée.
PHRASES_RESTRICTION = {
    "publier": "Tu ne peux pas publier ni modifier de prompt",
    "videos": "Tu ne peux pas partager de vidéo",
    "generateur": "Tu ne peux pas utiliser le générateur de prompts",
    "idees": "Tu ne peux pas utiliser l'outil d'idées",
    "copier": "Tu ne peux pas copier de prompt",
}
DUREES = {
    "24h": timedelta(hours=24),
    "7j": timedelta(days=7),
    "30j": timedelta(days=30),
    "indefinie": None,
}
MOTIFS = {
    "regles": "Non-respect des règles du site",
    "spam": "Spam ou publicité",
    "harcelement": "Harcèlement ou propos blessants",
    "contenu": "Contenu inapproprié ou dangereux",
    "usurpation": "Usurpation d'identité",
    "fraude": "Fraude ou détournement du site",
    "droits_auteur": "Violation des droits d'auteur",
    "vie_privee": "Atteinte à la vie privée ou dénigrement",
    "autre": "Autre manquement",
}
MESSAGE_MIN, MESSAGE_MAX = 5, 500
EXAMEN_MIN, EXAMEN_MAX = 10, 1000
REPONSE_MAX = 500
# Après un refus, le membre doit attendre avant de redemander un examen.
ATTENTE_APRES_REFUS = timedelta(hours=24)

# Mot de passe de l'administrateur : 5 erreurs en 15 minutes bloquent les actions sensibles.
ECHECS_MAX = 5
FENETRE_ECHECS = 15 * 60
ECHECS = {}  # identifiant de l'administrateur -> instants (monotonic) des erreurs récentes
VERROU_ECHECS = threading.Lock()

# Chemins qu'un membre suspendu ou banni peut encore ouvrir (les règles sont publiques).
CHEMINS_LIBRES = (
    "/compte-suspendu",
    "/api/compte-suspendu",
    "/compte-bloque",
    "/api/deconnexion",
    "/connexion",
    "/api/connexion",
    "/api/session",
    "/regles",
    # « Vos données » (voir donnees_membre.py) : télécharger ses données reste possible quoi qu'il arrive,
    # et la page d'un compte fermé (en attente d'effacement définitif).
    "/mes-donnees",
    "/compte-supprime",
    "/donnees/",
)
# Chemins en plus pour un membre SUSPENDU (pas banni) : son tableau de bord, pour voir ce qui lui est
# reproché et faire appel, et le centre d'aide.
CHEMINS_SUSPENDU = (
    "/tableau-de-bord",
    "/api/tableau-de-bord",
    "/espace/aide",
)

NOUVELLES_ACTIONS = {
    "sanction_avertissement": ("admin", "attention", "a envoyé un avertissement à un membre"),
    "sanction_suspension": ("admin", "alerte", "a suspendu un membre"),
    "sanction_restriction": ("admin", "attention", "a restreint des fonctionnalités d'un membre"),
    "sanction_bannissement": ("admin", "alerte", "a banni un membre"),
    "contenu_retire": ("admin", "attention", "a supprimé un contenu d'un membre"),
    "avis_moderation": ("compte", "info", "a donné son avis sur l'aide reçue"),
    "sanction_levee": ("admin", "attention", "a levé une sanction"),
    "membre_supprime": ("admin", "alerte", "a supprimé le compte d'un membre"),
    "admin_nomme": ("admin", "alerte", "a nommé un administrateur"),
    "admin_retire": ("admin", "attention", "a retiré les droits d'un administrateur"),
    "examen_demande": ("securite", "attention", "a demandé l'examen d'une sanction"),
    "examen_decide": ("admin", "attention", "a répondu à une demande d'examen"),
    "avertissement_compris": ("compte", "info", "a pris connaissance d'un avertissement"),
    "admin_mot_de_passe_refuse": ("securite", "alerte", "Mot de passe refusé pour une action sensible"),
    "inscription_bloquee": ("securite", "attention", "Inscription refusée : adresse bannie"),
}


# ============================================================
# 1. Les tables
# ============================================================
SCHEMA_SANCTIONS = """
    CREATE TABLE {nom} (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        utilisateur_id  INTEGER,
        nom_utilisateur TEXT    NOT NULL,
        type            TEXT    NOT NULL CHECK (type IN ('avertissement', 'suspension', 'restriction', 'suppression', 'bannissement')),
        motif           TEXT    NOT NULL,
        message         TEXT    NOT NULL,
        par_id          INTEGER,
        par_nom         TEXT    NOT NULL,
        cree_le         TEXT    NOT NULL,
        fin_le          TEXT,
        leve_le         TEXT,
        leve_par_nom    TEXT,
        compris_le      TEXT,
        email_envoye    INTEGER,
        motif_cle       TEXT,
        fonctions       TEXT,
        objet           TEXT,
        contenu         TEXT
    )
"""
COLONNES_ANCIENNES = (
    "id, utilisateur_id, nom_utilisateur, type, motif, message, par_id, par_nom, cree_le, fin_le, "
    "leve_le, leve_par_nom, compris_le, email_envoye"
)


def migrer_sanctions(connexion):
    """Les sanctions de l'étape 1b n'acceptaient que trois types (la base refusait les autres) : on
    refait la table une fois, en gardant toutes les lignes, puis on retrouve la clé de chaque motif."""
    ligne = connexion.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'sanctions'").fetchone()
    if ligne is None:
        connexion.execute(SCHEMA_SANCTIONS.format(nom="sanctions"))
    elif "'restriction'" not in ligne[0]:
        ancienne_suite = connexion.execute("SELECT seq FROM sqlite_sequence WHERE name = 'sanctions'").fetchone()
        connexion.execute("PRAGMA foreign_keys = OFF")
        connexion.execute("BEGIN")
        try:
            connexion.execute("DROP TABLE IF EXISTS sanctions_neuve")
            connexion.execute(SCHEMA_SANCTIONS.format(nom="sanctions_neuve"))
            connexion.execute(
                f"INSERT INTO sanctions_neuve ({COLONNES_ANCIENNES}) SELECT {COLONNES_ANCIENNES} FROM sanctions"
            )
            connexion.execute("DROP TABLE sanctions")
            connexion.execute("ALTER TABLE sanctions_neuve RENAME TO sanctions")
            if ancienne_suite is not None:
                connexion.execute("UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = 'sanctions'", (ancienne_suite[0],))
            connexion.execute("COMMIT")
        except Exception:
            connexion.execute("ROLLBACK")
            raise
    connexion.execute("CREATE INDEX IF NOT EXISTS idx_sanctions_membre ON sanctions(utilisateur_id, id)")
    for cle, libelle in MOTIFS.items():
        connexion.execute("UPDATE sanctions SET motif_cle = ? WHERE motif_cle IS NULL AND motif = ?", (cle, libelle))
    connexion.commit()


def creer_tables():
    """Crée les tables de ce module (rien n'est modifié dans les tables existantes, sauf la table
    des sanctions qui est refaite une fois pour accepter les nouveaux types : voir migrer_sanctions)."""
    connexion = sqlite3.connect(tour.CHEMIN_BASE, isolation_level=None)
    try:
        # sanctions : une ligne par sanction. nom_utilisateur est copié au moment de la sanction :
        # l'historique reste lisible même si le compte est supprimé (utilisateur_id devient alors
        # vide, voir supprimer_compte.py : le numéro d'un compte supprimé peut être réattribué).
        # type : avertissement, suspension, restriction, suppression (d'un contenu) ou bannissement.
        # fin_le : la fin d'une suspension ou d'une restriction (vide = sans fin). leve_le : quand un
        # administrateur l'a levée. compris_le : quand le membre a cliqué « J'ai compris » (avertissement).
        # email_envoye : 1 si l'e-mail est parti, 0 s'il a échoué, vide si le membre n'a pas d'e-mail.
        # motif_cle : la clé de la règle (MOTIFS). fonctions : les fonctionnalités retirées par une
        # restriction (séparées par des virgules). objet et contenu : pour une suppression, « prompt »
        # ou « video » et une copie du contenu supprimé (JSON).
        migrer_sanctions(connexion)
        connexion.executescript(
            """
            -- Les demandes d'examen (« Faire appel »). statut : attente, accepte ou refuse.
            -- rendues : pour une restriction, les fonctionnalités que l'administrateur a rendues.
            CREATE TABLE IF NOT EXISTS examens (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                sanction_id    INTEGER NOT NULL REFERENCES sanctions(id),
                utilisateur_id INTEGER NOT NULL,
                message        TEXT    NOT NULL,
                cree_le        TEXT    NOT NULL,
                statut         TEXT    NOT NULL DEFAULT 'attente' CHECK (statut IN ('attente', 'accepte', 'refuse')),
                decide_par_nom TEXT,
                decide_le      TEXT,
                reponse        TEXT,
                rendues        TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_examens_statut ON examens(statut, id);

            -- Les adresses et comptes de réseaux sociaux bannis. empreinte : jamais l'adresse en clair,
            -- seulement un calcul (HMAC) fait avec la clé secrète du site.
            CREATE TABLE IF NOT EXISTS identites_bloquees (
                empreinte   TEXT PRIMARY KEY,
                genre       TEXT NOT NULL CHECK (genre IN ('email', 'social')),
                sanction_id INTEGER,
                cree_le     TEXT NOT NULL
            ) WITHOUT ROWID;

            -- « Donner votre avis » sur l'aide reçue pour une décision (tableau de bord).
            CREATE TABLE IF NOT EXISTS avis_moderation (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                utilisateur_id INTEGER,
                sanction_id    INTEGER,
                note           INTEGER NOT NULL CHECK (note BETWEEN 1 AND 5),
                commentaire    TEXT,
                cree_le        TEXT    NOT NULL
            );
            """
        )
        colonnes = {ligne[1] for ligne in connexion.execute("PRAGMA table_info(examens)")}
        if "rendues" not in colonnes:
            connexion.execute("ALTER TABLE examens ADD COLUMN rendues TEXT")
    finally:
        connexion.close()


# ============================================================
# 2. Petits outils
# ============================================================
def iso(date):
    return date.strftime("%Y-%m-%dT%H:%M:%SZ")


def date_lisible(texte):
    """« 2026-12-15T08:30:00Z » -> « 15/12/2026 à 08:30 (UTC) » : pour les e-mails."""
    try:
        date = datetime.strptime(texte, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return ""
    return date.strftime("%d/%m/%Y à %H:%M") + " (UTC)"


def texte_propre(valeur, minimum, maximum):
    """Le texte nettoyé (espaces en trop et caractères invisibles retirés, au plus une ligne
    vide de suite), ou None s'il est trop court ou trop long."""
    if not isinstance(valeur, str):
        return None
    valeur = "".join(caractere for caractere in valeur if caractere in "\n\t" or caractere.isprintable())
    valeur = "\n".join(" ".join(ligne.split()) for ligne in valeur.strip().splitlines())
    valeur = re.sub(r"\n{3,}", "\n\n", valeur)
    if len(valeur) < minimum or len(valeur) > maximum:
        return None
    return valeur


def teinte_de(nom):
    """La couleur du rond de profil : la même formule que teinteDepuis dans entete.js, pour que
    le rond ait la même couleur partout."""
    valeur = 0
    for lettre in nom:
        valeur = (valeur * 31 + ord(lettre)) % 360
    return valeur


def empreinte(genre, valeur):
    return hmac.new(CLE, f"{genre}:{valeur}".encode("utf-8"), hashlib.sha256).hexdigest()


def empreinte_email(email):
    """Une adresse « a.b+truc@gmail.com » et « ab@gmail.com » désignent la même boîte : on
    compare donc sans les points (Gmail) ni la partie après « + »."""
    adresse = (email or "").strip().lower()
    local, _, domaine = adresse.partition("@")
    local = local.split("+", 1)[0]
    if domaine in ("gmail.com", "googlemail.com"):
        local = local.replace(".", "")
        domaine = "gmail.com"
    return empreinte("email", f"{local}@{domaine}")


def empreinte_social(fournisseur, identifiant_externe):
    return empreinte("social", f"{fournisseur}:{identifiant_externe}")


def identite_bloquee(email=None, fournisseur=None, identifiant_externe=None):
    """True si cette adresse e-mail ou ce compte de réseau social a été banni.
    Appelée par app.py avant de créer un compte."""
    empreintes = []
    if email:
        empreintes.append(empreinte_email(email))
    if fournisseur and identifiant_externe:
        empreintes.append(empreinte_social(fournisseur, identifiant_externe))
    if not empreintes:
        return False
    marques = ",".join("?" for _ in empreintes)
    ligne = tour.db().execute(f"SELECT 1 FROM identites_bloquees WHERE empreinte IN ({marques})", empreintes).fetchone()
    return ligne is not None


def inscription_interdite(email=None, fournisseur=None, identifiant_externe=None):
    """Comme identite_bloquee, et note l'essai dans le journal. Appelée par app.py avant de
    créer un compte (par e-mail ou par réseau social)."""
    if not identite_bloquee(email, fournisseur, identifiant_externe):
        return False
    tour.journaliser("inscription_bloquee", nom="(inconnu)", detail=tour.masquer(email) if email else f"compte {fournisseur}")
    return True


def compte_ferme(utilisateur_id):
    """La ligne (supprime_le, purge_le) si le compte a été fermé par un administrateur (il sera effacé pour de bon
    à la date purge_le : voir donnees_membre.py), sinon None."""
    ligne = tour.db().execute("SELECT supprime_le, purge_le FROM utilisateurs WHERE id = ?", (utilisateur_id,)).fetchone()
    return ligne if ligne is not None and ligne["supprime_le"] else None


def sanction_bloquante(utilisateur_id):
    """La suspension en cours ou le bannissement qui empêche ce membre d'utiliser le site, ou None."""
    return tour.db().execute(
        "SELECT * FROM sanctions WHERE utilisateur_id = ? AND leve_le IS NULL "
        "AND type IN ('suspension', 'bannissement') "
        "AND (type = 'bannissement' OR fin_le IS NULL OR fin_le > ?) "
        "ORDER BY id DESC LIMIT 1",
        (utilisateur_id, tour.maintenant()),
    ).fetchone()


def sanction_active(ligne):
    """True tant que la sanction produit un effet : ni levée, ni arrivée à sa date de fin."""
    if ligne["leve_le"]:
        return False
    if ligne["type"] in ("suspension", "restriction"):
        return ligne["fin_le"] is None or ligne["fin_le"] > tour.maintenant()
    return True


def fonctions_en_liste(texte):
    """« publier,videos » -> ["publier", "videos"] (seulement des fonctionnalités connues)."""
    return [cle for cle in (texte or "").split(",") if cle in FONCTIONS]


def contenu_en_dict(texte):
    """La copie du contenu supprimé (JSON gardé dans la sanction), ou None."""
    if not texte:
        return None
    try:
        donnees = json.loads(texte)
    except ValueError:
        return None
    return donnees if isinstance(donnees, dict) else None


def sanction_en_dict(ligne):
    active = sanction_active(ligne)
    cle = ligne["motif_cle"] or next((c for c, libelle in MOTIFS.items() if libelle == ligne["motif"]), "regles")
    return {
        "id": ligne["id"],
        "type": ligne["type"],
        "motif": ligne["motif"],
        "motif_cle": cle,
        "message": ligne["message"],
        "par_nom": ligne["par_nom"],
        "cree_le": ligne["cree_le"],
        "fin_le": ligne["fin_le"],
        "leve_le": ligne["leve_le"],
        "leve_par_nom": ligne["leve_par_nom"],
        "compris_le": ligne["compris_le"],
        "email_envoye": ligne["email_envoye"],
        "fonctions": fonctions_en_liste(ligne["fonctions"]),
        "objet": ligne["objet"],
        "contenu": contenu_en_dict(ligne["contenu"]),
        "active": active,
    }


def examen_en_dict(ligne):
    return {
        "id": ligne["id"],
        "sanction_id": ligne["sanction_id"],
        "membre_id": ligne["utilisateur_id"],
        "message": ligne["message"],
        "cree_le": ligne["cree_le"],
        "statut": ligne["statut"],
        "decide_par_nom": ligne["decide_par_nom"],
        "decide_le": ligne["decide_le"],
        "reponse": ligne["reponse"],
        "rendues": fonctions_en_liste(ligne["rendues"]),
    }


def examens_avec_sanction(lignes):
    """Les demandes d'examen avec, pour chacune, ce que l'administrateur doit savoir de la sanction
    concernée (type, motif, fonctionnalités retirées) : c'est ce qui permet de choisir quoi rendre."""
    resultat = []
    for ligne in lignes:
        examen = examen_en_dict(ligne)
        sanction = tour.db().execute("SELECT * FROM sanctions WHERE id = ?", (ligne["sanction_id"],)).fetchone()
        if sanction is not None:
            details = sanction_en_dict(sanction)
            examen["sanction"] = {
                "type": details["type"],
                "motif": details["motif"],
                "fonctions": details["fonctions"],
                "objet": details["objet"],
                "contenu": details["contenu"],
                "active": details["active"],
            }
        resultat.append(examen)
    return resultat


def restrictions_actives(utilisateur_id):
    """Les fonctionnalités retirées à ce membre en ce moment : {clé: {"sanction_id", "jusqua"}}.
    Appelée par /api/session (app.py) : c'est ce qui permet à la page de bloquer la copie des prompts."""
    lignes = tour.db().execute(
        "SELECT id, fonctions, fin_le FROM sanctions WHERE utilisateur_id = ? AND type = 'restriction' "
        "AND leve_le IS NULL AND (fin_le IS NULL OR fin_le > ?) ORDER BY id",
        (utilisateur_id, tour.maintenant()),
    ).fetchall()
    resultat = {}
    for ligne in lignes:
        for cle in fonctions_en_liste(ligne["fonctions"]):
            resultat[cle] = {"sanction_id": ligne["id"], "jusqua": ligne["fin_le"]}
    return resultat


def avertissement_en_attente(utilisateur_id):
    """Le plus ancien avertissement que ce membre n'a pas encore marqué « J'ai compris », ou
    None. Appelée par /api/session (app.py) : c'est elle qui fait s'ouvrir la fenêtre."""
    ligne = tour.db().execute(
        "SELECT id, motif, message, cree_le FROM sanctions "
        "WHERE utilisateur_id = ? AND type = 'avertissement' AND compris_le IS NULL AND leve_le IS NULL "
        "ORDER BY id LIMIT 1",
        (utilisateur_id,),
    ).fetchone()
    if ligne is None:
        return None
    return {"id": ligne["id"], "motif": ligne["motif"], "message": ligne["message"], "cree_le": ligne["cree_le"]}


def etat_examen(sanction):
    """Où en est la demande d'examen (« Faire appel ») d'une sanction, vue du membre.

    peut_demander : True seulement si la sanction produit encore un effet (ni levée, ni terminée),
    que ce n'est pas un bannissement, qu'aucune demande n'est en cours et, après une réponse,
    que 24 heures ont passé. raison : pourquoi on ne peut pas demander (terminee, bannissement,
    attente, delai)."""
    actif = sanction_active(sanction)
    possible = actif and sanction["type"] != "bannissement"
    ligne = tour.db().execute(
        "SELECT * FROM examens WHERE sanction_id = ? ORDER BY id DESC LIMIT 1", (sanction["id"],)
    ).fetchone()
    if sanction["type"] == "bannissement":
        raison = "bannissement"
    elif not actif:
        raison = "terminee"
    else:
        raison = None
    if ligne is None:
        return {"statut": None, "peut_demander": possible, "raison": raison}
    etat = {"statut": ligne["statut"], "message": ligne["message"], "reponse": ligne["reponse"], "peut_demander": False, "raison": raison}
    if ligne["statut"] == "attente":
        etat["raison"] = raison or "attente"
        return etat
    if ligne["decide_le"]:
        reessayer = datetime.strptime(ligne["decide_le"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + ATTENTE_APRES_REFUS
        etat["reessayer_le"] = iso(reessayer)
        # Une demande refusée (ou acceptée seulement en partie : la sanction dure encore) peut être refaite après 24 h.
        attente_finie = reessayer <= datetime.now(timezone.utc)
        etat["peut_demander"] = possible and attente_finie
        if possible and not attente_finie:
            etat["raison"] = "delai"
    return etat


def creer_examen(sanction, utilisateur_id, message):
    """Enregistre une demande d'examen. Renvoie (corps de la réponse, code HTTP). Utilisée par la
    page « Compte suspendu » et par la page « Faire appel » du tableau de bord."""
    if sanction["type"] == "bannissement":
        return {"erreur": "Un bannissement ne peut pas faire l'objet d'une demande d'examen."}, 403
    if not sanction_active(sanction):
        return {"erreur": "Cette décision n'est plus en cours : tu ne peux plus demander d'examen."}, 409
    etat = etat_examen(sanction)
    if etat["statut"] == "attente":
        return {"erreur": "Ta demande est déjà en cours d'examen."}, 409
    if not etat["peut_demander"]:
        return {"erreur": "Ta dernière demande a été examinée. Tu pourras en faire une nouvelle plus tard.", "reessayer_le": etat.get("reessayer_le")}, 429
    texte = texte_propre(message, EXAMEN_MIN, EXAMEN_MAX)
    if texte is None:
        return {"erreur": f"Explique ta situation en {EXAMEN_MIN} à {EXAMEN_MAX} caractères."}, 400
    curseur = tour.db().execute(
        "INSERT INTO examens (sanction_id, utilisateur_id, message, cree_le) VALUES (?, ?, ?, ?)",
        (sanction["id"], utilisateur_id, texte, tour.maintenant()),
    )
    tour.db().commit()
    tour.journaliser("examen_demande", cible_type="membre", cible_id=utilisateur_id, detail=f"{sanction['type']} n° {sanction['id']}")
    return {"ok": True, "id": curseur.lastrowid, "statut": "attente"}, 201


def fermer_connexions_directes(utilisateur_id):
    """Coupe tout de suite les connexions en direct du membre (messagerie, tour de contrôle)."""
    with tour.verrou_connexions:
        cibles = list(tour.connexions_messagerie.get(utilisateur_id, {}))
    for ws in cibles:
        try:
            ws.close(reason=1008, message="Compte sanctionné")
        except Exception:
            pass
    tour.deconnecter_admin(utilisateur_id)


def prevenir_par_email(email, sujet, texte):
    """1 si l'e-mail est parti, 0 s'il a échoué, None si le membre n'a pas d'adresse."""
    if not email or COURRIER is None:
        return None
    try:
        return 1 if COURRIER(email, sujet, texte) else 0
    except Exception as erreur:  # une panne d'e-mail ne doit jamais bloquer une sanction
        tour.signaler_erreur(erreur)
        return 0


def texte_email(type_sanction, nom, motif, message, fin_le):
    ouverture = f"Bonjour {nom},\n\n"
    detail = f"\nMotif : {motif}\nMessage de l'équipe : {message}\n"
    if type_sanction == "avertissement":
        return (
            ouverture + "Un administrateur de PromptHub t'a adressé un avertissement pour non-respect des règles du site."
            + detail + "\nConnecte-toi à PromptHub : une fenêtre te le présente, et tu pourras continuer à utiliser le site normalement."
            "\nPlusieurs avertissements peuvent conduire à une suspension de ton compte."
        )
    if type_sanction == "suspension":
        duree = f"jusqu'au {date_lisible(fin_le)}" if fin_le else "jusqu'à nouvel ordre"
        return (
            ouverture + f"Ton compte PromptHub est suspendu {duree}, pour non-respect des règles du site."
            + detail + "\nPendant la suspension, tu n'as plus accès au site ni à ses fonctionnalités."
            "\nSi tu penses qu'il s'agit d'une erreur, connecte-toi : la page de ton compte te permet de demander un examen."
        )
    if type_sanction == "restriction":
        duree = f"jusqu'au {date_lisible(fin_le)}" if fin_le else "jusqu'à ce qu'un administrateur les rende"
        return (
            ouverture + f"Certaines fonctionnalités de ton compte PromptHub sont restreintes {duree}, pour non-respect des règles du site."
            + detail + "\nTu peux continuer à utiliser le reste du site. Ouvre ton tableau de bord pour voir lesquelles, pourquoi, et pour faire appel si tu penses qu'il s'agit d'une erreur."
        )
    if type_sanction == "suppression":
        return (
            ouverture + "Un administrateur de PromptHub a supprimé un contenu que tu avais publié, pour non-respect des règles du site."
            + detail + "\nOuvre ton tableau de bord pour voir ce qui a été supprimé, la règle concernée et tes options (dont « Faire appel »)."
        )
    return (
        ouverture + "Ton compte PromptHub a été banni pour non-respect des règles du site."
        + detail + "\nCette décision est définitive : tu ne peux plus utiliser le site avec ce compte."
    )


# ============================================================
# 3. Qui peut faire quoi, et le mot de passe des actions graves
# ============================================================
ACTIONS = (
    "avertir", "suspendre", "restreindre", "retirer_contenu", "bannir", "supprimer", "nommer", "retirer",
    "lever_suspension", "lever_bannissement", "decider_examen",
)


def droits_sur(acteur, cible):
    """Les actions permises à `acteur` sur `cible` (deux lignes de la table utilisateurs), et la
    raison quand rien n'est permis."""
    aucun = {action: False for action in ACTIONS}
    if acteur["id"] == cible["id"]:
        return aucun, "C'est ton propre compte : aucune sanction n'est possible."
    role_cible = tour.role_de(cible)
    if role_cible == "proprietaire":
        return aucun, "Le propriétaire du site ne peut subir aucune sanction."
    if tour.role_de(acteur) == "proprietaire":
        droits = {action: True for action in ACTIONS}
        droits["nommer"] = role_cible == "membre"
        droits["retirer"] = role_cible == "admin"
        # Un administrateur ne se supprime pas d'un clic : on lui retire d'abord ses droits.
        droits["supprimer"] = role_cible == "membre"
        return droits, ""
    if role_cible != "membre":
        return aucun, "Seul le propriétaire peut sanctionner un administrateur."
    droits = dict(aucun)
    droits.update(
        {"avertir": True, "suspendre": True, "restreindre": True, "retirer_contenu": True, "lever_suspension": True, "decider_examen": True}
    )
    return droits, ""


def trouver_cible(membre_id):
    return tour.db().execute(
        "SELECT id, nom_utilisateur, email, email_verifie, est_admin, fournisseur, identifiant_externe, supprime_le "
        "FROM utilisateurs WHERE id = ?",
        (membre_id,),
    ).fetchone()


def verifier_mot_de_passe(acteur, donnees):
    """None si le mot de passe de l'administrateur est bon, sinon la réponse d'erreur à renvoyer."""
    maintenant = time.monotonic()
    with VERROU_ECHECS:
        file = ECHECS.setdefault(acteur["id"], deque())
        while file and maintenant - file[0] > FENETRE_ECHECS:
            file.popleft()
        if len(file) >= ECHECS_MAX:
            return jsonify({"erreur": "Trop d'erreurs de mot de passe. Réessaie dans quelques minutes."}), 429
    ligne = tour.db().execute("SELECT mot_de_passe_hash FROM utilisateurs WHERE id = ?", (acteur["id"],)).fetchone()
    if ligne is None or not ligne["mot_de_passe_hash"]:
        return jsonify({"erreur": "Ton compte n'a pas de mot de passe PromptHub : cette action n'est pas possible depuis un compte de réseau social."}), 400
    saisi = donnees.get("mot_de_passe")
    if not isinstance(saisi, str) or not saisi or len(saisi) > 200 or not check_password_hash(ligne["mot_de_passe_hash"], saisi):
        with VERROU_ECHECS:
            ECHECS.setdefault(acteur["id"], deque()).append(maintenant)
        tour.journaliser("admin_mot_de_passe_refuse", detail=request.path[:100])
        return jsonify({"erreur": "Mot de passe incorrect."}), 403
    with VERROU_ECHECS:
        ECHECS.pop(acteur["id"], None)
    return None


def lier_au_signalement(donnees, decision, sanction_id):
    """Si l'action vient d'un signalement (champ signalement_id de la requête), le signalement est noté :
    la décision, la sanction créée, et sa clôture si c'était la première mesure."""
    signalement_id = donnees.get("signalement_id")
    if RAPPEL_SIGNALEMENT is not None and isinstance(signalement_id, int) and not isinstance(signalement_id, bool):
        RAPPEL_SIGNALEMENT(signalement_id, decision, sanction_id)


def preparer(membre_id, droit):
    """Retrouve la cible et vérifie le droit. Renvoie (cible, None) ou (None, réponse d'erreur)."""
    cible = trouver_cible(membre_id)
    if cible is None:
        return None, (jsonify({"erreur": "Membre introuvable."}), 404)
    droits, raison = droits_sur(g.membre_admin, cible)
    if not droits[droit]:
        return None, (jsonify({"erreur": raison or "Tu n'as pas le droit de faire cela."}), 403)
    if cible["supprime_le"] and droit != "supprimer":
        return None, (jsonify({"erreur": "Ce compte est fermé : il sera effacé définitivement à la fin des 30 jours."}), 409)
    return cible, None


# ============================================================
# 4. Le garde : à chaque requête, le compte est-il sanctionné ?
# ============================================================
@moderation.before_app_request
def garde_des_sanctions():
    """Lit l'état réel du compte en base (pas ce que la session croit) :
    - un compte supprimé est déconnecté ;
    - les droits d'administrateur sont toujours ceux de la base ;
    - un compte suspendu ou banni n'ouvre plus que sa page « Compte suspendu » ;
    - un compte fermé (en attente d'effacement) n'ouvre plus que sa page « Compte supprimé »."""
    if request.endpoint in (None, "static") or request.path == "/favicon.ico":
        return None
    identifiant = session.get("utilisateur_id")
    if not identifiant:
        return None
    ligne = tour.db().execute("SELECT est_admin, supprime_le FROM utilisateurs WHERE id = ?", (identifiant,)).fetchone()
    if ligne is None:
        session.clear()
        # Le compte n'existe plus : ce n'est pas une « déconnexion » à noter dans le journal (son numéro peut
        # être réattribué à un futur inscrit).
        g.admin_membre_avant = (None, None)
        return None
    est_admin = bool(ligne["est_admin"])
    if session.get("est_admin") != est_admin:
        session["est_admin"] = est_admin
    if ligne["supprime_le"]:
        if request.path.startswith(CHEMINS_LIBRES):
            return None
        if request.method == "GET" and not request.path.startswith(("/api/", "/ws/")):
            return redirect("/compte-supprime")
        return jsonify({"erreur": "Ce compte a été fermé.", "compte_ferme": True}), 403
    bloquante = sanction_bloquante(identifiant)
    if bloquante is None:
        return refus_si_fonction_restreinte(identifiant)
    if request.path.startswith(CHEMINS_LIBRES):
        return None
    if bloquante["type"] == "suspension" and request.path.startswith(CHEMINS_SUSPENDU):
        return None
    if request.method == "GET" and not request.path.startswith(("/api/", "/ws/")):
        return redirect("/compte-suspendu")
    return jsonify({"erreur": "Ton compte est suspendu ou banni.", "sanction": True}), 403


def refus_si_fonction_restreinte(identifiant):
    """Une restriction retire des fonctionnalités sans fermer le compte : le garde refuse seulement
    les requêtes qui s'en servent (voir ENDPOINTS_RESTREINTS), avec un message qui dit jusqu'à quand."""
    fonction = ENDPOINTS_RESTREINTS.get(request.endpoint)
    if fonction is None:
        return None
    restriction = restrictions_actives(identifiant).get(fonction)
    if restriction is None:
        return None
    fin = f" jusqu'au {date_lisible(restriction['jusqua'])}" if restriction["jusqua"] else " tant que la restriction n'est pas levée"
    return (
        jsonify(
            {
                "erreur": f"{PHRASES_RESTRICTION[fonction]}{fin}. Ouvre ton tableau de bord pour voir pourquoi et tes options.",
                "restriction": {"fonction": fonction, "sanction_id": restriction["sanction_id"], "jusqua": restriction["jusqua"]},
            }
        ),
        403,
    )


# ============================================================
# 5. Côté membre : la page « Compte suspendu », l'examen, « J'ai compris »
# ============================================================
@moderation.get("/compte-suspendu")
def page_compte_suspendu():
    identifiant = session.get("utilisateur_id")
    if not identifiant:
        return redirect("/connexion")
    if compte_ferme(identifiant) is not None:
        return redirect("/compte-supprime")
    sanction = sanction_bloquante(identifiant)
    if sanction is None:
        return redirect("/")
    examen = etat_examen(sanction)
    nom = session.get("nom_utilisateur", "")
    reponse = render_template(
        "compte_suspendu.html",
        nom=nom,
        initiale=(nom[:1] or "?").upper(),
        teinte=teinte_de(nom),
        bannissement=sanction["type"] == "bannissement",
        motif=sanction["motif"],
        message=sanction["message"],
        depuis=sanction["cree_le"],
        depuis_texte=date_lisible(sanction["cree_le"]),
        jusqu=sanction["fin_le"],
        jusqu_texte=date_lisible(sanction["fin_le"]),
        examen=examen,
        longueur_examen=(EXAMEN_MIN, EXAMEN_MAX),
        sanction_id=sanction["id"],
    )
    reponse = make_response(reponse)
    # Cette page change dès que la sanction change : jamais gardée en mémoire par le navigateur.
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@moderation.get("/compte-bloque")
def page_compte_bloque():
    """Où arrive une personne dont l'adresse (ou le compte de réseau social) a été bannie
    quand elle essaie de créer un compte."""
    reponse = make_response(render_template("compte_suspendu.html", bloque=True, nom="", examen={}, longueur_examen=(0, 0)))
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@moderation.post("/api/compte-suspendu/examen")
def api_demander_examen():
    identifiant = session.get("utilisateur_id")
    if not identifiant:
        return jsonify({"erreur": "Connecte-toi pour continuer."}), 401
    sanction = sanction_bloquante(identifiant)
    if sanction is None:
        return jsonify({"erreur": "Ton compte n'est pas suspendu."}), 400
    if sanction["type"] != "suspension":
        return jsonify({"erreur": "Un bannissement ne peut pas faire l'objet d'une demande d'examen."}), 403
    donnees = tour.lire_json(request)
    corps, code = creer_examen(sanction, identifiant, donnees.get("message"))
    return jsonify(corps), code


@moderation.post("/api/avertissement/<int:sanction_id>/compris")
def api_avertissement_compris(sanction_id):
    identifiant = session.get("utilisateur_id")
    if not identifiant:
        return jsonify({"erreur": "Connecte-toi pour continuer."}), 401
    curseur = tour.db().execute(
        "UPDATE sanctions SET compris_le = ? WHERE id = ? AND utilisateur_id = ? "
        "AND type = 'avertissement' AND compris_le IS NULL",
        (tour.maintenant(), sanction_id, identifiant),
    )
    tour.db().commit()
    if curseur.rowcount == 0:
        return jsonify({"erreur": "Avertissement introuvable."}), 404
    tour.journaliser("avertissement_compris", cible_type="sanction", cible_id=sanction_id)
    return jsonify({"ok": True, "suivant": avertissement_en_attente(identifiant)})


# ============================================================
# 6. Côté administrateur : la fiche, les listes
# ============================================================
@moderation.get("/api/admin/membres/<int:membre_id>/moderation")
@api_admin_requise
def api_moderation_membre(membre_id):
    cible = trouver_cible(membre_id)
    if cible is None:
        return jsonify({"erreur": "Membre introuvable."}), 404
    droits, raison = droits_sur(g.membre_admin, cible)
    sanctions = [
        sanction_en_dict(ligne)
        for ligne in tour.db().execute("SELECT * FROM sanctions WHERE utilisateur_id = ? ORDER BY id DESC LIMIT 50", (membre_id,))
    ]
    examens = examens_avec_sanction(
        tour.db().execute("SELECT * FROM examens WHERE utilisateur_id = ? ORDER BY id DESC LIMIT 20", (membre_id,)).fetchall()
    )
    restrictions = [
        {"sanction_id": s["id"], "fonctions": s["fonctions"], "jusqu": s["fin_le"]}
        for s in sanctions
        if s["type"] == "restriction" and s["active"]
    ]
    bloquante = sanction_bloquante(membre_id)
    ferme = compte_ferme(membre_id)
    if ferme is not None:
        archive = tour.db().execute("SELECT email_envoye, telechargements FROM archives_donnees WHERE utilisateur_id = ? ORDER BY id DESC LIMIT 1", (membre_id,)).fetchone()
        statut = {
            "etat": "en_suppression",
            "supprime_le": ferme["supprime_le"],
            "purge_le": ferme["purge_le"],
            "email_envoye": archive["email_envoye"] if archive is not None else None,
            "telechargements": archive["telechargements"] if archive is not None else 0,
            "a_un_email": bool(cible["email"]),
        }
    elif bloquante is None:
        statut = {"etat": "actif"}
    elif bloquante["type"] == "bannissement":
        statut = {"etat": "banni", "sanction_id": bloquante["id"]}
    else:
        statut = {"etat": "suspendu", "sanction_id": bloquante["id"], "jusqu": bloquante["fin_le"]}
    return jsonify(
        {
            "statut": statut,
            "sanctions": sanctions,
            "examens": examens,
            "droits": droits,
            "raison": raison,
            "avertissements": sum(1 for s in sanctions if s["type"] == "avertissement" and not s["leve_le"]),
            "restrictions": restrictions,
            "motifs": [{"cle": cle, "libelle": libelle} for cle, libelle in MOTIFS.items()],
            "fonctions": [{"cle": cle, "libelle": libelle} for cle, libelle in FONCTIONS.items()],
            "limites": {"message": [MESSAGE_MIN, MESSAGE_MAX], "reponse": REPONSE_MAX},
            "a_mot_de_passe": bool(
                tour.db().execute("SELECT mot_de_passe_hash FROM utilisateurs WHERE id = ?", (g.membre_admin["id"],)).fetchone()["mot_de_passe_hash"]
            ),
        }
    )


@moderation.get("/api/admin/moderation/etats")
@api_admin_requise
def api_etats():
    """Pour la liste des membres : lesquels sont suspendus ou bannis, lesquels attendent un examen."""
    identifiants = []
    for morceau in request.args.get("ids", "").split(",")[:60]:
        if morceau.strip().isdigit():
            identifiants.append(int(morceau))
    etats = {}
    for identifiant in identifiants:
        bloquante = sanction_bloquante(identifiant)
        attente = tour.db().execute(
            "SELECT 1 FROM examens WHERE utilisateur_id = ? AND statut = 'attente' LIMIT 1", (identifiant,)
        ).fetchone()
        if compte_ferme(identifiant) is not None:
            etats[str(identifiant)] = {"etat": "en_suppression", "examen": False}
        elif bloquante is not None or attente is not None:
            etats[str(identifiant)] = {
                "etat": "banni" if bloquante is not None and bloquante["type"] == "bannissement" else ("suspendu" if bloquante is not None else "actif"),
                "examen": attente is not None,
            }
    return jsonify({"etats": etats})


@moderation.get("/api/admin/moderation/examens")
@api_admin_requise
def api_examens_en_attente():
    lignes = tour.db().execute(
        "SELECT e.*, u.nom_utilisateur AS nom FROM examens e JOIN utilisateurs u ON u.id = e.utilisateur_id "
        "WHERE e.statut = 'attente' ORDER BY e.id LIMIT 50"
    ).fetchall()
    examens = examens_avec_sanction(lignes)
    for examen, ligne in zip(examens, lignes):
        examen["nom"] = ligne["nom"]
    return jsonify({"examens": examens})


# ============================================================
# 7. Côté administrateur : les actions
# ============================================================
@moderation.post("/api/admin/membres/<int:membre_id>/sanction")
@api_admin_requise
def api_sanctionner(membre_id):
    donnees = tour.lire_json(request)
    type_sanction = donnees.get("type")
    if type_sanction not in TYPES_DIRECTS:
        return jsonify({"erreur": "Type de sanction inconnu."}), 400
    cible, erreur = preparer(membre_id, DROIT_DU_TYPE[type_sanction])
    if erreur:
        return erreur
    acteur = g.membre_admin

    motif_cle = donnees.get("motif")
    motif = MOTIFS.get(motif_cle)
    if motif is None:
        return jsonify({"erreur": "Choisis un motif."}), 400
    message = texte_propre(donnees.get("message"), MESSAGE_MIN, MESSAGE_MAX)
    if message is None:
        return jsonify({"erreur": f"Écris un message de {MESSAGE_MIN} à {MESSAGE_MAX} caractères : le membre le lira."}), 400
    fin_le = None
    fonctions = None
    if type_sanction in ("suspension", "restriction"):
        duree = donnees.get("duree")
        if duree not in DUREES:
            return jsonify({"erreur": "Choisis une durée."}), 400
        if DUREES[duree] is not None:
            fin_le = iso(datetime.now(timezone.utc) + DUREES[duree])
    if type_sanction == "restriction":
        choisies = donnees.get("fonctions")
        if not isinstance(choisies, list) or not choisies or any(cle not in FONCTIONS for cle in choisies):
            return jsonify({"erreur": "Choisis au moins une fonctionnalité à retirer."}), 400
        fonctions = ",".join(cle for cle in FONCTIONS if cle in choisies)

    bloquante = sanction_bloquante(membre_id)
    if bloquante is not None and bloquante["type"] == "bannissement":
        return jsonify({"erreur": "Ce membre est déjà banni."}), 409
    if bloquante is not None and type_sanction == "suspension":
        return jsonify({"erreur": "Ce membre est déjà suspendu : lève d'abord sa suspension pour en fixer une autre."}), 409

    if type_sanction != "avertissement":
        refus = verifier_mot_de_passe(acteur, donnees)
        if refus:
            return refus

    db = tour.db()
    curseur = db.execute(
        "INSERT INTO sanctions (utilisateur_id, nom_utilisateur, type, motif, message, par_id, par_nom, cree_le, fin_le, motif_cle, fonctions) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (cible["id"], cible["nom_utilisateur"], type_sanction, motif, message, acteur["id"], acteur["nom_utilisateur"], tour.maintenant(), fin_le, motif_cle, fonctions),
    )
    sanction_id = curseur.lastrowid
    if type_sanction == "bannissement":
        if cible["email"]:
            db.execute(
                "INSERT OR IGNORE INTO identites_bloquees (empreinte, genre, sanction_id, cree_le) VALUES (?, 'email', ?, ?)",
                (empreinte_email(cible["email"]), sanction_id, tour.maintenant()),
            )
        if cible["fournisseur"] and cible["identifiant_externe"]:
            db.execute(
                "INSERT OR IGNORE INTO identites_bloquees (empreinte, genre, sanction_id, cree_le) VALUES (?, 'social', ?, ?)",
                (empreinte_social(cible["fournisseur"], cible["identifiant_externe"]), sanction_id, tour.maintenant()),
            )
    db.commit()

    sujets = {
        "avertissement": "Avertissement sur ton compte PromptHub",
        "suspension": "Ton compte PromptHub est suspendu",
        "restriction": "Des fonctionnalités de ton compte PromptHub sont restreintes",
        "bannissement": "Ton compte PromptHub est banni",
    }
    envoye = prevenir_par_email(cible["email"], sujets[type_sanction], texte_email(type_sanction, cible["nom_utilisateur"], motif, message, fin_le))
    db.execute("UPDATE sanctions SET email_envoye = ? WHERE id = ?", (envoye, sanction_id))
    db.commit()

    if type_sanction in ("suspension", "bannissement"):
        fermer_connexions_directes(cible["id"])
    detail = f"{cible['nom_utilisateur']} : {motif}"
    if type_sanction in ("suspension", "restriction"):
        detail += f" ({donnees.get('duree')})"
    if fonctions:
        detail += " : " + ", ".join(FONCTIONS[cle] for cle in fonctions.split(","))
    tour.journaliser("sanction_" + type_sanction, cible_type="membre", cible_id=cible["id"], detail=detail)
    lier_au_signalement(donnees, type_sanction, sanction_id)
    ligne = db.execute("SELECT * FROM sanctions WHERE id = ?", (sanction_id,)).fetchone()
    return jsonify({"ok": True, "sanction": sanction_en_dict(ligne)}), 201


TEXTES_LEVEE = {
    "avertissement": "Ton avertissement a été retiré.",
    "suspension": "Ta suspension a été levée.",
    "restriction": "Ta restriction a été levée.",
    "suppression": "La sanction liée à ton contenu supprimé a été levée.",
    "bannissement": "Ton bannissement a été levé.",
}


def lever_sanction(ligne, acteur):
    """Marque une sanction comme levée, débloque les adresses d'un bannissement et clôt les
    demandes d'examen en attente. Ne valide rien : l'appelant a déjà vérifié les droits."""
    db = tour.db()
    db.execute(
        "UPDATE sanctions SET leve_le = ?, leve_par_nom = ? WHERE id = ? AND leve_le IS NULL",
        (tour.maintenant(), acteur["nom_utilisateur"], ligne["id"]),
    )
    if ligne["type"] == "bannissement":
        db.execute("DELETE FROM identites_bloquees WHERE sanction_id = ?", (ligne["id"],))
    db.execute(
        "UPDATE examens SET statut = 'accepte', decide_par_nom = ?, decide_le = ?, reponse = COALESCE(reponse, ?) "
        "WHERE sanction_id = ? AND statut = 'attente'",
        (acteur["nom_utilisateur"], tour.maintenant(), TEXTES_LEVEE.get(ligne["type"], "La sanction a été levée."), ligne["id"]),
    )
    db.commit()


@moderation.post("/api/admin/membres/<int:membre_id>/lever")
@api_admin_requise
def api_lever(membre_id):
    donnees = tour.lire_json(request)
    sanction_id = donnees.get("sanction_id")
    if not isinstance(sanction_id, int) or isinstance(sanction_id, bool):
        return jsonify({"erreur": "Sanction inconnue."}), 400
    ligne = tour.db().execute(
        "SELECT * FROM sanctions WHERE id = ? AND utilisateur_id = ? AND leve_le IS NULL", (sanction_id, membre_id)
    ).fetchone()
    if ligne is None:
        return jsonify({"erreur": "Sanction introuvable ou déjà levée."}), 404
    droit = "lever_bannissement" if ligne["type"] == "bannissement" else "lever_suspension"
    cible, erreur = preparer(membre_id, droit)
    if erreur:
        return erreur
    refus = verifier_mot_de_passe(g.membre_admin, donnees)
    if refus:
        return refus
    lever_sanction(ligne, g.membre_admin)
    if ligne["type"] in ("suspension", "bannissement"):
        prevenir_par_email(
            cible["email"],
            "Ton compte PromptHub est de nouveau accessible",
            f"Bonjour {cible['nom_utilisateur']},\n\nLa sanction qui touchait ton compte PromptHub a été levée. Tu peux de nouveau utiliser le site.",
        )
    elif ligne["type"] == "restriction":
        prevenir_par_email(
            cible["email"],
            "Ta restriction PromptHub est levée",
            f"Bonjour {cible['nom_utilisateur']},\n\nLa restriction qui touchait ton compte PromptHub a été levée : toutes les fonctionnalités te sont rendues.",
        )
    tour.journaliser("sanction_levee", cible_type="membre", cible_id=cible["id"], detail=f"{cible['nom_utilisateur']} : {ligne['type']} n° {ligne['id']}")
    return jsonify({"ok": True})


@moderation.post("/api/admin/examens/<int:examen_id>/decision")
@api_admin_requise
def api_decider_examen(examen_id):
    """Accepter ou refuser un appel. Accepter LÈVE la sanction (jamais de remise en ligne d'un
    contenu supprimé). Pour une restriction, `rendues` liste les fonctionnalités rendues : celles
    qui ne sont pas rendues restent restreintes (la sanction continue pour elles seules)."""
    donnees = tour.lire_json(request)
    decision = donnees.get("decision")
    if decision not in ("accepter", "refuser"):
        return jsonify({"erreur": "Décision inconnue."}), 400
    examen = tour.db().execute("SELECT * FROM examens WHERE id = ? AND statut = 'attente'", (examen_id,)).fetchone()
    if examen is None:
        return jsonify({"erreur": "Demande introuvable ou déjà traitée."}), 404
    cible, erreur = preparer(examen["utilisateur_id"], "decider_examen")
    if erreur:
        return erreur
    reponse = donnees.get("reponse")
    if reponse in (None, ""):
        reponse = None
    else:
        reponse = texte_propre(reponse, 1, REPONSE_MAX)
        if reponse is None:
            return jsonify({"erreur": f"La réponse doit faire au plus {REPONSE_MAX} caractères."}), 400
    acteur = g.membre_admin
    db = tour.db()
    sanction = db.execute("SELECT * FROM sanctions WHERE id = ?", (examen["sanction_id"],)).fetchone()
    if decision == "accepter":
        rendues = None
        restantes = []
        if sanction is not None and sanction["type"] == "restriction" and "rendues" in donnees:
            rendues = donnees.get("rendues")
            retirees = fonctions_en_liste(sanction["fonctions"])
            if not isinstance(rendues, list) or not rendues or any(cle not in retirees for cle in rendues):
                return jsonify({"erreur": "Choisis au moins une fonctionnalité à rendre, parmi celles qui sont restreintes."}), 400
            restantes = [cle for cle in retirees if cle not in rendues]
        refus = verifier_mot_de_passe(acteur, donnees)
        if refus:
            return refus
        if sanction is not None and sanction["leve_le"] is None:
            if restantes:
                # Acceptée en partie : la restriction continue, mais seulement pour les fonctionnalités gardées.
                db.execute("UPDATE sanctions SET fonctions = ? WHERE id = ?", (",".join(restantes), sanction["id"]))
            else:
                lever_sanction(sanction, acteur)
        type_sanction = sanction["type"] if sanction is not None else "suspension"
        if restantes:
            par_defaut = (
                "Ton appel a été accepté : l'accès est rendu à "
                + ", ".join(FONCTIONS[cle] for cle in rendues)
                + ". Reste restreint : "
                + ", ".join(FONCTIONS[cle] for cle in restantes)
                + "."
            )
        elif type_sanction == "suppression":
            par_defaut = "Ton appel a été accepté : la sanction est levée. Le contenu supprimé n'est pas remis en ligne."
        else:
            levee = TEXTES_LEVEE.get(type_sanction, "La sanction a été levée.")
            par_defaut = "Ton appel a été accepté : " + levee[0].lower() + levee[1:]
        db.execute(
            "UPDATE examens SET statut = 'accepte', decide_par_nom = ?, decide_le = ?, reponse = ?, rendues = ? WHERE id = ?",
            (
                acteur["nom_utilisateur"],
                tour.maintenant(),
                reponse or par_defaut,
                ",".join(rendues) if rendues else None,
                examen_id,
            ),
        )
        db.commit()
        sujet_acceptee = "Ton compte PromptHub est de nouveau accessible" if type_sanction == "suspension" and not restantes else "Ta demande d'examen PromptHub a été acceptée"
        prevenir_par_email(
            cible["email"],
            sujet_acceptee,
            f"Bonjour {cible['nom_utilisateur']},\n\nTa demande d'examen a été acceptée. {reponse or par_defaut}\n\nTu peux voir les détails dans ton tableau de bord.",
        )
    else:
        db.execute(
            "UPDATE examens SET statut = 'refuse', decide_par_nom = ?, decide_le = ?, reponse = ? WHERE id = ?",
            (acteur["nom_utilisateur"], tour.maintenant(), reponse or "Ta demande a été examinée : la décision est maintenue.", examen_id),
        )
        db.commit()
    tour.journaliser("examen_decide", cible_type="membre", cible_id=cible["id"], detail=f"{cible['nom_utilisateur']} : {decision}")
    return jsonify({"ok": True})


# ---------- Supprimer un contenu (vidéo ou prompt) ----------
def contenus_du_membre(membre_id):
    base = tour.db()
    prompts = base.execute(
        "SELECT id, titre, categorie, cree_le FROM prompts WHERE auteur_id = ? ORDER BY id DESC LIMIT 100", (membre_id,)
    ).fetchall()
    videos = base.execute(
        "SELECT id, titre, genre, cree_le FROM videos_espace WHERE utilisateur_id = ? ORDER BY id DESC LIMIT 100", (membre_id,)
    ).fetchall()
    return (
        [{"id": p["id"], "titre": p["titre"], "categorie": p["categorie"], "cree_le": p["cree_le"]} for p in prompts],
        [{"id": v["id"], "titre": v["titre"], "genre": v["genre"], "cree_le": v["cree_le"]} for v in videos],
    )


@moderation.get("/api/admin/membres/<int:membre_id>/contenus")
@api_admin_requise
def api_contenus_membre(membre_id):
    """Les prompts et les vidéos d'un membre : la liste où l'administrateur choisit ce qu'il supprime."""
    if trouver_cible(membre_id) is None:
        return jsonify({"erreur": "Membre introuvable."}), 404
    prompts, videos = contenus_du_membre(membre_id)
    return jsonify({"prompts": prompts, "videos": videos})


def copie_du_contenu(objet, contenu_id, membre_id):
    """La copie (dict) du contenu qui va disparaître, ou None s'il n'existe pas ou n'est pas à ce membre."""
    base = tour.db()
    if objet == "prompt":
        ligne = base.execute(
            "SELECT id, titre, contenu, categorie, cree_le FROM prompts WHERE id = ? AND auteur_id = ?", (contenu_id, membre_id)
        ).fetchone()
        if ligne is None:
            return None
        etiquettes = [
            tag["nom"]
            for tag in base.execute(
                "SELECT t.nom FROM tags t JOIN prompts_tags pt ON pt.tag_id = t.id WHERE pt.prompt_id = ? ORDER BY t.nom", (contenu_id,)
            )
        ]
        return {
            "genre": "prompt",
            "titre": ligne["titre"],
            "texte": ligne["contenu"][:600],
            "categorie": ligne["categorie"],
            "tags": etiquettes,
            "cree_le": ligne["cree_le"],
        }
    ligne = base.execute(
        "SELECT id, titre, description, url, genre, cree_le FROM videos_espace WHERE id = ? AND utilisateur_id = ?", (contenu_id, membre_id)
    ).fetchone()
    if ligne is None:
        return None
    return {
        "genre": "video",
        "titre": ligne["titre"],
        "texte": (ligne["description"] or "")[:600],
        "url": ligne["url"],
        "support": ligne["genre"],
        "cree_le": ligne["cree_le"],
    }


def effacer_le_contenu(objet, contenu_id):
    """Supprime vraiment le contenu (et ce qui en dépend : commentaires, favoris, notes, étiquettes)."""
    base = tour.db()
    if objet == "prompt":
        base.execute(
            "DELETE FROM votes_commentaires WHERE commentaire_id IN (SELECT id FROM commentaires WHERE prompt_id = ?)", (contenu_id,)
        )
        base.execute("DELETE FROM commentaires WHERE prompt_id = ?", (contenu_id,))
        base.execute("DELETE FROM favoris WHERE prompt_id = ?", (contenu_id,))
        base.execute("DELETE FROM notes WHERE prompt_id = ?", (contenu_id,))
        base.execute("DELETE FROM prompts_tags WHERE prompt_id = ?", (contenu_id,))
        # Une vidéo qui illustrait ce prompt reste en place, sans lien.
        base.execute("UPDATE videos_espace SET prompt_id = NULL WHERE prompt_id = ?", (contenu_id,))
        base.execute("DELETE FROM prompts WHERE id = ?", (contenu_id,))
    else:
        base.execute("DELETE FROM videos_espace WHERE id = ?", (contenu_id,))


@moderation.post("/api/admin/membres/<int:membre_id>/contenu/retirer")
@api_admin_requise
def api_retirer_contenu(membre_id):
    """Supprime une vidéo ou un prompt d'un membre, avec un motif. Une copie reste dans la sanction :
    le membre la voit dans son tableau de bord (aperçu, règle concernée, options)."""
    donnees = tour.lire_json(request)
    objet = donnees.get("objet")
    contenu_id = donnees.get("contenu_id")
    if objet not in ("prompt", "video") or not isinstance(contenu_id, int) or isinstance(contenu_id, bool):
        return jsonify({"erreur": "Choisis le contenu à supprimer."}), 400
    cible, erreur = preparer(membre_id, "retirer_contenu")
    if erreur:
        return erreur
    motif_cle = donnees.get("motif")
    motif = MOTIFS.get(motif_cle)
    if motif is None:
        return jsonify({"erreur": "Choisis un motif."}), 400
    message = texte_propre(donnees.get("message"), MESSAGE_MIN, MESSAGE_MAX)
    if message is None:
        return jsonify({"erreur": f"Écris un message de {MESSAGE_MIN} à {MESSAGE_MAX} caractères : le membre le lira."}), 400
    copie = copie_du_contenu(objet, contenu_id, membre_id)
    if copie is None:
        return jsonify({"erreur": "Ce contenu n'existe plus ou n'appartient pas à ce membre."}), 404
    acteur = g.membre_admin
    refus = verifier_mot_de_passe(acteur, donnees)
    if refus:
        return refus

    db = tour.db()
    effacer_le_contenu(objet, contenu_id)
    curseur = db.execute(
        "INSERT INTO sanctions (utilisateur_id, nom_utilisateur, type, motif, message, par_id, par_nom, cree_le, motif_cle, objet, contenu) "
        "VALUES (?, ?, 'suppression', ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            cible["id"], cible["nom_utilisateur"], motif, message, acteur["id"], acteur["nom_utilisateur"],
            tour.maintenant(), motif_cle, objet, json.dumps(copie, ensure_ascii=False),
        ),
    )
    sanction_id = curseur.lastrowid
    db.commit()
    envoye = prevenir_par_email(
        cible["email"], "Un de tes contenus PromptHub a été supprimé", texte_email("suppression", cible["nom_utilisateur"], motif, message, None)
    )
    db.execute("UPDATE sanctions SET email_envoye = ? WHERE id = ?", (envoye, sanction_id))
    db.commit()
    tour.journaliser(
        "contenu_retire", cible_type="membre", cible_id=cible["id"],
        detail=f"{cible['nom_utilisateur']} : {'vidéo' if objet == 'video' else 'prompt'} « {copie['titre'][:60]} » ({motif})",
    )
    lier_au_signalement(donnees, "contenu_retire", sanction_id)
    ligne = db.execute("SELECT * FROM sanctions WHERE id = ?", (sanction_id,)).fetchone()
    return jsonify({"ok": True, "sanction": sanction_en_dict(ligne)}), 201


@moderation.post("/api/admin/membres/<int:membre_id>/role")
@api_admin_requise
def api_changer_role(membre_id):
    donnees = tour.lire_json(request)
    nommer = donnees.get("admin")
    if not isinstance(nommer, bool):
        return jsonify({"erreur": "Indique si le membre devient administrateur."}), 400
    cible, erreur = preparer(membre_id, "nommer" if nommer else "retirer")
    if erreur:
        return erreur
    if nommer and sanction_bloquante(membre_id) is not None:
        return jsonify({"erreur": "Ce membre est suspendu ou banni : il ne peut pas être nommé administrateur."}), 409
    refus = verifier_mot_de_passe(g.membre_admin, donnees)
    if refus:
        return refus
    tour.db().execute("UPDATE utilisateurs SET est_admin = ? WHERE id = ?", (1 if nommer else 0, membre_id))
    tour.db().commit()
    if not nommer:
        tour.deconnecter_admin(membre_id)
    tour.journaliser("admin_nomme" if nommer else "admin_retire", cible_type="membre", cible_id=membre_id, detail=cible["nom_utilisateur"])
    return jsonify({"ok": True})


def images_a_effacer(base, utilisateur_id):
    """Les noms des images envoyées dans les messages qui vont disparaître avec le compte."""
    lignes = base.execute(
        "SELECT image FROM messages WHERE image IS NOT NULL AND (auteur_id = ? OR conversation_id IN ("
        "SELECT c.id FROM conversations c JOIN membres_conversation m ON m.conversation_id = c.id "
        "WHERE c.type = 'prive' AND m.utilisateur_id = ?))",
        (utilisateur_id, utilisateur_id),
    ).fetchall()
    return [ligne[0] for ligne in lignes]


@moderation.post("/api/admin/membres/<int:membre_id>/supprimer")
@api_admin_requise
def api_supprimer_membre(membre_id):
    """Ferme le compte en deux temps (voir donnees_membre.py) : tout de suite, ses données sont effacées du site
    et le membre reçoit par e-mail un lien pour télécharger une archive ; 30 jours plus tard, le compte et
    l'archive sont effacés pour de bon."""
    donnees = tour.lire_json(request)
    cible, erreur = preparer(membre_id, "supprimer")
    if erreur:
        return erreur
    if cible["supprime_le"]:
        return jsonify({"erreur": "Ce compte est déjà fermé : il sera effacé définitivement à la fin des 30 jours."}), 409
    if donnees.get("confirmation") != cible["nom_utilisateur"]:
        return jsonify({"erreur": "Retape exactement le pseudo du membre pour confirmer."}), 400
    refus = verifier_mot_de_passe(g.membre_admin, donnees)
    if refus:
        return refus
    if FERMER_COMPTE is None:
        return jsonify({"erreur": "La fermeture de compte n'est pas branchée (voir enregistrer_donnees dans app.py)."}), 500

    try:
        resultat = FERMER_COMPTE(membre_id, request.host_url)
    except Exception as erreur:
        statut = getattr(erreur, "statut", None)
        if statut is None:
            raise
        return jsonify({"erreur": erreur.message}), statut
    # Pas de cible_id : le numéro du compte peut être réattribué à un futur inscrit une fois le compte effacé.
    tour.journaliser("membre_ferme", detail=cible["nom_utilisateur"])
    return jsonify({"ok": True, "purge_le": resultat["purge_le"], "email": resultat["email"]})


# ============================================================
# 8. Branchement sur l'application (une ligne dans app.py)
# ============================================================
def enregistrer_sanctions(application, courrier=None):
    """À appeler une fois dans app.py, APRÈS enregistrer_admin : crée les tables, ajoute les
    nouvelles actions au journal et active le garde et les routes ci-dessus.

    courrier : la fonction qui envoie un e-mail, courrier(adresse, sujet, texte) -> True/False."""
    global COURRIER, CLE
    COURRIER = courrier
    CLE = str(application.secret_key or "prompthub").encode("utf-8")
    tour.CATALOGUE.update(NOUVELLES_ACTIONS)
    creer_tables()
    application.register_blueprint(moderation)
    