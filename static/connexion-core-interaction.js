/* ==========================================================
   PROMPTHUB — INTERACTION INTELLIGENTE DU NOYAU AI
   ========================================================== */

(() => {
    "use strict";

    const scene = document.querySelector(".noyau-ai-scene");

    if (!scene) return;

    const mouvementReduit = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    );

    const sourisDisponible = window.matchMedia("(hover: hover)");

    if (mouvementReduit.matches || !sourisDisponible.matches) {
        return;
    }

    let animationFrame = null;

    function deplacerNoyau(event) {
        if (document.hidden) return;

        if (animationFrame) {
            cancelAnimationFrame(animationFrame);
        }

        animationFrame = requestAnimationFrame(() => {
            const x = (event.clientX / window.innerWidth) - 0.5;
            const y = (event.clientY / window.innerHeight) - 0.5;

            // Déplacement très léger
            const deplacementX = -x * 10;
            const deplacementY = -y * 10;

            // Inclinaison 3D limitée
            const inclinaisonX = x * 5;
            const inclinaisonY = -y * 5;

            scene.classList.remove("noyau-repos");

            scene.style.setProperty(
                "--noyau-x",
                `${deplacementX}px`
            );

            scene.style.setProperty(
                "--noyau-y",
                `${deplacementY}px`
            );

            scene.style.setProperty(
                "--noyau-tilt-x",
                `${inclinaisonX}deg`
            );

            scene.style.setProperty(
                "--noyau-tilt-y",
                `${inclinaisonY}deg`
            );

            animationFrame = null;
        });
    }

    function recentrerNoyau() {
        if (animationFrame) {
            cancelAnimationFrame(animationFrame);
            animationFrame = null;
        }

        scene.classList.add("noyau-repos");

        scene.style.setProperty("--noyau-x", "0px");
        scene.style.setProperty("--noyau-y", "0px");
        scene.style.setProperty("--noyau-tilt-x", "0deg");
        scene.style.setProperty("--noyau-tilt-y", "0deg");
    }

    window.addEventListener("pointermove", deplacerNoyau, {
        passive: true
    });

    document.addEventListener("mouseleave", recentrerNoyau);
    window.addEventListener("blur", recentrerNoyau);

    document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
            recentrerNoyau();
        }
    });

})();
