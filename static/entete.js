// ============================================================
// PromptHub - entete.js
// Comportement de la bande commune (templates/_entete.html), sur toutes les pages :
//   1. panneau latéral du menu     2. rangement de la bande au défilement
//   3. page active + trait lumineux qui glisse      4. bascule clair / sombre (étiquettes)
//   5. état de connexion (profil rond, icônes, panneau)
//   6. pastille des notifications
//   7. fenêtres chargées à la demande (changer mon mot de passe, avertissement)
//   8. restrictions du compte (bouton « Copier » bloqué)
//   9. fenêtre « Signaler » (prompt, commentaire, profil, message, groupe…)    10. démarrage
// ============================================================

(function () {
    "use strict";

    const URL_SESSION = "/api/session";
    const URL_COMPTEUR_NOTIFICATIONS = "/api/espace/notifications/compteur";
    const SEUIL_SCROLL_ENTETE = 80;
    const DELAI_NOTIFICATIONS = 60000;

    const entete = document.getElementById("entete");
    if (!entete) {
        return;
    }

    const boutonMenu = document.getElementById("bouton-menu");
    const panneau = document.getElementById("panneau-lateral");
    const voile = document.getElementById("voile-panneau");
    const boutonFermer = document.getElementById("panneau-fermer");
    const groupes = Array.from(panneau.querySelectorAll(".panneau-groupe"));
    const nav = entete.querySelector(".entete-nav");
    const indicateurNav = nav.querySelector(".entete-indicateur");
    const liensNav = Array.from(nav.querySelectorAll(".nav-lien"));
    const boutonTheme = document.getElementById("bouton-theme");
    const lienConnexion = document.getElementById("lien-connexion");
    const blocCompte = document.getElementById("bloc-compte-entete");
    const nomAffiche = document.getElementById("nom-utilisateur-affiche");
    const badgeAdmin = document.getElementById("badge-admin");
    const lienAdmin = document.getElementById("lien-admin");
    // Dernier état renvoyé par /api/session (voir chargerCompte).
    let etatSession = null;

    const telephone = window.matchMedia("(max-width: 719px)");

    // ---------- 1. Panneau latéral ----------
    let dernierFocus = null;

    function panneauOuvert() {
        return panneau.classList.contains("ouvert");
    }

    function ouvrirPanneau() {
        if (panneauOuvert()) {
            return;
        }
        dernierFocus = document.activeElement;
        entete.classList.remove("entete-cachee");
        ouvrirGroupeDeLaPage();
        panneau.classList.add("ouvert");
        voile.classList.add("ouvert");
        panneau.setAttribute("aria-hidden", "false");
        boutonMenu.setAttribute("aria-expanded", "true");
        window.requestAnimationFrame(function () {
            boutonFermer.focus();
        });
    }

    function fermerPanneau(rendreLeFocus) {
        if (!panneauOuvert()) {
            return;
        }
        panneau.classList.remove("ouvert");
        voile.classList.remove("ouvert");
        panneau.setAttribute("aria-hidden", "true");
        boutonMenu.setAttribute("aria-expanded", "false");
        if (rendreLeFocus !== false && dernierFocus && dernierFocus.focus) {
            dernierFocus.focus();
        }
        dernierFocus = null;
    }

    boutonMenu.addEventListener("click", function () {
        if (panneauOuvert()) {
            fermerPanneau();
        } else {
            ouvrirPanneau();
        }
    });
    boutonFermer.addEventListener("click", function () {
        fermerPanneau();
    });
    voile.addEventListener("click", function () {
        fermerPanneau();
    });

    // Le voile ne laisse pas la page défiler derrière le panneau.
    voile.addEventListener("wheel", function (evenement) {
        evenement.preventDefault();
    }, { passive: false });
    voile.addEventListener("touchmove", function (evenement) {
        evenement.preventDefault();
    }, { passive: false });

    // Un clic sur un lien du panneau le referme (utile quand le lien reste sur la même page).
    panneau.addEventListener("click", function (evenement) {
        if (evenement.target.closest("a.panneau-lien, a.panneau-profil")) {
            fermerPanneau(false);
        }
    });

    // Une seule grande ligne ouverte à la fois : ouvrir l'une referme les autres.
    function basculerGroupe(groupe, ouvrir) {
        groupe.classList.toggle("ouvert", ouvrir);
        groupe.querySelector(".panneau-ligne").setAttribute("aria-expanded", ouvrir ? "true" : "false");
    }

    groupes.forEach(function (groupe) {
        groupe.querySelector(".panneau-ligne").addEventListener("click", function () {
            const ouvrir = !groupe.classList.contains("ouvert");
            groupes.forEach(function (autre) {
                basculerGroupe(autre, autre === groupe && ouvrir);
            });
        });
    });

    // À l'ouverture, la grande ligne qui contient la page où l'on se trouve est dépliée.
    function ouvrirGroupeDeLaPage() {
        const courant = panneau.querySelector(".panneau-lien[aria-current='page']");
        if (!courant) {
            return;
        }
        const groupeCourant = courant.closest(".panneau-groupe");
        groupes.forEach(function (groupe) {
            basculerGroupe(groupe, groupe === groupeCourant);
        });
    }

    // Échap ferme le panneau ; Tab reste à l'intérieur tant qu'il est ouvert.
    function elementsFocalisables() {
        return Array.from(panneau.querySelectorAll("a[href], button:not([disabled])")).filter(function (element) {
            if (element.closest("[hidden]")) {
                return false;
            }
            return element.checkVisibility ? element.checkVisibility({ visibilityProperty: true }) : element.offsetParent !== null;
        });
    }

    document.addEventListener("keydown", function (evenement) {
        if (!panneauOuvert()) {
            return;
        }
        if (evenement.key === "Escape") {
            fermerPanneau();
            return;
        }
        if (evenement.key === "Tab") {
            const liste = elementsFocalisables();
            if (liste.length === 0) {
                return;
            }
            const premier = liste[0];
            const dernier = liste[liste.length - 1];
            if (evenement.shiftKey && document.activeElement === premier) {
                evenement.preventDefault();
                dernier.focus();
            } else if (!evenement.shiftKey && document.activeElement === dernier) {
                evenement.preventDefault();
                premier.focus();
            }
        }
    });

    // ---------- 2. La bande se range en descendant, revient en remontant ----------
    // Sauf sur la messagerie : la page n'y défile pas, et la bande doit rester à sa place.
    const rangementActif = !document.body.classList.contains("page-messagerie");
    let dernierScrollY = window.scrollY;

    function gererScroll() {
        const y = window.scrollY;
        entete.classList.toggle("entete-opaque", y > 24);
        if (rangementActif) {
            if (y <= SEUIL_SCROLL_ENTETE) {
                entete.classList.remove("entete-cachee");
            } else if (y > dernierScrollY) {
                entete.classList.add("entete-cachee");
            } else {
                entete.classList.remove("entete-cachee");
            }
        }
        dernierScrollY = y;
    }

    window.addEventListener("scroll", gererScroll, { passive: true });
    gererScroll();

    // Un clavier ou un lecteur d'écran qui atteint la bande doit toujours la voir.
    entete.addEventListener("focusin", function () {
        entete.classList.remove("entete-cachee");
    });

    // ---------- 3. Page active et trait lumineux ----------
    // Un lien est "la page active" quand son adresse (chemin + ancre) est celle de la page.
    function sansBarreFinale(chemin) {
        return chemin.replace(/\/+$/, "") || "/";
    }

    function marquerPageActive() {
        const chemin = sansBarreFinale(window.location.pathname);
        const ancre = window.location.hash;
        document.querySelectorAll("#entete a[href], #panneau-lateral a[href]").forEach(function (lien) {
            const adresse = new URL(lien.href, window.location.href);
            let actif = adresse.origin === window.location.origin
                && sansBarreFinale(adresse.pathname) === chemin
                && adresse.hash === ancre;
            // Le profil rond de la bande reste allumé sur tous les onglets du profil.
            if (lien.id === "lien-profil-entete") {
                actif = chemin === "/mon-profil" || chemin.indexOf("/mon-profil/") === 0;
            }
            if (actif && !lien.classList.contains("logo")) {
                lien.setAttribute("aria-current", "page");
            } else {
                lien.removeAttribute("aria-current");
            }
        });
        placerIndicateurNav(lienNavActif());
    }

    function lienNavActif() {
        return nav.querySelector(".nav-lien[aria-current='page']");
    }

    function placerIndicateurNav(lien) {
        if (!lien || telephone.matches) {
            indicateurNav.classList.remove("visible");
            return;
        }
        const zoneNav = nav.getBoundingClientRect();
        const zoneLien = lien.getBoundingClientRect();
        if (!zoneLien.width) {
            return;
        }
        indicateurNav.style.setProperty("--decalage", Math.round(zoneLien.left - zoneNav.left + 14) + "px");
        indicateurNav.style.setProperty("--largeur", Math.round(zoneLien.width - 28) + "px");
        indicateurNav.classList.add("visible");
    }

    liensNav.forEach(function (lien) {
        lien.addEventListener("pointerenter", function () {
            placerIndicateurNav(lien);
        });
        lien.addEventListener("focus", function () {
            placerIndicateurNav(lien);
        });
    });

    nav.addEventListener("pointerleave", function () {
        placerIndicateurNav(lienNavActif());
    });

    window.addEventListener("resize", function () {
        placerIndicateurNav(lienNavActif());
    });
    telephone.addEventListener("change", function () {
        placerIndicateurNav(lienNavActif());
    });
    window.addEventListener("hashchange", marquerPageActive);
    window.addEventListener("popstate", marquerPageActive);
    // Les pages qui changent d'adresse sans se recharger (onglets du profil) préviennent ainsi.
    window.addEventListener("prompthub:navigation", marquerPageActive);

    // ---------- 4. Bascule clair / sombre ----------
    // Chaque page a son propre script qui change le thème quand on clique sur
    // #bouton-theme (l'interrupteur du panneau). Ici, on tient seulement à jour ses
    // étiquettes pour les lecteurs d'écran.
    function majTheme() {
        const sombre = document.documentElement.dataset.theme !== "light";
        const consigne = sombre ? "Passer en mode clair" : "Passer en mode sombre";
        boutonTheme.setAttribute("aria-label", consigne);
        boutonTheme.setAttribute("title", consigne);
        boutonTheme.setAttribute("aria-pressed", sombre ? "false" : "true");
    }

    new MutationObserver(majTheme).observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"]
    });
    majTheme();

    // ---------- 5. État de connexion ----------
    // La couleur du profil rond dépend du pseudo : toujours la même pour le même membre.
    function teinteDepuis(texte) {
        let valeur = 0;
        Array.from(texte).forEach(function (lettre) {
            valeur = (valeur * 31 + lettre.codePointAt(0)) % 360;
        });
        return valeur;
    }

    function initiale(nom) {
        const premiere = Array.from(nom.trim())[0];
        return premiere ? premiere.toUpperCase() : "?";
    }

    // Met la bande et le panneau d'accord avec ce que montrent #bloc-compte-entete (visible
    // = connecté) et le pseudo. Comme ça, quand un autre script (script.js, bibliotheque.js...)
    // change ces éléments, par exemple à la déconnexion, tout suit tout seul.
    function appliquerEtat() {
        const connecte = !blocCompte.hidden;
        const nom = nomAffiche.textContent.trim();
        document.querySelectorAll("[data-connecte]").forEach(function (element) {
            element.hidden = !connecte;
        });
        document.querySelectorAll("[data-visiteur]").forEach(function (element) {
            element.hidden = connecte;
        });
        // Le lien « Tour de contrôle » suit le badge Admin (que chaque page met à jour).
        lienAdmin.hidden = !(connecte && !badgeAdmin.hidden);
        document.querySelectorAll("[data-avatar]").forEach(function (element) {
            element.textContent = initiale(nom);
            element.style.setProperty("--teinte", String(teinteDepuis(nom)));
        });
        if (connecte) {
            lancerNotifications();
        } else {
            arreterNotifications();
        }
        placerIndicateurNav(lienNavActif());
    }

    new MutationObserver(appliquerEtat).observe(blocCompte, { attributes: true, attributeFilter: ["hidden"] });
    new MutationObserver(appliquerEtat).observe(nomAffiche, { childList: true, characterData: true, subtree: true });
    new MutationObserver(appliquerEtat).observe(badgeAdmin, { attributes: true, attributeFilter: ["hidden"] });

    function afficherCompte(nomUtilisateur, estAdmin) {
        const connecte = Boolean(nomUtilisateur);
        lienConnexion.hidden = connecte;
        blocCompte.hidden = !connecte;
        if (connecte) {
            nomAffiche.textContent = nomUtilisateur;
        }
        badgeAdmin.hidden = !(connecte && estAdmin);
        appliquerEtat();
    }

    async function chargerCompte() {
        try {
            const reponse = await fetch(URL_SESSION, { credentials: "same-origin" });
            if (!reponse.ok) {
                throw new Error("Session indisponible");
            }
            const etat = await reponse.json();
            etatSession = etat;
            afficherCompte(etat.nom_utilisateur, etat.est_admin);
            if (etat.nom_utilisateur && etat.avertissement) {
                // Un avertissement d'un administrateur passe avant tout : sa fenêtre ne se ferme
                // qu'avec « J'ai compris ». Ensuite seulement, on propose de changer de mot de passe.
                ouvrirFenetreAvertissement(etat.avertissement, proposerMotDePasse);
            } else {
                proposerMotDePasse();
            }
        } catch (erreur) {
            afficherCompte(null, false);
        }
    }

    // ---------- 6. Pastille des notifications ----------
    let minuterie = null;

    function afficherPastilleNotifications(nombre) {
        document.querySelectorAll("[data-pastille-notifications]").forEach(function (pastille) {
            pastille.hidden = !(nombre > 0);
            pastille.textContent = nombre > 99 ? "99+" : String(nombre);
        });
    }

    async function rafraichirNotifications() {
        if (blocCompte.hidden) {
            return;
        }
        try {
            const reponse = await fetch(URL_COMPTEUR_NOTIFICATIONS, { credentials: "same-origin" });
            if (!reponse.ok) {
                return;
            }
            const donnees = await reponse.json();
            afficherPastilleNotifications(donnees.non_lues);
        } catch (erreur) {
            // Pas grave : la pastille se mettra à jour au prochain passage.
        }
    }

    function lancerNotifications() {
        if (minuterie !== null) {
            return;
        }
        rafraichirNotifications();
        minuterie = window.setInterval(function () {
            if (!document.hidden) {
                rafraichirNotifications();
            }
        }, DELAI_NOTIFICATIONS);
    }

    function arreterNotifications() {
        if (minuterie !== null) {
            window.clearInterval(minuterie);
            minuterie = null;
        }
        afficherPastilleNotifications(0);
    }

    document.addEventListener("visibilitychange", function () {
        if (!document.hidden) {
            rafraichirNotifications();
        }
    });
    // La page des notifications prévient quand tout est lu.
    window.addEventListener("prompthub:notifications-lues", function () {
        afficherPastilleNotifications(0);
    });

    // ---------- 7. Fenêtres chargées à la demande ----------
    // « Changer mon mot de passe » et « Avertissement » : leur code (fenetre-....js) et leur style
    // (fenetre-....css) ne sont chargés que quand la fenêtre doit s'ouvrir : les autres visites
    // n'y paient rien.
    const chargements = {};

    function chargerFenetre(nom, dejaChargee) {
        if (dejaChargee()) {
            return Promise.resolve();
        }
        if (!chargements[nom]) {
            chargements[nom] = new Promise(function (resoudre, rejeter) {
                const feuille = document.createElement("link");
                feuille.rel = "stylesheet";
                feuille.href = "/static/" + nom + ".css";
                document.head.appendChild(feuille);
                const script = document.createElement("script");
                script.src = "/static/" + nom + ".js";
                script.onload = resoudre;
                script.onerror = function () {
                    chargements[nom] = null;
                    rejeter(new Error("Fenêtre indisponible"));
                };
                document.head.appendChild(script);
            });
        }
        return chargements[nom];
    }

    function ouvrirFenetreMotDePasse(mode, ancienRequis) {
        chargerFenetre("fenetre-mot-de-passe", function () {
            return Boolean(window.PromptHub && window.PromptHub.ouvrirFenetreMotDePasse);
        }).then(function () {
            window.PromptHub.ouvrirFenetreMotDePasse(mode, ancienRequis);
        }).catch(function () {
            // Pas grave : la fenêtre se proposera à nouveau sur la page suivante.
        });
    }

    // Après un code de réinitialisation (ou à la connexion suivante), on propose de choisir un
    // nouveau mot de passe.
    function proposerMotDePasse() {
        if (etatSession && etatSession.nom_utilisateur && etatSession.proposer_mot_de_passe) {
            ouvrirFenetreMotDePasse(etatSession.proposer_mot_de_passe, etatSession.ancien_requis);
        }
    }

    // La fenêtre d'avertissement. `apres` est appelée quand la personne a cliqué « J'ai compris »
    // (ou si la fenêtre n'a pas pu se charger : l'avertissement reviendra à la page suivante).
    function ouvrirFenetreAvertissement(avertissement, apres) {
        chargerFenetre("fenetre-avertissement", function () {
            return Boolean(window.PromptHub && window.PromptHub.ouvrirFenetreAvertissement);
        }).then(function () {
            window.PromptHub.ouvrirFenetreAvertissement(avertissement, apres);
        }).catch(apres);
    }

    // Un bouton marqué data-ouvrir-mot-de-passe (page Sécurité du compte) ouvre la même fenêtre.
    document.addEventListener("click", function (evenement) {
        if (!evenement.target.closest("[data-ouvrir-mot-de-passe]")) {
            return;
        }
        evenement.preventDefault();
        ouvrirFenetreMotDePasse("reglage", etatSession ? etatSession.ancien_requis : true);
    });

    // ---------- 8. Restrictions du compte ----------
    // Quand l'équipe a retiré au membre le droit de copier un prompt, les boutons « Copier » du site appellent
    // copieRestreinte(bouton) : elle rend true (et explique pourquoi dans une bulle) si la copie est bloquée.
    // Attention : c'est un blocage côté navigateur seulement. Un texte affiché à l'écran peut toujours être
    // recopié à la main, aucun site ne peut l'empêcher pour de bon.
    let bulleRestriction = null;
    let minuterieBulle = null;

    function afficherBulleRestriction() {
        if (!bulleRestriction) {
            bulleRestriction = document.createElement("div");
            bulleRestriction.className = "bulle-restriction";
            bulleRestriction.setAttribute("role", "status");
            const texte = document.createElement("span");
            texte.textContent = "La copie des prompts est restreinte sur ton compte, le temps de la restriction.";
            const lien = document.createElement("a");
            lien.href = "/tableau-de-bord/fonction/copier";
            lien.textContent = "Voir les détails";
            bulleRestriction.append(texte, lien);
            document.body.appendChild(bulleRestriction);
        }
        bulleRestriction.classList.add("visible");
        window.clearTimeout(minuterieBulle);
        minuterieBulle = window.setTimeout(function () {
            bulleRestriction.classList.remove("visible");
        }, 6000);
    }

    function copieRestreinte(bouton) {
        const restrictions = (etatSession && etatSession.restrictions) || {};
        if (!restrictions.copier) {
            return false;
        }
        const ancien = bouton ? bouton.textContent : "";
        if (bouton) {
            bouton.textContent = "Copie restreinte";
            window.setTimeout(function () {
                bouton.textContent = ancien;
            }, 1500);
        }
        afficherBulleRestriction();
        return true;
    }

    // ---------- 9. Fenêtre « Signaler » ----------
    // Tous les boutons « Signaler » du site appellent PromptHub.signaler({ objet, id, titre }) :
    // objet vaut prompt, video, commentaire, profil, message, conversation, groupe ou autre.
    // La fenêtre (signaler.js / signaler.css) n'est chargée qu'au premier clic.
    function signaler(demande) {
        return chargerFenetre("signaler", function () {
            return Boolean(window.PromptHubSignaler);
        }).then(function () {
            window.PromptHubSignaler.ouvrir(demande);
        }).catch(function () {
            window.alert("La fenêtre de signalement n'a pas pu se charger. Réessaie dans un instant.");
        });
    }

    // Un lien ou un bouton marqué data-signaler="autre" (et, au besoin, data-signaler-id et
    // data-signaler-titre) ouvre la même fenêtre.
    document.addEventListener("click", function (evenement) {
        const declencheur = evenement.target.closest("[data-signaler]");
        if (!declencheur) {
            return;
        }
        evenement.preventDefault();
        signaler({
            objet: declencheur.dataset.signaler,
            id: declencheur.dataset.signalerId ? Number(declencheur.dataset.signalerId) : null,
            titre: declencheur.dataset.signalerTitre || ""
        });
    });

    // ---------- 10. Démarrage ----------
    window.PromptHub = Object.assign(window.PromptHub || {}, {
        teinte: teinteDepuis,
        initiale: initiale,
        marquerPageActive: marquerPageActive,
        rafraichirNotifications: rafraichirNotifications,
        copieRestreinte: copieRestreinte,
        signaler: signaler
    });

    marquerPageActive();
    chargerCompte();

    // Les polices et la mise en page finissent de se calculer un instant après : on replace le trait.
    window.addEventListener("load", function () {
        placerIndicateurNav(lienNavActif());
    });
})();
