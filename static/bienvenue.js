"use strict";

/* ============================================================
   PROMPTHUB — ANIMATIONS DE BIENVENUE
   Particules légères, parallaxe et déconnexion.
   ============================================================ */

const canvas = document.getElementById("particules");
const contexte = canvas.getContext("2d");

const boutonDeconnexion = document.getElementById("bouton-deconnexion");

const preferenceMouvement = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
);

let largeur = window.innerWidth;
let hauteur = window.innerHeight;

let particules = [];
let animationActive = true;
let animationFrame = null;

const nombreParticules = Math.min(
    55,
    Math.max(22, Math.round(window.innerWidth / 25))
);

const pointeur = {
    x: largeur / 2,
    y: hauteur / 2
};


/* ---------- Gestion du canvas ---------- */

function redimensionnerCanvas() {
    largeur = window.innerWidth;
    hauteur = window.innerHeight;

    const ratio = Math.min(window.devicePixelRatio || 1, 1.5);

    canvas.width = Math.round(largeur * ratio);
    canvas.height = Math.round(hauteur * ratio);

    canvas.style.width = largeur + "px";
    canvas.style.height = hauteur + "px";

    contexte.setTransform(ratio, 0, 0, ratio, 0, 0);
}

function creerParticule() {
    return {
        x: Math.random() * largeur,
        y: Math.random() * hauteur,

        // Particules plus grandes
        rayon: Math.random() * 1.8 + 1.2,

        // Déplacement légèrement plus perceptible
        vitesseX: (Math.random() - 0.5) * 0.3,
        vitesseY: (Math.random() - 0.5) * 0.3,

        // Luminosité renforcée
        opacite: Math.random() * 0.4 + 0.45,

        // Alternance cyan / violet
        couleur: Math.random() > 0.5
            ? "166, 147, 255"
            : "91, 220, 255"
    };
}

function initialiserParticules() {
    particules = [];

    for (let i = 0; i < nombreParticules; i++) {
        particules.push(creerParticule());
    }
}


/* ---------- Animation des particules ---------- */

function dessinerParticules() {
    contexte.clearRect(0, 0, largeur, hauteur);

    for (const particule of particules) {
        particule.x += particule.vitesseX;
        particule.y += particule.vitesseY;

        if (particule.x < -5) {
            particule.x = largeur + 5;
        }

        if (particule.x > largeur + 5) {
            particule.x = -5;
        }

        if (particule.y < -5) {
            particule.y = hauteur + 5;
        }

        if (particule.y > hauteur + 5) {
            particule.y = -5;
        }

        contexte.beginPath();

        contexte.arc(
            particule.x,
            particule.y,
            particule.rayon,
            0,
            Math.PI * 2
        );

        // Halo extérieur
        contexte.beginPath();

        contexte.arc(
            particule.x,
            particule.y,
            particule.rayon * 3,
            0,
            Math.PI * 2
        );

        contexte.fillStyle = `rgba(${particule.couleur}, ${particule.opacite * 0.13})`;
        contexte.fill();

        // Centre lumineux
        contexte.beginPath();

        contexte.arc(
            particule.x,
            particule.y,
            particule.rayon,
            0,
            Math.PI * 2
        );

        contexte.fillStyle = `rgba(${particule.couleur}, ${particule.opacite})`;
        contexte.fill();
    }

    for (let i = 0; i < particules.length; i++) {
        for (let j = i + 1; j < particules.length; j++) {
            const a = particules[i];
            const b = particules[j];

            const distanceX = a.x - b.x;
            const distanceY = a.y - b.y;

            const distance = Math.sqrt(
                distanceX * distanceX + distanceY * distanceY
            );

            if (distance < 105) {
                const opacite = (1 - distance / 105) * 0.24;

                contexte.beginPath();
                contexte.moveTo(a.x, a.y);
                contexte.lineTo(b.x, b.y);

                contexte.strokeStyle = `rgba(91, 194, 255, ${opacite})`;
                contexte.lineWidth = 0.9;
                contexte.stroke();
            }
        }
    }
}

function boucleAnimation() {
    if (!animationActive || document.hidden || preferenceMouvement.matches) {
        animationFrame = null;
        return;
    }

    dessinerParticules();

    animationFrame = requestAnimationFrame(boucleAnimation);
}

function demarrerAnimation() {
    if (
        animationActive &&
        !document.hidden &&
        !preferenceMouvement.matches &&
        animationFrame === null
    ) {
        animationFrame = requestAnimationFrame(boucleAnimation);
    }
}

function arreterAnimation() {
    if (animationFrame !== null) {
        cancelAnimationFrame(animationFrame);
        animationFrame = null;
    }
}


/* ---------- Événements ---------- */

window.addEventListener("resize", () => {
    redimensionnerCanvas();
    initialiserParticules();
});

document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
        arreterAnimation();
    } else {
        demarrerAnimation();
    }
});

preferenceMouvement.addEventListener("change", () => {
    if (preferenceMouvement.matches) {
        arreterAnimation();
        contexte.clearRect(0, 0, largeur, hauteur);
    } else {
        demarrerAnimation();
    }
});


/* ---------- Effet magnétique du noyau AI ---------- */

const sceneCentrale = document.querySelector(".scene-centrale");

const mouvementSourisDisponible = window.matchMedia(
    "(hover: hover) and (pointer: fine)"
);

let cadreMagnetique = null;

function appliquerEffetMagnetique(evenement) {
    pointeur.x = evenement.clientX;
    pointeur.y = evenement.clientY;

    if (
        !sceneCentrale ||
        !mouvementSourisDisponible.matches ||
        preferenceMouvement.matches
    ) {
        return;
    }

    if (cadreMagnetique !== null) {
        return;
    }

    cadreMagnetique = requestAnimationFrame(() => {
        const rectangle = sceneCentrale.getBoundingClientRect();

        const centreX = rectangle.left + rectangle.width / 2;
        const centreY = rectangle.top + rectangle.height / 2;

        const differenceX = (evenement.clientX - centreX) / (rectangle.width / 2);
        const differenceY = (evenement.clientY - centreY) / (rectangle.height / 2);

        const forceX = Math.max(-1, Math.min(1, differenceX));
        const forceY = Math.max(-1, Math.min(1, differenceY));

        sceneCentrale.style.setProperty(
            "--mag-x",
            `${forceX * 9}px`
        );

        sceneCentrale.style.setProperty(
            "--mag-y",
            `${forceY * 9}px`
        );

        sceneCentrale.style.setProperty(
            "--mag-rotation",
            `${forceX * 2.5}deg`
        );

        sceneCentrale.classList.add("magnetique-actif");

        cadreMagnetique = null;
    });
}

function reinitialiserEffetMagnetique() {
    if (!sceneCentrale) return;

    if (cadreMagnetique !== null) {
        cancelAnimationFrame(cadreMagnetique);
        cadreMagnetique = null;
    }

    sceneCentrale.style.setProperty("--mag-x", "0px");
    sceneCentrale.style.setProperty("--mag-y", "0px");
    sceneCentrale.style.setProperty("--mag-rotation", "0deg");

    sceneCentrale.classList.remove("magnetique-actif");
}

if (sceneCentrale && mouvementSourisDisponible.matches) {
    window.addEventListener(
        "pointermove",
        appliquerEffetMagnetique,
        { passive: true }
    );

    sceneCentrale.addEventListener(
        "pointerleave",
        reinitialiserEffetMagnetique
    );

    window.addEventListener("blur", reinitialiserEffetMagnetique);

    document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
            reinitialiserEffetMagnetique();
        }
    });
}


/* ---------- Déconnexion ---------- */

boutonDeconnexion.addEventListener("click", async () => {
    const confirmer = window.confirm(
        "Souhaites-tu vraiment te déconnecter de PromptHub ?"
    );

    if (!confirmer) {
        return;
    }

    boutonDeconnexion.disabled = true;
    boutonDeconnexion.textContent = "Déconnexion...";

    try {
        const reponse = await fetch("/api/deconnexion", {
            method: "POST"
        });

        if (!reponse.ok) {
            throw new Error("La déconnexion a échoué.");
        }

        window.location.href = "/";

    } catch (erreur) {
        boutonDeconnexion.disabled = false;
        boutonDeconnexion.innerHTML = 'Quitter <span aria-hidden="true">↗</span>';

        window.alert(
            "Impossible de se déconnecter pour le moment. Réessaie."
        );
    }
});


/* ---------- Initialisation ---------- */

redimensionnerCanvas();
initialiserParticules();
demarrerAnimation();
