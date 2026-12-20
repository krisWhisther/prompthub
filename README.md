# PromptHub

PromptHub est une bibliothèque de prompts pour l'intelligence artificielle : on y crée un compte, on y publie ses prompts, on cherche, on note et on commente ceux des autres, on discute avec les membres et on génère un prompt à partir de quelques mots-clés.

Le projet est écrit en **Python (Flask)** avec une base **SQLite**, et du HTML, CSS et JavaScript sans framework. Un petit serveur **Java** (facultatif) propose des idées de prompts : sur la page d'accueil et dans le générateur.

## Ce que fait le site

- **Comptes** : inscription avec confirmation de l'adresse e-mail par un code, connexion, mot de passe oublié (par un code à 6 chiffres ou par un lien, reçus par e-mail), changement de mot de passe, connexion avec Google, GitHub, Facebook ou LinkedIn (si les identifiants du réseau sont configurés).
- **Bibliothèque** : prompts classés en 6 catégories, tags libres, favoris, notes de 1 à 5 étoiles, commentaires avec 👍 / 👎, modification et suppression de ses propres prompts.
- **Messagerie** : conversations privées et groupes, en temps réel (WebSocket), accusés de lecture, indicateur « est en train d'écrire », envoi d'images.
- **Générateur de prompts** : on tape quelques mots-clés (« quiz, la Révolution française, collégiens, 10 questions ») et le site propose trois prompts prêts à l'emploi, publiables dans la bibliothèque. Il fonctionne avec des règles, sans intelligence artificielle externe, donc sans clé ni frais. Le bouton « Une idée au hasard » (et la tuile « Idée du moment » de l'accueil, avec son lien « En faire un prompt ») partent d'une idée proposée par le serveur Java.
- **Espace personnel** : profil, « à propos de moi », vidéos, favoris, notifications.
- **Administrateur** : modifier ou supprimer n'importe quel prompt ou commentaire.
- **Tour de contrôle** (page `/admin`, réservée aux administrateurs) : tableau de bord, activité du site en direct, journal de tout ce qui s'y fait (qui, quoi, quand), liste et fiche des membres.
- **Sanctions** (depuis la fiche d'un membre, dans la tour de contrôle) : avertissement, suspension, restriction de fonctionnalités, suppression d'un contenu, bannissement, demande d'examen (appel), nomination d'administrateurs, suppression d'un compte.
- **Tableau de bord du membre** (page `/tableau-de-bord`, bouton sur le profil et dans le menu) : statistiques, santé du profil, historique de toutes les décisions, détails de chacune, règle concernée, appel. Les **règles d'usage et de confidentialité** (brouillons) sont publiques sur `/regles`.

## Installation

Il faut **Python 3.10 ou plus récent**. Les commandes ci-dessous sont pour PowerShell (Windows), dans le dossier du projet.

1. Créer l'environnement virtuel (une seule fois) :

    ```powershell
    python -m venv .venv
    ```

2. L'activer (à chaque nouvelle fenêtre de terminal) :

    ```powershell
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
    .venv\Scripts\Activate.ps1
    ```

    Le terminal affiche `(.venv)` au début de la ligne quand c'est bon. Sans cela, le lancement échoue avec `ModuleNotFoundError: No module named 'authlib'`.

3. Installer les bibliothèques (une seule fois) :

    ```powershell
    pip install -r requirements.txt
    ```

## Lancer le site

```powershell
python app.py
```

Puis ouvrir <http://127.0.0.1:5050> dans le navigateur. Pour arrêter le serveur : `Ctrl + C`.

Au premier lancement, le site crée tout seul :

- la base de données `prompthub.db` (avec les prompts de départ de `prompts_depart.sql`, ajoutés **une seule fois**) ;
- la clé secrète des sessions, `secret_key.txt`.

## Configuration

Quatre fichiers restent **uniquement sur ton ordinateur** : ils contiennent des secrets et sont listés dans `.gitignore`, donc Git ne les envoie jamais sur GitHub. Ne les partage pas et ne les colle jamais dans un message.

| Fichier | Rôle | Obligatoire ? |
| --- | --- | --- |
| `secret_key.txt` | Clé qui protège les sessions de connexion. Créé automatiquement. | Non (créé seul) |
| `admin_config.json` | Les adresses e-mail des administrateurs. | Non |
| `email_config.json` | Le compte qui envoie les e-mails (codes de confirmation, mot de passe oublié). | Non |
| `oauth_config.json` | Les identifiants de la connexion avec Google, GitHub, Facebook, LinkedIn. | Non |

Sans `email_config.json`, le site fonctionne quand même : les codes et les liens de réinitialisation s'affichent dans le terminal où tourne le serveur.

### `admin_config.json`

```json
{
    "emails": ["ton.adresse@exemple.com"]
}
```

Un compte devient administrateur quand son adresse figure dans cette liste **et** qu'il a confirmé cette adresse avec le code reçu par e-mail. Redémarre le serveur après avoir modifié le fichier.

Les comptes de cette liste sont les **propriétaires** du site : la tour de contrôle les affiche comme « Propriétaire ». Les autres administrateurs, nommés par un propriétaire depuis la fiche d'un membre, sont de simples « Administrateurs ».

### `email_config.json`

```json
{
    "serveur": "smtp.exemple.com",
    "port": 465,
    "adresse": "expediteur@exemple.com",
    "mot_de_passe": "le-mot-de-passe-du-compte"
}
```

Le serveur d'e-mails doit accepter la connexion SSL (port 465 par défaut). Avec Gmail, il faut un « mot de passe d'application », pas le mot de passe habituel du compte.

### `oauth_config.json`

```json
{
    "google": {"client_id": "...", "client_secret": "..."},
    "github": {"client_id": "...", "client_secret": "..."},
    "facebook": {"client_id": "...", "client_secret": "..."},
    "linkedin": {"client_id": "...", "client_secret": "..."}
}
```

Seuls les réseaux présents dans ce fichier sont actifs ; les autres affichent « Bientôt disponible ». Dans la console du réseau (Google, GitHub...), l'adresse de retour à déclarer est de la forme `http://127.0.0.1:5050/connexion/google/retour` (remplace `google` par le nom du réseau).

## Le serveur Java d'idées (facultatif)

Ce petit serveur propose une idée de prompt (144 idées possibles, dans les 6 catégories de la bibliothèque). Il alimente :

- la tuile « Idée du moment » de la page d'accueil, avec son lien « En faire un prompt » qui ouvre le générateur déjà rempli (le visiteur passe d'abord par la connexion) ;
- le bouton « Une idée au hasard » de la page `/generateur`, qui respecte la catégorie choisie dans « Affiner ».

Le navigateur ne parle jamais directement au serveur Java : il appelle le site (`/api/idee`), et c'est Flask qui interroge le serveur Java, sur ton ordinateur seulement (`127.0.0.1:8081`). Quand le serveur Java est arrêté, le site affiche « Le serveur Java ne répond pas… » et tout le reste fonctionne normalement. Dans un deuxième terminal, dans le dossier du projet :

```powershell
java "-Dfile.encoding=UTF-8" IdeeServeur.java
```

Tests : <http://127.0.0.1:8081/api/idee> (directement) et <http://127.0.0.1:5050/api/idee> (par le site). Une catégorie précise se demande avec `?categorie=` suivi de son nom. Il faut un JDK (Java 11 ou plus récent).

Pour ajouter des idées, ouvre `IdeeServeur.java` : chaque catégorie a une liste de modèles de phrases et une liste de sujets, que le serveur combine au hasard. Ajoute une ligne à l'une des deux listes (sans oublier la virgule à la fin de la ligne précédente), puis relance le serveur.

## La tour de contrôle (`/admin`)

Connecté avec un compte administrateur, ouvre le menu (la grille en haut à droite) puis « Tour de contrôle », ou va directement sur `/admin`. Pour un membre ordinaire, la page n'existe pas (erreur 404) ; un visiteur déconnecté est d'abord envoyé à la connexion.

| Vue | Ce qu'elle montre |
| --- | --- |
| Tableau de bord | Les chiffres clés, les courbes (inscriptions, activité, visiteurs, membres actifs, heures de pointe), les prompts et membres les plus actifs, la sécurité et l'état du serveur. |
| En direct | Chaque action qui se passe sur le site, à l'instant où elle se passe, et les membres en ligne. |
| Journal | Tout l'historique, avec des filtres (type, gravité, membre, adresse IP, dates, recherche). |
| Membres | La liste des comptes, les demandes d'examen à traiter, et la fiche de chacun (chiffres, adresses IP, dernières actions, sanctions). |

**Vie privée** : le journal garde *qui a fait quoi et quand*, jamais le contenu des messages privés (on voit seulement « message envoyé » dans telle conversation), jamais un mot de passe ni un code. Les adresses e-mail des connexions échouées sont masquées (`a***@exemple.com`). Les actions d'un administrateur sur le contenu d'un autre membre sont signalées dans la catégorie « Administration ».

**Conservation** : les événements sont gardés 12 mois (sauf les actions d'administration, gardées sans limite), les adresses IP 90 jours, les visites 90 jours. Le nettoyage est automatique.

Les tables du journal se créent toutes seules au premier lancement : il n'y a rien à installer.

## Les sanctions : avertir, suspendre, restreindre, retirer un contenu, bannir

Dans la tour de contrôle, ouvre la vue « Membres » puis la fiche d'un membre : le panneau « Modération » propose les actions auxquelles tu as droit.

| Action | Ce qui se passe | Qui peut |
| --- | --- | --- |
| Avertir | Une fenêtre s'ouvre à la prochaine visite du membre ; elle ne se ferme qu'avec « J'ai compris ». Il reçoit aussi une notification et un e-mail. | Propriétaire et administrateurs |
| Suspendre (24 heures, 7 jours, 30 jours ou sans date de fin) | Le membre ne peut plus rien faire sur le site. Après sa connexion, il arrive sur la page « Compte suspendu ! » (motif, message, bouton « Demander un examen »). Ses connexions en direct sont coupées. | Propriétaire et administrateurs |
| Restreindre (24 heures, 7 jours, 30 jours ou sans date de fin) | Le membre garde son compte mais perd les fonctionnalités que tu coches : publier des prompts, partager des vidéos, le générateur, les idées (outil Java), copier un prompt. Il le voit dans son tableau de bord. | Propriétaire et administrateurs |
| Retirer un contenu | Supprime un prompt ou une vidéo du membre. Une copie reste visible par lui dans son tableau de bord (aperçu, règle concernée). | Propriétaire et administrateurs |
| Bannir | Comme une suspension sans fin, sans demande d'examen possible. Son adresse e-mail (avec ses variantes `+quelquechose`, et les points d'une adresse Gmail) et son compte de réseau social ne peuvent plus servir à créer un compte. | Propriétaire |
| Lever une sanction | La suspension ou le bannissement s'arrête tout de suite. | Propriétaire et administrateurs (suspension) ; propriétaire seul (bannissement) |
| Nommer ou retirer un administrateur | Donne ou retire l'accès à la tour de contrôle. | Propriétaire |
| Supprimer le compte | Ferme le compte **en deux temps** (voir « Vos données et la suppression en deux temps » plus bas) ; il faut retaper le pseudo. | Propriétaire |

Les règles :

- Personne ne peut agir sur son propre compte ni sur celui du propriétaire. Un administrateur nommé ne peut agir que sur des membres ordinaires.
- Suspendre, bannir, lever, nommer, retirer, supprimer et accepter un examen demandent de **retaper ton mot de passe PromptHub** (5 erreurs en 15 minutes bloquent ces actions un moment). Avertir ne le demande pas. Un compte créé avec un réseau social n'a pas de mot de passe PromptHub : il ne peut donc qu'avertir ou refuser une demande d'examen.
- Le membre peut faire appel (10 à 1000 caractères), une demande à la fois, tant que la décision est en cours (avertissement, suspension, restriction ou contenu retiré ; pas pour un bannissement). Si elle est refusée, il peut en refaire une après 24 heures. **Accepter un appel lève seulement la sanction : un contenu supprimé n'est jamais remis en ligne.** Pour une restriction, tu choisis les fonctionnalités rendues ; les autres restent restreintes. Les demandes à traiter s'affichent en haut de la liste des membres, avec une pastille sur « Membres » dans le menu.
- Une sanction levée (ou terminée) reste consultable dans le tableau de bord du membre, mais il ne peut plus demander d'examen.
- Le blocage du bouton « Copier » d'un membre restreint se fait dans le navigateur seulement : un texte affiché à l'écran peut toujours être recopié à la main. Les autres restrictions (publier, vidéos, générateur, idées) sont refusées par le serveur.
- Chaque action est notée dans le journal (catégorie « Administration », gardée sans limite). Sans `email_config.json`, les e-mails envoyés aux membres s'affichent dans le terminal du serveur.
- Les adresses bannies ne sont pas gardées en clair, seulement une empreinte calculée avec la clé `secret_key.txt` : ne change pas ce fichier, sinon les bannissements existants ne bloqueraient plus les inscriptions.
- Quand un compte est supprimé, ses sanctions restent dans la base avec son pseudo (sans son numéro de compte) ; ses demandes d'examen sont effacées.
- Un compte fermé (« En suppression ») ne peut plus recevoir de sanction : les boutons de sa fiche se limitent à « Renvoyer le lien… » et « Effacer maintenant… ».

Les tables (`sanctions`, `examens`, `identites_bloquees`, `avis_moderation`) se créent toutes seules au premier lancement. La table `sanctions` est reconstruite une fois, automatiquement, pour accepter les nouveaux types (restriction, contenu retiré) : les sanctions existantes sont conservées.

## Vos données et la suppression en deux temps

**« Vos données »** (`/mes-donnees`, entrée « Vos données » du menu « Paramètres et confidentialité ») : chaque membre télécharge une copie de tout ce que PromptHub garde sur lui, dans un fichier ZIP :

- `lisez-moi.html` : tout, lisible dans un navigateur, sans connexion ;
- `donnees.json` : les mêmes informations pour un autre logiciel ;
- `images/` : les images de ses conversations.

Le ZIP contient le compte, le profil, les prompts, favoris, notes, commentaires, vidéos, les **conversations entières** (les messages des autres membres y sont aussi), les décisions de modération reçues, les signalements envoyés (jamais la décision de l'équipe) et l'historique d'activité. Jamais le mot de passe. Le téléchargement demande le mot de passe (une case à cocher pour un compte de réseau social), est limité à 3 fois par jour, et reste possible quand le compte est **suspendu, banni ou fermé** : le bouton « Télécharger vos données » figure sur les pages « Compte suspendu », « Compte banni » et « Compte supprimé ».

**Supprimer le compte** (propriétaire, fiche du membre) se fait en deux temps :

1. **Tout de suite** : une archive des données est préparée et gardée sur le serveur (`televersements/archives/`) ; un lien personnel de téléchargement est envoyé par e-mail ; les données du compte sont effacées du site ; le membre ne peut plus que télécharger ses données (page « Compte supprimé »). La fiche affiche « En suppression », avec la date d'effacement et l'état de l'e-mail. Cette étape ne peut pas être annulée.
2. **30 jours plus tard** : le compte, l'archive et le lien sont effacés définitivement, automatiquement (au démarrage du site, puis une fois par heure). Le propriétaire peut aussi le faire tout de suite (« Effacer maintenant… ») ou renvoyer le lien par e-mail (« Renvoyer le lien… »).

Ce qui reste après l'effacement définitif : les prompts écrits par le compte (sans auteur), et l'historique de l'équipe (sanctions, signalements, journal) avec le pseudo mais sans le numéro de compte. Pendant les 30 jours, le pseudo et l'e-mail restent réservés. Si l'e-mail du lien n'a pas pu partir, la fiche l'indique : « Renvoyer le lien… » le renvoie. Un compte sans adresse e-mail (réseau social) télécharge ses données en se connectant.

Dans `.gitignore`, `televersements/` est déjà ignoré : les archives ne partent jamais sur GitHub. Les colonnes `supprime_le` et `purge_le` (table `utilisateurs`) et la table `archives_donnees` se créent toutes seules au premier lancement.

## Le tableau de bord du membre et les règles

| Adresse | Contenu |
| --- | --- |
| `/tableau-de-bord` | Accueil : alerte éventuelle, statistiques des 30 derniers jours, interactions. Onglets Statistiques, Contenu, Historique. |
| `/tableau-de-bord/etat` | Santé du profil : problèmes liés au contenu, fonctionnalités (Actif ou Restreint), historique, « En savoir plus », « Donner mon avis ». |
| `/tableau-de-bord/sanction/<n>` | Détails d'une décision : pourquoi, règle, message de l'équipe, options. Ouvert aussi depuis la notification. |
| `/regles` | Les règles de la communauté, conditions d'utilisation et confidentialité (**brouillons**, publics). |
| `/assistance` | L'Espace Assistance (Menu > Aide et assistance) : « Vos signalements », « Vos alertes », aide, règles. Réservé aux membres. |
| `/assistance/signalements` | Les signalements que tu as envoyés, avec leur état : « En cours d'examen » puis « Pris en compte » (la décision de l'équipe n'est jamais montrée). |
| `/assistance/signalements/<n>` | Le détail d'un signalement : date et heure, motif, ce que tu as écrit. Ouvert aussi depuis la notification de remerciement. |
| `/a-propos` | Version, bibliothèques open source, confidentialité et conditions (public). |
| `/mes-donnees` | « Vos données » : télécharger une copie de ses données (aussi pour un compte suspendu, banni ou fermé). |
| `/compte-supprime` | La page d'un compte fermé, en attente de l'effacement définitif (30 jours). |
| `/donnees/<jeton>` | Le lien personnel reçu par e-mail pour télécharger l'archive d'un compte fermé (sans connexion). |

Les textes des règles sont dans `regles.py` (un dictionnaire par règle) : relis-les et complète-les avant la mise en ligne.

## Mot de passe oublié : un code ou un lien

Sur la page de connexion, « Mot de passe oublié ? » demande l'adresse e-mail. Le site envoie **un seul e-mail** qui contient deux façons de continuer, valables 30 minutes. Utiliser l'une annule l'autre.

| Méthode | Ce qui se passe |
| --- | --- |
| Le code à 6 chiffres | Une page s'ouvre aussitôt pour le taper. Code bon : la personne est connectée et arrive sur l'accueil, où une fenêtre lui propose de choisir un nouveau mot de passe (elle peut cliquer sur « Plus tard »). |
| Le lien | Il ouvre la page « Nouveau mot de passe ». Une fois changé, la personne se reconnecte avec le nouveau. |

**Changer son mot de passe plus tard** : menu, « Paramètres et confidentialité », « Sécurité du compte ». Après une connexion par code, on peut changer sans taper l'ancien mot de passe tant que la session reste ouverte ; sinon l'ancien est demandé. Si la personne n'a rien changé avant de se déconnecter, une fenêtre lui suggère de le faire à sa connexion suivante avec l'ancien mot de passe (une seule fois).

**Sécurité** : le code est généré par le site et n'est jamais gardé en clair (la base ne contient qu'une empreinte calculée avec `secret_key.txt`). Cinq codes faux pour une même adresse annulent le code (le lien reste valable), 30 codes faux depuis une même adresse IP bloquent la saisie 30 minutes, et il y a 3 e-mails au maximum par heure et par adresse. Un code n'est créé que pour un compte dont l'e-mail est confirmé. Le site répond de la même façon que l'adresse ait un compte ou non. Les demandes, les codes refusés et les connexions par code apparaissent dans le journal de la tour de contrôle (jamais le code lui-même).

Sans `email_config.json`, le code et le lien s'affichent dans le terminal du serveur. Si l'e-mail n'arrive vraiment pas, l'outil de secours `changer_mot_de_passe.py` (voir « Outils ») change un mot de passe directement.

## Outils

### Supprimer un compte

```powershell
python supprimer_compte.py PSEUDO_OU_EMAIL
```

L'outil montre ce qui va être supprimé, demande de taper `OUI`, fait une copie de sécurité de la base (`sauvegarde_AAAAMMJJ-HHMMSS.db`) puis supprime le compte et ses données. Les prompts écrits par ce compte sont conservés, sans auteur. Ses sanctions restent dans l'historique, sans son numéro de compte. Un compte administrateur ne peut pas être supprimé avec cet outil. Arrête le serveur avant de le lancer. Il supprime tout de suite, sans les 30 jours ni l'archive. (Le propriétaire peut aussi fermer le compte d'un membre depuis sa fiche dans la tour de contrôle : c'est la suppression en deux temps, voir « Vos données et la suppression en deux temps ».)

### Changer un mot de passe (secours)

```powershell
python changer_mot_de_passe.py PSEUDO_OU_EMAIL
```

À utiliser quand l'e-mail de réinitialisation n'arrive pas. L'outil demande le nouveau mot de passe deux fois (sans l'afficher), applique les mêmes règles que le site, demande de taper `OUI`, fait une copie de sécurité de la base puis change le mot de passe. Arrête le serveur avant de le lancer.

### Sauvegarder la base

Tout le contenu du site est dans le fichier `prompthub.db`. Serveur arrêté, copier ce fichier suffit à faire une sauvegarde ; pour revenir en arrière, on remet la copie à sa place.

## Organisation des fichiers

| Fichier ou dossier | Contenu |
| --- | --- |
| `app.py` | Le serveur : comptes, bibliothèque, API. |
| `messagerie.py` | La messagerie (conversations, WebSocket, images). |
| `espace.py` | L'espace personnel, le menu latéral, les notifications. |
| `admin.py` | La tour de contrôle : journal d'activité, tableau de bord, direct, liste des membres. |
| `sanctions.py` | Les sanctions : avertissements, suspensions, restrictions, contenus retirés, bannissements, demandes d'examen, pages « Compte suspendu » et « Compte banni ». |
| `tableau_bord.py` | Le tableau de bord du membre (pages `/tableau-de-bord/...`, appel, avis). |
| `signalements.py` | Les signalements des membres (prompts, commentaires, profils, messages, groupes), leur file dans la tour de contrôle et la modération des groupes. |
| `assistance.py` | L'Espace Assistance (historique « Vos signalements », détail) et la page « À propos » avec la liste des bibliothèques open source. Le numéro de version affiché se change dans ce fichier (`VERSION`). |
| `regles.py` | Les règles de la communauté, conditions d'utilisation et confidentialité (pages `/regles/...`). |
| `generateur.py`, `generateur_donnees.py` | Le générateur de prompts : la logique, puis le vocabulaire et les modèles de phrases. |
| `schema.sql` | La structure de la base de données. |
| `prompts_depart.sql` | Les prompts ajoutés à la création d'une base neuve. |
| `donnees_membre.py` | « Vos données » (archive ZIP téléchargeable) et la suppression de compte en deux temps (fermeture, lien par e-mail, effacement définitif après 30 jours). |
| `supprimer_compte.py` | L'outil de suppression de compte (aussi utilisé par le site pour effacer les données d'un compte fermé). |
| `changer_mot_de_passe.py` | L'outil de secours pour changer un mot de passe. |
| `IdeeServeur.java` | Le serveur Java d'idées (facultatif). |
| `templates/` | Les pages HTML (dont `admin.html`, la tour de contrôle). |
| `static/` | Le CSS, le JavaScript et l'icône du site. |
| `televersements/` | Les images envoyées dans la messagerie, les images gardées comme preuve d'un signalement et les archives « Vos données » des comptes fermés (créé automatiquement, jamais sur GitHub). |

## Avant une mise en ligne

Le serveur lancé par `python app.py` est un serveur de développement (mode debug). Pour une vraie mise en ligne, il faudra notamment désactiver le mode debug, passer en HTTPS, protéger le cookie de session avec `Secure`, et utiliser un seul processus de serveur (la messagerie garde ses connexions WebSocket en mémoire).
