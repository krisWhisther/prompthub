// ============================================================
// PromptHub - effets.js
// Petits effets partagés par les pages :
//   1. apparition progressive des éléments (attribut data-apparition), à chaque passage
//   2. halo lumineux et effet "magnétique" autour des éléments cliquables
// Tout est coupé si l'utilisateur a demandé moins d'animations.
// ============================================================

(function () {
    "use strict";

    const mouvementReduit = window.matchMedia("(prefers-reduced-motion: reduce)");

    // ---------- 1. Apparition progressive, à chaque passage ----------
    // <section data-apparition="2"> : le chiffre décale l'apparition (2 x 110 ms).
    // En descendant, l'élément monte en s'affichant. En remontant, quand il repasse sous le
    // bas de l'écran, il redescend en s'effaçant (classe "sortie") : il réapparaîtra la
    // prochaine fois qu'on le croisera. Un élément resté au-dessus de l'écran reste affiché.
    const aApparaitre = document.querySelectorAll("[data-apparition]");

    aApparaitre.forEach(function (element) {
        const rang = Number(element.dataset.apparition) || 0;
        element.style.setProperty("--delai", rang * 110 + "ms");
    });

    function montrer(element) {
        element.classList.remove("sortie");
        element.classList.add("visible");
    }

    function cacher(element) {
        // Un élément jamais encore affiché est déjà caché (effets.css) : rien à animer.
        if (element.classList.contains("visible")) {
            element.classList.remove("visible");
            element.classList.add("sortie");
        }
    }

    if ("IntersectionObserver" in window && !mouvementReduit.matches) {
        // La zone surveillée s'arrête à 12 % du bas de l'écran : l'effet se voit en entier.
        const observateur = new IntersectionObserver(function (entrees) {
            entrees.forEach(function (entree) {
                if (entree.isIntersecting || entree.boundingClientRect.top <= 0) {
                    // Dans la zone, ou déjà passé au-dessus de l'écran.
                    montrer(entree.target);
                } else {
                    // Encore sous le bas de l'écran.
                    cacher(entree.target);
                }
            });
        }, { threshold: 0, rootMargin: "0px 0px -12% 0px" });
        aApparaitre.forEach(function (element) {
            observateur.observe(element);
        });
    } else {
        aApparaitre.forEach(montrer);
    }

    // ---------- 2. Halo magnétique ----------
    const SELECTEUR = ".bouton, .bouton-icone, .bascule-theme, .nav-lien, .menu-lien, .logo, .onglet, .entete-icone, .avatar-entete, [data-magnetique]";
    const ecranTactile = window.matchMedia("(hover: none)");

    if (mouvementReduit.matches || ecranTactile.matches) {
        return;
    }

    // Un seul halo pour toute la page : il se place autour de l'élément survolé.
    const halo = document.createElement("div");
    halo.className = "halo-curseur";
    halo.setAttribute("aria-hidden", "true");
    document.body.append(halo);

    let actuel = null;

    function relacher() {
        if (actuel) {
            actuel.style.removeProperty("--magx");
            actuel.style.removeProperty("--magy");
            actuel.classList.remove("magnetique");
        }
        actuel = null;
        halo.classList.remove("visible");
    }

    function suivre(evenement) {
        const cible = evenement.target.closest ? evenement.target.closest(SELECTEUR) : null;
        if (cible !== actuel) {
            relacher();
            if (cible && !cible.disabled) {
                actuel = cible;
                actuel.classList.add("magnetique");
            }
        }
        if (!actuel) {
            return;
        }
        const zone = actuel.getBoundingClientRect();
        const x = evenement.clientX - zone.left;
        const y = evenement.clientY - zone.top;
        // L'élément se laisse attirer de quelques pixels vers le curseur.
        const attireX = ((x / zone.width) - 0.5) * 2 * Math.min(zone.width * 0.07, 6);
        const attireY = ((y / zone.height) - 0.5) * 2 * Math.min(zone.height * 0.16, 4);
        actuel.style.setProperty("--magx", attireX.toFixed(2) + "px");
        actuel.style.setProperty("--magy", attireY.toFixed(2) + "px");

        const marge = 12;
        halo.style.width = zone.width + marge * 2 + "px";
        halo.style.height = zone.height + marge * 2 + "px";
        halo.style.borderRadius = zone.height < 70 ? "999px" : "22px";
        halo.style.transform = "translate(" + (zone.left - marge + attireX) + "px," + (zone.top - marge + attireY) + "px)";
        halo.style.setProperty("--hx", x + marge + "px");
        halo.style.setProperty("--hy", y + marge + "px");
        halo.classList.add("visible");
    }

    document.addEventListener("pointermove", function (evenement) {
        if (evenement.pointerType === "touch") {
            return;
        }
        suivre(evenement);
    }, { passive: true });

    document.addEventListener("pointerleave", relacher);
    window.addEventListener("blur", relacher);
    window.addEventListener("scroll", relacher, { passive: true });
})();
