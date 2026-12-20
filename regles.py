"""PromptHub : les règles d'usage et de confidentialité.

Les textes de ce module sont un BROUILLON : ils s'inspirent de la façon dont les grandes
plateformes (Facebook, Instagram, TikTok, X, Telegram...) présentent leurs règles, mais ils sont
écrits pour PromptHub. Ils doivent être relus et corrigés par le propriétaire du site avant la
mise en ligne (chaque page l'indique).

Pages publiques (aucun compte nécessaire, même pour un membre suspendu) :
- /regles                    : toutes les règles, d'un coup d'œil ;
- /regles/<règle>            : une règle (exemples d'interdictions, « Lire en entier »...) ;
- /regles/<règle>/questions  : les questions fréquentes de cette règle ;
- /regles/conditions         : les conditions d'utilisation complètes ;
- /regles/confidentialite    : la politique de confidentialité ;
- /regles/application        : comment les règles sont appliquées (les sanctions) ;
- /regles/mises-a-jour       : comment les règles évoluent.

Pour modifier un texte : change-le dans REGLES (une règle) ou dans TEXTES (une page entière),
rien d'autre à toucher. Pour ajouter une règle : une nouvelle entrée dans REGLES, et la même clé
dans MOTIFS (sanctions.py) pour que les administrateurs puissent la choisir comme motif.
"""

from flask import Blueprint, abort, render_template, session

regles = Blueprint("regles", __name__)

LIBERTE = {
    "titre": "Ta liberté d'expression",
    "texte": (
        "Nous voulons que tu échanges librement avec les autres. Nous supprimons seulement des contenus "
        "ou restreignons des comptes dans le but d'offrir à la communauté un endroit sûr et respectueux."
    ),
}

# ============================================================
# 1. Les règles, une par motif de sanction
# ============================================================
# categorie : « Conditions d'utilisation » ou « Règles de la communauté » (le petit titre au-dessus).
# constat_contenu : « {ce_objet} » devient « Cette vidéo » ou « Ce prompt ». enfreint : la phrase qui relie le
# contenu à la règle. eviter : les conseils de la page « Comment éviter de nouvelles restrictions ».
REGLES = {
    "regles": {
        "titre": "Respect des règles du site",
        "court": "Règles générales de la communauté",
        "categorie": "Règles de la communauté",
        "resume": "PromptHub est un lieu pour partager des prompts et échanger entre membres. Chacun doit pouvoir s'y sentir à l'aise et en sécurité.",
        "interdits": [
            "Contourner une sanction, par exemple en créant un autre compte pendant une suspension",
            "Utiliser le site d'une manière qui gêne ou met en danger d'autres membres",
            "Aider quelqu'un d'autre à enfreindre ces règles",
            "Donner de fausses informations pour obtenir un avantage ou pour faire annuler une sanction",
        ],
        "precision": (
            "Une règle peut être enfreinte même sans mauvaise intention. Dans le doute, demande-toi si ta publication "
            "ou ton message serait acceptable pour la personne concernée et pour le reste de la communauté."
        ),
        "constat_contenu": "{ce_objet} peut aller à l'encontre des règles de la communauté de PromptHub.",
        "constat_compte": "Ton activité sur PromptHub ne respecte pas les règles de la communauté.",
        "enfreint": "Cela va à l'encontre de nos Règles de la communauté.",
        "eviter": [
            "Relis les règles de la communauté avant de publier quelque chose dont tu n'es pas sûr.",
            "Si une sanction touche ton compte, n'essaie pas de la contourner : cela rend la suite plus sévère.",
            "En cas de désaccord, utilise « Faire appel » plutôt que de republier le même contenu.",
        ],
        "questions": [
            ("Que se passe-t-il si je ne respecte pas une règle ?",
             "Selon la gravité et ton historique, tu peux recevoir un avertissement, voir un contenu supprimé, perdre l'accès à certaines fonctionnalités, être suspendu, ou banni dans les cas les plus graves."),
            ("Les administrateurs lisent-ils mes messages privés ?",
             "Non. Les conversations privées ne sont lues que si un message est signalé, et seulement ce message."),
        ],
    },
    "spam": {
        "titre": "Spam et publicité",
        "court": "Spam et publicité",
        "categorie": "Règles de la communauté",
        "resume": "Nous voulons que la bibliothèque reste utile. Les contenus répétitifs, trompeurs ou purement publicitaires n'y ont pas leur place.",
        "interdits": [
            "Publier le même prompt ou le même commentaire de nombreuses fois",
            "Envoyer des messages publicitaires que personne n'a demandés",
            "Ajouter des liens qui attirent vers un site, une vente ou une arnaque sans rapport avec le prompt",
            "Utiliser plusieurs comptes ou des outils automatiques pour gonfler les favoris, les notes ou les commentaires",
        ],
        "precision": (
            "Parler de ton propre travail est permis quand cela aide les autres. Cela devient du spam quand le but principal "
            "est d'attirer l'attention ou de vendre, ou quand tu le fais en masse."
        ),
        "constat_contenu": "{ce_objet} ressemble à du spam ou à de la publicité non désirée.",
        "constat_compte": "Ton compte a été utilisé d'une manière qui ressemble à du spam ou à de la publicité non désirée.",
        "enfreint": "Cela va à l'encontre de nos règles sur le spam et la publicité.",
        "eviter": [
            "Publie un prompt une seule fois et améliore-le plutôt que d'en créer plusieurs versions presque identiques.",
            "Évite les liens qui n'ont pas de rapport direct avec ton prompt ou ta vidéo.",
            "N'écris pas à des membres que tu ne connais pas pour leur proposer quelque chose.",
        ],
        "questions": [
            ("Puis-je mettre un lien vers mon site ?",
             "Oui, s'il est utile et en rapport avec ton prompt, par exemple la source d'une technique. Il ne doit pas servir de publicité."),
            ("Mes favoris ont baissé : pourquoi ?",
             "Les favoris, notes et commentaires obtenus de façon artificielle peuvent être retirés."),
        ],
    },
    "harcelement": {
        "titre": "Harcèlement et propos blessants",
        "court": "Harcèlement et propos blessants",
        "categorie": "Règles de la communauté",
        "resume": "Tu peux ne pas être d'accord avec quelqu'un sans le rabaisser. Nous ne tolérons ni le harcèlement ni les propos qui blessent.",
        "interdits": [
            "Insulter, humilier ou menacer un membre",
            "Cibler un membre de façon répétée dans les commentaires ou la messagerie",
            "Tenir des propos haineux envers une personne ou un groupe à cause de son origine, de sa religion, de son sexe, de son orientation ou d'un handicap",
            "Encourager d'autres personnes à harceler quelqu'un",
        ],
        "precision": (
            "Une critique d'un prompt est bienvenue. Une attaque contre la personne qui l'a écrit ne l'est pas. "
            "Un message qui insiste après qu'on t'a demandé d'arrêter est considéré comme du harcèlement."
        ),
        "constat_contenu": "{ce_objet} peut contenir des propos qui blessent ou harcèlent d'autres personnes.",
        "constat_compte": "Ton compte a envoyé des propos qui blessent ou harcèlent d'autres membres.",
        "enfreint": "Cela va à l'encontre de nos règles contre le harcèlement et les propos blessants.",
        "eviter": [
            "Critique le contenu, jamais la personne.",
            "Si un membre te demande d'arrêter de lui écrire, arrête.",
            "Quitte la discussion plutôt que de répondre à chaud.",
        ],
        "questions": [
            ("Puis-je dire qu'un prompt est mauvais ?",
             "Oui, en expliquant pourquoi et sans attaquer son auteur. Une critique polie aide tout le monde."),
            ("Comment signaler un membre qui me harcèle ?",
             "Le signalement d'un membre ou d'un message arrive bientôt. En attendant, bloque la conversation et utilise la page « Signaler un problème » du menu."),
        ],
    },
    "contenu": {
        "titre": "Contenu inapproprié ou dangereux",
        "court": "Contenu inapproprié ou dangereux",
        "categorie": "Règles de la communauté",
        "resume": "PromptHub est ouvert à tous les âges de la communauté : certains contenus sont interdits parce qu'ils peuvent faire du mal.",
        "interdits": [
            "Montrer ou encourager la violence, l'automutilation ou des actes dangereux",
            "Publier du contenu sexuel explicite, et toute représentation sexualisée de mineurs (tolérance zéro)",
            "Publier des prompts conçus pour créer des logiciels malveillants, des armes ou des substances dangereuses",
            "Partager des vidéos ou des liens vers du contenu choquant ou illégal",
        ],
        "precision": (
            "Le contexte compte : un prompt qui explique une notion de sécurité informatique pour s'en protéger n'est pas un prompt qui sert à attaquer. "
            "Nous retirons ce qui sert surtout à nuire."
        ),
        "constat_contenu": "{ce_objet} peut contenir un contenu inapproprié ou dangereux.",
        "constat_compte": "Ton compte a publié ou partagé un contenu inapproprié ou dangereux.",
        "enfreint": "Cela va à l'encontre de nos règles sur les contenus inappropriés ou dangereux.",
        "eviter": [
            "Avant de publier, demande-toi si ce prompt peut servir à blesser quelqu'un.",
            "Pour un sujet sensible, explique clairement l'objectif éducatif ou protecteur.",
            "Ne partage pas de vidéos dont tu ne connais pas la source.",
        ],
        "questions": [
            ("Mon prompt a été supprimé alors qu'il était pédagogique. Que faire ?",
             "Utilise « Faire appel » depuis la page de détails et explique le contexte : un administrateur relira ta demande."),
            ("Un contenu supprimé peut-il revenir ?",
             "Si l'administrateur estime que le contenu enfreint réellement la règle, il reste supprimé, même si ton appel est accepté pour lever la sanction."),
        ],
    },
    "usurpation": {
        "titre": "Usurpation d'identité",
        "court": "Usurpation d'identité",
        "categorie": "Règles de la communauté",
        "resume": "Chaque membre doit pouvoir faire confiance à l'identité des autres. Se faire passer pour quelqu'un d'autre est interdit.",
        "interdits": [
            "Se faire passer pour une autre personne, une marque ou l'équipe de PromptHub",
            "Utiliser le nom, la photo ou les informations d'une autre personne sans son accord",
            "Créer un faux profil pour tromper des membres",
            "Se présenter comme administrateur ou modérateur sans l'être",
        ],
        "precision": (
            "Un pseudo humoristique ou un personnage évident reste permis tant qu'il ne trompe personne. "
            "Il ne doit pas laisser croire qu'il s'agit d'une personne réelle ou de l'équipe du site."
        ),
        "constat_contenu": "{ce_objet} peut servir à se faire passer pour une autre personne.",
        "constat_compte": "Ton compte semble se faire passer pour une autre personne ou pour l'équipe de PromptHub.",
        "enfreint": "Cela va à l'encontre de nos règles contre l'usurpation d'identité.",
        "eviter": [
            "Choisis un pseudo qui ne ressemble pas à celui d'une personne connue ou de l'équipe du site.",
            "N'utilise que des informations et des images qui t'appartiennent.",
            "Précise clairement quand un profil ou un contenu est une parodie.",
        ],
        "questions": [
            ("Quelqu'un utilise mon nom. Que faire ?",
             "Écris-nous depuis la page « Signaler un problème » avec le lien de son profil : nous vérifierons."),
            ("Puis-je changer de pseudo ?",
             "Oui, depuis les paramètres du compte, tant que le nouveau pseudo respecte cette règle."),
        ],
    },
    "fraude": {
        "titre": "Fraude et détournement du site",
        "court": "Fraude et détournement du site",
        "categorie": "Règles de la communauté",
        "resume": "Le site doit rester fiable et sûr. Les tentatives de le détourner ou de tromper des membres sont interdites.",
        "interdits": [
            "Essayer d'accéder au compte d'un autre membre ou de contourner la sécurité du site",
            "Exploiter une faille au lieu de la signaler",
            "Collecter automatiquement les données ou les e-mails des membres",
            "Proposer des arnaques, de faux concours ou de fausses offres",
            "Utiliser les outils d'IA du site (générateur, idées) de façon automatisée pour surcharger le service",
        ],
        "precision": (
            "Si tu découvres une faille, ne l'utilise pas : préviens-nous. Nous préférons te remercier que te sanctionner."
        ),
        "constat_contenu": "{ce_objet} peut servir à tromper des membres ou à détourner le site.",
        "constat_compte": "Ton compte a été utilisé pour tromper des membres ou détourner le site.",
        "enfreint": "Cela va à l'encontre de nos règles contre la fraude et le détournement du site.",
        "eviter": [
            "N'utilise pas de scripts qui envoient des requêtes en boucle au site.",
            "Ne demande jamais le mot de passe ou le code d'un autre membre.",
            "Signale toute faille plutôt que de la tester.",
        ],
        "questions": [
            ("Puis-je automatiser l'utilisation du générateur ?",
             "Non. Le générateur et l'outil d'idées sont prévus pour un usage humain, avec des limites par minute."),
            ("Que faire si je reçois un message suspect d'un membre ?",
             "Ne clique sur aucun lien, ne donne aucune information et signale-le."),
        ],
    },
    "droits_auteur": {
        "titre": "Droits d'auteur",
        "court": "Droits d'auteur",
        "categorie": "Conditions d'utilisation",
        "resume": "Nous n'autorisons pas le partage ou l'envoi de contenu qui enfreint les droits de propriété intellectuelle d'un tiers.",
        "interdits": [
            "Partager du contenu qui appartient à un tiers sans son autorisation, sauf si une exception juridique s'applique",
            "Promouvoir ou partager des liens vers du contenu qui facilite la violation de droits d'auteur",
            "Republier le prompt d'un autre membre ou d'un autre site en le présentant comme le tien",
        ],
        "precision": (
            "Tu peux enfreindre les droits d'auteur d'un tiers même si tu mentionnes le nom du propriétaire, si tu déclares ne pas avoir "
            "l'intention d'enfreindre des droits d'auteur, si tu modifies l'œuvre ou si tu y ajoutes ton propre contenu."
        ),
        "constat_contenu": "{ce_objet} peut inclure un contenu qui enfreint les droits d'auteur d'une autre personne.",
        "constat_compte": "Ton compte a partagé un contenu qui enfreint les droits d'auteur d'une autre personne.",
        "enfreint": "Cela va à l'encontre de nos Conditions d'utilisation en matière de propriété intellectuelle.",
        "eviter": [
            "Ne partage que des vidéos et des textes que tu as créés ou que tu as le droit de diffuser.",
            "Quand tu t'inspires d'un prompt, réécris-le avec tes mots et cite sa source.",
            "Pour une vidéo d'un autre créateur, partage son lien d'origine plutôt qu'une copie.",
        ],
        "questions": [
            ("Pourquoi ma vidéo a-t-elle été supprimée alors que je cite l'auteur ?",
             "Citer l'auteur ne remplace pas son autorisation. Le contenu peut enfreindre ses droits même avec une mention."),
            ("Puis-je partager le lien d'une vidéo YouTube ?",
             "Oui, partager le lien d'une vidéo publiée légalement est permis. Partager une copie ou un lien vers une copie illégale ne l'est pas."),
            ("Que faire si je pense que la suppression est une erreur ?",
             "Ouvre le détail de la décision dans ton tableau de bord puis « Voir les options » : tu peux y faire appel tant que la sanction est en cours."),
        ],
    },
    "vie_privee": {
        "titre": "Vie privée et dénigrement",
        "court": "Atteinte à la vie privée ou dénigrement",
        "categorie": "Règles de la communauté",
        "resume": "Personne ne doit être exposé ou rabaissé publiquement sur PromptHub. Nous protégeons la vie privée de chacun, membre ou non.",
        "interdits": [
            "Publier des informations personnelles d'un tiers (adresse, téléphone, e-mail, photos privées, captures de messages privés) sans son accord",
            "Diffuser des accusations, des rumeurs ou des propos destinés à salir la réputation d'une personne que l'on peut identifier",
            "Filmer ou enregistrer quelqu'un à son insu pour le publier",
            "Mettre dans un prompt, un commentaire ou une vidéo des données personnelles réelles de personnes",
        ],
        "precision": (
            "Cette règle s'applique que la personne soit membre du site ou non. Parler d'une personnalité publique à propos de ce qu'elle a fait en public "
            "est permis ; l'attaquer ou révéler sa vie privée ne l'est pas."
        ),
        "constat_contenu": "{ce_objet} peut porter atteinte à la vie privée d'une personne ou servir à la dénigrer.",
        "constat_compte": "Ton compte a publié des informations qui portent atteinte à la vie privée d'une personne ou servent à la dénigrer.",
        "enfreint": "Cela va à l'encontre de nos règles sur la vie privée et le dénigrement.",
        "eviter": [
            "Ne publie jamais le nom, l'adresse, le numéro ou la photo d'une personne sans son accord.",
            "Remplace les vrais noms par des exemples fictifs dans tes prompts.",
            "Ne publie pas de capture d'une conversation privée.",
        ],
        "questions": [
            ("Une publication me concerne et je n'ai pas donné mon accord. Que faire ?",
             "Écris-nous depuis la page « Signaler un problème » en indiquant où se trouve la publication : nous l'examinerons en priorité."),
            ("Pourquoi cette règle est-elle plus stricte que les autres ?",
             "Parce qu'une atteinte à la vie privée est difficile à réparer. Les sanctions peuvent donc être plus sévères, dès le premier manquement."),
        ],
    },
    "autre": {
        "titre": "Autres manquements",
        "court": "Autre manquement",
        "categorie": "Règles de la communauté",
        "resume": "Certains comportements ne rentrent dans aucune catégorie précise mais nuisent à la communauté ou au fonctionnement du site.",
        "interdits": [
            "Un comportement qui nuit à la communauté ou au bon fonctionnement du site",
            "Ne pas tenir compte d'un avertissement déjà reçu",
        ],
        "precision": (
            "Quand un manquement est de ce type, le message de l'équipe indique ce qui lui est reproché. "
            "Les règles de la communauté restent la référence."
        ),
        "constat_contenu": "{ce_objet} ne respecte pas les règles de PromptHub.",
        "constat_compte": "Ton activité ne respecte pas les règles de PromptHub.",
        "enfreint": "Cela va à l'encontre de nos Règles de la communauté.",
        "eviter": [
            "Lis le message de l'équipe : il explique précisément ce qui a posé problème.",
            "Relis les règles générales de la communauté.",
            "En cas de doute, écris-nous avant de publier.",
        ],
        "questions": [
            ("Pourquoi n'y a-t-il pas de règle précise pour mon cas ?",
             "Nous ne pouvons pas tout prévoir. Le message de l'équipe détaille la raison, et tu peux faire appel si tu n'es pas d'accord."),
        ],
    },
}

# L'ordre dans lequel les règles apparaissent sur /regles.
ORDRE = ["regles", "spam", "harcelement", "contenu", "usurpation", "fraude", "droits_auteur", "vie_privee", "autre"]

# Les questions qui valent pour toutes les règles (en bas de chaque page « Questions/réponses »).
QUESTIONS_COMMUNES = [
    ("Comment faire appel d'une décision ?",
     "Ouvre ton tableau de bord, choisis la décision, puis « Voir les options » et « Faire appel ». Explique ta situation : un administrateur lira ta demande."),
    ("Combien de temps dure une sanction ?",
     "Cela dépend de la sanction : un avertissement reste dans ton historique, une restriction ou une suspension dure 24 heures, 7 jours, 30 jours ou jusqu'à ce qu'un administrateur la lève."),
    ("Un appel accepté remet-il le contenu en ligne ?",
     "Non. Un appel accepté lève la sanction et peut te rendre l'accès aux fonctionnalités retirées. Un contenu qui enfreint réellement une règle reste supprimé."),
]


# ============================================================
# 2. Les pages de texte
# ============================================================
# Une section : titre, paragraphes, puces. Une section {"regle": "<clé>"} reprend automatiquement
# le texte de la règle (c'est ce qui rend « Lire en entier » cohérent avec la page de la règle).
TEXTES = {
    "conditions": {
        "titre": "Conditions d'utilisation",
        "resume": "Ce que tu peux attendre de PromptHub, et ce que nous attendons de toi.",
        "sections": [
            {"titre": "1. Bienvenue sur PromptHub", "paragraphes": [
                "PromptHub est une bibliothèque de prompts d'intelligence artificielle que les membres publient, copient, notent et commentent. "
                "En créant un compte ou en utilisant le site, tu acceptes ces conditions.",
                "Si tu n'es pas d'accord avec une partie de ces conditions, n'utilise pas le site.",
            ]},
            {"titre": "2. Ton compte", "puces": [
                "Tu dois fournir des informations exactes et garder ton mot de passe secret.",
                "Tu es responsable de ce qui se passe depuis ton compte.",
                "Un compte est personnel : ne le prête pas et ne le vends pas.",
                "Tu peux supprimer ton compte à tout moment depuis les paramètres.",
            ]},
            {"titre": "3. Ce que tu publies", "paragraphes": [
                "Tu restes propriétaire de tes prompts, de tes commentaires et de tes vidéos. En les publiant, tu nous autorises à les afficher "
                "sur PromptHub et à permettre aux autres membres de les consulter et de les copier.",
                "Tu garantis que tu as le droit de publier ce que tu publies. Les règles ci-dessous précisent ce qui est interdit.",
            ]},
            {"titre": "4. Les règles de la communauté", "paragraphes": [
                "Les sections suivantes détaillent chaque règle. Elles s'appliquent à tout ce que tu fais sur PromptHub : prompts, commentaires, "
                "vidéos, messages, pseudo et profil.",
            ]},
            {"regle": "regles"},
            {"regle": "spam"},
            {"regle": "harcelement"},
            {"regle": "contenu"},
            {"regle": "usurpation"},
            {"regle": "fraude"},
            {"regle": "droits_auteur"},
            {"regle": "vie_privee"},
            {"regle": "autre"},
            {"titre": "5. Les outils d'IA du site", "puces": [
                "Le générateur de prompts et l'outil d'idées sont fournis pour ton usage personnel.",
                "Ils peuvent donner des résultats imparfaits : relis toujours ce que tu publies.",
                "Tu restes responsable des prompts que tu crées avec ces outils.",
                "Leur usage peut être limité en cas d'abus.",
            ]},
            {"titre": "6. La messagerie", "paragraphes": [
                "Les conversations privées sont réservées aux membres concernés. L'équipe ne les lit pas, sauf pour examiner un message qui a été signalé.",
                "Les règles de la communauté s'appliquent aussi aux messages et aux groupes.",
            ]},
            {"titre": "7. Sanctions et appel", "paragraphes": [
                "Si une règle n'est pas respectée, nous pouvons supprimer un contenu, restreindre des fonctionnalités, envoyer un avertissement, "
                "suspendre ou bannir un compte. Nous t'expliquons toujours la raison et la règle concernée dans ton tableau de bord.",
                "Tu peux faire appel d'une décision tant qu'elle est en cours. Tu trouveras le détail sur la page « Application des règles ».",
            ]},
            {"titre": "8. Disponibilité du site", "paragraphes": [
                "Nous faisons de notre mieux pour que le site fonctionne en continu, mais nous ne pouvons pas le garantir. "
                "PromptHub peut être interrompu pour maintenance ou pour des raisons techniques.",
            ]},
            {"titre": "9. Modifications de ces conditions", "paragraphes": [
                "Ces conditions peuvent évoluer. Quand elles changent de façon importante, nous te prévenons sur le site. "
                "Continuer à utiliser PromptHub après un changement signifie que tu l'acceptes.",
            ]},
            {"titre": "10. Nous contacter", "paragraphes": [
                "Pour une question sur ces conditions ou un problème, utilise la page « Signaler un problème » du menu.",
            ]},
        ],
    },
    "confidentialite": {
        "titre": "Politique de confidentialité",
        "resume": "Quelles informations PromptHub garde sur toi, pourquoi, et ce que tu peux en faire.",
        "sections": [
            {"titre": "1. Ce que nous collectons", "puces": [
                "Les informations de ton compte : pseudo, nom, prénom, adresse e-mail, et un mot de passe que nous ne gardons que sous forme chiffrée.",
                "Quand tu te connectes avec un réseau social (Google, GitHub, Facebook, LinkedIn) : l'identifiant et l'adresse e-mail que ce réseau nous transmet.",
                "Ce que tu publies : prompts, commentaires, notes, favoris, vidéos, informations de profil, messages et images envoyés.",
                "Des données techniques de sécurité : tentatives de connexion, adresses IP, journal des actions importantes.",
            ]},
            {"titre": "2. Pourquoi nous les utilisons", "puces": [
                "Faire fonctionner le site (connexion, bibliothèque, messagerie, notifications).",
                "Protéger les membres et le site (détection des abus, sanctions, sécurité du compte).",
                "T'envoyer des e-mails utiles : confirmation d'adresse, réinitialisation de mot de passe, décisions de modération.",
            ]},
            {"titre": "3. Ce que voient les autres membres", "paragraphes": [
                "Ton pseudo, les informations que tu choisis d'afficher sur ton profil, tes prompts, tes commentaires et tes vidéos sont visibles par les autres membres. "
                "Ton adresse e-mail n'est jamais affichée.",
                "Tes conversations privées ne sont visibles que par les personnes concernées. L'équipe ne les lit pas, sauf pour examiner un message signalé.",
            ]},
            {"titre": "4. Avec qui nous partageons des données", "paragraphes": [
                "Nous ne vendons pas tes données. Elles ne sont partagées que lorsque c'est nécessaire au fonctionnement du site : le service d'envoi d'e-mails et, "
                "si tu l'utilises, le réseau social avec lequel tu te connectes.",
                "Nous pouvons aussi les communiquer si la loi l'exige.",
            ]},
            {"titre": "5. Combien de temps nous les gardons", "puces": [
                "Les données de ton compte restent tant que ton compte existe.",
                "Quand tu supprimes ton compte, tes données personnelles, tes favoris, tes notes et tes messages sont effacés.",
                "Les sanctions et le journal de sécurité peuvent être conservés plus longtemps pour protéger la communauté. Pour un bannissement, seule une empreinte "
                "de l'adresse e-mail est conservée, afin d'empêcher une nouvelle inscription.",
            ]},
            {"titre": "6. Tes droits", "puces": [
                "Consulter les informations de ton compte et les modifier depuis ton profil et les paramètres.",
                "Supprimer ton compte et les données qui y sont liées.",
                "Comprendre une décision de modération et la contester avec « Faire appel ».",
                "Nous demander des précisions sur l'usage de tes données.",
            ]},
            {"titre": "7. Cookies", "paragraphes": [
                "PromptHub utilise un cookie de session pour te garder connecté et protéger ton compte. Il ne sert pas à la publicité. "
                "Ton navigateur garde aussi ton choix de thème clair ou sombre.",
            ]},
            {"titre": "8. Sécurité", "paragraphes": [
                "Nous protégeons les données avec des mots de passe chiffrés, des en-têtes de sécurité et des limites contre les essais répétés. "
                "Aucun site n'est totalement à l'abri : choisis un mot de passe long et ne le réutilise pas ailleurs.",
            ]},
            {"titre": "9. Enfants", "paragraphes": [
                "PromptHub n'est pas destiné aux enfants qui n'ont pas l'âge requis pour utiliser un service en ligne dans leur pays. "
                "Si tu penses qu'un enfant a créé un compte, signale-le-nous.",
            ]},
            {"titre": "10. Changements et contact", "paragraphes": [
                "Nous mettrons cette page à jour quand nos pratiques changent. Pour toute question, utilise la page « Signaler un problème » du menu.",
            ]},
        ],
    },
    "application": {
        "titre": "Application de nos règles",
        "resume": "Comment nous décidons, ce qui peut t'arriver et comment tu peux réagir.",
        "sections": [
            {"titre": "Comment nous repérons un problème", "paragraphes": [
                "Un problème est repéré par l'équipe de modération. Bientôt, les membres pourront aussi signaler un contenu ou un message.",
                "Un administrateur lit le contenu concerné, le compare à la règle et décide. Aucune sanction n'est décidée sans lecture humaine.",
            ]},
            {"titre": "Ce que nous pouvons faire", "puces": [
                "Supprimer un contenu (une vidéo ou un prompt) : tu en vois un aperçu et la règle concernée dans ton tableau de bord.",
                "T'envoyer un avertissement : tu dois le lire et cliquer sur « J'ai compris » ; il reste ensuite dans ton historique.",
                "Restreindre des fonctionnalités : par exemple publier des prompts, partager des vidéos, utiliser le générateur ou l'outil d'idées, ou copier des prompts.",
                "Suspendre ton compte : tu ne peux plus utiliser le site pendant la durée indiquée.",
                "Bannir ton compte, dans les cas les plus graves : la décision est définitive.",
            ]},
            {"titre": "Comment nous choisissons", "paragraphes": [
                "Nous tenons compte de la gravité du manquement, de l'intention probable et de ton historique. Un premier manquement léger entraîne en général un avertissement. "
                "Un contenu qui porte atteinte à la vie privée ou qui met des personnes en danger peut être sanctionné plus durement, dès la première fois.",
            ]},
            {"titre": "Ce que tu peux faire", "puces": [
                "Voir les détails de chaque décision dans ton tableau de bord, même après avoir cliqué sur « J'ai compris ».",
                "Faire appel tant que la sanction est en cours : un administrateur relit ta demande. Après un refus, tu peux refaire une demande au bout de 24 heures.",
                "Si la sanction est levée ou terminée, tu ne peux plus demander d'examen, mais la décision reste visible dans ton historique.",
            ]},
            {"titre": "Ce qu'un appel accepté change", "paragraphes": [
                "Un appel accepté lève la sanction et rend l'accès aux fonctionnalités que l'administrateur juge opportun de rendre. Il ne remet pas en ligne un contenu "
                "qui enfreint réellement une règle.",
            ]},
        ],
    },
    "mises-a-jour": {
        "titre": "Comment nous mettons à jour nos règles",
        "resume": "Nos règles évoluent avec le site et avec ses membres.",
        "sections": [
            {"titre": "Pourquoi elles changent", "paragraphes": [
                "PromptHub grandit : de nouvelles fonctionnalités (messagerie, vidéos, fil d'actualités...) appellent de nouvelles règles. "
                "Nous ajustons aussi nos règles quand elles sont trop floues ou quand de nouveaux abus apparaissent.",
            ]},
            {"titre": "Comment nous te prévenons", "paragraphes": [
                "Pour un changement important, nous te le disons sur le site. La date de la dernière mise à jour est indiquée en bas de chaque page de règles.",
            ]},
            {"titre": "Ce qui s'applique", "paragraphes": [
                "Une nouvelle règle ne s'applique qu'à ce qui se passe après son entrée en vigueur. Les décisions déjà prises restent consultables dans ton tableau de bord.",
            ]},
            {"titre": "Donner ton avis", "paragraphes": [
                "Tu peux nous dire ce que tu penses d'une règle ou d'une décision avec « Donner votre avis » dans ton tableau de bord, ou depuis la page « Signaler un problème ».",
            ]},
        ],
    },
}

# La date de la dernière relecture, affichée en bas des pages de règles.
DERNIERE_MISE_A_JOUR = "décembre 2026"


# ============================================================
# 3. Petites fonctions utilisées aussi par le tableau de bord
# ============================================================
def cle_de_motif(libelle, motifs):
    """Retrouve la clé d'une règle à partir du libellé du motif (anciennes sanctions sans clé)."""
    for cle, texte in motifs.items():
        if texte == libelle:
            return cle
    return "regles"


def regle_de(cle):
    """La règle de cette clé, ou la règle générale quand la clé est inconnue."""
    return REGLES.get(cle) or REGLES["regles"]


def est_suspendu():
    """True si le membre connecté ne peut plus utiliser le site (suspension en cours)."""
    identifiant = session.get("utilisateur_id")
    if not identifiant:
        return False
    import sanctions

    return sanctions.sanction_bloquante(identifiant) is not None or sanctions.compte_ferme(identifiant) is not None


def est_ferme():
    """True si le membre connecté a un compte fermé (en attente d'effacement : voir donnees_membre.py)."""
    identifiant = session.get("utilisateur_id")
    if not identifiant:
        return False
    import sanctions

    return sanctions.compte_ferme(identifiant) is not None


# ============================================================
# 4. Les pages
# ============================================================
def contexte_commun():
    return {"suspendu": est_suspendu(), "compte_ferme": est_ferme(), "mise_a_jour": DERNIERE_MISE_A_JOUR}


@regles.get("/regles")
def page_regles():
    lignes = [dict(REGLES[cle], cle=cle) for cle in ORDRE]
    return render_template("regles_index.html", regles=lignes, textes=TEXTES, **contexte_commun())


@regles.get("/regles/<cle>")
def page_regle(cle):
    if cle in TEXTES:
        return render_template("regles_texte.html", texte=TEXTES[cle], cle=cle, regles=REGLES, **contexte_commun())
    regle = REGLES.get(cle)
    if regle is None:
        abort(404)
    return render_template("regle.html", regle=regle, cle=cle, liberte=LIBERTE, **contexte_commun())


@regles.get("/regles/<cle>/questions")
def page_questions(cle):
    regle = REGLES.get(cle)
    if regle is None:
        abort(404)
    return render_template(
        "regle_questions.html", regle=regle, cle=cle, questions=list(regle["questions"]) + QUESTIONS_COMMUNES, **contexte_commun()
    )


def enregistrer_regles(application):
    """À appeler une fois dans app.py : active les pages /regles."""
    application.register_blueprint(regles)
    