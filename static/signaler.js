// ============================================================
// PromptHub - signaler.js
// La fenêtre « Signaler » : un membre signale un prompt, un commentaire, un profil, un message,
// une conversation, un groupe ou « autre chose » à l'équipe. Elle est chargée par entete.js
// seulement quand elle doit s'ouvrir (window.PromptHub.signaler({ objet, id, titre })).
// Contenu : 1. constantes   2. fabrication   3. liste des règles   4. envoi   5. ouverture et fermeture
// ============================================================

(function () {
    "use strict";

    // ---------- 1. Constantes ----------
    const URL_MOTIFS = "/api/signalements/motifs";
    const URL_ENVOI = "/api/signalements";

    // Ce qu'on dit dans l'intitulé : « Signaler ce prompt », « Signaler ce groupe », etc.
    const INTITULES = {
        prompt: "Signaler ce prompt",
        video: "Signaler cette vidéo",
        commentaire: "Signaler ce commentaire",
        profil: "Signaler ce profil",
        message: "Signaler ce message",
        conversation: "Signaler cette conversation",
        groupe: "Signaler ce groupe",
        autre: "Signaler un problème"
    };

    let voile = null;
    let elements = null;
    let dernierFocus = null;
    let options = null;
    let motifs = null;
    let limites = { details_max: 500, details_min_autre: 10 };
    let envoiEnCours = false;
    let versionOuverture = 0;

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
        const titre = creer("h2", { id: "sig-titre" });
        const sousTitre = creer("p", { id: "sig-sous-titre", classe: "sig-sous-titre" });
        const croix = creer("button", { type: "button", classe: "sig-croix", "aria-label": "Fermer", texte: "×" });

        const liste = creer("div", { classe: "sig-liste", role: "radiogroup", "aria-labelledby": "sig-question" });
        const chargement = creer("p", { classe: "sig-chargement", texte: "Chargement des règles…" });
        liste.appendChild(chargement);

        const pseudo = creer("input", {
            type: "text",
            id: "sig-pseudo",
            classe: "sig-champ",
            maxlength: "60",
            autocomplete: "off",
            placeholder: "Pseudo du membre concerné (facultatif)"
        });
        const blocPseudo = creer("div", { classe: "sig-bloc-pseudo" }, [
            creer("label", { for: "sig-pseudo", classe: "sig-etiquette", texte: "Qui est concerné ?" }),
            pseudo
        ]);
        blocPseudo.hidden = true;

        const details = creer("textarea", { id: "sig-details", classe: "sig-champ sig-details", rows: "3" });
        const compteur = creer("span", { classe: "sig-compteur", "aria-hidden": "true" });
        const etiquetteDetails = creer("label", { for: "sig-details", classe: "sig-etiquette" });
        const blocDetails = creer("div", { classe: "sig-bloc-details" }, [
            etiquetteDetails,
            details,
            compteur
        ]);

        const note = creer("p", { classe: "sig-note" });
        const erreur = creer("p", { classe: "sig-erreur", role: "alert" });
        const annuler = creer("button", { type: "button", classe: "sig-bouton sig-secondaire", texte: "Annuler" });
        const envoyer = creer("button", { type: "submit", classe: "sig-bouton sig-principal", texte: "Envoyer le signalement" });

        const formulaire = creer("form", { classe: "sig-formulaire", novalidate: "novalidate" }, [
            creer("p", { id: "sig-question", classe: "sig-question", texte: "Quelle règle n'est pas respectée ?" }),
            liste,
            blocPseudo,
            blocDetails,
            note,
            erreur,
            creer("div", { classe: "sig-actions" }, [annuler, envoyer])
        ]);

        // Écran de remerciement, montré à la place du formulaire une fois le signalement envoyé.
        const merci = creer("div", { classe: "sig-merci" });
        const merciTexte = creer("p", { classe: "sig-merci-texte" });
        const merciLien = creer("a", { href: "/regles", classe: "sig-lien", texte: "Lire les règles de PromptHub" });
        const merciFermer = creer("button", { type: "button", classe: "sig-bouton sig-principal", texte: "Fermer" });
        merci.append(
            creer("span", { classe: "sig-merci-icone", "aria-hidden": "true", texte: "✓" }),
            merciTexte,
            merciLien,
            merciFermer
        );
        merci.hidden = true;

        const fenetre = creer("div", {
            classe: "sig-fenetre",
            role: "dialog",
            "aria-modal": "true",
            "aria-labelledby": "sig-titre",
            "aria-describedby": "sig-sous-titre"
        }, [croix, titre, sousTitre, formulaire, merci]);
        voile = creer("div", { classe: "sig-voile" }, [fenetre]);
        voile.hidden = true;

        elements = {
            fenetre: fenetre,
            titre: titre,
            sousTitre: sousTitre,
            formulaire: formulaire,
            liste: liste,
            blocPseudo: blocPseudo,
            pseudo: pseudo,
            etiquetteDetails: etiquetteDetails,
            details: details,
            compteur: compteur,
            note: note,
            erreur: erreur,
            envoyer: envoyer,
            merci: merci,
            merciTexte: merciTexte,
            merciFermer: merciFermer
        };

        croix.addEventListener("click", fermer);
        annuler.addEventListener("click", fermer);
        merciFermer.addEventListener("click", fermer);
        formulaire.addEventListener("submit", envoyerLeSignalement);
        details.addEventListener("input", majCompteur);
        liste.addEventListener("change", function () {
            elements.erreur.textContent = "";
        });
        // Un clic sur le fond (pas sur la fenêtre) ferme, sauf pendant l'envoi.
        voile.addEventListener("mousedown", function (evenement) {
            if (evenement.target === voile) {
                fermer();
            }
        });
        document.body.appendChild(voile);
    }

    // Écoutée sur tout le document tant que la fenêtre est ouverte : quand le bouton qu'on vient de cliquer
    // s'éteint pendant l'envoi, le focus tombe sur la page, et Échap doit fermer quand même.
    function surTouche(evenement) {
        if (evenement.key === "Escape") {
            evenement.preventDefault();
            fermer();
            return;
        }
        if (evenement.key !== "Tab") {
            return;
        }
        // Le focus reste dans la fenêtre.
        const focalisables = Array.prototype.filter.call(
            elements.fenetre.querySelectorAll("button, input, textarea, a[href]"),
            function (element) {
                return !element.disabled && element.offsetParent !== null;
            }
        );
        if (focalisables.length === 0) {
            return;
        }
        const premier = focalisables[0];
        const dernier = focalisables[focalisables.length - 1];
        if (!elements.fenetre.contains(document.activeElement)) {
            evenement.preventDefault();
            premier.focus();
        } else if (evenement.shiftKey && document.activeElement === premier) {
            evenement.preventDefault();
            dernier.focus();
        } else if (!evenement.shiftKey && document.activeElement === dernier) {
            evenement.preventDefault();
            premier.focus();
        }
    }

    // ---------- 3. Liste des règles ----------
    function dessinerMotifs() {
        elements.liste.textContent = "";
        motifs.forEach(function (motif, index) {
            const entree = creer("input", {
                type: "radio",
                name: "sig-motif",
                value: motif.cle,
                id: "sig-motif-" + index,
                classe: "sig-radio"
            });
            const etiquette = creer("label", { for: "sig-motif-" + index, classe: "sig-motif" }, [
                entree,
                creer("span", { classe: "sig-motif-texte" }, [
                    creer("span", { classe: "sig-motif-titre", texte: motif.libelle }),
                    creer("span", { classe: "sig-motif-resume", texte: motif.resume })
                ])
            ]);
            elements.liste.appendChild(etiquette);
        });
    }

    function motifChoisi() {
        const choisi = elements.liste.querySelector("input[name='sig-motif']:checked");
        return choisi ? choisi.value : "";
    }

    function majCompteur() {
        const taille = elements.details.value.length;
        elements.compteur.textContent = taille + " / " + limites.details_max;
        elements.compteur.classList.toggle("sig-compteur-plein", taille >= limites.details_max);
    }

    function charger() {
        if (motifs) {
            dessinerMotifs();
            return Promise.resolve();
        }
        return fetch(URL_MOTIFS, { credentials: "same-origin" }).then(function (reponse) {
            if (reponse.status === 401) {
                window.location.href = "/connexion";
                return null;
            }
            if (!reponse.ok) {
                throw new Error("Règles indisponibles");
            }
            return reponse.json();
        }).then(function (donnees) {
            if (!donnees) {
                return;
            }
            motifs = donnees.motifs || [];
            limites = {
                details_max: donnees.details_max || 500,
                details_min_autre: donnees.details_min_autre || 10
            };
            elements.details.maxLength = limites.details_max;
            dessinerMotifs();
        });
    }

    // ---------- 4. Envoi ----------
    function dire(texte) {
        elements.erreur.textContent = texte;
    }

    function envoyerLeSignalement(evenement) {
        evenement.preventDefault();
        if (envoiEnCours) {
            return;
        }
        const motif = motifChoisi();
        const details = elements.details.value.trim();
        if (!motif) {
            dire("Choisis la règle qui n'est pas respectée.");
            return;
        }
        if (options.objet === "autre" && details.length < limites.details_min_autre) {
            dire("Explique le problème en quelques mots (au moins " + limites.details_min_autre + " caractères).");
            elements.details.focus();
            return;
        }
        const corps = { objet: options.objet, motif: motif, details: details };
        if (options.objet === "autre") {
            corps.pseudo = elements.pseudo.value.trim();
        } else {
            corps.objet_id = options.id;
        }
        envoiEnCours = true;
        elements.envoyer.disabled = true;
        elements.envoyer.textContent = "Envoi…";
        dire("");
        fetch(URL_ENVOI, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(corps)
        }).then(function (reponse) {
            if (reponse.status === 401) {
                window.location.href = "/connexion";
                return null;
            }
            return reponse.json().catch(function () {
                return {};
            }).then(function (donnees) {
                return { ok: reponse.ok, donnees: donnees };
            });
        }).then(function (resultat) {
            if (!resultat) {
                return;
            }
            if (resultat.ok) {
                montrerMerci(resultat.donnees.message);
            } else {
                dire(resultat.donnees.erreur || "Le signalement n'a pas pu être envoyé. Réessaie dans un instant.");
            }
        }).catch(function () {
            dire("Le signalement n'a pas pu être envoyé. Vérifie ta connexion et réessaie.");
        }).then(function () {
            envoiEnCours = false;
            elements.envoyer.disabled = false;
            elements.envoyer.textContent = "Envoyer le signalement";
            // Après une erreur, le focus revient sur le bouton (il avait été perdu pendant l'envoi).
            if (!elements.formulaire.hidden && !voile.hidden) {
                elements.envoyer.focus();
            }
        });
    }

    function montrerMerci(message) {
        elements.formulaire.hidden = true;
        elements.sousTitre.hidden = true;
        elements.titre.textContent = "Merci";
        elements.merciTexte.textContent = message || "Ton signalement a été transmis à l'équipe de PromptHub.";
        elements.merci.hidden = false;
        elements.merciFermer.focus();
    }

    // ---------- 5. Ouverture et fermeture ----------
    function ouvrir(demande) {
        options = {
            objet: INTITULES[demande && demande.objet] ? demande.objet : "autre",
            id: demande ? demande.id : null,
            titre: demande && demande.titre ? String(demande.titre) : ""
        };
        if (voile === null) {
            construire();
        }
        const ouverture = ++versionOuverture;
        dernierFocus = document.activeElement;

        elements.formulaire.hidden = false;
        elements.sousTitre.hidden = false;
        elements.merci.hidden = true;
        elements.titre.textContent = INTITULES[options.objet];
        elements.sousTitre.textContent = options.objet === "autre"
            ? "Décris le problème : l'équipe de PromptHub le lira."
            : (options.titre ? "À propos de : " + options.titre : "L'équipe de PromptHub examinera ce signalement.");
        elements.blocPseudo.hidden = options.objet !== "autre";
        elements.pseudo.value = "";
        elements.details.value = "";
        elements.etiquetteDetails.textContent = options.objet === "autre"
            ? "Que s'est-il passé ?"
            : "Un détail à ajouter ? (facultatif)";
        elements.note.textContent = options.objet === "message" || options.objet === "conversation" || options.objet === "groupe"
            ? "Seuls les messages de cette conversation, jusqu'à maintenant, seront transmis à l'équipe. Personne d'autre ne les verra, et ton signalement reste confidentiel."
            : "Ton signalement reste confidentiel : la personne concernée ne saura pas que c'est toi.";
        elements.erreur.textContent = "";
        elements.envoyer.disabled = false;
        majCompteur();
        elements.liste.textContent = "";
        elements.liste.appendChild(creer("p", { classe: "sig-chargement", texte: "Chargement des règles…" }));

        voile.hidden = false;
        document.documentElement.classList.add("sig-ouverte");
        document.addEventListener("keydown", surTouche);
        elements.fenetre.scrollTop = 0;

        charger().then(function () {
            if (ouverture !== versionOuverture || voile.hidden) {
                return;
            }
            const premier = elements.liste.querySelector("input");
            if (premier) {
                premier.focus();
            }
        }).catch(function () {
            if (ouverture === versionOuverture) {
                elements.liste.textContent = "";
                elements.liste.appendChild(creer("p", { classe: "sig-chargement", texte: "Les règles n'ont pas pu être chargées. Ferme la fenêtre et réessaie." }));
            }
        });
    }

    function fermer() {
        if (voile === null || voile.hidden || envoiEnCours) {
            return;
        }
        voile.hidden = true;
        versionOuverture += 1;
        document.documentElement.classList.remove("sig-ouverte");
        document.removeEventListener("keydown", surTouche);
        if (dernierFocus && typeof dernierFocus.focus === "function" && document.contains(dernierFocus)) {
            dernierFocus.focus();
        }
        dernierFocus = null;
    }

    window.PromptHubSignaler = { ouvrir: ouvrir, fermer: fermer };
})();
