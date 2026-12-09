// ============================================================
// PromptHub - accueil-scene.js
// La scène 3D de l'en-tête de l'accueil : un noyau lumineux qui pulse, posé sur une
// plateforme, entouré de 5 orbites (vitesses et inclinaisons différentes), de
// particules en mouvement continu et de 4 cartes en verre qui tournent autour.
// Aucune bibliothèque : CSS 3D (perspective, preserve-3d) + un canvas 2D pour les particules.
// Les styles sont dans accueil.css (classes sc-...).
// ============================================================

(function () {
    "use strict";

    const hote = document.getElementById("scene-accueil");
    if (!hote) {
        return;
    }

    const mouvementReduit = window.matchMedia("(prefers-reduced-motion: reduce)");

    // ---------- 1. Réglages (tu peux les modifier) ----------
    const CARTES = [
        { titre: "IA", suite: "Puissante", icone: "puce" },
        { titre: "Automatisation", suite: "Intelligente", icone: "eclair" },
        { titre: "Créativité", suite: "Sans Limites", icone: "cube" },
        { titre: "Productivité", suite: "Maximale", icone: "graphique" }
    ];

    // rayon : taille de l'orbite ; inclinaison / roulis : angle dans l'espace (degrés) ;
    // vitesse : degrés par seconde (négatif = sens inverse) ; orbes : positions des boules (tour = 1).
    const ORBITES = [
        { rayon: 135, inclinaison: 72, roulis: -20, vitesse: 34, couleur: "#9b8cff", orbes: [0], tailleOrbe: 13 },
        { rayon: 178, inclinaison: 60, roulis: 24, vitesse: -26, couleur: "#4fd8ff", orbes: [0], tailleOrbe: 10 },
        { rayon: 288, inclinaison: 66, roulis: -38, vitesse: -12, couleur: "#d17bff", orbes: [0], tailleOrbe: 11 }
    ];

    // Les orbites sont réduites d'un cran pour que la scène reste dans l'en-tête.
    const FACTEUR_ORBITES = 0.88;
    ORBITES.forEach(function (orbite) {
        orbite.rayon *= FACTEUR_ORBITES;
    });

    const NB_PARTICULES = 70;
    const VITESSE_CARTES = 0.27;  // radians par seconde (un tour = environ 23 secondes)
    const RAYON_NOYAU = 78;       // pour une scène de 640 x 500 px (tout est mis à l'échelle)

    const ICONES = {
        puce: '<rect x="6.5" y="6.5" width="11" height="11" rx="2.2"/><rect x="10" y="10" width="4" height="4" rx="0.8"/><path d="M9.5 3v3.5M14.5 3v3.5M9.5 17.5V21M14.5 17.5V21M3 9.5h3.5M3 14.5h3.5M17.5 9.5H21M17.5 14.5H21"/>',
        eclair: '<path d="M13.5 2.5 5 13.5h6l-1 8 8.5-11.5h-6z"/>',
        cube: '<path d="M12 2.8 20.2 7.4v9.2L12 21.2 3.8 16.6V7.4zM12 12l8.2-4.6M12 12 3.8 7.4M12 12v9.2"/>',
        graphique: '<path d="M3.5 20.5h17M6.5 20.5v-6M11.5 20.5v-9.5M16.5 20.5v-6M5 9.5l5-3.5 3.5 2.5L19.5 3.5M15.5 3.5h4v4"/>'
    };

    // ---------- 2. Petits outils ----------
    const RAD = Math.PI / 180;

    function borner(x, min, max) {
        return Math.min(max, Math.max(min, x));
    }

    // Progression douce de 0 à 1 (apparition) : commence à "debut" secondes, dure "duree".
    function phase(t, debut, duree) {
        const x = borner((t - debut) / duree, 0, 1);
        return 1 - Math.pow(1 - x, 3);
    }

    // Même chose avec un petit rebond à la fin (apparition du noyau).
    function phaseRebond(t, debut, duree) {
        const x = borner((t - debut) / duree, 0, 1);
        const c1 = 1.9;
        const c3 = c1 + 1;
        return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
    }

    function creer(classe, parent, balise) {
        const element = document.createElement(balise || "div");
        element.className = classe;
        parent.append(element);
        return element;
    }

    function dimensionner(element, largeur, hauteur) {
        element.style.width = largeur + "px";
        element.style.height = hauteur === undefined ? largeur + "px" : hauteur + "px";
        element.style.marginLeft = -largeur / 2 + "px";
        element.style.marginTop = -(hauteur === undefined ? largeur : hauteur) / 2 + "px";
    }

    // Position d'un point sur un anneau incliné (mêmes rotations que dans le CSS :
    // roulis, puis inclinaison, puis rotation propre de l'anneau).
    function pointSurAnneau(rayon, inclinaison, roulis, angle) {
        const a = angle * RAD;
        const i = inclinaison * RAD;
        const r = roulis * RAD;
        const x1 = rayon * Math.sin(a);
        const y1 = -rayon * Math.cos(a);
        const y2 = y1 * Math.cos(i);
        const z2 = y1 * Math.sin(i);
        return {
            x: x1 * Math.cos(r) - y2 * Math.sin(r),
            y: x1 * Math.sin(r) + y2 * Math.cos(r),
            z: z2
        };
    }

    // ---------- 3. Construction de la scène ----------
    // Dégradé partagé par les icônes des cartes (les couleurs suivent le thème).
    hote.insertAdjacentHTML("beforeend",
        '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>' +
        '<linearGradient id="degrade-icone" x1="0" y1="0" x2="1" y2="1">' +
        '<stop offset="0" style="stop-color:var(--cyan)"/><stop offset="1" style="stop-color:var(--accent-clair)"/>' +
        "</linearGradient></defs></svg>");

    const canvas = creer("sc-particules", hote, "canvas");
    const ctx = canvas.getContext("2d");
    const pivot = creer("sc-pivot", hote);
    const groupe = creer("sc-groupe", pivot);

    const halo = creer("sc-halo", groupe);

    // Plateforme lumineuse
    const plateforme = creer("sc-plateforme", groupe);
    const solLueur = creer("sc-sol sc-sol-lueur", plateforme);
    const solAnneaux = [
        { taille: 150, couleur: "#9fe9ff" },
        { taille: 230, couleur: "#5fd0ff" },
        { taille: 310, couleur: "#8f86ff" },
        { taille: 400, couleur: "#5f9bff" },
        { taille: 500, couleur: "#a974ff" }
    ].map(function (reglage) {
        const anneau = creer("sc-sol sc-sol-anneau", plateforme);
        anneau.style.setProperty("--c", reglage.couleur);
        return { element: anneau, taille: reglage.taille };
    });
    const solDisque = creer("sc-sol sc-sol-disque", plateforme);
    const solGraduation = creer("sc-sol sc-sol-graduation", plateforme);
    solGraduation.style.setProperty("--c", "#8fdcff");

    const faisceau = creer("sc-faisceau", groupe);

    // Orbites : un anneau (la trace) et une ou deux boules
    const orbites = ORBITES.map(function (reglage) {
        const trace = creer("sc-trace", groupe);
        trace.style.setProperty("--c", reglage.couleur);
        const orbes = reglage.orbes.map(function (decalage) {
            const lueur = creer("sc-orb-lueur", groupe);
            const boule = creer("sc-orb", groupe);
            lueur.style.setProperty("--c", reglage.couleur);
            boule.style.setProperty("--c", reglage.couleur);
            return { lueur: lueur, boule: boule, decalage: decalage };
        });
        return { reglage: reglage, trace: trace, orbes: orbes };
    });

    // Noyau : boule, énergie, fil de fer, pulsations
    const noyau = creer("sc-noyau", groupe);
    const boule = creer("sc-boule", noyau);
    const energie = creer("sc-energie", noyau);
    const fil = creer("sc-fil", noyau);
    const meridiens = [];
    for (let k = 0; k < 6; k += 1) {
        meridiens.push(creer("sc-meridien", fil));
    }
    const decalagesParalleles = [-0.62, -0.3, 0, 0.3, 0.62];
    const paralleles = decalagesParalleles.map(function () {
        return creer("sc-parallele", fil);
    });
    const pulsations = [creer("sc-pulsation", noyau), creer("sc-pulsation", noyau)];

    // Cartes en verre
    const cartes = CARTES.map(function (carte) {
        const element = creer("sc-carte", groupe);
        element.innerHTML =
            '<svg viewBox="0 0 24 24" aria-hidden="true">' + ICONES[carte.icone] + "</svg>" +
            "<div><b>" + carte.titre + "</b><span>" + carte.suite + "</span></div>";
        return element;
    });

    // ---------- 4. Dimensions (recalculées si l'écran change de taille) ----------
    let largeur = 0;
    let hauteur = 0;
    let echelle = 1;
    let echelleCartes = 1;
    let rayonCartesX = 280;
    let rayonCartesZ = 190;
    let yPlateforme = 205;

    function mesurer() {
        largeur = hote.clientWidth;
        hauteur = hote.clientHeight;
        if (!largeur || !hauteur) {
            return;
        }
        echelle = borner(Math.min(largeur / 640, hauteur / 500), 0.5, 1.4);
        echelleCartes = Math.max(echelle, 0.82);
        rayonCartesX = Math.min(largeur * 0.36, 300 * echelle);
        rayonCartesZ = 190 * echelle;
        yPlateforme = 205 * echelle;

        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        canvas.width = Math.round(largeur * dpr);
        canvas.height = Math.round(hauteur * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

        dimensionner(halo, 640 * echelle);
        plateforme.style.transform = "translateY(" + yPlateforme + "px)";
        dimensionner(solLueur, 620 * echelle, 230 * echelle);
        solLueur.style.transform = "rotateX(78deg)";
        solAnneaux.forEach(function (anneau) {
            dimensionner(anneau.element, anneau.taille * echelle);
        });
        dimensionner(solDisque, 150 * echelle);
        dimensionner(solGraduation, 350 * echelle);
        dimensionner(faisceau, 130 * echelle, 215 * echelle);
        faisceau.style.transform = "translateY(" + 108 * echelle + "px)";

        const rayon = RAYON_NOYAU * echelle;
        dimensionner(boule, rayon * 2);
        dimensionner(energie, rayon * 1.25);
        meridiens.forEach(function (meridien) {
            dimensionner(meridien, rayon * 2);
        });
        paralleles.forEach(function (parallele, k) {
            const decalage = decalagesParalleles[k];
            dimensionner(parallele, rayon * 2 * Math.sqrt(1 - decalage * decalage));
        });
        pulsations.forEach(function (pulsation) {
            dimensionner(pulsation, rayon * 2.1);
        });

        orbites.forEach(function (orbite) {
            dimensionner(orbite.trace, orbite.reglage.rayon * 2 * echelle);
            orbite.orbes.forEach(function (orbe) {
                const taille = orbite.reglage.tailleOrbe * echelle;
                dimensionner(orbe.boule, taille);
                dimensionner(orbe.lueur, taille * 4.2);
            });
        });

        cartes.forEach(function (carte) {
            carte.style.fontSize = 15 * echelleCartes + "px";
            carte.style.height = 4.8 + "em";
            carte.style.width = "auto";
        });
        // Les cartes de côté ne doivent pas sortir de la scène (petits écrans) : on resserre leur orbite.
        const largeurCarte = Math.max.apply(null, cartes.map(function (carte) {
            return carte.offsetWidth;
        }));
        rayonCartesX = borner(largeur / 2 - largeurCarte / 2 - 8, largeur * 0.08, rayonCartesX);
        dessiner(mouvementReduit.matches ? 6 : horloge);
    }

    // ---------- 5. Particules : étincelles qui montent en spirale vers le noyau ----------
    let graine = 11;
    function hasard() {
        graine = (graine * 16807) % 2147483647;
        return graine / 2147483647;
    }

    const particules = Array.from({ length: NB_PARTICULES }, function () {
        return {
            vie: hasard(),
            duree: 4 + hasard() * 4,
            angle: hasard() * Math.PI * 2,
            tours: (hasard() > 0.5 ? 1 : -1) * (0.6 + hasard() * 1.2),
            rayon: 0.35 + hasard() * 1.1,
            taille: 0.7 + hasard() * 1.9,
            teinte: Math.floor(hasard() * 3)
        };
    });

    const TEINTES_SOMBRES = ["170, 235, 255", "190, 160, 255", "255, 255, 255"];
    const TEINTES_CLAIRES = ["14, 116, 144", "90, 56, 240", "37, 99, 235"];

    function dessinerParticules(t, intro) {
        ctx.clearRect(0, 0, largeur, hauteur);
        const clair = document.documentElement.dataset.theme === "light";
        const teintes = clair ? TEINTES_CLAIRES : TEINTES_SOMBRES;
        ctx.globalCompositeOperation = clair ? "source-over" : "lighter";

        const cx = largeur / 2;
        const cy = hauteur * 0.46;
        const yBas = cy + yPlateforme;
        const rayonBase = 170 * echelle;

        particules.forEach(function (p) {
            const avancement = ((t / p.duree + p.vie) % 1 + 1) % 1;
            const monte = avancement * avancement * (3 - 2 * avancement);
            const rayon = rayonBase * p.rayon * (1 - 0.8 * monte);
            const angle = p.angle + p.tours * avancement * Math.PI * 2;
            const x = cx + Math.sin(angle) * rayon;
            const y = yBas - (yBas - cy) * monte - 8 * echelle + Math.cos(angle) * rayon * 0.2;
            const alpha = Math.sin(avancement * Math.PI) * 0.85 * intro;
            if (alpha <= 0.01) {
                return;
            }
            const taille = p.taille * (0.6 + echelle * 0.5);
            ctx.fillStyle = "rgba(" + teintes[p.teinte] + "," + (alpha * (clair ? 0.75 : 1)).toFixed(3) + ")";
            ctx.beginPath();
            ctx.arc(x, y, taille, 0, Math.PI * 2);
            ctx.fill();
            ctx.fillStyle = "rgba(" + teintes[p.teinte] + "," + (alpha * 0.16).toFixed(3) + ")";
            ctx.beginPath();
            ctx.arc(x, y, taille * 3.4, 0, Math.PI * 2);
            ctx.fill();
        });
        ctx.globalCompositeOperation = "source-over";
    }

    // ---------- 6. Dessin d'une image ----------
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

        // Inclinaison de la scène : souris, ou léger balancement au repos
        inclinaisonX += (inclinaisonCibleX - inclinaisonX) * 0.1;
        inclinaisonY += (inclinaisonCibleY - inclinaisonY) * 0.1;
        const balanceY = survol || statique ? 0 : Math.sin(t * 0.35) * 2.2;
        const balanceX = survol || statique ? 0 : Math.cos(t * 0.27) * 1.2;
        pivot.style.transform =
            "rotateX(" + (-inclinaisonY * 7 + balanceX).toFixed(2) + "deg) " +
            "rotateY(" + (inclinaisonX * 11 + balanceY).toFixed(2) + "deg)";

        const pouls = 0.5 + 0.5 * Math.sin(t * 2.3);
        const entreeNoyau = phaseRebond(t, 0.15, 1.1);
        const entreeHalo = phase(t, 0, 1.8);

        // Halo et noyau
        halo.style.opacity = ((0.62 + 0.3 * pouls) * entreeHalo).toFixed(3);
        halo.style.transform = "translateZ(-160px) scale(" + (0.9 + 0.1 * pouls + 0.1 * entreeHalo).toFixed(3) + ")";
        noyau.style.transform = "scale(" + Math.max(entreeNoyau, 0.001).toFixed(3) + ")";
        energie.style.opacity = (0.55 + 0.45 * pouls).toFixed(3);
        energie.style.transform = "scale(" + (0.85 + 0.35 * pouls).toFixed(3) + ")";
        fil.style.transform = "rotateZ(16deg) rotateY(" + ((t * 16) % 360).toFixed(2) + "deg)";
        meridiens.forEach(function (meridien, k) {
            meridien.style.transform = "rotateY(" + k * 30 + "deg)";
        });
        paralleles.forEach(function (parallele, k) {
            parallele.style.transform =
                "translateY(" + (decalagesParalleles[k] * RAYON_NOYAU * echelle).toFixed(2) + "px) rotateX(90deg)";
        });
        pulsations.forEach(function (pulsation, k) {
            const avancement = (t / 3.2 + k * 0.5) % 1;
            pulsation.style.opacity = (Math.pow(1 - avancement, 1.7) * 0.6 * entreeNoyau).toFixed(3);
            pulsation.style.transform = "scale(" + (1 + 1.9 * avancement).toFixed(3) + ")";
        });

        // Plateforme et faisceau
        solAnneaux.forEach(function (anneau, k) {
            const entree = phase(t, 0.2 + 0.12 * k, 0.9);
            const scintille = 0.78 + 0.22 * Math.sin(t * 1.7 - k * 0.9);
            anneau.element.style.opacity = (entree * scintille).toFixed(3);
            anneau.element.style.transform = "rotateX(78deg) scale(" + (0.4 + 0.6 * entree).toFixed(3) + ")";
        });
        solDisque.style.opacity = (phase(t, 0.2, 0.9) * (0.75 + 0.25 * pouls)).toFixed(3);
        solDisque.style.transform = "rotateX(78deg)";
        solLueur.style.opacity = (phase(t, 0.1, 1.2) * (0.7 + 0.3 * pouls)).toFixed(3);
        solGraduation.style.opacity = (phase(t, 0.5, 1) * 0.75).toFixed(3);
        solGraduation.style.transform = "rotateX(78deg) rotateZ(" + ((t * 11) % 360).toFixed(2) + "deg)";
        faisceau.style.opacity = (phase(t, 0.6, 1.2) * (0.55 + 0.35 * pouls)).toFixed(3);

        // Orbites et boules
        orbites.forEach(function (orbite, k) {
            const r = orbite.reglage;
            const entree = phase(t, 0.5 + 0.13 * k, 1.1);
            const rotation = t * r.vitesse;
            orbite.trace.style.opacity = entree.toFixed(3);
            orbite.trace.style.transform =
                "rotateZ(" + r.roulis + "deg) rotateX(" + r.inclinaison + "deg) rotateZ(" + (rotation % 360).toFixed(2) +
                "deg) scale(" + (0.55 + 0.45 * entree).toFixed(3) + ")";
            orbite.orbes.forEach(function (orbe) {
                const p = pointSurAnneau(r.rayon * echelle * (0.55 + 0.45 * entree), r.inclinaison, r.roulis, rotation + orbe.decalage * 360);
                const placement = "translate3d(" + p.x.toFixed(2) + "px," + p.y.toFixed(2) + "px," + p.z.toFixed(2) + "px)";
                orbe.boule.style.transform = placement;
                orbe.lueur.style.transform = placement;
                orbe.boule.style.opacity = entree.toFixed(3);
                orbe.lueur.style.opacity = (entree * (0.7 + 0.3 * Math.sin(t * 3 + k))).toFixed(3);
            });
        });

        // Cartes en verre : elles tournent autour du noyau, celles de devant sont nettes
        cartes.forEach(function (carte, i) {
            const entree = phase(t, 1.2 + i * 0.28, 1);
            const angle = t * VITESSE_CARTES + i * Math.PI / 2 + 0.6;
            const rayonX = rayonCartesX * (0.55 + 0.45 * entree);
            const rayonZ = rayonCartesZ * (0.55 + 0.45 * entree);
            const x = Math.sin(angle) * rayonX;
            const z = Math.cos(angle) * rayonZ;
            const profondeur = (Math.cos(angle) + 1) / 2;
            const y = z * 0.36 + Math.sin(t * 0.9 + i * 1.7) * 6 * echelle;
            carte.style.transform =
                "translate3d(" + x.toFixed(2) + "px," + y.toFixed(2) + "px," + z.toFixed(2) + "px) " +
                "rotateY(" + (-Math.sin(angle) * 20).toFixed(2) + "deg) translate(-50%,-50%) scale(" + (0.8 + 0.2 * entree).toFixed(3) + ")";
            carte.style.opacity = ((0.3 + 0.7 * Math.pow(profondeur, 1.5)) * entree).toFixed(3);
            const flou = (1 - profondeur) * 1.8;
            carte.style.filter = flou > 0.15 ? "blur(" + flou.toFixed(2) + "px)" : "none";
        });

        dessinerParticules(t, phase(t, 0.4, 1.6));
    }

    // ---------- 7. Boucle d'animation (arrêtée si la scène n'est pas visible) ----------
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
        }).observe(hote);
    }
    document.addEventListener("visibilitychange", relancer);
    mouvementReduit.addEventListener("change", function () {
        mesurer();
        relancer();
    });

    // ---------- 8. Souris : la scène s'incline ----------
    const section = hote.closest(".hero-scene") || hote;

    section.addEventListener("pointermove", function (evenement) {
        if (evenement.pointerType === "touch" || mouvementReduit.matches) {
            return;
        }
        const zone = hote.getBoundingClientRect();
        inclinaisonCibleX = borner(((evenement.clientX - zone.left) / zone.width - 0.5) * 2, -1, 1);
        inclinaisonCibleY = borner(((evenement.clientY - zone.top) / zone.height - 0.5) * 2, -1, 1);
        survol = true;
    });

    section.addEventListener("pointerleave", function () {
        inclinaisonCibleX = 0;
        inclinaisonCibleY = 0;
        survol = false;
    });

    // ---------- 9. Démarrage ----------
    new ResizeObserver(mesurer).observe(hote);
    mesurer();
    relancer();
})();
