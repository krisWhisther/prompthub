// ============================================================
// PromptHub - compte-suspendu.js
// La page « Compte suspendu » / « Compte banni » (templates/compte_suspendu.html) :
//   - les dates, écrites en UTC par le serveur, passent à l'heure de l'appareil ;
//   - le formulaire « Demander un examen » (POST /api/compte-suspendu/examen) ;
//   - « Se déconnecter » ;
//   - la page se rouvre toute seule sur le site quand la suspension prend fin ou est levée.
// ============================================================

(function () {
    "use strict";

    const carte = document.getElementById("cs");
    if (!carte) {
        return;
    }

    // ---------- Dates à l'heure locale ----------
    const formatDate = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long", timeStyle: "short" });
    carte.querySelectorAll("time[datetime]").forEach(function (balise) {
        const date = new Date(balise.getAttribute("datetime"));
        if (!Number.isNaN(date.getTime())) {
            balise.textContent = formatDate.format(date);
        }
    });

    if (carte.dataset.bloque === "oui") {
        return;
    }

    // ---------- Se déconnecter ----------
    const boutonDeconnexion = document.getElementById("cs-deconnexion");
    boutonDeconnexion.addEventListener("click", async function () {
        boutonDeconnexion.disabled = true;
        try {
            await fetch("/api/deconnexion", { method: "POST", credentials: "same-origin" });
        } finally {
            window.location.href = "/connexion";
        }
    });

    // ---------- La suspension prend fin : le site se rouvre ----------
    const DELAI_MAX = 2147483647; // la plus grande durée acceptée par setTimeout
    if (carte.dataset.jusqu) {
        const delai = new Date(carte.dataset.jusqu).getTime() - Date.now();
        if (delai > 0 && delai < DELAI_MAX - 2000) {
            window.setTimeout(function () {
                window.location.reload();
            }, delai + 2000);
        }
    }

    // Toutes les 45 secondes, on regarde si la page est encore la bonne : quand la suspension est
    // levée, le serveur renvoie vers l'accueil (une redirection), et on suit.
    async function verifierSiToujoursSuspendu() {
        if (document.visibilityState !== "visible") {
            return;
        }
        try {
            const reponse = await fetch("/compte-suspendu", { credentials: "same-origin", redirect: "manual", cache: "no-store" });
            if (reponse.type === "opaqueredirect") {
                window.location.href = "/";
            }
        } catch (erreur) {
            // Hors connexion : on réessaiera au prochain passage.
        }
    }
    window.setInterval(verifierSiToujoursSuspendu, 45000);

    // ---------- Demander un examen ----------
    const boutonOuvrir = document.getElementById("cs-ouvrir-examen");
    const formulaire = document.getElementById("cs-formulaire");
    if (!boutonOuvrir || !formulaire) {
        return;
    }
    const champ = document.getElementById("cs-texte-examen");
    const compte = document.getElementById("cs-compte");
    const erreur = document.getElementById("cs-erreur");
    const boutonEnvoyer = document.getElementById("cs-envoyer");
    const minimum = parseInt(formulaire.dataset.min, 10);

    function ouvrir(ouvert) {
        formulaire.hidden = !ouvert;
        boutonOuvrir.setAttribute("aria-expanded", ouvert ? "true" : "false");
        boutonOuvrir.hidden = ouvert;
        if (ouvert) {
            champ.focus();
        } else {
            boutonOuvrir.focus();
        }
    }

    boutonOuvrir.addEventListener("click", function () {
        ouvrir(true);
    });
    document.getElementById("cs-annuler").addEventListener("click", function () {
        erreur.textContent = "";
        ouvrir(false);
    });
    champ.addEventListener("input", function () {
        compte.textContent = String(champ.value.length);
    });

    formulaire.addEventListener("submit", async function (evenement) {
        evenement.preventDefault();
        erreur.textContent = "";
        const message = champ.value.trim();
        if (message.length < minimum) {
            erreur.textContent = "Explique ta situation en au moins " + minimum + " caractères.";
            champ.focus();
            return;
        }
        boutonEnvoyer.disabled = true;
        try {
            const reponse = await fetch("/api/compte-suspendu/examen", {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message: message })
            });
            const donnees = await reponse.json().catch(function () {
                return {};
            });
            if (!reponse.ok) {
                erreur.textContent = donnees.erreur || "L'envoi a échoué. Réessaie dans un instant.";
                boutonEnvoyer.disabled = false;
                return;
            }
            const section = formulaire.closest(".cs-examen");
            const titre = document.createElement("h2");
            titre.className = "cs-sous-titre";
            titre.textContent = "Demande envoyée";
            const texte = document.createElement("p");
            texte.className = "cs-texte cs-reussite";
            texte.textContent = "Ta demande est en cours d'examen. Reviens sur cette page plus tard : la réponse s'y affichera.";
            section.replaceChildren(titre, texte);
            titre.tabIndex = -1;
            titre.focus();
        } catch (problemeReseau) {
            erreur.textContent = "Impossible de joindre le serveur. Vérifie ta connexion, puis réessaie.";
            boutonEnvoyer.disabled = false;
        }
    });
})();
