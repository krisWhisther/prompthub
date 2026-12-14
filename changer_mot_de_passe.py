"""PromptHub : choisit un nouveau mot de passe pour un compte, sans passer par l'e-mail.

À utiliser quand tu as oublié ton mot de passe ET que l'e-mail de réinitialisation n'arrive pas.
À lancer dans le dossier du projet, de préférence serveur arrêté (Ctrl + C dans son terminal) :

    python changer_mot_de_passe.py PSEUDO_OU_EMAIL

Exemple :

    python changer_mot_de_passe.py Kris_Whisther

Ce que fait le script :
  1. il cherche le compte et te le montre ;
  2. il te demande le nouveau mot de passe (deux fois). Rien ne s'affiche quand tu le tapes : c'est
     voulu, pour que personne ne puisse le lire par-dessus ton épaule ;
  3. il demande de taper OUI, fait une copie de sécurité de la base (sauvegarde_AAAAMMJJ-HHMMSS.db,
     dans le même dossier), puis enregistre le nouveau mot de passe (jamais en clair : seul son
     hash est écrit dans la base) ;
  4. il annule les liens « mot de passe oublié » encore valables pour ce compte.

Il ne touche à rien d'autre : ni l'adresse e-mail, ni les droits, ni les prompts, ni les messages.
Relance ensuite le serveur (cela remet aussi à zéro le blocage « Trop d'essais »), puis connecte-toi.

Cet outil donne accès à n'importe quel compte : il ne fonctionne que sur l'ordinateur qui contient
prompthub.db, et il ne doit jamais être rendu accessible depuis le site.
"""
import getpass
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from werkzeug.security import generate_password_hash

CHEMIN_BASE = Path(__file__).resolve().parent / "prompthub.db"


def mot_de_passe_valide(mot_de_passe):
    """Les mêmes règles que le site (voir mot_de_passe_valide dans app.py) :
    8 caractères minimum, avec au moins une majuscule, un chiffre et un symbole."""
    if len(mot_de_passe) < 8:
        return False
    a_majuscule = any(caractere.isupper() for caractere in mot_de_passe)
    a_chiffre = any(caractere.isdigit() for caractere in mot_de_passe)
    a_symbole = any(not caractere.isalnum() for caractere in mot_de_passe)
    return a_majuscule and a_chiffre and a_symbole


def trouver_compte(base, recherche):
    return base.execute(
        "SELECT id, nom_utilisateur, email, est_admin, mot_de_passe_hash, fournisseur FROM utilisateurs "
        "WHERE nom_utilisateur = ? OR email = ?",
        (recherche, recherche.lower()),
    ).fetchone()


def demander_mot_de_passe():
    """Demande le nouveau mot de passe deux fois. Renvoie None si on abandonne."""
    while True:
        premier = getpass.getpass("Nouveau mot de passe (rien ne s'affiche, c'est normal) : ")
        if not premier:
            return None
        if not mot_de_passe_valide(premier):
            print("Il faut au moins 8 caractères, avec une majuscule, un chiffre et un symbole. Recommence (ou Entrée seule pour annuler).")
            continue
        if getpass.getpass("Tape-le encore une fois : ") != premier:
            print("Les deux saisies sont différentes. Recommence.")
            continue
        return premier


def changer(base, utilisateur_id, mot_de_passe):
    """Enregistre le hash du nouveau mot de passe et annule les liens de réinitialisation en attente."""
    base.execute(
        "UPDATE utilisateurs SET mot_de_passe_hash = ? WHERE id = ?",
        (generate_password_hash(mot_de_passe), utilisateur_id),
    )
    base.execute(
        "UPDATE reinitialisations_mot_de_passe SET utilise = 1 WHERE utilisateur_id = ? AND utilise = 0",
        (utilisateur_id,),
    )
    base.commit()


def main():
    if len(sys.argv) != 2:
        print("Usage : python changer_mot_de_passe.py PSEUDO_OU_EMAIL")
        return 1
    if not CHEMIN_BASE.exists():
        print(f"Je ne trouve pas {CHEMIN_BASE.name} : lance ce script depuis le dossier du projet.")
        return 1

    base = sqlite3.connect(CHEMIN_BASE, timeout=10)
    try:
        compte = trouver_compte(base, sys.argv[1].strip())
        if compte is None:
            print(f"Aucun compte avec le pseudo ou l'e-mail « {sys.argv[1]} ».")
            return 1
        utilisateur_id, pseudo, email, est_admin, ancien_hash, fournisseur = compte
        print(f"Compte n° {utilisateur_id} : {pseudo}" + (f" ({email})" if email else " (sans e-mail)") + (" - administrateur" if est_admin else ""))
        if ancien_hash is None:
            print(f"Ce compte n'a pas de mot de passe (il se connecte avec {fournisseur or 'un réseau social'}) : il en aura un après cet outil.")

        try:
            mot_de_passe = demander_mot_de_passe()
            if mot_de_passe is None:
                print("Annulé : rien n'a été modifié.")
                return 0
            if input(f"Tape OUI (en majuscules) pour changer le mot de passe de « {pseudo} » : ").strip() != "OUI":
                print("Annulé : rien n'a été modifié.")
                return 0
        except (KeyboardInterrupt, EOFError):
            print("\nAnnulé : rien n'a été modifié.")
            return 0

        sauvegarde = CHEMIN_BASE.with_name(f"sauvegarde_{datetime.now():%Y%m%d-%H%M%S}.db")
        copie = sqlite3.connect(sauvegarde)
        try:
            base.backup(copie)
        finally:
            copie.close()
        print(f"Copie de sécurité faite : {sauvegarde.name}")

        changer(base, utilisateur_id, mot_de_passe)
        print(f"C'est fait : « {pseudo} » peut se connecter avec le nouveau mot de passe.")
        print("Relance le serveur (python app.py) si tu l'avais arrêté, puis connecte-toi.")
        return 0
    finally:
        base.close()


if __name__ == "__main__":
    sys.exit(main())
    