"""PromptHub : le tableau de bord du membre.

C'est l'endroit où un membre retrouve tout ce qui touche à son compte : l'état de son profil, ses
avertissements, ses restrictions, ses suspensions, ses contenus supprimés, l'historique de tout cela,
ses statistiques, et ce qu'il peut faire (faire appel, lire la règle concernée, demander de l'aide).

Le parcours reprend celui du « Tableau de bord Creator » de Facebook :

    /tableau-de-bord                       Accueil : bannière « Le profil rencontre des problèmes »,
                                           statistiques des 30 derniers jours, dernières interactions
    /tableau-de-bord/statistiques          Les statistiques en détail
    /tableau-de-bord/contenu               Mes prompts, mes vidéos et les contenus supprimés
    /tableau-de-bord/historique            Toutes les décisions (même levées ou terminées)
    /tableau-de-bord/etat                  « Le profil rencontre des problèmes » (ou « en règle »)
    /tableau-de-bord/etat/<catégorie>      La liste d'une catégorie quand il y a plusieurs problèmes
    /tableau-de-bord/fonction/<clé>        Une fonctionnalité du profil (active ou restreinte)
    /tableau-de-bord/sanction/<n>          « Détails » : pourquoi, la règle, ce qu'il faut savoir
    /tableau-de-bord/sanction/<n>/eviter   « Comment éviter de nouvelles restrictions »
    /tableau-de-bord/sanction/<n>/decision « Comment nous avons pris cette décision »
    /tableau-de-bord/sanction/<n>/options  « Voir les options » : faire appel, questions, aide
    /tableau-de-bord/sanction/<n>/appel    Le formulaire « Faire appel »

Les notifications de sanction mènent à la page « Détails » : elle reste consultable après
« J'ai compris » et même quand la sanction est levée ou terminée (mais on ne peut alors plus
demander d'examen). Un membre suspendu peut ouvrir ces pages (voir CHEMINS_SUSPENDU dans sanctions.py).
"""

from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, jsonify, redirect, render_template, request

import admin as tour
import regles as lois
import sanctions as san
from espace import api_reservee, lister_notifications, membre_connecte, page_reservee

tableau = Blueprint("tableau", __name__)

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
AVIS_MAX = 500
AVIS_PAR_JOUR = 5
LIMITE_LISTE = 50

# Ce que chaque fonctionnalité permet, pour la page de la fonctionnalité.
DESCRIPTIONS_FONCTIONS = {
    "publier": "Créer de nouveaux prompts dans la bibliothèque et modifier les tiens.",
    "videos": "Ajouter des vidéos à « Mes vidéos » pour illustrer l'efficacité de tes prompts.",
    "generateur": "Générer un prompt précis à partir de mots-clés.",
    "idees": "Demander une idée de prompt au petit serveur d'idées.",
    "copier": "Copier le texte d'un prompt en un clic pour l'utiliser ailleurs.",
}
ICONES_FONCTIONS = {"publier": "publier", "videos": "video", "generateur": "etincelle", "idees": "idee", "copier": "copier"}

# Les catégories de problèmes de la page « Le profil rencontre des problèmes ».
CATEGORIES = {
    "contenu": {"titre": "Contenu supprimé", "icone": "video"},
    "avertissements": {"titre": "Avertissements", "icone": "alerte"},
    "suspension": {"titre": "Suspension du compte", "icone": "cadenas"},
}


# ============================================================
# 1. Dates et petits outils d'affichage
# ============================================================
def lire_date(texte):
    """« 2026-12-15T08:30:00Z » ou « 2026-12-15 08:30:00 » -> datetime, ou None."""
    for format_date in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(texte, format_date)
        except (TypeError, ValueError):
            continue
    return None


@tableau.app_template_filter("jour_fr")
def jour_fr(texte):
    """« 2026-06-17T08:30:00Z » -> « 17 juin 2026 »."""
    date = lire_date(texte)
    return f"{date.day} {MOIS[date.month - 1]} {date.year}" if date else ""


@tableau.app_template_filter("court_fr")
def court_fr(texte):
    """« 2026-06-17T08:30:00Z » -> « 17 juin »."""
    date = lire_date(texte)
    return f"{date.day} {MOIS[date.month - 1]}" if date else ""


@tableau.app_template_filter("heure_fr")
def heure_fr(texte):
    """« 2026-06-17T08:30:00Z » -> « 17 juin 2026 à 08:30 UTC » (tableau-bord.js remet l'heure locale)."""
    date = lire_date(texte)
    return f"{date.day} {MOIS[date.month - 1]} {date.year} à {date.strftime('%H:%M')} UTC" if date else ""


@tableau.app_template_filter("iso_date")
def iso_date(texte):
    """Une date au format que le navigateur comprend (pour la balise <time>)."""
    date = lire_date(texte)
    return date.strftime("%Y-%m-%dT%H:%M:%SZ") if date else ""


def nombre_de_problemes(nombre):
    return "1 problème" if nombre == 1 else f"{nombre} problèmes"


def objet_du_contenu(sanction):
    """« vidéo » ou « prompt » pour une suppression."""
    return "vidéo" if sanction["objet"] == "video" else "prompt"


def titre_de_la_decision(sanction):
    """Le grand titre de la page « Détails »."""
    type_sanction = sanction["type"]
    if type_sanction == "suppression":
        return "Nous avons supprimé ta vidéo" if sanction["objet"] == "video" else "Nous avons supprimé ton prompt"
    return {
        "avertissement": "Tu as reçu un avertissement",
        "suspension": "Ton compte a été suspendu",
        "restriction": "Nous avons restreint des fonctionnalités de ton compte",
        "bannissement": "Ton compte a été banni",
    }[type_sanction]


def libelle_court(sanction):
    """Le nom de la décision dans une liste (historique, état du profil)."""
    if sanction["type"] == "suppression":
        return "Vidéo supprimée" if sanction["objet"] == "video" else "Prompt supprimé"
    return {"avertissement": "Avertissement", "suspension": "Suspension", "restriction": "Restriction", "bannissement": "Bannissement"}[sanction["type"]]


def icone_de(sanction):
    if sanction["type"] == "suppression":
        return "video" if sanction["objet"] == "video" else "prompt"
    return {"avertissement": "alerte", "suspension": "cadenas", "restriction": "interdit", "bannissement": "interdit"}[sanction["type"]]


def etat_de(sanction):
    """Où en est la décision : en cours, levée ou terminée, avec la date à afficher."""
    if sanction["leve_le"]:
        mot = "Retiré" if sanction["type"] == "avertissement" else ("Levée" if sanction["type"] != "suppression" else "Sanction levée")
        return {"cle": "levee", "texte": f"{mot} le", "date": sanction["leve_le"], "ton": "succes"}
    if not sanction["active"]:
        return {"cle": "terminee", "texte": "Terminée le", "date": sanction["fin_le"], "ton": "succes"}
    if sanction["type"] in ("suspension", "restriction"):
        if sanction["fin_le"]:
            return {"cle": "en_cours", "texte": "En cours, jusqu'au", "date": sanction["fin_le"], "ton": "attention", "heure": True}
        return {"cle": "en_cours", "texte": "En cours, sans date de fin", "date": None, "ton": "attention"}
    return {"cle": "en_cours", "texte": "En cours", "date": None, "ton": "attention"}


def constat_de(sanction):
    """La phrase qui dit pourquoi, tirée de la règle (regles.py)."""
    regle = lois.regle_de(sanction["motif_cle"])
    if sanction["type"] == "suppression":
        return regle["constat_contenu"].format(ce_objet="Cette vidéo" if sanction["objet"] == "video" else "Ce prompt")
    return regle["constat_compte"]


def contexte_membre():
    """Ce que toutes les pages ont besoin de savoir du membre (rond de profil, suspendu ou non)."""
    membre = membre_connecte()
    pseudo = membre["nom_utilisateur"]
    return {
        "membre": membre,
        "pseudo": pseudo,
        "initiale": pseudo[:1],
        "teinte": san.teinte_de(pseudo),
        "suspendu": lois.est_suspendu(),
        "mise_a_jour": lois.DERNIERE_MISE_A_JOUR,
    }


def lire_sanctions(membre_id):
    lignes = tour.db().execute("SELECT * FROM sanctions WHERE utilisateur_id = ? ORDER BY id DESC", (membre_id,)).fetchall()
    return [san.sanction_en_dict(ligne) for ligne in lignes]


def sanction_du_membre(membre_id, sanction_id):
    ligne = tour.db().execute("SELECT * FROM sanctions WHERE id = ? AND utilisateur_id = ?", (sanction_id, membre_id)).fetchone()
    if ligne is None:
        abort(404)
    return ligne


def etat_du_profil(membre_id):
    """Tout ce qu'il faut pour les pages « problèmes » : les décisions en cours par catégorie,
    l'état de chaque fonctionnalité et le total."""
    toutes = lire_sanctions(membre_id)
    en_cours = [s for s in toutes if s["active"]]
    groupes = {
        "contenu": [s for s in en_cours if s["type"] == "suppression"],
        "avertissements": [s for s in en_cours if s["type"] == "avertissement"],
        "suspension": [s for s in en_cours if s["type"] == "suspension"],
    }
    restrictions = san.restrictions_actives(membre_id)
    fonctions = []
    for cle, nom in san.FONCTIONS.items():
        restriction = restrictions.get(cle)
        fonctions.append(
            {
                "cle": cle,
                "nom": nom,
                "icone": ICONES_FONCTIONS[cle],
                "actif": restriction is None,
                "sanction_id": restriction["sanction_id"] if restriction else None,
                "jusqua": restriction["jusqua"] if restriction else None,
            }
        )
    total = len(en_cours)
    return {"toutes": toutes, "en_cours": en_cours, "groupes": groupes, "fonctions": fonctions, "total": total}


def resume_de_groupe(groupe):
    """« 2 problèmes · Dernière action le 17 juin 2026 » pour une catégorie."""
    derniere = max(s["cree_le"] for s in groupe)
    return f"{nombre_de_problemes(len(groupe))} · Dernière action le {jour_fr(derniere)}"


# ============================================================
# 2. Statistiques des 30 derniers jours
# ============================================================
def format_base(date):
    return date.strftime("%Y-%m-%d %H:%M:%S")


def variation(courant, precedent):
    """Le pourcentage affiché dans une tuile : « hausse », « baisse », « stable » ou « nouveau »."""
    if precedent == 0:
        return {"sens": "nouveau" if courant > 0 else "stable", "pourcentage": None}
    pourcentage = round((courant - precedent) * 100 / precedent)
    sens = "hausse" if pourcentage > 0 else "baisse" if pourcentage < 0 else "stable"
    return {"sens": sens, "pourcentage": abs(pourcentage)}


def statistiques(membre_id):
    """Les quatre tuiles (30 derniers jours, comparés aux 30 jours d'avant) et les totaux."""
    maintenant = datetime.now(timezone.utc)
    debut = format_base(maintenant - timedelta(days=30))
    avant = format_base(maintenant - timedelta(days=60))
    base = tour.db()
    requetes = {
        "prompts": ("SELECT COUNT(*) FROM prompts p WHERE p.auteur_id = ? AND p.cree_le >= ? AND p.cree_le < ?", "Prompts publiés", "publier"),
        "favoris": (
            "SELECT COUNT(*) FROM favoris x JOIN prompts p ON p.id = x.prompt_id "
            "WHERE p.auteur_id = ? AND x.utilisateur_id != p.auteur_id AND x.cree_le >= ? AND x.cree_le < ?",
            "Favoris reçus",
            "coeur",
        ),
        "commentaires": (
            "SELECT COUNT(*) FROM commentaires x JOIN prompts p ON p.id = x.prompt_id "
            "WHERE p.auteur_id = ? AND x.utilisateur_id != p.auteur_id AND x.cree_le >= ? AND x.cree_le < ?",
            "Commentaires reçus",
            "commentaire",
        ),
        "notes": (
            "SELECT COUNT(*) FROM notes x JOIN prompts p ON p.id = x.prompt_id "
            "WHERE p.auteur_id = ? AND x.utilisateur_id != p.auteur_id AND x.cree_le >= ? AND x.cree_le < ?",
            "Notes reçues",
            "etoile",
        ),
    }
    tuiles = []
    for cle, (sql, libelle, icone) in requetes.items():
        courant = base.execute(sql, (membre_id, debut, format_base(maintenant + timedelta(days=1)))).fetchone()[0]
        precedent = base.execute(sql, (membre_id, avant, debut)).fetchone()[0]
        tuiles.append(dict(variation(courant, precedent), cle=cle, libelle=libelle, icone=icone, valeur=courant, precedent=precedent))
    moyenne = base.execute(
        "SELECT AVG(x.etoiles) FROM notes x JOIN prompts p ON p.id = x.prompt_id WHERE p.auteur_id = ? AND x.utilisateur_id != p.auteur_id",
        (membre_id,),
    ).fetchone()[0]
    totaux = {
        "prompts": base.execute("SELECT COUNT(*) FROM prompts WHERE auteur_id = ?", (membre_id,)).fetchone()[0],
        "videos": base.execute("SELECT COUNT(*) FROM videos_espace WHERE utilisateur_id = ?", (membre_id,)).fetchone()[0],
        "favoris": base.execute(
            "SELECT COUNT(*) FROM favoris x JOIN prompts p ON p.id = x.prompt_id WHERE p.auteur_id = ? AND x.utilisateur_id != p.auteur_id",
            (membre_id,),
        ).fetchone()[0],
        "commentaires": base.execute(
            "SELECT COUNT(*) FROM commentaires x JOIN prompts p ON p.id = x.prompt_id WHERE p.auteur_id = ? AND x.utilisateur_id != p.auteur_id",
            (membre_id,),
        ).fetchone()[0],
        "note_moyenne": round(moyenne, 1) if moyenne is not None else None,
    }
    return tuiles, totaux


def interactions_recentes(membre, nombre=5):
    """Les dernières interactions des autres membres avec mes prompts (favoris, notes, commentaires)."""
    notifications, _ = lister_notifications(membre)
    gardees = [n for n in notifications if n["type"] in ("favori", "note", "commentaire")]
    return gardees[:nombre]


PHRASES_INTERACTION = {
    "favori": "a ajouté ton prompt à ses favoris",
    "note": "a noté ton prompt",
    "commentaire": "a commenté ton prompt",
}


# ============================================================
# 3. Les pages
# ============================================================
def page(modele, **valeurs):
    contexte = contexte_membre()
    contexte.update(valeurs)
    reponse = render_template(modele, **contexte)
    return reponse


@tableau.get("/tableau-de-bord")
@page_reservee
def page_accueil():
    contexte = contexte_membre()
    etat = etat_du_profil(contexte["membre"]["id"])
    tuiles, _ = statistiques(contexte["membre"]["id"])
    interactions = interactions_recentes(contexte["membre"])
    return page(
        "tb_accueil.html",
        onglet="accueil",
        titre_page="Tableau de bord",
        retour_url="/mon-profil",
        retour_texte="Retour au profil",
        etat=etat,
        tuiles=tuiles,
        interactions=interactions,
        phrases=PHRASES_INTERACTION,
        nombre_decisions=len(etat["toutes"]),
    )


@tableau.get("/tableau-de-bord/statistiques")
@page_reservee
def page_statistiques():
    contexte = contexte_membre()
    tuiles, totaux = statistiques(contexte["membre"]["id"])
    return page(
        "tb_accueil.html",
        onglet="statistiques",
        titre_page="Statistiques",
        retour_url="/tableau-de-bord",
        retour_texte="Retour au tableau de bord",
        tuiles=tuiles,
        totaux=totaux,
    )


@tableau.get("/tableau-de-bord/contenu")
@page_reservee
def page_contenu():
    contexte = contexte_membre()
    membre_id = contexte["membre"]["id"]
    base = tour.db()
    prompts = base.execute(
        "SELECT p.id, p.titre, p.categorie, p.cree_le, "
        "(SELECT COUNT(*) FROM favoris WHERE prompt_id = p.id) AS favoris, "
        "(SELECT COUNT(*) FROM commentaires WHERE prompt_id = p.id) AS commentaires, "
        "(SELECT ROUND(AVG(etoiles), 1) FROM notes WHERE prompt_id = p.id) AS note "
        "FROM prompts p WHERE p.auteur_id = ? ORDER BY p.id DESC LIMIT ?",
        (membre_id, LIMITE_LISTE),
    ).fetchall()
    videos = base.execute(
        "SELECT id, titre, genre, cree_le FROM videos_espace WHERE utilisateur_id = ? ORDER BY id DESC LIMIT ?", (membre_id, LIMITE_LISTE)
    ).fetchall()
    supprimes = [s for s in lire_sanctions(membre_id) if s["type"] == "suppression"]
    return page(
        "tb_accueil.html",
        onglet="contenu",
        titre_page="Contenu",
        retour_url="/tableau-de-bord",
        retour_texte="Retour au tableau de bord",
        prompts=prompts,
        videos=videos,
        supprimes=supprimes,
        libelle_court=libelle_court,
    )


@tableau.get("/tableau-de-bord/historique")
@page_reservee
def page_historique():
    contexte = contexte_membre()
    toutes = lire_sanctions(contexte["membre"]["id"])
    return page(
        "tb_accueil.html",
        onglet="historique",
        titre_page="Historique",
        retour_url="/tableau-de-bord",
        retour_texte="Retour au tableau de bord",
        decisions=[dict(s, titre_court=libelle_court(s), icone=icone_de(s), etat=etat_de(s)) for s in toutes],
    )


@tableau.get("/tableau-de-bord/etat")
@page_reservee
def page_etat():
    contexte = contexte_membre()
    etat = etat_du_profil(contexte["membre"]["id"])
    categories = []
    for cle, categorie in CATEGORIES.items():
        groupe = etat["groupes"][cle]
        if not groupe:
            continue
        # Un seul problème : on va directement à ses détails, comme dans le parcours de référence.
        lien = f"/tableau-de-bord/sanction/{groupe[0]['id']}" if len(groupe) == 1 else f"/tableau-de-bord/etat/{cle}"
        categories.append(dict(categorie, cle=cle, lien=lien, resume=resume_de_groupe(groupe)))
    return page(
        "tb_etat.html",
        titre_page="Santé du profil",
        retour_url="/tableau-de-bord",
        retour_texte="Retour au tableau de bord",
        etat=etat,
        categories=categories,
        cartes=CARTES_SAVOIR,
        nombre_decisions=len(etat["toutes"]),
        avis_max=AVIS_MAX,
    )


# Les cartes de « En savoir plus » : un lien et un petit dessin chacune.
CARTES_SAVOIR = [
    {"lien": "/regles", "titre": "Présentation des règles de la communauté", "icone": "livre-ouvert"},
    {"lien": "/regles/application", "titre": "Application de nos règles", "icone": "decision"},
    {"lien": "/regles/mises-a-jour", "titre": "Comment nous mettons à jour nos règles", "icone": "historique"},
]


@tableau.get("/tableau-de-bord/etat/<categorie>")
@page_reservee
def page_categorie(categorie):
    if categorie not in CATEGORIES:
        abort(404)
    contexte = contexte_membre()
    etat = etat_du_profil(contexte["membre"]["id"])
    decisions = [dict(s, titre_court=libelle_court(s), icone=icone_de(s), etat=etat_de(s)) for s in etat["groupes"][categorie]]
    return page(
        "tb_accueil.html",
        onglet="categorie",
        titre_page=CATEGORIES[categorie]["titre"],
        retour_url="/tableau-de-bord/etat",
        retour_texte="Retour à la santé du profil",
        decisions=decisions,
    )


@tableau.get("/tableau-de-bord/fonction/<cle>")
@page_reservee
def page_fonction(cle):
    if cle not in san.FONCTIONS:
        abort(404)
    contexte = contexte_membre()
    restriction = san.restrictions_actives(contexte["membre"]["id"]).get(cle)
    return page(
        "tb_page.html",
        mode="fonction",
        titre_page="Fonctionnalité",
        retour_url="/tableau-de-bord/etat",
        retour_texte="Retour à la santé du profil",
        cle=cle,
        nom=san.FONCTIONS[cle],
        description=DESCRIPTIONS_FONCTIONS[cle],
        icone=ICONES_FONCTIONS[cle],
        restriction=restriction,
    )


@tableau.get("/tableau-de-bord/sanction/<int:sanction_id>")
@page_reservee
def page_detail(sanction_id):
    contexte = contexte_membre()
    ligne = sanction_du_membre(contexte["membre"]["id"], sanction_id)
    sanction = san.sanction_en_dict(ligne)
    regle = lois.regle_de(sanction["motif_cle"])
    examen = san.etat_examen(ligne)
    dernier_examen = tour.db().execute("SELECT * FROM examens WHERE sanction_id = ? ORDER BY id DESC LIMIT 1", (sanction_id,)).fetchone()
    return page(
        "tb_detail.html",
        titre_page="Détails",
        retour_url="/tableau-de-bord/etat" if sanction["active"] else "/tableau-de-bord/historique",
        retour_texte="Retour",
        sanction=sanction,
        titre=titre_de_la_decision(sanction),
        etat=etat_de(sanction),
        constat=constat_de(sanction),
        regle=regle,
        cle_regle=sanction["motif_cle"] if sanction["motif_cle"] in lois.REGLES else "regles",
        examen=examen,
        dernier_examen=san.examen_en_dict(dernier_examen) if dernier_examen else None,
        fonctions=san.FONCTIONS,
        objet=objet_du_contenu(sanction),
    )


def page_de_decision(sanction_id, modele, titre_page, **valeurs):
    contexte = contexte_membre()
    ligne = sanction_du_membre(contexte["membre"]["id"], sanction_id)
    sanction = san.sanction_en_dict(ligne)
    return page(
        modele,
        titre_page=titre_page,
        retour_url=f"/tableau-de-bord/sanction/{sanction_id}",
        retour_texte="Retour aux détails",
        sanction=sanction,
        titre=titre_de_la_decision(sanction),
        etat=etat_de(sanction),
        regle=lois.regle_de(sanction["motif_cle"]),
        cle_regle=sanction["motif_cle"] if sanction["motif_cle"] in lois.REGLES else "regles",
        examen=san.etat_examen(ligne),
        **valeurs,
    )


@tableau.get("/tableau-de-bord/sanction/<int:sanction_id>/eviter")
@page_reservee
def page_eviter(sanction_id):
    return page_de_decision(sanction_id, "tb_page.html", "Éviter de nouvelles restrictions", mode="eviter")


@tableau.get("/tableau-de-bord/sanction/<int:sanction_id>/decision")
@page_reservee
def page_decision(sanction_id):
    return page_de_decision(sanction_id, "tb_page.html", "Notre décision", mode="decision")


@tableau.get("/tableau-de-bord/sanction/<int:sanction_id>/options")
@page_reservee
def page_options(sanction_id):
    return page_de_decision(sanction_id, "tb_options.html", "Options")


@tableau.get("/tableau-de-bord/sanction/<int:sanction_id>/appel")
@page_reservee
def page_appel(sanction_id):
    contexte = contexte_membre()
    ligne = sanction_du_membre(contexte["membre"]["id"], sanction_id)
    if not san.etat_examen(ligne)["peut_demander"]:
        return redirect(f"/tableau-de-bord/sanction/{sanction_id}/options")
    reponse = page_de_decision(sanction_id, "tb_appel.html", "Faire appel", longueur=(san.EXAMEN_MIN, san.EXAMEN_MAX))
    return reponse


# ============================================================
# 4. L'API : faire appel et donner son avis
# ============================================================
@tableau.post("/api/tableau-de-bord/sanction/<int:sanction_id>/appel")
@api_reservee
def api_appel(sanction_id):
    membre = membre_connecte()
    ligne = tour.db().execute("SELECT * FROM sanctions WHERE id = ? AND utilisateur_id = ?", (sanction_id, membre["id"])).fetchone()
    if ligne is None:
        return jsonify({"erreur": "Décision introuvable."}), 404
    donnees = tour.lire_json(request)
    corps, code = san.creer_examen(ligne, membre["id"], donnees.get("message"))
    return jsonify(corps), code


@tableau.post("/api/tableau-de-bord/avis")
@api_reservee
def api_avis():
    membre = membre_connecte()
    donnees = tour.lire_json(request)
    note = donnees.get("note")
    if not isinstance(note, int) or isinstance(note, bool) or not 1 <= note <= 5:
        return jsonify({"erreur": "Choisis une note de 1 à 5."}), 400
    commentaire = donnees.get("commentaire")
    if commentaire in (None, ""):
        commentaire = None
    else:
        commentaire = san.texte_propre(commentaire, 1, AVIS_MAX)
        if commentaire is None:
            return jsonify({"erreur": f"Ton commentaire doit faire au plus {AVIS_MAX} caractères."}), 400
    sanction_id = donnees.get("sanction_id")
    if sanction_id is not None:
        if not isinstance(sanction_id, int) or isinstance(sanction_id, bool):
            return jsonify({"erreur": "Décision inconnue."}), 400
        existe = tour.db().execute("SELECT 1 FROM sanctions WHERE id = ? AND utilisateur_id = ?", (sanction_id, membre["id"])).fetchone()
        if existe is None:
            return jsonify({"erreur": "Décision introuvable."}), 404
    hier = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    deja = tour.db().execute("SELECT COUNT(*) FROM avis_moderation WHERE utilisateur_id = ? AND cree_le >= ?", (membre["id"], hier)).fetchone()[0]
    if deja >= AVIS_PAR_JOUR:
        return jsonify({"erreur": "Tu as déjà donné plusieurs avis aujourd'hui. Merci, reviens demain."}), 429
    tour.db().execute(
        "INSERT INTO avis_moderation (utilisateur_id, sanction_id, note, commentaire, cree_le) VALUES (?, ?, ?, ?, ?)",
        (membre["id"], sanction_id, note, commentaire, tour.maintenant()),
    )
    tour.db().commit()
    tour.journaliser("avis_moderation", cible_type="membre", cible_id=membre["id"], detail=f"note {note}/5")
    return jsonify({"ok": True}), 201


def enregistrer_tableau_bord(application):
    """À appeler une fois dans app.py : active le tableau de bord."""
    application.register_blueprint(tableau)
    