"use strict";

/* ============================================================
   PromptHub - reinitialiser-code.js
   La page où l'on tape le code à 6 chiffres reçu par e-mail.
   1. Constantes   2. Éléments de la page   3. Appel au serveur
   4. Saisie du code   5. Envoi du code   6. Renvoyer le code
   ============================================================ */

// ---------- 1. Constantes ----------
const URL_CODE = "/api/reinitialiser-code";
const URL_RENVOYER = "/api/reinitialiser-code/renvoyer";
const LONGUEUR_CODE = 6;
const DELAI_RENVOI = 30; // secondes avant de pouvoir redemander un code (le serveur applique la même règle)

// ---------- 2. Éléments de la page ----------
const formulaireCode = document.getElementById("formulaire-code");
const champCode = document.getElementById("code-reinit");
const messageCode = document.getElementById("message-code");
const boutonRenvoyer = document.getElementById("bouton-renvoyer");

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

function afficherMessage(texte, type) {
    messageCode.textContent = texte;
    messageCode.className = type ? "message " + type : "message";
}

// ---------- 4. Saisie du code ----------
// Seuls les chiffres restent dans le champ (un code collé avec des espaces ou un tiret est nettoyé).
champCode.addEventListener("input", () => {
    const chiffres = champCode.value.replace(/\D/g, "").slice(0, LONGUEUR_CODE);
    if (chiffres !== champCode.value) {
        champCode.value = chiffres;
    }
    champCode.classList.remove("invalide");
});

// ---------- 5. Envoi du code ----------
let envoiEnCours = false;

formulaireCode.addEventListener("submit", async (evenement) => {
    evenement.preventDefault();
    if (envoiEnCours) {
        return;
    }

    const code = champCode.value;
    if (code.length !== LONGUEUR_CODE) {
        champCode.classList.add("invalide");
        afficherMessage("Le code contient " + LONGUEUR_CODE + " chiffres.", "erreur");
        champCode.focus();
        return;
    }

    envoiEnCours = true;
    afficherMessage("Vérification en cours...", "");

    try {
        const donnees = await appelerApi(URL_CODE, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ code: code }),
        });
        champCode.classList.add("valide");
        afficherMessage("Code correct ! Connexion en cours...", "ok");
        // On ne rend pas la main au champ : la page change dans un instant.
        window.setTimeout(() => {
            window.location.href = donnees.suite || "/";
        }, 700);
    } catch (erreur) {
        envoiEnCours = false;
        champCode.classList.add("invalide");
        champCode.select();
        afficherMessage(erreur.message, "erreur");
    }
});

// ---------- 6. Renvoyer le code ----------
let minuteurRenvoi = null;

function lancerDelaiRenvoi() {
    let restant = DELAI_RENVOI;
    boutonRenvoyer.disabled = true;
    window.clearInterval(minuteurRenvoi);

    function actualiser() {
        if (restant <= 0) {
            window.clearInterval(minuteurRenvoi);
            boutonRenvoyer.disabled = false;
            boutonRenvoyer.textContent = "Renvoyer le code";
            return;
        }
        boutonRenvoyer.textContent = "Renvoyer le code (" + restant + " s)";
        restant -= 1;
    }

    actualiser();
    minuteurRenvoi = window.setInterval(actualiser, 1000);
}

boutonRenvoyer.addEventListener("click", async () => {
    afficherMessage("Envoi en cours...", "");
    lancerDelaiRenvoi();

    try {
        const donnees = await appelerApi(URL_RENVOYER, { method: "POST" });
        afficherMessage(donnees.message, "ok");
        champCode.value = "";
        champCode.classList.remove("invalide");
        champCode.focus();
    } catch (erreur) {
        afficherMessage(erreur.message, "erreur");
    }
});

// Un code vient de partir à l'instant : on laisse passer le délai avant d'en proposer un autre.
lancerDelaiRenvoi();
champCode.focus();
