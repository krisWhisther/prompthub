// ============================================================
// PromptHub - fenetre-mot-de-passe.js
// La fenêtre « Changer mon mot de passe », chargée par entete.js seulement quand elle doit
// s'ouvrir. Trois façons de l'ouvrir (le paramètre « mode ») :
//   - "code"    : juste après une connexion avec le code reçu par e-mail ;
//   - "rappel"  : à la connexion suivante, si la personne n'a pas changé de mot de passe ;
//   - "reglage" : depuis Paramètres > Sécurité du compte.
// Contenu : 1. constantes   2. fabrication de la fenêtre   3. textes selon le mode
//           4. indices sous les champs   5. ouverture et fermeture   6. envoi au serveur
// ============================================================

(function () {
    "use strict";

    // ---------- 1. Constantes ----------
    const URL_CHANGER = "/api/mot-de-passe/changer";
    const URL_PLUS_TARD = "/api/mot-de-passe/plus-tard";
    const TEXTE_REGLE = "8 caractères minimum, avec une majuscule, un chiffre et un symbole";
    const TEXTE_DIFFERENTS = "Les mots de passe ne correspondent pas";
    const TEXTE_APPROUVE = "✅ Approuvé";
    const DUREE_APPROBATION = 1500;

    const TEXTES = {
        code: {
            titre: "Choisis un nouveau mot de passe",
            texte: "Tu t'es connecté avec le code reçu par e-mail. C'est le bon moment pour choisir un mot de passe "
                + "plus sûr et facile à retenir. Tu peux aussi le faire plus tard : menu, Paramètres et "
                + "confidentialité, puis Sécurité du compte.",
            secondaire: "Plus tard"
        },
        rappel: {
            titre: "Un mot de passe plus sûr ?",
            texte: "Tu as eu du mal à te connecter récemment : un e-mail de réinitialisation t'a été envoyé. "
                + "Profites-en pour choisir un mot de passe plus sûr et facile à retenir.",
            secondaire: "Plus tard"
        },
        reglage: {
            titre: "Changer mon mot de passe",
            texte: "",
            secondaire: "Annuler"
        }
    };

    // ---------- 2. Fabrication de la fenêtre ----------
    let voile = null;
    let elements = null;
    let modeActuel = "reglage";
    let dernierFocus = null;
    let minuteurMdp = null;
    let minuteurConfirmation = null;
    let envoiEnCours = false;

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

    // Un champ de mot de passe : étiquette, saisie, bouton afficher/masquer et indice.
    function creerChamp(identifiant, etiquette, autocompletion) {
        const saisie = creer("input", { type: "password", id: identifiant, autocomplete: autocompletion });
        const bascule = creer("button", { type: "button", classe: "mdp-bascule", texte: "Afficher" });
        bascule.addEventListener("click", function () {
            const visible = saisie.type === "text";
            saisie.type = visible ? "password" : "text";
            bascule.textContent = visible ? "Afficher" : "Masquer";
        });
        const indice = creer("small", { id: identifiant + "-indice", classe: "mdp-indice" });
        const conteneur = creer("div", { classe: "mdp-champ" }, [
            creer("label", { for: identifiant, texte: etiquette }),
            creer("div", { classe: "mdp-saisie" }, [saisie, bascule]),
            indice
        ]);
        return { conteneur: conteneur, saisie: saisie, indice: indice };
    }

    function construire() {
        const ancien = creerChamp("mdp-ancien", "Mot de passe actuel", "current-password");
        const nouveau = creerChamp("mdp-nouveau", "Nouveau mot de passe", "new-password");
        const confirmation = creerChamp("mdp-confirmation", "Confirme le nouveau mot de passe", "new-password");

        const titre = creer("h2", { id: "mdp-titre" });
        const texte = creer("p", { id: "mdp-texte", classe: "mdp-texte" });
        const aide = creer("p", { classe: "mdp-aide" });
        const message = creer("p", { classe: "mdp-message", role: "status" });
        const secondaire = creer("button", { type: "button", classe: "bouton bouton-discret" });
        const principal = creer("button", { type: "submit", classe: "bouton bouton-principal", texte: "Changer mon mot de passe" });

        const formulaire = creer("form", { novalidate: "" }, [
            ancien.conteneur,
            nouveau.conteneur,
            confirmation.conteneur,
            message,
            creer("div", { classe: "mdp-actions" }, [secondaire, principal])
        ]);

        const fenetre = creer(
            "div",
            { classe: "mdp-fenetre", role: "dialog", "aria-modal": "true", "aria-labelledby": "mdp-titre", "aria-describedby": "mdp-texte" },
            [titre, texte, aide, formulaire]
        );
        voile = creer("div", { classe: "mdp-voile" }, [fenetre]);
        voile.hidden = true;
        document.body.appendChild(voile);

        elements = {
            titre: titre,
            texte: texte,
            aide: aide,
            message: message,
            formulaire: formulaire,
            secondaire: secondaire,
            principal: principal,
            ancien: ancien,
            nouveau: nouveau,
            confirmation: confirmation
        };

        nouveau.saisie.addEventListener("input", function () {
            gererIndiceNouveau();
            gererIndiceConfirmation();
        });
        confirmation.saisie.addEventListener("input", gererIndiceConfirmation);
        formulaire.addEventListener("submit", envoyer);
        secondaire.addEventListener("click", refuser);
        document.addEventListener("keydown", surTouche);
    }

    // ---------- 3. Textes selon le mode ----------
    function preparerTextes(mode, ancienRequis) {
        const textes = TEXTES[mode] || TEXTES.reglage;
        elements.titre.textContent = textes.titre;
        elements.secondaire.textContent = textes.secondaire;
        elements.ancien.conteneur.hidden = !ancienRequis;

        let texte = textes.texte;
        let aide = "";
        if (mode === "reglage") {
            if (ancienRequis) {
                texte = "Saisis ton mot de passe actuel, puis choisis le nouveau.";
                aide = "Tu ne le connais plus ? Déconnecte-toi, puis utilise « Mot de passe oublié » sur la page de connexion.";
            } else {
                texte = "Tu t'es connecté avec un code : tu peux choisir un nouveau mot de passe sans saisir l'ancien.";
            }
        }
        elements.texte.textContent = texte;
        elements.aide.textContent = aide;
        elements.aide.hidden = aide === "";
    }

    // ---------- 4. Indices sous les champs ----------
    // Même principe que sur les pages d'inscription et de réinitialisation : « Approuvé » un
    // court instant, puis le message disparaît ; un champ vide n'est ni valide ni invalide.
    function motDePasseValide(valeur) {
        return valeur.length >= 8 && /[A-Z]/.test(valeur) && /[0-9]/.test(valeur) && /[^A-Za-z0-9]/.test(valeur);
    }

    function confirmationIdentique() {
        const valeur = elements.confirmation.saisie.value;
        return valeur !== "" && valeur === elements.nouveau.saisie.value;
    }

    function poserIndice(champ, texte, etat) {
        champ.indice.textContent = texte;
        champ.indice.className = etat ? "mdp-indice " + etat : "mdp-indice";
    }

    function gererIndiceNouveau() {
        window.clearTimeout(minuteurMdp);
        const champ = elements.nouveau;
        if (champ.saisie.value === "") {
            champ.saisie.classList.remove("valide", "invalide");
            poserIndice(champ, TEXTE_REGLE, "");
            return;
        }
        const valide = motDePasseValide(champ.saisie.value);
        champ.saisie.classList.toggle("valide", valide);
        champ.saisie.classList.toggle("invalide", !valide);
        if (!valide) {
            poserIndice(champ, TEXTE_REGLE, "erreur");
            return;
        }
        poserIndice(champ, TEXTE_APPROUVE, "ok");
        minuteurMdp = window.setTimeout(function () {
            poserIndice(champ, "", "");
        }, DUREE_APPROBATION);
    }

    function gererIndiceConfirmation() {
        window.clearTimeout(minuteurConfirmation);
        const champ = elements.confirmation;
        if (champ.saisie.value === "") {
            champ.saisie.classList.remove("valide", "invalide");
            poserIndice(champ, "", "");
            return;
        }
        const valide = confirmationIdentique();
        champ.saisie.classList.toggle("valide", valide);
        champ.saisie.classList.toggle("invalide", !valide);
        if (!valide) {
            poserIndice(champ, TEXTE_DIFFERENTS, "erreur");
            return;
        }
        poserIndice(champ, TEXTE_APPROUVE, "ok");
        minuteurConfirmation = window.setTimeout(function () {
            poserIndice(champ, "", "");
        }, DUREE_APPROBATION);
    }

    function marquerErreur(champ, texte) {
        champ.saisie.classList.remove("valide");
        champ.saisie.classList.add("invalide");
        poserIndice(champ, texte, "erreur");
    }

    function afficherMessage(texte, type) {
        elements.message.textContent = texte;
        elements.message.className = type ? "mdp-message " + type : "mdp-message";
    }

    // ---------- 5. Ouverture et fermeture ----------
    function remettreAZero() {
        window.clearTimeout(minuteurMdp);
        window.clearTimeout(minuteurConfirmation);
        elements.formulaire.reset();
        [elements.ancien, elements.nouveau, elements.confirmation].forEach(function (champ) {
            champ.saisie.type = "password";
            champ.saisie.classList.remove("valide", "invalide");
            poserIndice(champ, "", "");
        });
        Array.from(elements.formulaire.querySelectorAll(".mdp-bascule")).forEach(function (bascule) {
            bascule.textContent = "Afficher";
        });
        poserIndice(elements.nouveau, TEXTE_REGLE, "");
        afficherMessage("", "");
        elements.principal.disabled = false;
        elements.secondaire.disabled = false;
        envoiEnCours = false;
    }

    function ouvrir(mode, ancienRequis) {
        if (elements === null) {
            construire();
        }
        if (!voile.hidden) {
            return;
        }
        modeActuel = TEXTES[mode] ? mode : "reglage";
        remettreAZero();
        preparerTextes(modeActuel, ancienRequis !== false);
        dernierFocus = document.activeElement;
        voile.hidden = false;
        document.documentElement.classList.add("mdp-ouverte");
        const premier = ancienRequis !== false ? elements.ancien.saisie : elements.nouveau.saisie;
        window.setTimeout(function () {
            premier.focus();
        }, 50);
    }

    function fermer() {
        voile.hidden = true;
        document.documentElement.classList.remove("mdp-ouverte");
        if (dernierFocus && dernierFocus.focus) {
            dernierFocus.focus();
        }
        dernierFocus = null;
    }

    // « Plus tard » : le serveur retient qu'on ne veut pas la voir à chaque page ; « Annuler »
    // (depuis les paramètres) ferme simplement la fenêtre.
    async function refuser() {
        if (envoiEnCours) {
            return;
        }
        if (modeActuel !== "reglage") {
            try {
                await fetch(URL_PLUS_TARD, { method: "POST", credentials: "same-origin" });
            } catch (erreur) {
                // Pas grave : la fenêtre pourra se rouvrir sur la page suivante.
            }
        }
        fermer();
    }

    function elementsFocalisables() {
        return Array.from(voile.querySelectorAll("input, button")).filter(function (element) {
            return !element.disabled && !element.closest("[hidden]");
        });
    }

    function surTouche(evenement) {
        if (voile === null || voile.hidden) {
            return;
        }
        if (evenement.key === "Escape") {
            refuser();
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
    }

    // ---------- 6. Envoi au serveur ----------
    async function envoyer(evenement) {
        evenement.preventDefault();
        if (envoiEnCours) {
            return;
        }

        // Les messages « Approuvé » en cours d'effacement ne doivent pas écraser une erreur.
        window.clearTimeout(minuteurMdp);
        window.clearTimeout(minuteurConfirmation);

        const ancienVisible = !elements.ancien.conteneur.hidden;
        const ancienOk = !ancienVisible || elements.ancien.saisie.value !== "";
        const nouveauOk = motDePasseValide(elements.nouveau.saisie.value);
        const confirmationOk = confirmationIdentique();

        if (!ancienOk) {
            marquerErreur(elements.ancien, "Saisis ton mot de passe actuel");
        }
        if (!nouveauOk) {
            marquerErreur(elements.nouveau, TEXTE_REGLE);
        }
        if (!confirmationOk) {
            marquerErreur(elements.confirmation, TEXTE_DIFFERENTS);
        }
        if (!ancienOk || !nouveauOk || !confirmationOk) {
            afficherMessage("Corrige les champs en rouge avant de continuer.", "erreur");
            return;
        }

        envoiEnCours = true;
        elements.principal.disabled = true;
        afficherMessage("Mise à jour en cours...", "");

        try {
            const reponse = await fetch(URL_CHANGER, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    ancien: ancienVisible ? elements.ancien.saisie.value : "",
                    nouveau: elements.nouveau.saisie.value
                })
            });
            let donnees = null;
            try {
                donnees = await reponse.json();
            } catch (erreur) {
                donnees = null;
            }
            if (!reponse.ok) {
                throw new Error(donnees && donnees.erreur ? donnees.erreur : "Erreur " + reponse.status);
            }
            afficherMessage("Mot de passe changé ✅", "ok");
            elements.secondaire.disabled = true;
            window.setTimeout(fermer, 1400);
        } catch (erreur) {
            envoiEnCours = false;
            elements.principal.disabled = false;
            afficherMessage(erreur.message, "erreur");
        }
    }

    window.PromptHub = Object.assign(window.PromptHub || {}, { ouvrirFenetreMotDePasse: ouvrir });
})();
