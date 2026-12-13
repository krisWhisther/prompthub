"use strict";

/* ============================================================
   PromptHub - reinitialiser.js
   1. Constantes   2. Éléments de la page   3. Appel au serveur
   4. Validation (miroir du serveur)   5. Indices sous les champs
   6. Afficher / masquer le mot de passe   7. Envoi du nouveau mot de passe
   ============================================================ */

// ---------- 1. Constantes ----------
const URL_REINITIALISER = "/api/reinitialiser";
const TEXTE_REGLE_MOT_DE_PASSE = "8 caractères minimum, avec une majuscule, un chiffre et un symbole";
const TEXTE_MOTS_DE_PASSE_DIFFERENTS = "Les mots de passe ne correspondent pas";
const TEXTE_APPROUVE = "✅ Approuvé";
const DUREE_APPROBATION = 1500;

// ---------- 2. Éléments de la page ----------
// Absents si le lien n'est plus valable (voir reinitialiser.html) : dans ce cas,
// le formulaire n'existe pas et ce script ne fait rien (voir le "if" plus bas).
const formulaireReinitialiser = document.getElementById("formulaire-reinitialiser");

if (formulaireReinitialiser) {
    const champJeton = document.getElementById("jeton");
    const nouveauMotDePasse = document.getElementById("nouveau-motdepasse");
    const nouvelleConfirmation = document.getElementById("nouvelle-confirmation");
    const motdepasseMessage = document.getElementById("motdepasse-message");
    const confirmationMessage = document.getElementById("confirmation-message");
    const messageReinitialiser = document.getElementById("message-reinitialiser");

    // ---------- 3. Appel au serveur ----------
    // Envoie une requête et renvoie les données JSON.
    // Si le serveur répond par une erreur, on lance une Error avec son message.
    async function appelerApi(url, options) {
        const reponse = await fetch(url, options);

        let donnees = null;
        try {
            donnees = await reponse.json();
        } catch (erreur) {
            donnees = null;
        }

        if (!reponse.ok) {
            const message = donnees && donnees.erreur ? donnees.erreur : "Erreur " + reponse.status;
            throw new Error(message);
        }
        return donnees;
    }

    function afficherMessage(element, texte, type) {
        element.textContent = texte;
        element.className = type ? "message " + type : "message";
    }

    // ---------- 4. Validation (miroir des règles du serveur, voir app.py) ----------
    function motDePasseValide(motDePasse) {
        if (motDePasse.length < 8) {
            return false;
        }
        const aMajuscule = /[A-Z]/.test(motDePasse);
        const aChiffre = /[0-9]/.test(motDePasse);
        const aSymbole = /[^A-Za-z0-9]/.test(motDePasse);
        return aMajuscule && aChiffre && aSymbole;
    }

    function confirmationIdentique() {
        return nouvelleConfirmation.value !== "" && nouveauMotDePasse.value === nouvelleConfirmation.value;
    }

    // ---------- 5. Indices sous les champs ----------
    // Même principe que sur la page d'inscription (voir connexion.js) : une fois le champ
    // valide, on affiche "Approuvé" un court instant puis on efface le message, au lieu de
    // le laisser affiché en permanence. Un champ vide n'est ni valide ni invalide.
    let minuteurApprobationMdp = null;
    let minuteurApprobationConfirmation = null;

    function gererIndiceMotDePasse() {
        window.clearTimeout(minuteurApprobationMdp);

        if (nouveauMotDePasse.value === "") {
            nouveauMotDePasse.classList.remove("valide", "invalide");
            motdepasseMessage.textContent = TEXTE_REGLE_MOT_DE_PASSE;
            motdepasseMessage.className = "indice";
            return;
        }

        const estValide = motDePasseValide(nouveauMotDePasse.value);
        nouveauMotDePasse.classList.toggle("valide", estValide);
        nouveauMotDePasse.classList.toggle("invalide", !estValide);

        if (!estValide) {
            motdepasseMessage.textContent = TEXTE_REGLE_MOT_DE_PASSE;
            motdepasseMessage.className = "indice erreur";
            return;
        }

        motdepasseMessage.textContent = TEXTE_APPROUVE;
        motdepasseMessage.className = "indice ok";
        minuteurApprobationMdp = window.setTimeout(() => {
            motdepasseMessage.textContent = "";
            motdepasseMessage.className = "indice";
        }, DUREE_APPROBATION);
    }

    function gererIndiceConfirmation() {
        window.clearTimeout(minuteurApprobationConfirmation);

        if (nouvelleConfirmation.value === "") {
            nouvelleConfirmation.classList.remove("valide", "invalide");
            confirmationMessage.textContent = "";
            confirmationMessage.className = "indice";
            return;
        }

        const estValide = confirmationIdentique();
        nouvelleConfirmation.classList.toggle("valide", estValide);
        nouvelleConfirmation.classList.toggle("invalide", !estValide);

        if (!estValide) {
            confirmationMessage.textContent = TEXTE_MOTS_DE_PASSE_DIFFERENTS;
            confirmationMessage.className = "indice erreur";
            return;
        }

        confirmationMessage.textContent = TEXTE_APPROUVE;
        confirmationMessage.className = "indice ok";
        minuteurApprobationConfirmation = window.setTimeout(() => {
            confirmationMessage.textContent = "";
            confirmationMessage.className = "indice";
        }, DUREE_APPROBATION);
    }

    // Marque un champ en erreur (utilisé à l'envoi, y compris quand le champ est vide).
    function afficherErreurChamp(champ, indice, texte) {
        champ.classList.remove("valide");
        champ.classList.add("invalide");
        indice.textContent = texte;
        indice.className = "indice erreur";
    }

    nouveauMotDePasse.addEventListener("input", () => {
        gererIndiceMotDePasse();
        // La confirmation doit suivre : elle devient fausse (ou juste) dès que le premier champ change.
        gererIndiceConfirmation();
    });

    nouvelleConfirmation.addEventListener("input", gererIndiceConfirmation);

    // ---------- 6. Afficher / masquer le mot de passe ----------
    document.querySelectorAll(".bascule-mdp").forEach((bouton) => {
        bouton.addEventListener("click", () => {
            const champ = document.getElementById(bouton.dataset.cible);
            const visible = champ.type === "text";
            champ.type = visible ? "password" : "text";
            bouton.textContent = visible ? "Afficher le mot de passe" : "Masquer le mot de passe";
        });
    });

    // ---------- 7. Envoi du nouveau mot de passe ----------
    formulaireReinitialiser.addEventListener("submit", async (evenement) => {
        evenement.preventDefault();

        // Les messages "Approuvé" en cours d'effacement ne doivent pas écraser une erreur.
        window.clearTimeout(minuteurApprobationMdp);
        window.clearTimeout(minuteurApprobationConfirmation);

        const motDePasse = nouveauMotDePasse.value;
        const motDePasseOk = motDePasseValide(motDePasse);
        const confirmationOk = confirmationIdentique();

        if (!motDePasseOk) {
            afficherErreurChamp(nouveauMotDePasse, motdepasseMessage, TEXTE_REGLE_MOT_DE_PASSE);
        }
        if (!confirmationOk) {
            afficherErreurChamp(nouvelleConfirmation, confirmationMessage, TEXTE_MOTS_DE_PASSE_DIFFERENTS);
        }

        if (!motDePasseOk || !confirmationOk) {
            afficherMessage(messageReinitialiser, "Corrige les champs en rouge avant de continuer.", "erreur");
            return;
        }

        afficherMessage(messageReinitialiser, "Mise à jour en cours...", "");

        try {
            await appelerApi(URL_REINITIALISER, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ jeton: champJeton.value, mot_de_passe: motDePasse }),
            });
            afficherMessage(messageReinitialiser, "Mot de passe mis à jour ! Redirection...", "ok");
            window.setTimeout(() => {
                window.location.href = "/connexion";
            }, 1200);
        } catch (erreur) {
            afficherMessage(messageReinitialiser, erreur.message, "erreur");
        }
    });
}