# PromptHub

PromptHub est une bibliothèque de prompts pour l'intelligence artificielle : on y crée un compte, on y publie ses prompts, on cherche, on note et on commente ceux des autres, on discute avec les membres et on génère un prompt à partir de quelques mots-clés.

Le projet est écrit en **Python (Flask)** avec une base **SQLite**, et du HTML, CSS et JavaScript sans framework. Un petit serveur **Java** (facultatif) propose des idées de prompts : sur la page d'accueil et dans le générateur.

## Ce que fait le site

- **Comptes** : inscription avec confirmation de l'adresse e-mail par un code, connexion, mot de passe oublié, connexion avec Google, GitHub, Facebook ou LinkedIn (si les identifiants du réseau sont configurés).
- **Bibliothèque** : prompts classés en 6 catégories, tags libres, favoris, notes de 1 à 5 étoiles, commentaires avec 👍 / 👎, modification et suppression de ses propres prompts.
- **Messagerie** : conversations privées et groupes, en temps réel (WebSocket), accusés de lecture, indicateur « est en train d'écrire », envoi d'images.
- **Générateur de prompts** : on tape quelques mots-clés (« quiz, la Révolution française, collégiens, 10 questions ») et le site propose trois prompts prêts à l'emploi, publiables dans la bibliothèque. Il fonctionne avec des règles, sans intelligence artificielle externe, donc sans clé ni frais. Le bouton « Une idée au hasard » (et la tuile « Idée du moment » de l'accueil, avec son lien « En faire un prompt ») partent d'une idée proposée par le serveur Java.
- **Espace personnel** : profil, « à propos de moi », vidéos, favoris, notifications.
- **Administrateur** : modifier ou supprimer n'importe quel prompt ou commentaire.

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
java -Dfile.encoding=UTF-8 IdeeServeur.java
```

Tests : <http://127.0.0.1:8081/api/idee> (directement) et <http://127.0.0.1:5050/api/idee> (par le site). Une catégorie précise se demande avec `?categorie=` suivi de son nom. Il faut un JDK (Java 11 ou plus récent).

Pour ajouter des idées, ouvre `IdeeServeur.java` : chaque catégorie a une liste de modèles de phrases et une liste de sujets, que le serveur combine au hasard. Ajoute une ligne à l'une des deux listes (sans oublier la virgule à la fin de la ligne précédente), puis relance le serveur.

## Outils

### Supprimer un compte

```powershell
python supprimer_compte.py PSEUDO_OU_EMAIL
```

L'outil montre ce qui va être supprimé, demande de taper `OUI`, fait une copie de sécurité de la base (`sauvegarde_AAAAMMJJ-HHMMSS.db`) puis supprime le compte et ses données. Les prompts écrits par ce compte sont conservés, sans auteur. Un compte administrateur ne peut pas être supprimé avec cet outil. Arrête le serveur avant de le lancer.

### Sauvegarder la base

Tout le contenu du site est dans le fichier `prompthub.db`. Serveur arrêté, copier ce fichier suffit à faire une sauvegarde ; pour revenir en arrière, on remet la copie à sa place.

## Organisation des fichiers

| Fichier ou dossier | Contenu |
| --- | --- |
| `app.py` | Le serveur : comptes, bibliothèque, API. |
| `messagerie.py` | La messagerie (conversations, WebSocket, images). |
| `espace.py` | L'espace personnel, le menu latéral, les notifications. |
| `generateur.py`, `generateur_donnees.py` | Le générateur de prompts : la logique, puis le vocabulaire et les modèles de phrases. |
| `schema.sql` | La structure de la base de données. |
| `prompts_depart.sql` | Les prompts ajoutés à la création d'une base neuve. |
| `supprimer_compte.py` | L'outil de suppression de compte. |
| `IdeeServeur.java` | Le serveur Java d'idées (facultatif). |
| `templates/` | Les pages HTML. |
| `static/` | Le CSS, le JavaScript et l'icône du site. |
| `televersements/` | Les images envoyées dans la messagerie (créé automatiquement, jamais sur GitHub). |

## Avant une mise en ligne

Le serveur lancé par `python app.py` est un serveur de développement (mode debug). Pour une vraie mise en ligne, il faudra notamment désactiver le mode debug, passer en HTTPS, protéger le cookie de session avec `Secure`, et utiliser un seul processus de serveur (la messagerie garde ses connexions WebSocket en mémoire).
