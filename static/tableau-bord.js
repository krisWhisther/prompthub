// ============================================================
// PromptHub - tableau-bord.js
// Les petits comportements des pages du tableau de bord (templates/tb_*.html) et des règles :
//   3. les dates en heure locale         6. le formulaire d'appel
//   4. le bouton « retour »              7. la fenêtre « Donne-nous ton avis »
//   5. la bannière qu'on peut masquer    8. le bouton « J'ai compris »
// Tout le contenu est déjà dans la page : ce script ne fait qu'améliorer, la page reste lisible sans lui.
// ============================================================

(function () {
    "use strict";

    // ---------- 1. Constantes ----------
    const FORMATS_DATE = {
        jour: new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" }),
        heure: new Intl.DateTimeFormat("fr-FR", { dateStyle: "long", timeStyle: "short" }),
        court: new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long" }),
    };
    const CLE_BANNIERE = "prompthub-tb-banniere";
    const URL_AVIS = "/api/tableau-de-bord/avis";

    // ---------- 2. Outils ----------
    // Envoie une requête POST en JSON et rend { ok, statut, donnees } sans jamais lever d'erreur.
    async function envoyer(adresse, corps) {
        try {
            const reponse = await fetch(adresse, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(corps || {}),
            });
            let donnees = {};
            try {
                donnees = await reponse.json();
            } catch (erreur) {
                donnees = {};
            }
            return { ok: reponse.ok, statut: reponse.status, donnees: donnees };
        } catch (erreur) {
            return { ok: false, statut: 0, donnees: { erreur: "Impossible de joindre le serveur. Vérifie ta connexion et réessaie." } };
        }
    }

    function lireStockage(cle) {
        try {
            return window.sessionStorage.getItem(cle);
        } catch (erreur) {
            return null;
        }
    }

    function ecrireStockage(cle, valeur) {
        try {
            window.sessionStorage.setItem(cle, valeur);
        } catch (erreur) {
            // Navigation privée ou stockage bloqué : la bannière reviendra à la prochaine visite, sans gravité.
        }
    }

    // ---------- 3. Les dates en heure locale ----------
    // Le serveur écrit les dates en heure universelle ; ici on les remplace par l'heure du téléphone ou de l'ordinateur.
    function dater() {
        document.querySelectorAll("time.tb-date[datetime]").forEach(function (balise) {
            const moment = new Date(balise.getAttribute("datetime"));
            if (Number.isNaN(moment.getTime())) {
                return;
            }
            const format = FORMATS_DATE[balise.dataset.format] || FORMATS_DATE.jour;
            balise.textContent = format.format(moment);
        });
    }

    // ---------- 4. Le bouton « retour » ----------
    // Si le membre vient d'une autre page du site (la notification, son profil...), on le ramène exactement là ;
    // sinon le lien normal (la page « parente ») fait son travail.
    function brancherRetour() {
        const retour = document.querySelector(".tb-retour");
        if (!retour) {
            return;
        }
        retour.addEventListener("click", function (evenement) {
            if (!document.referrer || window.history.length < 2) {
                return;
            }
            let precedent = null;
            try {
                precedent = new URL(document.referrer);
            } catch (erreur) {
                return;
            }
            if (precedent.origin !== window.location.origin || precedent.pathname === window.location.pathname) {
                return;
            }
            evenement.preventDefault();
            window.history.back();
        });
    }

    // ---------- 5. La bannière qu'on peut masquer ----------
    // On retient (pour cette visite du site) le nombre de problèmes déjà vus : un nouveau problème la fait revenir.
    function brancherBanniere() {
        const banniere = document.querySelector("[data-banniere]");
        if (!banniere) {
            return;
        }
        const total = banniere.dataset.banniere;
        if (lireStockage(CLE_BANNIERE) === total) {
            banniere.hidden = true;
            return;
        }
        const croix = banniere.querySelector("[data-fermer-banniere]");
        if (croix) {
            croix.addEventListener("click", function () {
                banniere.hidden = true;
                ecrireStockage(CLE_BANNIERE, total);
            });
        }
    }

    // ---------- 6. Le formulaire d'appel ----------
    function brancherAppel() {
        const formulaire = document.getElementById("tb-appel");
        if (!formulaire) {
            return;
        }
        const texte = document.getElementById("tb-appel-texte");
        const compte = document.getElementById("tb-appel-compte");
        const erreur = document.getElementById("tb-appel-erreur");
        const bouton = document.getElementById("tb-appel-envoyer");
        const minimum = Number(formulaire.dataset.min) || 1;
        const maximum = Number(formulaire.dataset.max) || 1000;
        let envoiEnCours = false;

        function longueur() {
            return texte.value.trim().length;
        }

        texte.addEventListener("input", function () {
            compte.textContent = String(texte.value.length);
            erreur.textContent = "";
        });

        formulaire.addEventListener("submit", async function (evenement) {
            evenement.preventDefault();
            if (envoiEnCours) {
                return;
            }
            if (longueur() < minimum || longueur() > maximum) {
                erreur.textContent = "Explique ta situation en " + minimum + " à " + maximum + " caractères.";
                texte.focus();
                return;
            }
            envoiEnCours = true;
            bouton.disabled = true;
            erreur.textContent = "";
            const reponse = await envoyer("/api/tableau-de-bord/sanction/" + formulaire.dataset.sanction + "/appel", { message: texte.value });
            if (reponse.ok) {
                window.location.replace("/tableau-de-bord/sanction/" + formulaire.dataset.sanction);
                return;
            }
            envoiEnCours = false;
            bouton.disabled = false;
            erreur.textContent = reponse.donnees.erreur || "Ta demande n'a pas pu être envoyée. Réessaie dans un instant.";
        });
    }

    // ---------- 7. La fenêtre « Donne-nous ton avis » ----------
    function brancherAvis() {
        const fenetre = document.getElementById("tb-avis");
        if (!fenetre) {
            return;
        }
        const formulaire = document.getElementById("tb-avis-formulaire");
        const commentaire = document.getElementById("tb-avis-commentaire");
        const erreur = document.getElementById("tb-avis-erreur");
        const envoyerBouton = formulaire.querySelector("button[type=submit]");
        const ouvreurs = document.querySelectorAll("[data-ouvrir-avis]");
        const fermeurs = fenetre.querySelectorAll("[data-fermer-avis]");
        let envoiEnCours = false;

        function ouvrir() {
            erreur.textContent = "";
            if (typeof fenetre.showModal === "function") {
                fenetre.showModal();
            } else {
                fenetre.setAttribute("open", "");
            }
        }

        function fermer() {
            if (typeof fenetre.close === "function") {
                fenetre.close();
            } else {
                fenetre.removeAttribute("open");
            }
        }

        ouvreurs.forEach(function (bouton) {
            bouton.addEventListener("click", ouvrir);
        });
        fermeurs.forEach(function (bouton) {
            bouton.addEventListener("click", fermer);
        });
        // Un clic sur le fond (hors de la boîte) ferme la fenêtre.
        fenetre.addEventListener("click", function (evenement) {
            if (evenement.target === fenetre) {
                fermer();
            }
        });

        formulaire.addEventListener("submit", async function (evenement) {
            evenement.preventDefault();
            if (envoiEnCours) {
                return;
            }
            const choix = formulaire.querySelector("input[name=note]:checked");
            if (!choix) {
                erreur.textContent = "Choisis une note de 1 à 5.";
                return;
            }
            envoiEnCours = true;
            envoyerBouton.disabled = true;
            erreur.textContent = "";
            const corps = { note: Number(choix.value), commentaire: commentaire.value };
            const reponse = await envoyer(URL_AVIS, corps);
            envoiEnCours = false;
            envoyerBouton.disabled = false;
            if (!reponse.ok) {
                erreur.textContent = reponse.donnees.erreur || "Ton avis n'a pas pu être envoyé. Réessaie dans un instant.";
                return;
            }
            formulaire.reset();
            fermer();
            ouvreurs.forEach(function (bouton) {
                bouton.disabled = true;
                bouton.textContent = "Merci pour ton avis";
            });
        });
    }

    // ---------- 8. Le bouton « J'ai compris » ----------
    function brancherCompris() {
        document.querySelectorAll("[data-compris]").forEach(function (bouton) {
            bouton.addEventListener("click", async function () {
                bouton.disabled = true;
                const reponse = await envoyer("/api/avertissement/" + bouton.dataset.compris + "/compris");
                if (reponse.ok) {
                    window.location.reload();
                    return;
                }
                bouton.disabled = false;
                const zone = bouton.closest(".tb-lecture");
                if (zone) {
                    let message = zone.querySelector(".tb-erreur");
                    if (!message) {
                        message = document.createElement("p");
                        message.className = "tb-erreur";
                        message.setAttribute("role", "alert");
                        zone.appendChild(message);
                    }
                    message.textContent = reponse.donnees.erreur || "Impossible d'enregistrer ta lecture. Réessaie dans un instant.";
                }
            });
        });
    }

    // ---------- 9. Démarrage ----------
    function demarrer() {
        dater();
        brancherRetour();
        brancherBanniere();
        brancherAppel();
        brancherAvis();
        brancherCompris();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", demarrer);
    } else {
        demarrer();
    }
})();