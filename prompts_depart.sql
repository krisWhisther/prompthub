-- PromptHub : les prompts de départ de la bibliothèque (13 prompts, répartis sur les 6
-- catégories ; voir CATEGORIES dans app.py).
-- Ce fichier n'est lu qu'UNE SEULE FOIS, quand la base est créée toute neuve (voir
-- semer_prompts_de_depart dans app.py). Le modifier n'a donc aucun effet sur une base
-- qui contient déjà des prompts, comme la tienne.
-- INSERT OR IGNORE : si le titre existe déjà, la ligne est simplement ignorée.
-- Dans un texte SQL, une apostrophe se double : l'IA devient l''IA.

INSERT OR IGNORE INTO prompts (titre, contenu, categorie) VALUES
    ('Idées de posts réseaux sociaux',
     'Propose-moi 10 idées de posts pour [réseau social] sur le thème [thème], avec pour chacune une accroche et un format (photo, carrousel, vidéo courte...).',
     'Création de contenu'),
    ('Légende accrocheuse',
     'Écris 3 légendes différentes (une drôle, une inspirante, une informative) pour cette publication : [décris ta photo ou ta vidéo].',
     'Création de contenu'),
    ('Prompt retouche photo IA',
     'Décris une retouche à appliquer à cette photo avec un outil de génération d''image : [décris la photo et le résultat voulu] (éclairage, ambiance, arrière-plan).',
     'Éditeurs de photo (IA)'),
    ('Changer l''arrière-plan',
     'Propose un nouvel arrière-plan cohérent avec ce sujet pour un outil d''édition photo IA : [décris le sujet de la photo], dans une ambiance [ambiance souhaitée].',
     'Éditeurs de photo (IA)'),
    ('Résumeur express',
     'Résume le texte suivant en 5 points clés maximum, avec un langage simple. Texte : [colle ton texte ici]',
     'Analyse, correction, résumé et restructuration de texte'),
    ('Relecteur bienveillant',
     'Relis ce texte, corrige l''orthographe et la grammaire, puis propose trois améliorations de style : [texte]',
     'Analyse, correction, résumé et restructuration de texte'),
    ('Explique ce code',
     'Explique ligne par ligne ce code à un débutant, puis signale les erreurs possibles : [colle ton code]',
     'Code et programmation / Dev Web'),
    ('Chasseur de bugs',
     'Voici un message d''erreur et le code concerné. Explique la cause et propose une correction simple : [erreur] [code]',
     'Code et programmation / Dev Web'),
    ('Fiche produit vendeuse',
     'Rédige une fiche produit convaincante pour [produit], avec un titre accrocheur, 3 bénéfices clés et un appel à l''action.',
     'Tout pour le e-commerce et le marketing'),
    ('Campagne e-mail promo',
     'Écris un e-mail promotionnel pour [offre], avec un objet qui donne envie de l''ouvrir et un ton [ton souhaité].',
     'Tout pour le e-commerce et le marketing'),
    ('Plan de journée',
     'Voici mes tâches du jour : [liste]. Organise-les par priorité et propose un planning réaliste avec des pauses.',
     'Éducation et organisation'),
    ('Prof particulier',
     'Explique-moi [sujet] comme si j''avais 12 ans, avec un exemple concret et une petite analogie.',
     'Éducation et organisation'),
    ('Quiz express',
     'Pose-moi un quiz de 5 questions sur [sujet], une question à la fois, et corrige mes réponses.',
     'Éducation et organisation');
     