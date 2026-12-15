// ============================================================
// PromptHub - fenetre-avertissement.js
// La fenêtre « Avertissement » : un administrateur a adressé un avertissement au membre. Elle
// est chargée par entete.js seulement quand il y en a un, et ne se ferme qu'avec « J'ai compris »
// (pas de croix, la touche Échap et le clic à côté sont sans effet).
// Contenu : 1. constantes   2. fabrication   3. affichage d'un avertissement   4. accusé de lecture
// ============================================================

(function () {
    "use strict";

    // ---------- 1. Constantes ----------
    const URL_COMPRIS = function (identifiant) {
        return "/api/avertissement/" + identifiant + "/compris";
    };
    const FORMAT_DATE = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long", timeStyle: "short" });

    let voile = null;
    let elements = null;
    let dernierFocus = null;
    let courant = null;
    let suiteAApeler = null;
    let envoiEnCours = false;

    // ---------- 2. Fabrication ----------
    function creer(balise, proprietes, enfants) {
        const element = document.createElement(balise);
        Object.keys(proprietes || {}).forEach(function (nom) {
            if (nom === "texte") {
                element.textContent = proprietes[nom];
            } else if (nom === "classe") {
                element.className = proprietes[nom];
            } else {
                element.setAttribute(nom, proprietes[nom]);
            }
        });
        (enfants || []).forEach(function (enfant) {
            element.appendChild(enfant);
        });
        return element;
    }

    function construire() {
        const titre = creer("h2", { id: "avert-titre", texte: "Avertissement" });
        const intro = creer("p", { id: "avert-intro", classe: "avert-intro", texte: "Un administrateur de PromptHub t'a adressé un avertissement pour non-respect des règles du site." });
        const motif = creer("p", { classe: "avert-valeur" });
        const message = creer("p", { classe: "avert-valeur avert-message" });
        const date = creer("p", { classe: "avert-date" });
        const erreur = creer("p", { classe: "avert-erreur", role: "alert" });
        const bouton = creer("button", { type: "button", classe: "avert-bouton", texte: "J'ai compris" });
        const detail = creer("div", { classe: "avert-detail" }, [
            creer("p", { classe: "avert-etiquette", texte: "Motif" }),
            motif,
            creer("p", { classe: "avert-etiquette", texte: "Message de l'équipe" }),
            message
        ]);
        const fenetre = creer("div", {
            classe: "avert-fenetre",
            role: "alertdialog",
            "aria-modal": "true",
            "aria-labelledby": "avert-titre",
            "aria-describedby": "avert-intro"
        }, [
            creer("span", { classe: "avert-icone", "aria-hidden": "true", texte: "⚠" }),
            titre,
            intro,
            detail,
            date,
            creer("p", { classe: "avert-suite", texte: "Plusieurs avertissements peuvent conduire à la suspension de ton compte." }),
            erreur,
            bouton
        ]);
        voile = creer("div", { classe: "avert-voile" }, [fenetre]);
        voile.hidden = true;
        elements = { titre: titre, motif: motif, message: message, date: date, erreur: erreur, bouton: bouton };

        bouton.addEventListener("click", accuserLecture);
        // Impossible de s'échapper de la fenêtre : le seul bouton garde le focus (Tab) et Échap ne ferme rien.
        voile.addEventListener("keydown", function (evenement) {
            if (evenement.key === "Tab") {
                evenement.preventDefault();
                bouton.focus();
            } else if (evenement.key === "Escape") {
                evenement.preventDefault();
            }
        });
        document.body.appendChild(voile);
    }

    // ---------- 3. Affichage d'un avertissement ----------
    function afficher(avertissement) {
        courant = avertissement;
        elements.motif.textContent = avertissement.motif;
        elements.message.textContent = avertissement.message;
        const date = new Date(avertissement.cree_le);
        elements.date.textContent = Number.isNaN(date.getTime()) ? "" : "Envoyé le " + FORMAT_DATE.format(date);
        elements.erreur.textContent = "";
        elements.bouton.disabled = false;
        elements.bouton.focus();
    }

    function ouvrir(avertissement, apres) {
        suiteAApeler = typeof apres === "function" ? apres : null;
        if (voile === null) {
            construire();
        }
        if (voile.hidden) {
            dernierFocus = document.activeElement;
            voile.hidden = false;
            document.documentElement.classList.add("avert-ouverte");
        }
        afficher(avertissement);
    }

    function fermer() {
        voile.hidden = true;
        document.documentElement.classList.remove("avert-ouverte");
        if (dernierFocus && dernierFocus.focus) {
            dernierFocus.focus();
        }
        const suite = suiteAApeler;
        suiteAApeler = null;
        if (suite) {
            suite();
        }
    }

    // ---------- 4. Accusé de lecture ----------
    async function accuserLecture() {
        if (envoiEnCours || courant === null) {
            return;
        }
        envoiEnCours = true;
        elements.bouton.disabled = true;
        elements.erreur.textContent = "";
        try {
            const reponse = await fetch(URL_COMPRIS(courant.id), { method: "POST", credentials: "same-origin" });
            const donnees = await reponse.json().catch(function () {
                return {};
            });
            if (reponse.status === 404) {
                // Déjà lu (dans un autre onglet) : on passe à la suite.
                fermer();
                return;
            }
            if (!reponse.ok) {
                elements.erreur.textContent = donnees.erreur || "L'enregistrement a échoué. Réessaie dans un instant.";
                elements.bouton.disabled = false;
                return;
            }
            if (donnees.suivant) {
                afficher(donnees.suivant);
            } else {
                fermer();
            }
        } catch (problemeReseau) {
            elements.erreur.textContent = "Impossible de joindre le serveur. Vérifie ta connexion, puis réessaie.";
            elements.bouton.disabled = false;
        } finally {
            envoiEnCours = false;
        }
    }

    window.PromptHub = Object.assign(window.PromptHub || {}, { ouvrirFenetreAvertissement: ouvrir });
})();
