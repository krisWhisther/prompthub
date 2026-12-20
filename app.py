"""PromptHub : le serveur (Python + Flask + SQLite)."""

import hashlib
import hmac
import json
import re
import secrets
import smtplib
import sqlite3
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import ProxyHandler, build_opener

from authlib.integrations.flask_client import OAuth
from flask import Flask, g, jsonify, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from messagerie import installer_messagerie
from espace import enregistrer_espace
from generateur import enregistrer_generateur
from admin import enregistrer_admin
from sanctions import avertissement_en_attente, enregistrer_sanctions, inscription_interdite, restrictions_actives
from regles import enregistrer_regles
from tableau_bord import enregistrer_tableau_bord
from signalements import enregistrer_signalements
from assistance import enregistrer_assistance
from donnees_membre import enregistrer_donnees

DOSSIER = Path(__file__).resolve().parent
CHEMIN_BASE = DOSSIER / "prompthub.db"
CHEMIN_SCHEMA = DOSSIER / "schema.sql"
CHEMIN_PROMPTS_DEPART = DOSSIER / "prompts_depart.sql"
CHEMIN_CLE = DOSSIER / "secret_key.txt"
CHEMIN_OAUTH = DOSSIER / "oauth_config.json"
CHEMIN_EMAIL = DOSSIER / "email_config.json"
CHEMIN_ADMIN = DOSSIER / "admin_config.json"

# Catégories de la bibliothèque (liste encore amenée à grandir, voir le questionnaire
# de publication évoqué par Kris : pour l'instant, l'auteur choisit sa catégorie dans
# cette liste via un menu déroulant, voir creer_prompt/modifier_prompt ci-dessous).
CATEGORIES = [
    "Création de contenu",
    "Éditeurs de photo (IA)",
    "Analyse, correction, résumé et restructuration de texte",
    "Code et programmation / Dev Web",
    "Tout pour le e-commerce et le marketing",
    "Éducation et organisation",
]

# Les catégories de la toute première version du site, et la catégorie actuelle qui les
# remplace (voir corriger_anciennes_categories). Quelques prompts font exception : leur
# sujet ne correspond pas à la règle générale, alors on les range d'après leur titre.
ANCIENNES_CATEGORIES = {
    "Productivité": "Éducation et organisation",
    "Code": "Code et programmation / Dev Web",
    "Écriture": "Analyse, correction, résumé et restructuration de texte",
    "Apprentissage": "Éducation et organisation",
}
EXCEPTIONS_ANCIENNES_CATEGORIES = {
    "Résumeur express": "Analyse, correction, résumé et restructuration de texte",
    "Révision pour HTML": "Code et programmation / Dev Web",
    "Idées d'articles": "Création de contenu",
}
DUREE_JETON_RESET = timedelta(minutes=30)
# Délai minimum entre deux envois du code de vérification (évite d'inonder une boîte mail).
DELAI_RENVOI_CODE = timedelta(seconds=30)
# Au plus ce nombre de codes de vérification envoyés à un même compte par heure.
CODES_MAX_PAR_HEURE = 6

# Limites d'essais (voir essai_permis plus bas) : elles empêchent de deviner un mot de passe
# ou un code en les essayant tous. Chaque limite = (nombre d'essais, durée en secondes).
LIMITE_CONNEXION_COMPTE = (5, 15 * 60)  # 5 échecs par compte, par quart d'heure
LIMITE_CONNEXION_IP = (30, 15 * 60)  # 30 échecs par adresse IP, par quart d'heure
LIMITE_CODE_VERIFICATION = (5, 30 * 60)  # 5 codes faux, puis le code est annulé
LIMITE_INSCRIPTION_IP = (20, 60 * 60)  # 20 inscriptions par adresse IP, par heure
LIMITE_OUBLI_EMAIL = (3, 60 * 60)  # 3 demandes « mot de passe oublié » par e-mail, par heure
LIMITE_OUBLI_IP = (20, 60 * 60)  # 20 demandes par adresse IP, par heure
LIMITE_CODE_REINIT = (5, 30 * 60)  # 5 codes de réinitialisation faux pour un même e-mail, puis le code est annulé
LIMITE_CODE_REINIT_IP = (30, 30 * 60)  # 30 codes de réinitialisation faux par adresse IP, par 30 minutes
LIMITE_RENVOI_REINIT = (1, 30)  # un nouvel envoi du code toutes les 30 secondes pour un même e-mail
LIMITE_IDEE_IP = (60, 60)  # 60 idées par adresse IP, par minute

# Le petit serveur Java qui propose des idées de prompts (voir IdeeServeur.java).
# Il tourne sur ton ordinateur seulement (127.0.0.1) : le navigateur ne l'appelle jamais
# directement, c'est Flask qui l'interroge (voir demander_une_idee).
URL_SERVEUR_IDEES = "http://127.0.0.1:8081/api/idee"
DELAI_SERVEUR_IDEES = 2  # secondes d'attente au maximum
LONGUEUR_MAX_MOTS_CLES = 300  # la même limite que la saisie du générateur

MESSAGE_ENVOI_IMPOSSIBLE = (
    "L'e-mail n'a pas pu être envoyé pour le moment (le serveur n'arrive pas à joindre "
    "le service d'e-mails). Réessaie dans quelques instants."
)
MESSAGE_TROP_D_ESSAIS = "Trop d'essais pour le moment. Réessaie dans quelques minutes."
MESSAGE_SERVEUR_IDEES_ARRETE = (
    "Le serveur Java ne répond pas. Lance-le avec la commande du guide (c'est facultatif)."
)
MESSAGE_EMAIL_DEJA_PRIS = (
    "Un compte existe déjà avec cet e-mail. Connecte-toi, ou utilise « Mot de passe oublié » "
    "si tu ne te souviens plus de ton mot de passe."
)

app = Flask(__name__)

# Le cookie de session (la mémoire de connexion) n'est pas envoyé quand un AUTRE site
# déclenche une requête vers PromptHub (SameSite), et JavaScript ne peut pas le lire
# (HttpOnly). Pour la mise en ligne en https, on ajoutera aussi SESSION_COOKIE_SECURE.
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True


def obtenir_cle_secrete():
    """Lit la clé secrète du site, ou en crée une nouvelle au premier lancement.

    Cette clé sert à signer les sessions (la mémoire de connexion des visiteurs).
    Elle ne doit jamais être partagée ni envoyée sur GitHub (voir .gitignore).
    """
    if not CHEMIN_CLE.exists():
        CHEMIN_CLE.write_text(secrets.token_hex(32), encoding="utf-8")
    return CHEMIN_CLE.read_text(encoding="utf-8").strip()


app.secret_key = obtenir_cle_secrete()


# ---------- Connexion sociale (Google, GitHub, Facebook, LinkedIn) ----------
# Les identifiants de chaque réseau vivent dans oauth_config.json (jamais sur
# GitHub, voir .gitignore). Tant qu'un réseau n'y a pas ses identifiants, son
# bouton reste affiché mais indique "Bientôt disponible" (voir page_connexion).
def obtenir_config_oauth():
    """Lit oauth_config.json. Un fichier absent ou invalide donne juste {}."""
    if not CHEMIN_OAUTH.exists():
        return {}
    try:
        return json.loads(CHEMIN_OAUTH.read_text(encoding="utf-8"))
    except ValueError:
        return {}


CONFIG_OAUTH = obtenir_config_oauth()
FOURNISSEURS_ACTIFS = {
    nom: valeurs
    for nom, valeurs in CONFIG_OAUTH.items()
    if valeurs.get("client_id") and valeurs.get("client_secret")
}

FOURNISSEURS_AFFICHAGE = [
    {"id": "google", "lettre": "G", "nom": "Google"},
    {"id": "facebook", "lettre": "f", "nom": "Facebook"},
    {"id": "github", "lettre": "GH", "nom": "GitHub"},
    {"id": "linkedin", "lettre": "in", "nom": "LinkedIn"},
]

# Les adresses de chaque réseau : où envoyer la demande, où récupérer le profil.
FOURNISSEURS_INFOS = {
    "google": {
        "server_metadata_url": "https://accounts.google.com/.well-known/openid-configuration",
        "client_kwargs": {"scope": "openid email profile"},
    },
    "facebook": {
        "authorize_url": "https://www.facebook.com/v21.0/dialog/oauth",
        "access_token_url": "https://graph.facebook.com/v21.0/oauth/access_token",
        "api_base_url": "https://graph.facebook.com/v21.0/",
        "client_kwargs": {"scope": "email public_profile"},
    },
    "github": {
        "authorize_url": "https://github.com/login/oauth/authorize",
        "access_token_url": "https://github.com/login/oauth/access_token",
        "api_base_url": "https://api.github.com/",
        "client_kwargs": {"scope": "read:user user:email"},
    },
    "linkedin": {
        "server_metadata_url": "https://www.linkedin.com/oauth/.well-known/openid-configuration",
        "client_kwargs": {"scope": "openid profile email"},
        "token_endpoint_auth_method": "client_secret_post",
    },
}

oauth = OAuth(app)
for nom_fournisseur, infos in FOURNISSEURS_INFOS.items():
    if nom_fournisseur in FOURNISSEURS_ACTIFS:
        oauth.register(
            nom_fournisseur,
            client_id=FOURNISSEURS_ACTIFS[nom_fournisseur]["client_id"],
            client_secret=FOURNISSEURS_ACTIFS[nom_fournisseur]["client_secret"],
            **infos,
        )


# ---------- Envoi d'e-mails (mot de passe oublié) ----------
# Les identifiants du compte expéditeur vivent dans email_config.json (jamais sur
# GitHub, voir .gitignore). Tant que ce fichier n'existe pas, envoyer_email_reinitialisation
# affiche simplement le lien dans la console du serveur : pratique pour développer et
# tester tout le parcours sans avoir à configurer un vrai compte e-mail.
def obtenir_config_email():
    """Lit email_config.json. Un fichier absent ou invalide donne juste {}."""
    if not CHEMIN_EMAIL.exists():
        return {}
    try:
        return json.loads(CHEMIN_EMAIL.read_text(encoding="utf-8"))
    except ValueError:
        return {}


CONFIG_EMAIL = obtenir_config_email()


# ---------- Administration ----------
# admin_config.json (jamais sur GitHub, voir .gitignore et le README)
# contient juste la liste des e-mails administrateurs. Dès qu'un compte avec un de
# ces e-mails a CONFIRMÉ son adresse (code reçu par e-mail), il reçoit les droits admin
# (voir promouvoir_si_admin) : pas besoin de modifier la base de données à la main.
def obtenir_config_admin():
    """Lit admin_config.json. Un fichier absent ou invalide donne juste {}."""
    if not CHEMIN_ADMIN.exists():
        return {}
    try:
        return json.loads(CHEMIN_ADMIN.read_text(encoding="utf-8"))
    except ValueError:
        return {}


CONFIG_ADMIN = obtenir_config_admin()
EMAILS_ADMIN = {adresse.lower() for adresse in CONFIG_ADMIN.get("emails", [])}


def promouvoir_si_admin(utilisateur_id, email, db):
    """Donne les droits administrateur à un compte dont l'e-mail figure dans
    EMAILS_ADMIN (voir admin_config.json), À CONDITION que cet e-mail soit confirmé :
    sans ça, il suffirait de s'inscrire avec l'adresse d'un admin pour le devenir.
    Appelé par ouvrir_session. Un compte déjà admin le reste même si on retire son
    e-mail du fichier ensuite (il faudrait alors modifier la base à la main).
    """
    if email and email.lower() in EMAILS_ADMIN:
        db.execute(
            "UPDATE utilisateurs SET est_admin = 1 WHERE id = ? AND email_verifie = 1",
            (utilisateur_id,),
        )
        db.commit()


# ---------- Sessions : membre connecté, ou inscription en attente de confirmation ----------
# Deux états possibles, jamais mélangés :
#   - session["utilisateur_id"] : le membre est connecté (compte prêt) ;
#   - session["verification_id"] : le compte existe mais son e-mail n'est pas encore
#     confirmé. La personne n'est PAS connectée : elle ne peut que saisir son code ou en
#     redemander un (voir verifier_email et renvoyer_code_verification).
def ouvrir_session(utilisateur_id, nom_utilisateur, email, db):
    """Connecte un membre dont le compte est prêt (e-mail confirmé, ou compte sans e-mail
    comme celui d'un réseau social). C'est ici, et pas avant, que l'admin déclaré dans
    admin_config.json reçoit ses droits. Remplace toute session précédente."""
    promouvoir_si_admin(utilisateur_id, email, db)
    ligne = db.execute("SELECT est_admin FROM utilisateurs WHERE id = ?", (utilisateur_id,)).fetchone()
    session.clear()
    session["utilisateur_id"] = utilisateur_id
    session["nom_utilisateur"] = nom_utilisateur
    session["est_admin"] = bool(ligne["est_admin"])


def attendre_confirmation(utilisateur_id):
    """Le compte existe mais son e-mail n'est pas confirmé : personne n'est connecté."""
    session.clear()
    session["verification_id"] = utilisateur_id


def compte_a_confirmer():
    """L'identifiant du compte qui confirme son e-mail en ce moment, ou None."""
    return session.get("verification_id") or session.get("utilisateur_id")


# ---------- Base de données ----------
def get_db():
    """Ouvre la base une seule fois par requête."""
    if "db" not in g:
        g.db = sqlite3.connect(CHEMIN_BASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def fermer_db(erreur=None):
    """Ferme la base à la fin de chaque requête."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def initialiser_db():
    """Crée les tables (voir schema.sql), range les prompts restés dans une ancienne
    catégorie, et ajoute les prompts de départ une seule fois (voir prompts_depart.sql)."""
    connexion = sqlite3.connect(CHEMIN_BASE)
    connexion.row_factory = sqlite3.Row
    try:
        connexion.executescript(CHEMIN_SCHEMA.read_text(encoding="utf-8"))
        migrer_colonnes_manquantes(connexion)
        corriger_anciennes_categories(connexion)
        semer_prompts_de_depart(connexion)
        connexion.commit()
    finally:
        connexion.close()


def migrer_colonnes_manquantes(connexion):
    """Ajoute les colonnes ajoutées après la création initiale de la table à une base
    plus ancienne (connexion sociale, puis e-mail, puis nom/prénom/email_verifie,
    puis est_admin, puis derniere_vue pour la messagerie, puis suggerer_mdp pour la
    suggestion de changer de mot de passe, et code_hash pour le code de réinitialisation).

    Si prompthub.db vient d'une ancienne version du projet, mot_de_passe_hash y est
    encore obligatoire : supprime ce fichier une fois pour repartir d'une base propre
    si tu veux tester la connexion sociale sur un compte existant.
    """
    colonnes = {ligne["name"] for ligne in connexion.execute("PRAGMA table_info(utilisateurs)")}
    for colonne, type_sql in (
        ("fournisseur", "TEXT"),
        ("identifiant_externe", "TEXT"),
        ("email", "TEXT"),
        ("nom", "TEXT"),
        ("prenom", "TEXT"),
        ("email_verifie", "INTEGER NOT NULL DEFAULT 0"),
        ("est_admin", "INTEGER NOT NULL DEFAULT 0"),
        ("derniere_vue", "TEXT"),
        ("suggerer_mdp", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if colonne not in colonnes:
            connexion.execute(f"ALTER TABLE utilisateurs ADD COLUMN {colonne} {type_sql}")

    # Le code à 6 chiffres de réinitialisation vit dans la même table que le jeton du lien :
    # une demande = un jeton + un code (voir generer_reinitialisation).
    colonnes_reinit = {ligne["name"] for ligne in connexion.execute("PRAGMA table_info(reinitialisations_mot_de_passe)")}
    if "code_hash" not in colonnes_reinit:
        connexion.execute("ALTER TABLE reinitialisations_mot_de_passe ADD COLUMN code_hash TEXT")

    # Index unique posé ici (et pas directement dans le CREATE TABLE de schema.sql) :
    # il doit être créé après coup pour une base ancienne, une fois la colonne email
    # ajoutée ci-dessus. NULL est autorisé plusieurs fois (comptes sans e-mail connu).
    connexion.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_utilisateurs_email ON utilisateurs(email)")


def corriger_anciennes_categories(connexion):
    """Range dans une catégorie actuelle les prompts restés dans une catégorie de la toute
    première version (Productivité, Code, Écriture, Apprentissage) : sans ça, ils n'apparaissent
    sous aucun filtre de la bibliothèque. Appelée à chaque démarrage, elle ne fait rien
    quand il n'y en a plus."""
    anciennes = tuple(ANCIENNES_CATEGORIES)
    marques = ", ".join("?" for _ in anciennes)
    prompts = connexion.execute(
        f"SELECT id, titre, categorie FROM prompts WHERE categorie IN ({marques})", anciennes
    ).fetchall()
    for prompt in prompts:
        nouvelle = EXCEPTIONS_ANCIENNES_CATEGORIES.get(prompt["titre"]) or ANCIENNES_CATEGORIES[prompt["categorie"]]
        connexion.execute("UPDATE prompts SET categorie = ? WHERE id = ?", (nouvelle, prompt["id"]))


def semer_prompts_de_depart(connexion):
    """Ajoute les prompts de départ (prompts_depart.sql) UNE SEULE FOIS : à la création de la
    base. Ensuite, un prompt de départ supprimé ne revient plus. Une base qui contient déjà
    des prompts (la tienne) est simplement marquée « déjà semée » : rien n'y est ajouté."""
    deja_seme = connexion.execute("SELECT 1 FROM parametres WHERE cle = 'prompts_depart_semes'").fetchone()
    if deja_seme is None:
        nombre = connexion.execute("SELECT COUNT(*) AS nombre FROM prompts").fetchone()["nombre"]
        if nombre == 0:
            connexion.executescript(CHEMIN_PROMPTS_DEPART.read_text(encoding="utf-8"))
        connexion.execute("INSERT OR IGNORE INTO parametres (cle, valeur) VALUES ('prompts_depart_semes', '1')")


def nettoyer(valeur):
    """Renvoie le texte sans espaces autour, ou '' si ce n'est pas du texte."""
    return valeur.strip() if isinstance(valeur, str) else ""


def texte_ou_vide(valeur):
    """Comme nettoyer(), mais sans retirer les espaces (utile pour un mot de passe)."""
    return valeur if isinstance(valeur, str) else ""


def nom_propre_valide(valeur):
    """Un nom ou un prénom fait 2 à 50 caractères : des lettres (accentuées ou non), avec
    des espaces, tirets, apostrophes ou points (voir inscription()). Ni chiffre ni symbole
    comme < > ou ", pour qu'on ne puisse pas glisser de code ou de lien dans un nom."""
    if not 2 <= len(valeur) <= 50 or not unicodedata.category(valeur[0]).startswith("L"):
        return False
    return all(unicodedata.category(c)[0] in ("L", "M") or c in " '’.-" for c in valeur)


def email_valide(email):
    """Vérifie un format simple : quelque chose@quelque-chose.quelque-chose, sans espaces."""
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email))


def mot_de_passe_valide(mot_de_passe):
    """8 caractères minimum, avec au moins une majuscule, un chiffre et un symbole."""
    if len(mot_de_passe) < 8:
        return False
    a_majuscule = any(caractere.isupper() for caractere in mot_de_passe)
    a_chiffre = any(caractere.isdigit() for caractere in mot_de_passe)
    a_symbole = any(not caractere.isalnum() for caractere in mot_de_passe)
    return a_majuscule and a_chiffre and a_symbole


def nom_utilisateur_depuis_profil(brut):
    """Fabrique un pseudo valide (3 à 20 caractères) à partir du profil d'un réseau social."""
    nettoye = re.sub(r"[^A-Za-z0-9_]", "", (brut or "").replace(" ", "_"))
    nettoye = nettoye[:20]
    return nettoye if len(nettoye) >= 3 else ""


def nom_utilisateur_disponible(nom, db):
    ligne = db.execute("SELECT 1 FROM utilisateurs WHERE nom_utilisateur = ?", (nom,)).fetchone()
    return ligne is None


def nom_utilisateur_unique(base, db):
    """Ajoute un numéro à la fin du pseudo si celui-ci est déjà pris (ex : kris2, kris3...)."""
    base = base or "membre"
    if nom_utilisateur_disponible(base, db):
        return base

    compteur = 2
    while True:
        suffixe = str(compteur)
        candidat = base[: 20 - len(suffixe)] + suffixe
        if nom_utilisateur_disponible(candidat, db):
            return candidat
        compteur += 1


def translitterer(texte):
    """Remplace les lettres accentuées par leur équivalent simple (é -> e, ç -> c,
    ö -> o...), pour que le pseudo généré automatiquement reste lisible plutôt que de
    perdre purement et simplement ces lettres (voir pseudo_depuis_identite)."""
    decompose = unicodedata.normalize("NFKD", texte)
    return "".join(caractere for caractere in decompose if not unicodedata.combining(caractere))


def pseudo_depuis_identite(nom, prenom, db):
    """Fabrique le pseudo d'un compte inscrit par e-mail, à partir du prénom et du nom,
    suivis de 3 chiffres choisis par le système pour le rendre unique (ex : KrisLuryche482).

    L'utilisateur ne choisit plus son pseudo lui-même (voir inscription()) : il s'en
    sert seulement pour se connecter ensuite (en plus de son e-mail).
    """
    base = re.sub(r"[^A-Za-z0-9]", "", translitterer(f"{prenom}{nom}"))
    base = base[:17] or "membre"

    for _ in range(20):
        candidat = f"{base}{secrets.randbelow(900) + 100}"
        if nom_utilisateur_disponible(candidat, db):
            return candidat

    # Dans le cas très improbable où les 20 essais aléatoires sont tous déjà pris :
    # on retombe sur un compteur classique (krisluryche2, krisluryche3...).
    return nom_utilisateur_unique(base, db)


def extraire_profil(fournisseur, client, jeton):
    """Renvoie (identifiant_externe, nom_affiche) à partir de la réponse du réseau social."""
    if fournisseur in ("google", "linkedin"):
        profil = jeton.get("userinfo") or {}
        identifiant = profil.get("sub")
        nom = profil.get("name") or profil.get("given_name") or ""
        return (str(identifiant), nom) if identifiant else (None, "")

    if fournisseur == "github":
        profil = client.get("user").json()
        identifiant = profil.get("id")
        nom = profil.get("login") or profil.get("name") or ""
        return (str(identifiant), nom) if identifiant else (None, "")

    if fournisseur == "facebook":
        profil = client.get("me", params={"fields": "id,name"}).json()
        identifiant = profil.get("id")
        nom = profil.get("name") or ""
        return (str(identifiant), nom) if identifiant else (None, "")

    return (None, "")


def maintenant_utc():
    """L'heure actuelle en UTC, sans fuseau (comme celles déjà enregistrées en base).

    Remplace datetime.utcnow(), déconseillé depuis Python 3.12 : même résultat, mais sans
    avertissement.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- Mot de passe oublié ----------
def hacher_code_reinit(utilisateur_id, code):
    """Le hash du code à 6 chiffres, calculé avec la clé secrète du site (secret_key.txt).

    Un code n'a que 1 000 000 de possibilités : avec un simple hash, quelqu'un qui lirait la
    base de données retrouverait n'importe quel code en quelques secondes. Avec la clé secrète
    (qui n'est pas dans la base), c'est impossible sans elle.
    """
    message = f"{utilisateur_id}:{code}".encode("utf-8")
    return hmac.new(str(app.secret_key).encode("utf-8"), message, hashlib.sha256).hexdigest()


def generer_reinitialisation(utilisateur_id, db, avec_code=True):
    """Crée une demande de réinitialisation, valable 30 minutes : un jeton (pour le lien) et,
    si avec_code est vrai, un code à 6 chiffres. Renvoie (jeton, code) ; code vaut None sans code.

    Le lien et le code sont deux façons d'ouvrir la MÊME demande : l'utiliser d'une façon la
    ferme (colonne utilise), donc l'autre ne marche plus. Seuls des hash partent en base (voir
    hacher_code_reinit) : le jeton et le code en clair n'existent que dans l'e-mail envoyé
    (ou affiché, voir envoyer_email_reinitialisation).
    """
    # Une nouvelle demande annule les précédentes : un seul lien et un seul code valables à la fois.
    db.execute(
        "UPDATE reinitialisations_mot_de_passe SET utilise = 1 WHERE utilisateur_id = ? AND utilise = 0",
        (utilisateur_id,),
    )
    jeton = secrets.token_urlsafe(32)
    jeton_hash = hashlib.sha256(jeton.encode("utf-8")).hexdigest()
    code = f"{secrets.randbelow(1_000_000):06d}" if avec_code else None
    code_hash = hacher_code_reinit(utilisateur_id, code) if code else None
    expire_le = (maintenant_utc() + DUREE_JETON_RESET).isoformat()
    db.execute(
        "INSERT INTO reinitialisations_mot_de_passe (utilisateur_id, jeton_hash, code_hash, expire_le) "
        "VALUES (?, ?, ?, ?)",
        (utilisateur_id, jeton_hash, code_hash, expire_le),
    )
    db.commit()
    return jeton, code


def generer_jeton_reset(utilisateur_id, db):
    """Comme generer_reinitialisation, mais sans code : renvoie seulement le jeton du lien."""
    return generer_reinitialisation(utilisateur_id, db, avec_code=False)[0]


def trouver_reset_par_code(utilisateur_id, code, db):
    """Retrouve la demande de réinitialisation de ce compte qui correspond à ce code (tapé par la
    personne). Renvoie None si le code est faux, déjà utilisé, annulé ou expiré."""
    ligne = db.execute(
        "SELECT id AS reset_id, expire_le FROM reinitialisations_mot_de_passe "
        "WHERE utilisateur_id = ? AND code_hash = ? AND utilise = 0",
        (utilisateur_id, hacher_code_reinit(utilisateur_id, code)),
    ).fetchone()

    if ligne is None:
        return None
    if datetime.fromisoformat(ligne["expire_le"]) < maintenant_utc():
        return None
    return ligne


def lancer_reinitialisation(email, db):
    """Tout ce qui suit une demande « mot de passe oublié » pour cette adresse : les limites
    d'envoi, la création du lien et du code, puis l'e-mail. Ne renvoie rien : la réponse du site
    est la même dans tous les cas (voir demander_reinitialisation), pour ne pas révéler quelles
    adresses ont un compte.

    Le code n'est créé que pour un compte dont l'e-mail est confirmé : sinon, quelqu'un qui se
    serait inscrit avec l'adresse d'un autre garderait son propre mot de passe après la connexion
    de la vraie personne par code. Ces comptes-là n'ont que le lien (qui change le mot de passe).
    """
    if not (
        essai_permis("oubli:" + email[:120], LIMITE_OUBLI_EMAIL)
        and essai_permis("oubli-ip:" + adresse_ip(), LIMITE_OUBLI_IP)
    ):
        return

    # Nouveau code : les codes faux de l'ancien ne comptent plus.
    oublier_essais("code-reinit:" + email[:120])

    ligne = db.execute(
        "SELECT id, nom_utilisateur, email_verifie FROM utilisateurs "
        "WHERE email = ? AND mot_de_passe_hash IS NOT NULL",
        (email,),
    ).fetchone()
    if ligne is None:
        return

    jeton, code = generer_reinitialisation(ligne["id"], db, avec_code=bool(ligne["email_verifie"]))
    lien = url_for("page_reinitialisation", jeton=jeton, _external=True)
    # Si l'envoi échoue, l'erreur s'affiche dans la console du serveur (voir envoyer_email_reinitialisation).
    envoyer_email_reinitialisation(email, ligne["nom_utilisateur"], lien, code)


def masquer_email(email):
    """« awa@gmail.com » devient « a***@gmail.com » : on rappelle à la personne où le code est
    parti sans afficher l'adresse en entier."""
    debut, _, domaine = email.partition("@")
    return (debut[:1] + "***@" + domaine) if domaine else "***"


def trouver_reset_valide(jeton, db):
    """Retrouve la demande de réinitialisation correspondant à ce jeton (reçu en clair
    dans l'URL). Renvoie None si le jeton est inconnu, déjà utilisé ou expiré."""
    jeton_hash = hashlib.sha256(jeton.encode("utf-8")).hexdigest()
    ligne = db.execute(
        "SELECT reinitialisations_mot_de_passe.id AS reset_id, "
        "reinitialisations_mot_de_passe.expire_le, "
        "utilisateurs.id AS utilisateur_id, utilisateurs.nom_utilisateur "
        "FROM reinitialisations_mot_de_passe "
        "JOIN utilisateurs ON utilisateurs.id = reinitialisations_mot_de_passe.utilisateur_id "
        "WHERE reinitialisations_mot_de_passe.jeton_hash = ? "
        "AND reinitialisations_mot_de_passe.utilise = 0",
        (jeton_hash,),
    ).fetchone()

    if ligne is None:
        return None
    if datetime.fromisoformat(ligne["expire_le"]) < maintenant_utc():
        return None
    return ligne


def envoyer_email_reinitialisation(email, nom_utilisateur, lien, code=None):
    """Envoie par e-mail le lien de réinitialisation et, s'il y en a un, le code à 6 chiffres.

    Sinon (cas par défaut, email_config.json pas rempli), affiche simplement le lien et le code
    dans la console du serveur : ça permet de tester tout le parcours "mot de passe oublié"
    sans avoir à configurer un vrai compte e-mail (voir le README).

    Renvoie True si l'e-mail est parti (ou affiché dans la console), False si l'envoi a
    échoué (serveur d'e-mails injoignable, identifiants refusés...) : l'erreur est alors
    affichée dans la console du serveur, et le site ne plante plus.
    """
    if not CONFIG_EMAIL.get("serveur") or not CONFIG_EMAIL.get("adresse") or not CONFIG_EMAIL.get("mot_de_passe"):
        print(
            f"[PromptHub] Aucun e-mail configuré (voir le README). "
            f"Lien de réinitialisation pour {nom_utilisateur} <{email}> : {lien}"
        )
        if code:
            print(f"[PromptHub] Code de réinitialisation à 6 chiffres pour {nom_utilisateur} <{email}> : {code}")
        return True

    message = EmailMessage()
    message["Subject"] = "Réinitialise ton mot de passe PromptHub"
    message["From"] = CONFIG_EMAIL["adresse"]
    message["To"] = email
    if code:
        message.set_content(
            f"Bonjour {nom_utilisateur},\n\n"
            "Quelqu'un (probablement toi) a demandé à réinitialiser le mot de passe de ton "
            "compte PromptHub. Tu as deux façons de continuer, valables 30 minutes "
            "(utiliser l'une annule l'autre) :\n\n"
            "1. Saisis ce code à 6 chiffres sur la page PromptHub restée ouverte. Tu seras "
            "connecté, puis on te proposera de choisir un nouveau mot de passe :\n\n"
            f"        {code}\n\n"
            "2. Ou clique sur ce lien pour choisir directement un nouveau mot de passe :\n\n"
            f"{lien}\n\n"
            "Ne donne ce code à personne. Si tu n'es pas à l'origine de cette demande, "
            "tu peux ignorer cet e-mail : ton mot de passe actuel reste inchangé."
        )
    else:
        message.set_content(
            f"Bonjour {nom_utilisateur},\n\n"
            "Quelqu'un (probablement toi) a demandé à réinitialiser le mot de passe de ton "
            "compte PromptHub. Clique sur ce lien pour choisir un nouveau mot de passe "
            f"(valable 30 minutes) :\n\n{lien}\n\n"
            "Si tu n'es pas à l'origine de cette demande, tu peux ignorer cet e-mail : "
            "ton mot de passe actuel reste inchangé."
        )

    try:
        with smtplib.SMTP_SSL(CONFIG_EMAIL["serveur"], CONFIG_EMAIL.get("port", 465), timeout=15) as serveur:
            serveur.login(CONFIG_EMAIL["adresse"], CONFIG_EMAIL["mot_de_passe"])
            serveur.send_message(message)
    except OSError as erreur:
        # OSError couvre le réseau coupé, le serveur introuvable (socket.gaierror), le délai
        # dépassé et toutes les erreurs de smtplib (identifiants refusés, etc.).
        print(f"[PromptHub] Envoi de l'e-mail de réinitialisation impossible : {erreur}")
        return False
    return True


def envoyer_email_sanction(email, sujet, texte):
    """Prévient un membre par e-mail d'une sanction (avertissement, suspension, bannissement,
    levée). Appelée par sanctions.py. Sans email_config.json, le message s'affiche dans la
    console du serveur, comme pour la réinitialisation du mot de passe.

    Renvoie True si l'e-mail est parti (ou affiché dans la console), False s'il a échoué."""
    if not CONFIG_EMAIL.get("serveur") or not CONFIG_EMAIL.get("adresse") or not CONFIG_EMAIL.get("mot_de_passe"):
        print(f"[PromptHub] Aucun e-mail configuré (voir le README). Message pour <{email}> : {sujet}")
        print(texte)
        return True

    message = EmailMessage()
    message["Subject"] = sujet
    message["From"] = CONFIG_EMAIL["adresse"]
    message["To"] = email
    message.set_content(texte)
    try:
        with smtplib.SMTP_SSL(CONFIG_EMAIL["serveur"], CONFIG_EMAIL.get("port", 465), timeout=15) as serveur:
            serveur.login(CONFIG_EMAIL["adresse"], CONFIG_EMAIL["mot_de_passe"])
            serveur.send_message(message)
    except OSError as erreur:
        print(f"[PromptHub] Envoi de l'e-mail de sanction impossible : {erreur}")
        return False
    return True


# ---------- Vérification de l'e-mail (inscription) ----------
DUREE_CODE_VERIFICATION = timedelta(minutes=30)


def generer_code_verification(utilisateur_id, db):
    """Crée un code de vérification à 6 chiffres, valable 30 minutes.

    Même principe que generer_jeton_reset : seul le hash du code part en base, le
    code en clair n'existe que dans l'e-mail envoyé (ou affiché, voir
    envoyer_email_verification). Les codes précédents sont annulés : un seul code est
    valable à la fois, sinon plus on en demande, plus il est facile d'en deviner un.
    """
    db.execute(
        "UPDATE verifications_email SET utilise = 1 WHERE utilisateur_id = ? AND utilise = 0",
        (utilisateur_id,),
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    expire_le = (maintenant_utc() + DUREE_CODE_VERIFICATION).isoformat()
    db.execute(
        "INSERT INTO verifications_email (utilisateur_id, code_hash, expire_le) VALUES (?, ?, ?)",
        (utilisateur_id, code_hash, expire_le),
    )
    db.commit()
    return code


def trouver_verification_valide(utilisateur_id, code, db):
    """Retrouve la demande de vérification correspondant à ce code (reçu en clair,
    tapé par l'utilisateur). Renvoie None si inconnu, déjà utilisé ou expiré."""
    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    ligne = db.execute(
        "SELECT id, expire_le FROM verifications_email "
        "WHERE utilisateur_id = ? AND code_hash = ? AND utilise = 0",
        (utilisateur_id, code_hash),
    ).fetchone()

    if ligne is None:
        return None
    if datetime.fromisoformat(ligne["expire_le"]) < maintenant_utc():
        return None
    return ligne


def envoyer_email_verification(email, prenom, code):
    """Envoie le code de vérification par e-mail si email_config.json est rempli.

    Sinon (cas par défaut), affiche simplement le code dans la console du serveur :
    ça permet de tester tout le parcours d'inscription sans avoir à configurer un
    vrai compte e-mail (voir le README).

    Renvoie True si l'e-mail est parti (ou affiché dans la console), False si l'envoi a
    échoué : l'erreur est alors affichée dans la console du serveur, et c'est à l'appelant
    de prévenir la personne (voir inscription et renvoyer_code_verification).
    """
    if not CONFIG_EMAIL.get("serveur") or not CONFIG_EMAIL.get("adresse") or not CONFIG_EMAIL.get("mot_de_passe"):
        print(
            f"[PromptHub] Aucun e-mail configuré (voir le README). "
            f"Code de vérification pour {prenom} <{email}> : {code}"
        )
        return True

    message = EmailMessage()
    message["Subject"] = "Confirme ton adresse e-mail PromptHub"
    message["From"] = CONFIG_EMAIL["adresse"]
    message["To"] = email
    message.set_content(
        f"Bonjour {prenom},\n\n"
        "Voici ton code de confirmation pour terminer ton inscription sur PromptHub "
        f"(valable 30 minutes) :\n\n{code}\n\n"
        "Si tu n'es pas à l'origine de cette inscription, tu peux ignorer cet e-mail."
    )

    try:
        with smtplib.SMTP_SSL(CONFIG_EMAIL["serveur"], CONFIG_EMAIL.get("port", 465), timeout=15) as serveur:
            serveur.login(CONFIG_EMAIL["adresse"], CONFIG_EMAIL["mot_de_passe"])
            serveur.send_message(message)
    except OSError as erreur:
        # OSError couvre le réseau coupé, le serveur introuvable (socket.gaierror), le délai
        # dépassé et toutes les erreurs de smtplib (identifiants refusés, etc.).
        print(f"[PromptHub] Envoi de l'e-mail de vérification impossible : {erreur}")
        return False
    return True


def creer_et_envoyer_code(utilisateur_id, email, prenom, db):
    """Crée un code de vérification et l'envoie. Renvoie True si l'e-mail est parti.

    Si l'envoi échoue, le code est annulé : il ne servirait à rien (personne ne l'a reçu),
    et il ne doit pas empêcher d'en redemander un tout de suite (voir code_envoye_recemment).
    """
    code = generer_code_verification(utilisateur_id, db)
    if envoyer_email_verification(email, prenom, code):
        oublier_essais(f"code:{utilisateur_id}")  # nouveau code : on repart de zéro
        return True

    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    db.execute(
        "DELETE FROM verifications_email WHERE utilisateur_id = ? AND code_hash = ?",
        (utilisateur_id, code_hash),
    )
    db.commit()
    return False


def code_envoye_recemment(utilisateur_id, db):
    """Vrai si un code a été envoyé il y a moins de DELAI_RENVOI_CODE (anti-spam)."""
    ligne = db.execute(
        "SELECT cree_le FROM verifications_email WHERE utilisateur_id = ? ORDER BY id DESC LIMIT 1",
        (utilisateur_id,),
    ).fetchone()
    if ligne is None:
        return False
    # cree_le vient de CURRENT_TIMESTAMP dans schema.sql : "2026-11-30 10:03:00", en UTC.
    cree_le = datetime.strptime(ligne["cree_le"], "%Y-%m-%d %H:%M:%S")
    return maintenant_utc() - cree_le < DELAI_RENVOI_CODE


def trop_de_codes_envoyes(utilisateur_id, db):
    """Vrai si CODES_MAX_PAR_HEURE codes (ou plus) ont déjà été envoyés à ce compte depuis
    une heure : empêche d'inonder la boîte mail de quelqu'un."""
    ligne = db.execute(
        "SELECT COUNT(*) AS nombre FROM verifications_email "
        "WHERE utilisateur_id = ? AND cree_le > datetime('now', '-1 hour')",
        (utilisateur_id,),
    ).fetchone()
    return ligne["nombre"] >= CODES_MAX_PAR_HEURE


# ---------- Limite d'essais (contre les devinettes de mots de passe et de codes) ----------
# La mémoire du serveur garde, pour chaque "clé" (ex : "connexion:kris"), les instants des
# essais récents. Elle repart à zéro quand le serveur redémarre : c'est suffisant tant que
# le site tourne dans un seul processus (ce que la messagerie impose déjà).
ESSAIS_RECENTS = {}
VERROU_ESSAIS = threading.Lock()
# Plus longue durée de toutes les limites ci-dessus : au-delà, un essai n'a plus d'importance.
DUREE_MAX_ESSAIS = 60 * 60


def adresse_ip():
    """L'adresse de la personne qui appelle. (Derrière un proxy, ce sera à adapter lors de
    la mise en ligne.)"""
    return request.remote_addr or "inconnue"


def limite_atteinte(cle, limite):
    """Vrai si cette clé a déjà fait tous ses essais autorisés (voir LIMITE_...)."""
    maximum, duree = limite
    maintenant = time.monotonic()
    with VERROU_ESSAIS:
        recents = [instant for instant in ESSAIS_RECENTS.get(cle, []) if maintenant - instant < duree]
    return len(recents) >= maximum


def compter_essai(cle, limite):
    """Note un essai (raté) pour cette clé."""
    maintenant = time.monotonic()
    with VERROU_ESSAIS:
        if len(ESSAIS_RECENTS) > 5000:
            # Ménage : on oublie les clés dont tous les essais sont trop vieux.
            for ancienne in [c for c, v in ESSAIS_RECENTS.items() if maintenant - v[-1] > DUREE_MAX_ESSAIS]:
                del ESSAIS_RECENTS[ancienne]
        recents = [instant for instant in ESSAIS_RECENTS.get(cle, []) if maintenant - instant < limite[1]]
        recents.append(maintenant)
        ESSAIS_RECENTS[cle] = recents


def oublier_essais(cle):
    """Efface les essais notés pour cette clé (après une réussite, par exemple)."""
    with VERROU_ESSAIS:
        ESSAIS_RECENTS.pop(cle, None)


def essai_permis(cle, limite):
    """Pour une action qu'on limite quoi qu'il arrive (inscription, mot de passe oublié) :
    renvoie False si la limite est atteinte, sinon note l'essai et renvoie True."""
    if limite_atteinte(cle, limite):
        return False
    compter_essai(cle, limite)
    return True


# ---------- Prompts : tags ----------
def nettoyer_tags(brut):
    """Prend la liste de tags envoyée par le client et en renvoie jusqu'à 8, nettoyés,
    en minuscules et sans doublon (voir la table tags dans schema.sql)."""
    if not isinstance(brut, list):
        return []

    tags = []
    for valeur in brut:
        tag = nettoyer(valeur).lower()
        if 2 <= len(tag) <= 30 and tag not in tags:
            tags.append(tag)
        if len(tags) == 8:
            break
    return tags


def enregistrer_tags(prompt_id, tags, db):
    """Relie prompt_id à chaque tag de la liste (les crée s'ils n'existent pas encore),
    après avoir retiré les anciens liens : sert aussi bien à la création qu'à la
    modification d'un prompt (voir creer_prompt/modifier_prompt)."""
    db.execute("DELETE FROM prompts_tags WHERE prompt_id = ?", (prompt_id,))
    for tag in tags:
        ligne = db.execute("SELECT id FROM tags WHERE nom = ?", (tag,)).fetchone()
        if ligne is None:
            curseur = db.execute("INSERT INTO tags (nom) VALUES (?)", (tag,))
            tag_id = curseur.lastrowid
        else:
            tag_id = ligne["id"]
        db.execute(
            "INSERT OR IGNORE INTO prompts_tags (prompt_id, tag_id) VALUES (?, ?)",
            (prompt_id, tag_id),
        )
    db.commit()


def tags_du_prompt(prompt_id, db):
    lignes = db.execute(
        "SELECT tags.nom FROM tags "
        "JOIN prompts_tags ON prompts_tags.tag_id = tags.id "
        "WHERE prompts_tags.prompt_id = ? ORDER BY tags.nom",
        (prompt_id,),
    ).fetchall()
    return [ligne["nom"] for ligne in lignes]


# ---------- Prompts : mise en forme pour l'API ----------
def prompt_en_dict(ligne, db, utilisateur_id, est_admin):
    """Construit le dictionnaire complet d'un prompt pour la bibliothèque : tags,
    favoris, note moyenne, nombre de commentaires, et les droits de l'utilisateur
    connecté sur ce prompt précis (favori/note déjà posés, modification autorisée)."""
    prompt_id = ligne["id"]

    favoris_ligne = db.execute(
        "SELECT COUNT(*) AS nombre, "
        "SUM(CASE WHEN utilisateur_id = ? THEN 1 ELSE 0 END) AS le_mien "
        "FROM favoris WHERE prompt_id = ?",
        (utilisateur_id, prompt_id),
    ).fetchone()

    notes_ligne = db.execute(
        "SELECT COUNT(*) AS nombre, AVG(etoiles) AS moyenne FROM notes WHERE prompt_id = ?",
        (prompt_id,),
    ).fetchone()

    ma_note_ligne = db.execute(
        "SELECT etoiles FROM notes WHERE prompt_id = ? AND utilisateur_id = ?",
        (prompt_id, utilisateur_id),
    ).fetchone()

    nombre_commentaires = db.execute(
        "SELECT COUNT(*) AS nombre FROM commentaires WHERE prompt_id = ?", (prompt_id,)
    ).fetchone()["nombre"]

    return {
        "id": prompt_id,
        "titre": ligne["titre"],
        "contenu": ligne["contenu"],
        "categorie": ligne["categorie"],
        "tags": tags_du_prompt(prompt_id, db),
        "auteur": ligne["auteur"],
        "auteur_id": ligne["auteur_id"],
        "nombre_favoris": favoris_ligne["nombre"],
        "est_favori": bool(favoris_ligne["le_mien"]),
        "moyenne_etoiles": round(notes_ligne["moyenne"], 1) if notes_ligne["moyenne"] is not None else None,
        "nombre_notes": notes_ligne["nombre"],
        "ma_note": ma_note_ligne["etoiles"] if ma_note_ligne else None,
        "nombre_commentaires": nombre_commentaires,
        "est_auteur": ligne["auteur_id"] == utilisateur_id,
        "peut_modifier": ligne["auteur_id"] == utilisateur_id or est_admin,
    }


REQUETE_PROMPT_DE_BASE = (
    "SELECT prompts.id, prompts.titre, prompts.contenu, prompts.categorie, prompts.auteur_id, "
    "COALESCE(utilisateurs.nom_utilisateur, 'PromptHub') AS auteur "
    "FROM prompts LEFT JOIN utilisateurs ON utilisateurs.id = prompts.auteur_id "
)


def commentaire_en_dict(ligne, utilisateur_id, est_admin, db):
    votes = db.execute(
        "SELECT COALESCE(SUM(CASE WHEN valeur = 1 THEN 1 ELSE 0 END), 0) AS pour, "
        "COALESCE(SUM(CASE WHEN valeur = -1 THEN 1 ELSE 0 END), 0) AS contre "
        "FROM votes_commentaires WHERE commentaire_id = ?",
        (ligne["id"],),
    ).fetchone()
    mon_vote_ligne = db.execute(
        "SELECT valeur FROM votes_commentaires WHERE commentaire_id = ? AND utilisateur_id = ?",
        (ligne["id"], utilisateur_id),
    ).fetchone()

    return {
        "id": ligne["id"],
        "contenu": ligne["contenu"],
        "auteur": ligne["auteur"],
        "auteur_id": ligne["auteur_id"],
        "est_auteur": ligne["auteur_id"] == utilisateur_id,
        "cree_le": ligne["cree_le"],
        "pour": votes["pour"],
        "contre": votes["contre"],
        "mon_vote": mon_vote_ligne["valeur"] if mon_vote_ligne else 0,
        "peut_supprimer": ligne["auteur_id"] == utilisateur_id or est_admin,
    }


def connexion_requise(vue):
    """Décorateur : bloque une route si personne n'est connecté."""

    @wraps(vue)
    def route_protegee(*args, **kwargs):
        if "utilisateur_id" not in session:
            return jsonify({"erreur": "Connecte-toi pour continuer."}), 401
        return vue(*args, **kwargs)

    return route_protegee


# ---------- Retour à la page d'origine après la connexion ----------
@app.after_request
def memoriser_page_d_origine(reponse):
    """Quand une page réservée renvoie un visiteur vers /connexion (bibliothèque,
    messagerie, espace personnel, générateur...), ajoute la page demandée à l'adresse :
    /connexion?suite=/generateur. connexion.js s'en sert pour y revenir une fois connecté.

    Un seul endroit pour toutes les pages : chacune garde son simple redirect("/connexion").
    """
    destination = urlparse(reponse.headers.get("Location", ""))
    if (
        reponse.status_code == 302
        and request.method == "GET"
        and destination.path == "/connexion"
        and not destination.query
        and not request.path.startswith(("/connexion", "/bienvenue", "/reinitialiser"))
    ):
        reponse.headers["Location"] = "/connexion?" + urlencode({"suite": request.full_path.rstrip("?")})
    return reponse


def adresse_de_retour_valide(adresse):
    """Une adresse de retour valable est un chemin de ce site ("/bibliotheque",
    "/generateur?mots=..."), jamais l'adresse d'un autre site ni la page de connexion
    elle-même. C'est la même règle que adresseDeRetourValide dans connexion.js."""
    return (
        isinstance(adresse, str)
        and 1 <= len(adresse) <= 1000
        and adresse.startswith("/")
        and not adresse.startswith(("//", "/\\", "/connexion", "/reinitialiser"))
        and all(ord(caractere) >= 32 and ord(caractere) != 127 for caractere in adresse)
    )


# ---------- En-têtes de sécurité ----------
@app.after_request
def ajouter_entetes_de_securite(reponse):
    """Trois protections simples, ajoutées à toutes les réponses (pages, API, fichiers) :
    - nosniff : le navigateur respecte le type annoncé d'un fichier au lieu de le deviner ;
    - SAMEORIGIN : une autre adresse ne peut pas afficher PromptHub dans un cadre (iframe),
      ce qui empêche de te faire cliquer sur un faux bouton caché ;
    - Referrer-Policy : en quittant le site, le navigateur ne transmet que le nom du site,
      pas l'adresse complète de la page."""
    reponse.headers.setdefault("X-Content-Type-Options", "nosniff")
    reponse.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    reponse.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return reponse


# ---------- Pages ----------
@app.get("/")
def accueil():
    return render_template("index.html")


@app.get("/favicon.ico")
def favicon():
    """Les navigateurs demandent toujours /favicon.ico : sans cette route, chaque page
    provoquait une erreur 404. Le fichier est dans static/."""
    return send_from_directory(app.static_folder, "favicon.ico", mimetype="image/vnd.microsoft.icon", max_age=86400)


@app.get("/bienvenue")
def page_bienvenue():
    if "utilisateur_id" not in session:
        return redirect(url_for("page_connexion"))

    db = get_db()

    utilisateur = db.execute(
        "SELECT nom_utilisateur, email, email_verifie, mot_de_passe_hash "
        "FROM utilisateurs WHERE id = ?",
        (session["utilisateur_id"],)
    ).fetchone()

    if utilisateur is None:
        session.clear()
        return redirect(url_for("page_connexion"))

    # Les comptes créés avec e-mail et mot de passe doivent
    # avoir confirmé leur adresse avant d'accéder à cette page.
    # Les comptes sociaux ne sont pas concernés par cette vérification.
    if (
        utilisateur["email"]
        and utilisateur["mot_de_passe_hash"]
        and not utilisateur["email_verifie"]
    ):
        return redirect(url_for("page_connexion"))

    return render_template(
        "bienvenue.html",
        nom_utilisateur=utilisateur["nom_utilisateur"]
    )


@app.get("/bibliotheque")
def page_bibliotheque():
    """La bibliothèque complète (recherche, filtres, favoris, notes, commentaires,
    mes prompts...) est réservée aux membres connectés ; l'accueil n'en garde qu'un
    aperçu public (voir apercu_prompts)."""
    if "utilisateur_id" not in session:
        return redirect(url_for("page_connexion"))
    return render_template("bibliotheque.html", categories=CATEGORIES)


@app.get("/connexion")
def page_connexion():
    fournisseurs = [dict(f, actif=f["id"] in FOURNISSEURS_ACTIFS) for f in FOURNISSEURS_AFFICHAGE]
    return render_template("connexion.html", fournisseurs=fournisseurs)


@app.get("/connexion/<fournisseur>")
def connexion_sociale(fournisseur):
    """Lance la connexion via un réseau social (redirige vers Google, GitHub...)."""
    if fournisseur not in FOURNISSEURS_ACTIFS:
        return redirect(url_for("page_connexion"))

    # La page d'où vient la personne (connexion.js l'ajoute à l'adresse : ?suite=/generateur...)
    # est gardée dans la session le temps du détour par le réseau social.
    suite = request.args.get("suite", "")
    if adresse_de_retour_valide(suite):
        session["suite_connexion"] = suite
    else:
        session.pop("suite_connexion", None)

    client = oauth.create_client(fournisseur)
    destination = url_for("retour_connexion_sociale", fournisseur=fournisseur, _external=True)
    return client.authorize_redirect(destination)


@app.get("/connexion/<fournisseur>/retour")
def retour_connexion_sociale(fournisseur):
    """Reçoit la réponse du réseau social, puis connecte ou crée le compte."""
    suite = session.pop("suite_connexion", "")
    if not adresse_de_retour_valide(suite):
        suite = ""
    if fournisseur not in FOURNISSEURS_ACTIFS:
        return redirect(url_for("page_connexion"))

    client = oauth.create_client(fournisseur)
    try:
        jeton = client.authorize_access_token()
        identifiant_externe, nom_affiche = extraire_profil(fournisseur, client, jeton)
    except Exception:
        # Le visiteur a peut-être refusé l'accès, ou le réseau social a renvoyé une
        # erreur : dans tous les cas, on revient simplement à la page de connexion.
        identifiant_externe, nom_affiche = None, ""

    if not identifiant_externe:
        # Échec ou refus : on revient à la connexion, sans perdre la page d'origine.
        return redirect(url_for("page_connexion", suite=suite) if suite else url_for("page_connexion"))

    db = get_db()
    ligne = db.execute(
        "SELECT id, nom_utilisateur, est_admin FROM utilisateurs WHERE fournisseur = ? AND identifiant_externe = ?",
        (fournisseur, identifiant_externe),
    ).fetchone()

    if ligne is None:
        # Un compte de réseau social banni ne peut pas se recréer un compte (voir sanctions.py).
        if inscription_interdite(fournisseur=fournisseur, identifiant_externe=identifiant_externe):
            return redirect("/compte-bloque")
        nom = nom_utilisateur_unique(nom_utilisateur_depuis_profil(nom_affiche), db)
        curseur = db.execute(
            "INSERT INTO utilisateurs (nom_utilisateur, fournisseur, identifiant_externe) VALUES (?, ?, ?)",
            (nom, fournisseur, identifiant_externe),
        )
        db.commit()
        session["utilisateur_id"] = curseur.lastrowid
        session["nom_utilisateur"] = nom
        session["est_admin"] = False
    else:
        session["utilisateur_id"] = ligne["id"]
        session["nom_utilisateur"] = ligne["nom_utilisateur"]
        session["est_admin"] = bool(ligne["est_admin"])

    # Comme pour la connexion par e-mail : retour à la page d'origine, sinon /bienvenue.
    return redirect(suite or url_for("page_bienvenue"))


# ---------- API : prompts (bibliothèque, réservée aux connectés) ----------
@app.get("/api/prompts")
@connexion_requise
def lister_prompts():
    recherche = request.args.get("q", "").strip()
    categorie = request.args.get("categorie", "").strip()
    tag = request.args.get("tag", "").strip().lower()
    mes_prompts = request.args.get("mes_prompts") == "1"
    favoris_seulement = request.args.get("favoris") == "1"

    requete = REQUETE_PROMPT_DE_BASE + "WHERE 1 = 1"
    parametres = []

    if recherche:
        requete += " AND (prompts.titre LIKE ? OR prompts.contenu LIKE ?)"
        parametres.extend([f"%{recherche}%", f"%{recherche}%"])
    if categorie:
        requete += " AND prompts.categorie = ?"
        parametres.append(categorie)
    if tag:
        requete += (
            " AND prompts.id IN ("
            "SELECT prompts_tags.prompt_id FROM prompts_tags "
            "JOIN tags ON tags.id = prompts_tags.tag_id WHERE tags.nom = ?)"
        )
        parametres.append(tag)
    if mes_prompts:
        requete += " AND prompts.auteur_id = ?"
        parametres.append(session["utilisateur_id"])
    if favoris_seulement:
        requete += " AND prompts.id IN (SELECT prompt_id FROM favoris WHERE utilisateur_id = ?)"
        parametres.append(session["utilisateur_id"])

    requete += " ORDER BY prompts.id DESC"

    db = get_db()
    lignes = db.execute(requete, parametres).fetchall()
    est_admin = bool(session.get("est_admin"))
    return jsonify(
        [prompt_en_dict(ligne, db, session["utilisateur_id"], est_admin) for ligne in lignes]
    )


@app.get("/api/prompts/apercu")
def apercu_prompts():
    """Un aperçu public de la bibliothèque pour la page d'accueil (pas besoin d'être
    connecté) : quelques prompts au hasard, sans détail de favoris/notes/commentaires
    (ça, c'est réservé à la bibliothèque complète, voir lister_prompts ci-dessus)."""
    lignes = get_db().execute(
        "SELECT prompts.titre, prompts.contenu, prompts.categorie, "
        "COALESCE(utilisateurs.nom_utilisateur, 'PromptHub') AS auteur "
        "FROM prompts LEFT JOIN utilisateurs ON utilisateurs.id = prompts.auteur_id "
        "ORDER BY RANDOM() LIMIT 9"
    ).fetchall()
    return jsonify([dict(ligne) for ligne in lignes])


@app.get("/api/tags")
@connexion_requise
def lister_tags():
    lignes = get_db().execute("SELECT nom FROM tags ORDER BY nom").fetchall()
    return jsonify([ligne["nom"] for ligne in lignes])


def valider_champs_prompt(donnees):
    """Valide titre/contenu/catégorie communs à la création et à la modification.
    Renvoie (titre, contenu, categorie, tags, erreur). erreur est None si tout va bien."""
    titre = nettoyer(donnees.get("titre"))
    contenu = nettoyer(donnees.get("contenu"))
    categorie = nettoyer(donnees.get("categorie"))
    tags = nettoyer_tags(donnees.get("tags"))

    if not 3 <= len(titre) <= 60:
        return None, None, None, None, "Le titre doit faire entre 3 et 60 caractères."
    if not 10 <= len(contenu) <= 500:
        return None, None, None, None, "Le prompt doit faire entre 10 et 500 caractères."
    if categorie not in CATEGORIES:
        return None, None, None, None, "Catégorie inconnue."
    return titre, contenu, categorie, tags, None


@app.post("/api/prompts")
@connexion_requise
def creer_prompt():
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    titre, contenu, categorie, tags, erreur = valider_champs_prompt(donnees)
    if erreur:
        return jsonify({"erreur": erreur}), 400

    db = get_db()
    try:
        curseur = db.execute(
            "INSERT INTO prompts (titre, contenu, categorie, auteur_id) VALUES (?, ?, ?, ?)",
            (titre, contenu, categorie, session["utilisateur_id"]),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"erreur": "Un prompt avec ce titre existe déjà."}), 409

    enregistrer_tags(curseur.lastrowid, tags, db)

    ligne = db.execute(REQUETE_PROMPT_DE_BASE + "WHERE prompts.id = ?", (curseur.lastrowid,)).fetchone()
    est_admin = bool(session.get("est_admin"))
    return jsonify(prompt_en_dict(ligne, db, session["utilisateur_id"], est_admin)), 201


@app.put("/api/prompts/<int:prompt_id>")
@connexion_requise
def modifier_prompt(prompt_id):
    db = get_db()
    existant = db.execute("SELECT auteur_id FROM prompts WHERE id = ?", (prompt_id,)).fetchone()
    if existant is None:
        return jsonify({"erreur": "Prompt introuvable."}), 404
    if existant["auteur_id"] != session["utilisateur_id"] and not session.get("est_admin"):
        return jsonify({"erreur": "Tu ne peux modifier que tes propres prompts."}), 403

    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    titre, contenu, categorie, tags, erreur = valider_champs_prompt(donnees)
    if erreur:
        return jsonify({"erreur": erreur}), 400

    try:
        db.execute(
            "UPDATE prompts SET titre = ?, contenu = ?, categorie = ? WHERE id = ?",
            (titre, contenu, categorie, prompt_id),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"erreur": "Un prompt avec ce titre existe déjà."}), 409

    enregistrer_tags(prompt_id, tags, db)

    ligne = db.execute(REQUETE_PROMPT_DE_BASE + "WHERE prompts.id = ?", (prompt_id,)).fetchone()
    est_admin = bool(session.get("est_admin"))
    return jsonify(prompt_en_dict(ligne, db, session["utilisateur_id"], est_admin))


@app.delete("/api/prompts/<int:prompt_id>")
@connexion_requise
def supprimer_prompt(prompt_id):
    db = get_db()
    existant = db.execute("SELECT auteur_id FROM prompts WHERE id = ?", (prompt_id,)).fetchone()
    if existant is None:
        return jsonify({"erreur": "Prompt introuvable."}), 404
    if existant["auteur_id"] != session["utilisateur_id"] and not session.get("est_admin"):
        return jsonify({"erreur": "Tu ne peux supprimer que tes propres prompts."}), 403

    # Les commentaires du prompt disparaissent avec lui : on retire d'abord leurs
    # votes (ils référencent commentaires), sinon ils resteraient orphelins.
    db.execute(
        "DELETE FROM votes_commentaires WHERE commentaire_id IN "
        "(SELECT id FROM commentaires WHERE prompt_id = ?)",
        (prompt_id,),
    )
    db.execute("DELETE FROM commentaires WHERE prompt_id = ?", (prompt_id,))
    db.execute("DELETE FROM favoris WHERE prompt_id = ?", (prompt_id,))
    db.execute("DELETE FROM notes WHERE prompt_id = ?", (prompt_id,))
    db.execute("DELETE FROM prompts_tags WHERE prompt_id = ?", (prompt_id,))
    db.execute("DELETE FROM prompts WHERE id = ?", (prompt_id,))
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/prompts/<int:prompt_id>/favori")
@connexion_requise
def basculer_favori(prompt_id):
    db = get_db()
    if db.execute("SELECT 1 FROM prompts WHERE id = ?", (prompt_id,)).fetchone() is None:
        return jsonify({"erreur": "Prompt introuvable."}), 404

    existe = db.execute(
        "SELECT 1 FROM favoris WHERE utilisateur_id = ? AND prompt_id = ?",
        (session["utilisateur_id"], prompt_id),
    ).fetchone()

    if existe is None:
        db.execute(
            "INSERT INTO favoris (utilisateur_id, prompt_id) VALUES (?, ?)",
            (session["utilisateur_id"], prompt_id),
        )
        est_favori = True
    else:
        db.execute(
            "DELETE FROM favoris WHERE utilisateur_id = ? AND prompt_id = ?",
            (session["utilisateur_id"], prompt_id),
        )
        est_favori = False
    db.commit()

    nombre = db.execute(
        "SELECT COUNT(*) AS n FROM favoris WHERE prompt_id = ?", (prompt_id,)
    ).fetchone()["n"]
    return jsonify({"est_favori": est_favori, "nombre_favoris": nombre})


@app.post("/api/prompts/<int:prompt_id>/note")
@connexion_requise
def noter_prompt(prompt_id):
    db = get_db()
    if db.execute("SELECT 1 FROM prompts WHERE id = ?", (prompt_id,)).fetchone() is None:
        return jsonify({"erreur": "Prompt introuvable."}), 404

    donnees = request.get_json(silent=True)
    etoiles = donnees.get("etoiles") if isinstance(donnees, dict) else None
    if not isinstance(etoiles, int) or isinstance(etoiles, bool) or not 1 <= etoiles <= 5:
        return jsonify({"erreur": "La note doit être un nombre entier de 1 à 5."}), 400

    db.execute(
        "INSERT INTO notes (utilisateur_id, prompt_id, etoiles) VALUES (?, ?, ?) "
        "ON CONFLICT(utilisateur_id, prompt_id) DO UPDATE SET etoiles = excluded.etoiles",
        (session["utilisateur_id"], prompt_id, etoiles),
    )
    db.commit()

    resultat = db.execute(
        "SELECT COUNT(*) AS nombre, AVG(etoiles) AS moyenne FROM notes WHERE prompt_id = ?",
        (prompt_id,),
    ).fetchone()
    return jsonify(
        {
            "ma_note": etoiles,
            "nombre_notes": resultat["nombre"],
            "moyenne_etoiles": round(resultat["moyenne"], 1),
        }
    )


# ---------- API : commentaires ----------
@app.get("/api/prompts/<int:prompt_id>/commentaires")
@connexion_requise
def lister_commentaires(prompt_id):
    db = get_db()
    lignes = db.execute(
        "SELECT commentaires.id, commentaires.contenu, commentaires.cree_le, "
        "commentaires.utilisateur_id AS auteur_id, "
        "COALESCE(utilisateurs.nom_utilisateur, 'PromptHub') AS auteur "
        "FROM commentaires LEFT JOIN utilisateurs ON utilisateurs.id = commentaires.utilisateur_id "
        "WHERE commentaires.prompt_id = ? ORDER BY commentaires.id ASC",
        (prompt_id,),
    ).fetchall()
    est_admin = bool(session.get("est_admin"))
    return jsonify(
        [commentaire_en_dict(ligne, session["utilisateur_id"], est_admin, db) for ligne in lignes]
    )


@app.post("/api/prompts/<int:prompt_id>/commentaires")
@connexion_requise
def ajouter_commentaire(prompt_id):
    db = get_db()
    if db.execute("SELECT 1 FROM prompts WHERE id = ?", (prompt_id,)).fetchone() is None:
        return jsonify({"erreur": "Prompt introuvable."}), 404

    donnees = request.get_json(silent=True)
    contenu = nettoyer(donnees.get("contenu")) if isinstance(donnees, dict) else ""
    if not 1 <= len(contenu) <= 500:
        return jsonify({"erreur": "Le commentaire doit faire entre 1 et 500 caractères."}), 400

    curseur = db.execute(
        "INSERT INTO commentaires (prompt_id, utilisateur_id, contenu) VALUES (?, ?, ?)",
        (prompt_id, session["utilisateur_id"], contenu),
    )
    db.commit()

    ligne = db.execute(
        "SELECT commentaires.id, commentaires.contenu, commentaires.cree_le, "
        "commentaires.utilisateur_id AS auteur_id, "
        "COALESCE(utilisateurs.nom_utilisateur, 'PromptHub') AS auteur "
        "FROM commentaires LEFT JOIN utilisateurs ON utilisateurs.id = commentaires.utilisateur_id "
        "WHERE commentaires.id = ?",
        (curseur.lastrowid,),
    ).fetchone()
    est_admin = bool(session.get("est_admin"))
    return jsonify(commentaire_en_dict(ligne, session["utilisateur_id"], est_admin, db)), 201


@app.delete("/api/commentaires/<int:commentaire_id>")
@connexion_requise
def supprimer_commentaire(commentaire_id):
    db = get_db()
    ligne = db.execute(
        "SELECT utilisateur_id FROM commentaires WHERE id = ?", (commentaire_id,)
    ).fetchone()
    if ligne is None:
        return jsonify({"erreur": "Commentaire introuvable."}), 404
    if ligne["utilisateur_id"] != session["utilisateur_id"] and not session.get("est_admin"):
        return jsonify({"erreur": "Tu ne peux supprimer que tes propres commentaires."}), 403

    db.execute("DELETE FROM votes_commentaires WHERE commentaire_id = ?", (commentaire_id,))
    db.execute("DELETE FROM commentaires WHERE id = ?", (commentaire_id,))
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/commentaires/<int:commentaire_id>/vote")
@connexion_requise
def voter_commentaire(commentaire_id):
    db = get_db()
    if db.execute("SELECT 1 FROM commentaires WHERE id = ?", (commentaire_id,)).fetchone() is None:
        return jsonify({"erreur": "Commentaire introuvable."}), 404

    donnees = request.get_json(silent=True)
    valeur = donnees.get("valeur") if isinstance(donnees, dict) else None
    if valeur not in (1, -1):
        return jsonify({"erreur": "Valeur de vote invalide."}), 400

    existant = db.execute(
        "SELECT valeur FROM votes_commentaires WHERE commentaire_id = ? AND utilisateur_id = ?",
        (commentaire_id, session["utilisateur_id"]),
    ).fetchone()

    if existant is None:
        db.execute(
            "INSERT INTO votes_commentaires (commentaire_id, utilisateur_id, valeur) VALUES (?, ?, ?)",
            (commentaire_id, session["utilisateur_id"], valeur),
        )
        mon_vote = valeur
    elif existant["valeur"] == valeur:
        db.execute(
            "DELETE FROM votes_commentaires WHERE commentaire_id = ? AND utilisateur_id = ?",
            (commentaire_id, session["utilisateur_id"]),
        )
        mon_vote = 0
    else:
        db.execute(
            "UPDATE votes_commentaires SET valeur = ? WHERE commentaire_id = ? AND utilisateur_id = ?",
            (valeur, commentaire_id, session["utilisateur_id"]),
        )
        mon_vote = valeur
    db.commit()

    votes = db.execute(
        "SELECT COALESCE(SUM(CASE WHEN valeur = 1 THEN 1 ELSE 0 END), 0) AS pour, "
        "COALESCE(SUM(CASE WHEN valeur = -1 THEN 1 ELSE 0 END), 0) AS contre "
        "FROM votes_commentaires WHERE commentaire_id = ?",
        (commentaire_id,),
    ).fetchone()
    return jsonify({"pour": votes["pour"], "contre": votes["contre"], "mon_vote": mon_vote})


# ---------- API : comptes ----------
@app.post("/api/inscription")
def inscription():
    """Crée le compte (pseudo généré automatiquement, voir pseudo_depuis_identite),
    puis envoie le code de vérification de l'e-mail. L'inscription n'est "complète"
    qu'une fois ce code confirmé (voir verifier_email ci-dessous) : tant que ce n'est pas
    fait, email_verifie reste à 0 (valeur par défaut, voir schema.sql) et la personne
    n'est PAS connectée (voir attendre_confirmation) : elle ne peut que saisir son code.

    Si l'e-mail n'a pas pu partir, le compte est créé quand même : la réponse indique
    "email_envoye": False, et la page propose de renvoyer le code. Une inscription restée
    à moitié peut aussi être reprise en renvoyant le même e-mail ET le même mot de passe.
    """
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    nom = nettoyer(donnees.get("nom"))
    prenom = nettoyer(donnees.get("prenom"))
    email = nettoyer(donnees.get("email")).lower()
    mot_de_passe = texte_ou_vide(donnees.get("mot_de_passe"))

    if not nom_propre_valide(nom):
        return jsonify({"erreur": "Le nom doit faire 2 à 50 caractères, avec uniquement des lettres, espaces, tirets et apostrophes."}), 400
    if not nom_propre_valide(prenom):
        return jsonify({"erreur": "Le prénom doit faire 2 à 50 caractères, avec uniquement des lettres, espaces, tirets et apostrophes."}), 400
    if not email_valide(email):
        return jsonify({"erreur": "Adresse e-mail invalide."}), 400
    if not mot_de_passe_valide(mot_de_passe):
        return jsonify(
            {"erreur": "Le mot de passe doit faire au moins 8 caractères, avec une majuscule, un chiffre et un symbole."}
        ), 400

    if not essai_permis("inscription-ip:" + adresse_ip(), LIMITE_INSCRIPTION_IP):
        return jsonify({"erreur": MESSAGE_TROP_D_ESSAIS}), 429
    
    # Une adresse bannie ne peut plus créer de compte (voir sanctions.py).
    if inscription_interdite(email=email):
        return jsonify({"erreur": "Cette adresse e-mail ne peut pas être utilisée pour créer un compte."}), 403

    db = get_db()
    existant = db.execute(
        "SELECT id, nom_utilisateur, prenom, mot_de_passe_hash, email_verifie "
        "FROM utilisateurs WHERE email = ?",
        (email,),
    ).fetchone()

    if existant is not None:
        # Inscription jamais terminée (e-mail non confirmé) : on la reprend si le mot de
        # passe est le même, au lieu de bloquer la personne. Sinon, ce compte est à quelqu'un.
        reprise = (
            existant["mot_de_passe_hash"] is not None
            and not existant["email_verifie"]
            and check_password_hash(existant["mot_de_passe_hash"], mot_de_passe)
        )
        if not reprise:
            return jsonify({"erreur": MESSAGE_EMAIL_DEJA_PRIS}), 409

        attendre_confirmation(existant["id"])
        if code_envoye_recemment(existant["id"], db) or trop_de_codes_envoyes(existant["id"], db):
            envoye = True  # un code tout frais est déjà parti (ou la limite par heure est atteinte)
        else:
            envoye = creer_et_envoyer_code(existant["id"], email, existant["prenom"] or email, db)
        return jsonify(
            {
                "nom_utilisateur": existant["nom_utilisateur"],
                "email_verifie": False,
                "email_envoye": envoye,
                "reprise": True,
            }
        )

    pseudo = pseudo_depuis_identite(nom, prenom, db)
    try:
        curseur = db.execute(
            "INSERT INTO utilisateurs (nom_utilisateur, nom, prenom, email, mot_de_passe_hash) "
            "VALUES (?, ?, ?, ?, ?)",
            (pseudo, nom, prenom, email, generate_password_hash(mot_de_passe)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"erreur": "Un compte existe déjà avec cet e-mail."}), 409

    attendre_confirmation(curseur.lastrowid)

    envoye = creer_et_envoyer_code(curseur.lastrowid, email, prenom, db)

    return jsonify({"nom_utilisateur": pseudo, "email_verifie": False, "email_envoye": envoye}), 201


@app.post("/api/verifier-email")
def verifier_email():
    """Confirme l'e-mail avec le code reçu, puis connecte le membre (c'est seulement ici que
    la session de connexion s'ouvre pour une inscription par e-mail). 5 codes faux de suite :
    le code en cours est annulé, il faut en redemander un (voir LIMITE_CODE_VERIFICATION)."""
    identifiant = compte_a_confirmer()
    if identifiant is None:
        return jsonify({"erreur": "Connecte-toi pour continuer."}), 401

    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    cle = f"code:{identifiant}"
    if limite_atteinte(cle, LIMITE_CODE_VERIFICATION):
        return jsonify({"erreur": "Trop de codes faux : demande un nouveau code avec « Renvoyer le code »."}), 429

    code = nettoyer(donnees.get("code"))
    db = get_db()
    ligne = trouver_verification_valide(identifiant, code, db)
    if ligne is None:
        compter_essai(cle, LIMITE_CODE_VERIFICATION)
        if limite_atteinte(cle, LIMITE_CODE_VERIFICATION):
            db.execute(
                "UPDATE verifications_email SET utilise = 1 WHERE utilisateur_id = ? AND utilise = 0",
                (identifiant,),
            )
            db.commit()
            return jsonify({"erreur": "Trop de codes faux : ce code est annulé. Clique sur « Renvoyer le code »."}), 429
        return jsonify({"erreur": "Code invalide ou expiré."}), 400

    db.execute("UPDATE utilisateurs SET email_verifie = 1 WHERE id = ?", (identifiant,))
    db.execute("UPDATE verifications_email SET utilise = 1 WHERE id = ?", (ligne["id"],))
    db.commit()
    oublier_essais(cle)

    compte = db.execute("SELECT id, nom_utilisateur, email FROM utilisateurs WHERE id = ?", (identifiant,)).fetchone()
    ouvrir_session(compte["id"], compte["nom_utilisateur"], compte["email"], db)

    return jsonify({"ok": True})


@app.post("/api/renvoyer-code-verification")
def renvoyer_code_verification():
    identifiant = compte_a_confirmer()
    if identifiant is None:
        return jsonify({"erreur": "Connecte-toi pour continuer."}), 401

    db = get_db()
    ligne = db.execute(
        "SELECT email, prenom, email_verifie FROM utilisateurs WHERE id = ?", (identifiant,)
    ).fetchone()
    if ligne is None or not ligne["email"]:
        return jsonify({"erreur": "Aucun e-mail associé à ce compte."}), 400
    if ligne["email_verifie"]:
        return jsonify({"erreur": "Ton adresse e-mail est déjà confirmée."}), 400
    if code_envoye_recemment(identifiant, db):
        return jsonify({"erreur": "Un code vient d'être envoyé : attends quelques secondes avant d'en demander un nouveau."}), 429
    if trop_de_codes_envoyes(identifiant, db):
        return jsonify({"erreur": "Tu as déjà demandé beaucoup de codes : réessaie dans une heure."}), 429

    if not creer_et_envoyer_code(identifiant, ligne["email"], ligne["prenom"] or ligne["email"], db):
        return jsonify({"erreur": MESSAGE_ENVOI_IMPOSSIBLE}), 503
    return jsonify({"message": "Un nouveau code vient d'être envoyé."})


@app.post("/api/connexion")
def connexion():
    """Le pseudo ET l'e-mail peuvent servir à se connecter (voir le champ "identifiant",
    affiché comme "Pseudo ou e-mail" dans connexion.html). Trop d'échecs de suite sur un même
    compte (ou depuis une même adresse IP) : la connexion est refusée un moment."""
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    identifiant = nettoyer(donnees.get("identifiant"))
    mot_de_passe = texte_ou_vide(donnees.get("mot_de_passe"))

    cle_compte = "connexion:" + identifiant.lower()[:100]
    cle_ip = "connexion-ip:" + adresse_ip()
    if limite_atteinte(cle_compte, LIMITE_CONNEXION_COMPTE) or limite_atteinte(cle_ip, LIMITE_CONNEXION_IP):
        return jsonify({"erreur": MESSAGE_TROP_D_ESSAIS}), 429

    db = get_db()
    ligne = db.execute(
        "SELECT id, nom_utilisateur, prenom, mot_de_passe_hash, email, email_verifie, suggerer_mdp "
        "FROM utilisateurs WHERE nom_utilisateur = ? OR email = ?",
        (identifiant, identifiant.lower()),
    ).fetchone()

    # ligne["mot_de_passe_hash"] est vide pour un compte créé uniquement via un
    # réseau social (voir retour_connexion_sociale) : pas de mot de passe à vérifier.
    if (
        ligne is None
        or ligne["mot_de_passe_hash"] is None
        or not check_password_hash(ligne["mot_de_passe_hash"], mot_de_passe)
    ):
        compter_essai(cle_compte, LIMITE_CONNEXION_COMPTE)
        compter_essai(cle_ip, LIMITE_CONNEXION_IP)
        return jsonify({"erreur": "Pseudo, e-mail ou mot de passe incorrect."}), 401
    oublier_essais(cle_compte)

    if ligne["email"] and not ligne["email_verifie"]:
        # Inscription jamais terminée : la personne n'est PAS connectée tant que l'e-mail n'est pas
        # confirmé. On envoie un code tout frais (sauf s'il vient de partir), et la page de
        # connexion ouvre la fenêtre de confirmation de l'e-mail.
        attendre_confirmation(ligne["id"])
        if code_envoye_recemment(ligne["id"], db) or trop_de_codes_envoyes(ligne["id"], db):
            envoye = True
        else:
            envoye = creer_et_envoyer_code(ligne["id"], ligne["email"], ligne["prenom"] or ligne["email"], db)
        return jsonify(
            {
                "nom_utilisateur": ligne["nom_utilisateur"],
                "est_admin": False,
                "email_verifie": False,
                "email": ligne["email"],
                "email_envoye": envoye,
            }
        )

    ouvrir_session(ligne["id"], ligne["nom_utilisateur"], ligne["email"], db)
    if ligne["suggerer_mdp"]:
        # Cette personne s'est récemment connectée avec un code de réinitialisation sans changer de
        # mot de passe : on le lui suggère à nouveau (voir connexion_par_code).
        session["proposer_mdp"] = "rappel"
    return jsonify({"nom_utilisateur": ligne["nom_utilisateur"], "est_admin": session["est_admin"], "email_verifie": True})


@app.post("/api/mot-de-passe-oublie")
def demander_reinitialisation():
    """Envoie par e-mail un code à 6 chiffres ET un lien de réinitialisation, puis indique à la
    page d'ouvrir la saisie du code (voir page_code_reinitialisation)."""
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    email = nettoyer(donnees.get("email")).lower()

    # Toujours le même message, que l'e-mail corresponde à un compte ou non : sinon,
    # quelqu'un pourrait s'en servir pour deviner quels e-mails sont inscrits.
    reponse = {
        "message": "Si un compte existe avec cet e-mail, un code et un lien de réinitialisation viennent d'être envoyés."
    }
    if not email_valide(email):
        return jsonify(reponse)

    # Trop de demandes pour cet e-mail ou depuis cette adresse IP : rien n'est envoyé, et la
    # réponse reste la même (pour ne rien révéler). Voir lancer_reinitialisation.
    lancer_reinitialisation(email, get_db())

    # La page où taper le code s'ouvre dans tous les cas, même pour une adresse sans compte :
    # sinon, elle ne s'ouvrirait que pour les adresses inscrites.
    session["reinit_email"] = email
    reponse["suite"] = "/reinitialiser-code"
    return jsonify(reponse)


@app.get("/reinitialiser-code")
def page_code_reinitialisation():
    """La page où l'on tape le code à 6 chiffres reçu par e-mail. Elle ne s'ouvre qu'après une
    demande (l'adresse est gardée dans la session, voir demander_reinitialisation)."""
    email = session.get("reinit_email")
    if not email:
        return redirect(url_for("page_connexion"))
    return render_template("reinitialiser_code.html", email_masque=masquer_email(email))


@app.post("/api/reinitialiser-code/renvoyer")
def renvoyer_code_reinitialisation():
    """« Renvoyer le code » : relance la demande pour l'adresse de la session. Un seul envoi toutes
    les 30 secondes, et la limite par heure de lancer_reinitialisation s'applique aussi."""
    email = session.get("reinit_email")
    if not email:
        return jsonify({"erreur": "Cette demande n'est plus valable. Refais une demande de réinitialisation."}), 400

    if essai_permis("oubli-delai:" + email[:120], LIMITE_RENVOI_REINIT):
        lancer_reinitialisation(email, get_db())
    return jsonify({"message": "Si un compte existe avec cette adresse, un nouveau code vient d'être envoyé."})


@app.post("/api/reinitialiser-code")
def connexion_par_code():
    """Deuxième façon de réinitialiser : taper le code à 6 chiffres. Le code ne change pas le mot
    de passe, il CONNECTE (l'e-mail prouve que c'est bien la personne) ; on lui propose ensuite
    de choisir un nouveau mot de passe, ce qu'elle peut reporter (voir les routes /api/mot-de-passe/).

    Un code a 1 000 000 de possibilités : 5 codes faux de suite pour un même e-mail l'annulent
    (le lien reste valable), et une même adresse IP est limitée (voir LIMITE_CODE_REINIT)."""
    email = session.get("reinit_email")
    if not email:
        return jsonify({"erreur": "Cette demande n'est plus valable. Refais une demande de réinitialisation."}), 400

    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    # On accepte « 123 456 » ou « 123-456 » : seuls les espaces et tirets sont ignorés.
    code = texte_ou_vide(donnees.get("code")).replace(" ", "").replace("-", "")
    if not (len(code) == 6 and code.isascii() and code.isdigit()):
        return jsonify({"erreur": "Le code contient 6 chiffres."}), 400

    cle = "code-reinit:" + email[:120]
    cle_ip = "code-reinit-ip:" + adresse_ip()
    if limite_atteinte(cle_ip, LIMITE_CODE_REINIT_IP):
        return jsonify({"erreur": MESSAGE_TROP_D_ESSAIS}), 429
    if limite_atteinte(cle, LIMITE_CODE_REINIT):
        return jsonify({"erreur": "Trop de codes faux : clique sur « Renvoyer le code » pour en recevoir un nouveau."}), 429

    db = get_db()
    compte = db.execute(
        "SELECT id, nom_utilisateur, email FROM utilisateurs "
        "WHERE email = ? AND mot_de_passe_hash IS NOT NULL AND email_verifie = 1",
        (email,),
    ).fetchone()
    ligne = trouver_reset_par_code(compte["id"], code, db) if compte else None

    if ligne is None:
        # Même réponse que le compte existe ou non (voir demander_reinitialisation).
        compter_essai(cle, LIMITE_CODE_REINIT)
        compter_essai(cle_ip, LIMITE_CODE_REINIT_IP)
        if limite_atteinte(cle, LIMITE_CODE_REINIT):
            if compte:
                db.execute(
                    "UPDATE reinitialisations_mot_de_passe SET code_hash = NULL "
                    "WHERE utilisateur_id = ? AND utilise = 0",
                    (compte["id"],),
                )
                db.commit()
            return jsonify({"erreur": "Trop de codes faux : ce code est annulé. Clique sur « Renvoyer le code » pour en recevoir un nouveau."}), 429
        return jsonify({"erreur": "Code incorrect ou expiré."}), 400

    # Code bon : la demande est fermée (le lien de l'e-mail ne marche donc plus), et on retient que
    # cette personne n'a pas encore choisi de nouveau mot de passe (voir suggerer_mdp, schema.sql).
    db.execute(
        "UPDATE reinitialisations_mot_de_passe SET utilise = 1 WHERE utilisateur_id = ? AND utilise = 0",
        (compte["id"],),
    )
    db.execute("UPDATE utilisateurs SET suggerer_mdp = 1 WHERE id = ?", (compte["id"],))
    db.commit()
    oublier_essais(cle)

    ouvrir_session(compte["id"], compte["nom_utilisateur"], compte["email"], db)
    # mdp_libre : tant que cette session reste ouverte, on peut changer de mot de passe sans taper
    # l'ancien (la personne l'a oublié). proposer_mdp : la fenêtre qui le propose à l'arrivée.
    session["mdp_libre"] = True
    session["proposer_mdp"] = "code"
    return jsonify({"nom_utilisateur": compte["nom_utilisateur"], "est_admin": session["est_admin"], "suite": "/"})


@app.get("/reinitialiser/<jeton>")
def page_reinitialisation(jeton):
    valide = trouver_reset_valide(jeton, get_db()) is not None
    return render_template("reinitialiser.html", jeton=jeton, valide=valide)


@app.post("/api/reinitialiser")
def reinitialiser_mot_de_passe():
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    jeton = nettoyer(donnees.get("jeton"))
    mot_de_passe = texte_ou_vide(donnees.get("mot_de_passe"))

    db = get_db()
    ligne = trouver_reset_valide(jeton, db)
    if ligne is None:
        return jsonify({"erreur": "Ce lien n'est plus valable. Refais une demande de réinitialisation."}), 400
    if not mot_de_passe_valide(mot_de_passe):
        return jsonify(
            {"erreur": "Le mot de passe doit faire au moins 8 caractères, avec une majuscule, un chiffre et un symbole."}
        ), 400

    # Le lien n'a été envoyé qu'à l'adresse e-mail du compte : l'utiliser prouve qu'on la possède.
    # L'e-mail est donc confirmé (et quelqu'un qui se serait inscrit avec cette adresse sans en être
    # le propriétaire perd son mot de passe).
    db.execute(
        "UPDATE utilisateurs SET mot_de_passe_hash = ?, email_verifie = 1, suggerer_mdp = 0 WHERE id = ?",
        (generate_password_hash(mot_de_passe), ligne["utilisateur_id"]),
    )
    db.execute("UPDATE reinitialisations_mot_de_passe SET utilise = 1 WHERE id = ?", (ligne["reset_id"],))
    db.commit()

    return jsonify({"nom_utilisateur": ligne["nom_utilisateur"]})


# ---------- Changer son mot de passe (une fois connecté) ----------
# Deux états de session en jeu (jamais écrits en base) :
#   - session["mdp_libre"] : la session a été ouverte avec un code de réinitialisation (voir
#     connexion_par_code). Tant qu'elle dure, on peut changer de mot de passe sans taper l'ancien
#     (la personne l'a oublié). Se déconnecter la fait disparaître.
#   - session["proposer_mdp"] : "code" (juste après le code) ou "rappel" (à la connexion suivante,
#     si la personne n'a rien changé) : la page affiche alors la fenêtre qui propose de changer
#     de mot de passe (voir fenetre-mot-de-passe.js). Elle peut être ignorée.
@app.post("/api/mot-de-passe/changer")
def changer_son_mot_de_passe():
    """Change le mot de passe du membre connecté. Il faut l'ancien, sauf après une connexion par
    code (voir session["mdp_libre"]) : trop d'anciens mots de passe faux de suite bloquent un moment."""
    if "utilisateur_id" not in session:
        return jsonify({"erreur": "Connecte-toi pour continuer."}), 401

    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    ancien = texte_ou_vide(donnees.get("ancien"))
    nouveau = texte_ou_vide(donnees.get("nouveau"))

    db = get_db()
    ligne = db.execute(
        "SELECT id, mot_de_passe_hash FROM utilisateurs WHERE id = ?", (session["utilisateur_id"],)
    ).fetchone()
    if ligne is None:
        session.clear()
        return jsonify({"erreur": "Connecte-toi pour continuer."}), 401
    if ligne["mot_de_passe_hash"] is None:
        return jsonify({"erreur": "Ton compte se connecte avec un réseau social : il n'a pas de mot de passe PromptHub."}), 400

    if not session.get("mdp_libre"):
        cle = f"mdp-actuel:{ligne['id']}"
        if limite_atteinte(cle, LIMITE_CONNEXION_COMPTE):
            return jsonify({"erreur": MESSAGE_TROP_D_ESSAIS}), 429
        if not check_password_hash(ligne["mot_de_passe_hash"], ancien):
            compter_essai(cle, LIMITE_CONNEXION_COMPTE)
            return jsonify({"erreur": "Le mot de passe actuel est incorrect."}), 400
        oublier_essais(cle)

    if not mot_de_passe_valide(nouveau):
        return jsonify(
            {"erreur": "Le mot de passe doit faire au moins 8 caractères, avec une majuscule, un chiffre et un symbole."}
        ), 400
    if check_password_hash(ligne["mot_de_passe_hash"], nouveau):
        return jsonify({"erreur": "Choisis un mot de passe différent de l'actuel."}), 400

    db.execute(
        "UPDATE utilisateurs SET mot_de_passe_hash = ?, suggerer_mdp = 0 WHERE id = ?",
        (generate_password_hash(nouveau), ligne["id"]),
    )
    # Les liens et codes de réinitialisation encore ouverts ne servent plus à rien.
    db.execute(
        "UPDATE reinitialisations_mot_de_passe SET utilise = 1 WHERE utilisateur_id = ? AND utilise = 0",
        (ligne["id"],),
    )
    db.commit()
    session.pop("mdp_libre", None)
    session.pop("proposer_mdp", None)
    return jsonify({"ok": True})


@app.post("/api/mot-de-passe/plus-tard")
def reporter_changement_mot_de_passe():
    """« Plus tard » dans la fenêtre qui propose de changer de mot de passe : la fenêtre ne
    s'ouvre plus sur les pages suivantes. Après un code, la suggestion revient une fois à la
    connexion suivante ; après ce rappel-là, c'est terminé."""
    if "utilisateur_id" not in session:
        return jsonify({"erreur": "Connecte-toi pour continuer."}), 401

    if session.get("proposer_mdp") == "rappel":
        db = get_db()
        db.execute("UPDATE utilisateurs SET suggerer_mdp = 0 WHERE id = ?", (session["utilisateur_id"],))
        db.commit()
    session.pop("proposer_mdp", None)
    return jsonify({"ok": True})


@app.post("/api/deconnexion")
def deconnexion():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/session")
def info_session():
    if "utilisateur_id" in session:
        return jsonify(
            {
                "id": session["utilisateur_id"],
                "nom_utilisateur": session["nom_utilisateur"],
                "est_admin": bool(session.get("est_admin")),
                "proposer_mot_de_passe": session.get("proposer_mdp"),
                "ancien_requis": not session.get("mdp_libre"),
                # Un avertissement pas encore lu : entete.js ouvre la fenêtre « J'ai compris ».
                "avertissement": avertissement_en_attente(session["utilisateur_id"]),
                # Les fonctionnalités retirées au membre (publier, videos, generateur, idees, copier) :
                # entete.js s'en sert pour bloquer le bouton « Copier » avec une explication.
                "restrictions": restrictions_actives(session["utilisateur_id"]),
            }
        )
    return jsonify({"id": None, "nom_utilisateur": None, "est_admin": False})


@app.get("/api/stats")
def statistiques():
    db = get_db()
    totaux = db.execute(
        "SELECT COUNT(*) AS total, (SELECT COUNT(*) FROM favoris) AS likes FROM prompts"
    ).fetchone()
    lignes = db.execute(
        "SELECT categorie, COUNT(*) AS nombre FROM prompts "
        "GROUP BY categorie ORDER BY nombre DESC, categorie"
    ).fetchall()

    return jsonify(
        {
            "total_prompts": totaux["total"],
            "total_likes": totaux["likes"],
            "par_categorie": [
                {"categorie": ligne["categorie"], "nombre": ligne["nombre"]} for ligne in lignes
            ],
        }
    )


# ---------- Idées de prompts (serveur Java) ----------
def demander_une_idee(categorie):
    """Demande une idée au serveur Java (IdeeServeur.java), dans la catégorie voulue ("" = au
    hasard). Renvoie {"idee", "mots_cles", "categorie"}, ou None si le serveur est arrêté, trop
    lent, ou s'il répond autre chose que ce qu'on attend.

    C'est la seule fonction qui sait d'où viennent les idées : pour les prendre ailleurs
    (une liste en Python, par exemple), il suffit de changer son contenu."""
    adresse = URL_SERVEUR_IDEES + ("?" + urlencode({"categorie": categorie}) if categorie else "")
    try:
        # ProxyHandler({}) : on parle à ton propre ordinateur, jamais à travers un proxy.
        with build_opener(ProxyHandler({})).open(adresse, timeout=DELAI_SERVEUR_IDEES) as reponse:
            donnees = json.loads(reponse.read(10000).decode("utf-8"))
    except (OSError, HTTPException, ValueError):
        return None

    # On ne fait pas confiance aveuglément à ce qui arrive : tout doit avoir la bonne forme.
    if not isinstance(donnees, dict):
        return None
    idee = donnees.get("idee")
    mots_cles = donnees.get("mots_cles")
    categorie_recue = donnees.get("categorie")
    if not all(isinstance(valeur, str) for valeur in (idee, mots_cles, categorie_recue)):
        return None
    if not idee.strip() or not mots_cles.strip() or len(mots_cles) > LONGUEUR_MAX_MOTS_CLES:
        return None
    if len(idee) > 300 or categorie_recue not in CATEGORIES or (categorie and categorie_recue != categorie):
        return None
    return {"idee": idee, "mots_cles": mots_cles, "categorie": categorie_recue}


@app.get("/api/idee")
def une_idee():
    # Public (l'accueil l'utilise pour les visiteurs) : seulement limité par adresse IP.
    if not essai_permis(("idee", adresse_ip()), LIMITE_IDEE_IP):
        return jsonify({"erreur": MESSAGE_TROP_D_ESSAIS}), 429
    categorie = request.args.get("categorie", "").strip()
    if categorie and categorie not in CATEGORIES:
        return jsonify({"erreur": "Catégorie inconnue."}), 400
    idee = demander_une_idee(categorie)
    if idee is None:
        return jsonify({"erreur": MESSAGE_SERVEUR_IDEES_ARRETE}), 503
    return jsonify(idee)


# ---------- Démarrage ----------
# La messagerie (conversations, WebSocket...) vit dans messagerie.py.
installer_messagerie(app)
initialiser_db()
# L'espace personnel (profil, notifications, menu latéral) vit dans espace.py.
enregistrer_espace(app)
# Le générateur de prompts (page /generateur) vit dans generateur.py.
enregistrer_generateur(app)
# La tour de contrôle (page /admin, journal d'activité) vit dans admin.py.
enregistrer_admin(app, EMAILS_ADMIN, URL_SERVEUR_IDEES)
# Les sanctions (avertir, suspendre, bannir...) vivent dans sanctions.py.
enregistrer_sanctions(app, envoyer_email_sanction)
# Les règles de la communauté (pages /regles, brouillon) vivent dans regles.py.
enregistrer_regles(app)
# Le tableau de bord du membre (avertissements, restrictions, appel) vit dans tableau_bord.py.
enregistrer_tableau_bord(app)
# Les signalements et la modération des groupes (file de la tour de contrôle) vivent dans signalements.py.
enregistrer_signalements(app)
# L'Espace Assistance (Vos signalements) et la page « À propos » vivent dans assistance.py.
enregistrer_assistance(app)
# « Vos données » et la fermeture d'un compte en deux temps (30 jours) vivent dans donnees_membre.py.
enregistrer_donnees(app)

if __name__ == "__main__":
    app.run(debug=True, port=5050)
    