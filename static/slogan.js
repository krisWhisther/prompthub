// ============================================================
// PromptHub - slogan.js
// Tuile slogan animée en 3D : trois mots en orbite autour d'un noyau.
// Aucune bibliothèque : CSS 3D (perspective, preserve-3d) + un peu de JavaScript.
// Les styles sont dans slogan.css.
// ============================================================

(function () {
    "use strict";

    // ---------- 1. Réglages (tu peux les modifier) ----------
    const MOTS = ["Imaginez.", "Créez.", "Innovez."];
    const DUREE_CYCLE = 9;      // secondes pour faire défiler les 3 mots
    const PART_REPOS = 0.7;     // part de chaque étape où le mot reste immobile (0 à 1)
    const LARGEUR_REPERE = 268; // taille de tuile pour laquelle les dimensions sont pensées
    const HAUTEUR_REPERE = 165;

    const tuile = document.getElementById("slogan");
    if (!tuile) {
        return;
    }

    const NB_MOTS = MOTS.length;
    const mouvementReduit = window.matchMedia("(prefers-reduced-motion: reduce)");

    // ---------- 2. Petites fonctions de calcul ----------
    function accelererPuisFreiner(x) {
        return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
    }

    // Progression continue : un nombre entier = mot au repos, une fraction = transition
    function progression(t) {
        const duree = DUREE_CYCLE / NB_MOTS;
        const p = (((t % DUREE_CYCLE) + DUREE_CYCLE) % DUREE_CYCLE) / duree;
        const etape = Math.floor(p);
        const reste = p - etape;
        if (reste < PART_REPOS) {
            return etape;
        }
        return etape + accelererPuisFreiner((reste - PART_REPOS) / (1 - PART_REPOS));
    }

    // Écart du mot i par rapport à l'avant : 0 = devant, positif = à venir, négatif = passé
    function decalage(i, s) {
        return ((((i - s + NB_MOTS / 2) % NB_MOTS) + NB_MOTS) % NB_MOTS) - NB_MOTS / 2;
    }

    // ---------- 3. Construction de la scène ----------
    function creer(classe, parent, balise) {
        const element = document.createElement(balise || "div");
        element.className = classe;
        parent.append(element);
        return element;
    }

    tuile.replaceChildren();
    const vue = creer("slogan-vue", tuile);
    const pivot = creer("slogan-pivot", vue);
    const groupe = creer("slogan-groupe", pivot);
    const halo = creer("slogan-halo", groupe);
    const piste = creer("slogan-piste", groupe);
    const anneaux = [
        creer("slogan-anneau", groupe),
        creer("slogan-anneau slogan-anneau-cyan", groupe)
    ];
    anneaux.forEach(function (anneau) {
        creer("slogan-satellite", anneau, "i");
    });
    const lueur = creer("slogan-lueur", groupe);
    const noyau = creer("slogan-noyau", groupe);
    const noeuds = MOTS.map(function () {
        return creer("slogan-noeud", groupe, "i");
    });
    const mots = MOTS.map(function (texte) {
        const mot = creer("slogan-mot", groupe, "span");
        mot.textContent = texte;
        return mot;
    });
    creer("slogan-reflet", tuile);
    const reperes = creer("slogan-reperes", tuile);
    const points = MOTS.map(function () {
        return creer("", reperes, "i");
    });

    // ---------- 4. Dimensions (recalculées si la tuile change de taille) ----------
    let largeur = 0;
    let hauteur = 0;
    let echelle = 1;
    let rayonX = 108;
    let rayonZ = 64;
    let yNoyau = -20;
    let yMot = 8;
    let yPiste = 44;

    function mesurer() {
        largeur = tuile.clientWidth;
        hauteur = tuile.clientHeight;
        if (!largeur || !hauteur) {
            return;
        }
        echelle = Math.min(largeur / LARGEUR_REPERE, hauteur / HAUTEUR_REPERE);
        rayonX = Math.min(largeur * 0.4, 112 * echelle * (largeur > 400 ? 1.3 : 1));
        rayonZ = 64 * echelle;
        yNoyau = -20 * echelle;
        yMot = 8 * echelle;
        yPiste = 44 * echelle;

        const tailleHalo = 220 * echelle;
        halo.style.width = tailleHalo + "px";
        halo.style.height = tailleHalo + "px";
        halo.style.marginLeft = -tailleHalo / 2 + "px";
        halo.style.marginTop = -tailleHalo / 2 + "px";

        const tailleLueur = 86 * echelle;
        lueur.style.width = tailleLueur + "px";
        lueur.style.height = tailleLueur + "px";
        lueur.style.marginLeft = -tailleLueur / 2 + "px";
        lueur.style.marginTop = -tailleLueur / 2 + "px";

        const tailleNoyau = 24 * echelle;
        noyau.style.width = tailleNoyau + "px";
        noyau.style.height = tailleNoyau + "px";
        noyau.style.marginLeft = -tailleNoyau / 2 + "px";
        noyau.style.marginTop = -tailleNoyau / 2 + "px";

        piste.style.width = rayonX * 2 + "px";
        piste.style.height = rayonZ * 2 + "px";
        piste.style.marginLeft = -rayonX + "px";
        piste.style.marginTop = -rayonZ + "px";

        anneaux.forEach(function (anneau, k) {
            const rayon = (k ? 70 : 52) * echelle;
            anneau.style.width = rayon * 2 + "px";
            anneau.style.height = rayon * 2 + "px";
            anneau.style.marginLeft = -rayon + "px";
            anneau.style.marginTop = -rayon + "px";
        });

        mots.forEach(function (mot) {
            mot.style.fontSize = 31 * echelle + "px";
        });
        dessiner(mouvementReduit.matches ? 0 : horloge);
    }

    // ---------- 5. Dessin d'une image ----------
    let horloge = 0;
    let inclinaisonCibleX = 0;
    let inclinaisonCibleY = 0;
    let inclinaisonX = 0;
    let inclinaisonY = 0;
    let survol = false;

    function dessiner(t) {
        if (!largeur) {
            return;
        }
        const statique = mouvementReduit.matches;
        const s = progression(t);
        const transition = Math.sin(Math.PI * (s - Math.floor(s)));

        // Inclinaison de toute la scène : souris, ou léger balancement au repos
        inclinaisonX += (inclinaisonCibleX - inclinaisonX) * 0.14;
        inclinaisonY += (inclinaisonCibleY - inclinaisonY) * 0.14;
        const balanceY = survol || statique ? 0 : Math.sin(t * 0.7) * 3.2;
        const balanceX = survol || statique ? 0 : Math.cos(t * 0.5) * 1.8;
        pivot.style.transform =
            "rotateX(" + (-inclinaisonY * 9 + balanceX).toFixed(2) + "deg) " +
            "rotateY(" + (inclinaisonX * 14 + balanceY).toFixed(2) + "deg)";

        // Noyau et halo : petite pulsation à chaque changement de mot
        halo.style.transform = "translate3d(0," + yNoyau + "px,-20px) scale(" + (1 + 0.18 * transition).toFixed(3) + ")";
        halo.style.opacity = (0.8 + 0.2 * transition).toFixed(3);
        lueur.style.transform = "translate3d(0," + yNoyau + "px,-12px) scale(" + (1 + 0.35 * transition).toFixed(3) + ")";
        noyau.style.transform = "translate3d(0," + yNoyau + "px,-6px) scale(" + (1 + 0.25 * transition).toFixed(3) + ")";
        anneaux[0].style.transform =
            "translate3d(0," + yNoyau + "px,-10px) rotateX(74deg) rotateY(14deg) rotateZ(" + ((t * 38) % 360).toFixed(2) + "deg)";
        anneaux[1].style.transform =
            "translate3d(0," + yNoyau + "px,-10px) rotateX(64deg) rotateY(-26deg) rotateZ(" + ((-t * 26) % 360).toFixed(2) + "deg)";
        piste.style.transform = "translateY(" + yPiste + "px) rotateX(90deg)";

        // Les trois mots sur leur piste : celui de devant est net, les autres reculent
        mots.forEach(function (mot, i) {
            const angle = decalage(i, s) * (Math.PI * 2 / NB_MOTS);
            const x = Math.sin(angle) * rayonX;
            const z = Math.cos(angle) * rayonZ;
            const profondeur = (Math.cos(angle) + 1) / 2;
            mot.style.transform =
                "translate3d(" + x.toFixed(2) + "px," + yMot + "px," + z.toFixed(2) + "px) rotateX(12deg) translate(-50%,-50%)";
            mot.style.opacity = (0.1 + 0.9 * Math.pow(profondeur, 2.4)).toFixed(3);
            const flou = (1 - profondeur) * 2.2;
            mot.style.filter = flou > 0.15 ? "blur(" + flou.toFixed(2) + "px)" : "none";

            const noeud = noeuds[i];
            noeud.style.transform =
                "translate3d(" + x.toFixed(2) + "px," + yPiste + "px," + z.toFixed(2) + "px) scale(" + (0.6 + 0.9 * Math.pow(profondeur, 3)).toFixed(3) + ")";
            noeud.style.opacity = (0.25 + 0.75 * profondeur).toFixed(3);
        });

        const actif = Math.round(s) % NB_MOTS;
        points.forEach(function (point, k) {
            point.classList.toggle("actif", k === actif);
        });
    }

    // ---------- 6. Boucle d'animation (arrêtée si la tuile n'est pas visible) ----------
    let visible = true;
    let identifiantBoucle = 0;
    let dernierInstant = null;

    function boucle(instant) {
        identifiantBoucle = 0;
        if (!visible || document.hidden || mouvementReduit.matches) {
            dernierInstant = null;
            return;
        }
        if (dernierInstant !== null) {
            horloge += Math.min((instant - dernierInstant) / 1000, 0.1);
        }
        dernierInstant = instant;
        dessiner(horloge);
        identifiantBoucle = requestAnimationFrame(boucle);
    }

    function relancer() {
        if (!identifiantBoucle) {
            identifiantBoucle = requestAnimationFrame(boucle);
        }
    }

    if ("IntersectionObserver" in window) {
        new IntersectionObserver(function (entrees) {
            visible = entrees[0].isIntersecting;
            relancer();
        }).observe(tuile);
    }
    document.addEventListener("visibilitychange", relancer);
    mouvementReduit.addEventListener("change", function () {
        mesurer();
        relancer();
    });

    // ---------- 7. Souris : la tuile s'incline et le reflet suit le curseur ----------
    tuile.addEventListener("pointermove", function (evenement) {
        if (evenement.pointerType === "touch" || mouvementReduit.matches) {
            return;
        }
        const zone = tuile.getBoundingClientRect();
        const x = (evenement.clientX - zone.left) / zone.width;
        const y = (evenement.clientY - zone.top) / zone.height;
        inclinaisonCibleX = (x - 0.5) * 2;
        inclinaisonCibleY = (y - 0.5) * 2;
        survol = true;
        tuile.style.setProperty("--reflet-x", x * 100 + "%");
        tuile.style.setProperty("--reflet-y", y * 100 + "%");
    });

    tuile.addEventListener("pointerleave", function () {
        inclinaisonCibleX = 0;
        inclinaisonCibleY = 0;
        survol = false;
        tuile.style.setProperty("--reflet-x", "50%");
        tuile.style.setProperty("--reflet-y", "-10%");
    });

    // ---------- 8. Démarrage ----------
    new ResizeObserver(mesurer).observe(tuile);
    mesurer();
    relancer();
})();
