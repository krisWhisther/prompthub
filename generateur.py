"""PromptHub : le générateur de prompts par mots-clés.

La personne tape quelques mots ("post instagram, poulet au citron, étudiants, drôle") et
le générateur en fait trois prompts prêts à l'emploi. Il n'utilise AUCUNE intelligence
artificielle externe : c'est un moteur à règles, donc gratuit, instantané et sans clé API.

Comment il travaille, en cinq étapes (une fonction par étape) :
    1. decouper()          : découpe le texte en mots et en segments (séparés par , ; etc.) ;
    2. reperer()           : reconnaît les mots du vocabulaire (generateur_donnees.py) ;
    3. deviner_categorie() : choisit l'une des 6 catégories de la bibliothèque ;
    4. comprendre()        : retient les détails (action, ton, public...) et en déduit le sujet :
                             ce qui n'a pas été reconnu comme un détail EST le sujet ;
    5. fabriquer_prompts() : remplit les modèles de phrases pour fabriquer trois variantes.

Le vocabulaire et les phrases à trous sont dans generateur_donnees.py : c'est là qu'on
ajoute des mots. Ce fichier-ci ne contient que la logique.

La page et l'API sont réservées aux membres connectés (comme la bibliothèque) : un visiteur
est renvoyé vers /connexion, et l'API répond 401.

Il s'ajoute à app.py avec deux lignes seulement (voir enregistrer_generateur tout en bas)
et n'a pas besoin de base de données : la publication dans la bibliothèque passe par
l'API qui existe déjà (POST /api/prompts).
"""

import bisect
import re
import time
import unicodedata
from collections import deque

from flask import Blueprint, jsonify, redirect, render_template, request, session

import generateur_donnees as donnees

generateur = Blueprint("generateur", __name__)

# Limites (voir aussi valider_champs_prompt dans app.py : 500 caractères pour publier).
LONGUEUR_MAX_SAISIE = 300
LONGUEUR_MAX_PUBLICATION = 500
LONGUEUR_MIN_PUBLICATION = 10
LONGUEUR_MAX_TITRE = 60
NB_MAX_TAGS = 8
LONGUEUR_MAX_SUJET = 120

# Anti-abus : 30 demandes par minute et par membre (le générateur est réservé aux connectés).
DEMANDES_PAR_MINUTE = 30


# ============================================================
# 1. Découper le texte
# ============================================================
class Mot:
    """Un mot du texte tapé : son texte d'origine, sa forme simplifiée et sa place."""

    __slots__ = ("texte", "norme", "debut", "fin", "segment", "pris")

    def __init__(self, texte, debut, fin, segment):
        self.texte = texte
        self.norme = canonique(texte)
        self.debut = debut
        self.fin = fin
        self.segment = segment
        self.pris = False  # devient True quand le mot sert de détail (il n'est alors plus "sujet")


def sans_accents(texte):
    texte = texte.replace("œ", "oe").replace("Œ", "OE").replace("æ", "ae")
    decompose = unicodedata.normalize("NFD", texte)
    return "".join(lettre for lettre in decompose if not unicodedata.combining(lettre))


def canonique(texte):
    """La forme "simplifiée" d'un mot : minuscules, sans accents, tirets remplacés par _.
    Ainsi "Arrière-plan", "arriere plan" et "arriere_plan" deviennent la même chose."""
    return sans_accents(texte).lower().replace("’", "'").replace("-", "_")


# Un mot = des lettres/chiffres, avec éventuellement un tiret ou un point au milieu
# (e-mail, node.js) et "++" ou "#" à la fin (c++, c#). L'apostrophe sépare : d'écran = d + écran.
MOT = re.compile(r"[^\W_]+(?:[-.][^\W_]+)*(?:\+\+|#)?")
# Ce qui coupe un texte en segments : virgule, point-virgule, deux-points, retour à la ligne,
# barre verticale, puce, et la fin d'une phrase.
SEPARATEURS = re.compile(r"[,;:\n\r|•·]+|[.!?]+(?=\s|$)")
RATIO = re.compile(r"(?<!\d)(\d{1,2})\s*:\s*(\d{1,2})(?!\d)")


def decouper(texte):
    """Renvoie la liste des mots (objets Mot) avec leur numéro de segment."""
    coupures = [separateur.start() for separateur in SEPARATEURS.finditer(texte)]
    mots = []
    for trouve in MOT.finditer(texte):
        segment = bisect.bisect_right(coupures, trouve.start())
        mots.append(Mot(trouve.group(), trouve.start(), trouve.end(), segment))
    return mots


# ============================================================
# 2. Reconnaître le vocabulaire
# ============================================================
# L'index relie chaque mot-clé (forme simplifiée) à ce qu'il signifie :
#   "instagram" -> [("plateforme", "Instagram")]
#   "post"      -> [("indice", (catégorie, poids)), ("type_contenu", "un post")]
INDEX = {}


def _ajouter(domaine, vocabulaire):
    for valeur, mots in vocabulaire.items():
        for mot in mots:
            INDEX.setdefault(canonique(mot), []).append((domaine, valeur))


def _construire_index():
    _ajouter("action", donnees.ACTIONS_MOTS)
    _ajouter("ton", donnees.TONS)
    _ajouter("public", donnees.PUBLICS)
    _ajouter("format", donnees.FORMATS)
    _ajouter("longueur", donnees.LONGUEURS)
    _ajouter("langage", donnees.LANGAGES)
    _ajouter("plateforme", donnees.PLATEFORMES)
    _ajouter("outil", donnees.OUTILS_IMAGE)
    _ajouter("style", donnees.STYLES_IMAGE)
    _ajouter("lumiere", donnees.LUMIERES_IMAGE)
    _ajouter("ratio", donnees.RATIOS_IMAGE)
    _ajouter("langue", donnees.LANGUES)
    _ajouter("type_contenu", donnees.TYPES_CONTENU)
    _ajouter("type_texte", {nom: mots for nom, (mots, _) in donnees.TYPES_TEXTE.items()})
    _ajouter("type_code", donnees.TYPES_CODE)
    _ajouter("type_commerce", {nom: mots for nom, (mots, _) in donnees.TYPES_COMMERCE.items()})
    _ajouter("type_education", donnees.TYPES_EDUCATION)
    for categorie, indices in donnees.INDICES_CATEGORIE.items():
        for mot, poids in indices.items():
            INDEX.setdefault(canonique(mot), []).append(("indice", (categorie, poids)))


_construire_index()

# Les unités qui suivent un nombre : "100 mots", "5 idées", "5 ans".
UNITES = {}
for _mot, _libelle in donnees.UNITES_LONGUEUR.items():
    UNITES[canonique(_mot)] = ("longueur", _libelle)
for _mot, _libelle in donnees.UNITES_NOMBRE.items():
    UNITES[canonique(_mot)] = ("quantite", _libelle)
for _mot, _libelle in donnees.UNITES_AGE.items():
    UNITES[canonique(_mot)] = ("age", _libelle)
for _mot, _libelle in donnees.UNITES_DUREE.items():
    UNITES[canonique(_mot)] = ("duree", _libelle)

RATIOS_CHIFFRES = {
    "1:1": "1:1 (carré)",
    "9:16": "9:16 (vertical)",
    "16:9": "16:9 (horizontal)",
    "4:5": "4:5 (portrait)",
    "3:2": "3:2 (photo classique)",
}

# Les terminaisons qu'on accepte de retirer pour retrouver le mot du vocabulaire
# ("rédigez" -> "rediger", "étudiantes" -> "etudiant"). Plus longues d'abord.
TERMINAISONS = ("ions", "ons", "ent", "ees", "ion", "es", "ez", "ee", "e")
TERMINAISONS_VERBE = ("ez", "ons", "ent", "es", "e")


def variantes(mot):
    """Les formes sous lesquelles chercher un mot dans l'index, de la plus fidèle à la plus
    éloignée : le mot lui-même, sans pluriel, sans terminaison, ou en verbe à l'infinitif."""
    yield mot
    if len(mot) > 2 and mot[-1] in "sx":
        yield mot[:-1]
    for fin in TERMINAISONS:
        if mot.endswith(fin) and len(mot) - len(fin) >= 5:
            yield mot[: -len(fin)]
    for fin in TERMINAISONS_VERBE:
        if mot.endswith(fin) and len(mot) - len(fin) >= 3:
            yield mot[: -len(fin)] + "er"


class Trouvaille:
    """Un mot (ou une suite de mots) du texte reconnu dans le vocabulaire."""

    __slots__ = ("premier", "taille", "domaine", "valeur")

    def __init__(self, premier, taille, domaine, valeur):
        self.premier = premier
        self.taille = taille
        self.domaine = domaine
        self.valeur = valeur


def chercher_cle(normes, position):
    """Cherche le plus long mot-clé qui commence au mot n° position (3 mots, 2, puis 1).
    Renvoie (nombre de mots, clé de l'index) ou None."""
    for taille in (3, 2, 1):
        if position + taille > len(normes):
            continue
        debut = normes[position: position + taille - 1]
        for variante in variantes(normes[position + taille - 1]):
            cle = "_".join(debut + [variante])
            if cle in INDEX:
                return taille, cle
    return None


def chercher_unite(norme):
    for variante in variantes(norme):
        if variante in UNITES:
            return UNITES[variante]
    return None


def reperer(texte, mots):
    """Renvoie toutes les trouvailles : mots du vocabulaire, nombres avec leur unité, formats d'image."""
    normes = [mot.norme for mot in mots]
    trouvailles = []
    # Les chiffres d'un format d'image (16:9) ne sont jamais une quantité : "16:9 fiche produit".
    dans_un_ratio = set()
    for trouve in RATIO.finditer(texte):
        dans_un_ratio.update(i for i, mot in enumerate(mots) if mot.debut >= trouve.start() and mot.fin <= trouve.end())
    position = 0
    while position < len(mots):
        mot = mots[position]
        suivant = mots[position + 1] if position + 1 < len(mots) else None

        # Un nombre suivi d'une unité ("100 mots", "5 idées", "5 ans") compte pour deux mots.
        if mot.norme.isdigit() and position not in dans_un_ratio and suivant and suivant.segment == mot.segment:
            unite = chercher_unite(suivant.norme)
            if unite:
                trouvailles.append(Trouvaille(position, 2, "nombre", (int(mot.norme),) + unite))
                # L'unité peut aussi être un mot-clé ("idées" = trouver des idées).
                for variante in variantes(suivant.norme):
                    if variante in INDEX:
                        for domaine, valeur in INDEX[variante]:
                            trouvailles.append(Trouvaille(position + 1, 1, domaine, valeur))
                        break
                position += 2
                continue

        trouve = chercher_cle(normes, position)
        if trouve:
            taille, cle = trouve
            for domaine, valeur in INDEX[cle]:
                trouvailles.append(Trouvaille(position, taille, domaine, valeur))
            position += taille
        else:
            position += 1

    # Les formats d'image écrits en chiffres : 16:9, 9:16...
    for trouve in RATIO.finditer(texte):
        numeros = [i for i, mot in enumerate(mots) if mot.debut >= trouve.start() and mot.fin <= trouve.end()]
        if numeros:
            format_image = f"{int(trouve.group(1))}:{int(trouve.group(2))}"
            trouvailles.append(Trouvaille(numeros[0], len(numeros), "ratio_chiffres", format_image))
    return trouvailles


def valeurs_du_domaine(trouvailles, domaine, maximum=1):
    """Les valeurs trouvées pour un domaine, dans l'ordre du texte et sans doublon."""
    valeurs = []
    for trouvaille in sorted(trouvailles, key=lambda t: t.premier):
        if trouvaille.domaine == domaine and trouvaille.valeur not in valeurs:
            valeurs.append(trouvaille.valeur)
    return valeurs[:maximum]


def prendre(mots, trouvailles, domaine, valeurs):
    """Marque comme "pris" les mots qui ont donné ces valeurs : ils ne seront pas dans le sujet."""
    for trouvaille in trouvailles:
        if trouvaille.domaine == domaine and trouvaille.valeur in valeurs:
            for mot in mots[trouvaille.premier: trouvaille.premier + trouvaille.taille]:
                mot.pris = True


# ============================================================
# 3. Deviner la catégorie
# ============================================================
# En cas d'égalité, la première de cette liste gagne.
ORDRE_DES_EGALITES = [donnees.CODE, donnees.PHOTO, donnees.CONTENU, donnees.COMMERCE, donnees.TEXTE, donnees.EDUCATION]

# Les actions qui n'ont de sens que sur un texte existant (voir la catégorie "Analyse, correction...").
ACTIONS_SUR_TEXTE = {"corriger", "resumer", "reformuler", "traduire", "restructurer", "analyser", "simplifier"}


def deviner_categorie(trouvailles):
    """Additionne les "points" de chaque catégorie selon les mots reconnus ; la plus haute gagne.
    Renvoie (catégorie, True si elle a été devinée, False si aucun indice)."""
    points = {categorie: 0 for categorie in donnees.CATEGORIES}
    actions = {t.valeur for t in trouvailles if t.domaine == "action"}
    sur_texte = bool(actions & ACTIONS_SUR_TEXTE)

    for trouvaille in trouvailles:
        domaine, valeur = trouvaille.domaine, trouvaille.valeur
        if domaine == "indice":
            categorie, poids = valeur
            points[categorie] += poids
        elif domaine == "action":
            for categorie, poids in donnees.POIDS_ACTION.get(valeur, {}).items():
                points[categorie] += poids
        elif domaine == "type_contenu":
            points[donnees.CONTENU] += 3
        elif domaine == "type_texte":
            points[donnees.TEXTE] += 3 if sur_texte else 1
        elif domaine == "type_code":
            points[donnees.CODE] += 2
        elif domaine == "type_commerce":
            points[donnees.COMMERCE] += 3
        elif domaine == "type_education":
            points[donnees.EDUCATION] += 3
        elif domaine == "langage":
            points[donnees.CODE] += 3
        elif domaine == "outil":
            points[donnees.PHOTO] += 4
        elif domaine in ("style", "lumiere", "ratio", "ratio_chiffres"):
            points[donnees.PHOTO] += 1
        elif domaine == "plateforme":
            points[donnees.CONTENU] += 1
            points[donnees.COMMERCE] += 1

    meilleur = max(points.values())
    if meilleur == 0:
        return donnees.CATEGORIE_PAR_DEFAUT, False
    for categorie in ORDRE_DES_EGALITES:
        if points[categorie] == meilleur:
            return categorie, True


# ============================================================
# 4. Comprendre : retenir les détails, puis en déduire le sujet
# ============================================================
# Pour chaque catégorie, les détails réellement utilisés dans ses prompts. Un mot reconnu
# mais inutile ici (le ton pour du code, le public pour une photo...) reste dans le sujet.
DOMAINES_UTILISES = {
    donnees.CONTENU: {"type_contenu", "ton", "public", "format", "plateforme"},
    donnees.TEXTE: {"type_texte", "ton", "public", "format"},
    donnees.CODE: {"type_code", "langage", "public", "format"},
    donnees.PHOTO: {"outil", "style", "lumiere", "ratio", "ratio_chiffres"},
    donnees.COMMERCE: {"type_commerce", "ton", "public", "format", "plateforme"},
    donnees.EDUCATION: {"type_education", "ton", "public", "format"},
}
DOMAINE_DU_TYPE = {
    donnees.CONTENU: "type_contenu",
    donnees.TEXTE: "type_texte",
    donnees.CODE: "type_code",
    donnees.COMMERCE: "type_commerce",
    donnees.EDUCATION: "type_education",
}
MAXIMUM_PAR_DOMAINE = {"ton": 2, "public": 2, "format": 2, "langage": 2, "plateforme": 2, "style": 2, "langue": 2}


def choisir_action(trouvailles, categorie):
    """L'action la mieux adaptée à la catégorie (ou celle par défaut de la catégorie)."""
    modele = donnees.MODELES[categorie]
    possibles = modele["actions"]
    equivalences = modele["equivalences"]
    meilleure = None
    for trouvaille in sorted(trouvailles, key=lambda t: t.premier):
        if trouvaille.domaine != "action":
            continue
        action = trouvaille.valeur
        final = action if action in possibles else equivalences.get(action)
        if final not in possibles:
            continue
        poids = donnees.POIDS_ACTION.get(action, {}).get(categorie, 0)
        if meilleure is None or poids > meilleure[0]:
            meilleure = (poids, final, action)
    if meilleure:
        return meilleure[1], meilleure[2]
    return modele["defaut"], None


POSSESSIFS = {"mon", "ma", "mes", "ton", "ta", "tes", "notre", "nos", "votre", "vos", "leur", "leurs"}


def premier_mot_du_segment(mots, mot):
    for autre in mots:
        if autre.segment == mot.segment:
            return autre
    return mot


def est_un_public(reste, debut_de_segment, texte_traite):
    """Décide si "pour ..." désigne un public ("pour mon patron") ou fait partie du sujet
    ("slogan pour café artisanal"). C'est un public quand le groupe commence une partie à lui
    (après une virgule), quand il commence par "mon/mes/notre..." ou quand on parle d'un texte
    à traiter (pour qui est ce texte). Un verbe à l'infinitif ("pour calculer") est un sujet."""
    premier = reste[0].norme
    if premier in POSSESSIFS:
        return True
    if len(premier) >= 5 and premier.endswith(("er", "ir", "re")):
        return False
    return debut_de_segment or texte_traite


def extraire_sujet(texte, mots, public_libre, lire_public, texte_traite=False):
    """Le sujet = ce qui n'a pas été pris comme détail. On regroupe les mots libres qui se
    suivent (dans un même segment), on retire les petits mots inutiles aux bords, et on
    reprend le texte tel que la personne l'a écrit (avec ses accents et ses majuscules).
    Une suite qui commence par "pour" devient le public ("pour mon patron") quand le
    prompt de la catégorie a une place pour le public (lire_public)."""
    suites = []
    courante = []
    for mot in mots:
        if mot.pris:
            suites.append(courante)
            courante = []
        elif courante and courante[-1].segment != mot.segment:
            suites.append(courante)
            courante = [mot]
        else:
            courante.append(mot)
    suites.append(courante)

    morceaux = {}  # numéro de segment -> morceaux de texte (un segment = ce qui est entre deux virgules)
    for suite in suites:
        if lire_public and suite and suite[0].norme == "pour":
            reste = retirer_petits_mots(suite[1:], debut=False)
            if reste and any(mot.norme not in donnees.MOTS_VIDES for mot in reste):
                if est_un_public(reste, suite[0] is premier_mot_du_segment(mots, suite[0]), texte_traite):
                    public_libre.append(texte[reste[0].debut: reste[-1].fin])
                    continue
        if suite and suite[0].norme == "pour" and not lire_public:
            suite = retirer_petits_mots(suite, debut=False)  # "pour mon salon" garde son sens
        else:
            suite = retirer_petits_mots(suite)
        if suite:
            morceaux.setdefault(suite[0].segment, []).append(texte[suite[0].debut: suite[-1].fin])

    sujet = ", ".join(" ".join(parties) for parties in morceaux.values())
    if len(sujet) > LONGUEUR_MAX_SUJET:
        sujet = sujet[: LONGUEUR_MAX_SUJET - 1].rstrip() + "…"
    return sujet


def retirer_petits_mots(suite, debut=True):
    """Retire les petits mots (le, de, pour...) au début (si debut) et à la fin d'une suite."""
    suite = list(suite)
    while debut and suite and suite[0].norme in donnees.MOTS_VIDES:
        suite.pop(0)
    while suite and suite[-1].norme in donnees.MOTS_VIDES:
        suite.pop()
    return suite


def comprendre(texte, forcer):
    """Analyse complète du texte tapé. Renvoie un dictionnaire "compris" avec tout ce qui a été
    retenu (catégorie, action, type, ton, public, sujet...). `forcer` contient les choix
    faits à la main dans "Affiner" (catégorie, ton, public, format, longueur)."""
    mots = decouper(texte)
    trouvailles = reperer(texte, mots)

    if forcer.get("categorie"):
        categorie, devinee = forcer["categorie"], False
    else:
        categorie, devinee = deviner_categorie(trouvailles)
    utilises = DOMAINES_UTILISES[categorie]
    modele = donnees.MODELES[categorie]

    # --- L'action : les verbes compatibles avec la catégorie ne font pas partie du sujet ---
    action, action_dite = choisir_action(trouvailles, categorie)
    compatibles = [
        verbe
        for verbe in valeurs_du_domaine(trouvailles, "action", 99)
        if verbe in modele["actions"] or modele["equivalences"].get(verbe) in modele["actions"]
    ]
    prendre(mots, trouvailles, "action", compatibles)

    compris = {"categorie": categorie, "categorie_devinee": devinee, "action": action, "action_dite": action_dite}

    # --- Le type de livrable (un post, une fonction, une fiche produit...) ---
    domaine_type = DOMAINE_DU_TYPE.get(categorie)
    types = valeurs_du_domaine(trouvailles, domaine_type, 1) if domaine_type else []
    compris["type"] = types[0] if types else None
    if types:
        prendre(mots, trouvailles, domaine_type, types)
    # Sans verbe écrit, un type d'éducation suggère l'action ("plan de journée" = planifier).
    if categorie == donnees.EDUCATION and action_dite is None and compris["type"]:
        action = donnees.ACTIONS_DES_TYPES_EDUCATION.get(compris["type"], action)
        compris["action"] = action

    # --- Les autres détails (seulement ceux que la catégorie utilise) ---
    for domaine in ("ton", "public", "format", "plateforme", "langage", "outil", "style", "lumiere", "ratio"):
        valeurs = []
        if domaine in utilises:
            valeurs = valeurs_du_domaine(trouvailles, domaine, MAXIMUM_PAR_DOMAINE.get(domaine, 1))
            prendre(mots, trouvailles, domaine, valeurs)
        compris[domaine] = valeurs

    # Pour un quiz, "sous forme de quiz" est déjà dans la consigne : inutile de le répéter.
    if categorie == donnees.EDUCATION and action == "interroger":
        compris["format"] = [format_ for format_ in compris["format"] if format_ != "sous forme de quiz"]

    # Un format d'image en chiffres (16:9) l'emporte sur les mots (vertical, carré...).
    if "ratio_chiffres" in utilises:
        chiffres = valeurs_du_domaine(trouvailles, "ratio_chiffres", 1)
        if chiffres:
            compris["ratio"] = [RATIOS_CHIFFRES.get(chiffres[0], chiffres[0])]
            prendre(mots, trouvailles, "ratio_chiffres", chiffres)

    # La langue n'a de sens que pour traduire ; la longueur pas pour une photo.
    compris["langue"] = []
    if action == "traduire":
        compris["langue"] = valeurs_du_domaine(trouvailles, "langue", 2)
        prendre(mots, trouvailles, "langue", compris["langue"])

    compris["longueur"] = None
    compris["longueur_precise"] = None
    compris["quantite"] = None
    compris["age"] = None
    compris["duree"] = []
    if categorie != donnees.PHOTO:
        if categorie != donnees.CODE or action == "expliquer":
            longueurs = valeurs_du_domaine(trouvailles, "longueur", 1)
            if longueurs:
                compris["longueur"] = longueurs[0]
                prendre(mots, trouvailles, "longueur", longueurs)
        # Les nombres avec leur unité : "100 mots", "5 idées", "5 ans".
        for trouvaille in sorted(trouvailles, key=lambda t: t.premier):
            if trouvaille.domaine != "nombre":
                continue
            nombre, genre, libelle = trouvaille.valeur
            if genre == "longueur" and compris["longueur_precise"] is None:
                compris["longueur_precise"] = (nombre, libelle)
            elif genre == "quantite" and compris["quantite"] is None:
                compris["quantite"] = (nombre, libelle)
            elif genre == "age" and compris["age"] is None and "public" in utilises:
                compris["age"] = nombre
            elif genre == "duree" and categorie == donnees.EDUCATION and len(compris["duree"]) < 2:
                compris["duree"].append((nombre, libelle))
            else:
                continue
            for mot in mots[trouvaille.premier: trouvaille.premier + trouvaille.taille]:
                mot.pris = True

    # "3 heures par jour" : le rythme complète la durée (et ne reste pas dans le sujet).
    compris["rythme"] = ""
    minutes = compris["longueur_precise"] and compris["longueur_precise"][1] == "minutes"
    if categorie == donnees.EDUCATION and (compris["duree"] or minutes):
        for numero, mot in enumerate(mots[:-1]):
            suivant = mots[numero + 1]
            if mot.norme == "par" and suivant.segment == mot.segment and suivant.norme in ("jour", "semaine", "mois"):
                compris["rythme"] = f"par {suivant.norme}"
                mot.pris = suivant.pris = True
                break

    # --- Les mots qui annoncent la catégorie ("photo", "code"...) ne font pas partie du sujet ---
    annonces = {canonique(mot) for mot in donnees.MOTS_DE_CATEGORIE_A_RETIRER.get(categorie, [])}
    for mot in mots:
        if any(variante in annonces for variante in variantes(mot.norme)):
            mot.pris = True

    # --- Les choix faits à la main dans "Affiner" l'emportent sur ce qui a été deviné ---
    if forcer.get("ton"):
        compris["ton"] = [forcer["ton"]]
    if forcer.get("public"):
        compris["public"] = [forcer["public"]]
    if forcer.get("format"):
        compris["format"] = [forcer["format"]]
    if forcer.get("longueur"):
        compris["longueur"] = forcer["longueur"]
        compris["longueur_precise"] = None

    # --- Le sujet : ce qui reste ---
    compris["complement_type"] = None
    if categorie == donnees.TEXTE:
        compris["complement_type"] = chercher_complement(texte, mots, trouvailles, compris["type"])
    compris["public_libre"] = []
    compris["sujet"] = extraire_sujet(
        texte, mots, compris["public_libre"], "public" in utilises, categorie == donnees.TEXTE
    )
    compris["mots_reconnus"] = sum(1 for mot in mots if mot.pris)
    return compris


def chercher_complement(texte, mots, trouvailles, type_texte):
    """Pour "compte rendu de réunion" : renvoie "de réunion" (et retire ces mots du sujet)."""
    if not type_texte:
        return None
    for trouvaille in trouvailles:
        if trouvaille.domaine == "type_texte" and trouvaille.valeur == type_texte:
            debut = trouvaille.premier + trouvaille.taille
            if debut + 1 < len(mots) and mots[debut].norme in ("de", "du", "des", "d") and not mots[debut].pris:
                fin = debut
                while (
                    fin + 1 < len(mots)
                    and not mots[fin + 1].pris
                    and mots[fin + 1].segment == mots[debut].segment
                ):
                    fin += 1
                if fin == debut:
                    return None  # "de" tout seul : pas de complément
                for mot in mots[debut: fin + 1]:
                    mot.pris = True
                return texte[mots[debut].debut: mots[fin].fin]
    return None


# ============================================================
# 5. Fabriquer les prompts
# ============================================================
GENERIQUES_QUESTIONS = [
    "Quel est ton objectif principal ?",
    "Y a-t-il des contraintes particulières à respecter ?",
    "Peux-tu me donner un exemple de ce que tu aimes ?",
]
CATEGORIE_COURTE = {
    donnees.CONTENU: "contenu",
    donnees.PHOTO: "photo",
    donnees.TEXTE: "texte",
    donnees.CODE: "code",
    donnees.COMMERCE: "marketing",
    donnees.EDUCATION: "éducation",
}
SUJETS_VIDES = {
    donnees.CONTENU: "[ton sujet]",
    donnees.PHOTO: "[décris l'image voulue]",
    donnees.CODE: "[décris ton besoin]",
    donnees.COMMERCE: "[ton produit ou ton sujet]",
    donnees.TEXTE: "[ton sujet]",
    donnees.EDUCATION: "[ta matière ou ton objectif]",
}
LONGUEURS_RESUME = {
    "court": "en 3 à 5 phrases",
    "moyen": "en un paragraphe de 100 à 150 mots",
    "long": "en une page (300 mots environ)",
}
# Petites variations de formulation (la graine choisit laquelle : voir decalage).
INTRODUCTIONS_ROLE = ["Tu es {}.", "Agis comme {}."]
INTRODUCTIONS_VERIFICATION = [
    "Avant de répondre, vérifie {}.",
    "Avant d'envoyer ta réponse, assure-toi {}.",
    "Relis ta réponse et assure-toi {}.",
]
ETIQUETTES = {
    "tache": ["Tâche :", "Ta mission :", "Ce que je te demande :"],
    "regles": ["Contraintes :", "À respecter :", "Règles à suivre :"],
    "format": ["Format de la réponse :", "Réponse attendue :", "Présentation de la réponse :"],
}
REPONSE_COMMERCE_PAR_DEFAUT = "le texte final, prêt à être publié, puis 2 variantes d'accroche"


def liste_francaise(elements):
    """["a", "b", "c"] -> "a, b et c"."""
    elements = [element for element in elements if element]
    if len(elements) <= 1:
        return "".join(elements)
    return ", ".join(elements[:-1]) + " et " + elements[-1]


def liste_de_tons(tons):
    # Les tons contiennent déjà "et" ("chaleureux et décontracté") : on les sépare alors par des virgules.
    if any(" et " in ton for ton in tons):
        return ", ".join(tons)
    return liste_francaise(tons)


def que(texte):
    """"que" devant une consonne, "qu'" devant une voyelle : que le texte..., qu'aucune faute..."""
    if texte[:1].lower() in "aeiouyàâéèêîôû":
        return "qu'" + texte
    return "que " + texte


def nettoyer_phrase(texte):
    """Efface les traces des morceaux vides : doubles espaces, espace avant un point..."""
    texte = re.sub(r"[ \t]{2,}", " ", texte)
    texte = re.sub(r" +([.,;])", r"\1", texte)
    texte = re.sub(r"([.,;])(?: ?\1)+", r"\1", texte)
    return texte.strip()


def couper(texte, maximum):
    """Raccourcit un texte à `maximum` caractères en coupant entre deux mots."""
    if len(texte) <= maximum:
        return texte
    coupe = texte[: maximum - 1]
    if " " in coupe[maximum // 2:]:
        coupe = coupe[: coupe.rindex(" ")]
    return coupe.rstrip(" ,;:.") + "…"


def decalage(taille, graine):
    """Combien de places on saute dans une liste de `taille` phrases. Avec la graine 0 : aucune
    (réponse stable). Avec une autre graine : toujours au moins une, pour que "Autre formulation"
    change vraiment le texte, et la valeur varie d'une graine à l'autre."""
    if graine == 0 or taille <= 1:
        return 0
    return 1 + (graine - 1) % (taille - 1)


def tirer(liste, graine):
    """Choisit une phrase dans la liste (la première avec la graine 0)."""
    return liste[decalage(len(liste), graine)]


def tirer_contraintes(liste, nombre, graine):
    """Choisit `nombre` règles dans la liste, en commençant plus loin quand la graine change."""
    if len(liste) <= nombre:
        return list(liste)
    debut = decalage(len(liste), graine)
    return [liste[(debut + i) % len(liste)] for i in range(nombre)]


def liste_des_publics(compris):
    """Les publics visés, avec l'âge quand il est donné : ["des enfants de 10 ans", "mon patron"]."""
    publics = list(compris["public"])
    if compris["age"]:
        if publics:
            publics[0] = f"{publics[0]} de {compris['age']} ans"
        else:
            publics = [f"des personnes de {compris['age']} ans"]
    return publics + compris["public_libre"]


def preparer_valeurs(compris):
    """Calcule toutes les valeurs qui remplissent les {trous} des modèles de phrases."""
    categorie, action = compris["categorie"], compris["action"]
    sujet = compris["sujet"]
    publics = liste_des_publics(compris)

    # Le type de livrable, avec une valeur de secours quand la personne n'en a pas donné.
    type_phrase = compris["type"]
    if not type_phrase:
        type_phrase = {
            donnees.CONTENU: "un contenu",
            donnees.COMMERCE: "un texte de vente",
            donnees.CODE: "un programme",
            donnees.EDUCATION: donnees.TYPES_EDUCATION_PAR_DEFAUT.get(action, ""),
        }.get(categorie, "")
    type_court = re.sub(r"^(un|une|des)\s+", "", type_phrase)
    type_court = type_court[:1].upper() + type_court[1:]

    reponse_type = REPONSE_COMMERCE_PAR_DEFAUT
    for nom, (_, contenu) in donnees.TYPES_COMMERCE.items():
        if nom == compris["type"]:
            reponse_type = contenu

    demonstratif = "le texte ci-dessous"
    for nom, (_, demo) in donnees.TYPES_TEXTE.items():
        if nom == compris["type"]:
            demonstratif = demo
    ce_texte = demonstratif
    if compris["complement_type"]:
        ce_texte += " " + compris["complement_type"]
    if sujet and categorie == donnees.TEXTE:
        ce_texte += f" (sujet : « {sujet} »)"

    # Longueur et quantités.
    precise, quantite = compris["longueur_precise"], compris["quantite"]
    longueur = ""
    if precise:
        nombre, unite = precise
        if unite == "minutes":
            rythme = f" {compris['rythme']}" if compris["rythme"] else ""
            longueur = f"Prévois une durée d'environ {nombre} minutes{rythme}."
        elif unite in ("slides", "diapositives"):
            longueur = f"Prévois {nombre} {unite}."
        else:
            longueur = f"Limite-toi à {nombre} {unite}."
    elif compris["longueur"]:
        longueur = donnees.LONGUEURS_TEXTE[compris["longueur"]]
    if precise:
        resume_en = f"en {precise[0]} {precise[1]} maximum"
    elif quantite:
        resume_en = f"en {quantite[0]} {quantite[1]}"
    elif compris["longueur"]:
        resume_en = LONGUEURS_RESUME[compris["longueur"]]
    else:
        resume_en = "en 5 points clés"

    # Programmation.
    langages = compris["langage"]
    en_langage_test = ""
    if langages:
        cadre = donnees.CADRES_DE_TEST.get(langages[0])
        en_langage_test = f"en {langages[0]}" + (f" avec {cadre}" if cadre else "")
    if len(langages) == 2:
        vers_langage = f"de {langages[0]} vers {langages[1]}"
    elif langages:
        vers_langage = f"vers {langages[0]}"
    else:
        vers_langage = "vers [langage cible]"

    # Traduction.
    langues = compris["langue"]
    if langues:
        en_langue_cible = f"en {langues[-1]}"
        if len(langues) == 2:
            en_langue_cible += f" (langue d'origine : {langues[0]})"
    else:
        en_langue_cible = "en [langue cible]"

    # Le sujet, avec une valeur à compléter quand il manque.
    if sujet:
        sujet_affiche = f"« {sujet} »"
    elif action == "deboguer":
        sujet_affiche = "[décris le problème]"
    elif action == "arriere_plan":
        sujet_affiche = "[le nouvel arrière-plan voulu]"
    else:
        sujet_affiche = SUJETS_VIDES[categorie]

    return {
        "type": type_phrase,
        "type_court": type_court,
        "sujet": sujet_affiche,
        "contexte": f"Contexte : {sujet_affiche}." if sujet else "",
        "sujet_photo": f"avec l'objectif suivant : « {sujet} »" if sujet else "",
        "pour_public": f"pour {liste_francaise(publics)}" if publics else "",
        "avec_ton": f", avec un ton {liste_de_tons(compris['ton'])}" if compris["ton"] else "",
        "sur_plateforme": f"pour {liste_francaise(compris['plateforme'])}" if compris["plateforme"] else "",
        "longueur": longueur if categorie != donnees.PHOTO else "",
        "nombre": str(quantite[0]) if quantite else "5",
        "style": f"dans un style {liste_francaise(compris['style'])}" if compris["style"] else "",
        "ce_texte": ce_texte,
        "resume_en": resume_en,
        "en_langue_cible": en_langue_cible,
        "langage_role": " / ".join(langages),
        "en_langage": f"en {liste_francaise(langages)}" if langages else "",
        "en_langage_test": en_langage_test,
        "vers_langage": vers_langage,
        "reponse_type": reponse_type,
    }


def contraintes_de_la_personne(compris):
    """Les règles déduites de ce que la personne a écrit (plateforme, outil, quantité...)."""
    regles = []
    action = compris["action"]
    quantite = compris["quantite"]
    if quantite and action not in ("idees", "resumer", "interroger"):
        regles.append(f"Prévois {quantite[0]} {quantite[1]}.")
    if compris["duree"]:
        durees = " et ".join(f"{nombre} {unite}" for nombre, unite in compris["duree"])
        if compris["rythme"]:
            durees += " " + compris["rythme"]
        regles.append(f"Durée à respecter : {durees}.")
    if compris["plateforme"]:
        regles.append(donnees.CONSEILS_PLATEFORME[compris["plateforme"][0]])
    if compris["categorie"] == donnees.PHOTO:
        outil = compris["outil"][0] if compris["outil"] else None
        if outil in donnees.OUTILS_GENERATEURS:
            regles.append(
                f"Rédige la description de l'image en anglais, adaptée à {outil} "
                "(sujet, style, lumière, cadrage, ambiance)."
            )
        if compris["ratio"]:
            ratio = compris["ratio"][0]
            regle = f"Format de l'image : {ratio}"
            if outil == "Midjourney":
                regle += f", avec le paramètre --ar {ratio.split(' ')[0]}"
            regles.append(regle + ".")
        if compris["lumiere"]:
            regles.append(f"Éclairage : {compris['lumiere'][0]}.")
    return regles


def choisir_questions(compris, modele_action):
    """Les questions de la version interactive : seulement sur ce que la personne n'a pas précisé."""
    connu = set()
    if compris["public"] or compris["public_libre"] or compris["age"]:
        connu.add("public")
    for cle in ("ton", "plateforme", "langage", "langue", "style", "lumiere", "ratio"):
        if compris[cle]:
            connu.add(cle)
    if compris["duree"]:
        connu.add("temps")
    if compris["longueur"] or compris["longueur_precise"]:
        connu.add("longueur")
    questions = [question for cle, question in modele_action["questions"].items() if cle not in connu]
    for generique in GENERIQUES_QUESTIONS:
        if len(questions) >= 3:
            break
        # Pas de doublon : la question sur l'objectif existe peut-être déjà, sous une autre forme.
        if "objectif" in generique and "objectif" in modele_action["questions"]:
            continue
        questions.append(generique)
    return questions[:3]


def assembler_court(presentation, tache, regles, reponse, donnees_lignes):
    """La variante courte : elle doit toujours tenir dans les 500 caractères de la bibliothèque.
    On retire d'abord les règles, puis la phrase de réponse, puis le rôle."""
    fin = " ".join(f"{ligne}." for ligne in donnees_lignes)
    essais = [
        (2, True, True), (1, True, True), (0, True, True),
        (0, True, False), (0, False, True), (0, False, False),
    ]
    for nombre_de_regles, avec_role, avec_reponse in essais:
        morceaux = [presentation] if avec_role else []
        morceaux.append(tache)
        morceaux += regles[:nombre_de_regles]
        if avec_reponse and reponse:
            morceaux.append(reponse)
        if fin:
            morceaux.append(fin)
        texte = nettoyer_phrase(" ".join(morceaux))
        if len(texte) <= LONGUEUR_MAX_PUBLICATION:
            return texte
    return couper(texte, LONGUEUR_MAX_PUBLICATION)


def fabriquer_prompts(compris, graine):
    """Remplit les modèles de phrases et renvoie les 3 variantes (complet, court, interactif)."""
    categorie, action = compris["categorie"], compris["action"]
    modele_action = donnees.MODELES[categorie]["actions"][action]
    valeurs = preparer_valeurs(compris)

    def remplir(phrase):
        return nettoyer_phrase(phrase.format_map(valeurs))

    role = remplir(tirer(modele_action["role"], graine))
    outil = compris["outil"][0] if compris["outil"] else None
    if outil:
        role += f" qui maîtrise {outil}"
    tache = remplir(tirer(modele_action["taches"], graine))

    # Les règles : celles de la personne d'abord, puis des règles générales de la catégorie.
    regles = contraintes_de_la_personne(compris)
    regles_modele = [remplir(regle) for regle in modele_action["contraintes"]]
    regles_tirees = tirer_contraintes(regles_modele, 3, graine)
    regles_complet = regles_tirees + regles
    regles_court = (regles + regles_tirees)[:2]
    intro_role = tirer(INTRODUCTIONS_ROLE, graine)
    etiquettes = {nom: tirer(variantes_etiquette, graine) for nom, variantes_etiquette in ETIQUETTES.items()}

    # La forme de la réponse (+ le format demandé : tableau, liste...).
    reponse = remplir(modele_action["reponse"])
    if categorie == donnees.PHOTO and outil in donnees.OUTILS_GENERATEURS:
        reponse = f"Donne le prompt final à copier dans {outil}, puis 2 variantes."
    elif categorie == donnees.PHOTO and outil:
        reponse = f"Explique les réglages à appliquer dans {outil}, étape par étape (menus, outils, valeurs)."
    if compris["format"]:
        reponse += f" Présente la réponse {liste_francaise(compris['format'])}."
    reponse = nettoyer_phrase(reponse)

    donnees_lignes = list(modele_action["donnees"])
    verification = remplir(modele_action["verification"])

    # --- Variante 1 : complète et structurée ---
    lignes = [intro_role.format(role), "", f"{etiquettes['tache']} {tache}", "", etiquettes["regles"]]
    lignes += [f"- {regle}" for regle in regles_complet]
    lignes += ["", f"{etiquettes['format']} {reponse}"]
    if donnees_lignes:
        lignes += ["", "Données :"] + [f"- {ligne}" for ligne in donnees_lignes]
    lignes += [
        "",
        tirer(INTRODUCTIONS_VERIFICATION, graine).format(que(verification))
        + " Si une information essentielle manque, pose-moi d'abord une question.",
    ]
    complet = "\n".join(lignes)

    # --- Variante 2 : courte (toujours publiable) ---
    court = assembler_court(intro_role.format(role), tache, regles_court, reponse, donnees_lignes)

    # --- Variante 3 : interactive (l'IA pose d'abord des questions) ---
    questions = choisir_questions(compris, modele_action)
    lignes = [intro_role.format(role), "", f"Objectif : {tache}"]
    if donnees_lignes:
        lignes += ["", "Données :"] + [f"- {ligne}" for ligne in donnees_lignes]
    lignes += ["", "Avant de commencer, pose-moi ces 3 questions, une par une, et attends ma réponse à chacune :"]
    lignes += [f"{numero}. {question}" for numero, question in enumerate(questions, start=1)]
    lignes += ["", f"Quand tu as mes réponses, voici le format attendu : {reponse}"]
    interactif = "\n".join(lignes)

    prompts = []
    for cle, nom, texte in (
        ("complet", "Complet et structuré", complet),
        ("court", "Court", court),
        ("interactif", "Interactif", interactif),
    ):
        prompts.append({
            "cle": cle,
            "nom": nom,
            "texte": texte,
            "longueur": len(texte),
            "publiable": LONGUEUR_MIN_PUBLICATION <= len(texte) <= LONGUEUR_MAX_PUBLICATION,
        })
    return prompts, valeurs


def fabriquer_titre(compris, valeurs):
    """Un titre de 3 à 60 caractères pour la publication (modifiable par la personne)."""
    categorie, action = compris["categorie"], compris["action"]
    langages = compris["langage"]
    base = donnees.TITRES[categorie][action].format(
        type_court=valeurs["type_court"],
        langage=langages[0] if langages else "",
    )
    if compris["plateforme"] and categorie in (donnees.CONTENU, donnees.COMMERCE):
        base += " " + compris["plateforme"][0]
    base = nettoyer_phrase(base)
    sujet = compris["sujet"]
    if categorie == donnees.TEXTE:
        # Pour un texte à traiter, le plus parlant est le type de texte : "Résumé : compte rendu de réunion".
        objet = re.sub(r"^(un|une|des)\s+", "", compris["type"] or "")
        if compris["complement_type"]:
            objet += " " + compris["complement_type"]
        sujet = ", ".join(partie for partie in (objet, sujet) if partie)
    if not sujet:
        return couper(base, LONGUEUR_MAX_TITRE)
    place = LONGUEUR_MAX_TITRE - len(base) - 3
    if place < 8:
        return couper(base, LONGUEUR_MAX_TITRE)
    return f"{base} : {couper(sujet, place)}"


def fabriquer_tags(compris, valeurs):
    """Jusqu'à 8 mots-clés (2 à 30 caractères) pour retrouver le prompt dans la bibliothèque."""
    tags = []

    def ajouter(tag):
        tag = tag.strip().lower()
        if 2 <= len(tag) <= 30 and tag not in tags:
            tags.append(tag)

    ajouter(CATEGORIE_COURTE[compris["categorie"]])
    for cle in ("plateforme", "langage", "outil", "style"):
        for valeur in compris[cle]:
            ajouter(valeur)
    if compris["type"]:
        ajouter(valeurs["type_court"])
    ajoutes = 0
    for mot in re.findall(r"[^\W\d_]{4,}", compris["sujet"].lower()):
        if canonique(mot) not in donnees.MOTS_VIDES and ajoutes < 2:
            ajouter(mot)
            ajoutes += 1
    return tags[:NB_MAX_TAGS]


def lister_ce_qui_est_compris(compris, valeurs):
    """La liste des "puces" affichées sous la saisie : ce que le générateur a retenu."""
    entrees = []

    def ajouter(cle, etiquette, valeur):
        if valeur:
            entrees.append({"cle": cle, "etiquette": etiquette, "valeur": valeur})

    ajouter("action", "Action", donnees.ACTIONS_LIBELLES.get(compris["action"], compris["action"]))
    if compris["type"]:
        ajouter("type", "Type", valeurs["type_court"])
    ajouter("sujet", "Sujet", compris["sujet"])
    ajouter("ton", "Ton", liste_de_tons(compris["ton"]))
    ajouter("public", "Public", liste_francaise(liste_des_publics(compris)))
    ajouter("format", "Format", liste_francaise(compris["format"]))
    if compris["longueur_precise"]:
        ajouter("longueur", "Longueur", "{} {}".format(*compris["longueur_precise"]))
    elif compris["longueur"]:
        ajouter("longueur", "Longueur", donnees.LONGUEURS_LIBELLES[compris["longueur"]])
    if compris["quantite"]:
        ajouter("quantite", "Quantité", "{} {}".format(*compris["quantite"]))
    ajouter("duree", "Durée", " et ".join("{} {}".format(*duree) for duree in compris["duree"]) + (" " + compris["rythme"] if compris["rythme"] and compris["duree"] else ""))
    ajouter("langage", "Langage", liste_francaise(compris["langage"]))
    ajouter("plateforme", "Plateforme", liste_francaise(compris["plateforme"]))
    ajouter("outil", "Outil", liste_francaise(compris["outil"]))
    ajouter("style", "Style", liste_francaise(compris["style"]))
    ajouter("lumiere", "Lumière", liste_francaise(compris["lumiere"]))
    ajouter("ratio", "Format d'image", liste_francaise(compris["ratio"]))
    ajouter("langue", "Langue", " → ".join(compris["langue"]))
    return entrees


def fabriquer_conseils(compris):
    """Des pistes pour affiner : ce qui manque dans les mots-clés (4 conseils au maximum)."""
    categorie = compris["categorie"]
    conseils = []
    if not compris["categorie_devinee"] and not compris.get("categorie_choisie"):
        conseils.append(
            f"Aucun mot de mon vocabulaire ne m'a indiqué la catégorie : j'ai pris « {categorie} ». "
            "Tu peux la changer dans « Affiner »."
        )
    if not compris["sujet"] and categorie != donnees.TEXTE:
        conseils.append("Ajoute le sujet précis, par exemple « poulet au citron » ou « boucle for qui ne s'arrête pas ».")
    if categorie in (donnees.CONTENU, donnees.COMMERCE):
        if not compris["public"] and not compris["public_libre"] and not compris["age"]:
            conseils.append("Précise le public visé : étudiants, clients, débutants, parents…")
        if not compris["ton"]:
            conseils.append("Donne un ton : drôle, professionnel, chaleureux, inspirant…")
        if not compris["plateforme"]:
            conseils.append("Indique la plateforme : Instagram, LinkedIn, TikTok, Facebook…")
    if categorie == donnees.CODE and not compris["langage"]:
        conseils.append("Précise le langage ou le framework : Python, JavaScript, Flask, SQL…")
    if categorie == donnees.PHOTO:
        if not compris["outil"]:
            conseils.append("Cite l'outil (Midjourney, DALL·E, Photoshop, Canva…) pour un prompt adapté.")
        if not compris["style"]:
            conseils.append("Ajoute un style : aquarelle, photoréaliste, minimaliste, vintage…")
    if categorie == donnees.TEXTE and not compris["type"]:
        conseils.append("Dis de quel type de texte il s'agit : e-mail, article, CV, rapport…")
    if categorie == donnees.EDUCATION:
        if compris["action"] != "planifier" and not compris["public"] and not compris["public_libre"] and not compris["age"]:
            conseils.append("Précise ton niveau : collégiens, lycéens, étudiants, débutants…")
        if compris["action"] == "planifier" and not compris["duree"]:
            conseils.append("Indique le temps dont tu disposes : « 3 heures », « 2 semaines »…")
        if compris["action"] == "interroger" and not compris["quantite"]:
            conseils.append("Indique le nombre de questions : « 10 questions ».")
    longueur_utile = categorie in (donnees.CONTENU, donnees.COMMERCE) or compris["action"] in (
        "resumer", "reformuler", "simplifier", "expliquer",
    )
    if longueur_utile and not compris["longueur"] and not compris["longueur_precise"]:
        conseils.append("Indique une longueur : « court », « détaillé » ou « 100 mots ».")
    return conseils[:4]


def generer(texte, forcer=None, graine=0):
    """La fonction principale : mots-clés -> tout ce que renvoie l'API."""
    forcer = forcer or {}
    compris = comprendre(texte, forcer)
    compris["categorie_choisie"] = bool(forcer.get("categorie"))
    prompts, valeurs = fabriquer_prompts(compris, graine)
    a_remplir = []
    for crochets in re.findall(r"\[[^\]\n]+\]", prompts[0]["texte"]):
        if crochets not in a_remplir:
            a_remplir.append(crochets)
    return {
        "categorie": compris["categorie"],
        "categorie_devinee": compris["categorie_devinee"],
        "compris": lister_ce_qui_est_compris(compris, valeurs),
        "prompts": prompts,
        "titre": fabriquer_titre(compris, valeurs),
        "tags": fabriquer_tags(compris, valeurs),
        "conseils": fabriquer_conseils(compris),
        "a_remplir": a_remplir,
        "graine": graine,
    }


# ============================================================
# 6. Les pages et l'API
# ============================================================
HISTORIQUE_DEMANDES = {}


def trop_de_demandes(membre):
    """Vrai si ce membre dépasse DEMANDES_PAR_MINUTE demandes sur la dernière minute."""
    maintenant = time.monotonic()
    file = HISTORIQUE_DEMANDES.setdefault(membre, deque())
    while file and file[0] < maintenant - 60:
        file.popleft()
    if len(file) >= DEMANDES_PAR_MINUTE:
        return True
    file.append(maintenant)
    if len(HISTORIQUE_DEMANDES) > 5000:
        for ancienne in [cle for cle, valeur in HISTORIQUE_DEMANDES.items() if not valeur]:
            del HISTORIQUE_DEMANDES[ancienne]
    return False


@generateur.get("/generateur")
def page_generateur():
    # Réservé aux membres, comme la bibliothèque : un visiteur est renvoyé vers la connexion.
    if "utilisateur_id" not in session:
        return redirect("/connexion")
    return render_template(
        "generateur.html",
        categories=donnees.CATEGORIES,
        tons=list(donnees.TONS),
        publics=list(donnees.PUBLICS),
        formats=list(donnees.FORMATS),
        longueurs=[(cle, donnees.LONGUEURS_LIBELLES[cle]) for cle in donnees.LONGUEURS],
        exemples=donnees.EXEMPLES,
    )


def lire_choix(donnees_json, cle, autorises):
    """Lit un choix de "Affiner" : "" (automatique) ou une valeur connue. Lève ValueError sinon."""
    valeur = donnees_json.get(cle, "")
    if valeur in (None, ""):
        return ""
    if not isinstance(valeur, str) or valeur not in autorises:
        raise ValueError(cle)
    return valeur


@generateur.post("/api/generateur")
def api_generateur():
    if "utilisateur_id" not in session:
        return jsonify({"erreur": "Connecte-toi pour continuer."}), 401

    donnees_json = request.get_json(silent=True)
    if not isinstance(donnees_json, dict):
        return jsonify({"erreur": "Données invalides."}), 400

    texte = donnees_json.get("mots_cles")
    texte = texte.strip() if isinstance(texte, str) else ""
    if not texte or not MOT.search(texte):
        return jsonify({"erreur": "Écris au moins un mot-clé."}), 400
    if len(texte) > LONGUEUR_MAX_SAISIE:
        return jsonify({"erreur": f"Reste sous {LONGUEUR_MAX_SAISIE} caractères : quelques mots suffisent."}), 400

    try:
        forcer = {
            "categorie": lire_choix(donnees_json, "categorie", donnees.CATEGORIES),
            "ton": lire_choix(donnees_json, "ton", donnees.TONS),
            "public": lire_choix(donnees_json, "public", donnees.PUBLICS),
            "format": lire_choix(donnees_json, "format", donnees.FORMATS),
            "longueur": lire_choix(donnees_json, "longueur", donnees.LONGUEURS),
        }
    except ValueError:
        return jsonify({"erreur": "Un des choix d'affinage est inconnu."}), 400

    graine = donnees_json.get("graine", 0)
    if not isinstance(graine, int) or isinstance(graine, bool) or not 0 <= graine <= 9999:
        return jsonify({"erreur": "Données invalides."}), 400

    if trop_de_demandes(session["utilisateur_id"]):
        return jsonify({"erreur": "Trop de demandes : patiente une minute avant de réessayer."}), 429

    return jsonify(generer(texte, forcer, graine))


# ============================================================
# 7. Branchement sur l'application (deux lignes dans app.py)
# ============================================================
def enregistrer_generateur(application):
    """Ajoute la page /generateur et l'API /api/generateur à l'application Flask."""
    application.register_blueprint(generateur)
    