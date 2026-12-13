/* ============================================================
    PromptHub — ANIMATIONS COMPLÉMENTAIRES V2

    Script indépendant de connexion.js.

    Aucune modification :
    - Des fonctions d'authentification.
    - Des validations.
    - Des requêtes API.
    - De la classe container.active.
    - De la mécanique originale de bascule.
   ============================================================ */

(() => {
    "use strict";


    /* ---------- 1. Initialisation ---------- */

    const page = document.querySelector(".page-connexion");
    const fond = document.querySelector(".fond-tech");
    const container = document.getElementById("container");

    /* Page « Nouveau mot de passe » : pas de #container, juste une carte seule. */
    const carteSeule = container
        ? null
        : document.querySelector(".scene > .modale-carte");

    if (!page || !fond || (!container && !carteSeule)) {
        return;
    }

    const reduireMouvement = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    );


    /* ---------- 2. Réseau de particules lumineuses ---------- */

    if (!reduireMouvement.matches) {

        const canvas = document.createElement("canvas");

        canvas.className = "ph-reseau-canvas";
        canvas.setAttribute("aria-hidden", "true");

        fond.appendChild(canvas);

        const contexte = canvas.getContext("2d", {
            alpha: true
        });

        if (contexte) {

            let largeur = 0;
            let hauteur = 0;
            let ratio = 1;
            let animation = 0;
            let particules = [];
            let actif = !document.hidden;

            const couleurA = getComputedStyle(
                document.documentElement
            ).getPropertyValue("--cyan").trim() || "#26e8ff";

            const couleurB = getComputedStyle(
                document.documentElement
            ).getPropertyValue("--accent").trim() || "#7c5cff";

            const nombre = Math.min(
                95,
                Math.max(48, Math.round(window.innerWidth / 17))
            );

            const distanceLien = 190;

            const curseur = {
                x: -1000,
                y: -1000,
                rayon: 150
            };


            /* ---------- Dimensionnement ---------- */

            function dimensionner() {

                const rect = fond.getBoundingClientRect();

                largeur = Math.max(1, rect.width);
                hauteur = Math.max(1, rect.height);

                ratio = Math.min(
                    window.devicePixelRatio || 1,
                    1.5
                );

                canvas.width = Math.round(largeur * ratio);
                canvas.height = Math.round(hauteur * ratio);

                contexte.setTransform(
                    ratio,
                    0,
                    0,
                    ratio,
                    0,
                    0
                );

                particules = Array.from(
                    { length: nombre },
                    () => ({

                        x: Math.random() * largeur,
                        y: Math.random() * hauteur,

                        vx: (Math.random() - 0.5) * 0.38,
                        vy: (Math.random() - 0.5) * 0.38,

                        rayon: 1.2 + Math.random() * 1.8,

                        phase: Math.random() * Math.PI * 2

                    })
                );
            }


            /* ---------- Interaction avec le curseur ---------- */

            function suivreCurseur(evenement) {

                const rect = canvas.getBoundingClientRect();

                curseur.x = evenement.clientX - rect.left;
                curseur.y = evenement.clientY - rect.top;
            }

            function quitterZone() {

                curseur.x = -1000;
                curseur.y = -1000;
            }


            /* ---------- Dessin des particules ---------- */

            function dessiner(temps) {

                if (!actif || reduireMouvement.matches) {
                    return;
                }

                contexte.clearRect(
                    0,
                    0,
                    largeur,
                    hauteur
                );

                for (let i = 0; i < particules.length; i += 1) {

                    const p = particules[i];

                    p.phase += 0.018;

                    const pulsation = Math.sin(p.phase);

                    p.x += p.vx;
                    p.y += p.vy;


                    /* Attraction légère autour du curseur. */

                    const dxCurseur = curseur.x - p.x;
                    const dyCurseur = curseur.y - p.y;

                    const distanceCurseur = Math.hypot(
                        dxCurseur,
                        dyCurseur
                    );

                    if (
                        distanceCurseur < curseur.rayon &&
                        distanceCurseur > 0
                    ) {

                        const force = (
                            1 - distanceCurseur / curseur.rayon
                        ) * 0.012;

                        p.vx += dxCurseur * force;
                        p.vy += dyCurseur * force;
                    }


                    /* Limitation de la vitesse. */

                    p.vx += (Math.random() - 0.5) * 0.015;
                    p.vy += (Math.random() - 0.5) * 0.015;

                    p.vx = Math.max(-0.65, Math.min(0.65, p.vx));
                    p.vy = Math.max(-0.65, Math.min(0.65, p.vy));


                    /* Réapparition aux limites de l'écran. */

                    if (p.x < -10) p.x = largeur + 10;
                    if (p.x > largeur + 10) p.x = -10;

                    if (p.y < -10) p.y = hauteur + 10;
                    if (p.y > hauteur + 10) p.y = -10;


                    /* Connexions lumineuses. */

                    for (
                        let j = i + 1;
                        j < particules.length;
                        j += 1
                    ) {

                        const q = particules[j];

                        const dx = p.x - q.x;
                        const dy = p.y - q.y;

                        const distance = Math.hypot(dx, dy);

                        if (distance < distanceLien) {

                            const opacite = (
                                1 - distance / distanceLien
                            ) * 0.42;

                            contexte.beginPath();

                            contexte.moveTo(p.x, p.y);
                            contexte.lineTo(q.x, q.y);

                            contexte.strokeStyle = couleurA;
                            contexte.globalAlpha = opacite;
                            contexte.lineWidth = 0.9;

                            contexte.stroke();
                        }
                    }


                    /* Halo lumineux autour des particules. */

                    const rayonHalo = p.rayon * 5;

                    const halo = contexte.createRadialGradient(
                        p.x,
                        p.y,
                        0,
                        p.x,
                        p.y,
                        rayonHalo
                    );

                    halo.addColorStop(
                        0,
                        i % 3 === 0
                            ? couleurA
                            : couleurB
                    );

                    halo.addColorStop(
                        1,
                        "transparent"
                    );

                    contexte.beginPath();

                    contexte.arc(
                        p.x,
                        p.y,
                        rayonHalo,
                        0,
                        Math.PI * 2
                    );

                    contexte.fillStyle = halo;
                    contexte.globalAlpha = 0.32 + pulsation * 0.08;

                    contexte.fill();


                    /* Centre lumineux. */

                    contexte.beginPath();

                    contexte.arc(
                        p.x,
                        p.y,
                        p.rayon,
                        0,
                        Math.PI * 2
                    );

                    contexte.fillStyle = (
                        i % 3 === 0
                            ? couleurA
                            : couleurB
                    );

                    contexte.globalAlpha = 0.75 + pulsation * 0.15;

                    contexte.fill();
                }

                contexte.globalAlpha = 1;

                animation = window.requestAnimationFrame(dessiner);
            }


            /* ---------- Gestion de l'animation ---------- */

            function demarrer() {

                if (
                    actif &&
                    !animation &&
                    !reduireMouvement.matches
                ) {

                    animation = window.requestAnimationFrame(dessiner);
                }
            }

            function suspendre() {

                if (animation) {
                    window.cancelAnimationFrame(animation);
                }

                animation = 0;
            }

            function gererVisibilite() {

                actif = !document.hidden;

                if (actif) {
                    demarrer();
                } else {
                    suspendre();
                }
            }


            dimensionner();
            demarrer();

            window.addEventListener(
                "pointermove",
                suivreCurseur,
                { passive: true }
            );

            window.addEventListener(
                "blur",
                quitterZone
            );

            document.addEventListener(
                "mouseleave",
                quitterZone
            );

            window.addEventListener(
                "resize",
                dimensionner,
                { passive: true }
            );

            document.addEventListener(
                "visibilitychange",
                gererVisibilite
            );
        }
    }


    /* ---------- 3. Apparition progressive des formulaires ---------- */

    function animerFormulaireVisible() {

        if (reduireMouvement.matches) {
            return;
        }

        let panneau;
        let formulaire;

        if (carteSeule) {

            /* Page « Nouveau mot de passe » : la carte joue le rôle du panneau. */
            panneau = carteSeule;
            formulaire = carteSeule.querySelector("form");

        } else {

            const inscriptionActive = container.classList.contains("active");

            formulaire = inscriptionActive
                ? container.querySelector(".form-box.register form")
                : container.querySelector(".form-box.login form");

            if (!formulaire) {
                return;
            }

            panneau = formulaire.closest(".form-box");
        }

        if (!panneau) {
            return;
        }

        panneau.classList.add("ph-form-visible");

        if (getComputedStyle(panneau).visibility !== "visible") {
            return;
        }

        /* Dans la carte seule, le titre et le texte apparaissent avant le formulaire. */
        const enfants = carteSeule
            ? Array.from(carteSeule.children).flatMap((enfant) => {

                return enfant === formulaire
                    ? Array.from(formulaire.children)
                    : [enfant];
            })
            : Array.from(formulaire.children);

        const elements = enfants.filter((element) => {

            return (
                element.getClientRects().length > 0 &&
                getComputedStyle(element).display !== "none"
            );
        });


        elements.forEach((element, index) => {

            element.classList.remove("ph-element-animation");

            void element.offsetWidth;

            element.style.animationDelay = `${index * 110}ms`;

            element.classList.add("ph-element-animation");

            element.addEventListener(
                "animationend",
                () => {

                    element.classList.remove(
                        "ph-element-animation"
                    );

                    element.style.animationDelay = "";

                },
                { once: true }
            );
        });
    }


    /* ---------- 4. Détection de la bascule ---------- */

    const boutonInscription = document.getElementById(
        "bouton-vers-inscription"
    );

    const boutonConnexion = document.getElementById(
        "bouton-vers-connexion"
    );

    let minuteurBascule = null;

    function preparerAnimationFormulaire() {

        window.clearTimeout(minuteurBascule);

        /* Masquer les éléments des deux panneaux pendant la bascule. */

        container.querySelectorAll(".form-box").forEach((panneau) => {
            panneau.classList.remove("ph-form-visible");
        });

        minuteurBascule = window.setTimeout(
            animerFormulaireVisible,
            1850
        );
    }

    boutonInscription?.addEventListener(
        "click",
        preparerAnimationFormulaire
    );

    boutonConnexion?.addEventListener(
        "click",
        preparerAnimationFormulaire
    );


    /* ---------- 5. Apparition initiale ---------- */

    if (!reduireMouvement.matches) {

        window.setTimeout(
            animerFormulaireVisible,
            250
        );
    }


    /* ---------- 6. Nettoyage des animations ---------- */

    reduireMouvement.addEventListener?.(
        "change",
        (evenement) => {

            if (evenement.matches) {

                window.clearTimeout(minuteurBascule);

            }
        }
    );

})();