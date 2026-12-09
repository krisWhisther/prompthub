// ============================================================
// PromptHub - slogan.js
// L'en-tête de la page d'accueil (templates/index.html) :
//   1. au chargement, le badge « Bienvenue sur PromptHub » puis le slogan
//      « Imaginez. Créez. Innovez. » s'écrivent lettre par lettre ;
//   2. dès qu'on fait défiler la page, les lignes se rétractent vers le haut ;
//      en revenant tout en haut, elles réapparaissent ligne par ligne.
// Les mises en forme sont dans slogan.css. Rien ne bouge si l'utilisateur a
// demandé moins d'animations : le texte reste simplement affiché.
// ============================================================

(function () {
    "use strict";

    const contenu = document.querySelector(".hero-contenu");
    const mouvementReduit = window.matchMedia("(prefers-reduced-motion: reduce)");

    if (!contenu || mouvementReduit.matches) {
        return;
    }

    // Réglages (en millisecondes, sauf les seuils de défilement qui sont en pixels).
    const BADGE_DEBUT = 150;      // le badge commence à s'écrire
    const BADGE_PAS = 32;         // délai entre deux lettres du badge
    const SLOGAN_DEBUT = 700;     // le slogan commence à s'écrire (pendant la fin du badge)
    const SLOGAN_PAS = 58;        // délai entre deux lettres du slogan
    const SLOGAN_PAUSE = 140;     // petite pause entre deux lignes du slogan
    const SEUIL_RETRAIT = 90;     // au-delà de ce défilement, les lignes se rétractent
    const SEUIL_RETOUR = 40;      // en dessous, elles réapparaissent (plus bas que le seuil de retrait : pas de clignotement)

    // ---------- Les 4 lignes : le badge, puis les trois mots du slogan ----------
    const lignes = [contenu.querySelector(".hero-badge")]
        .concat(Array.from(contenu.querySelectorAll(".hero-slogan .mot")))
        .filter(Boolean);

    lignes.forEach(function (ligne, rang) {
        ligne.classList.add("ligne-hero");
        ligne.style.setProperty("--ligne", rang);
    });

    // ---------- 1. Écriture lettre par lettre ----------
    // Remplace le texte d'un élément par une <span> par lettre (animée en CSS grâce à --d, son
    // délai), et renvoie l'instant où la dernière lettre commence à apparaître.
    function decouper(element, depart, pas) {
        const texte = element.textContent.trim();
        const mots = texte.split(/\s+/);
        const total = texte.replace(/\s+/g, "").length;

        // Les lecteurs d'écran lisent le texte entier ; les lettres isolées sont masquées pour eux.
        const pourLecteurs = document.createElement("span");
        pourLecteurs.className = "lecteur-seul";
        pourLecteurs.textContent = texte;

        const visuel = document.createElement("span");
        visuel.setAttribute("aria-hidden", "true");

        let rang = 0;
        mots.forEach(function (mot, numero) {
            if (numero > 0) {
                visuel.append(" ");
            }
            // Chaque mot reste d'un seul bloc : un retour à la ligne ne coupe jamais un mot.
            const groupe = document.createElement("span");
            groupe.className = "slogan-mot";
            Array.from(mot).forEach(function (caractere) {
                const lettre = document.createElement("span");
                lettre.className = "lettre";
                lettre.textContent = caractere;
                lettre.style.setProperty("--d", depart + rang * pas + "ms");
                // --t va de 0 à 1 le long du mot : il sert au dégradé de couleur (voir slogan.css).
                lettre.style.setProperty("--t", total > 1 ? (rang / (total - 1)).toFixed(3) : "0");
                groupe.append(lettre);
                rang += 1;
            });
            visuel.append(groupe);
        });

        element.replaceChildren(pourLecteurs, visuel);
        element.classList.add("est-decoupe");
        return depart + total * pas;
    }

    const demarreEnBas = window.scrollY > SEUIL_RETRAIT;

    if (!demarreEnBas) {
        const texteBadge = contenu.querySelector(".hero-badge [data-lettres]");
        if (texteBadge) {
            decouper(texteBadge, BADGE_DEBUT, BADGE_PAS);
        }

        let instant = SLOGAN_DEBUT;
        contenu.querySelectorAll(".hero-slogan [data-lettres]").forEach(function (mot) {
            instant = decouper(mot, instant, SLOGAN_PAS) + SLOGAN_PAUSE;
        });
    }

    // ---------- 2. Rétraction au défilement ----------
    let retracte = false;
    let evaluationPrevue = false;

    function appliquer(valeur) {
        retracte = valeur;
        contenu.classList.toggle("retracte", valeur);
    }

    function evaluer() {
        evaluationPrevue = false;
        const defilement = window.scrollY;
        if (!retracte && defilement > SEUIL_RETRAIT) {
            appliquer(true);
        } else if (retracte && defilement < SEUIL_RETOUR) {
            appliquer(false);
        }
    }

    window.addEventListener("scroll", function () {
        // Au plus une évaluation par image affichée.
        if (!evaluationPrevue) {
            evaluationPrevue = true;
            window.requestAnimationFrame(evaluer);
        }
    }, { passive: true });

    // Page rechargée déjà défilée : les lignes sont rangées d'emblée, sans animation ni écriture.
    if (demarreEnBas) {
        contenu.querySelectorAll("[data-lettres]").forEach(function (texte) {
            texte.classList.add("texte-direct");
        });
        contenu.classList.add("sans-transition");
        appliquer(true);
        void contenu.offsetWidth;
        contenu.classList.remove("sans-transition");
    }
})();
