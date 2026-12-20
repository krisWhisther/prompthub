// ============================================================
// PromptHub - donnees-membre.js
// Les deux petites pages « sans en-tête » de l'étape 1d-1 (donnees_membre.py) :
//   - /compte-supprime (templates/compte_supprime.html) : « Se déconnecter » ;
//   - /donnees/<jeton> (templates/donnees_lien.html) : le lien reçu par e-mail ;
// et, sur les deux, les dates écrites en UTC par le serveur passent à l'heure de l'appareil.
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

    // ---------- Se déconnecter ----------
    const boutonDeconnexion = document.getElementById("cs-deconnexion");
    if (boutonDeconnexion) {
        boutonDeconnexion.addEventListener("click", async function () {
            boutonDeconnexion.disabled = true;
            try {
                await fetch("/api/deconnexion", { method: "POST", credentials: "same-origin" });
            } finally {
                window.location.href = "/connexion";
            }
        });
    }
})();
