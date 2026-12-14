"""PromptHub : la tour de contrôle (page d'administration privée).

Tout ce qui concerne l'administration vit dans ce fichier, pour ne pas alourdir app.py :
app.py n'a besoin que de deux lignes pour l'activer (voir enregistrer_admin tout en bas).

Ce que fait ce module :
- il tient un JOURNAL D'ACTIVITÉ : qui a fait quoi, quand, depuis quelle adresse IP
  (inscription, connexion, prompt publié, commentaire, message envoyé...). Il n'y a rien à
  ajouter dans app.py, messagerie.py ou espace.py : un seul crochet (suivre_requete) regarde
  chaque réponse du site et écrit l'événement qui correspond (voir REGLES) ;
- il compte discrètement les visites (pages vues, visiteurs uniques par jour) ;
- il sert la page /admin et l'API /api/admin/... qui l'alimente, réservées aux
  administrateurs ;
- il pousse chaque nouvel événement en direct aux administrateurs connectés (WebSocket
  /ws/admin).

Vie privée : le journal ne garde JAMAIS un mot de passe, un code, ni le contenu d'un message
privé (seulement « un message a été envoyé dans telle conversation »). Les adresses IP sont
effacées au bout de 90 jours, les événements au bout de 12 mois (voir purger_le_vieux). Les
actions des administrateurs, elles, ne sont jamais effacées.

Niveaux : le PROPRIÉTAIRE est le compte dont l'e-mail (confirmé) figure dans
admin_config.json. Un ADMINISTRATEUR est un autre compte avec est_admin = 1. Les
administrateurs seront nommés depuis cette page (étape suivante).

Attention pour la mise en ligne (phase 6) : comme la messagerie, les compteurs en mémoire et
la liste des connexions en direct vivent dans UN seul processus Python.
"""

import atexit
import hashlib
import hmac
import json
import socket
import sqlite3
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import wraps
from importlib import metadata
from pathlib import Path
from urllib.parse import urlparse

from flask import Blueprint, abort, current_app, g, jsonify, redirect, render_template, request, session

from messagerie import connexions as connexions_messagerie
from messagerie import origine_autorisee, sock, verrou_connexions

DOSSIER = Path(__file__).resolve().parent
CHEMIN_BASE = DOSSIER / "prompthub.db"

admin = Blueprint("admin", __name__)

# ---------- Réglages ----------
CONSERVATION_JOURNAL_JOURS = 365  # 12 mois (sauf les actions des administrateurs)
CONSERVATION_IP_JOURS = 90  # au-delà, l'adresse IP est effacée de la ligne
CONSERVATION_VISITES_JOURS = 90  # empreintes de visiteurs uniques
def regle_code_reinit_echec(c):
    # Code faux (400) ou trop d'essais (429). Un code mal formé (« 12 ») n'est pas une devinette.
    if c.statut == 429 or (c.statut == 400 and c.reponse.get("erreur") == "Code incorrect ou expiré."):
        return {
            "action": "code_reinit_echec",
            "detail": masquer(session.get("reinit_email")),
            "sans_membre": True,
        }


def regle_code_reinit_renvoye(c):
    if c.statut == 200:
        return {"action": "mot_de_passe_demande", "detail": masquer(session.get("reinit_email")), "sans_membre": True}


def regle_mot_de_passe_change(c):
    if c.statut == 200:
        return {"action": "mot_de_passe_change"}
    
    
SECONDES_EN_LIGNE = 300  # « en ligne » = une requête dans les 5 dernières minutes
SECONDES_ENTRE_VIDAGES = 20  # les compteurs de visites sont écrits par paquets
SECONDES_ENTRE_PURGES = 3600
PERIODES_PERMISES = (7, 30, 90)
LIGNES_JOURNAL_MAX = 100
MEMBRES_PAR_PAGE = 25

# Qui est propriétaire, et où se trouve le serveur Java d'idées : app.py les donne à
# enregistrer_admin (ce module n'importe jamais app.py).
PROPRIETAIRES = set()
URL_SERVEUR_IDEES = ""
CLE_EMPREINTE = b"prompthub"
DEMARRAGE = time.time()

# Chaque action du journal : (catégorie, gravité, phrase affichée après le nom du membre).
CATALOGUE = {
    "inscription": ("compte", "info", "a créé un compte"),
    "email_confirme": ("compte", "info", "a confirmé son adresse e-mail"),
    "connexion": ("compte", "info", "s'est connecté"),
    "deconnexion": ("compte", "info", "s'est déconnecté"),
    "profil_modifie": ("compte", "info", "a modifié son profil"),
    "video_ajoutee": ("compte", "info", "a ajouté une vidéo à son profil"),
    "video_supprimee": ("compte", "info", "a retiré une vidéo de son profil"),
    "mot_de_passe_demande": ("securite", "info", "Lien de réinitialisation demandé"),
    "mot_de_passe_reinitialise": ("securite", "attention", "a changé son mot de passe"),
    "mot_de_passe_change": ("securite", "attention", "a défini un nouveau mot de passe depuis son compte"),
    "code_reinit_echec": ("securite", "attention", "Code de réinitialisation refusé"),
    "connexion_echec": ("securite", "attention", "Échec de connexion"),
    "limite_atteinte": ("securite", "attention", "Limite de requêtes atteinte"),
    "admin_acces_refuse": ("securite", "alerte", "Accès refusé à la tour de contrôle"),
    "prompt_publie": ("bibliotheque", "info", "a publié un prompt"),
    "prompt_modifie": ("bibliotheque", "info", "a modifié un prompt"),
    "prompt_supprime": ("bibliotheque", "info", "a supprimé un prompt"),
    "favori_ajoute": ("bibliotheque", "info", "a ajouté un favori"),
    "favori_retire": ("bibliotheque", "info", "a retiré un favori"),
    "note": ("bibliotheque", "info", "a noté un prompt"),
    "commentaire_publie": ("bibliotheque", "info", "a commenté un prompt"),
    "commentaire_supprime": ("bibliotheque", "info", "a supprimé un commentaire"),
    "vote_commentaire": ("bibliotheque", "info", "a voté sur un commentaire"),
    "conversation_creee": ("messagerie", "info", "a ouvert une conversation privée"),
    "groupe_cree": ("messagerie", "info", "a créé un groupe"),
    "groupe_renomme": ("messagerie", "info", "a renommé un groupe"),
    "groupe_membres_ajoutes": ("messagerie", "info", "a ajouté des membres à un groupe"),
    "groupe_membre_retire": ("messagerie", "info", "a retiré un membre d'un groupe"),
    "message_envoye": ("messagerie", "info", "a envoyé un message"),
    "message_supprime": ("messagerie", "info", "a supprimé un message"),
    "generateur_utilise": ("generateur", "info", "a utilisé le générateur"),
    "admin_acces": ("admin", "info", "a ouvert la tour de contrôle"),
    "admin_fiche_consultee": ("admin", "info", "a consulté la fiche d'un membre"),
    "prompt_modifie_admin": ("admin", "attention", "a modifié le prompt d'un autre membre"),
    "prompt_supprime_admin": ("admin", "attention", "a supprimé le prompt d'un autre membre"),
    "commentaire_supprime_admin": ("admin", "attention", "a supprimé le commentaire d'un autre membre"),
}
CATEGORIES_JOURNAL = ("compte", "bibliotheque", "messagerie", "generateur", "securite", "admin")
# Ce qui compte comme « activité des membres » dans les courbes (ni la sécurité ni l'admin).
CATEGORIES_ACTIVITE = ("compte", "bibliotheque", "messagerie", "generateur")


# ============================================================
# 1. Base de données
# ============================================================
def creer_tables():
    """Crée les tables de ce module (rien n'est modifié dans les tables existantes)."""
    connexion = sqlite3.connect(CHEMIN_BASE)
    try:
        connexion.executescript(
            """
            -- Le journal d'activité : une ligne par événement. nom_utilisateur est copié au
            -- moment de l'événement, pour que l'historique reste lisible même si le compte
            -- est supprimé ensuite. cible_type / cible_id : l'objet concerné (un prompt, une
            -- conversation, un membre...). adresse_ip est effacée après 90 jours.
            CREATE TABLE IF NOT EXISTS journal_activite (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                cree_le         TEXT    NOT NULL,
                utilisateur_id  INTEGER,
                nom_utilisateur TEXT,
                action          TEXT    NOT NULL,
                categorie       TEXT    NOT NULL,
                gravite         TEXT    NOT NULL DEFAULT 'info',
                cible_type      TEXT,
                cible_id        INTEGER,
                detail          TEXT,
                adresse_ip      TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_journal_date ON journal_activite(cree_le);
            CREATE INDEX IF NOT EXISTS idx_journal_membre ON journal_activite(utilisateur_id, id);
            CREATE INDEX IF NOT EXISTS idx_journal_action ON journal_activite(action, id);

            -- Petits compteurs par jour (pages vues, idées demandées...). jour : "2026-12-11" (UTC).
            CREATE TABLE IF NOT EXISTS compteurs_jour (
                jour   TEXT    NOT NULL,
                cle    TEXT    NOT NULL,
                valeur INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (jour, cle)
            );

            -- Visiteurs uniques : une empreinte par jour et par visiteur. Elle mélange l'adresse
            -- IP, le navigateur, le jour et la clé secrète du site : impossible de retrouver
            -- l'adresse, et d'un jour à l'autre l'empreinte change.
            CREATE TABLE IF NOT EXISTS visiteurs_jour (
                jour      TEXT NOT NULL,
                empreinte TEXT NOT NULL,
                PRIMARY KEY (jour, empreinte)
            ) WITHOUT ROWID;

            -- Membres actifs : un membre connecté compte une fois par jour où il visite le site.
            CREATE TABLE IF NOT EXISTS membres_actifs_jour (
                jour           TEXT    NOT NULL,
                utilisateur_id INTEGER NOT NULL,
                PRIMARY KEY (jour, utilisateur_id)
            ) WITHOUT ROWID;
            """
        )
        connexion.commit()
    finally:
        connexion.close()


def db():
    """Ouvre la base une seule fois par requête (comme get_db dans app.py)."""
    if "db_admin" not in g:
        g.db_admin = sqlite3.connect(CHEMIN_BASE, timeout=10)
        g.db_admin.row_factory = sqlite3.Row
    return g.db_admin


@admin.teardown_app_request
def fermer_db(erreur=None):
    connexion = g.pop("db_admin", None)
    if connexion is not None:
        connexion.close()


def maintenant():
    """L'heure UTC au format du journal : "2026-12-11T20:03:00Z"."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def aujourdhui():
    return datetime.now(timezone.utc).date()


def compter(sql, parametres=()):
    return db().execute(sql, parametres).fetchone()[0]


# ============================================================
# 2. Qui est administrateur ?
# ============================================================
def role_de(ligne):
    """"proprietaire", "admin" ou "membre". Le propriétaire est le compte dont l'e-mail
    (confirmé) figure dans admin_config.json."""
    if not ligne["est_admin"]:
        return "membre"
    email = (ligne["email"] or "").lower()
    if email and email in PROPRIETAIRES and ligne["email_verifie"]:
        return "proprietaire"
    return "admin"


def membre_admin():
    """La ligne du membre connecté s'il est administrateur, sinon None. La base fait foi
    (pas la session) : un administrateur dont les droits ont été retirés est refusé tout de
    suite, sans attendre qu'il se reconnecte."""
    identifiant = session.get("utilisateur_id")
    if not identifiant:
        return None
    ligne = db().execute(
        "SELECT id, nom_utilisateur, email, email_verifie, est_admin FROM utilisateurs WHERE id = ?",
        (identifiant,),
    ).fetchone()
    if ligne is None or not ligne["est_admin"]:
        return None
    return ligne


def page_admin_requise(vue):
    """Pour une page : sans compte, vers la connexion (et retour ici ensuite) ; avec un
    compte qui n'est pas administrateur, une page « introuvable »."""

    @wraps(vue)
    def protegee(*args, **kwargs):
        if "utilisateur_id" not in session:
            return redirect("/connexion")
        membre = membre_admin()
        if membre is None:
            journaliser("admin_acces_refuse", detail=request.path[:100])
            abort(404)
        g.membre_admin = membre
        return vue(*args, **kwargs)

    return protegee


def api_admin_requise(vue):
    """Pour l'API : la même réponse « introuvable » pour un visiteur et pour un membre
    ordinaire, afin de ne rien révéler de ce qui existe."""

    @wraps(vue)
    def protegee(*args, **kwargs):
        membre = membre_admin()
        if membre is None:
            if "utilisateur_id" in session:
                journaliser("admin_acces_refuse", detail=request.path[:100])
            return jsonify({"erreur": "Introuvable."}), 404
        g.membre_admin = membre
        return vue(*args, **kwargs)

    return protegee


# ============================================================
# 3. Le journal : écrire un événement et le pousser en direct
# ============================================================
ABONNES = {}  # ws -> (identifiant du membre, verrou d'écriture)
VERROU_ABONNES = threading.Lock()
DERNIERE_ERREUR = [0.0]


def signaler_erreur(erreur):
    """Le suivi ne doit jamais casser une page : on note l'erreur dans la console du
    serveur (au plus une fois par minute) et on continue."""
    maintenant_s = time.monotonic()
    if maintenant_s - DERNIERE_ERREUR[0] > 60:
        DERNIERE_ERREUR[0] = maintenant_s
        print("[admin] suivi de l'activité impossible :", repr(erreur), file=sys.stderr)


def evenement_en_dict(ligne):
    libelle = CATALOGUE.get(ligne["action"], (None, None, ligne["action"]))[2]
    return {
        "id": ligne["id"],
        "le": ligne["cree_le"],
        "utilisateur_id": ligne["utilisateur_id"],
        "nom": ligne["nom_utilisateur"],
        "action": ligne["action"],
        "libelle": libelle,
        "categorie": ligne["categorie"],
        "gravite": ligne["gravite"],
        "cible_type": ligne["cible_type"],
        "cible_id": ligne["cible_id"],
        "detail": ligne["detail"],
        "ip": ligne["adresse_ip"],
    }


def journaliser(action, utilisateur_id=None, nom=None, cible_type=None, cible_id=None, detail=None, ip=None):
    """Écrit un événement dans le journal, puis le pousse en direct aux administrateurs
    connectés. Sans argument de membre, c'est le membre connecté qui est noté. Ne lève
    jamais d'exception. Renvoie l'événement (un dictionnaire) ou None."""
    try:
        categorie, gravite, _ = CATALOGUE[action]
        if utilisateur_id is None and nom is None:
            utilisateur_id = session.get("utilisateur_id")
            nom = session.get("nom_utilisateur")
        if ip is None:
            ip = request.remote_addr
        if detail is not None:
            detail = str(detail)[:200]
        connexion = sqlite3.connect(CHEMIN_BASE, timeout=10)
        connexion.row_factory = sqlite3.Row
        try:
            curseur = connexion.execute(
                "INSERT INTO journal_activite "
                "(cree_le, utilisateur_id, nom_utilisateur, action, categorie, gravite, cible_type, cible_id, detail, adresse_ip) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (maintenant(), utilisateur_id, nom, action, categorie, gravite, cible_type, cible_id, detail, ip),
            )
            connexion.commit()
            ligne = connexion.execute("SELECT * FROM journal_activite WHERE id = ?", (curseur.lastrowid,)).fetchone()
        finally:
            connexion.close()
        evenement = evenement_en_dict(ligne)
        diffuser_aux_admins({"type": "evenement", "evenement": evenement})
        return evenement
    except Exception as erreur:  # le suivi ne doit jamais casser le site
        signaler_erreur(erreur)
        return None


def diffuser_aux_admins(evenement):
    """Envoie un événement à tous les onglets d'administration ouverts."""
    texte = json.dumps(evenement)
    with VERROU_ABONNES:
        cibles = list(ABONNES.items())
    for ws, (_, verrou) in cibles:
        try:
            with verrou:
                ws.send(texte)
        except Exception:
            retirer_abonne(ws)


def retirer_abonne(ws):
    with VERROU_ABONNES:
        ABONNES.pop(ws, None)


def deconnecter_admin(utilisateur_id):
    """Ferme les flux en direct d'un membre (à appeler quand ses droits d'administrateur
    lui sont retirés)."""
    with VERROU_ABONNES:
        cibles = [ws for ws, (identifiant, _) in ABONNES.items() if identifiant == utilisateur_id]
    for ws in cibles:
        try:
            ws.close(reason=1008, message="Droits retirés")
        except Exception:
            pass
        retirer_abonne(ws)


@sock.route("/ws/admin")
def flux_admin(ws):
    """Le WebSocket de la tour de contrôle : ouvert par la page /admin, il reçoit chaque
    nouvel événement du journal à l'instant où il est écrit. Il n'écoute rien en retour."""
    membre = membre_admin()
    if membre is None or not origine_autorisee():
        ws.close(reason=1008, message="Non autorisé")
        return

    verrou = threading.Lock()
    with VERROU_ABONNES:
        ABONNES[ws] = (membre["id"], verrou)
    try:
        with verrou:
            ws.send(json.dumps({"type": "pret"}))
        while True:
            ws.receive()
    finally:
        retirer_abonne(ws)


# ============================================================
# 4. Présence et visites
# ============================================================
ACTIVITE = {}  # identifiant du membre -> [dernier instant (monotonic), dernière page]
VERROU_ACTIVITE = threading.Lock()
VERROU_COMPTEURS = threading.Lock()
COMPTEURS = Counter()  # (jour, clé) -> nombre, en attente d'être écrit
VISITEURS_EN_ATTENTE = set()  # (jour, empreinte)
ACTIFS_EN_ATTENTE = set()  # (jour, identifiant du membre)
ETAT_VIDAGE = {"dernier": time.monotonic(), "purge": 0.0, "derniere_purge": None}


def noter_presence(utilisateur_id, page):
    with VERROU_ACTIVITE:
        precedent = ACTIVITE.get(utilisateur_id)
        ACTIVITE[utilisateur_id] = [time.monotonic(), page or (precedent[1] if precedent else "")]


def membres_en_ligne():
    """[(identifiant, secondes depuis la dernière requête, dernière page)], le plus récent d'abord."""
    limite = time.monotonic() - SECONDES_EN_LIGNE
    with VERROU_ACTIVITE:
        for identifiant in [cle for cle, valeur in ACTIVITE.items() if valeur[0] < limite - 3600]:
            del ACTIVITE[identifiant]
        actuels = [(cle, valeur[0], valeur[1]) for cle, valeur in ACTIVITE.items() if valeur[0] >= limite]
    maintenant_s = time.monotonic()
    return sorted(((cle, int(maintenant_s - instant), page) for cle, instant, page in actuels), key=lambda ligne: ligne[1])


def empreinte_visiteur(jour):
    texte = "|".join((jour, request.remote_addr or "", request.headers.get("User-Agent", "")[:200]))
    return hmac.new(CLE_EMPREINTE, texte.encode("utf-8"), hashlib.sha256).hexdigest()[:20]


def compter_visite(utilisateur_id):
    jour = aujourdhui().isoformat()
    with VERROU_COMPTEURS:
        COMPTEURS[(jour, "pages_vues")] += 1
        VISITEURS_EN_ATTENTE.add((jour, empreinte_visiteur(jour)))
        if utilisateur_id:
            ACTIFS_EN_ATTENTE.add((jour, utilisateur_id))


def compter_evenement(cle):
    with VERROU_COMPTEURS:
        COMPTEURS[(aujourdhui().isoformat(), cle)] += 1


def vider_compteurs(force=False):
    """Écrit en base les compteurs gardés en mémoire (au plus toutes les 20 secondes, pour ne
    pas écrire à chaque page vue)."""
    if not force and time.monotonic() - ETAT_VIDAGE["dernier"] < SECONDES_ENTRE_VIDAGES:
        return
    with VERROU_COMPTEURS:
        ETAT_VIDAGE["dernier"] = time.monotonic()
        compteurs = dict(COMPTEURS)
        visiteurs = list(VISITEURS_EN_ATTENTE)
        actifs = list(ACTIFS_EN_ATTENTE)
        COMPTEURS.clear()
        VISITEURS_EN_ATTENTE.clear()
        ACTIFS_EN_ATTENTE.clear()
    if not (compteurs or visiteurs or actifs):
        return
    try:
        connexion = sqlite3.connect(CHEMIN_BASE, timeout=10)
        try:
            connexion.executemany(
                "INSERT INTO compteurs_jour (jour, cle, valeur) VALUES (?, ?, ?) "
                "ON CONFLICT(jour, cle) DO UPDATE SET valeur = valeur + excluded.valeur",
                [(jour, cle, nombre) for (jour, cle), nombre in compteurs.items()],
            )
            connexion.executemany("INSERT OR IGNORE INTO visiteurs_jour (jour, empreinte) VALUES (?, ?)", visiteurs)
            connexion.executemany("INSERT OR IGNORE INTO membres_actifs_jour (jour, utilisateur_id) VALUES (?, ?)", actifs)
            connexion.commit()
        finally:
            connexion.close()
    except Exception as erreur:
        signaler_erreur(erreur)


def purger_le_vieux(force=False):
    """Efface ce qui a dépassé sa durée de conservation (voir les CONSERVATION_... plus haut).
    Appelée au démarrage, puis au plus une fois par heure."""
    if not force and time.monotonic() - ETAT_VIDAGE["purge"] < SECONDES_ENTRE_PURGES and ETAT_VIDAGE["purge"]:
        return
    ETAT_VIDAGE["purge"] = time.monotonic() or 1.0
    maintenant_utc = datetime.now(timezone.utc)
    limite_journal = (maintenant_utc - timedelta(days=CONSERVATION_JOURNAL_JOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    limite_ip = (maintenant_utc - timedelta(days=CONSERVATION_IP_JOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    limite_visites = (maintenant_utc - timedelta(days=CONSERVATION_VISITES_JOURS)).date().isoformat()
    try:
        connexion = sqlite3.connect(CHEMIN_BASE, timeout=10)
        try:
            connexion.execute("DELETE FROM journal_activite WHERE cree_le < ? AND categorie != 'admin'", (limite_journal,))
            connexion.execute(
                "UPDATE journal_activite SET adresse_ip = NULL WHERE cree_le < ? AND adresse_ip IS NOT NULL", (limite_ip,)
            )
            connexion.execute("DELETE FROM visiteurs_jour WHERE jour < ?", (limite_visites,))
            connexion.execute("DELETE FROM membres_actifs_jour WHERE jour < ?", (limite_journal[:10],))
            connexion.commit()
        finally:
            connexion.close()
        ETAT_VIDAGE["derniere_purge"] = maintenant()
    except Exception as erreur:
        signaler_erreur(erreur)


# ============================================================
# 5. Les règles : quelle réponse du site donne quel événement
# ============================================================
# Chaque règle reçoit un petit objet (c) avec : c.statut (le code de la réponse), c.reponse
# (le JSON renvoyé, ou {}), c.requete (le JSON reçu, ou {}), c.vue (les morceaux de
# l'adresse, comme prompt_id), c.avant (ce que before_request a retenu AVANT l'action, par
# exemple l'auteur d'un prompt qui va être supprimé), c.membre_id et c.nom (le membre connecté,
# ou None). Elle renvoie un dictionnaire (action, detail, cible_type, cible_id...) ou None.
class Contexte:
    pass


def masquer(identifiant):
    """« awa@gmail.com » devient « a***@gmail.com » : le journal n'a pas besoin de l'adresse
    entière. Un pseudo reste lisible."""
    identifiant = str(identifiant or "").strip()
    if "@" in identifiant:
        debut, _, domaine = identifiant.partition("@")
        return (debut[:1] + "***@" + domaine)[:80]
    return identifiant[:40]


def reussi(c):
    return 200 <= c.statut < 300


def regle_inscription(c):
    if c.statut == 201:
        return {"action": "inscription", "nom": c.reponse.get("nom_utilisateur"), "retrouver": True, "detail": "par e-mail"}


def regle_email_confirme(c):
    if c.statut == 200 and c.membre_id:
        return {"action": "email_confirme"}


def regle_connexion_echec(c):
    if c.statut == 401:
        return {"action": "connexion_echec", "detail": masquer(c.requete.get("identifiant")), "sans_membre": True}


def regle_mot_de_passe_demande(c):
    # Le site répond toujours 200 (pour ne pas révéler quels e-mails existent) : on ne garde
    # donc que les demandes qui ressemblent à une vraie adresse.
    adresse = str(c.requete.get("email") or "")
    if c.statut == 200 and "@" in adresse and "." in adresse.partition("@")[2]:
        return {"action": "mot_de_passe_demande", "detail": masquer(adresse), "sans_membre": True}


def regle_mot_de_passe_reinitialise(c):
    if c.statut == 200:
        return {"action": "mot_de_passe_reinitialise", "nom": c.reponse.get("nom_utilisateur"), "retrouver": True}


def regle_prompt_publie(c):
    if c.statut == 201:
        return {"action": "prompt_publie", "cible_type": "prompt", "cible_id": c.reponse.get("id"), "detail": c.reponse.get("titre")}


def regle_prompt_modifie(c):
    if reussi(c):
        avant = c.avant or {}
        autre = avant.get("auteur_id") not in (None, c.membre_id)
        return {
            "action": "prompt_modifie_admin" if autre else "prompt_modifie",
            "cible_type": "prompt",
            "cible_id": c.vue.get("prompt_id"),
            "detail": (avant.get("titre") or "") + (" (de " + avant["auteur"] + ")" if autre and avant.get("auteur") else ""),
        }


def regle_prompt_supprime(c):
    if reussi(c):
        avant = c.avant or {}
        autre = avant.get("auteur_id") not in (None, c.membre_id)
        return {
            "action": "prompt_supprime_admin" if autre else "prompt_supprime",
            "cible_type": "prompt",
            "cible_id": c.vue.get("prompt_id"),
            "detail": (avant.get("titre") or "") + (" (de " + avant["auteur"] + ")" if autre and avant.get("auteur") else ""),
        }


def regle_favori(c):
    if reussi(c):
        return {
            "action": "favori_ajoute" if c.reponse.get("est_favori") else "favori_retire",
            "cible_type": "prompt",
            "cible_id": c.vue.get("prompt_id"),
        }


def regle_note(c):
    if reussi(c):
        return {"action": "note", "cible_type": "prompt", "cible_id": c.vue.get("prompt_id")}


def regle_commentaire_publie(c):
    if c.statut == 201:
        return {
            "action": "commentaire_publie",
            "cible_type": "prompt",
            "cible_id": c.vue.get("prompt_id"),
            "detail": str(c.reponse.get("contenu") or "")[:80],
        }


def regle_commentaire_supprime(c):
    if reussi(c):
        avant = c.avant or {}
        autre = avant.get("auteur_id") not in (None, c.membre_id)
        return {
            "action": "commentaire_supprime_admin" if autre else "commentaire_supprime",
            "cible_type": "prompt",
            "cible_id": avant.get("prompt_id"),
            "detail": (str(avant.get("extrait") or "")[:60]) + (" (de " + avant["auteur"] + ")" if autre and avant.get("auteur") else ""),
        }


def regle_vote_commentaire(c):
    if reussi(c):
        return {"action": "vote_commentaire", "cible_type": "commentaire", "cible_id": c.vue.get("commentaire_id")}


def regle_conversation_creee(c):
    if reussi(c) and c.reponse.get("nouvelle"):
        conversation = c.reponse.get("conversation") or {}
        return {"action": "conversation_creee", "cible_type": "conversation", "cible_id": conversation.get("id")}


def regle_groupe_cree(c):
    if c.statut == 201:
        return {"action": "groupe_cree", "cible_type": "conversation", "cible_id": c.reponse.get("id"), "detail": c.reponse.get("titre")}


def regle_groupe_renomme(c):
    if reussi(c):
        return {"action": "groupe_renomme", "cible_type": "conversation", "cible_id": c.vue.get("conversation_id"), "detail": c.reponse.get("titre")}


def regle_groupe_membres_ajoutes(c):
    if reussi(c):
        return {"action": "groupe_membres_ajoutes", "cible_type": "conversation", "cible_id": c.vue.get("conversation_id")}


def regle_groupe_membre_retire(c):
    if reussi(c):
        return {
            "action": "groupe_membre_retire",
            "cible_type": "conversation",
            "cible_id": c.vue.get("conversation_id"),
            "detail": "membre n° " + str(c.vue.get("membre_id")),
        }


def regle_message_envoye(c):
    # Jamais le contenu : seulement la conversation, et s'il y avait une image.
    if c.statut == 201:
        return {
            "action": "message_envoye",
            "cible_type": "conversation",
            "cible_id": c.vue.get("conversation_id"),
            "detail": "avec une image" if request.files else None,
        }


def regle_message_supprime(c):
    if reussi(c):
        return {"action": "message_supprime", "cible_type": "message", "cible_id": c.vue.get("message_id")}


def regle_profil_modifie(c):
    if reussi(c):
        return {"action": "profil_modifie"}


def regle_video_ajoutee(c):
    if c.statut in (200, 201):
        return {"action": "video_ajoutee"}


def regle_video_supprimee(c):
    if reussi(c):
        return {"action": "video_supprimee"}


def regle_generateur(c):
    if c.statut == 200:
        return {"action": "generateur_utilise"}


REGLES = {
    ("POST", "/api/inscription"): regle_inscription,
    ("POST", "/api/verifier-email"): regle_email_confirme,
    ("POST", "/api/connexion"): regle_connexion_echec,
    ("POST", "/api/mot-de-passe-oublie"): regle_mot_de_passe_demande,
    ("POST", "/api/reinitialiser"): regle_mot_de_passe_reinitialise,
    ("POST", "/api/reinitialiser-code"): regle_code_reinit_echec,
    ("POST", "/api/reinitialiser-code/renvoyer"): regle_code_reinit_renvoye,
    ("POST", "/api/mot-de-passe/changer"): regle_mot_de_passe_change,
    ("POST", "/api/prompts"): regle_prompt_publie,
    ("PUT", "/api/prompts/<int:prompt_id>"): regle_prompt_modifie,
    ("DELETE", "/api/prompts/<int:prompt_id>"): regle_prompt_supprime,
    ("POST", "/api/prompts/<int:prompt_id>/favori"): regle_favori,
    ("POST", "/api/prompts/<int:prompt_id>/note"): regle_note,
    ("POST", "/api/prompts/<int:prompt_id>/commentaires"): regle_commentaire_publie,
    ("DELETE", "/api/commentaires/<int:commentaire_id>"): regle_commentaire_supprime,
    ("POST", "/api/commentaires/<int:commentaire_id>/vote"): regle_vote_commentaire,
    ("POST", "/api/conversations/prive"): regle_conversation_creee,
    ("POST", "/api/conversations/groupe"): regle_groupe_cree,
    ("PATCH", "/api/conversations/<int:conversation_id>"): regle_groupe_renomme,
    ("POST", "/api/conversations/<int:conversation_id>/membres"): regle_groupe_membres_ajoutes,
    ("DELETE", "/api/conversations/<int:conversation_id>/membres/<int:membre_id>"): regle_groupe_membre_retire,
    ("POST", "/api/conversations/<int:conversation_id>/messages"): regle_message_envoye,
    ("DELETE", "/api/messages/<int:message_id>"): regle_message_supprime,
    ("PUT", "/api/espace/profil"): regle_profil_modifie,
    ("POST", "/api/espace/videos"): regle_video_ajoutee,
    ("DELETE", "/api/espace/videos/<int:video_id>"): regle_video_supprimee,
    ("POST", "/api/generateur"): regle_generateur,
}


# Ce qu'il faut retenir AVANT l'action, parce qu'après elle ce sera perdu (un prompt supprimé
# n'est plus là pour dire qui en était l'auteur).
def retenir_prompt():
    ligne = db().execute(
        "SELECT p.titre, p.auteur_id, u.nom_utilisateur AS auteur FROM prompts p "
        "LEFT JOIN utilisateurs u ON u.id = p.auteur_id WHERE p.id = ?",
        (request.view_args.get("prompt_id"),),
    ).fetchone()
    return dict(ligne) if ligne else None


def retenir_commentaire():
    ligne = db().execute(
        "SELECT c.utilisateur_id AS auteur_id, c.prompt_id, c.contenu AS extrait, u.nom_utilisateur AS auteur "
        "FROM commentaires c LEFT JOIN utilisateurs u ON u.id = c.utilisateur_id WHERE c.id = ?",
        (request.view_args.get("commentaire_id"),),
    ).fetchone()
    return dict(ligne) if ligne else None


A_RETENIR = {
    ("PUT", "/api/prompts/<int:prompt_id>"): retenir_prompt,
    ("DELETE", "/api/prompts/<int:prompt_id>"): retenir_prompt,
    ("DELETE", "/api/commentaires/<int:commentaire_id>"): retenir_commentaire,
}

LIMITE_REDITES = {}  # (adresse IP, route) -> dernier instant : une alerte « limite atteinte » par minute


@admin.before_app_request
def retenir_avant_l_action():
    g.admin_avant = None
    g.admin_membre_avant = (session.get("utilisateur_id"), session.get("nom_utilisateur"))
    if request.url_rule is None:
        return
    retenir = A_RETENIR.get((request.method, request.url_rule.rule))
    if retenir is not None:
        try:
            g.admin_avant = retenir()
        except Exception as erreur:
            signaler_erreur(erreur)


def lire_json(source):
    try:
        donnees = source.get_json(silent=True)
    except Exception:
        return {}
    return donnees if isinstance(donnees, dict) else {}


def retrouver_membre(nom):
    """L'identifiant d'un membre à partir de son pseudo (inscription, réinitialisation)."""
    if not nom:
        return None
    ligne = db().execute("SELECT id FROM utilisateurs WHERE nom_utilisateur = ?", (nom,)).fetchone()
    return ligne["id"] if ligne else None


def detecter_connexion(reponse):
    """Une connexion ou une déconnexion se voit à ce que le membre de la session a changé
    pendant la requête : ça couvre le mot de passe, les réseaux sociaux, la confirmation de
    l'e-mail... sans toucher à aucune de ces routes."""
    avant_id, avant_nom = g.get("admin_membre_avant", (None, None))
    apres_id = session.get("utilisateur_id")
    if apres_id and apres_id != avant_id:
        regle = request.url_rule.rule if request.url_rule else ""
        if regle == "/connexion/<fournisseur>/retour":
            moyen = "via " + str(request.view_args.get("fournisseur", "un réseau social"))
            recent = db().execute(
                "SELECT 1 FROM utilisateurs WHERE id = ? AND cree_le >= ?",
                (apres_id, (datetime.now(timezone.utc) - timedelta(seconds=20)).strftime("%Y-%m-%d %H:%M:%S")),
            ).fetchone()
            deja = db().execute(
                "SELECT 1 FROM journal_activite WHERE action = 'inscription' AND utilisateur_id = ?", (apres_id,)
            ).fetchone()
            if recent and not deja:
                journaliser("inscription", apres_id, session.get("nom_utilisateur"), detail=moyen)
        elif regle == "/api/verifier-email":
            moyen = "après confirmation de l'e-mail"
        elif regle == "/api/reinitialiser":
            moyen = "après réinitialisation"
        elif regle == "/api/reinitialiser-code":
            moyen = "avec un code de réinitialisation"
        else:
            moyen = "par mot de passe"
        journaliser("connexion", apres_id, session.get("nom_utilisateur"), detail=moyen)
    elif avant_id and not apres_id:
        journaliser("deconnexion", avant_id, avant_nom)


def appliquer_la_regle(reponse):
    regle = REGLES.get((request.method, request.url_rule.rule)) if request.url_rule else None
    if regle is None:
        return
    c = Contexte()
    c.statut = reponse.status_code
    c.reponse = lire_json(reponse) if reponse.mimetype == "application/json" else {}
    c.requete = lire_json(request) if request.is_json else {}
    c.vue = request.view_args or {}
    c.avant = g.get("admin_avant")
    c.membre_id = session.get("utilisateur_id")
    c.nom = session.get("nom_utilisateur")
    resultat = regle(c)
    if not resultat:
        return
    identifiant, nom = c.membre_id, c.nom
    if resultat.get("sans_membre"):
        identifiant, nom = None, None
    if resultat.get("nom"):
        nom = resultat["nom"]
        identifiant = retrouver_membre(nom) if resultat.get("retrouver") else identifiant
    if identifiant is None and nom is None:
        # Aucun membre : journaliser() ne doit pas aller chercher la session.
        nom = ""
    journaliser(
        resultat["action"],
        identifiant,
        nom,
        resultat.get("cible_type"),
        resultat.get("cible_id"),
        resultat.get("detail"),
    )


def alerte_limite(reponse):
    """Une réponse 429 (« trop d'essais ») sur l'API est un signe à garder : une seule ligne
    par minute et par adresse, pour qu'un robot ne remplisse pas le journal."""
    regle = request.url_rule.rule if request.url_rule else request.path
    cle = (request.remote_addr, regle)
    maintenant_s = time.monotonic()
    if maintenant_s - LIMITE_REDITES.get(cle, -999) < 60:
        return
    if len(LIMITE_REDITES) > 2000:
        LIMITE_REDITES.clear()
    LIMITE_REDITES[cle] = maintenant_s
    journaliser(
        "limite_atteinte",
        session.get("utilisateur_id"),
        session.get("nom_utilisateur") or "",
        detail=request.method + " " + regle,
    )


@admin.after_app_request
def suivre_requete(reponse):
    """Le crochet unique qui regarde chaque réponse du site (voir le début du fichier)."""
    try:
        if request.path.startswith(("/admin", "/api/admin", "/ws/admin")):
            reponse.headers["Cache-Control"] = "no-store"
            reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
        if request.endpoint == "static" or request.path.startswith("/ws/"):
            return reponse

        membre_id = session.get("utilisateur_id")
        est_page = request.method == "GET" and reponse.status_code == 200 and reponse.mimetype == "text/html"
        pas_admin = not request.path.startswith(("/admin", "/api/admin"))

        if membre_id:
            noter_presence(membre_id, request.path if est_page else None)
        if est_page and pas_admin:
            compter_visite(membre_id)
        if request.path == "/api/idee" and request.method == "GET":
            compter_evenement("idees" if reponse.status_code == 200 else "idees_echecs")

        if reponse.status_code == 429 and request.path.startswith("/api/"):
            alerte_limite(reponse)
        else:
            appliquer_la_regle(reponse)
        detecter_connexion(reponse)

        vider_compteurs()
        purger_le_vieux()
    except Exception as erreur:  # le suivi ne doit jamais casser une page
        signaler_erreur(erreur)
    return reponse


# ============================================================
# 6. Les pages et l'API de la tour de contrôle
# ============================================================
@admin.get("/admin")
@page_admin_requise
def page_admin():
    journaliser("admin_acces")
    return render_template("admin.html", membre=g.membre_admin, role=role_de(g.membre_admin))


def lire_entier(nom, defaut, minimum, maximum):
    try:
        valeur = int(request.args.get(nom, defaut))
    except (TypeError, ValueError):
        return defaut
    return max(minimum, min(maximum, valeur))


def lire_jour(texte):
    """Une date "2026-12-11" de l'adresse, ou None si elle n'est pas valable."""
    try:
        return datetime.strptime(texte or "", "%Y-%m-%d").date()
    except ValueError:
        return None


def echapper_like(texte):
    return texte.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def serie_par_jour(sql, parametres, jours):
    """Exécute une requête qui renvoie (jour, nombre) et complète les jours sans rien par 0."""
    trouves = {ligne[0]: ligne[1] for ligne in db().execute(sql, parametres)}
    return [trouves.get(jour, 0) for jour in jours]


def serveur_idees_en_ligne():
    """Vrai si quelqu'un écoute sur l'adresse du serveur Java d'idées (simple test de connexion)."""
    if not URL_SERVEUR_IDEES:
        return None
    adresse = urlparse(URL_SERVEUR_IDEES)
    try:
        with socket.create_connection((adresse.hostname, adresse.port or 80), timeout=0.3):
            return True
    except OSError:
        return False


def etat_systeme():
    taille = 0
    for suffixe in ("", "-wal", "-shm"):
        chemin = Path(str(CHEMIN_BASE) + suffixe)
        if chemin.exists():
            taille += chemin.stat().st_size
    with verrou_connexions:
        messagerie_ouverte = sum(len(onglets) for onglets in connexions_messagerie.values())
    with VERROU_ABONNES:
        admins_ouverts = len(ABONNES)
    try:
        version_flask = metadata.version("flask")
    except metadata.PackageNotFoundError:
        version_flask = "?"
    return {
        "demarre_il_y_a": int(time.time() - DEMARRAGE),
        "taille_base": taille,
        "lignes_journal": compter("SELECT COUNT(*) FROM journal_activite"),
        "serveur_idees": serveur_idees_en_ligne(),
        "flux_messagerie": messagerie_ouverte,
        "flux_admin": admins_ouverts,
        "mode_debug": bool(current_app.debug),
        "python": sys.version.split()[0],
        "flask": version_flask,
        "sqlite": sqlite3.sqlite_version,
        "derniere_purge": ETAT_VIDAGE["derniere_purge"],
    }


@admin.get("/api/admin/resume")
@api_admin_requise
def api_resume():
    vider_compteurs(force=True)
    jours_choisis = lire_entier("jours", 30, 1, 365)
    jours_choisis = jours_choisis if jours_choisis in PERIODES_PERMISES else 30
    fin = aujourdhui()
    debut = fin - timedelta(days=jours_choisis - 1)
    debut_precedent = debut - timedelta(days=jours_choisis)
    jours = [(debut + timedelta(days=i)).isoformat() for i in range(jours_choisis)]
    d, dp, f = debut.isoformat(), debut_precedent.isoformat(), (fin + timedelta(days=1)).isoformat()

    def total_et_periodes(table, colonne="cree_le", condition=""):
        sql = f"SELECT COUNT(*) FROM {table} WHERE {colonne} >= ? AND {colonne} < ? {condition}"
        return {
            "total": compter(f"SELECT COUNT(*) FROM {table} WHERE 1 = 1 {condition}"),
            "periode": compter(sql, (d, f)),
            "precedente": compter(sql, (dp, d)),
        }

    en_ligne = membres_en_ligne()
    activite = ",".join("'" + categorie + "'" for categorie in CATEGORIES_ACTIVITE)
    generateur_sql = "SELECT COUNT(*) FROM journal_activite WHERE action = 'generateur_utilise' AND cree_le >= ? AND cree_le < ?"
    cartes = {
        "membres": total_et_periodes("utilisateurs"),
        "prompts": total_et_periodes("prompts"),
        "messages": total_et_periodes("messages"),
        "commentaires": total_et_periodes("commentaires"),
        "generateur": {"periode": compter(generateur_sql, (d, f)), "precedente": compter(generateur_sql, (dp, d))},
        "en_ligne": len(en_ligne),
        "visiteurs_aujourdhui": compter("SELECT COUNT(*) FROM visiteurs_jour WHERE jour = ?", (fin.isoformat(),)),
        "pages_aujourdhui": compter(
            "SELECT COALESCE(SUM(valeur), 0) FROM compteurs_jour WHERE jour = ? AND cle = 'pages_vues'", (fin.isoformat(),)
        ),
    }
    cartes["membres"]["verifies"] = compter("SELECT COUNT(*) FROM utilisateurs WHERE email_verifie = 1 OR email IS NULL")
    cartes["membres"]["admins"] = compter("SELECT COUNT(*) FROM utilisateurs WHERE est_admin = 1")
    cartes["conversations"] = {
        "privees": compter("SELECT COUNT(*) FROM conversations WHERE type = 'prive'"),
        "groupes": compter("SELECT COUNT(*) FROM conversations WHERE type = 'groupe'"),
    }

    series = {
        "jours": jours,
        "inscriptions": serie_par_jour(
            "SELECT substr(cree_le, 1, 10) AS jour, COUNT(*) FROM utilisateurs WHERE cree_le >= ? GROUP BY jour", (d,), jours
        ),
        "prompts": serie_par_jour(
            "SELECT substr(cree_le, 1, 10) AS jour, COUNT(*) FROM prompts WHERE cree_le >= ? GROUP BY jour", (d,), jours
        ),
        "messages": serie_par_jour(
            "SELECT substr(cree_le, 1, 10) AS jour, COUNT(*) FROM messages WHERE cree_le >= ? GROUP BY jour", (d,), jours
        ),
        "activite": serie_par_jour(
            f"SELECT substr(cree_le, 1, 10) AS jour, COUNT(*) FROM journal_activite WHERE cree_le >= ? AND categorie IN ({activite}) GROUP BY jour",
            (d,),
            jours,
        ),
        "visiteurs": serie_par_jour("SELECT jour, COUNT(*) FROM visiteurs_jour WHERE jour >= ? GROUP BY jour", (d,), jours),
        "membres_actifs": serie_par_jour(
            "SELECT jour, COUNT(*) FROM membres_actifs_jour WHERE jour >= ? GROUP BY jour", (d,), jours
        ),
        "pages": serie_par_jour(
            "SELECT jour, valeur FROM compteurs_jour WHERE cle = 'pages_vues' AND jour >= ?", (d,), jours
        ),
        "idees": serie_par_jour("SELECT jour, valeur FROM compteurs_jour WHERE cle = 'idees' AND jour >= ?", (d,), jours),
    }

    heures = [0] * 24
    for ligne in db().execute(
        f"SELECT substr(cree_le, 12, 2) AS heure, COUNT(*) AS nombre FROM journal_activite "
        f"WHERE cree_le >= ? AND categorie IN ({activite}) GROUP BY heure",
        (d,),
    ):
        heures[int(ligne["heure"])] = ligne["nombre"]

    # Le pouls : les événements des membres, minute par minute, sur la dernière heure.
    pouls = [0] * 60
    maintenant_utc = datetime.now(timezone.utc)
    debut_pouls = (maintenant_utc - timedelta(minutes=59)).replace(second=0, microsecond=0)
    for ligne in db().execute(
        f"SELECT cree_le FROM journal_activite WHERE cree_le >= ? AND categorie IN ({activite})",
        (debut_pouls.strftime("%Y-%m-%dT%H:%M:%SZ"),),
    ):
        moment = datetime.strptime(ligne["cree_le"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        position = int((moment - debut_pouls).total_seconds() // 60)
        if 0 <= position < 60:
            pouls[position] += 1

    categories = [
        {"categorie": ligne["categorie"], "nombre": ligne["nombre"]}
        for ligne in db().execute("SELECT categorie, COUNT(*) AS nombre FROM prompts GROUP BY categorie ORDER BY nombre DESC, categorie")
    ]
    top_prompts = [
        {
            "id": ligne["id"],
            "titre": ligne["titre"],
            "categorie": ligne["categorie"],
            "auteur": ligne["auteur"],
            "favoris": ligne["favoris"],
            "commentaires": ligne["commentaires"],
            "note": round(ligne["note"], 1) if ligne["note"] is not None else None,
        }
        for ligne in db().execute(
            "SELECT p.id, p.titre, p.categorie, u.nom_utilisateur AS auteur, "
            "(SELECT COUNT(*) FROM favoris WHERE prompt_id = p.id) AS favoris, "
            "(SELECT COUNT(*) FROM commentaires WHERE prompt_id = p.id) AS commentaires, "
            "(SELECT AVG(etoiles) FROM notes WHERE prompt_id = p.id) AS note "
            "FROM prompts p LEFT JOIN utilisateurs u ON u.id = p.auteur_id "
            "ORDER BY favoris DESC, commentaires DESC, p.id DESC LIMIT 5"
        )
    ]
    top_membres = [
        {"id": ligne["utilisateur_id"], "nom": ligne["nom_utilisateur"], "evenements": ligne["nombre"]}
        for ligne in db().execute(
            f"SELECT utilisateur_id, nom_utilisateur, COUNT(*) AS nombre FROM journal_activite "
            f"WHERE cree_le >= ? AND utilisateur_id IS NOT NULL AND categorie IN ({activite}) "
            f"AND action NOT IN ('connexion', 'deconnexion') "
            f"GROUP BY utilisateur_id ORDER BY nombre DESC, utilisateur_id LIMIT 5",
            (d,),
        )
    ]

    il_y_a_24h = (maintenant_utc - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    il_y_a_7j = (maintenant_utc - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    securite = {
        "echecs_24h": compter("SELECT COUNT(*) FROM journal_activite WHERE action = 'connexion_echec' AND cree_le >= ?", (il_y_a_24h,)),
        "limites_24h": compter("SELECT COUNT(*) FROM journal_activite WHERE action = 'limite_atteinte' AND cree_le >= ?", (il_y_a_24h,)),
        "acces_refuses_7j": compter("SELECT COUNT(*) FROM journal_activite WHERE action = 'admin_acces_refuse' AND cree_le >= ?", (il_y_a_7j,)),
        "non_verifies": compter(
            "SELECT COUNT(*) FROM utilisateurs WHERE email IS NOT NULL AND email_verifie = 0 AND cree_le < ?",
            ((maintenant_utc - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),),
        ),
    }

    return jsonify(
        {
            "periode": jours_choisis,
            "genere_le": maintenant(),
            "debut_pouls": debut_pouls.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cartes": cartes,
            "series": series,
            "heures_utc": heures,
            "pouls": pouls,
            "categories": categories,
            "top_prompts": top_prompts,
            "top_membres": top_membres,
            "securite": securite,
            "systeme": etat_systeme(),
        }
    )


def condition_journal():
    """Construit le WHERE du journal à partir des filtres de l'adresse (voir api_journal)."""
    clauses, parametres = [], []

    categories = [c for c in request.args.get("categorie", "").split(",") if c in CATEGORIES_JOURNAL]
    if categories:
        clauses.append("categorie IN (" + ",".join("?" for _ in categories) + ")")
        parametres += categories

    gravite = request.args.get("gravite", "")
    if gravite == "attention":
        clauses.append("gravite IN ('attention', 'alerte')")
    elif gravite == "alerte":
        clauses.append("gravite = 'alerte'")

    action = request.args.get("action", "")
    if action in CATALOGUE:
        clauses.append("action = ?")
        parametres.append(action)

    membre = request.args.get("membre", "").strip()
    if membre:
        if membre.isdigit():
            clauses.append("utilisateur_id = ?")
            parametres.append(int(membre))
        else:
            clauses.append("nom_utilisateur LIKE ? ESCAPE '\\'")
            parametres.append("%" + echapper_like(membre[:60]) + "%")

    ip = request.args.get("ip", "").strip()
    if ip:
        clauses.append("adresse_ip LIKE ? ESCAPE '\\'")
        parametres.append(echapper_like(ip[:60]) + "%")

    recherche = request.args.get("q", "").strip()
    if recherche:
        clauses.append("(detail LIKE ? ESCAPE '\\' OR nom_utilisateur LIKE ? ESCAPE '\\')")
        modele = "%" + echapper_like(recherche[:80]) + "%"
        parametres += [modele, modele]

    depuis = lire_jour(request.args.get("depuis"))
    if depuis:
        clauses.append("cree_le >= ?")
        parametres.append(depuis.isoformat())
    jusqua = lire_jour(request.args.get("jusqua"))
    if jusqua:
        clauses.append("cree_le < ?")
        parametres.append((jusqua + timedelta(days=1)).isoformat())

    return (" WHERE " + " AND ".join(clauses)) if clauses else "", parametres


@admin.get("/api/admin/journal")
@api_admin_requise
def api_journal():
    """Le journal, du plus récent au plus ancien, par pages. avant=<id> : la page suivante
    (plus ancienne) ; apres=<id> : ce qui est arrivé depuis (pour rattraper le direct)."""
    limite = lire_entier("limite", 50, 1, LIGNES_JOURNAL_MAX)
    condition, parametres = condition_journal()
    lien = " AND " if condition else " WHERE "

    avant = request.args.get("avant", "")
    apres = request.args.get("apres", "")
    if avant.isdigit():
        condition += lien + "id < ?"
        parametres.append(int(avant))
        ordre = "DESC"
    elif apres.isdigit():
        condition += lien + "id > ?"
        parametres.append(int(apres))
        ordre = "ASC"
    else:
        ordre = "DESC"

    lignes = db().execute(
        f"SELECT * FROM journal_activite{condition} ORDER BY id {ordre} LIMIT ?", (*parametres, limite + 1)
    ).fetchall()
    suivant = None
    if len(lignes) > limite:
        lignes = lignes[:limite]
        suivant = lignes[-1]["id"] if ordre == "DESC" else None
    evenements = [evenement_en_dict(ligne) for ligne in lignes]
    if ordre == "ASC":
        evenements.reverse()

    reponse = {"evenements": evenements, "suivant": suivant}
    if not avant.isdigit() and not apres.isdigit():
        condition_total, parametres_total = condition_journal()
        reponse["total"] = compter("SELECT COUNT(*) FROM journal_activite" + condition_total, parametres_total)
    return jsonify(reponse)


@admin.get("/api/admin/en-ligne")
@api_admin_requise
def api_en_ligne():
    presents = membres_en_ligne()
    noms = {}
    if presents:
        marques = ",".join("?" for _ in presents)
        noms = {
            ligne["id"]: ligne["nom_utilisateur"]
            for ligne in db().execute(f"SELECT id, nom_utilisateur FROM utilisateurs WHERE id IN ({marques})", [p[0] for p in presents])
        }
    return jsonify(
        {
            "membres": [
                {"id": identifiant, "nom": noms.get(identifiant, "?"), "il_y_a": secondes, "page": page}
                for identifiant, secondes, page in presents
                if identifiant in noms
            ]
        }
    )


def membre_en_dict(ligne, en_ligne):
    return {
        "id": ligne["id"],
        "nom_utilisateur": ligne["nom_utilisateur"],
        "nom_complet": " ".join(partie for partie in (ligne["prenom"], ligne["nom"]) if partie),
        "email": ligne["email"],
        "email_verifie": bool(ligne["email_verifie"]),
        "fournisseur": ligne["fournisseur"],
        "role": role_de(ligne),
        "cree_le": ligne["cree_le"],
        "en_ligne": ligne["id"] in en_ligne,
    }


@admin.get("/api/admin/membres")
@api_admin_requise
def api_membres():
    en_ligne = {identifiant for identifiant, _, _ in membres_en_ligne()}
    clauses, parametres = [], []

    recherche = request.args.get("q", "").strip()[:80]
    if recherche:
        if recherche.isdigit():
            clauses.append("u.id = ?")
            parametres.append(int(recherche))
        else:
            modele = "%" + echapper_like(recherche) + "%"
            clauses.append(
                "(u.nom_utilisateur LIKE ? ESCAPE '\\' OR u.nom LIKE ? ESCAPE '\\' OR u.prenom LIKE ? ESCAPE '\\' OR u.email LIKE ? ESCAPE '\\')"
            )
            parametres += [modele, modele, modele, modele]

    filtre = request.args.get("filtre", "tous")
    if filtre == "admins":
        clauses.append("u.est_admin = 1")
    elif filtre == "non_verifies":
        clauses.append("u.email IS NOT NULL AND u.email_verifie = 0")
    elif filtre == "en_ligne":
        if en_ligne:
            clauses.append("u.id IN (" + ",".join("?" for _ in en_ligne) + ")")
            parametres += list(en_ligne)
        else:
            clauses.append("0")

    condition = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    tri = request.args.get("tri", "recents")
    ordre = {
        "recents": "u.id DESC",
        "anciens": "u.id ASC",
        "nom": "u.nom_utilisateur COLLATE NOCASE ASC",
        "actifs": "derniere_activite DESC, u.id DESC",
    }.get(tri, "u.id DESC")

    total = compter("SELECT COUNT(*) FROM utilisateurs u" + condition, parametres)
    page = lire_entier("page", 1, 1, 100000)
    lignes = db().execute(
        "SELECT u.id, u.nom_utilisateur, u.nom, u.prenom, u.email, u.email_verifie, u.fournisseur, u.est_admin, u.cree_le, "
        "(SELECT MAX(cree_le) FROM journal_activite j WHERE j.utilisateur_id = u.id) AS derniere_activite, "
        "(SELECT COUNT(*) FROM prompts WHERE auteur_id = u.id) AS prompts, "
        "(SELECT COUNT(*) FROM commentaires WHERE utilisateur_id = u.id) AS commentaires "
        f"FROM utilisateurs u{condition} ORDER BY {ordre} LIMIT ? OFFSET ?",
        (*parametres, MEMBRES_PAR_PAGE, (page - 1) * MEMBRES_PAR_PAGE),
    ).fetchall()

    membres = []
    for ligne in lignes:
        membre = membre_en_dict(ligne, en_ligne)
        membre.update(
            {"derniere_activite": ligne["derniere_activite"], "prompts": ligne["prompts"], "commentaires": ligne["commentaires"]}
        )
        membres.append(membre)
    return jsonify({"membres": membres, "total": total, "page": page, "par_page": MEMBRES_PAR_PAGE})


@admin.get("/api/admin/membres/<int:membre_id>")
@api_admin_requise
def api_fiche_membre(membre_id):
    """La fiche d'un membre : ce qu'il est, ce qu'il a fait, d'où il se connecte. Jamais le
    contenu de ses messages privés : seulement leur nombre."""
    ligne = db().execute(
        "SELECT id, nom_utilisateur, nom, prenom, email, email_verifie, fournisseur, est_admin, cree_le, derniere_vue "
        "FROM utilisateurs WHERE id = ?",
        (membre_id,),
    ).fetchone()
    if ligne is None:
        return jsonify({"erreur": "Membre introuvable."}), 404

    journaliser("admin_fiche_consultee", cible_type="membre", cible_id=membre_id, detail=ligne["nom_utilisateur"])
    en_ligne = {identifiant for identifiant, _, _ in membres_en_ligne()}
    membre = membre_en_dict(ligne, en_ligne)
    membre["derniere_vue"] = ligne["derniere_vue"]

    chiffres = {
        "prompts": compter("SELECT COUNT(*) FROM prompts WHERE auteur_id = ?", (membre_id,)),
        "commentaires": compter("SELECT COUNT(*) FROM commentaires WHERE utilisateur_id = ?", (membre_id,)),
        "favoris": compter("SELECT COUNT(*) FROM favoris WHERE utilisateur_id = ?", (membre_id,)),
        "notes": compter("SELECT COUNT(*) FROM notes WHERE utilisateur_id = ?", (membre_id,)),
        "messages_envoyes": compter("SELECT COUNT(*) FROM messages WHERE auteur_id = ?", (membre_id,)),
        "conversations_privees": compter(
            "SELECT COUNT(*) FROM membres_conversation m JOIN conversations c ON c.id = m.conversation_id "
            "WHERE m.utilisateur_id = ? AND c.type = 'prive'",
            (membre_id,),
        ),
        "groupes": compter(
            "SELECT COUNT(*) FROM membres_conversation m JOIN conversations c ON c.id = m.conversation_id "
            "WHERE m.utilisateur_id = ? AND c.type = 'groupe'",
            (membre_id,),
        ),
        "evenements": compter("SELECT COUNT(*) FROM journal_activite WHERE utilisateur_id = ?", (membre_id,)),
    }
    groupes = [
        {"id": groupe["id"], "titre": groupe["titre"], "role": groupe["role"], "membres": groupe["membres"]}
        for groupe in db().execute(
            "SELECT c.id, c.titre, m.role, (SELECT COUNT(*) FROM membres_conversation WHERE conversation_id = c.id) AS membres "
            "FROM membres_conversation m JOIN conversations c ON c.id = m.conversation_id "
            "WHERE m.utilisateur_id = ? AND c.type = 'groupe' ORDER BY c.activite_le DESC LIMIT 20",
            (membre_id,),
        )
    ]
    prompts = [
        {"id": p["id"], "titre": p["titre"], "categorie": p["categorie"], "cree_le": p["cree_le"]}
        for p in db().execute(
            "SELECT id, titre, categorie, cree_le FROM prompts WHERE auteur_id = ? ORDER BY id DESC LIMIT 10", (membre_id,)
        )
    ]
    adresses = [
        {"ip": a["adresse_ip"], "derniere_fois": a["derniere"], "fois": a["fois"]}
        for a in db().execute(
            "SELECT adresse_ip, MAX(cree_le) AS derniere, COUNT(*) AS fois FROM journal_activite "
            "WHERE utilisateur_id = ? AND adresse_ip IS NOT NULL GROUP BY adresse_ip ORDER BY derniere DESC LIMIT 8",
            (membre_id,),
        )
    ]
    evenements = [
        evenement_en_dict(e)
        for e in db().execute("SELECT * FROM journal_activite WHERE utilisateur_id = ? ORDER BY id DESC LIMIT 60", (membre_id,))
    ]
    return jsonify(
        {
            "membre": membre,
            "chiffres": chiffres,
            "groupes": groupes,
            "prompts": prompts,
            "adresses": adresses,
            "evenements": evenements,
        }
    )


@admin.get("/api/admin/catalogue")
@api_admin_requise
def api_catalogue():
    """La liste des actions du journal (pour remplir les filtres de la page)."""
    return jsonify(
        {
            "categories": list(CATEGORIES_JOURNAL),
            "actions": [
                {"action": action, "categorie": categorie, "libelle": libelle}
                for action, (categorie, _, libelle) in CATALOGUE.items()
            ],
        }
    )


# ============================================================
# 7. Branchement sur l'application (deux lignes dans app.py)
# ============================================================
def enregistrer_admin(application, emails_proprietaires=(), url_serveur_idees=""):
    """À appeler une fois dans app.py, APRÈS installer_messagerie : crée les tables, active
    la page /admin, son API et le suivi de l'activité."""
    global CLE_EMPREINTE, URL_SERVEUR_IDEES, PROPRIETAIRES
    PROPRIETAIRES = {adresse.lower() for adresse in emails_proprietaires}
    URL_SERVEUR_IDEES = url_serveur_idees
    CLE_EMPREINTE = str(application.secret_key or "prompthub").encode("utf-8")
    creer_tables()
    application.register_blueprint(admin)
    purger_le_vieux(force=True)
    atexit.register(vider_compteurs, True)
    