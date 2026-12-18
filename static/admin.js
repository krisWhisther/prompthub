/* ============================================================
   PromptHub - admin.js : la tour de contrôle (page /admin)
   0. Petits outils   1. Vocabulaire   2. Graphiques   3. Le direct
   4. Les vues (tableau de bord, direct, journal, membres, fiche ; les signalements sont dans admin-signalements.js)
   5. Le routeur (#/tableau, #/direct, #/journal, #/membres, #/signalements)
   Aucune bibliothèque : les graphiques sont dessinés en SVG ici même.
   ============================================================ */
(function () {
    "use strict";

    const contenu = document.getElementById("adm-contenu");
    const titrePage = document.getElementById("adm-titre");
    const indicateurDirect = document.getElementById("adm-direct");
    const texteDirect = document.getElementById("adm-direct-texte");
    const bulle = document.getElementById("adm-bulle");
    const boutonTheme = document.getElementById("adm-theme");
    const CLE_THEME = "prompthub-theme";

    // ============================================================
    // 0. Petits outils
    // ============================================================
    function ajouter(parent, enfants) {
        if (enfants === null || enfants === undefined || enfants === false) {
            return;
        }
        if (Array.isArray(enfants)) {
            enfants.forEach(function (enfant) {
                ajouter(parent, enfant);
            });
        } else if (enfants instanceof Node) {
            parent.appendChild(enfants);
        } else {
            parent.appendChild(document.createTextNode(String(enfants)));
        }
    }

    // Crée un élément : el("div", { classe: "x", "data-a": "1", onclick: fn }, enfants).
    // Tout passe par textContent / setAttribute : jamais de HTML construit à la main, donc
    // rien de ce qu'un membre a écrit ne peut s'exécuter ici.
    function el(nom, proprietes, enfants) {
        const noeud = document.createElement(nom);
        Object.keys(proprietes || {}).forEach(function (cle) {
            const valeur = proprietes[cle];
            if (valeur === null || valeur === undefined || valeur === false) {
                return;
            }
            if (cle === "classe") {
                noeud.className = valeur;
            } else if (cle === "valeur") {
                noeud.value = valeur;
            } else if (cle.indexOf("on") === 0) {
                noeud.addEventListener(cle.slice(2), valeur);
            } else {
                noeud.setAttribute(cle, valeur === true ? "" : String(valeur));
            }
        });
        ajouter(noeud, enfants);
        return noeud;
    }

    function vider(noeud) {
        while (noeud.firstChild) {
            noeud.removeChild(noeud.firstChild);
        }
    }

    function nombre(valeur) {
        return new Intl.NumberFormat("fr-FR").format(valeur || 0);
    }

    function lireDate(texte) {
        if (!texte) {
            return null;
        }
        // "2026-12-11T10:00:00Z" (journal) ou "2026-12-11 10:00:00" (comptes) : tous deux en UTC.
        const iso = texte.indexOf("T") === -1 ? texte.replace(" ", "T") + "Z" : texte;
        const date = new Date(iso);
        return isNaN(date.getTime()) ? null : date;
    }

    const formatHeure = new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit" });
    const formatJourHeure = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    const formatJour = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" });
    const formatJourLong = new Intl.DateTimeFormat("fr-FR", { weekday: "short", day: "numeric", month: "short" });
    const formatComplet = new Intl.DateTimeFormat("fr-FR", { dateStyle: "full", timeStyle: "medium" });

    // 14:03 pour aujourd'hui, "10 déc., 14:03" pour un autre jour.
    function heureCourte(texte) {
        const date = lireDate(texte);
        if (!date) {
            return "";
        }
        return date.toDateString() === new Date().toDateString() ? formatHeure.format(date) : formatJourHeure.format(date);
    }

    function dateComplete(texte) {
        const date = lireDate(texte);
        return date ? formatComplet.format(date) : "";
    }

    function ilYaSecondes(secondes) {
        if (secondes < 15) {
            return "à l'instant";
        }
        if (secondes < 90) {
            return "il y a " + Math.round(secondes) + " s";
        }
        if (secondes < 3600) {
            return "il y a " + Math.round(secondes / 60) + " min";
        }
        if (secondes < 86400) {
            return "il y a " + Math.round(secondes / 3600) + " h";
        }
        return "il y a " + Math.round(secondes / 86400) + " j";
    }

    function ilYa(texte) {
        const date = lireDate(texte);
        return date ? ilYaSecondes((Date.now() - date.getTime()) / 1000) : "jamais";
    }

    function teinteDepuis(nom) {
        let total = 0;
        for (let i = 0; i < nom.length; i += 1) {
            total = (total * 31 + nom.charCodeAt(i)) % 360;
        }
        return total;
    }

    function avatar(nom, grand) {
        const texte = (nom || "?").trim();
        const pastille = el("span", { classe: "adm-avatar" + (grand ? " adm-avatar-grand" : ""), "aria-hidden": "true" }, texte.charAt(0).toUpperCase());
        pastille.style.setProperty("--teinte", String(teinteDepuis(texte)));
        return pastille;
    }

    document.querySelectorAll("[data-avatar]").forEach(function (pastille) {
        const nom = pastille.getAttribute("data-avatar") || "?";
        pastille.textContent = nom.charAt(0).toUpperCase();
        pastille.style.setProperty("--teinte", String(teinteDepuis(nom)));
    });

    function enregistrerLocal(cle, valeur) {
        try {
            window.localStorage.setItem(cle, valeur);
        } catch (erreur) {
            /* stockage bloqué : tant pis */
        }
    }

    // Une erreur qui veut dire « tu n'es plus connecté en administrateur ».
    function SessionPerdue() {
        this.name = "SessionPerdue";
    }

    async function api(adresse) {
        const reponse = await fetch(adresse, { credentials: "same-origin", headers: { Accept: "application/json" } });
        if (reponse.status === 404 || reponse.status === 401) {
            throw new SessionPerdue();
        }
        if (!reponse.ok) {
            throw new Error("Erreur " + reponse.status);
        }
        return reponse.json();
    }

    function adresseAvec(base, parametres) {
        const morceaux = [];
        Object.keys(parametres).forEach(function (cle) {
            const valeur = parametres[cle];
            if (valeur !== "" && valeur !== null && valeur !== undefined) {
                morceaux.push(encodeURIComponent(cle) + "=" + encodeURIComponent(valeur));
            }
        });
        return morceaux.length ? base + "?" + morceaux.join("&") : base;
    }

    function afficherErreur(erreur, reessayer) {
        vider(contenu);
        contenu.setAttribute("aria-busy", "false");
        if (erreur instanceof SessionPerdue) {
            ajouter(contenu, el("div", { classe: "adm-erreur", role: "alert" }, [
                el("p", null, "Ta session a expiré, ou tes droits d'administrateur ont changé."),
                el("p", { classe: "adm-doux" }, [el("a", { classe: "adm-lien", href: "/connexion?suite=%2Fadmin" }, "Te reconnecter"), " pour revenir ici."])
            ]));
            return;
        }
        ajouter(contenu, el("div", { classe: "adm-erreur", role: "alert" }, [
            el("p", null, "Impossible de charger cette page. Vérifie que le serveur tourne, puis réessaie."),
            reessayer ? el("p", null, el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", onclick: reessayer }, "Réessayer")) : null
        ]));
    }

    // Les petits outils prêtés à admin-moderation.js (chargé juste après ce fichier).
    window.PromptHubAdmin = {
        el: el,
        ajouter: ajouter,
        vider: vider,
        ilYa: ilYa,
        dateComplete: dateComplete,
        avatar: avatar,
        // Pour la vue « Signalements » (admin-signalements.js) : la page, ses états et l'appel de l'API.
        contenu: contenu,
        titrePage: titrePage,
        prete: prete,
        api: api,
        adresseAvec: adresseAvec,
        afficherErreur: afficherErreur,
        nombre: nombre,
        heureCourte: heureCourte
    };

    // ============================================================
    // 1. Vocabulaire
    // ============================================================
    const CATEGORIES = [
        { id: "compte", nom: "Compte" },
        { id: "bibliotheque", nom: "Bibliothèque" },
        { id: "messagerie", nom: "Messagerie" },
        { id: "generateur", nom: "Générateur" },
        { id: "securite", nom: "Sécurité" },
        { id: "admin", nom: "Administration" }
    ];
    const ACTIVITE = ["compte", "bibliotheque", "messagerie", "generateur"];
    const NOMS_PAGES = {
        "/": "l'accueil",
        "/bibliotheque": "la bibliothèque",
        "/bienvenue": "la page de bienvenue",
        "/generateur": "le générateur",
        "/messagerie": "la messagerie",
        "/notifications": "les notifications",
        "/mon-profil": "son profil",
        "/connexion": "la connexion",
        "/admin": "la tour de contrôle"
    };
    const ROLES = { proprietaire: "Propriétaire", admin: "Administrateur", membre: "Membre" };
    // Les actions dont le détail est un titre ou un extrait écrit par un membre : entre guillemets.
    const DETAIL_CITE = ["prompt_publie", "prompt_modifie", "prompt_supprime", "prompt_modifie_admin", "prompt_supprime_admin", "commentaire_publie", "commentaire_supprime", "commentaire_supprime_admin", "groupe_cree", "groupe_renomme"];

    function nomPage(chemin) {
        if (!chemin) {
            return "";
        }
        return NOMS_PAGES[chemin] || (chemin.indexOf("/espace") === 0 ? "l'espace personnel" : chemin.indexOf("/mon-profil") === 0 ? "son profil" : chemin);
    }

    function point(categorie) {
        return el("span", { classe: "adm-point", "data-categorie": categorie, "aria-hidden": "true" });
    }

    function badgeRole(role) {
        return el("span", { classe: "adm-badge", "data-ton": role }, ROLES[role] || role);
    }

    function allerMembre(identifiant) {
        window.location.hash = "#/membres/" + identifiant;
    }

    // Une ligne du journal ou du direct.
    function ligneEvenement(evenement, options) {
        const sansMembre = Boolean(options && options.sansMembre);
        const phraseSeule = evenement.libelle.charAt(0) !== evenement.libelle.charAt(0).toLowerCase();
        const texte = [];

        if (!sansMembre) {
            texte.push(point(evenement.categorie));
        }
        if (!sansMembre && evenement.nom && !phraseSeule) {
            texte.push(evenement.utilisateur_id
                ? el("button", { classe: "adm-evt-membre", type: "button", onclick: function () { allerMembre(evenement.utilisateur_id); } }, evenement.nom)
                : el("strong", null, evenement.nom));
        }
        texte.push(el("span", null, sansMembre && !phraseSeule ? evenement.libelle.charAt(0).toUpperCase() + evenement.libelle.slice(1) : evenement.libelle));
        if (evenement.detail) {
            const cite = DETAIL_CITE.indexOf(evenement.action) !== -1;
            texte.push(el("span", { classe: "adm-evt-detail" }, cite ? "« " + evenement.detail + " »" : evenement.detail));
        }
        if (!sansMembre && evenement.nom && phraseSeule) {
            texte.push(el("span", { classe: "adm-evt-detail" }, "(" + evenement.nom + ")"));
        }

        return el("li", { classe: "adm-evt", "data-gravite": evenement.gravite, "data-categorie": evenement.categorie, "data-id": evenement.id }, [
            el("span", { classe: "adm-evt-heure", title: dateComplete(evenement.le) }, heureCourte(evenement.le)),
            el("span", { classe: "adm-evt-texte" }, texte),
            el("span", { classe: "adm-evt-ip adm-mono", title: "Adresse IP (effacée après 90 jours)" }, evenement.ip || "")
        ]);
    }

    // ============================================================
    // 2. Graphiques (SVG)
    // ============================================================
    const SVG = "http://www.w3.org/2000/svg";

    function svg(nom, attributs, enfants) {
        const noeud = document.createElementNS(SVG, nom);
        Object.keys(attributs || {}).forEach(function (cle) {
            noeud.setAttribute(cle, String(attributs[cle]));
        });
        ajouter(noeud, enfants);
        return noeud;
    }

    // Arrondit un maximum vers le haut sur 1, 2, 5, 10... (une échelle lisible).
    function maximumLisible(valeur) {
        if (valeur <= 1) {
            return 1;
        }
        const puissance = Math.pow(10, Math.floor(Math.log10(valeur)));
        const reste = valeur / puissance;
        const palier = reste <= 1 ? 1 : reste <= 2 ? 2 : reste <= 5 ? 5 : 10;
        return palier * puissance;
    }

    function montrerBulle(evenement, titre, valeur) {
        vider(bulle);
        ajouter(bulle, [el("strong", null, titre), valeur]);
        bulle.hidden = false;
        const largeur = bulle.offsetWidth;
        const hauteur = bulle.offsetHeight;
        let x = evenement.clientX + 14;
        let y = evenement.clientY - hauteur - 10;
        if (x + largeur > window.innerWidth - 8) {
            x = evenement.clientX - largeur - 14;
        }
        if (y < 8) {
            y = evenement.clientY + 16;
        }
        bulle.style.left = Math.max(8, x) + "px";
        bulle.style.top = y + "px";
    }

    function cacherBulle() {
        bulle.hidden = true;
    }

    const HAUTEUR = 190;
    const MARGES = { haut: 10, droite: 6, bas: 24, gauche: 34 };

    // Le fond commun : trois traits horizontaux (0, la moitié, le maximum) et leurs valeurs.
    function fondDuGraphique(largeur, maximum) {
        const groupe = svg("g");
        const hautUtile = HAUTEUR - MARGES.haut - MARGES.bas;
        [0, 0.5, 1].forEach(function (part) {
            const y = HAUTEUR - MARGES.bas - hautUtile * part;
            groupe.appendChild(svg("line", { class: "adm-grille-trait", x1: MARGES.gauche, x2: largeur - MARGES.droite, y1: y, y2: y }));
            const etiquette = svg("text", { x: MARGES.gauche - 6, y: y + 4, "text-anchor": "end" });
            etiquette.textContent = nombre(Math.round(maximum * part * 10) / 10);
            groupe.appendChild(etiquette);
        });
        return groupe;
    }

    function etiquetteAxe(groupe, x, texte, ancre) {
        const noeud = svg("text", { x: x, y: HAUTEUR - 6, "text-anchor": ancre || "middle" });
        noeud.textContent = texte;
        groupe.appendChild(noeud);
    }

    function messageVide(conteneur, texte) {
        ajouter(conteneur, el("p", { classe: "adm-vide" }, texte));
    }

    // Le texte sous la position i de l'axe. Soit la page donne sa propre règle (donnees.axe),
    // soit on prend une étiquette tous les N points en partant de la fin, avec N calculé pour
    // que deux étiquettes ne se touchent jamais (utile sur téléphone).
    function texteDeLAxe(donnees, i, n, pasEnPixels) {
        if (donnees.axe) {
            return donnees.axe(i);
        }
        const saut = Math.max(1, Math.ceil(78 / pasEnPixels));
        return (n - 1 - i) % saut === 0 ? donnees.etiquettes[i] : "";
    }

    // Barres verticales : un jour, une heure... { valeurs, titres (pour la bulle), axe (i) -> texte ou "" }
    function dessinerBarres(conteneur, donnees) {
        vider(conteneur);
        const valeurs = donnees.valeurs;
        const total = valeurs.reduce(function (somme, valeur) {
            return somme + valeur;
        }, 0);
        if (total === 0) {
            messageVide(conteneur, donnees.vide || "Rien à afficher sur cette période.");
            return;
        }
        const largeur = Math.max(conteneur.clientWidth, 260);
        const maximum = maximumLisible(Math.max.apply(null, valeurs));
        const hautUtile = HAUTEUR - MARGES.haut - MARGES.bas;
        const pas = (largeur - MARGES.gauche - MARGES.droite) / valeurs.length;
        const ecart = Math.min(3, pas * 0.25);
        const dessin = svg("svg", { viewBox: "0 0 " + largeur + " " + HAUTEUR, role: "img", "aria-label": donnees.description });
        dessin.appendChild(fondDuGraphique(largeur, maximum));

        valeurs.forEach(function (valeur, i) {
            const x = MARGES.gauche + i * pas + ecart / 2;
            const l = Math.max(pas - ecart, 1);
            const h = valeur === 0 ? 0 : Math.max(2, (valeur / maximum) * hautUtile);
            const y = HAUTEUR - MARGES.bas - h;
            const r = Math.min(4, l / 2, h);
            // Un rectangle dont seuls les deux coins du haut sont arrondis (le bas s'appuie sur l'axe).
            const forme = h === 0 ? null : svg("path", {
                class: "adm-barre-serie",
                d: "M" + x + "," + (y + h) + " V" + (y + r) + " Q" + x + "," + y + " " + (x + r) + "," + y + " H" + (x + l - r) + " Q" + (x + l) + "," + y + " " + (x + l) + "," + (y + r) + " V" + (y + h) + " Z"
            });
            if (forme) {
                dessin.appendChild(forme);
            }
            const zone = svg("rect", { class: "adm-zone-survol", x: MARGES.gauche + i * pas, y: MARGES.haut, width: pas, height: hautUtile + MARGES.bas });
            zone.addEventListener("pointermove", function (evenement) {
                if (forme) {
                    forme.classList.add("adm-barre-survolee");
                }
                montrerBulle(evenement, donnees.titres[i], nombre(valeur) + (donnees.unite ? " " + donnees.unite : ""));
            });
            zone.addEventListener("pointerleave", function () {
                if (forme) {
                    forme.classList.remove("adm-barre-survolee");
                }
                cacherBulle();
            });
            dessin.appendChild(zone);
            const texteAxe = texteDeLAxe(donnees, i, valeurs.length, pas);
            if (texteAxe) {
                etiquetteAxe(dessin, i === valeurs.length - 1 && !donnees.axe ? largeur - MARGES.droite : x + l / 2, texteAxe, i === valeurs.length - 1 && !donnees.axe ? "end" : "middle");
            }
        });
        conteneur.appendChild(dessin);
    }

    // Une courbe (avec son aire) : { valeurs, titres, axe (i), unite }
    function dessinerCourbe(conteneur, donnees) {
        vider(conteneur);
        const valeurs = donnees.valeurs;
        const total = valeurs.reduce(function (somme, valeur) {
            return somme + valeur;
        }, 0);
        if (total === 0) {
            messageVide(conteneur, donnees.vide || "Rien à afficher sur cette période.");
            return;
        }
        const largeur = Math.max(conteneur.clientWidth, 260);
        const maximum = maximumLisible(Math.max.apply(null, valeurs));
        const hautUtile = HAUTEUR - MARGES.haut - MARGES.bas;
        const zoneLargeur = largeur - MARGES.gauche - MARGES.droite;
        const n = valeurs.length;
        const x = function (i) {
            return n === 1 ? MARGES.gauche + zoneLargeur / 2 : MARGES.gauche + (zoneLargeur * i) / (n - 1);
        };
        const y = function (valeur) {
            return HAUTEUR - MARGES.bas - (valeur / maximum) * hautUtile;
        };
        const dessin = svg("svg", { viewBox: "0 0 " + largeur + " " + HAUTEUR, role: "img", "aria-label": donnees.description });
        dessin.appendChild(fondDuGraphique(largeur, maximum));

        const trace = valeurs.map(function (valeur, i) {
            return (i === 0 ? "M" : "L") + x(i).toFixed(1) + "," + y(valeur).toFixed(1);
        }).join(" ");
        dessin.appendChild(svg("path", { class: "adm-aire-serie", d: trace + " L" + x(n - 1).toFixed(1) + "," + (HAUTEUR - MARGES.bas) + " L" + x(0).toFixed(1) + "," + (HAUTEUR - MARGES.bas) + " Z" }));
        dessin.appendChild(svg("path", { class: "adm-ligne-serie", d: trace }));

        for (let i = 0; i < n; i += 1) {
            const texteAxe = texteDeLAxe(donnees, i, n, n === 1 ? zoneLargeur : zoneLargeur / (n - 1));
            if (texteAxe) {
                etiquetteAxe(dessin, x(i), texteAxe, i === 0 ? "start" : i === n - 1 ? "end" : "middle");
            }
        }

        // Le repère qui suit le pointeur.
        const repere = svg("line", { class: "adm-repere", y1: MARGES.haut, y2: HAUTEUR - MARGES.bas, visibility: "hidden" });
        const marque = svg("circle", { class: "adm-marque-point", r: 4.5, visibility: "hidden" });
        dessin.appendChild(repere);
        dessin.appendChild(marque);
        const zone = svg("rect", { class: "adm-zone-survol", x: MARGES.gauche, y: MARGES.haut, width: zoneLargeur, height: hautUtile + MARGES.bas });
        zone.addEventListener("pointermove", function (evenement) {
            const boite = dessin.getBoundingClientRect();
            const echelle = largeur / boite.width;
            const px = (evenement.clientX - boite.left) * echelle;
            const i = Math.max(0, Math.min(n - 1, n === 1 ? 0 : Math.round(((px - MARGES.gauche) / zoneLargeur) * (n - 1))));
            repere.setAttribute("x1", x(i));
            repere.setAttribute("x2", x(i));
            marque.setAttribute("cx", x(i));
            marque.setAttribute("cy", y(valeurs[i]));
            repere.setAttribute("visibility", "visible");
            marque.setAttribute("visibility", "visible");
            montrerBulle(evenement, donnees.titres[i], nombre(valeurs[i]) + (donnees.unite ? " " + donnees.unite : ""));
        });
        zone.addEventListener("pointerleave", function () {
            repere.setAttribute("visibility", "hidden");
            marque.setAttribute("visibility", "hidden");
            cacherBulle();
        });
        dessin.appendChild(zone);
        conteneur.appendChild(dessin);
    }

    // Un panneau avec son titre, son graphique et un bouton « Tableau » : les mêmes chiffres
    // en liste, pour ceux qui ne lisent pas les graphiques à l'oeil.
    function panneauGraphique(titre, aide, dessiner, tableau) {
        const zone = el("div", { classe: "adm-graph" });
        const bascule = el("button", { classe: "adm-lien", type: "button", "aria-pressed": "false" }, "Tableau");
        let enTableau = false;
        let observateur = null;

        function afficher() {
            if (enTableau) {
                vider(zone);
                const donnees = tableau();
                ajouter(zone, el("div", { classe: "adm-tableau-conteneur" }, el("table", { classe: "adm-tableau-donnees" }, [
                    el("thead", null, el("tr", null, donnees.entetes.map(function (entete) {
                        return el("th", { scope: "col" }, entete);
                    }))),
                    el("tbody", null, donnees.lignes.map(function (ligne) {
                        return el("tr", null, ligne.map(function (cellule) {
                            return el("td", null, cellule);
                        }));
                    }))
                ])));
            } else {
                dessiner(zone);
            }
        }

        bascule.addEventListener("click", function () {
            enTableau = !enTableau;
            bascule.textContent = enTableau ? "Graphique" : "Tableau";
            bascule.setAttribute("aria-pressed", String(enTableau));
            afficher();
        });

        const panneau = el("section", { classe: "adm-panneau" }, [
            el("div", { classe: "adm-panneau-tete" }, [
                el("div", null, [el("h2", { classe: "adm-panneau-titre" }, titre), aide ? el("p", { classe: "adm-panneau-aide" }, aide) : null]),
                bascule
            ]),
            zone
        ]);

        // On dessine une fois l'élément dans la page (pour connaître sa largeur), puis à chaque
        // changement de largeur.
        window.requestAnimationFrame(function () {
            afficher();
            if (window.ResizeObserver) {
                let derniere = zone.clientWidth;
                observateur = new ResizeObserver(function () {
                    if (!enTableau && Math.abs(zone.clientWidth - derniere) > 4) {
                        derniere = zone.clientWidth;
                        dessiner(zone);
                    }
                });
                observateur.observe(zone);
            }
        });
        panneau.detruire = function () {
            if (observateur) {
                observateur.disconnect();
            }
        };
        return panneau;
    }

    // Des barres horizontales en HTML (les noms sont plus lisibles que sous des barres verticales).
    function barresHorizontales(lignes) {
        const maximum = Math.max.apply(null, lignes.map(function (ligne) {
            return ligne.valeur;
        }).concat([1]));
        return el("ul", { classe: "adm-barres-h" }, lignes.map(function (ligne) {
            const remplie = el("span", { classe: "adm-barres-h-remplie" });
            remplie.style.width = (ligne.valeur / maximum) * 100 + "%";
            return el("li", null, [
                el("span", { classe: "adm-barres-h-nom" }, ligne.nom),
                el("span", { classe: "adm-barres-h-valeur" }, nombre(ligne.valeur)),
                el("span", { classe: "adm-barres-h-piste" }, remplie)
            ]);
        }));
    }

    // ============================================================
    // 3. Le direct
    // ============================================================
    const direct = { ws: null, etat: "connexion", dernierId: 0, ecouteurs: [], essais: 0, minuterieRepli: null, minuterieRetour: null };

    function changerEtatDirect(etat) {
        direct.etat = etat;
        indicateurDirect.setAttribute("data-etat", etat);
        texteDirect.textContent = {
            connexion: "Connexion…",
            direct: "En direct",
            attente: "Reconnexion…",
            repli: "Mise à jour toutes les 15 s"
        }[etat];
    }

    function recevoir(evenement) {
        if (evenement.id <= direct.dernierId) {
            return;
        }
        direct.dernierId = evenement.id;
        direct.ecouteurs.slice().forEach(function (fonction) {
            fonction(evenement);
        });
    }

    function ecouterDirect(fonction) {
        direct.ecouteurs.push(fonction);
        return function () {
            direct.ecouteurs = direct.ecouteurs.filter(function (autre) {
                return autre !== fonction;
            });
        };
    }

    // Rattrape ce qui est arrivé pendant une coupure (ou, en repli, tout ce qui est nouveau).
    async function rattraper() {
        if (!direct.dernierId) {
            return;
        }
        try {
            const reponse = await api("/api/admin/journal?limite=100&apres=" + direct.dernierId);
            reponse.evenements.slice().reverse().forEach(recevoir);
        } catch (erreur) {
            /* le prochain essai réessaiera */
        }
    }

    function demarrerRepli() {
        if (direct.minuterieRepli) {
            return;
        }
        direct.minuterieRepli = window.setInterval(rattraper, 15000);
    }

    function arreterRepli() {
        window.clearInterval(direct.minuterieRepli);
        direct.minuterieRepli = null;
    }

    function connecterDirect() {
        if (!("WebSocket" in window)) {
            changerEtatDirect("repli");
            demarrerRepli();
            return;
        }
        const protocole = window.location.protocol === "https:" ? "wss:" : "ws:";
        let ws;
        try {
            ws = new WebSocket(protocole + "//" + window.location.host + "/ws/admin");
        } catch (erreur) {
            changerEtatDirect("repli");
            demarrerRepli();
            return;
        }
        direct.ws = ws;

        ws.addEventListener("message", function (message) {
            let donnees = null;
            try {
                donnees = JSON.parse(message.data);
            } catch (erreur) {
                return;
            }
            if (donnees.type === "pret") {
                direct.essais = 0;
                changerEtatDirect("direct");
                arreterRepli();
                rattraper();
            } else if (donnees.type === "evenement" && donnees.evenement) {
                recevoir(donnees.evenement);
            }
        });

        ws.addEventListener("close", function () {
            direct.ws = null;
            changerEtatDirect(direct.essais >= 2 ? "repli" : "attente");
            if (direct.essais >= 2) {
                demarrerRepli();
            }
            direct.essais += 1;
            const delai = Math.min(30000, 1000 * Math.pow(2, Math.min(direct.essais, 5)));
            window.clearTimeout(direct.minuterieRetour);
            direct.minuterieRetour = window.setTimeout(connecterDirect, delai);
        });
    }

    // ============================================================
    // 4. Les vues
    // ============================================================
    let vueActive = null; // { demonter: fonction }

    function demonterVue() {
        if (vueActive && vueActive.demonter) {
            vueActive.demonter();
        }
        vueActive = null;
        cacherBulle();
    }

    function chargement() {
        vider(contenu);
        contenu.setAttribute("aria-busy", "true");
        ajouter(contenu, el("p", { classe: "adm-vide" }, "Chargement…"));
    }

    function prete() {
        contenu.setAttribute("aria-busy", "false");
    }

    // ---------- 4.1 Le tableau de bord ----------
    let periodeChoisie = 30;

    function delta(actuel, precedent) {
        if (precedent === 0) {
            return actuel > 0 ? el("span", { classe: "adm-delta", "data-sens": "hausse" }, "nouveau") : el("span", { classe: "adm-doux" }, "stable");
        }
        const pourcent = Math.round(((actuel - precedent) / precedent) * 100);
        if (pourcent === 0) {
            return el("span", { classe: "adm-doux" }, "stable");
        }
        return el("span", { classe: "adm-delta", "data-sens": pourcent > 0 ? "hausse" : "baisse" }, (pourcent > 0 ? "▲ +" : "▼ ") + pourcent + " %");
    }

    function chiffre(etiquette, valeur, note) {
        return el("div", { classe: "adm-chiffre" }, [
            el("span", { classe: "adm-chiffre-etiquette" }, etiquette),
            el("span", { classe: "adm-chiffre-valeur" }, valeur),
            el("span", { classe: "adm-chiffre-note" }, note)
        ]);
    }

    function etiquetteJour(texte) {
        const date = lireDate(texte + "T12:00:00Z");
        return date ? formatJour.format(date) : texte;
    }

    function titreJour(texte) {
        const date = lireDate(texte + "T12:00:00Z");
        return date ? formatJourLong.format(date) : texte;
    }

    // Le pouls : un tableau de 60 minutes qui avance tout seul.
    function creerPouls(resume) {
        const minutes = resume.pouls.slice();
        let debut = lireDate(resume.debut_pouls).getTime();
        const conteneur = el("div", { classe: "adm-pouls-bandes", role: "img" });
        const chiffreEl = el("div", { classe: "adm-pouls-chiffre" });
        const legendeEl = el("p", { classe: "adm-pouls-legende" }, "événements de membres sur la dernière heure");
        const derniers = el("ul", { classe: "adm-pouls-derniers" });

        function avancer() {
            const position = Math.floor((Date.now() - debut) / 60000);
            if (position > 59) {
                const decalage = Math.min(position - 59, 60);
                for (let i = 0; i < decalage; i += 1) {
                    minutes.shift();
                    minutes.push(0);
                }
                debut += decalage * 60000;
            }
        }

        function dessiner(nouveau) {
            avancer();
            const total = minutes.reduce(function (somme, valeur) {
                return somme + valeur;
            }, 0);
            const maximum = Math.max.apply(null, minutes.concat([3]));
            chiffreEl.textContent = nombre(total);
            conteneur.setAttribute("aria-label", total + " événements sur la dernière heure");
            vider(conteneur);
            minutes.forEach(function (valeur, i) {
                const bande = el("span", { classe: "adm-pouls-bande", "data-zero": valeur === 0 ? "oui" : null, "data-nouveau": nouveau && i === 59 ? "" : null });
                bande.style.height = valeur === 0 ? "2px" : Math.max(8, (valeur / maximum) * 100) + "%";
                bande.addEventListener("pointermove", function (evenement) {
                    montrerBulle(evenement, i === 59 ? "Cette minute" : "Il y a " + (59 - i) + " min", valeur + " événement" + (valeur > 1 ? "s" : ""));
                });
                bande.addEventListener("pointerleave", cacherBulle);
                conteneur.appendChild(bande);
            });
        }

        function ajouterEvenement(evenement) {
            if (ACTIVITE.indexOf(evenement.categorie) === -1) {
                return;
            }
            avancer();
            const position = Math.floor((Date.now() - debut) / 60000);
            if (position >= 0 && position < 60) {
                minutes[position] += 1;
            }
            dessiner(true);
        }

        dessiner(false);
        const minuterie = window.setInterval(function () {
            dessiner(false);
        }, 30000);

        const panneau = el("section", { classe: "adm-panneau adm-pouls" }, [
            el("div", null, [chiffreEl, legendeEl]),
            el("div", null, [
                conteneur,
                el("div", { classe: "adm-pouls-axe" }, [el("span", null, "il y a 60 min"), el("span", null, "maintenant")])
            ]),
            derniers
        ]);
        return {
            element: panneau,
            derniers: derniers,
            ajouterEvenement: ajouterEvenement,
            arreter: function () {
                window.clearInterval(minuterie);
            }
        };
    }

    function vueTableau() {
        let minuterie = null;
        let minuterieDerniers = null;
        let pouls = null;
        let desabonner = null;
        let panneaux = [];
        let actif = true;
        const entete = el("div", { classe: "adm-entete-vue" });
        const zone = el("div", { classe: "adm-contenu", style: "padding:0;max-width:none" });
        const actualise = el("span", { classe: "adm-doux" });

        function segment() {
            return el("div", { classe: "adm-segment", role: "group", "aria-label": "Période" }, [7, 30, 90].map(function (jours) {
                return el("button", {
                    type: "button",
                    "aria-pressed": String(jours === periodeChoisie),
                    onclick: function () {
                        periodeChoisie = jours;
                        charger(true);
                    }
                }, jours + " jours");
            }));
        }

        function reconstruire(resume) {
            panneaux.forEach(function (panneau) {
                panneau.detruire();
            });
            panneaux = [];
            if (pouls) {
                pouls.arreter();
            }
            vider(entete);
            ajouter(entete, [segment(), actualise]);
            actualise.textContent = "Mis à jour à " + formatHeure.format(new Date());

            const cartes = resume.cartes;
            const p = resume.periode;
            const s = resume.series;
            const ssecu = resume.securite;
            const systeme = resume.systeme;
            vider(zone);

            pouls = creerPouls(resume);
            ajouter(zone, pouls.element);

            ajouter(zone, el("div", { classe: "adm-chiffres" }, [
                chiffre("Membres", nombre(cartes.membres.total), nombre(cartes.membres.verifies) + " avec e-mail confirmé · " + nombre(cartes.membres.admins) + " admin" + (cartes.membres.admins > 1 ? "s" : "")),
                chiffre("En ligne maintenant", nombre(cartes.en_ligne), "actifs ces 5 dernières minutes"),
                chiffre("Inscriptions · " + p + " j", nombre(cartes.membres.periode), [delta(cartes.membres.periode, cartes.membres.precedente), " vs " + p + " j avant"]),
                chiffre("Visiteurs aujourd'hui", nombre(cartes.visiteurs_aujourdhui), nombre(cartes.pages_aujourdhui) + " pages vues"),
                chiffre("Prompts", nombre(cartes.prompts.total), "+" + nombre(cartes.prompts.periode) + " sur " + p + " j"),
                chiffre("Messages · " + p + " j", nombre(cartes.messages.periode), [delta(cartes.messages.periode, cartes.messages.precedente), " · " + nombre(cartes.conversations.privees) + " privées, " + nombre(cartes.conversations.groupes) + " groupes"]),
                chiffre("Commentaires · " + p + " j", nombre(cartes.commentaires.periode), [delta(cartes.commentaires.periode, cartes.commentaires.precedente), " vs " + p + " j avant"]),
                chiffre("Générateur · " + p + " j", nombre(cartes.generateur.periode), [delta(cartes.generateur.periode, cartes.generateur.precedente), " vs " + p + " j avant"])
            ]));

            const etiquettesJours = s.jours.map(etiquetteJour);
            const titresJours = s.jours.map(titreJour);
            const tableauJours = function (entetes, colonnes) {
                return function () {
                    return { entetes: ["Jour"].concat(entetes), lignes: s.jours.map(function (jour, i) {
                        return [titreJour(jour)].concat(colonnes.map(function (colonne) {
                            return nombre(colonne[i]);
                        }));
                    }) };
                };
            };
            const somme = function (valeurs) {
                return valeurs.reduce(function (total, valeur) {
                    return total + valeur;
                }, 0);
            };

            // Les heures, ramenées à l'heure du navigateur.
            const decalageHeures = Math.round(-new Date().getTimezoneOffset() / 60);
            const heuresLocales = [];
            for (let h = 0; h < 24; h += 1) {
                heuresLocales[(h + decalageHeures + 24) % 24] = resume.heures_utc[h];
            }
            const titresHeures = heuresLocales.map(function (valeur, h) {
                return h + " h – " + (h + 1) + " h";
            });

            const graphiques = [
                panneauGraphique("Inscriptions", "Nouveaux comptes par jour",
                    function (conteneur) {
                        dessinerBarres(conteneur, { valeurs: s.inscriptions, titres: titresJours, etiquettes: etiquettesJours, unite: "inscription(s)", description: "Inscriptions par jour : " + somme(s.inscriptions) + " sur la période", vide: "Aucune inscription sur cette période." });
                    }, tableauJours(["Inscriptions"], [s.inscriptions])),
                panneauGraphique("Activité des membres", "Actions par jour (connexions, prompts, messages, générateur...)",
                    function (conteneur) {
                        dessinerCourbe(conteneur, { valeurs: s.activite, titres: titresJours, etiquettes: etiquettesJours, unite: "action(s)", description: "Activité des membres : " + somme(s.activite) + " actions sur la période", vide: "Aucune activité sur cette période." });
                    }, tableauJours(["Actions"], [s.activite])),
                panneauGraphique("Visiteurs uniques", "Personnes différentes qui ont ouvert une page, par jour",
                    function (conteneur) {
                        dessinerCourbe(conteneur, { valeurs: s.visiteurs, titres: titresJours, etiquettes: etiquettesJours, unite: "visiteur(s)", description: "Visiteurs uniques par jour", vide: "Les visites sont comptées à partir de maintenant : reviens demain." });
                    }, tableauJours(["Visiteurs", "Pages vues", "Idées demandées"], [s.visiteurs, s.pages, s.idees])),
                panneauGraphique("Membres actifs", "Membres connectés qui sont venus, par jour",
                    function (conteneur) {
                        dessinerBarres(conteneur, { valeurs: s.membres_actifs, titres: titresJours, etiquettes: etiquettesJours, unite: "membre(s)", description: "Membres actifs par jour", vide: "Les membres actifs sont comptés à partir de maintenant." });
                    }, tableauJours(["Membres actifs"], [s.membres_actifs])),
                panneauGraphique("Heures de pointe", "Quand les membres agissent (heure de ton navigateur)",
                    function (conteneur) {
                        dessinerBarres(conteneur, { valeurs: heuresLocales, titres: titresHeures, axe: function (h) { return h % 6 === 0 ? h + " h" : ""; }, unite: "action(s)", description: "Actions par heure de la journée", vide: "Pas encore assez d'activité." });
                    }, function () {
                        return { entetes: ["Heure", "Actions"], lignes: heuresLocales.map(function (valeur, h) {
                            return [titresHeures[h], nombre(valeur)];
                        }) };
                    })
            ];
            panneaux = graphiques;

            ajouter(zone, el("div", { classe: "adm-grille" }, [graphiques[0], graphiques[1]]));
            ajouter(zone, el("div", { classe: "adm-grille" }, [graphiques[2], graphiques[3]]));

            const parCategorie = el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, el("div", null, [el("h2", { classe: "adm-panneau-titre" }, "Prompts par catégorie"), el("p", { classe: "adm-panneau-aide" }, nombre(cartes.prompts.total) + " au total")])),
                resume.categories.length ? barresHorizontales(resume.categories.map(function (ligne) {
                    return { nom: ligne.categorie, valeur: ligne.nombre };
                })) : el("p", { classe: "adm-vide" }, "Aucun prompt pour l'instant.")
            ]);
            ajouter(zone, el("div", { classe: "adm-grille" }, [graphiques[4], parCategorie]));

            const topPrompts = el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, el("h2", { classe: "adm-panneau-titre" }, "Prompts les plus appréciés")),
                resume.top_prompts.length ? el("ol", { classe: "adm-classement" }, resume.top_prompts.map(function (prompt) {
                    return el("li", null, [
                        el("span", { classe: "adm-classement-texte" }, [el("strong", { title: prompt.titre }, prompt.titre), el("span", null, (prompt.auteur || "PromptHub") + " · " + prompt.categorie + (prompt.note ? " · " + prompt.note + " ★" : "") + " · " + prompt.commentaires + " commentaire" + (prompt.commentaires > 1 ? "s" : ""))]),
                        el("span", { classe: "adm-classement-valeur", title: "Favoris" }, nombre(prompt.favoris) + " ♥")
                    ]);
                })) : el("p", { classe: "adm-vide" }, "Aucun prompt pour l'instant.")
            ]);
            const topMembres = el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, el("div", null, [el("h2", { classe: "adm-panneau-titre" }, "Membres les plus actifs"), el("p", { classe: "adm-panneau-aide" }, "Sur " + p + " jours, sans compter les connexions")])),
                resume.top_membres.length ? el("ol", { classe: "adm-classement" }, resume.top_membres.map(function (membre) {
                    return el("li", null, [
                        avatar(membre.nom),
                        el("span", { classe: "adm-classement-texte" }, el("button", { classe: "adm-evt-membre", type: "button", onclick: function () { allerMembre(membre.id); } }, membre.nom)),
                        el("span", { classe: "adm-classement-valeur" }, nombre(membre.evenements) + " actions")
                    ]);
                })) : el("p", { classe: "adm-vide" }, "Personne n'a encore agi sur cette période.")
            ]);
            ajouter(zone, el("div", { classe: "adm-grille" }, [topPrompts, topMembres]));

            const celluleSecu = function (valeur, etiquette, parametres) {
                return el("button", {
                    classe: "adm-secu-cellule",
                    type: "button",
                    "data-ton": valeur > 0 ? "attention" : null,
                    onclick: function () {
                        window.location.hash = "#/journal?" + parametres;
                    }
                }, [el("span", { classe: "adm-secu-valeur" }, nombre(valeur)), el("span", { classe: "adm-doux" }, etiquette)]);
            };
            const secu = el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, el("div", null, [el("h2", { classe: "adm-panneau-titre" }, "Sécurité"), el("p", { classe: "adm-panneau-aide" }, "Touche un chiffre pour voir le détail")])),
                el("div", { classe: "adm-secu" }, [
                    celluleSecu(ssecu.echecs_24h, "connexions échouées (24 h)", "action=connexion_echec"),
                    celluleSecu(ssecu.limites_24h, "limites atteintes (24 h)", "action=limite_atteinte"),
                    celluleSecu(ssecu.acces_refuses_7j, "accès refusés à cette page (7 j)", "action=admin_acces_refuse"),
                    el("div", { classe: "adm-secu-cellule" }, [el("span", { classe: "adm-secu-valeur" }, nombre(ssecu.non_verifies)), el("span", { classe: "adm-doux" }, "comptes jamais confirmés (+ 1 j)")])
                ])
            ]);

            const duree = function (secondes) {
                if (secondes < 3600) {
                    return Math.max(1, Math.round(secondes / 60)) + " min";
                }
                if (secondes < 86400) {
                    return Math.round(secondes / 3600) + " h";
                }
                return Math.round(secondes / 86400) + " j";
            };
            const octets = function (taille) {
                return taille < 1048576 ? Math.round(taille / 1024) + " Ko" : (taille / 1048576).toFixed(1).replace(".", ",") + " Mo";
            };
            const etat = function (ok, textes) {
                return el("span", { classe: "adm-badge", "data-ton": ok === null ? null : ok ? "succes" : "attention" }, ok === null ? textes[2] : ok ? textes[0] : textes[1]);
            };
            const lignesSysteme = [
                ["Serveur démarré depuis", duree(systeme.demarre_il_y_a)],
                ["Base de données", octets(systeme.taille_base)],
                ["Lignes du journal", nombre(systeme.lignes_journal)],
                ["Serveur Java d'idées", etat(systeme.serveur_idees, ["en ligne", "arrêté (facultatif)", "non configuré"])],
                ["Messagerie en direct", nombre(systeme.flux_messagerie) + " onglet(s)"],
                ["Mode débogage", etat(!systeme.mode_debug, ["désactivé", "actif : à couper avant la mise en ligne"])],
                ["Versions", "Python " + systeme.python + " · Flask " + systeme.flask + " · SQLite " + systeme.sqlite]
            ];
            const dl = el("dl", { classe: "adm-liste-kv" });
            lignesSysteme.forEach(function (ligne) {
                ajouter(dl, [el("dt", null, ligne[0]), el("dd", null, ligne[1])]);
            });
            const sys = el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, el("h2", { classe: "adm-panneau-titre" }, "Système")),
                dl
            ]);
            ajouter(zone, el("div", { classe: "adm-grille" }, [secu, sys]));

            // Les derniers événements défilent à droite du pouls.
            chargerDerniers();
        }

        async function chargerDerniers() {
            try {
                const reponse = await api("/api/admin/journal?limite=5");
                if (!actif || !pouls) {
                    return;
                }
                vider(pouls.derniers);
                reponse.evenements.forEach(function (evenement) {
                    ajouter(pouls.derniers, enResume(evenement));
                });
            } catch (erreur) {
                /* le pouls reste utile sans sa liste */
            }
        }

        function enResume(evenement) {
            const quoi = evenement.nom && evenement.libelle.charAt(0) === evenement.libelle.charAt(0).toLowerCase() ? evenement.nom + " " + evenement.libelle : evenement.libelle;
            return el("li", { title: dateComplete(evenement.le) }, [point(evenement.categorie), el("span", null, quoi)]);
        }

        async function charger(afficherChargement) {
            if (afficherChargement) {
                chargement();
                vider(contenu);
                ajouter(contenu, [entete, zone]);
                ajouter(zone, el("p", { classe: "adm-vide" }, "Chargement…"));
            }
            try {
                const resume = await api("/api/admin/resume?jours=" + periodeChoisie);
                if (!actif) {
                    return;
                }
                if (!entete.parentNode) {
                    vider(contenu);
                    ajouter(contenu, [entete, zone]);
                }
                const defilement = window.scrollY;
                reconstruire(resume);
                prete();
                if (!afficherChargement) {
                    window.scrollTo(0, defilement);
                }
            } catch (erreur) {
                if (actif) {
                    afficherErreur(erreur, function () {
                        charger(true);
                    });
                }
            }
        }

        charger(true);
        minuterie = window.setInterval(function () {
            if (document.visibilityState === "visible") {
                charger(false);
            }
        }, 60000);
        desabonner = ecouterDirect(function (evenement) {
            if (pouls) {
                pouls.ajouterEvenement(evenement);
                // La liste des derniers événements se rafraîchit au plus une fois par seconde.
                window.clearTimeout(minuterieDerniers);
                minuterieDerniers = window.setTimeout(chargerDerniers, 1000);
            }
        });

        return {
            demonter: function () {
                actif = false;
                window.clearInterval(minuterie);
                window.clearTimeout(minuterieDerniers);
                if (desabonner) {
                    desabonner();
                }
                if (pouls) {
                    pouls.arreter();
                }
                panneaux.forEach(function (panneau) {
                    panneau.detruire();
                });
            }
        };
    }

    // ---------- 4.2 En direct ----------
    function vueDirect() {
        const masquees = {};
        let enPause = false;
        let enAttente = [];
        let actif = true;
        let minuterie = null;
        const flux = el("ul", { classe: "adm-flux" });
        const listeEnLigne = el("ul", { classe: "adm-en-ligne" });
        const compteurEnLigne = el("span", { classe: "adm-panneau-aide" });
        const boutonPause = el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", "aria-pressed": "false" }, "Pause");

        function appliquerFiltres() {
            Array.prototype.forEach.call(flux.children, function (ligne) {
                ligne.hidden = Boolean(masquees[ligne.getAttribute("data-categorie")]);
            });
        }

        function ajouterEnTete(evenement, nouveau) {
            const ligne = ligneEvenement(evenement);
            if (nouveau) {
                ligne.setAttribute("data-nouveau", "");
            }
            ligne.hidden = Boolean(masquees[evenement.categorie]);
            flux.insertBefore(ligne, flux.firstChild);
            while (flux.children.length > 250) {
                flux.removeChild(flux.lastChild);
            }
        }

        function majBoutonPause() {
            boutonPause.textContent = enPause ? "Reprendre" + (enAttente.length ? " (" + enAttente.length + ")" : "") : "Pause";
            boutonPause.setAttribute("aria-pressed", String(enPause));
        }

        boutonPause.addEventListener("click", function () {
            enPause = !enPause;
            if (!enPause) {
                enAttente.forEach(function (evenement) {
                    ajouterEnTete(evenement, true);
                });
                enAttente = [];
            }
            majBoutonPause();
        });

        const puces = el("div", { classe: "adm-puces", role: "group", "aria-label": "Familles d'événements" }, CATEGORIES.map(function (categorie) {
            return el("button", {
                classe: "adm-puce",
                type: "button",
                "aria-pressed": "true",
                onclick: function (evenement) {
                    const bouton = evenement.currentTarget;
                    const visible = bouton.getAttribute("aria-pressed") !== "true";
                    bouton.setAttribute("aria-pressed", String(visible));
                    masquees[categorie.id] = !visible;
                    appliquerFiltres();
                }
            }, [point(categorie.id), categorie.nom]);
        }));

        async function chargerEnLigne() {
            try {
                const reponse = await api("/api/admin/en-ligne");
                if (!actif) {
                    return;
                }
                vider(listeEnLigne);
                compteurEnLigne.textContent = reponse.membres.length ? String(reponse.membres.length) : "";
                if (!reponse.membres.length) {
                    ajouter(listeEnLigne, el("li", { classe: "adm-doux" }, "Personne pour l'instant."));
                }
                reponse.membres.forEach(function (membre) {
                    ajouter(listeEnLigne, el("li", null, el("button", { type: "button", onclick: function () { allerMembre(membre.id); } }, [
                        avatar(membre.nom),
                        el("span", { classe: "adm-en-ligne-textes" }, [el("strong", null, membre.nom), el("span", null, (membre.page ? "sur " + nomPage(membre.page) + " · " : "") + ilYaSecondes(membre.il_y_a))])
                    ])));
                });
            } catch (erreur) {
                /* la liste reste celle d'avant */
            }
        }

        async function charger() {
            try {
                const reponse = await api("/api/admin/journal?limite=60");
                if (!actif) {
                    return;
                }
                reponse.evenements.slice().reverse().forEach(function (evenement) {
                    ajouterEnTete(evenement, false);
                    direct.dernierId = Math.max(direct.dernierId, evenement.id);
                });
                if (!reponse.evenements.length) {
                    ajouter(flux, el("li", { classe: "adm-vide" }, "Rien pour l'instant. Les événements apparaîtront ici dès qu'ils se produiront."));
                }
                prete();
            } catch (erreur) {
                if (actif) {
                    afficherErreur(erreur, monterVueCourante);
                }
            }
        }

        const desabonner = ecouterDirect(function (evenement) {
            const vide = flux.querySelector(".adm-vide");
            if (vide) {
                vide.parentNode.removeChild(vide);
            }
            if (enPause) {
                enAttente.push(evenement);
                majBoutonPause();
            } else {
                ajouterEnTete(evenement, true);
            }
            if (evenement.action === "connexion" || evenement.action === "deconnexion") {
                chargerEnLigne();
            }
        });

        vider(contenu);
        ajouter(contenu, el("div", { classe: "adm-disposition-direct" }, [
            el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, [el("div", null, [el("h2", { classe: "adm-panneau-titre" }, "Ce qui se passe maintenant"), el("p", { classe: "adm-panneau-aide" }, "Les nouveaux événements s'ajoutent en haut")]), boutonPause]),
                el("div", { classe: "adm-filtres" }, [puces, flux])
            ]),
            el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, [el("h2", { classe: "adm-panneau-titre" }, "En ligne maintenant"), compteurEnLigne]),
                listeEnLigne
            ])
        ]));
        charger();
        chargerEnLigne();
        minuterie = window.setInterval(chargerEnLigne, 20000);

        return {
            demonter: function () {
                actif = false;
                window.clearInterval(minuterie);
                desabonner();
            }
        };
    }

    // ---------- 4.3 Le journal ----------
    function lireParametres(chaine) {
        const resultat = {};
        (chaine || "").split("&").forEach(function (morceau) {
            if (!morceau) {
                return;
            }
            const paire = morceau.split("=");
            resultat[decodeURIComponent(paire[0])] = decodeURIComponent((paire[1] || "").replace(/\+/g, " "));
        });
        return resultat;
    }

    function vueJournal(parametresBruts) {
        const filtres = lireParametres(parametresBruts);
        let actif = true;
        let suivant = null;
        let nouveaux = 0;
        let jeton = 0;
        let minuterieSaisie = null;
        const liste = el("ul", { classe: "adm-flux" });
        const total = el("span", { classe: "adm-panneau-aide" });
        const boutonPlus = el("button", { classe: "adm-bouton adm-bouton-discret adm-plus", type: "button", hidden: true }, "Charger la suite");
        const boutonNouveaux = el("button", { classe: "adm-bouton adm-nouveaux", type: "button", hidden: true });
        const categoriesChoisies = (filtres.categorie || "").split(",").filter(Boolean);
        const champs = {};
        let catalogue = [];

        function memoriser() {
            const parametres = {};
            ["categorie", "gravite", "action", "membre", "ip", "q", "depuis", "jusqua"].forEach(function (cle) {
                if (filtres[cle]) {
                    parametres[cle] = filtres[cle];
                }
            });
            // On remplace l'adresse sans empiler l'historique : les filtres restent partageables.
            window.history.replaceState(null, "", adresseAvec("#/journal", parametres));
            return parametres;
        }

        function correspond(evenement) {
            if (filtres.categorie && filtres.categorie.split(",").indexOf(evenement.categorie) === -1) {
                return false;
            }
            if (filtres.gravite === "attention" && evenement.gravite === "info") {
                return false;
            }
            if (filtres.gravite === "alerte" && evenement.gravite !== "alerte") {
                return false;
            }
            if (filtres.action && filtres.action !== evenement.action) {
                return false;
            }
            if (filtres.membre) {
                const membre = filtres.membre.toLowerCase();
                const identique = /^\d+$/.test(membre) ? String(evenement.utilisateur_id) === membre : (evenement.nom || "").toLowerCase().indexOf(membre) !== -1;
                if (!identique) {
                    return false;
                }
            }
            if (filtres.ip && (evenement.ip || "").indexOf(filtres.ip) !== 0) {
                return false;
            }
            if (filtres.q) {
                const q = filtres.q.toLowerCase();
                if ((evenement.detail || "").toLowerCase().indexOf(q) === -1 && (evenement.nom || "").toLowerCase().indexOf(q) === -1) {
                    return false;
                }
            }
            return !filtres.depuis && !filtres.jusqua;
        }

        function majNouveaux() {
            boutonNouveaux.hidden = nouveaux === 0;
            boutonNouveaux.textContent = nouveaux + " nouvel" + (nouveaux > 1 ? "s" : "") + " événement" + (nouveaux > 1 ? "s" : "") + " : afficher";
        }

        async function charger(suite) {
            const mon = jeton + (suite ? 0 : 1);
            if (!suite) {
                jeton = mon;
                nouveaux = 0;
                majNouveaux();
                vider(liste);
            }
            const parametres = memoriser();
            parametres.limite = 50;
            if (suite && suivant) {
                parametres.avant = suivant;
            }
            try {
                const reponse = await api(adresseAvec("/api/admin/journal", parametres));
                if (!actif || mon !== jeton) {
                    return;
                }
                reponse.evenements.forEach(function (evenement) {
                    ajouter(liste, ligneEvenement(evenement));
                });
                if (!suite) {
                    total.textContent = nombre(reponse.total) + " événement" + (reponse.total > 1 ? "s" : "");
                    if (reponse.evenements.length) {
                        direct.dernierId = Math.max(direct.dernierId, reponse.evenements[0].id);
                    }
                    if (!reponse.evenements.length) {
                        ajouter(liste, el("li", { classe: "adm-vide" }, "Aucun événement ne correspond à ces filtres."));
                    }
                }
                suivant = reponse.suivant;
                boutonPlus.hidden = !suivant;
                prete();
            } catch (erreur) {
                if (actif) {
                    afficherErreur(erreur, function () {
                        charger(false);
                    });
                }
            }
        }

        function surChangement(attendre) {
            window.clearTimeout(minuterieSaisie);
            minuterieSaisie = window.setTimeout(function () {
                charger(false);
            }, attendre ? 300 : 0);
        }

        function champTexte(cle, etiquette, largeur) {
            const champ = el("input", { classe: "adm-champ", type: "search", valeur: filtres[cle] || "", placeholder: etiquette, "aria-label": etiquette, autocomplete: "off", style: largeur ? "width:" + largeur : null });
            champ.addEventListener("input", function () {
                filtres[cle] = champ.value.trim();
                surChangement(true);
            });
            champs[cle] = champ;
            return champ;
        }

        function champDate(cle, etiquette) {
            const champ = el("input", { classe: "adm-champ", type: "date", valeur: filtres[cle] || "", "aria-label": etiquette, title: etiquette });
            champ.addEventListener("change", function () {
                filtres[cle] = champ.value;
                surChangement(false);
            });
            champs[cle] = champ;
            return champ;
        }

        const puces = el("div", { classe: "adm-puces", role: "group", "aria-label": "Familles d'événements" }, CATEGORIES.map(function (categorie) {
            return el("button", {
                classe: "adm-puce",
                type: "button",
                "aria-pressed": String(categoriesChoisies.indexOf(categorie.id) !== -1),
                onclick: function (evenement) {
                    const bouton = evenement.currentTarget;
                    const allume = bouton.getAttribute("aria-pressed") !== "true";
                    bouton.setAttribute("aria-pressed", String(allume));
                    const index = categoriesChoisies.indexOf(categorie.id);
                    if (allume && index === -1) {
                        categoriesChoisies.push(categorie.id);
                    } else if (!allume && index !== -1) {
                        categoriesChoisies.splice(index, 1);
                    }
                    filtres.categorie = categoriesChoisies.join(",");
                    surChangement(false);
                }
            }, [point(categorie.id), categorie.nom]);
        }));

        const choixGravite = el("select", { classe: "adm-champ", "aria-label": "Gravité" }, [
            el("option", { value: "" }, "Toutes les gravités"),
            el("option", { value: "attention" }, "Attention et alertes"),
            el("option", { value: "alerte" }, "Alertes seulement")
        ]);
        choixGravite.value = filtres.gravite || "";
        choixGravite.addEventListener("change", function () {
            filtres.gravite = choixGravite.value;
            surChangement(false);
        });

        const choixAction = el("select", { classe: "adm-champ", "aria-label": "Type d'événement" }, [el("option", { value: "" }, "Tous les types")]);
        choixAction.addEventListener("change", function () {
            filtres.action = choixAction.value;
            surChangement(false);
        });

        const reinitialiser = el("button", { classe: "adm-bouton adm-bouton-discret", type: "button" }, "Effacer les filtres");
        reinitialiser.addEventListener("click", function () {
            window.location.hash = "#/journal";
            // Le hash identique ne relance pas le routeur : on le fait à la main.
            window.setTimeout(monterVueCourante, 0);
        });

        boutonPlus.addEventListener("click", function () {
            charger(true);
        });
        boutonNouveaux.addEventListener("click", function () {
            charger(false);
        });

        const desabonner = ecouterDirect(function (evenement) {
            if (correspond(evenement)) {
                nouveaux += 1;
                majNouveaux();
            }
        });

        vider(contenu);
        ajouter(contenu, [
            el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-filtres" }, [
                    el("div", { classe: "adm-barre" }, [champTexte("q", "Chercher dans le détail ou le nom", null), choixGravite, choixAction]),
                    puces,
                    el("div", { classe: "adm-barre" }, [champTexte("membre", "Pseudo ou n°", "10rem"), champTexte("ip", "Adresse IP", "10rem"), champDate("depuis", "Du"), champDate("jusqua", "Au"), reinitialiser])
                ])
            ]),
            el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, [el("h2", { classe: "adm-panneau-titre" }, "Journal d'activité"), total]),
                boutonNouveaux,
                liste,
                boutonPlus
            ])
        ]);
        champs.q.parentNode.firstChild.classList.add("adm-barre-grand");

        // Les types d'événements viennent du serveur (une seule liste, celle de admin.py).
        api("/api/admin/catalogue").then(function (reponse) {
            catalogue = reponse.actions;
            CATEGORIES.forEach(function (categorie) {
                const groupe = el("optgroup", { label: categorie.nom });
                catalogue.filter(function (ligne) {
                    return ligne.categorie === categorie.id;
                }).forEach(function (ligne) {
                    ajouter(groupe, el("option", { value: ligne.action }, ligne.libelle.charAt(0).toUpperCase() + ligne.libelle.slice(1)));
                });
                if (groupe.children.length) {
                    ajouter(choixAction, groupe);
                }
            });
            choixAction.value = filtres.action || "";
        }).catch(function () {
            /* le filtre par type reste simplement vide */
        });

        charger(false);

        return {
            demonter: function () {
                actif = false;
                window.clearTimeout(minuterieSaisie);
                desabonner();
            }
        };
    }

    // ---------- 4.4 Les membres ----------
    function vueMembres(parametresBruts) {
        const filtres = lireParametres(parametresBruts);
        filtres.filtre = filtres.filtre || "tous";
        filtres.tri = filtres.tri || "recents";
        filtres.page = parseInt(filtres.page || "1", 10) || 1;
        let actif = true;
        let minuterieSaisie = null;
        const corps = el("div", { classe: "adm-table" });
        const total = el("span", { classe: "adm-panneau-aide" });
        const pagination = el("div", { classe: "adm-pagination" });

        function memoriser() {
            const parametres = {};
            if (filtres.filtre !== "tous") {
                parametres.filtre = filtres.filtre;
            }
            if (filtres.tri !== "recents") {
                parametres.tri = filtres.tri;
            }
            if (filtres.q) {
                parametres.q = filtres.q;
            }
            if (filtres.page > 1) {
                parametres.page = filtres.page;
            }
            window.history.replaceState(null, "", adresseAvec("#/membres", parametres));
            return parametres;
        }

        function ligneMembre(membre) {
            const reseau = membre.fournisseur ? "via " + membre.fournisseur : membre.email || "sans e-mail";
            return el("button", { classe: "adm-ligne-membre", type: "button", "data-membre": membre.id, onclick: function () { allerMembre(membre.id); } }, [
                el("span", { classe: "adm-membre-nom" }, [
                    avatar(membre.nom_utilisateur),
                    el("span", null, [
                        el("strong", null, [membre.en_ligne ? el("span", { classe: "adm-pastille-ligne", title: "En ligne" }) : null, membre.nom_utilisateur]),
                        el("small", null, membre.nom_complet || "—")
                    ])
                ]),
                el("span", { classe: "adm-cellule-ellipse", title: reseau }, [reseau, " ", membre.email && !membre.email_verifie ? el("span", { classe: "adm-badge", "data-ton": "attention" }, "non confirmé") : null]),
                el("span", null, membre.role !== "membre" ? badgeRole(membre.role) : el("span", { classe: "adm-doux" }, "Membre")),
                el("span", { classe: "adm-doux", title: dateComplete(membre.derniere_activite) }, membre.derniere_activite ? ilYa(membre.derniere_activite) : "—"),
                el("span", { classe: "adm-doux", title: "Prompts publiés · commentaires" }, membre.prompts + " · " + membre.commentaires)
            ]);
        }

        async function charger() {
            const parametres = memoriser();
            try {
                const reponse = await api(adresseAvec("/api/admin/membres", parametres));
                if (!actif) {
                    return;
                }
                vider(corps);
                total.textContent = nombre(reponse.total) + " membre" + (reponse.total > 1 ? "s" : "");
                ajouter(corps, el("div", { classe: "adm-ligne-membre adm-ligne-tete", role: "presentation" }, [
                    el("span", null, "Membre"), el("span", null, "E-mail ou réseau"), el("span", null, "Niveau"), el("span", null, "Dernière activité"), el("span", null, "Prompts · comm.")
                ]));
                if (!reponse.membres.length) {
                    ajouter(corps, el("p", { classe: "adm-vide" }, "Aucun membre ne correspond."));
                }
                reponse.membres.forEach(function (membre) {
                    ajouter(corps, ligneMembre(membre));
                });
                if (window.ModerationAdmin) {
                    // Pastilles « Suspendu / Banni / Examen demandé » et file des demandes d'examen.
                    window.ModerationAdmin.surLaListe(contenu, corps, allerMembre);
                }
                const pages = Math.max(1, Math.ceil(reponse.total / reponse.par_page));
                vider(pagination);
                if (pages > 1) {
                    ajouter(pagination, [
                        el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", disabled: reponse.page <= 1, onclick: function () { filtres.page -= 1; charger(); } }, "Précédent"),
                        el("span", { classe: "adm-doux" }, "Page " + reponse.page + " sur " + pages),
                        el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", disabled: reponse.page >= pages, onclick: function () { filtres.page += 1; charger(); } }, "Suivant")
                    ]);
                }
                prete();
            } catch (erreur) {
                if (actif) {
                    afficherErreur(erreur, charger);
                }
            }
        }

        const recherche = el("input", { classe: "adm-champ", type: "search", valeur: filtres.q || "", placeholder: "Pseudo, nom, e-mail ou n°", "aria-label": "Chercher un membre", autocomplete: "off" });
        recherche.addEventListener("input", function () {
            filtres.q = recherche.value.trim();
            filtres.page = 1;
            window.clearTimeout(minuterieSaisie);
            minuterieSaisie = window.setTimeout(charger, 300);
        });
        const choixTri = el("select", { classe: "adm-champ", "aria-label": "Trier" }, [
            el("option", { value: "recents" }, "Plus récents d'abord"),
            el("option", { value: "anciens" }, "Plus anciens d'abord"),
            el("option", { value: "actifs" }, "Dernière activité"),
            el("option", { value: "nom" }, "Ordre alphabétique")
        ]);
        choixTri.value = filtres.tri;
        choixTri.addEventListener("change", function () {
            filtres.tri = choixTri.value;
            filtres.page = 1;
            charger();
        });
        const puces = el("div", { classe: "adm-puces", role: "group", "aria-label": "Filtrer" }, [["tous", "Tous"], ["admins", "Administrateurs"], ["en_ligne", "En ligne"], ["non_verifies", "E-mail non confirmé"]].map(function (choix) {
            return el("button", {
                classe: "adm-puce",
                type: "button",
                "aria-pressed": String(filtres.filtre === choix[0]),
                onclick: function (evenement) {
                    filtres.filtre = choix[0];
                    filtres.page = 1;
                    Array.prototype.forEach.call(evenement.currentTarget.parentNode.children, function (autre) {
                        autre.setAttribute("aria-pressed", String(autre === evenement.currentTarget));
                    });
                    charger();
                }
            }, choix[1]);
        }));

        vider(contenu);
        ajouter(contenu, [
            el("section", { classe: "adm-panneau" }, el("div", { classe: "adm-filtres" }, [el("div", { classe: "adm-barre" }, [recherche, choixTri]), puces])),
            el("section", { classe: "adm-panneau" }, [el("div", { classe: "adm-panneau-tete" }, [el("h2", { classe: "adm-panneau-titre" }, "Membres"), total]), corps, pagination])
        ]);
        recherche.parentNode.firstChild.classList.add("adm-barre-grand");
        charger();

        return {
            demonter: function () {
                actif = false;
                window.clearTimeout(minuterieSaisie);
            }
        };
    }

    // ---------- 4.5 La fiche d'un membre ----------
    function vueFiche(identifiant) {
        let actif = true;

        async function charger() {
            chargement();
            try {
                const fiche = await api("/api/admin/membres/" + identifiant);
                if (!actif) {
                    return;
                }
                const membre = fiche.membre;
                const c = fiche.chiffres;
                titrePage.textContent = membre.nom_utilisateur;

                const cellule = function (etiquette, valeur, note) {
                    return chiffre(etiquette, nombre(valeur), note || "");
                };
                const evenements = el("ul", { classe: "adm-flux" }, fiche.evenements.map(function (evenement) {
                    return ligneEvenement(evenement, { sansMembre: true });
                }));
                if (!fiche.evenements.length) {
                    ajouter(evenements, el("li", { classe: "adm-vide" }, "Aucune activité enregistrée pour ce membre."));
                }

                vider(contenu);
                ajouter(contenu, [
                    el("p", null, el("a", { classe: "adm-lien", href: "#/membres" }, "← Tous les membres")),
                    el("section", { classe: "adm-panneau" }, [
                        el("div", { classe: "adm-fiche-tete" }, [
                            avatar(membre.nom_utilisateur, true),
                            el("div", { classe: "adm-fiche-textes" }, [
                                el("div", { classe: "adm-fiche-nom" }, [
                                    membre.nom_utilisateur,
                                    membre.role !== "membre" ? badgeRole(membre.role) : null,
                                    membre.en_ligne ? el("span", { classe: "adm-badge", "data-ton": "succes" }, "en ligne") : null,
                                    membre.email && !membre.email_verifie ? el("span", { classe: "adm-badge", "data-ton": "attention" }, "e-mail non confirmé") : null
                                ]),
                                el("span", { classe: "adm-doux" }, [membre.nom_complet || "Nom non renseigné", " · ", membre.email || (membre.fournisseur ? "Compte " + membre.fournisseur : "Pas d'e-mail")]),
                                el("span", { classe: "adm-doux" }, "Membre n° " + membre.id + " · inscrit le " + (lireDate(membre.cree_le) ? formatJourHeure.format(lireDate(membre.cree_le)) : "?") + (membre.derniere_vue ? " · vu pour la dernière fois dans la messagerie " + ilYa(membre.derniere_vue) : ""))
                            ])
                        ]),
                        el("div", { classe: "adm-fiche-chiffres" }, [
                            cellule("Prompts publiés", c.prompts),
                            cellule("Commentaires", c.commentaires),
                            cellule("Favoris donnés", c.favoris),
                            cellule("Notes données", c.notes),
                            cellule("Messages envoyés", c.messages_envoyes, "le contenu n'est jamais lu"),
                            cellule("Conversations", c.conversations_privees + c.groupes, c.conversations_privees + " privées · " + c.groupes + " groupes")
                        ])
                    ]),
                    el("div", { classe: "adm-moderation-place" }),
                    el("div", { classe: "adm-grille" }, [
                        el("section", { classe: "adm-panneau" }, [
                            el("div", { classe: "adm-panneau-tete" }, el("h2", { classe: "adm-panneau-titre" }, "Prompts récents")),
                            fiche.prompts.length ? el("ul", { classe: "adm-liste-simple" }, fiche.prompts.map(function (prompt) {
                                return el("li", null, [el("span", { title: prompt.titre }, prompt.titre), el("span", { classe: "adm-doux" }, prompt.categorie)]);
                            })) : el("p", { classe: "adm-doux" }, "Aucun prompt publié.")
                        ]),
                        el("section", { classe: "adm-panneau" }, [
                            el("div", { classe: "adm-panneau-tete" }, [el("h2", { classe: "adm-panneau-titre" }, "Groupes de discussion"), el("span", { classe: "adm-panneau-aide" }, "Noms seulement")]),
                            fiche.groupes.length ? el("ul", { classe: "adm-liste-simple" }, fiche.groupes.map(function (groupe) {
                                return el("li", null, [el("span", { title: groupe.titre }, groupe.titre), el("span", { classe: "adm-doux" }, groupe.membres + " membres" + (groupe.role === "admin" ? " · admin du groupe" : ""))]);
                            })) : el("p", { classe: "adm-doux" }, "Dans aucun groupe.")
                        ])
                    ]),
                    el("section", { classe: "adm-panneau" }, [
                        el("div", { classe: "adm-panneau-tete" }, [el("h2", { classe: "adm-panneau-titre" }, "Adresses IP utilisées"), el("span", { classe: "adm-panneau-aide" }, "Effacées après 90 jours")]),
                        fiche.adresses.length ? el("ul", { classe: "adm-liste-simple" }, fiche.adresses.map(function (adresse) {
                            return el("li", null, [el("span", { classe: "adm-mono" }, adresse.ip), el("span", { classe: "adm-doux" }, adresse.fois + " fois · dernière " + ilYa(adresse.derniere_fois))]);
                        })) : el("p", { classe: "adm-doux" }, "Aucune adresse enregistrée.")
                    ]),
                    el("section", { classe: "adm-panneau" }, [
                        el("div", { classe: "adm-panneau-tete" }, [el("h2", { classe: "adm-panneau-titre" }, "Activité"), el("span", { classe: "adm-panneau-aide" }, c.evenements > fiche.evenements.length ? "Les " + fiche.evenements.length + " plus récents sur " + nombre(c.evenements) : nombre(c.evenements) + " événement(s)")]),
                        evenements,
                        c.evenements > fiche.evenements.length ? el("p", null, el("a", { classe: "adm-lien", href: "#/journal?membre=" + membre.id }, "Tout voir dans le journal")) : null
                    ])
                ]);
                if (window.ModerationAdmin) {
                    // Le panneau « Modération » (admin-moderation.js) s'installe dans la place vide ci-dessus.
                    window.ModerationAdmin.surLaFiche(membre, charger);
                } else {
                    ajouter(contenu.querySelector(".adm-moderation-place"), el("div", { classe: "adm-attente" }, "Le panneau « Modération » n'est pas chargé : vérifie que static/admin-moderation.js existe."));
                }
                prete();
            } catch (erreur) {
                if (!actif) {
                    return;
                }
                if (erreur instanceof SessionPerdue) {
                    // Un membre introuvable renvoie aussi 404 : on le dit clairement.
                    vider(contenu);
                    ajouter(contenu, el("div", { classe: "adm-erreur" }, [el("p", null, "Ce membre n'existe pas (ou plus). Ta session reste valable."), el("p", null, el("a", { classe: "adm-lien", href: "#/membres" }, "← Tous les membres"))]));
                    prete();
                } else {
                    afficherErreur(erreur, charger);
                }
            }
        }

        charger();
        return {
            demonter: function () {
                actif = false;
            }
        };
    }

    // ============================================================
    // 5. Le routeur
    // ============================================================
    const TITRES = { tableau: "Tableau de bord", direct: "En direct", journal: "Journal d'activité", membres: "Membres", signalements: "Signalements" };

    // La vue « Signalements » vit dans admin-signalements.js. Au premier affichage de la page, ce fichier (defer)
    // ne s'est pas encore exécuté : on attend la fin du chargement avant de la monter.
    function vueSignalements(chemin, parametres) {
        if (window.SignalementsAdmin) {
            return window.SignalementsAdmin.vue(chemin, parametres);
        }
        let actif = true;
        let fille = null;
        document.addEventListener("DOMContentLoaded", function () {
            if (!actif) {
                return;
            }
            fille = window.SignalementsAdmin ? window.SignalementsAdmin.vue(chemin, parametres) : vueIndisponible("static/admin-signalements.js");
        }, { once: true });
        return {
            demonter: function () {
                actif = false;
                if (fille && fille.demonter) {
                    fille.demonter();
                }
            }
        };
    }

    // Une vue dont le fichier n'est pas chargé : on le dit clairement (comme pour le panneau « Modération »).
    function vueIndisponible(fichier) {
        vider(contenu);
        ajouter(contenu, el("div", { classe: "adm-attente" }, "Cette page n'est pas chargée : vérifie que " + fichier + " existe."));
        prete();
        return null;
    }
    let premiereFois = true;

    function monterVueCourante() {
        const brut = window.location.hash.replace(/^#\/?/, "");
        const separateur = brut.indexOf("?");
        const chemin = (separateur === -1 ? brut : brut.slice(0, separateur)).split("/");
        const parametres = separateur === -1 ? "" : brut.slice(separateur + 1);
        let vue = chemin[0] || "tableau";
        if (!TITRES[vue]) {
            vue = "tableau";
        }

        demonterVue();
        document.querySelectorAll(".adm-nav-lien[data-vue]").forEach(function (lien) {
            if (lien.getAttribute("data-vue") === vue) {
                lien.setAttribute("aria-current", "page");
            } else {
                lien.removeAttribute("aria-current");
            }
        });
        titrePage.textContent = TITRES[vue];
        document.title = TITRES[vue] + " — Tour de contrôle PromptHub";
        chargement();

        if (vue === "tableau") {
            vueActive = vueTableau();
        } else if (vue === "direct") {
            vueActive = vueDirect();
        } else if (vue === "journal") {
            vueActive = vueJournal(parametres);
        } else if (vue === "signalements") {
            vueActive = vueSignalements(chemin, parametres);
        } else if (chemin[1] && /^\d+$/.test(chemin[1])) {
            vueActive = vueFiche(chemin[1]);
        } else {
            vueActive = vueMembres(parametres);
        }

        if (!premiereFois) {
            window.scrollTo(0, 0);
            titrePage.focus({ preventScroll: true });
        }
        premiereFois = false;
    }

    // ---------- Thème clair / sombre ----------
    function majBoutonTheme() {
        const sombre = document.documentElement.dataset.theme !== "light";
        boutonTheme.textContent = sombre ? "Mode clair" : "Mode sombre";
    }

    boutonTheme.addEventListener("click", function () {
        const sombre = document.documentElement.dataset.theme !== "light";
        document.documentElement.dataset.theme = sombre ? "light" : "dark";
        enregistrerLocal(CLE_THEME, sombre ? "light" : "dark");
        majBoutonTheme();
        // Les graphiques lisent leurs couleurs dans le CSS : un simple redessin suffit.
        window.dispatchEvent(new Event("resize"));
    });
    majBoutonTheme();

    window.addEventListener("hashchange", monterVueCourante);
    changerEtatDirect("connexion");
    connecterDirect();
    monterVueCourante();
})();
