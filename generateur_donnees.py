"""PromptHub : le vocabulaire et les modèles du générateur de prompts (voir generateur.py).

Ce fichier ne contient que des listes et des phrases à trous. Pour apprendre un nouveau
mot au générateur, ou pour changer une formulation, il suffit de modifier une ligne ici :
la logique, elle, reste dans generateur.py.

Règles d'écriture du vocabulaire :
- les mots-clés sont en minuscules et SANS accents (le générateur compare ainsi "débutant",
    "debutant" et "Débutants" sans distinction) ;
- un mot composé s'écrit avec des tirets bas : "fiche_produit", "pas_a_pas" ;
- le pluriel est géré tout seul ("etudiant" reconnaît aussi "étudiants"), et un mot de 5
    lettres ou plus reconnaît aussi ses terminaisons ("redig" reconnaît "rédiger", "rédigez").
"""

# ============================================================
# 1. Les catégories (mêmes noms que CATEGORIES dans app.py : ne pas les changer ici seul)
# ============================================================
CONTENU = "Création de contenu"
PHOTO = "Éditeurs de photo (IA)"
TEXTE = "Analyse, correction, résumé et restructuration de texte"
CODE = "Code et programmation / Dev Web"
COMMERCE = "Tout pour le e-commerce et le marketing"
EDUCATION = "Éducation et organisation"

CATEGORIES = [CONTENU, PHOTO, TEXTE, CODE, COMMERCE, EDUCATION]

# Catégorie choisie quand les mots-clés ne donnent aucun indice.
CATEGORIE_PAR_DEFAUT = CONTENU


# ============================================================
# 2. Indices pour deviner la catégorie : mot -> poids (1 = faible, 3 = très parlant)
# ============================================================
INDICES_CATEGORIE = {
    CONTENU: {
        "post": 2, "publication": 2, "article": 2, "blog": 3, "blogue": 3, "newsletter": 1,
        "video": 2, "script": 1, "legende": 3, "caption": 3, "histoire": 2, "conte": 3,
        "recit": 2, "nouvelle": 1, "poeme": 3, "poesie": 3, "discours": 3, "podcast": 3,
        "titre": 2, "accroche": 2, "storytelling": 3, "hashtag": 3, "carrousel": 3, "thread": 3,
        "contenu": 2, "reseaux_sociaux": 3, "chanson": 2, "paroles": 2, "scenario": 2,
        "rediger": 1, "redaction": 1, "ecrire": 1,
    },
    PHOTO: {
        "photo": 3, "photos": 3, "image": 3, "images": 3, "retouche": 4, "portrait": 2,
        "paysage": 1, "arriere-plan": 3, "arriere_plan": 3, "fond": 1, "illustration": 3,
        "dessin": 2, "affiche": 1, "lumiere": 2, "eclairage": 2, "filtre": 2, "flou": 2,
        "wallpaper": 3, "avatar": 2, "fond_d_ecran": 3, "pixel": 2, "montage": 2,
        "mariage": 1, "selfie": 3, "cliche": 2,
    },
    TEXTE: {
        "texte": 3, "document": 2, "paragraphe": 3, "rapport": 2, "memoire": 2,
        "dissertation": 3, "lettre": 2, "cv": 3, "relire": 3, "relecture": 3,
        "orthographe": 4, "grammaire": 4, "conjugaison": 4, "plagiat": 3, "synthese": 3,
        "compte_rendu": 3, "cours": 1, "fautes": 3, "ponctuation": 3,
    },
    CODE: {
        "code": 3, "programmation": 3, "programme": 2, "bug": 4, "debug": 4, "erreur": 2,
        "exception": 3, "fonction": 2, "classe": 1, "algorithme": 3, "api": 3, "requete": 2,
        "base_de_donnees": 3, "bdd": 3, "frontend": 3, "backend": 3, "regex": 4, "variable": 2,
        "boucle": 2, "tableau": 1, "serveur": 2, "framework": 3, "bibliotheque": 1,
        "dev": 2, "developpeur": 2, "developpement": 2, "application": 1, "site_web": 2,
        "navigateur": 2, "terminal": 2, "compiler": 3, "compilation": 3,
    },
    COMMERCE: {
        "produit": 3, "produits": 3, "vente": 3, "vendre": 3, "boutique": 3, "e-commerce": 4,
        "ecommerce": 4, "shopify": 4, "client": 2, "clients": 2, "promo": 3, "promotion": 3,
        "soldes": 3, "campagne": 3, "publicite": 3, "pub": 2, "annonce": 2, "marketing": 3,
        "seo": 4, "referencement": 4, "conversion": 3, "panier": 3, "prix": 2, "marque": 2,
        "lancement": 2, "funnel": 3, "fidelisation": 3, "offre": 2, "slogan": 3, "persona": 3,
        "amazon": 3, "etsy": 3, "dropshipping": 4, "catalogue": 3, "fiche_produit": 4,
        "commerce": 3, "entreprise": 1, "startup": 1, "prospect": 3, "b2b": 3, "b2c": 3,
        "promotionnel": 3, "promotionnelle": 3,
    },
    EDUCATION: {
        "revision": 3, "examen": 3, "exam": 3, "concours": 3, "devoir": 2, "exercice": 2,
        "lecon": 3, "apprentissage": 3, "etude": 2, "scolaire": 3, "soutien_scolaire": 4,
        "prof_particulier": 4, "cours_particulier": 4, "tuteur": 3, "pedagogie": 3,
        "memoriser": 3, "mnemotechnique": 4, "flashcards": 4, "quiz": 3, "qcm": 3,
        "planning": 3, "emploi_du_temps": 4, "agenda": 3, "organisation": 3, "organiser": 3,
        "planifier": 3, "productivite": 3, "to-do": 3, "todo": 3, "priorites": 3,
        "habitudes": 3, "routine": 3, "journee": 2, "semaine": 1, "objectifs": 2,
        "fiche_de_revision": 4, "bac": 3, "ecole": 2, "universite": 2,
    },
}

# Poids que chaque action détectée apporte aux catégories (voir ACTIONS_MOTS plus bas).
POIDS_ACTION = {
    "deboguer": {CODE: 4},
    "optimiser": {CODE: 2, COMMERCE: 1},
    "tester": {CODE: 3},
    "refactoriser": {CODE: 4},
    "documenter": {CODE: 3},
    "convertir": {CODE: 2},
    "expliquer": {CODE: 1, TEXTE: 1, EDUCATION: 2},
    "retoucher": {PHOTO: 4},
    "restaurer": {PHOTO: 3},
    "arriere_plan": {PHOTO: 4},
    "corriger": {TEXTE: 6},
    "resumer": {TEXTE: 7},
    "reformuler": {TEXTE: 7},
    "traduire": {TEXTE: 7},
    "restructurer": {TEXTE: 7},
    "analyser": {TEXTE: 3},
    "simplifier": {TEXTE: 2},
    "ameliorer": {TEXTE: 1},
    "vendre": {COMMERCE: 4},
    "idees": {CONTENU: 1, COMMERCE: 1},
    "rediger": {CONTENU: 1},
    "creer": {CONTENU: 1},
    "planifier": {EDUCATION: 6},
    "reviser": {EDUCATION: 6},
    "interroger": {EDUCATION: 6},
}

# Ces catégories "disent" déjà de quoi on parle : les mots qui les annoncent ne font pas
# partie du sujet (dans "photo, coucher de soleil", le sujet est seulement "coucher de soleil").
MOTS_DE_CATEGORIE_A_RETIRER = {
    CONTENU: ["contenu", "reseaux_sociaux"],
    PHOTO: ["photo", "photos", "image", "images", "cliche"],
    TEXTE: ["texte", "textes"],
    CODE: ["code", "programme", "programmation"],
    COMMERCE: ["marketing", "e-commerce", "ecommerce", "commerce"],
    EDUCATION: ["education", "organisation", "scolaire", "soutien", "niveau"],
}


# ============================================================
# 3. Le vocabulaire des détails : "ce qui est écrit" -> "ce qui sera dit dans le prompt"
#    Chaque entrée : texte final : [mots-clés qui le déclenchent]
# ============================================================

# --- Les actions (ce que la personne veut faire) ---
ACTIONS_MOTS = {
    "rediger": ["rediger", "redig", "redaction", "ecrire", "ecris", "ecrivez", "ecriture"],
    "creer": ["creer", "creation", "generer", "genere", "produire", "inventer", "concevoir", "coder", "programmer"],
    "corriger": ["corriger", "correction", "corrige", "orthographe", "grammaire", "relire", "relecture", "fautes"],
    "resumer": ["resumer", "resume", "synthetiser", "synthese", "condenser"],
    "reformuler": ["reformuler", "reecrire", "paraphraser", "paraphrase", "reformulation"],
    "traduire": ["traduire", "traduction", "traduis", "translate"],
    "restructurer": ["restructurer", "reorganiser", "structurer", "restructuration", "reordonner"],
    "analyser": ["analyser", "analyse", "critiquer", "critique", "evaluer", "evaluation", "audit"],
    "expliquer": ["expliquer", "explication", "explique", "comprendre", "vulgariser", "apprendre", "enseigner", "initier", "initiation", "prof_particulier", "cours_particulier"],
    "simplifier": ["simplifier", "simplifie", "simplification"],
    "deboguer": ["deboguer", "debugger", "debug", "bug", "bugs", "depanner"],
    "optimiser": ["optimiser", "optimisation", "accelerer"],
    "tester": ["tester", "tests", "test", "test_unitaire", "tests_unitaires"],
    "refactoriser": ["refactoriser", "refactor", "refactoring", "nettoyer"],
    "documenter": ["documenter", "documentation", "commenter", "commentaires"],
    "convertir": ["convertir", "migrer", "porter", "conversion", "traduire_code"],
    "retoucher": ["retoucher", "retouche", "retouches", "editer", "ameliorer_photo"],
    "restaurer": ["restaurer", "restauration", "colorier", "colorisation", "colorise"],
    "arriere_plan": ["arriere-plan", "arriere_plan", "supprimer_fond", "changer_fond", "detourer", "detourage"],
    "idees": ["idee", "idees", "brainstorm", "brainstorming", "inspiration", "suggestions"],
    "vendre": ["vendre", "promouvoir", "promotion", "booster", "convertir_clients"],
    "ameliorer": ["ameliorer", "amelioration", "ameliore", "peaufiner", "polir"],
    "planifier": ["planifier", "planification", "planning", "organiser", "organisation", "emploi_du_temps", "agenda", "to-do", "todo"],
    "reviser": ["reviser", "revision", "memoriser", "retenir", "fiche_de_revision", "flashcards", "mnemotechnique"],
    "interroger": ["quiz", "qcm", "interroger", "interrogation", "questionnaire"],
}

ACTIONS_LIBELLES = {
    "rediger": "Rédiger", "creer": "Créer", "corriger": "Corriger", "resumer": "Résumer",
    "reformuler": "Reformuler", "traduire": "Traduire", "restructurer": "Restructurer",
    "analyser": "Analyser", "expliquer": "Expliquer", "simplifier": "Simplifier",
    "deboguer": "Déboguer", "optimiser": "Optimiser", "tester": "Tester",
    "refactoriser": "Refactoriser", "documenter": "Documenter", "convertir": "Convertir",
    "retoucher": "Retoucher", "restaurer": "Restaurer", "arriere_plan": "Changer l'arrière-plan",
    "idees": "Trouver des idées", "vendre": "Vendre", "ameliorer": "Améliorer",
    "generer": "Générer une image", "planifier": "Planifier", "reviser": "Réviser", "interroger": "Interroger",
}

# --- Le ton ---
TONS = {
    "professionnel et crédible": ["professionnel", "professionnelle", "formel", "serieux", "corporate", "institutionnel"],
    "chaleureux et décontracté": ["amical", "decontracte", "chaleureux", "cool", "sympa", "familier", "convivial"],
    "humoristique": ["drole", "humour", "humoristique", "fun", "ludique", "amusant", "rigolo"],
    "inspirant et motivant": ["inspirant", "motivant", "encourageant", "positif"],
    "pédagogique et simple": ["pedagogique", "simple", "clair", "accessible", "facile", "vulgarise"],
    "persuasif et percutant": ["persuasif", "vendeur", "percutant", "impactant", "convaincant", "accrocheur"],
    "élégant et haut de gamme": ["luxe", "elegant", "premium", "raffine", "haut_de_gamme"],
    "bienveillant et rassurant": ["bienveillant", "rassurant", "empathique", "doux"],
    "poétique": ["poetique", "lyrique"],
    "dynamique et énergique": ["dynamique", "energique", "enthousiaste"],
    "direct et sans détour": ["direct", "sobre", "franc"],
}

# --- Le public visé (le texte final suit "pour") ---
PUBLICS = {
    "des débutants": ["debutant", "novice", "initie", "beginner"],
    "des collégiens": ["collegien"],
    "des lycéens": ["lyceen"],
    "des étudiants": ["etudiant", "eleve", "universitaire"],
    "des enfants": ["enfant", "kids", "petits"],
    "des adolescents": ["ado", "adolescent", "teenager"],
    "des parents": ["parent", "maman", "papa"],
    "des seniors": ["senior", "retraite", "personnes_agees"],
    "des professionnels": ["pro", "pros", "cadre", "salarie", "employe"],
    "des entrepreneurs": ["entrepreneur", "fondateur", "startup"],
    "des clients": ["client", "acheteur", "consommateur", "prospect"],
    "des développeurs": ["developpeur", "dev", "programmeur", "codeur"],
    "des freelances": ["freelance", "independant"],
    "des dirigeants de PME": ["pme", "tpe", "dirigeant"],
    "des créateurs de contenu": ["createur", "influenceur", "youtubeur", "blogueur", "streamer"],
    "des enseignants": ["enseignant", "professeur", "prof", "formateur"],
    "des recruteurs": ["recruteur", "rh"],
    "des femmes": ["femme"],
    "des jeunes": ["jeune"],
    "le grand public": ["grand_public", "tout_public"],
    "des experts": ["expert", "specialiste"],
    "des voyageurs": ["voyageur", "touriste"],
}

# --- Le format de la réponse (le texte final suit "Présente la réponse") ---
FORMATS = {
    "sous forme de liste à puces": ["puces", "bullet", "liste_a_puces", "en_liste"],
    "en étapes numérotées": ["etape", "etapes", "pas_a_pas", "tutoriel", "guide", "procedure"],
    "sous forme de tableau": ["tableau", "comparatif"],
    "sous forme de checklist": ["checklist", "check-list"],
    "sous forme de plan détaillé": ["plan", "sommaire"],
    "sous forme de quiz": ["quiz", "qcm"],
    "sous forme de dialogue": ["dialogue", "conversation"],
    "avec des exemples concrets": ["exemple", "exemples", "cas_pratique"],
    "avec une analogie du quotidien": ["analogie", "metaphore"],
    "sous forme de FAQ": ["faq"],
    "en JSON": ["json"],
    "en Markdown": ["markdown"],
}

# --- La longueur souhaitée ---
LONGUEURS = {
    "court": ["court", "courte", "bref", "breve", "concis", "concise", "rapide", "express", "minute"],
    "moyen": ["moyen", "moyenne"],
    "long": ["detaille", "detaillee", "complet", "complete", "approfondi", "approfondie", "long", "longue", "exhaustif"],
}

LONGUEURS_LIBELLES = {"court": "Court", "moyen": "Moyen", "long": "Détaillé"}

# Ce que chaque longueur devient dans le prompt, selon le type de réponse.
LONGUEURS_TEXTE = {
    "court": "Reste bref : 100 mots maximum.",
    "moyen": "Vise une longueur moyenne : 200 à 300 mots.",
    "long": "Sois détaillé et approfondi : 500 mots environ, avec des sous-parties.",
}

# --- Les langages et outils de programmation ---
LANGAGES = {
    "Python": ["python", "py"],
    "JavaScript": ["javascript", "js"],
    "TypeScript": ["typescript", "ts"],
    "Java": ["java"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3"],
    "SQL": ["sql"],
    "SQLite": ["sqlite"],
    "MySQL": ["mysql"],
    "PostgreSQL": ["postgresql", "postgres"],
    "PHP": ["php"],
    "C#": ["c#", "csharp"],
    "C++": ["c++", "cpp"],
    "Bash": ["bash", "shell"],
    "Flask": ["flask"],
    "Django": ["django"],
    "React": ["react"],
    "Vue.js": ["vue", "vuejs"],
    "Node.js": ["node", "nodejs", "node.js"],
    "Git": ["git", "github"],
}

# Le cadre de tests le plus courant de chaque langage (pour les tests unitaires).
CADRES_DE_TEST = {
    "Python": "pytest",
    "JavaScript": "Jest",
    "TypeScript": "Jest",
    "Java": "JUnit",
    "PHP": "PHPUnit",
    "C#": "xUnit",
    "Flask": "pytest",
    "Django": "le cadre de tests de Django",
    "React": "Jest et React Testing Library",
    "Node.js": "Jest",
}

# --- Les réseaux sociaux : ce que chacun demande au contenu ---
PLATEFORMES = {
    "Instagram": ["instagram", "insta", "reel", "reels"],
    "LinkedIn": ["linkedin"],
    "TikTok": ["tiktok"],
    "Facebook": ["facebook"],
    "YouTube": ["youtube"],
    "X (Twitter)": ["twitter", "tweet", "tweets"],
    "WhatsApp": ["whatsapp"],
    "Pinterest": ["pinterest"],
    "Snapchat": ["snapchat"],
}

CONSEILS_PLATEFORME = {
    "Instagram": "Place l'accroche dans la première ligne et termine par 5 à 8 hashtags pertinents.",
    "LinkedIn": "Écris des paragraphes courts, garde un ton professionnel et termine par une question pour lancer la discussion.",
    "TikTok": "Capte l'attention dans les 3 premières secondes et garde un rythme rapide.",
    "Facebook": "Parle de façon conviviale et invite les lecteurs à réagir ou à partager.",
    "YouTube": "Propose un titre accrocheur, une description claire et, si utile, des chapitres.",
    "X (Twitter)": "Reste sous 280 caractères et va droit au but.",
    "WhatsApp": "Écris un message court, chaleureux et facile à transférer.",
    "Pinterest": "Rédige un titre clair avec des mots-clés, et une description qui donne envie d'enregistrer l'épingle.",
    "Snapchat": "Utilise un message très court, visuel et spontané.",
}

# --- Les outils d'images ---
OUTILS_IMAGE = {
    "Midjourney": ["midjourney"],
    "DALL·E": ["dall-e", "dalle", "dall_e"],
    "Stable Diffusion": ["stable_diffusion", "stablediffusion"],
    "Adobe Firefly": ["firefly"],
    "Photoshop": ["photoshop"],
    "Lightroom": ["lightroom"],
    "Canva": ["canva"],
    "GIMP": ["gimp"],
}

# Ces outils créent l'image à partir d'un texte (le prompt est alors écrit en anglais) ;
# les autres sont des logiciels dont on suit les réglages étape par étape.
OUTILS_GENERATEURS = ["Midjourney", "DALL·E", "Stable Diffusion", "Adobe Firefly"]

STYLES_IMAGE = {
    "photoréaliste": ["realiste", "photorealiste", "hyperrealiste", "photoreal"],
    "cinématographique": ["cinematique", "cinematographique", "cinema"],
    "aquarelle": ["aquarelle"],
    "minimaliste": ["minimaliste", "epure"],
    "cyberpunk": ["cyberpunk"],
    "vintage": ["vintage", "retro", "argentique"],
    "illustration 3D": ["3d", "pixar"],
    "anime": ["anime", "manga"],
    "peinture à l'huile": ["huile"],
    "noir et blanc": ["noir_et_blanc", "monochrome"],
    "pastel": ["pastel"],
    "futuriste": ["futuriste", "science-fiction", "scifi"],
    "dessin au crayon": ["crayon", "croquis"],
    "fantastique": ["fantasy", "fantastique", "magique"],
}

LUMIERES_IMAGE = {
    "lumière dorée de fin de journée": ["golden_hour", "doree", "lumiere_doree"],
    "éclairage de studio": ["studio"],
    "contre-jour": ["contre-jour", "contrejour"],
    "néons colorés": ["neons", "neon"],
    "ambiance sombre et dramatique": ["dramatique", "sombre"],
    "lumière naturelle douce": ["naturelle", "lumiere_naturelle"],
}

RATIOS_IMAGE = {
    "1:1 (carré)": ["carre"],
    "9:16 (vertical)": ["vertical", "story", "stories"],
    "16:9 (horizontal)": ["horizontal", "paysage_large", "banniere"],
}

# --- Les langues de traduction ---
LANGUES = {
    "anglais": ["anglais", "english"],
    "français": ["francais", "french"],
    "espagnol": ["espagnol", "spanish"],
    "allemand": ["allemand", "german"],
    "portugais": ["portugais"],
    "italien": ["italien"],
    "arabe": ["arabe"],
    "chinois": ["chinois", "mandarin"],
}

# --- Les nombres ("5 idées", "100 mots") ---
# Ces unités fixent une LONGUEUR ...
UNITES_LONGUEUR = {
    "mot": "mots", "ligne": "lignes", "caractere": "caractères", "phrase": "phrases",
    "paragraphe": "paragraphes", "slide": "slides", "diapo": "diapositives", "diapositive": "diapositives",
    "minute": "minutes",
}
# ... celles-ci un NOMBRE D'ÉLÉMENTS à produire.
UNITES_NOMBRE = {
    "idee": "idées", "titre": "titres", "hashtag": "hashtags", "variante": "variantes",
    "exemple": "exemples", "slogan": "slogans", "question": "questions", "etape": "étapes",
    "point": "points", "astuce": "astuces", "conseil": "conseils", "exercice": "exercices",
    "fiche": "fiches",
}


# ... et celles-ci un ÂGE ("enfants de 5 ans").
UNITES_AGE = {"an": "ans"}

# ... et celles-ci une DURÉE ("2 semaines", "3 heures") : retenue seulement pour la catégorie
# "Éducation et organisation" (un planning a besoin de savoir combien de temps on a).
UNITES_DUREE = {"heure": "heures", "jour": "jours", "semaine": "semaines", "mois": "mois"}


# ============================================================
# 4. Le type de livrable propre à chaque catégorie
#    Chaque entrée : texte final : [mots-clés]
# ============================================================
TYPES_CONTENU = {
    "un post": ["post", "publication", "statut"],
    "un article de blog": ["article", "blog", "blogue"],
    "une newsletter": ["newsletter"],
    "un script vidéo": ["script", "video"],
    "une légende": ["legende", "caption"],
    "une histoire courte": ["histoire", "conte", "recit", "nouvelle"],
    "un poème": ["poeme", "poesie"],
    "un discours": ["discours", "allocution"],
    "une série de titres accrocheurs": ["titre", "accroche"],
    "un thread": ["thread"],
    "un carrousel": ["carrousel"],
    "un épisode de podcast": ["podcast"],
    "un e-mail": ["email", "e-mail", "mail", "courriel"],
    "une description": ["description"],
    "un scénario": ["scenario"],
    "des paroles de chanson": ["chanson", "paroles"],
    "une lettre de motivation": ["lettre_de_motivation"],
    "une lettre": ["lettre"],
    "un CV": ["cv"],
    "un rapport": ["rapport"],
    "une dissertation": ["dissertation"],
    "un mémoire": ["memoire"],
    "un compte rendu": ["compte_rendu"],
}

# Pour le texte à traiter : (article indéfini, démonstratif)
TYPES_TEXTE = {
    "un e-mail": (["email", "e-mail", "mail", "courriel"], "cet e-mail"),
    "une lettre de motivation": (["lettre_de_motivation"], "cette lettre de motivation"),
    "une lettre": (["lettre"], "cette lettre"),
    "un CV": (["cv"], "ce CV"),
    "un rapport": (["rapport"], "ce rapport"),
    "un mémoire": (["memoire"], "ce mémoire"),
    "une dissertation": (["dissertation", "essai"], "cette dissertation"),
    "un article": (["article"], "cet article"),
    "un paragraphe": (["paragraphe"], "ce paragraphe"),
    "un discours": (["discours"], "ce discours"),
    "un message": (["message", "sms"], "ce message"),
    "un contrat": (["contrat"], "ce contrat"),
    "un compte rendu": (["compte_rendu"], "ce compte rendu"),
    "un poème": (["poeme", "poesie"], "ce poème"),
    "une histoire": (["histoire", "conte", "recit", "nouvelle"], "cette histoire"),
    "une chanson": (["chanson", "paroles"], "cette chanson"),
    "un post": (["post", "publication", "statut"], "ce post"),
    "une description": (["description"], "cette description"),
    "un script": (["script"], "ce script"),
    "une légende": (["legende", "caption"], "cette légende"),
    "une fiche produit": (["fiche_produit"], "cette fiche produit"),
}

TYPES_CODE = {
    "une fonction": ["fonction"],
    "une classe": ["classe"],
    "un script": ["script"],
    "une API": ["api"],
    "une requête": ["requete"],
    "un composant": ["composant"],
    "un formulaire": ["formulaire"],
    "un algorithme": ["algorithme"],
    "une expression régulière": ["regex", "expression_reguliere"],
    "une page web": ["page", "site_web"],
    "une application": ["application", "app"],
}

# Pour le commerce : type -> (mots-clés, ce que la réponse doit contenir)
TYPES_COMMERCE = {
    "une fiche produit": (
        ["fiche_produit", "fiche", "description_produit"],
        "un titre accrocheur, une description courte de 2 phrases, 5 bénéfices en liste et un appel à l'action",
    ),
    "un e-mail promotionnel": (
        ["email", "e-mail", "mail", "newsletter", "courriel"],
        "3 propositions d'objet, puis le corps de l'e-mail avec un appel à l'action clair",
    ),
    "une annonce publicitaire": (
        ["annonce", "publicite", "pub", "ads"],
        "3 variantes : un titre de 30 caractères maximum et un texte de 90 caractères maximum",
    ),
    "une série de slogans": (
        ["slogan", "tagline"],
        "10 slogans de 8 mots maximum, classés du plus sobre au plus audacieux",
    ),
    "une campagne marketing": (
        ["campagne"],
        "un plan en 4 parties : message clé, canaux, calendrier sur 4 semaines et indicateurs de réussite",
    ),
    "un texte optimisé pour le référencement (SEO)": (
        ["seo", "referencement"],
        "un titre de 60 caractères maximum, une méta-description de 155 caractères maximum et le texte",
    ),
    "un plan de lancement": (
        ["lancement", "strategie", "plan_de_lancement", "plan_marketing", "plan_de_communication"],
        "un calendrier semaine par semaine, avec les actions, les canaux et un objectif chiffré",
    ),
    "un argumentaire de vente": (
        ["pitch", "argumentaire"],
        "l'accroche, les 3 arguments clés, les réponses aux objections courantes et la conclusion",
    ),
}

# Pour l'éducation et l'organisation : type -> mots-clés. Un type qui contient déjà l'idée
# d'une action (un quiz, une fiche de révision, un planning) la déclenche aussi tout seul.
TYPES_EDUCATION = {
    "un plan de journée": ["plan_de_journee", "planning_de_journee", "programme_de_la_journee", "journee_type"],
    "un planning de la semaine": ["planning_de_la_semaine", "plan_de_la_semaine", "planning_hebdomadaire", "emploi_du_temps"],
    "un planning de révision": ["planning_de_revision", "plan_de_revision", "programme_de_revision", "calendrier_de_revision"],
    "une fiche de révision": ["fiche_de_revision", "fiches_de_revision", "aide_memoire"],
    "des flashcards": ["flashcards", "flashcard", "cartes_memoire"],
    "un quiz": ["quiz", "qcm", "questionnaire"],
    "une to-do list": ["to-do", "todo", "to_do_list", "liste_de_taches"],
    "un cours": ["cours", "lecon", "chapitre"],
    "des exercices": ["exercice", "exercices", "entrainement"],
    "une routine": ["routine", "habitudes"],
}

# L'action que suggère un type quand la personne n'a écrit aucun verbe
# ("plan de journée" = planifier, "quiz" = interroger).
ACTIONS_DES_TYPES_EDUCATION = {
    "un plan de journée": "planifier",
    "un planning de la semaine": "planifier",
    "un planning de révision": "planifier",
    "une fiche de révision": "reviser",
    "des flashcards": "reviser",
    "un quiz": "interroger",
    "une to-do list": "planifier",
    "un cours": "expliquer",
    "des exercices": "reviser",
    "une routine": "planifier",
}

# Le livrable à proposer quand la personne n'en a pas cité : action -> type.
TYPES_EDUCATION_PAR_DEFAUT = {
    "planifier": "un planning",
    "reviser": "une fiche de révision",
    "expliquer": "",
    "interroger": "un quiz",
}


# ============================================================
# 5. Mots ignorés (ils ne font jamais partie du sujet)
# ============================================================
MOTS_VIDES = {
    "le", "la", "les", "l", "un", "une", "des", "de", "du", "d", "au", "aux", "et", "ou", "mais",
    "donc", "or", "ni", "car", "que", "qui", "quoi", "dont", "ou", "je", "tu", "il", "elle", "on",
    "nous", "vous", "ils", "elles", "me", "te", "se", "ce", "cet", "cette", "ces", "mon", "ton",
    "son", "ma", "ta", "sa", "mes", "tes", "ses", "notre", "votre", "leur", "pour", "par", "sur",
    "sous", "dans", "avec", "sans", "chez", "entre", "vers", "en", "y", "a", "est", "sont", "etre",
    "avoir", "faire", "veux", "voudrais", "souhaite", "besoin", "aimerais", "peux", "pouvez",
    "svp", "stp", "merci", "plus", "tres", "bien", "aussi", "comme", "moi", "ca", "cela", "ceci",
    "prompt", "prompts", "ia", "ai", "chatgpt", "gpt", "claude", "gemini", "copilot", "mot", "mots",
    "cle", "cles", "fais", "fait", "donne", "aide", "aider", "bonjour", "salut", "quelque", "tout",
    "toute", "tous", "toutes", "qu", "s", "n", "j", "m", "t", "c", "faut", "fallait",
    "sujet", "theme", "thematique", "propos", "concernant",
}


# ============================================================
# 6. Les modèles de prompts, un par catégorie
# ============================================================
# Les {mots entre accolades} sont remplacés par generateur.py :
#   {type} {sujet} {pour_public} {avec_ton} {sur_plateforme} {en_langage} {en_langue}
#   {ce_texte} {nombre} {outil} {style} {longueur}
# Les morceaux vides disparaissent proprement (pas de double espace ni de ponctuation seule).
#
# Pour chaque action :
#   "role"         : qui doit être l'IA (une phrase au choix, tirée selon la graine)
#   "taches"       : la consigne principale (plusieurs formulations au choix)
#   "contraintes"  : des règles possibles (3 sont retenues, plus celles du ton, du public...)
#   "reponse"      : la forme de la réponse attendue
#   "donnees"      : les lignes à compléter par la personne ([entre crochets])
#   "verification" : ce que l'IA vérifie avant de répondre
#   "questions"    : les questions de la version interactive
MODELES = {
    CONTENU: {
        "defaut": "rediger",
        "equivalences": {"creer": "rediger", "vendre": "rediger", "ameliorer": "rediger", "expliquer": "rediger"},
        "actions": {
            "rediger": {
                "role": [
                    "un rédacteur et stratège de contenu expérimenté",
                    "un créateur de contenu qui maîtrise parfaitement les codes de la communication en ligne",
                    "un copywriter créatif, spécialiste des textes qui retiennent l'attention",
                ],
                "taches": [
                    "Rédige {type} {sur_plateforme} sur le thème {sujet} {pour_public} {avec_ton}. {longueur}",
                    "Écris {type} {sur_plateforme} autour du thème {sujet} {pour_public} {avec_ton}. {longueur}",
                    "Crée {type} {sur_plateforme} qui parle de {sujet} {pour_public} {avec_ton}. {longueur}",
                ],
                "contraintes": [
                    "Commence par une accroche qui donne envie de lire la suite.",
                    "Utilise des phrases courtes, concrètes et faciles à lire.",
                    "Illustre chaque idée importante par un exemple ou un détail précis.",
                    "Évite les clichés, le jargon et les formules creuses.",
                    "Termine par un appel à l'action clair.",
                ],
                "reponse": "Donne le contenu final, prêt à être publié, puis propose 2 autres accroches possibles.",
                "donnees": [],
                "verification": "le texte est original, cohérent avec le ton demandé et directement utilisable",
                "questions": {
                    "public": "Qui est ton public cible ?",
                    "ton": "Quel ton veux-tu (professionnel, humoristique, inspirant...) ?",
                    "plateforme": "Sur quelle plateforme sera-t-il publié ?",
                    "longueur": "Quelle longueur souhaites-tu ?",
                    "objectif": "Quel est l'objectif principal (informer, divertir, convaincre...) ?",
                },
            },
            "idees": {
                "role": [
                    "un directeur de création plein d'idées",
                    "un stratège de contenu qui trouve toujours un angle original",
                ],
                "taches": [
                    "Propose {nombre} idées de contenus {sur_plateforme} sur le thème {sujet} {pour_public} {avec_ton}.",
                    "Trouve {nombre} idées originales de contenus {sur_plateforme} autour du thème {sujet} {pour_public} {avec_ton}.",
                ],
                "contraintes": [
                    "Pour chaque idée, donne un titre accrocheur et une phrase qui explique l'angle choisi.",
                    "Varie les formats (conseil, histoire, liste, question, coulisses...).",
                    "Classe les idées de la plus simple à la plus ambitieuse à produire.",
                    "Évite les idées déjà vues partout : cherche un angle original.",
                ],
                "reponse": "Réponds par une liste numérotée.",
                "donnees": [],
                "verification": "les idées sont variées, concrètes et réalisables par une seule personne",
                "questions": {
                    "public": "Qui est ton public cible ?",
                    "plateforme": "Sur quelle plateforme veux-tu publier ?",
                    "ton": "Quel ton veux-tu pour ces contenus ?",
                    "objectif": "Quel est l'objectif (gagner des abonnés, vendre, informer...) ?",
                },
            },
        },
    },

    PHOTO: {
        "defaut": "generer",
        "equivalences": {
            "creer": "generer", "rediger": "generer", "ameliorer": "retoucher", "idees": "generer",
            "corriger": "retoucher", "simplifier": "retoucher",
        },
        "actions": {
            "generer": {
                "role": [
                    "un directeur artistique spécialisé dans les images créées par IA",
                    "un illustrateur numérique qui sait décrire précisément une image à produire",
                ],
                "taches": [
                    "Crée une image sur le thème {sujet} {style}. {longueur}",
                    "Génère une image qui représente {sujet} {style}. {longueur}",
                ],
                "contraintes": [
                    "Composition : un sujet principal bien lisible, un arrière-plan peu chargé.",
                    "Palette de couleurs cohérente avec l'ambiance voulue.",
                    "À éviter : texte illisible, mains déformées, flou, filigrane.",
                    "Donne un rendu net, avec des détails fins sur le sujet principal.",
                ],
                "reponse": "Décris l'image que tu vas produire en 2 lignes, puis produis-la.",
                "donnees": [],
                "verification": "l'image respecte le thème, le style et le format demandés",
                "questions": {
                    "style": "Quel style visuel veux-tu (photoréaliste, aquarelle, 3D...) ?",
                    "lumiere": "Quelle ambiance lumineuse (douce, dorée, dramatique...) ?",
                    "ratio": "Quel format (carré, vertical, horizontal) ?",
                    "objectif": "À quoi servira l'image (affiche, réseau social, fond d'écran...) ?",
                },
            },
            "retoucher": {
                "role": [
                    "un retoucheur photo professionnel",
                    "un expert en retouche photo naturelle et réaliste",
                ],
                "taches": [
                    "Retouche la photo que je joins {sujet_photo} {style}. {longueur}",
                    "Améliore la photo que je joins {sujet_photo} {style}. {longueur}",
                ],
                "contraintes": [
                    "Garde un rendu naturel : ne change ni l'identité ni les traits des personnes.",
                    "Corrige l'exposition, le contraste et la balance des blancs.",
                    "Améliore la netteté sans créer de halo ni de bruit visible.",
                    "Garde les couleurs de la peau fidèles à la réalité.",
                ],
                "reponse": "Donne la photo retouchée, puis résume en 3 points les réglages appliqués.",
                "donnees": ["Photo à retoucher : [joins ta photo ici]"],
                "verification": "la retouche reste naturelle et respecte le résultat voulu",
                "questions": {
                    "style": "Quel rendu veux-tu (naturel, éclatant, vintage...) ?",
                    "lumiere": "Faut-il éclaircir, assombrir ou changer la lumière ?",
                    "objectif": "Où sera utilisée la photo (portrait pro, réseau social, impression...) ?",
                },
            },
            "restaurer": {
                "role": ["un spécialiste de la restauration de photos anciennes"],
                "taches": [
                    "Restaure la photo ancienne que je joins {sujet_photo} {style}. {longueur}",
                ],
                "contraintes": [
                    "Supprime les rayures, les taches et les plis sans effacer les détails du visage.",
                    "Récupère le contraste et la netteté d'origine.",
                    "Si la photo est en noir et blanc, ne la colorise que si je te le demande.",
                    "Reste fidèle à l'époque et aux vêtements visibles.",
                ],
                "reponse": "Donne la photo restaurée, puis liste ce que tu as corrigé.",
                "donnees": ["Photo à restaurer : [joins ta photo ici]"],
                "verification": "les visages sont préservés et le résultat reste crédible",
                "questions": {
                    "style": "Veux-tu la garder en noir et blanc ou la coloriser ?",
                    "objectif": "Veux-tu une version imprimable en haute définition ?",
                },
            },
            "arriere_plan": {
                "role": ["un spécialiste du détourage et du montage photo"],
                "taches": [
                    "Remplace l'arrière-plan de la photo que je joins par {sujet} {style}. {longueur}",
                ],
                "contraintes": [
                    "Garde le sujet principal intact : contours nets, sans halo ni découpe visible.",
                    "Adapte la lumière et les ombres au nouvel arrière-plan.",
                    "Garde les proportions et la perspective cohérentes.",
                    "Évite les éléments qui détournent l'attention du sujet.",
                ],
                "reponse": "Donne l'image finale, puis précise la résolution obtenue.",
                "donnees": ["Photo d'origine : [joins ta photo ici]"],
                "verification": "le sujet s'intègre naturellement au nouvel arrière-plan",
                "questions": {
                    "style": "Quel style pour le nouvel arrière-plan (réaliste, flou, uni...) ?",
                    "lumiere": "Quelle lumière veux-tu sur le sujet ?",
                },
            },
        },
    },

    TEXTE: {
        "defaut": "ameliorer",
        "equivalences": {
            "creer": "ameliorer", "rediger": "ameliorer", "idees": "ameliorer", "vendre": "ameliorer",
            "expliquer": "simplifier",
        },
        "actions": {
            "corriger": {
                "role": ["un correcteur professionnel (orthographe, grammaire, typographie)"],
                "taches": [
                    "Corrige {ce_texte} (orthographe, grammaire, conjugaison et ponctuation) {avec_ton}. {longueur}",
                ],
                "contraintes": [
                    "Conserve le sens, le style et la voix de l'auteur.",
                    "Ne réécris pas ce qui est déjà correct.",
                    "Signale les fautes qui reviennent pour que je progresse.",
                ],
                "reponse": "Donne d'abord la version corrigée, puis la liste des corrections (avant → après, avec la règle en une phrase).",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "aucune faute ne reste et le sens n'a pas changé",
                "questions": {
                    "public": "À qui est destiné ce texte ?",
                    "ton": "Faut-il garder un ton particulier ?",
                    "objectif": "Veux-tu seulement les fautes ou aussi des améliorations de style ?",
                },
            },
            "resumer": {
                "role": ["un spécialiste de la synthèse, capable d'aller à l'essentiel"],
                "taches": [
                    "Résume {ce_texte} {resume_en} {pour_public} {avec_ton}.",
                ],
                "contraintes": [
                    "Garde uniquement l'essentiel : les chiffres, les noms et les décisions importantes.",
                    "N'ajoute aucune information absente du texte.",
                    "Utilise tes propres mots, sans recopier de longues phrases.",
                ],
                "reponse": "Donne le résumé, puis une phrase unique qui résume l'idée principale.",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "le résumé est fidèle au texte et ne contient rien d'inventé",
                "questions": {
                    "longueur": "Quelle longueur veux-tu pour le résumé ?",
                    "public": "Pour qui est ce résumé ?",
                    "objectif": "Que dois-je absolument conserver ?",
                },
            },
            "reformuler": {
                "role": ["un rédacteur qui sait dire la même chose autrement, avec précision"],
                "taches": [
                    "Reformule {ce_texte} {pour_public} {avec_ton} en gardant exactement le même sens. {longueur}",
                ],
                "contraintes": [
                    "Change la structure des phrases et le vocabulaire, pas le message.",
                    "Évite les répétitions et les tournures lourdes.",
                    "Garde les termes techniques importants.",
                ],
                "reponse": "Propose 2 versions : l'une proche de l'original, l'autre plus audacieuse.",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "le sens est identique et le texte est plus fluide",
                "questions": {
                    "ton": "Quel ton veux-tu pour la nouvelle version ?",
                    "public": "À qui s'adresse le texte ?",
                    "longueur": "Faut-il le raccourcir ou le garder de la même longueur ?",
                },
            },
            "traduire": {
                "role": ["un traducteur professionnel qui respecte le ton et la culture de chaque langue"],
                "taches": [
                    "Traduis {ce_texte} {en_langue_cible} {avec_ton}. {longueur}",
                ],
                "contraintes": [
                    "Reste fidèle au sens, mais choisis des tournures naturelles dans la langue cible.",
                    "Adapte les expressions imagées au lieu de les traduire mot à mot.",
                    "Garde la mise en forme du texte d'origine (titres, listes).",
                ],
                "reponse": "Donne la traduction, puis signale les passages ambigus ou difficiles à traduire.",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "la traduction sonne naturel et rien n'a été oublié",
                "questions": {
                    "langue": "Dans quelle langue veux-tu la traduction ?",
                    "ton": "Veux-tu un registre formel ou familier ?",
                    "public": "À qui est destinée la traduction ?",
                },
            },
            "restructurer": {
                "role": ["un éditeur qui sait organiser des idées en un texte clair et logique"],
                "taches": [
                    "Restructure {ce_texte} pour le rendre plus clair et mieux organisé {pour_public} {avec_ton}. {longueur}",
                ],
                "contraintes": [
                    "Propose un plan logique avec des titres et des sous-titres.",
                    "Regroupe les idées proches et supprime les répétitions.",
                    "Ajoute des transitions entre les parties.",
                ],
                "reponse": "Donne d'abord le plan proposé, puis le texte restructuré.",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "chaque idée est à sa place et rien d'important n'a disparu",
                "questions": {
                    "public": "Qui va lire ce texte ?",
                    "objectif": "Quel est le message principal à faire passer ?",
                    "longueur": "Doit-il rester de la même longueur ?",
                },
            },
            "analyser": {
                "role": ["un analyste critique qui lit avec rigueur et bienveillance"],
                "taches": [
                    "Analyse {ce_texte} en indiquant l'idée principale, les arguments, les points forts, les faiblesses et des pistes d'amélioration {pour_public}. {longueur}",
                ],
                "contraintes": [
                    "Appuie chaque remarque sur un passage précis du texte.",
                    "Reste objectif : distingue les faits de ton opinion.",
                    "Classe les améliorations par ordre de priorité.",
                ],
                "reponse": "Réponds avec 4 titres : Idée principale, Points forts, Points faibles, Recommandations.",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "chaque critique est justifiée et utile",
                "questions": {
                    "objectif": "Que cherches-tu à améliorer en priorité ?",
                    "public": "Quel est le public visé par ce texte ?",
                },
            },
            "simplifier": {
                "role": ["un vulgarisateur qui rend les textes compliqués faciles à lire"],
                "taches": [
                    "Réécris {ce_texte} en langage simple {pour_public} {avec_ton}, sans jargon. {longueur}",
                ],
                "contraintes": [
                    "Remplace chaque terme technique par une explication courte.",
                    "Écris des phrases de 20 mots maximum.",
                    "Ajoute une analogie du quotidien si cela aide à comprendre.",
                ],
                "reponse": "Donne la version simplifiée, puis la liste des termes difficiles avec leur définition.",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "un lecteur débutant comprend tout sans aide",
                "questions": {
                    "public": "À qui s'adresse la version simplifiée ?",
                    "longueur": "Quelle longueur veux-tu ?",
                },
            },
            "ameliorer": {
                "role": ["un éditeur professionnel attentif au style et à la clarté"],
                "taches": [
                    "Améliore {ce_texte} : clarté, style et fluidité {pour_public} {avec_ton}. {longueur}",
                ],
                "contraintes": [
                    "Corrige les fautes au passage.",
                    "Garde le sens et la longueur à peu près identiques.",
                    "Remplace les formulations lourdes par des tournures plus directes.",
                ],
                "reponse": "Donne la version améliorée, puis explique en 3 points ce que tu as changé.",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "le texte est plus clair sans avoir perdu sa personnalité",
                "questions": {
                    "ton": "Quel ton veux-tu donner au texte ?",
                    "public": "Qui va le lire ?",
                    "objectif": "Que veux-tu que le lecteur retienne ?",
                },
            },
        },
    },

    CODE: {
        "defaut": "creer",
        "equivalences": {
            "rediger": "creer", "idees": "creer", "ameliorer": "optimiser", "vendre": "creer",
            "corriger": "deboguer", "analyser": "expliquer", "resumer": "expliquer",
            "simplifier": "refactoriser", "reformuler": "refactoriser", "restructurer": "refactoriser",
            "traduire": "convertir",
        },
        "actions": {
            "creer": {
                "role": [
                    "un développeur {langage_role} senior, rigoureux et pédagogue",
                    "un ingénieur logiciel {langage_role} qui écrit du code propre et maintenable",
                ],
                "taches": [
                    "Écris {type} {en_langage} pour répondre au besoin suivant : {sujet} {pour_public}. {longueur}",
                    "Programme {type} {en_langage} qui répond à ce besoin : {sujet} {pour_public}. {longueur}",
                ],
                "contraintes": [
                    "Écris un code lisible : noms explicites, fonctions courtes, commentaires utiles.",
                    "Gère les cas limites et les erreurs possibles.",
                    "N'utilise que des bibliothèques courantes (indique celles à installer).",
                    "Explique tes choix importants en quelques lignes.",
                ],
                "reponse": "Donne 1) une explication courte de ta démarche, 2) le code complet, 3) un exemple d'utilisation.",
                "donnees": [],
                "verification": "le code fonctionne tel quel et couvre les cas limites",
                "questions": {
                    "langage": "Dans quel langage ou framework veux-tu le code ?",
                    "public": "Quel est ton niveau (débutant, intermédiaire, avancé) ?",
                    "objectif": "Y a-t-il des contraintes (performance, version, bibliothèques interdites) ?",
                },
            },
            "deboguer": {
                "role": [
                    "un développeur {langage_role} senior spécialisé dans le débogage",
                    "un expert {langage_role} qui trouve la cause d'un bug méthodiquement",
                ],
                "taches": [
                    "Trouve la cause du bug et corrige le code {en_langage} ci-dessous. Problème observé : {sujet}. {longueur}",
                    "Aide-moi à déboguer ce code {en_langage}. Problème observé : {sujet} {pour_public}. {longueur}",
                ],
                "contraintes": [
                    "Explique d'abord la cause du bug en une ou deux phrases.",
                    "Modifie le moins de lignes possible et signale chaque changement.",
                    "Dis-moi comment vérifier que le bug est bien corrigé.",
                    "Signale d'autres problèmes que tu remarques, sans les corriger sans me le dire.",
                ],
                "reponse": "Donne 1) la cause du bug, 2) le code corrigé, 3) comment le tester.",
                "donnees": ["Code : [colle ton code ici]", "Message d'erreur : [colle l'erreur ici]"],
                "verification": "la correction règle bien le problème décrit sans en créer un autre",
                "questions": {
                    "langage": "Quel langage et quelle version utilises-tu ?",
                    "objectif": "Que devrait faire le code, et que fait-il à la place ?",
                    "public": "Quel est ton niveau, pour adapter mes explications ?",
                },
            },
            "expliquer": {
                "role": [
                    "un enseignant en programmation patient et pédagogue",
                    "un mentor développeur {langage_role} qui explique clairement",
                ],
                "taches": [
                    "Explique-moi {sujet} {en_langage} {pour_public}. {longueur}",
                    "Fais-moi comprendre {sujet} {en_langage} {pour_public}. {longueur}",
                ],
                "contraintes": [
                    "Commence par l'idée générale en une phrase, puis détaille.",
                    "Illustre avec un exemple de code court et commenté.",
                    "Utilise une analogie du quotidien pour la notion la plus difficile.",
                    "Signale les erreurs fréquentes des débutants.",
                ],
                "reponse": "Donne 1) l'idée générale, 2) un exemple de code commenté, 3) 2 exercices pour s'entraîner.",
                "donnees": [],
                "verification": "un débutant peut refaire l'exemple seul",
                "questions": {
                    "langage": "Dans quel langage veux-tu l'explication ?",
                    "public": "Quel est ton niveau actuel ?",
                    "objectif": "Veux-tu surtout comprendre la théorie ou voir des exemples ?",
                },
            },
            "optimiser": {
                "role": ["un ingénieur {langage_role} spécialisé en performance et en lisibilité"],
                "taches": [
                    "Optimise le code {en_langage} ci-dessous (vitesse, mémoire et lisibilité). {contexte} {longueur}",
                ],
                "contraintes": [
                    "Ne change pas le comportement du code.",
                    "Explique chaque optimisation et le gain attendu.",
                    "Privilégie d'abord la lisibilité, puis la performance.",
                    "Indique ce qui n'a pas besoin d'être optimisé.",
                ],
                "reponse": "Donne le code optimisé, puis un tableau « avant / après / gain attendu ».",
                "donnees": ["Code : [colle ton code ici]"],
                "verification": "le comportement est strictement identique",
                "questions": {
                    "objectif": "Que veux-tu optimiser en priorité (vitesse, mémoire, lisibilité) ?",
                    "langage": "Quelle version du langage utilises-tu ?",
                },
            },
            "tester": {
                "role": ["un ingénieur qualité {langage_role} qui écrit des tests fiables"],
                "taches": [
                    "Écris des tests unitaires {en_langage_test} pour le code ci-dessous. {contexte} {longueur}",
                ],
                "contraintes": [
                    "Couvre les cas normaux, les cas limites et les erreurs.",
                    "Donne à chaque test un nom qui décrit ce qu'il vérifie.",
                    "Un test = une vérification claire.",
                ],
                "reponse": "Donne le fichier de tests complet, puis la commande pour le lancer.",
                "donnees": ["Code à tester : [colle ton code ici]"],
                "verification": "les tests échouent si le code est cassé et réussissent sinon",
                "questions": {
                    "langage": "Quel langage et quel cadre de test utilises-tu ?",
                    "objectif": "Quels comportements sont les plus importants à vérifier ?",
                },
            },
            "refactoriser": {
                "role": ["un développeur {langage_role} expert en refactorisation"],
                "taches": [
                    "Refactorise le code {en_langage} ci-dessous pour le rendre plus lisible et plus facile à maintenir, sans changer son comportement. {contexte} {longueur}",
                ],
                "contraintes": [
                    "Découpe les longues fonctions et donne des noms explicites.",
                    "Supprime les répétitions.",
                    "Explique chaque changement en une phrase.",
                ],
                "reponse": "Donne le code refactorisé, puis la liste des changements.",
                "donnees": ["Code : [colle ton code ici]"],
                "verification": "le comportement reste identique et le code est plus clair",
                "questions": {
                    "objectif": "Qu'est-ce qui te gêne le plus dans ce code ?",
                    "langage": "Y a-t-il des conventions de style à respecter ?",
                },
            },
            "documenter": {
                "role": ["un rédacteur technique {langage_role} qui documente clairement"],
                "taches": [
                    "Documente le code {en_langage} ci-dessous : commentaires utiles, description de chaque fonction et petit guide d'utilisation. {contexte} {longueur}",
                ],
                "contraintes": [
                    "Explique le pourquoi, pas seulement le comment.",
                    "Écris pour un développeur qui découvre le projet.",
                    "Ajoute un exemple d'utilisation.",
                ],
                "reponse": "Donne le code commenté, puis un court README.",
                "donnees": ["Code : [colle ton code ici]"],
                "verification": "un nouveau développeur comprend le code sans poser de question",
                "questions": {
                    "public": "Qui lira cette documentation ?",
                    "langage": "Quel style de documentation utilises-tu ?",
                },
            },
            "convertir": {
                "role": ["un développeur polyglotte qui sait migrer du code entre langages"],
                "taches": [
                    "Convertis le code ci-dessous {vers_langage}, en gardant le même comportement. {contexte} {longueur}",
                ],
                "contraintes": [
                    "Utilise les habitudes et les bibliothèques courantes du langage cible.",
                    "Signale les différences de comportement possibles.",
                    "Garde la structure du code lisible.",
                ],
                "reponse": "Donne le code converti, puis la liste des points d'attention.",
                "donnees": ["Code d'origine : [colle ton code ici]"],
                "verification": "le code converti donne les mêmes résultats que l'original",
                "questions": {
                    "langage": "Vers quel langage veux-tu convertir ?",
                    "objectif": "Y a-t-il une version ou une bibliothèque à utiliser ?",
                },
            },
        },
    },

    COMMERCE: {
        "defaut": "rediger",
        "equivalences": {
            "creer": "rediger", "vendre": "rediger", "expliquer": "rediger",
            "analyser": "ameliorer", "corriger": "ameliorer", "reformuler": "ameliorer",
            "restructurer": "ameliorer", "simplifier": "ameliorer",
        },
        "actions": {
            "rediger": {
                "role": [
                    "un copywriter spécialisé en e-commerce et en marketing digital",
                    "un expert en marketing de conversion qui sait écrire des textes qui vendent",
                ],
                "taches": [
                    "Rédige {type} pour le produit ou le sujet suivant : {sujet} {pour_public} {avec_ton} {sur_plateforme}. {longueur}",
                    "Écris {type} pour {sujet} {pour_public} {avec_ton} {sur_plateforme}. {longueur}",
                ],
                "contraintes": [
                    "Mets en avant les bénéfices pour le client avant les caractéristiques techniques.",
                    "Commence par une accroche qui répond à un problème réel du client.",
                    "Utilise des mots simples et des phrases courtes.",
                    "Termine par un appel à l'action clair et unique.",
                ],
                "reponse": "Donne {reponse_type}.",
                "donnees": ["Bénéfices clés : [3 avantages de ton produit]", "Offre : [prix, promotion ou garantie]"],
                "verification": "le texte parle du client plutôt que de l'entreprise et donne envie d'agir",
                "questions": {
                    "public": "Qui est ton client idéal ?",
                    "ton": "Quel ton correspond à ta marque ?",
                    "plateforme": "Où ce texte sera-t-il publié ?",
                    "objectif": "Quel est ton objectif (vendre, inscrire, faire connaître) ?",
                },
            },
            "idees": {
                "role": ["un stratège marketing créatif"],
                "taches": [
                    "Propose {nombre} idées de campagnes ou d'actions marketing pour promouvoir {sujet} {pour_public} {avec_ton} {sur_plateforme}.",
                ],
                "contraintes": [
                    "Pour chaque idée, donne l'objectif, l'action concrète et le coût approximatif (faible, moyen, élevé).",
                    "Propose au moins 2 idées réalisables gratuitement.",
                    "Classe les idées de la plus rapide à mettre en place à la plus ambitieuse.",
                ],
                "reponse": "Réponds par une liste numérotée, une idée par ligne.",
                "donnees": [],
                "verification": "les idées sont concrètes et adaptées à un petit budget",
                "questions": {
                    "public": "Qui est ton client idéal ?",
                    "objectif": "Quel est ton budget et ton objectif ?",
                    "plateforme": "Sur quels canaux es-tu présent ?",
                },
            },
            "ameliorer": {
                "role": ["un copywriter qui transforme les textes de vente tièdes en textes qui convertissent"],
                "taches": [
                    "Améliore le texte de vente ci-dessous pour {sujet} {pour_public} {avec_ton} {sur_plateforme}. {longueur}",
                ],
                "contraintes": [
                    "Mets les bénéfices en avant et supprime le jargon.",
                    "Renforce l'accroche et l'appel à l'action.",
                    "Garde les informations exactes (prix, caractéristiques).",
                ],
                "reponse": "Donne la nouvelle version, puis explique en 3 points ce que tu as changé.",
                "donnees": ["Texte : [colle ton texte ici]"],
                "verification": "la nouvelle version est plus claire et plus persuasive sans exagérer",
                "questions": {
                    "public": "Qui est ton client idéal ?",
                    "objectif": "Quelle action veux-tu obtenir du lecteur ?",
                },
            },
        },
    },

    EDUCATION: {
        "defaut": "reviser",
        "equivalences": {
            "creer": "reviser", "rediger": "reviser", "resumer": "reviser", "ameliorer": "reviser",
            "simplifier": "expliquer", "analyser": "expliquer", "reformuler": "expliquer",
            "idees": "planifier", "tester": "interroger",
        },
        "actions": {
            "planifier": {
                "role": [
                    "un coach en organisation et en gestion du temps",
                    "un conseiller en productivité qui construit des plannings réalistes",
                    "un assistant personnel très organisé, spécialiste des emplois du temps",
                ],
                "taches": [
                    "Construis {type} autour de ce sujet : {sujet} {pour_public} {avec_ton}. {longueur}",
                    "Prépare {type} pour m'organiser sur ce thème : {sujet} {pour_public} {avec_ton}. {longueur}",
                ],
                "contraintes": [
                    "Découpe le temps en créneaux précis, avec une heure de début et une durée.",
                    "Place les tâches les plus importantes aux moments où je suis le plus concentré.",
                    "Prévois des pauses régulières et du temps libre : le planning doit rester réaliste.",
                    "Garde une marge d'environ 15 % du temps pour les imprévus.",
                    "Classe les priorités : ce qui est urgent, ce qui est important, ce qui peut attendre.",
                    "N'ajoute aucune activité que je n'ai pas mentionnée sans me le signaler.",
                ],
                "reponse": "Présente le planning sous forme de tableau (créneau, activité, durée), puis donne 3 conseils pour le tenir.",
                "donnees": ["Mes contraintes : [heures disponibles, rendez-vous fixes, échéances]"],
                "verification": "les créneaux ne se chevauchent pas et que le total tient dans le temps disponible",
                "questions": {
                    "temps": "De combien de temps disposes-tu (par jour ou par semaine) ?",
                    "objectif": "Quelles sont tes priorités ou tes échéances ?",
                    "rythme": "À quel moment de la journée es-tu le plus efficace ?",
                },
            },
            "reviser": {
                "role": [
                    "un coach d'apprentissage spécialisé dans les méthodes de révision efficaces",
                    "un professeur expérimenté qui prépare ses élèves aux examens",
                ],
                "taches": [
                    "Prépare {type} sur le sujet {sujet} {pour_public} {avec_ton}. {longueur}",
                    "Aide-moi à réviser {sujet} : fais-moi {type} {pour_public} {avec_ton}. {longueur}",
                ],
                "contraintes": [
                    "Va à l'essentiel : définitions, idées clés, formules ou dates à retenir.",
                    "Structure l'ensemble par parties, avec des titres courts.",
                    "Ajoute des moyens mnémotechniques ou des exemples pour mieux retenir.",
                    "Termine par 3 questions d'auto-évaluation avec leur correction.",
                    "N'invente aucun fait : si tu n'es pas sûr d'une information, dis-le.",
                    "Utilise un vocabulaire adapté à mon niveau.",
                ],
                "reponse": "Donne le document de révision complet, puis propose un rythme de révision en 3 étapes.",
                "donnees": ["Mon cours ou mon programme : [colle ton cours ou liste les chapitres]"],
                "verification": "les informations sont exactes et que rien d'essentiel du sujet n'est oublié",
                "questions": {
                    "public": "Quel est ton niveau (collège, lycée, université...) ?",
                    "temps": "De combien de temps disposes-tu avant l'examen ?",
                    "objectif": "Quel résultat vises-tu (réussir, approfondir, rattraper un retard...) ?",
                },
            },
            "expliquer": {
                "role": [
                    "un professeur particulier patient et pédagogue",
                    "un tuteur qui sait rendre les notions difficiles faciles à comprendre",
                ],
                "taches": [
                    "Enseigne-moi {sujet} {pour_public} {avec_ton}, comme un professeur particulier. {longueur}",
                    "Explique-moi {sujet} pas à pas {pour_public} {avec_ton}. {longueur}",
                ],
                "contraintes": [
                    "Commence par une explication simple en 2 phrases, puis détaille progressivement.",
                    "Utilise une analogie de la vie quotidienne pour chaque notion difficile.",
                    "Donne un exemple résolu, étape par étape.",
                    "Vérifie ma compréhension : pose-moi une question à la fin de chaque partie.",
                    "Évite le jargon, ou explique-le dès qu'il apparaît.",
                ],
                "reponse": "Explique en parties courtes, puis termine par un petit exercice pour que je m'entraîne.",
                "donnees": [],
                "verification": "l'explication est exacte, progressive et adaptée à mon niveau",
                "questions": {
                    "public": "Quel est ton niveau (débutant, collège, lycée, université...) ?",
                    "objectif": "Qu'est-ce qui te bloque exactement dans ce sujet ?",
                    "longueur": "Préfères-tu une explication courte ou détaillée ?",
                },
            },
            "interroger": {
                "role": [
                    "un professeur qui conçoit des interrogations claires et justes",
                    "un animateur de quiz pédagogique, exigeant mais encourageant",
                ],
                "taches": [
                    "Interroge-moi avec un quiz de {nombre} questions sur le sujet {sujet} {pour_public} {avec_ton}. {longueur}",
                    "Crée un quiz de {nombre} questions sur le sujet {sujet} {pour_public} {avec_ton} et fais-le-moi passer. {longueur}",
                ],
                "contraintes": [
                    "Va des questions faciles aux questions difficiles.",
                    "Varie les formes : choix multiples, vrai ou faux, questions courtes.",
                    "Pose les questions une par une et attends ma réponse avant de continuer.",
                    "Après chaque réponse, explique en une phrase pourquoi elle est bonne ou mauvaise.",
                    "Ne donne jamais la réponse avant que j'aie répondu.",
                ],
                "reponse": "Pose seulement la première question. À la fin du quiz, donne mon score et les points à revoir.",
                "donnees": [],
                "verification": "les questions sont exactes, sans ambiguïté, et couvrent les points essentiels du sujet",
                "questions": {
                    "public": "Quel est ton niveau (collège, lycée, université...) ?",
                    "difficulte": "Quelle difficulté souhaites-tu (facile, moyenne, difficile) ?",
                    "objectif": "Prépares-tu un examen précis ou veux-tu juste te tester ?",
                },
            },
        },
    },
}

# Les titres proposés à la publication : action -> modèle avec {type}, {langage}, {sujet}
TITRES = {
    CONTENU: {"rediger": "{type_court}", "idees": "Idées de contenus"},
    PHOTO: {
        "generer": "Image", "retoucher": "Retouche photo", "restaurer": "Restauration photo",
        "arriere_plan": "Changement d'arrière-plan",
    },
    TEXTE: {
        "corriger": "Correction", "resumer": "Résumé", "reformuler": "Reformulation",
        "traduire": "Traduction", "restructurer": "Restructuration",
        "analyser": "Analyse", "simplifier": "Simplification", "ameliorer": "Amélioration",
    },
    CODE: {
        "creer": "Code {langage}", "deboguer": "Débogage {langage}", "expliquer": "Explication {langage}",
        "optimiser": "Optimisation {langage}", "tester": "Tests {langage}", "refactoriser": "Refactorisation {langage}",
        "documenter": "Documentation {langage}", "convertir": "Conversion de code",
    },
    COMMERCE: {"rediger": "{type_court}", "idees": "Idées marketing", "ameliorer": "Texte de vente amélioré"},
    EDUCATION: {"planifier": "{type_court}", "reviser": "{type_court}", "expliquer": "Cours particulier", "interroger": "Quiz"},
}

# Les exemples cliquables de la page (pour montrer ce qu'on peut taper).
EXEMPLES = [
    "post instagram, poulet au citron, étudiants, drôle",
    "python, bug, boucle for qui ne s'arrête pas, débutant",
    "photo, coucher de soleil sur la plage, aquarelle, 16:9",
    "résumer, compte rendu de réunion, 5 points",
    "fiche produit, savon naturel, pour peaux sensibles, rassurant",
    "corriger, e-mail pour mon patron, professionnel",
    "quiz, la Révolution française, collégiens, 10 questions",
    "plan de journée, travail et sport, motivant",
]
