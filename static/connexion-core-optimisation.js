/* ==========================================================
   PROMPTHUB — GESTION INTELLIGENTE DES ANIMATIONS
   ========================================================== */

(() => {
    "use strict";

    function gererVisibilitePage() {
        document.documentElement.classList.toggle(
            "page-inactive",
            document.hidden
        );
    }

    document.addEventListener(
        "visibilitychange",
        gererVisibilitePage
    );

    // Vérification initiale
    gererVisibilitePage();

})();
