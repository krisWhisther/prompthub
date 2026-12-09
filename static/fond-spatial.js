// ============================================================
// PromptHub - fond-spatial.js
// Le fond de la page d'accueil : un ciel étoilé avec de la profondeur (3 couches d'étoiles
// qui bougent à des vitesses différentes), des poussières lumineuses qui flottent,
// et de temps en temps une étoile filante. Un simple canvas 2D, fixé derrière la page.
// Les nébuleuses colorées sont dans accueil.css (.fond-nebuleuse).
// ============================================================

(function () {
    "use strict";

    const canvas = document.getElementById("fond-spatial");
    if (!canvas) {
        return;
    }
    const ctx = canvas.getContext("2d");
    const mouvementReduit = window.matchMedia("(prefers-reduced-motion: reduce)");

    // ---------- 1. Réglages ----------
    // Chaque couche : plus elle est loin (profondeur faible), plus ses étoiles sont petites,
    // lentes, et moins elles réagissent au défilement et à la souris.
    const COUCHES = [
        { profondeur: 0.25, densite: 9500, taille: [0.4, 0.9], alpha: [0.25, 0.6] },
        { profondeur: 0.55, densite: 17000, taille: [0.7, 1.4], alpha: [0.35, 0.8] },
        { profondeur: 1.0, densite: 42000, taille: [1.1, 2.1], alpha: [0.5, 1] }
    ];
    const NB_POUSSIERES_PAR_MILLION = 24;   // pour 1 000 000 px² d'écran
    const MAX_ETOILES = 420;

    // ---------- 2. Hasard reproductible (le ciel est le même à chaque chargement) ----------
    let graine = 7;
    function hasard() {
        graine = (graine * 16807) % 2147483647;
        return graine / 2147483647;
    }

    function entre(intervalle) {
        return intervalle[0] + hasard() * (intervalle[1] - intervalle[0]);
    }

    // ---------- 3. État ----------
    let largeur = 0;
    let hauteur = 0;
    let etoiles = [];
    let poussieres = [];
    let etoileFilante = null;
    let prochaineFilante = 3.5;
    let horloge = 0;
    let defilement = 0;
    let sourisX = 0;
    let sourisY = 0;
    let sourisCibleX = 0;
    let sourisCibleY = 0;

    function creerCiel() {
        etoiles = [];
        COUCHES.forEach(function (couche, indice) {
            const nombre = Math.min(Math.round((largeur * hauteur) / couche.densite), MAX_ETOILES);
            for (let k = 0; k < nombre; k += 1) {
                etoiles.push({
                    x: hasard() * largeur,
                    y: hasard() * hauteur,
                    couche: indice,
                    taille: entre(couche.taille),
                    alpha: entre(couche.alpha),
                    phase: hasard() * Math.PI * 2,
                    vitesse: 0.5 + hasard() * 1.6,
                    teinte: hasard()
                });
            }
        });

        const nombrePoussieres = Math.round((largeur * hauteur) / 1000000 * NB_POUSSIERES_PAR_MILLION) + 6;
        poussieres = [];
        for (let k = 0; k < nombrePoussieres; k += 1) {
            poussieres.push({
                x: hasard() * largeur,
                y: hasard() * hauteur,
                rayon: 1.5 + hasard() * 3.2,
                vx: (hasard() - 0.5) * 9,
                vy: -(2 + hasard() * 7),
                phase: hasard() * Math.PI * 2,
                vitesse: 0.25 + hasard() * 0.6,
                profondeur: 0.3 + hasard() * 0.9,
                teinte: Math.floor(hasard() * 3)
            });
        }
    }

    function mesurer() {
        largeur = window.innerWidth;
        hauteur = window.innerHeight;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        canvas.width = Math.round(largeur * dpr);
        canvas.height = Math.round(hauteur * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        creerCiel();
        dessiner(0);
    }

    // ---------- 4. Couleurs selon le thème ----------
    // Sombre : points blancs, bleutés ou violets qui s'additionnent ("lighter").
    // Clair : de petits points colorés doux, pour rester lisibles sur un fond clair.
    const TEINTES_SOMBRES = ["255, 255, 255", "175, 215, 255", "205, 180, 255"];
    const TEINTES_CLAIRES = ["99, 102, 241", "14, 116, 144", "124, 58, 237"];

    function teinte(valeur, clair) {
        const liste = clair ? TEINTES_CLAIRES : TEINTES_SOMBRES;
        return liste[valeur < 0.6 ? 0 : valeur < 0.82 ? 1 : 2];
    }

    // ---------- 5. Dessin d'une image ----------
    function dessiner(dt) {
        const clair = document.documentElement.dataset.theme === "light";
        const statique = mouvementReduit.matches;
        horloge += dt;

        sourisX += (sourisCibleX - sourisX) * 0.05;
        sourisY += (sourisCibleY - sourisY) * 0.05;

        ctx.clearRect(0, 0, largeur, hauteur);
        ctx.globalCompositeOperation = clair ? "source-over" : "lighter";

        // Étoiles : défilement et souris les décalent d'autant plus qu'elles sont proches.
        etoiles.forEach(function (etoile) {
            const couche = COUCHES[etoile.couche];
            const p = couche.profondeur;
            const derive = statique ? 0 : horloge * p * 2.2;
            let x = etoile.x - sourisX * 18 * p;
            let y = etoile.y - defilement * 0.22 * p - sourisY * 12 * p - derive;
            x = ((x % largeur) + largeur) % largeur;
            y = ((y % hauteur) + hauteur) % hauteur;

            const scintille = statique ? 1 : 0.65 + 0.35 * Math.sin(horloge * etoile.vitesse + etoile.phase);
            const alpha = etoile.alpha * scintille * (clair ? 0.55 : 1);
            const couleur = teinte(etoile.teinte, clair);

            ctx.fillStyle = "rgba(" + couleur + "," + alpha.toFixed(3) + ")";
            ctx.beginPath();
            ctx.arc(x, y, etoile.taille, 0, Math.PI * 2);
            ctx.fill();

            // Les étoiles proches ont un petit halo
            if (etoile.couche === 2 && etoile.taille > 1.5) {
                ctx.fillStyle = "rgba(" + couleur + "," + (alpha * 0.14).toFixed(3) + ")";
                ctx.beginPath();
                ctx.arc(x, y, etoile.taille * 3.6, 0, Math.PI * 2);
                ctx.fill();
            }
        });

        // Poussières : grosses taches douces qui montent lentement et ondulent
        poussieres.forEach(function (poussiere) {
            const temps = statique ? 0 : horloge;
            let x = poussiere.x + poussiere.vx * temps + Math.sin(temps * poussiere.vitesse + poussiere.phase) * 14;
            let y = poussiere.y + poussiere.vy * temps - defilement * 0.4 * poussiere.profondeur;
            x -= sourisX * 30 * poussiere.profondeur;
            y -= sourisY * 20 * poussiere.profondeur;
            x = ((x % largeur) + largeur) % largeur;
            y = ((y % hauteur) + hauteur) % hauteur;

            const pulse = statique ? 0.7 : 0.55 + 0.45 * Math.sin(temps * poussiere.vitesse * 1.6 + poussiere.phase);
            const rayon = poussiere.rayon * (3.5 + poussiere.profondeur * 2.5);
            const couleur = clair ? TEINTES_CLAIRES[poussiere.teinte] : ["160, 200, 255", "190, 160, 255", "120, 230, 255"][poussiere.teinte];
            const alpha = (clair ? 0.1 : 0.2) * pulse * poussiere.profondeur;

            const degrade = ctx.createRadialGradient(x, y, 0, x, y, rayon);
            degrade.addColorStop(0, "rgba(" + couleur + "," + alpha.toFixed(3) + ")");
            degrade.addColorStop(1, "rgba(" + couleur + ",0)");
            ctx.fillStyle = degrade;
            ctx.beginPath();
            ctx.arc(x, y, rayon, 0, Math.PI * 2);
            ctx.fill();
        });

        // Étoile filante, de temps en temps (pas en thème clair, ni si on veut moins de mouvement)
        if (!statique && !clair) {
            if (!etoileFilante && horloge > prochaineFilante) {
                const depart = hasard();
                etoileFilante = {
                    x: largeur * (0.15 + depart * 0.7),
                    y: hauteur * (0.02 + hasard() * 0.3),
                    longueur: 110 + hasard() * 110,
                    vitesse: 520 + hasard() * 280,
                    angle: (24 + hasard() * 16) * Math.PI / 180,
                    vie: 0
                };
            }
            if (etoileFilante) {
                etoileFilante.vie += dt;
                const duree = 1.05;
                const avancement = etoileFilante.vie / duree;
                if (avancement >= 1) {
                    etoileFilante = null;
                    prochaineFilante = horloge + 4 + hasard() * 7;
                } else {
                    const distance = etoileFilante.vitesse * etoileFilante.vie;
                    const dx = Math.cos(etoileFilante.angle);
                    const dy = Math.sin(etoileFilante.angle);
                    const tete = { x: etoileFilante.x + dx * distance, y: etoileFilante.y + dy * distance };
                    const queue = { x: tete.x - dx * etoileFilante.longueur, y: tete.y - dy * etoileFilante.longueur };
                    const intensite = Math.sin(avancement * Math.PI);
                    const trainee = ctx.createLinearGradient(queue.x, queue.y, tete.x, tete.y);
                    trainee.addColorStop(0, "rgba(180, 220, 255, 0)");
                    trainee.addColorStop(1, "rgba(235, 245, 255," + (0.85 * intensite).toFixed(3) + ")");
                    ctx.strokeStyle = trainee;
                    ctx.lineWidth = 1.6;
                    ctx.lineCap = "round";
                    ctx.beginPath();
                    ctx.moveTo(queue.x, queue.y);
                    ctx.lineTo(tete.x, tete.y);
                    ctx.stroke();
                    ctx.fillStyle = "rgba(255, 255, 255," + (0.9 * intensite).toFixed(3) + ")";
                    ctx.beginPath();
                    ctx.arc(tete.x, tete.y, 1.8, 0, Math.PI * 2);
                    ctx.fill();
                }
            }
        }

        ctx.globalCompositeOperation = "source-over";
    }

    // ---------- 6. Boucle d'animation ----------
    let identifiantBoucle = 0;
    let dernierInstant = null;

    function boucle(instant) {
        identifiantBoucle = 0;
        if (document.hidden || mouvementReduit.matches) {
            dernierInstant = null;
            return;
        }
        const dt = dernierInstant === null ? 0 : Math.min((instant - dernierInstant) / 1000, 0.1);
        dernierInstant = instant;
        dessiner(dt);
        identifiantBoucle = requestAnimationFrame(boucle);
    }

    function relancer() {
        if (!identifiantBoucle) {
            identifiantBoucle = requestAnimationFrame(boucle);
        }
    }

    // ---------- 7. Défilement, souris, thème ----------
    window.addEventListener("scroll", function () {
        defilement = window.scrollY;
        if (mouvementReduit.matches) {
            dessiner(0);
        }
    }, { passive: true });

    window.addEventListener("pointermove", function (evenement) {
        if (evenement.pointerType === "touch") {
            return;
        }
        sourisCibleX = (evenement.clientX / largeur - 0.5) * 2;
        sourisCibleY = (evenement.clientY / hauteur - 0.5) * 2;
    }, { passive: true });

    window.addEventListener("resize", mesurer);
    document.addEventListener("visibilitychange", relancer);
    mouvementReduit.addEventListener("change", function () {
        relancer();
        dessiner(0);
    });

    // Quand le thème change, on redessine tout de suite (utile si l'animation est à l'arrêt).
    new MutationObserver(function () {
        dessiner(0);
    }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

    // ---------- 8. Démarrage ----------
    defilement = window.scrollY;
    mesurer();
    relancer();
})();
