"""PromptHub : l'Espace Assistance et la page « À propos ».

Le parcours reprend celui de l'application Facebook Lite (Menu > Aide et assistance) :

    /assistance                          Espace Assistance : « Signalements » (Vos signalements, Vos alertes)
                                         et « Autre » (Signaler un problème, aide, règles, À propos)
    /assistance/signalements             Vos signalements : tous ceux que tu as envoyés, du plus récent au plus ancien
    /assistance/signalements/<n>         Le détail d'un signalement : date et heure, motif, ce que tu as écrit
    /a-propos                            À propos : version, Bibliothèques Open Source, confidentialité, conditions
    /a-propos/open-source                Les bibliothèques libres sur lesquelles PromptHub repose

Une règle d'or : la personne qui signale ne connaît jamais la décision de l'équipe. Elle voit « En cours
d'examen » puis « Pris en compte », que l'équipe ait pris une mesure ou jugé que le contenu respectait
les règles : c'est à l'équipe de juger, et un contenu qui ne l'enfreint pas n'est pas sanctionné.
Cette page ne lit donc jamais la colonne « décision » de la table signalements.

La notification « Merci pour ton signalement » (voir espace.py et notifications.js) mène à la page
de détail d'un signalement.
"""

from importlib import metadata

from flask import Blueprint, abort, render_template

import admin as tour
import regles as lois
import sanctions as san
import signalements as sig
from espace import membre_connecte, page_reservee
from tableau_bord import etat_du_profil

assistance = Blueprint("assistance", __name__)

# Le numéro affiché sur la page « À propos ». À changer ici quand tu veux annoncer une nouvelle version.
VERSION = "1.0"

LISTE_MAX = 100

# Les bibliothèques libres de PromptHub : (nom du paquet Python, nom affiché, licence, à quoi elle sert).
# Les numéros de version viennent de ce qui est installé sur le serveur (voir version_installee).
BIBLIOTHEQUES = [
    ("Flask", "Flask", "BSD 3-Clause", "Le cadre du site : pages, routes et requêtes."),
    ("Werkzeug", "Werkzeug", "BSD 3-Clause", "Le serveur de développement et les outils de Flask."),
    ("Jinja2", "Jinja2", "BSD 3-Clause", "Les modèles de pages HTML."),
    ("MarkupSafe", "MarkupSafe", "BSD 3-Clause", "La protection du texte affiché dans les pages."),
    ("itsdangerous", "ItsDangerous", "BSD 3-Clause", "La signature des sessions et des jetons."),
    ("click", "Click", "BSD 3-Clause", "Les commandes du terminal de Flask."),
    ("blinker", "Blinker", "MIT", "Les signaux internes de Flask."),
    ("Authlib", "Authlib", "BSD 3-Clause", "La connexion avec Google, GitHub, Facebook et LinkedIn."),
    ("requests", "Requests", "Apache 2.0", "Les appels vers d'autres services (e-mails, réseaux sociaux)."),
    ("flask-sock", "Flask-Sock", "MIT", "La messagerie et la tour de contrôle en direct (WebSocket)."),
    ("simple-websocket", "Simple-WebSocket", "MIT", "Le moteur WebSocket de Flask-Sock."),
]
AUTRES_OUTILS = [
    ("SQLite", "Domaine public", "La base de données du site (le fichier prompthub.db)."),
    ("OpenJDK (Java)", "GPL 2 avec exception Classpath", "Le petit serveur d'idées facultatif (IdeeServeur.java)."),
]


def version_installee(paquet):
    """Le numéro de version installé, ou une chaîne vide si le paquet est introuvable."""
    try:
        return metadata.version(paquet)
    except metadata.PackageNotFoundError:
        return ""


# ============================================================
# 1. Ce que les signalements montrent au membre
# ============================================================
def description_de_la_cible(ligne):
    """Ce qui a été signalé, en une ligne, sans jamais recopier un message privé."""
    objet = ligne["objet"]
    if objet == "prompt":
        return "Prompt « " + (ligne["resume"] or "") + " »"
    if objet == "video":
        return "Vidéo « " + (ligne["resume"] or "") + " »"
    if objet == "commentaire":
        return "Un commentaire de " + (ligne["cible_nom"] or "un membre")
    if objet == "profil":
        return "Profil de " + (ligne["cible_nom"] or "un membre")
    if objet == "message":
        return "Un message de " + (ligne["cible_nom"] or "un membre") + " dans une conversation"
    if objet == "conversation":
        return "Conversation privée avec " + (ligne["cible_nom"] or "un membre")
    if objet == "groupe":
        return ligne["resume"] or "Un groupe de discussion"
    return "Un problème que tu nous as signalé"


def etat_pour_le_signaleur(ligne):
    """Deux états seulement. « Pris en compte » couvre aussi bien une mesure qu'un signalement sans suite."""
    if ligne["statut"] == "ouvert":
        return {"cle": "en_cours", "texte": "En cours d'examen", "ton": "attention"}
    return {"cle": "pris_en_compte", "texte": "Pris en compte", "ton": "succes"}


def motif_pour_la_page(cle):
    regle = lois.REGLES.get(cle) or {}
    return {
        "cle": cle,
        "titre": regle.get("titre") or san.MOTIFS.get(cle, cle),
        "lien": "/regles/" + cle if cle in lois.REGLES else "/regles",
    }


def signalement_pour_la_page(ligne):
    return {
        "id": ligne["id"],
        "objet": ligne["objet"],
        "objet_libelle": sig.LIBELLES_OBJETS.get(ligne["objet"], ligne["objet"]),
        "cible": description_de_la_cible(ligne),
        "motif": motif_pour_la_page(ligne["motif_cle"]),
        "details": ligne["details"] or "",
        "cree_le": ligne["cree_le"],
        "etat": etat_pour_le_signaleur(ligne),
    }


COLONNES = "id, objet, resume, cible_nom, motif_cle, details, statut, cree_le"


def lire_signalements(membre_id):
    lignes = tour.db().execute(
        f"SELECT {COLONNES} FROM signalements WHERE signaleur_id = ? ORDER BY id DESC LIMIT ?", (membre_id, LISTE_MAX)
    ).fetchall()
    return [signalement_pour_la_page(ligne) for ligne in lignes]


# ============================================================
# 2. Les pages
# ============================================================
def rendre(modele, **valeurs):
    """Comme tableau_bord.page(), mais sans exiger de connexion : « À propos » est public."""
    membre = membre_connecte()
    contexte = {
        "membre": membre,
        "suspendu": membre is not None and lois.est_suspendu(),
        "sans_profil": membre is None,
        "mise_a_jour": lois.DERNIERE_MISE_A_JOUR,
    }
    if membre is not None:
        contexte["pseudo"] = membre["nom_utilisateur"]
    contexte.update(valeurs)
    return render_template(modele, **contexte)


@assistance.get("/assistance")
@page_reservee
def page_assistance():
    membre = membre_connecte()
    mes = lire_signalements(membre["id"])
    en_cours = sum(1 for s in mes if s["etat"]["cle"] == "en_cours")
    problemes = etat_du_profil(membre["id"])["total"]
    return rendre(
        "as_page.html",
        mode="accueil",
        titre_page="Espace Assistance",
        retour_url="/mon-profil",
        retour_texte="Retour au profil",
        nombre_signalements=len(mes),
        en_cours=en_cours,
        problemes=problemes,
    )


@assistance.get("/assistance/signalements")
@page_reservee
def page_signalements():
    membre = membre_connecte()
    return rendre(
        "as_page.html",
        mode="liste",
        titre_page="Vos signalements",
        retour_url="/assistance",
        retour_texte="Retour à l'Espace Assistance",
        signalements=lire_signalements(membre["id"]),
    )


@assistance.get("/assistance/signalements/<int:signalement_id>")
@page_reservee
def page_signalement(signalement_id):
    membre = membre_connecte()
    ligne = tour.db().execute(
        f"SELECT {COLONNES} FROM signalements WHERE id = ? AND signaleur_id = ?", (signalement_id, membre["id"])
    ).fetchone()
    if ligne is None:
        abort(404)
    return rendre(
        "as_page.html",
        mode="detail",
        titre_page="Ton signalement",
        retour_url="/assistance/signalements",
        retour_texte="Retour à Vos signalements",
        s=signalement_pour_la_page(ligne),
    )


@assistance.get("/a-propos")
def page_a_propos():
    return rendre(
        "as_page.html",
        mode="apropos",
        titre_page="À propos",
        retour_url="/assistance" if membre_connecte() else "/",
        retour_texte="Retour",
        version=VERSION,
    )


@assistance.get("/a-propos/open-source")
def page_open_source():
    bibliotheques = [
        {"nom": nom, "version": version_installee(paquet), "licence": licence, "role": role}
        for paquet, nom, licence, role in BIBLIOTHEQUES
    ]
    autres = [{"nom": nom, "licence": licence, "role": role} for nom, licence, role in AUTRES_OUTILS]
    return rendre(
        "as_page.html",
        mode="opensource",
        titre_page="Bibliothèques Open Source",
        retour_url="/a-propos",
        retour_texte="Retour à À propos",
        bibliotheques=bibliotheques,
        autres=autres,
    )


def enregistrer_assistance(application):
    """À appeler une fois dans app.py, après enregistrer_signalements : active l'Espace Assistance."""
    application.register_blueprint(assistance)
    