"""PromptHub : supprime un compte et tout ce qui en dépend, proprement.

À lancer dans le dossier du projet, de préférence serveur arrêté :

    python supprimer_compte.py PSEUDO_OU_EMAIL

Exemple :

    python supprimer_compte.py Kris_Whist

Ce que fait le script :
  1. il cherche le compte, te montre ce qui va être supprimé et te demande de taper OUI ;
  2. il fait une copie de sécurité de la base (sauvegarde_AAAAMMJJ-HHMMSS.db, dans le même
     dossier) : pour revenir en arrière, il suffit de remplacer prompthub.db par cette copie ;
  3. il supprime le compte, puis vérifie qu'il ne reste aucune ligne "orpheline".

Règles :
  - les prompts écrits par le compte sont CONSERVÉS, sans auteur (tu pourras les supprimer
    depuis la bibliothèque, en tant qu'admin) ;
  - ses conversations privées sont supprimées avec leurs messages (à deux, elles n'ont plus
    de sens) ; il quitte ses groupes et ses messages de groupe sont supprimés ;
  - ses sanctions (voir sanctions.py) restent dans l'historique, avec son pseudo mais sans
    numéro de compte, et ses demandes d'examen sont supprimées : un compte supprimé en dernier
    libère son numéro, et le prochain inscrit ne doit pas hériter de ses sanctions ;
  - un compte administrateur ne peut pas être supprimé avec cet outil ;
  - un compte qui est le seul administrateur d'un groupe encore actif ne peut pas non plus
    être supprimé : désigne d'abord un autre administrateur dans ce groupe.
"""
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

CHEMIN_BASE = Path(__file__).resolve().parent / "prompthub.db"

# Tables où une ligne appartient simplement à un membre (colonne utilisateur_id).
TABLES_DU_MEMBRE = (
    "votes_commentaires",
    "favoris",
    "notes",
    "reinitialisations_mot_de_passe",
    "verifications_email",
    "profils_espace",
    "videos_espace",
    "notifications_lues",
)


def compter(base, sql, parametres=()):
    return base.execute(sql, parametres).fetchone()[0]


def violations(base):
    """Les lignes qui pointent vers une ligne qui n'existe pas (ex : un prompt dont l'auteur
    a disparu). La vérification marche même si les clés étrangères sont désactivées."""
    return {tuple(ligne) for ligne in base.execute("PRAGMA foreign_key_check")}


def tables_existantes(base):
    return {ligne[0] for ligne in base.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def trouver_compte(base, recherche):
    return base.execute(
        "SELECT id, nom_utilisateur, email, est_admin FROM utilisateurs "
        "WHERE nom_utilisateur = ? OR email = ?",
        (recherche, recherche.lower()),
    ).fetchone()


def groupes_sans_autre_admin(base, utilisateur_id):
    """Les groupes où ce compte est administrateur, avec d'autres membres, mais sans autre
    administrateur : les supprimer laisserait un groupe sans chef."""
    return base.execute(
        "SELECT c.id, c.titre FROM conversations c "
        "JOIN membres_conversation m ON m.conversation_id = c.id "
        "WHERE c.type = 'groupe' AND m.utilisateur_id = ? AND m.role = 'admin' "
        "AND (SELECT COUNT(*) FROM membres_conversation x WHERE x.conversation_id = c.id AND x.utilisateur_id != ?) > 0 "
        "AND NOT EXISTS (SELECT 1 FROM membres_conversation y WHERE y.conversation_id = c.id "
        "AND y.role = 'admin' AND y.utilisateur_id != ?)",
        (utilisateur_id, utilisateur_id, utilisateur_id),
    ).fetchall()


def passer_les_groupes(base, utilisateur_id):
    """Un groupe dont ce compte est le seul administrateur passe au membre le plus ancien du groupe
    (sinon il resterait sans chef)."""
    for groupe in groupes_sans_autre_admin(base, utilisateur_id):
        successeur = base.execute(
            "SELECT utilisateur_id FROM membres_conversation WHERE conversation_id = ? AND utilisateur_id != ? "
            "ORDER BY rejoint_le, utilisateur_id LIMIT 1",
            (groupe[0], utilisateur_id),
        ).fetchone()
        base.execute(
            "UPDATE membres_conversation SET role = 'admin' WHERE conversation_id = ? AND utilisateur_id = ?",
            (groupe[0], successeur[0]),
        )


def resume(base, utilisateur_id, tables):
    lignes = []
    lignes.append(("prompts écrits (conservés, sans auteur)", compter(base, "SELECT COUNT(*) FROM prompts WHERE auteur_id = ?", (utilisateur_id,))))
    lignes.append(("favoris", compter(base, "SELECT COUNT(*) FROM favoris WHERE utilisateur_id = ?", (utilisateur_id,))))
    lignes.append(("notes", compter(base, "SELECT COUNT(*) FROM notes WHERE utilisateur_id = ?", (utilisateur_id,))))
    lignes.append(("commentaires", compter(base, "SELECT COUNT(*) FROM commentaires WHERE utilisateur_id = ?", (utilisateur_id,))))
    prives = compter(
        base,
        "SELECT COUNT(*) FROM conversations c JOIN membres_conversation m ON m.conversation_id = c.id "
        "WHERE c.type = 'prive' AND m.utilisateur_id = ?",
        (utilisateur_id,),
    )
    messages_prives = compter(
        base,
        "SELECT COUNT(*) FROM messages WHERE conversation_id IN (SELECT c.id FROM conversations c "
        "JOIN membres_conversation m ON m.conversation_id = c.id WHERE c.type = 'prive' AND m.utilisateur_id = ?)",
        (utilisateur_id,),
    )
    lignes.append(("conversations privées supprimées", prives))
    lignes.append(("messages dans ces conversations", messages_prives))
    lignes.append(("groupes quittés", compter(
        base,
        "SELECT COUNT(*) FROM membres_conversation m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.type = 'groupe' AND m.utilisateur_id = ?",
        (utilisateur_id,),
    )))
    if "videos_espace" in tables:
        lignes.append(("vidéos de profil", compter(base, "SELECT COUNT(*) FROM videos_espace WHERE utilisateur_id = ?", (utilisateur_id,))))
    return lignes


def effacer_donnees(base, utilisateur_id, tables):
    """Efface tout ce que le compte avait sur le site, SAUF la ligne du compte elle-même (supprimer() la
    retire ensuite). C'est ce qu'utilise la fermeture d'un compte en deux temps (donnees_membre.py) :
    les données disparaissent tout de suite, la ligne du compte reste 30 jours puis est supprimée à son tour.
    On peut l'appeler plusieurs fois de suite : la deuxième fois, il n'y a plus rien à effacer."""
    # Conversations privées : on supprime tout (accusés, messages, membres, conversation).
    prives = [
        ligne[0]
        for ligne in base.execute(
            "SELECT c.id FROM conversations c JOIN membres_conversation m ON m.conversation_id = c.id "
            "WHERE c.type = 'prive' AND m.utilisateur_id = ?",
            (utilisateur_id,),
        )
    ]
    for conversation_id in prives:
        base.execute("DELETE FROM accuses_messages WHERE conversation_id = ?", (conversation_id,))
        base.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        base.execute("DELETE FROM membres_conversation WHERE conversation_id = ?", (conversation_id,))
        base.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))

    # Groupes : ses messages, ses accusés de lecture et son appartenance.
    base.execute("DELETE FROM accuses_messages WHERE message_id IN (SELECT id FROM messages WHERE auteur_id = ?)", (utilisateur_id,))
    base.execute("DELETE FROM messages WHERE auteur_id = ?", (utilisateur_id,))
    base.execute("DELETE FROM accuses_messages WHERE utilisateur_id = ?", (utilisateur_id,))
    base.execute("DELETE FROM membres_conversation WHERE utilisateur_id = ?", (utilisateur_id,))
    base.execute("UPDATE conversations SET cree_par = NULL WHERE cree_par = ?", (utilisateur_id,))

    # Ses commentaires (avec les votes que les autres ont donnés dessus), puis le reste.
    base.execute(
        "DELETE FROM votes_commentaires WHERE commentaire_id IN (SELECT id FROM commentaires WHERE utilisateur_id = ?)",
        (utilisateur_id,),
    )
    base.execute("DELETE FROM commentaires WHERE utilisateur_id = ?", (utilisateur_id,))
    for table in TABLES_DU_MEMBRE:
        if table in tables:
            base.execute(f"DELETE FROM {table} WHERE utilisateur_id = ?", (utilisateur_id,))
            
    # Ses sanctions restent lisibles (son pseudo y est copié) mais ne sont plus rattachées à son
    # numéro, qui peut être réattribué à un futur inscrit. Pareil pour le journal de la tour de contrôle.
    # La copie d'un contenu supprimé (aperçu du tableau de bord) disparaît avec le compte.
    if "sanctions" in tables:
        base.execute("UPDATE sanctions SET utilisateur_id = NULL, contenu = NULL WHERE utilisateur_id = ?", (utilisateur_id,))
    if "examens" in tables:
        base.execute("DELETE FROM examens WHERE utilisateur_id = ?", (utilisateur_id,))
    if "avis_moderation" in tables:
        base.execute("UPDATE avis_moderation SET utilisateur_id = NULL WHERE utilisateur_id = ?", (utilisateur_id,))
    # Ses signalements (envoyés ou reçus) restent dans l'historique de l'équipe, sans son numéro de compte.
    if "signalements" in tables:
        base.execute("UPDATE signalements SET signaleur_id = NULL WHERE signaleur_id = ?", (utilisateur_id,))
        base.execute("UPDATE signalements SET objet_id = NULL WHERE objet = 'profil' AND objet_id = ?", (utilisateur_id,))
        base.execute("UPDATE signalements SET cible_id = NULL WHERE cible_id = ?", (utilisateur_id,))
    if "journal_activite" in tables:
        base.execute("UPDATE journal_activite SET utilisateur_id = NULL WHERE utilisateur_id = ?", (utilisateur_id,))
        base.execute("UPDATE journal_activite SET cible_id = NULL WHERE cible_type = 'membre' AND cible_id = ?", (utilisateur_id,))

    # Ses prompts restent, sans auteur.
    base.execute("UPDATE prompts SET auteur_id = NULL WHERE auteur_id = ?", (utilisateur_id,))
    
    
def supprimer(base, utilisateur_id, tables):
    """Supprime le compte pour de bon : ses données (effacer_donnees), ses archives « Vos données » s'il y
    en a, puis sa ligne dans la table des comptes."""
    effacer_donnees(base, utilisateur_id, tables)
    if "archives_donnees" in tables:
        base.execute("DELETE FROM archives_donnees WHERE utilisateur_id = ?", (utilisateur_id,))
    base.execute("DELETE FROM utilisateurs WHERE id = ?", (utilisateur_id,))


def main():
    if len(sys.argv) != 2:
        print("Usage : python supprimer_compte.py PSEUDO_OU_EMAIL")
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
        utilisateur_id, pseudo, email, est_admin = compte
        if est_admin:
            print(f"« {pseudo} » est administrateur : cet outil ne supprime pas les comptes administrateurs.")
            return 1
        groupes = groupes_sans_autre_admin(base, utilisateur_id)
        if groupes:
            noms = ", ".join(f"« {titre} »" for _, titre in groupes)
            print(f"« {pseudo} » est le seul administrateur du ou des groupes {noms}.")
            print("Désigne d'abord un autre administrateur dans ce groupe, puis relance l'outil.")
            return 1

        tables = tables_existantes(base)
        print(f"Compte n° {utilisateur_id} : {pseudo}" + (f" ({email})" if email else " (sans e-mail)"))
        print("Ce qui va se passer :")
        for libelle, nombre in resume(base, utilisateur_id, tables):
            print(f"  - {libelle} : {nombre}")
        if input("Tape OUI (en majuscules) pour supprimer ce compte : ").strip() != "OUI":
            print("Annulé : rien n'a été modifié.")
            return 0

        sauvegarde = CHEMIN_BASE.with_name(f"sauvegarde_{datetime.now():%Y%m%d-%H%M%S}.db")
        copie = sqlite3.connect(sauvegarde)
        try:
            base.backup(copie)
        finally:
            copie.close()   
        print(f"Copie de sécurité faite : {sauvegarde.name}")

        avant = violations(base)
        try:
            supprimer(base, utilisateur_id, tables)
            nouvelles = violations(base) - avant
            if nouvelles:
                raise RuntimeError(f"{len(nouvelles)} ligne(s) orpheline(s) auraient été laissées : {sorted(nouvelles)[:5]}")
            base.commit()
        except Exception as erreur:
            base.rollback()
            print(f"Annulé, rien n'a été modifié ({erreur}).")
            return 1
        print(f"Le compte « {pseudo} » est supprimé. Aucune ligne orpheline.")
        return 0
    finally:
        base.close()


if __name__ == "__main__":
    sys.exit(main())
    