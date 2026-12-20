// ============================================================
// PromptHub - admin-moderation.js
// Les sanctions, vues de la tour de contrôle : le panneau « Modération » de la fiche d'un
// membre, les pastilles de la liste des membres et la file des demandes d'examen.
// Chargé après admin.js, qui lui prête ses petits outils (window.PromptHubAdmin) et appelle
// window.ModerationAdmin.surLaFiche et .surLaListe.
// Sanctions disponibles : avertir, suspendre, restreindre (retirer des fonctionnalités), retirer un
// contenu (prompt ou vidéo), bannir. Accepter un appel lève la sanction mais ne remet jamais un
// contenu en ligne ; pour une restriction, on choisit les fonctionnalités rendues.
// Le même panneau sert aussi sous un signalement (voir admin-signalements.js, qui l'appelle par
// window.ModerationAdmin.monter) : la sanction décidée est alors liée au signalement.
// Contenu : 1. outils   2. envois au serveur   3. fenêtre de confirmation   4. panneau de la
// fiche   5. branchement sur la fiche   6. liste des membres   7. pastille du menu
// ============================================================

(function () {
    "use strict";

    const outils = window.PromptHubAdmin;
    if (!outils) {
        return;
    }
    const el = outils.el;
    const ajouter = outils.ajouter;
    const vider = outils.vider;
    const ilYa = outils.ilYa;
    const dateComplete = outils.dateComplete;
    const avatar = outils.avatar;

    // ============================================================
    // 1. Outils
    // ============================================================
    const NOMS_SANCTIONS = {
        avertissement: "Avertissement",
        suspension: "Suspension",
        restriction: "Restriction",
        suppression: "Contenu supprimé",
        bannissement: "Bannissement"
    };
    const TONS_SANCTIONS = { avertissement: "attention", suspension: "attention", restriction: "attention", suppression: "alerte", bannissement: "alerte" };
    const DUREES = [["24h", "24 heures"], ["7j", "7 jours"], ["30j", "30 jours"], ["indefinie", "Sans date de fin"]];
    // La zone où s'affiche la file des demandes d'examen (voir surLaListe) : { zone, allerMembre }.
    let fileCourante = null;

    function badge(texte, ton) {
        return el("span", { classe: "adm-badge", "data-ton": ton }, texte);
    }

    function date(texte) {
        return el("span", { title: dateComplete(texte) }, ilYa(texte));
    }

    // ============================================================
    // 2. Envois au serveur
    // ============================================================
    // Renvoie { ok, donnees, erreur } : jamais d'exception, pour que chaque fenêtre affiche
    // simplement le message.
    async function envoyer(adresse, corps) {
        let reponse;
        try {
            reponse = await fetch(adresse, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json", Accept: "application/json" },
                body: JSON.stringify(corps || {})
            });
        } catch (erreur) {
            return { ok: false, erreur: "Impossible de joindre le serveur. Vérifie qu'il tourne, puis réessaie." };
        }
        let donnees = {};
        try {
            donnees = await reponse.json();
        } catch (erreur) {
            donnees = {};
        }
        if (reponse.ok) {
            return { ok: true, donnees: donnees };
        }
        if (reponse.status === 401 || (reponse.status === 404 && !donnees.erreur)) {
            return { ok: false, erreur: "Ta session a expiré. Recharge la page et reconnecte-toi." };
        }
        return { ok: false, statut: reponse.status, erreur: donnees.erreur || "Erreur " + reponse.status };
    }

    async function lire(adresse) {
        const reponse = await fetch(adresse, { credentials: "same-origin", headers: { Accept: "application/json" } });
        if (!reponse.ok) {
            throw new Error("Erreur " + reponse.status);
        }
        return reponse.json();
    }

    // ============================================================
    // 3. La fenêtre de confirmation
    // ============================================================
    // options : titre, intro (texte ou nœud), champs [...], bouton, ton ("danger" ou rien),
    // envoyer(valeurs) -> Promise<{ ok, erreur }>, apres(donnees) quand c'est fait.
    // Un champ : { nom, type: "select" | "textarea" | "texte" | "mot-de-passe", libelle, aide,
    // options [[valeur, libellé]], valeur (choix ou texte de départ), cochees, min, max, attendu (texte à retaper) }.
    function ouvrirFenetre(options) {
        const dialogue = el("dialog", { classe: "adm-fenetre", "aria-labelledby": "adm-fenetre-titre" });
        const erreur = el("p", { classe: "adm-fenetre-erreur", role: "alert" });
        const champs = {};
        const lignes = [];

        (options.champs || []).forEach(function (champ, index) {
            const identifiant = "adm-champ-" + champ.nom + "-" + index;
            let saisie;
            if (champ.type === "select") {
                saisie = el("select", { classe: "adm-champ", id: identifiant, name: champ.nom }, champ.options.map(function (choix) {
                    return el("option", { value: choix[0] }, choix[1]);
                }));
                saisie.value = champ.valeur || champ.options[0][0];
            } else if (champ.type === "cases") {
                // Un groupe de cases à cocher : sa valeur est la liste des cases cochées.
                saisie = el("div", { classe: "adm-cases", role: "group", "aria-labelledby": identifiant + "-libelle", id: identifiant }, champ.options.map(function (choix, rang) {
                    const identifiantCase = identifiant + "-" + rang;
                    const caseACocher = el("input", { type: "checkbox", id: identifiantCase, value: choix[0] });
                    caseACocher.checked = champ.cochees ? champ.cochees.indexOf(choix[0]) !== -1 : false;
                    return el("label", { classe: "adm-case", for: identifiantCase }, [caseACocher, el("span", null, choix[1])]);
                }));
                Object.defineProperty(saisie, "value", {
                    get: function () {
                        return Array.prototype.filter.call(saisie.querySelectorAll("input"), function (caseACocher) {
                            return caseACocher.checked;
                        }).map(function (caseACocher) {
                            return caseACocher.value;
                        });
                    }
                });
            } else if (champ.type === "textarea") {
                saisie = el("textarea", { classe: "adm-champ adm-fenetre-texte", id: identifiant, name: champ.nom, rows: "4", maxlength: String(champ.max || 500), placeholder: champ.placeholder || "" });
                if (champ.valeur) {
                    // Un texte déjà écrit que l'administrateur peut modifier (par exemple un modèle de message).
                    saisie.value = champ.valeur;
                }
            } else {
                saisie = el("input", {
                    classe: "adm-champ",
                    id: identifiant,
                    name: champ.nom,
                    type: champ.type === "mot-de-passe" ? "password" : "text",
                    autocomplete: champ.type === "mot-de-passe" ? "current-password" : "off",
                    autocapitalize: "off",
                    spellcheck: "false",
                    placeholder: champ.placeholder || ""
                });
            }
            champs[champ.nom] = saisie;
            saisie.addEventListener("input", function () {
                erreur.textContent = "";
            });
            const compteur = champ.type === "textarea" ? el("span", { classe: "adm-doux adm-fenetre-compteur", "aria-hidden": "true" }) : null;
            if (compteur) {
                const majCompteur = function () {
                    compteur.textContent = saisie.value.trim().length + " / " + (champ.max || 500);
                };
                saisie.addEventListener("input", majCompteur);
                majCompteur();
            }
            lignes.push(el("div", { classe: "adm-fenetre-ligne" }, [
                champ.type === "cases" ? el("span", { classe: "adm-fenetre-libelle", id: identifiant + "-libelle" }, champ.libelle) : el("label", { for: identifiant }, champ.libelle),
                saisie,
                champ.aide || compteur ? el("div", { classe: "adm-fenetre-sous" }, [champ.aide ? el("span", { classe: "adm-doux" }, champ.aide) : null, compteur]) : null
            ]));
        });

        const annuler = el("button", { classe: "adm-bouton adm-bouton-discret", type: "button" }, "Annuler");
        const valider = el("button", { classe: "adm-bouton" + (options.ton === "danger" ? " adm-bouton-danger" : ""), type: "submit" }, options.bouton);
        const formulaire = el("form", { classe: "adm-fenetre-corps", novalidate: true }, [
            el("h2", { id: "adm-fenetre-titre", classe: "adm-fenetre-titre" }, options.titre),
            options.intro ? el("div", { classe: "adm-fenetre-intro" }, options.intro) : null,
            lignes,
            erreur,
            el("div", { classe: "adm-fenetre-actions" }, [annuler, valider])
        ]);
        ajouter(dialogue, formulaire);

        // Le bouton de validation reste éteint tant qu'il faut retaper un texte.
        function verifierAttendus() {
            const manque = (options.champs || []).some(function (champ) {
                return champ.attendu !== undefined && champs[champ.nom].value !== champ.attendu;
            });
            valider.disabled = manque;
        }
        (options.champs || []).forEach(function (champ) {
            if (champ.attendu !== undefined) {
                champs[champ.nom].addEventListener("input", verifierAttendus);
            }
        });
        verifierAttendus();

        function fermer() {
            if (dialogue.open) {
                dialogue.close();
            }
            if (dialogue.parentNode) {
                dialogue.parentNode.removeChild(dialogue);
            }
        }

        let enCours = false;
        annuler.addEventListener("click", fermer);
        // Un clic sur le fond (et non dans la fenêtre) ferme, sauf pendant un envoi.
        dialogue.addEventListener("click", function (evenement) {
            if (evenement.target === dialogue && !enCours) {
                fermer();
            }
        });
        dialogue.addEventListener("cancel", function (evenement) {
            if (enCours) {
                evenement.preventDefault();
            }
        });
        dialogue.addEventListener("close", function () {
            if (dialogue.parentNode) {
                dialogue.parentNode.removeChild(dialogue);
            }
        });

        formulaire.addEventListener("submit", async function (evenement) {
            evenement.preventDefault();
            if (enCours) {
                return;
            }
            const valeurs = {};
            Object.keys(champs).forEach(function (nom) {
                valeurs[nom] = champs[nom].value;
            });
            const probleme = options.controler ? options.controler(valeurs) : "";
            if (probleme) {
                erreur.textContent = probleme;
                return;
            }
            erreur.textContent = "";
            enCours = true;
            valider.disabled = true;
            annuler.disabled = true;
            const texteBouton = valider.textContent;
            valider.textContent = "Un instant…";
            const resultat = await options.envoyer(valeurs);
            enCours = false;
            annuler.disabled = false;
            valider.textContent = texteBouton;
            if (resultat.ok) {
                fermer();
                if (options.apres) {
                    options.apres(resultat.donnees);
                }
                return;
            }
            erreur.textContent = resultat.erreur;
            verifierAttendus();
            // Mot de passe refusé : on le vide et on le redemande.
            if (champs.mot_de_passe && (resultat.statut === 403 || resultat.statut === 429)) {
                champs.mot_de_passe.value = "";
                champs.mot_de_passe.focus();
            }
        });

        document.body.appendChild(dialogue);
        dialogue.showModal();
        const premier = (options.champs || []).length ? champs[options.champs[0].nom] : annuler;
        premier.focus();
        return { fermer: fermer };
    }

    function champMotDePasse(aide) {
        return { nom: "mot_de_passe", type: "mot-de-passe", libelle: "Ton mot de passe PromptHub", aide: aide || "Demandé pour confirmer que c'est bien toi." };
    }

    function controleMotDePasse(valeurs) {
        return valeurs.mot_de_passe ? "" : "Saisis ton mot de passe pour confirmer.";
    }

    // ============================================================
    // 4. Le panneau de la fiche d'un membre
    // ============================================================
    // conteneur : l'élément à remplir ; membre : la ligne de la fiche (id, nom_utilisateur,
    // role...) ; rappels : { recharger() (la fiche entière), retourListe(), surEtat(statut) }.
    function monter(conteneur, membre, rappels) {
        let actif = true;
        let donnees = null;
        let retour = "";

        const prenom = membre.nom_utilisateur;
        // Monté sous un signalement (admin-signalements.js) : rappels.signalement = { id, contenu }.
        // Les sanctions décidées ici sont alors rattachées à ce signalement, qui se clôt tout seul.
        const signalement = rappels && rappels.signalement ? rappels.signalement : null;

        async function charger() {
            try {
                donnees = await lire("/api/admin/membres/" + membre.id + "/moderation");
            } catch (erreur) {
                if (!actif) {
                    return;
                }
                vider(conteneur);
                ajouter(conteneur, el("section", { classe: "adm-panneau" }, [
                    el("div", { classe: "adm-panneau-tete" }, el("h2", { classe: "adm-panneau-titre" }, "Modération")),
                    el("p", { classe: "adm-erreur" }, "Impossible de charger les sanctions de ce membre."),
                    el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", onclick: charger }, "Réessayer")
                ]));
                return;
            }
            if (!actif) {
                return;
            }
            if (rappels && rappels.surEtat) {
                rappels.surEtat(donnees.statut);
            }
            dessiner();
        }

        function actualiser(message) {
            retour = message || "";
            charger();
            // Sous un signalement : la page du signalement met à jour son état (traité, actions notées).
            if (rappels && rappels.apresAction) {
                rappels.apresAction();
            }
        }

        // ---------- Les actions ----------
        function avertir() {
            fenetreSanction("avertissement");
        }

        function libelleFonction(cle) {
            const trouvee = donnees.fonctions.filter(function (fonction) {
                return fonction.cle === cle;
            })[0];
            return trouvee ? trouvee.libelle : cle;
        }

        function fenetreSanction(type) {
            const avecDuree = type === "suspension" || type === "restriction";
            const champs = [
                {
                    nom: "motif",
                    type: "select",
                    libelle: "Motif",
                    options: [["", "Choisis un motif…"]].concat(donnees.motifs.map(function (motif) {
                        return [motif.cle, motif.libelle];
                    }))
                }
            ];
            if (type === "restriction") {
                champs.push({
                    nom: "fonctions",
                    type: "cases",
                    libelle: "Fonctionnalités à retirer",
                    options: donnees.fonctions.map(function (fonction) {
                        return [fonction.cle, fonction.libelle];
                    })
                });
            }
            if (avecDuree) {
                champs.push({ nom: "duree", type: "select", libelle: "Durée", options: DUREES, valeur: type === "restriction" ? "7j" : "24h" });
            }
            champs.push({
                nom: "message",
                type: "textarea",
                libelle: "Message pour le membre",
                aide: "Il le lira tel quel (et le recevra par e-mail s'il a une adresse).",
                max: donnees.limites.message[1],
                placeholder: "Explique simplement ce qui n'a pas été respecté."
            });
            if (type !== "avertissement") {
                champs.push(champMotDePasse());
            }
            const intros = {
                avertissement: "Le membre verra une fenêtre à sa prochaine visite et devra cliquer sur « J'ai compris ». Il reçoit aussi une notification. Aucun mot de passe n'est demandé.",
                suspension: "Le membre ne pourra plus rien faire sur le site jusqu'à la fin de la suspension, et ses connexions en direct sont coupées. Il pourra demander un examen.",
                restriction: "Le membre garde l'accès au site, mais perd les fonctionnalités cochées jusqu'à la fin de la restriction. Il voit le détail dans son tableau de bord et peut faire appel.",
                bannissement: "Son e-mail (avec ses variantes) et son compte de réseau social ne pourront plus servir à créer un compte. Seul le propriétaire peut lever un bannissement."
            };
            const noms = { avertissement: "Envoyer un avertissement à ", suspension: "Suspendre ", restriction: "Restreindre le compte de ", bannissement: "Bannir " };
            const boutons = { avertissement: "Envoyer l'avertissement", suspension: "Suspendre le compte", restriction: "Restreindre le compte", bannissement: "Bannir définitivement" };
            ouvrirFenetre({
                titre: noms[type] + prenom,
                intro: intros[type],
                champs: champs,
                bouton: boutons[type],
                ton: type === "avertissement" ? "" : "danger",
                controler: function (valeurs) {
                    if (!valeurs.motif) {
                        return "Choisis un motif.";
                    }
                    if (type === "restriction" && !valeurs.fonctions.length) {
                        return "Coche au moins une fonctionnalité à retirer.";
                    }
                    const taille = valeurs.message.trim().length;
                    if (taille < donnees.limites.message[0] || taille > donnees.limites.message[1]) {
                        return "Écris un message de " + donnees.limites.message[0] + " à " + donnees.limites.message[1] + " caractères.";
                    }
                    return type === "avertissement" ? "" : controleMotDePasse(valeurs);
                },
                envoyer: function (valeurs) {
                    const corps = { type: type, motif: valeurs.motif, message: valeurs.message.trim() };
                    if (avecDuree) {
                        corps.duree = valeurs.duree;
                    }
                    if (type === "restriction") {
                        corps.fonctions = valeurs.fonctions;
                    }
                    if (type !== "avertissement") {
                        corps.mot_de_passe = valeurs.mot_de_passe;
                    }
                    if (signalement) {
                        corps.signalement_id = signalement.id;
                    }
                    return envoyer("/api/admin/membres/" + membre.id + "/sanction", corps);
                },
                apres: function (reponse) {
                    const mail = reponse.sanction && reponse.sanction.email_envoye === 0 ? " L'e-mail n'a pas pu partir : le membre le verra à sa prochaine visite." : "";
                    const faits = { avertissement: "Avertissement envoyé à ", suspension: "Compte suspendu : ", restriction: "Compte restreint : ", bannissement: "Compte banni : " };
                    actualiser(faits[type] + prenom + "." + mail);
                }
            });
        }

        async function retirerContenu() {
            let contenus;
            try {
                contenus = await lire("/api/admin/membres/" + membre.id + "/contenus");
            } catch (erreur) {
                actualiser("Impossible de charger les contenus de " + prenom + ". Réessaie dans un instant.");
                return;
            }
            const options = [["", "Choisis un contenu…"]];
            contenus.prompts.forEach(function (prompt) {
                options.push(["prompt:" + prompt.id, "Prompt · " + prompt.titre]);
            });
            contenus.videos.forEach(function (video) {
                options.push(["video:" + video.id, "Vidéo · " + video.titre]);
            });
            if (options.length === 1) {
                actualiser(prenom + " n'a publié ni prompt ni vidéo.");
                return;
            }
            // Depuis un signalement de prompt ou de vidéo : le contenu signalé est déjà choisi.
            const contenuSignale = signalement && signalement.contenu ? signalement.contenu.objet + ":" + signalement.contenu.id : "";
            ouvrirFenetre({
                titre: "Retirer un contenu de " + prenom,
                intro: el("div", null, [
                    el("p", null, "Le contenu est supprimé tout de suite. Une copie reste visible par le membre dans son tableau de bord, avec la règle concernée."),
                    el("p", null, "Si le membre fait appel et que tu acceptes, seule la sanction est levée : le contenu n'est jamais remis en ligne.")
                ]),
                champs: [
                    { nom: "contenu", type: "select", libelle: "Contenu à supprimer", options: options, valeur: contenuSignale },
                    {
                        nom: "motif",
                        type: "select",
                        libelle: "Motif",
                        options: [["", "Choisis un motif…"]].concat(donnees.motifs.map(function (motif) {
                            return [motif.cle, motif.libelle];
                        }))
                    },
                    {
                        nom: "message",
                        type: "textarea",
                        libelle: "Message pour le membre",
                        aide: "Il le lira tel quel (et le recevra par e-mail s'il a une adresse).",
                        max: donnees.limites.message[1],
                        placeholder: "Explique simplement pourquoi ce contenu ne respecte pas la règle."
                    },
                    champMotDePasse()
                ],
                bouton: "Supprimer le contenu",
                ton: "danger",
                controler: function (valeurs) {
                    if (!valeurs.contenu) {
                        return "Choisis le contenu à supprimer.";
                    }
                    if (!valeurs.motif) {
                        return "Choisis un motif.";
                    }
                    const taille = valeurs.message.trim().length;
                    if (taille < donnees.limites.message[0] || taille > donnees.limites.message[1]) {
                        return "Écris un message de " + donnees.limites.message[0] + " à " + donnees.limites.message[1] + " caractères.";
                    }
                    return controleMotDePasse(valeurs);
                },
                envoyer: function (valeurs) {
                    const morceaux = valeurs.contenu.split(":");
                    const corps = {
                        objet: morceaux[0],
                        contenu_id: Number(morceaux[1]),
                        motif: valeurs.motif,
                        message: valeurs.message.trim(),
                        mot_de_passe: valeurs.mot_de_passe
                    };
                    if (signalement) {
                        corps.signalement_id = signalement.id;
                    }
                    return envoyer("/api/admin/membres/" + membre.id + "/contenu/retirer", corps);
                },
                apres: function () {
                    actualiser("Contenu supprimé. " + prenom + " a été prévenu et peut faire appel.");
                }
            });
        }

        function lever(sanction) {
            const actionLever = {
                avertissement: "Retirer l'avertissement",
                bannissement: "Lever le bannissement",
                restriction: "Lever la restriction",
                suppression: "Lever la sanction"
            }[sanction.type] || "Lever la suspension";
            let intro = prenom + " pourra de nouveau utiliser le site tout de suite.";
            if (sanction.type === "avertissement") {
                intro = "L'avertissement disparaît de ce que voit le membre (s'il ne l'a pas encore lu, il ne s'affichera pas). Il reste dans l'historique ci-dessous.";
            } else if (sanction.type === "bannissement") {
                intro += " Ses adresses sont débloquées pour l'inscription.";
            } else if (sanction.type === "restriction") {
                intro = prenom + " retrouve toutes les fonctionnalités retirées, tout de suite.";
            } else if (sanction.type === "suppression") {
                intro = "La sanction est levée, mais le contenu supprimé n'est pas remis en ligne.";
            }
            ouvrirFenetre({
                titre: actionLever,
                intro: intro,
                champs: [champMotDePasse()],
                bouton: actionLever,
                controler: controleMotDePasse,
                envoyer: function (valeurs) {
                    return envoyer("/api/admin/membres/" + membre.id + "/lever", { sanction_id: sanction.id, mot_de_passe: valeurs.mot_de_passe });
                },
                apres: function () {
                    actualiser(sanction.type === "avertissement" ? "Avertissement retiré." : "Sanction levée pour " + prenom + ".");
                }
            });
        }

        function decider(examen, decision) {
            const accepter = decision === "accepter";
            const champs = [{
                nom: "reponse",
                type: "textarea",
                libelle: "Réponse au membre (facultatif)",
                max: donnees.limites.reponse,
                placeholder: accepter ? "Ex. : Merci pour ces précisions, ta sanction est levée." : "Ex. : Les éléments donnés ne suffisent pas pour lever la sanction."
            }];
            const sanction = examen.sanction || { type: "suspension", fonctions: [] };
            const restriction = sanction.type === "restriction" && sanction.fonctions.length > 0;
            if (accepter && restriction) {
                champs.unshift({
                    nom: "rendues",
                    type: "cases",
                    libelle: "Fonctionnalités à rendre au membre",
                    options: sanction.fonctions.map(function (cle) {
                        return [cle, libelleFonction(cle)];
                    }),
                    cochees: sanction.fonctions,
                    aide: "Celles que tu ne coches pas restent restreintes."
                });
            }
            if (accepter) {
                champs.push(champMotDePasse());
            }
            const maintenue = { suspension: "La suspension", restriction: "La restriction", suppression: "La sanction", avertissement: "L'avertissement", bannissement: "Le bannissement" }[sanction.type] || "La sanction";
            let introAccepter = maintenue + " est levée immédiatement et le membre est prévenu par e-mail s'il en a un.";
            if (restriction) {
                introAccepter = "Tu choisis quelles fonctionnalités sont rendues. Si tu les rends toutes, la restriction est levée ; sinon elle continue pour les autres.";
            } else if (sanction.type === "suppression") {
                introAccepter = "La sanction est levée, mais le contenu supprimé n'est pas remis en ligne : s'il enfreint vraiment la règle, il reste supprimé.";
            }
            ouvrirFenetre({
                titre: accepter ? "Accepter la demande de " + prenom : "Refuser la demande de " + prenom,
                intro: accepter
                    ? introAccepter
                    : maintenue + " est maintenue. Le membre verra ta réponse et pourra refaire une demande après 24 heures.",
                champs: champs,
                bouton: accepter ? (restriction ? "Accepter la demande" : "Accepter et lever la sanction") : "Refuser la demande",
                ton: accepter ? "" : "danger",
                controler: accepter
                    ? function (valeurs) {
                        if (restriction && !valeurs.rendues.length) {
                            return "Coche au moins une fonctionnalité à rendre, ou refuse la demande.";
                        }
                        return controleMotDePasse(valeurs);
                    }
                    : null,
                envoyer: function (valeurs) {
                    const corps = { decision: decision };
                    if (valeurs.reponse.trim()) {
                        corps.reponse = valeurs.reponse.trim();
                    }
                    if (accepter) {
                        corps.mot_de_passe = valeurs.mot_de_passe;
                        if (restriction) {
                            corps.rendues = valeurs.rendues;
                        }
                    }
                    return envoyer("/api/admin/examens/" + examen.id + "/decision", corps);
                },
                apres: function () {
                    actualiser(accepter ? "Demande acceptée : " + maintenue.toLowerCase() + " est levée (ou allégée)." : "Demande refusée : " + maintenue.toLowerCase() + " est maintenue.");
                    majCompteurExamens();
                }
            });
        }

        function changerRole(nommer) {
            ouvrirFenetre({
                titre: nommer ? "Nommer " + prenom + " administrateur" : "Retirer les droits d'administrateur à " + prenom,
                intro: nommer
                    ? prenom + " aura accès à la tour de contrôle. Côté sanctions, il pourra avertir et suspendre les membres, mais ni les bannir, ni supprimer un compte, ni nommer d'autres administrateurs."
                    : prenom + " redevient un membre ordinaire. Sa connexion à la tour de contrôle est coupée.",
                champs: [champMotDePasse()],
                bouton: nommer ? "Nommer administrateur" : "Retirer ses droits",
                ton: nommer ? "" : "danger",
                controler: controleMotDePasse,
                envoyer: function (valeurs) {
                    return envoyer("/api/admin/membres/" + membre.id + "/role", { admin: nommer, mot_de_passe: valeurs.mot_de_passe });
                },
                apres: function () {
                    // Le rôle apparaît aussi dans l'en-tête de la fiche : on la recharge en entier.
                    if (rappels && rappels.recharger) {
                        rappels.recharger();
                    } else {
                        actualiser(nommer ? prenom + " est administrateur." : prenom + " n'est plus administrateur.");
                    }
                }
            });
        }

        function supprimer() {
            ouvrirFenetre({
                titre: "Supprimer le compte de " + prenom,
                intro: el("div", null, [
                    el("p", null, "Le compte est fermé tout de suite : " + prenom + " ne peut plus rien faire sur le site. Ses données (commentaires, favoris, notes, conversations privées, messages de groupe, profil, vidéos) sont effacées du site. Ses prompts restent dans la bibliothèque, sans auteur."),
                    el("p", null, "Une archive de ses données est préparée, et un lien pour la télécharger lui est envoyé par e-mail s'il en a un. Il peut aussi la télécharger en se connectant. Au bout de 30 jours, le compte et l'archive sont effacés définitivement : cette étape est irréversible."),
                    el("p", null, "Son e-mail ne redevient libre qu'à ce moment-là. Pour l'empêcher de se réinscrire, bannis-le plutôt.")
                ]),
                champs: [
                    { nom: "confirmation", type: "texte", libelle: "Retape son pseudo : " + prenom, attendu: prenom },
                    champMotDePasse()
                ],
                bouton: "Fermer le compte",
                ton: "danger",
                controler: controleMotDePasse,
                envoyer: function (valeurs) {
                    return envoyer("/api/admin/membres/" + membre.id + "/supprimer", { confirmation: valeurs.confirmation, mot_de_passe: valeurs.mot_de_passe });
                },
                apres: function (resultat) {
                    let phrase = "Compte fermé. Effacement définitif le " + dateComplete(resultat.purge_le) + ". ";
                    if (resultat.email === 1) {
                        phrase += "Le lien pour télécharger ses données a été envoyé par e-mail.";
                    } else if (resultat.email === 0) {
                        phrase += "L'e-mail n'a pas pu partir : utilise « Renvoyer le lien » plus tard. Il peut aussi télécharger ses données en se connectant.";
                    } else {
                        phrase += "Il n'a pas d'adresse e-mail : il pourra télécharger ses données en se connectant.";
                    }
                    actualiser(phrase);
                }
            });
        }

        // Un compte fermé (« En suppression ») : renvoyer le lien par e-mail, ou tout effacer sans attendre les 30 jours.
        function renvoyerLien() {
            ouvrirFenetre({
                titre: "Renvoyer le lien à " + prenom,
                intro: "Un nouveau lien pour télécharger ses données est envoyé par e-mail. L'ancien lien cesse de fonctionner.",
                champs: [],
                bouton: "Envoyer le lien",
                envoyer: function () {
                    return envoyer("/api/admin/membres/" + membre.id + "/renvoyer-lien", {});
                },
                apres: function (resultat) {
                    actualiser(resultat.email === 1 ? "Lien envoyé par e-mail." : "L'e-mail n'a pas pu partir : vérifie la configuration des e-mails, puis réessaie.");
                }
            });
        }

        function effacerMaintenant() {
            ouvrirFenetre({
                titre: "Effacer définitivement le compte de " + prenom,
                intro: el("div", null, [
                    el("p", null, "Sans attendre la fin des 30 jours, le compte, son archive et le lien de téléchargement sont effacés pour de bon. " + prenom + " ne pourra plus récupérer ses données."),
                    el("p", null, "Cette action est irréversible.")
                ]),
                champs: [
                    { nom: "confirmation", type: "texte", libelle: "Retape son pseudo : " + prenom, attendu: prenom },
                    champMotDePasse()
                ],
                bouton: "Effacer définitivement",
                ton: "danger",
                controler: controleMotDePasse,
                envoyer: function (valeurs) {
                    return envoyer("/api/admin/membres/" + membre.id + "/effacer", { confirmation: valeurs.confirmation, mot_de_passe: valeurs.mot_de_passe });
                },
                apres: function () {
                    if (rappels && rappels.retourListe) {
                        rappels.retourListe();
                    }
                }
            });
        }

        // ---------- L'affichage ----------
        function bouton(texte, action, ton) {
            return el("button", { classe: "adm-bouton " + (ton === "danger" ? "adm-bouton-danger" : "adm-bouton-discret"), type: "button", onclick: action }, texte);
        }

        function ligneStatut() {
            const statut = donnees.statut;
            if (statut.etat === "en_suppression") {
                let courrier = "Pas d'adresse e-mail : il télécharge ses données en se connectant.";
                if (statut.email_envoye === 1) {
                    courrier = "Lien de téléchargement envoyé par e-mail.";
                } else if (statut.email_envoye === 0) {
                    courrier = "L'e-mail avec le lien n'a pas pu partir.";
                }
                return el("p", { classe: "adm-mod-statut", "data-etat": "en_suppression" }, [
                    badge("En suppression", "alerte"),
                    " Compte fermé le " + dateComplete(statut.supprime_le) + ", effacement définitif le " + dateComplete(statut.purge_le) + ". " + courrier,
                    statut.telechargements ? " Archive téléchargée " + statut.telechargements + " fois." : ""
                ]);
            }
            if (statut.etat === "banni") {
                return el("p", { classe: "adm-mod-statut", "data-etat": "banni" }, [badge("Banni", "alerte"), " Son e-mail et son compte de réseau social ne peuvent plus servir à s'inscrire."]);
            }
            if (statut.etat === "suspendu") {
                return el("p", { classe: "adm-mod-statut", "data-etat": "suspendu" }, [
                    badge("Suspendu", "attention"),
                    " ",
                    statut.jusqu ? "Jusqu'au " + dateComplete(statut.jusqu) + "." : "Sans date de fin : tant qu'un administrateur ne la lève pas."
                ]);
            }
            const avertissements = donnees.avertissements;
            return el("p", { classe: "adm-mod-statut", "data-etat": "actif" }, [
                badge("Compte actif", "succes"),
                " ",
                avertissements ? avertissements + (avertissements > 1 ? " avertissements en vigueur." : " avertissement en vigueur.") : "Aucun avertissement en vigueur."
            ]);
        }

        // Les fonctionnalités retirées en ce moment (sous la ligne d'état), s'il y en a.
        function ligneRestrictions() {
            if (!donnees.restrictions || !donnees.restrictions.length) {
                return null;
            }
            const noms = [];
            donnees.restrictions.forEach(function (restriction) {
                restriction.fonctions.forEach(function (cle) {
                    if (noms.indexOf(libelleFonction(cle)) === -1) {
                        noms.push(libelleFonction(cle));
                    }
                });
            });
            return el("p", { classe: "adm-mod-statut", "data-etat": "restreint" }, [badge("Restreint", "attention"), " Retiré : " + noms.join(", ") + "."]);
        }

        function boutonsActions() {
            const droits = donnees.droits;
            const etat = donnees.statut.etat;
            const actions = [];
            if (etat === "en_suppression") {
                if (donnees.statut.a_un_email) {
                    actions.push(bouton("Renvoyer le lien…", renvoyerLien));
                }
                if (droits.supprimer) {
                    actions.push(bouton("Effacer maintenant…", effacerMaintenant, "danger"));
                }
                return actions;
            }
            if (droits.avertir && etat !== "banni") {
                actions.push(bouton("Avertir", avertir));
            }
            if (droits.suspendre && etat === "actif") {
                actions.push(bouton("Suspendre…", function () { fenetreSanction("suspension"); }));
            }
            if (droits.restreindre && etat !== "banni") {
                actions.push(bouton("Restreindre…", function () { fenetreSanction("restriction"); }));
            }
            if (droits.retirer_contenu && etat !== "banni") {
                actions.push(bouton("Retirer un contenu…", retirerContenu));
            }
            if (droits.bannir && etat !== "banni") {
                actions.push(bouton("Bannir…", function () { fenetreSanction("bannissement"); }, "danger"));
            }
            if (droits.nommer && etat === "actif") {
                actions.push(bouton("Nommer administrateur…", function () { changerRole(true); }));
            }
            if (droits.retirer) {
                actions.push(bouton("Retirer ses droits d'administrateur…", function () { changerRole(false); }));
            }
            if (droits.supprimer) {
                actions.push(bouton("Supprimer le compte…", supprimer, "danger"));
            }
            return actions;
        }

        function carteExamen(examen) {
            const attente = examen.statut === "attente";
            const texteStatut = { attente: "En attente", accepte: "Acceptée", refuse: "Refusée" }[examen.statut];
            const tonStatut = { attente: "attention", accepte: "succes", refuse: "alerte" }[examen.statut];
            return el("li", { classe: "adm-mod-element", "data-statut": examen.statut }, [
                el("div", { classe: "adm-mod-element-tete" }, [
                    badge("Demande d'examen", "admin"),
                    badge(texteStatut, tonStatut),
                    el("span", { classe: "adm-doux" }, date(examen.cree_le))
                ]),
                el("p", { classe: "adm-mod-texte" }, examen.message),
                examen.statut !== "attente" ? el("p", { classe: "adm-doux" }, [
                    (examen.statut === "accepte" ? "Acceptée" : "Refusée") + (examen.decide_par_nom ? " par " + examen.decide_par_nom : "") + " · ",
                    date(examen.decide_le),
                    examen.reponse ? " — « " + examen.reponse + " »" : null
                ]) : null,
                attente && donnees.droits.decider_examen ? el("div", { classe: "adm-mod-boutons" }, [
                    bouton("Accepter…", function () { decider(examen, "accepter"); }),
                    bouton("Refuser…", function () { decider(examen, "refuser"); }, "danger")
                ]) : null
            ]);
        }

        function carteSanction(sanction) {
            const details = [];
            if (sanction.type === "suspension" || sanction.type === "restriction") {
                details.push(sanction.fin_le ? "Jusqu'au " + dateComplete(sanction.fin_le) : "Sans date de fin");
            }
            if (sanction.type === "restriction") {
                details.push("Retiré : " + sanction.fonctions.map(libelleFonction).join(", "));
            }
            if (sanction.type === "suppression" && sanction.contenu) {
                details.push((sanction.objet === "video" ? "Vidéo" : "Prompt") + " supprimé : « " + sanction.contenu.titre + " »");
            }
            if (sanction.type === "avertissement" && !sanction.leve_le) {
                details.push(sanction.compris_le ? "Lu par le membre " + ilYa(sanction.compris_le) : "Pas encore lu");
            }
            if (sanction.leve_le) {
                details.push("Levée" + (sanction.leve_par_nom ? " par " + sanction.leve_par_nom : "") + " " + ilYa(sanction.leve_le));
            }
            if (sanction.email_envoye === 1) {
                details.push("E-mail envoyé");
            } else if (sanction.email_envoye === 0) {
                details.push("E-mail non envoyé");
            }
            const peutLever = sanction.active && (
                sanction.type === "bannissement" ? donnees.droits.lever_bannissement : donnees.droits.lever_suspension
            );
            return el("li", { classe: "adm-mod-element", "data-active": String(sanction.active) }, [
                el("div", { classe: "adm-mod-element-tete" }, [
                    badge(NOMS_SANCTIONS[sanction.type], TONS_SANCTIONS[sanction.type]),
                    sanction.active ? badge(sanction.type === "avertissement" ? "En vigueur" : "En cours", "alerte") : null,
                    el("strong", null, sanction.motif),
                    el("span", { classe: "adm-doux" }, ["par " + (sanction.par_nom || "?") + " · ", date(sanction.cree_le)])
                ]),
                el("p", { classe: "adm-mod-texte" }, sanction.message),
                details.length ? el("p", { classe: "adm-doux" }, details.join(" · ")) : null,
                peutLever ? el("div", { classe: "adm-mod-boutons" }, bouton(sanction.type === "avertissement" ? "Retirer l'avertissement…" : "Lever…", function () { lever(sanction); })) : null
            ]);
        }

        function dessiner() {
            const actions = boutonsActions();
            const attentes = donnees.examens.filter(function (examen) { return examen.statut === "attente"; });
            const anciens = donnees.examens.filter(function (examen) { return examen.statut !== "attente"; });
            const droitsSensibles = donnees.droits.suspendre || donnees.droits.restreindre || donnees.droits.retirer_contenu || donnees.droits.bannir || donnees.droits.supprimer || donnees.droits.nommer || donnees.droits.retirer;

            vider(conteneur);
            ajouter(conteneur, el("section", { classe: "adm-panneau adm-moderation", "aria-labelledby": "adm-mod-titre" }, [
                el("div", { classe: "adm-panneau-tete" }, [
                    el("h2", { id: "adm-mod-titre", classe: "adm-panneau-titre" }, "Modération"),
                    el("span", { classe: "adm-panneau-aide" }, "Actions notées dans le journal")
                ]),
                ligneStatut(),
                ligneRestrictions(),
                retour ? el("p", { classe: "adm-mod-retour", role: "status" }, retour) : el("p", { classe: "adm-mod-retour", role: "status", hidden: true }),
                actions.length ? el("div", { classe: "adm-mod-boutons" }, actions) : (donnees.raison ? el("p", { classe: "adm-doux" }, donnees.raison) : null),
                droitsSensibles && !donnees.a_mot_de_passe
                    ? el("p", { classe: "adm-mod-note" }, "Ton compte n'a pas de mot de passe PromptHub (tu t'es inscrit avec un réseau social) : tu peux envoyer des avertissements, mais suspendre, bannir ou supprimer demande un mot de passe.")
                    : null,
                attentes.length ? el("div", { classe: "adm-mod-bloc" }, [
                    el("h3", { classe: "adm-mod-sous-titre" }, "Demande d'examen en attente"),
                    el("ul", { classe: "adm-mod-liste" }, attentes.map(carteExamen))
                ]) : null,
                el("div", { classe: "adm-mod-bloc" }, [
                    el("h3", { classe: "adm-mod-sous-titre" }, "Historique des sanctions"),
                    donnees.sanctions.length
                        ? el("ul", { classe: "adm-mod-liste" }, donnees.sanctions.map(carteSanction))
                        : el("p", { classe: "adm-doux" }, "Aucune sanction pour l'instant.")
                ]),
                anciens.length ? el("div", { classe: "adm-mod-bloc" }, [
                    el("h3", { classe: "adm-mod-sous-titre" }, "Demandes d'examen traitées"),
                    el("ul", { classe: "adm-mod-liste" }, anciens.map(carteExamen))
                ]) : null
            ]));
        }

        charger();
        return {
            demonter: function () {
                actif = false;
            }
        };
    }

    // ============================================================
    // 5. La fiche d'un membre : branchement
    // ============================================================
    // Appelée par admin.js quand la fiche est affichée (elle contient une place vide
    // « adm-moderation-place » où le panneau s'installe).
    function surLaFiche(membre, recharger) {
        const place = document.querySelector(".adm-moderation-place");
        if (!place) {
            return;
        }
        monter(place, membre, {
            // La fiche entière (le rôle apparaît aussi dans son en-tête), sauf si on a déjà quitté la page.
            recharger: function () {
                if (place.isConnected) {
                    recharger();
                }
            },
            retourListe: function () {
                window.location.hash = "#/membres";
            },
            // Le badge « suspendu » ou « banni » à côté du pseudo, en haut de la fiche.
            surEtat: function (statut) {
                const nom = document.querySelector(".adm-fiche-nom");
                if (!nom) {
                    return;
                }
                let pastille = nom.querySelector(".adm-fiche-etat");
                if (!pastille) {
                    pastille = el("span", { classe: "adm-fiche-etat" });
                    nom.appendChild(pastille);
                }
                vider(pastille);
                if (statut.etat === "banni") {
                    ajouter(pastille, badge("banni", "alerte"));
                } else if (statut.etat === "suspendu") {
                    ajouter(pastille, badge("suspendu", "attention"));
                } else if (statut.etat === "en_suppression") {
                    ajouter(pastille, badge("en suppression", "alerte"));
                }
            }
        });
    }

    // ============================================================
    // 6. La liste des membres : pastilles et file des examens
    // ============================================================
    // Appelée par admin.js après chaque affichage de la liste. `corps` contient les lignes
    // (button.adm-ligne-membre[data-membre]) ; `contenu` est toute la page, où la file des
    // demandes d'examen s'installe tout en haut.
    function surLaListe(contenu, corps, allerMembre) {
        if (!contenu.querySelector(".adm-file-place")) {
            const zone = el("div", { classe: "adm-file-place" });
            contenu.insertBefore(zone, contenu.firstChild);
            fileCourante = { zone: zone, allerMembre: allerMembre };
            majCompteurExamens();
        }
        pastillesDeLaListe(corps);
    }

    // Pastilles « Suspendu », « Banni », « Examen demandé » sous le pseudo des membres affichés.
    async function pastillesDeLaListe(corps) {
        const places = {};
        Array.prototype.forEach.call(corps.querySelectorAll("button.adm-ligne-membre[data-membre]"), function (ligne) {
            const colonne = ligne.querySelector(".adm-membre-nom > span:last-child");
            if (colonne) {
                const place = el("span", { classe: "adm-membre-etats" });
                colonne.appendChild(place);
                places[ligne.getAttribute("data-membre")] = place;
            }
        });
        const identifiants = Object.keys(places);
        if (!identifiants.length) {
            return;
        }
        let reponse;
        try {
            reponse = await lire("/api/admin/moderation/etats?ids=" + identifiants.join(","));
        } catch (erreur) {
            return;
        }
        identifiants.forEach(function (identifiant) {
            const etat = reponse.etats[identifiant];
            if (!etat) {
                return;
            }
            if (etat.etat === "banni") {
                ajouter(places[identifiant], badge("Banni", "alerte"));
            } else if (etat.etat === "suspendu") {
                ajouter(places[identifiant], badge("Suspendu", "attention"));
            } else if (etat.etat === "en_suppression") {
                ajouter(places[identifiant], badge("En suppression", "alerte"));
            }
            if (etat.examen) {
                ajouter(places[identifiant], badge("Examen demandé", "admin"));
            }
        });
    }

    // La file des demandes d'examen, en haut de la liste des membres.
    function dessinerFile(examens) {
        if (!fileCourante || !fileCourante.zone.isConnected) {
            return;
        }
        const allerMembre = fileCourante.allerMembre;
        vider(fileCourante.zone);
        if (!examens.length) {
            return;
        }
        ajouter(fileCourante.zone, el("section", { classe: "adm-panneau adm-file-examens", "aria-labelledby": "adm-file-titre" }, [
            el("div", { classe: "adm-panneau-tete" }, [
                el("h2", { id: "adm-file-titre", classe: "adm-panneau-titre" }, "Demandes d'examen à traiter (" + examens.length + ")"),
                el("span", { classe: "adm-panneau-aide" }, "Des membres suspendus attendent ta réponse")
            ]),
            el("ul", { classe: "adm-mod-liste" }, examens.map(function (examen) {
                return el("li", { classe: "adm-mod-element" }, [
                    el("button", { classe: "adm-file-ligne", type: "button", onclick: function () { allerMembre(examen.membre_id); } }, [
                        avatar(examen.nom),
                        el("span", { classe: "adm-file-textes" }, [
                            el("strong", null, [examen.nom, " ", el("span", { classe: "adm-doux" }, ilYa(examen.cree_le))]),
                            el("span", { classe: "adm-file-extrait" }, examen.message)
                        ]),
                        el("span", { classe: "adm-lien" }, "Ouvrir la fiche")
                    ])
                ]);
            }))
        ]));
    }

    // ============================================================
    // 7. La pastille du menu
    // ============================================================
    // Le nombre de demandes d'examen en attente, à côté de « Membres » dans le menu : sans lui,
    // un membre suspendu pourrait attendre une réponse sans que personne ne le voie. Chaque
    // relevé met aussi à jour la file affichée en haut de la liste des membres.
    let pastilleMenu = null;

    async function majCompteurExamens() {
        const lien = document.querySelector('.adm-nav-lien[data-vue="membres"]');
        if (!lien) {
            return;
        }
        let reponse;
        try {
            reponse = await lire("/api/admin/moderation/examens");
        } catch (erreur) {
            return;
        }
        const total = reponse.examens.length;
        if (!pastilleMenu) {
            pastilleMenu = el("span", { classe: "adm-nav-compteur", hidden: true });
            lien.appendChild(pastilleMenu);
        }
        if (total) {
            pastilleMenu.textContent = String(total);
            pastilleMenu.setAttribute("title", total + " demande(s) d'examen en attente");
            pastilleMenu.setAttribute("aria-label", total + " demande(s) d'examen en attente");
            pastilleMenu.hidden = false;
        } else {
            pastilleMenu.hidden = true;
        }
        dessinerFile(reponse.examens);
    }

    majCompteurExamens();
    window.addEventListener("hashchange", majCompteurExamens);
    window.setInterval(function () {
        if (!document.hidden) {
            majCompteurExamens();
        }
    }, 60000);

    window.ModerationAdmin = {
        surLaFiche: surLaFiche,
        surLaListe: surLaListe,
        // Prêtés à admin-signalements.js : le panneau « Modération » d'un membre (monté sous un signalement)
        // et les fenêtres de confirmation, pour que toutes les décisions se ressemblent.
        monter: monter,
        ouvrirFenetre: ouvrirFenetre,
        champMotDePasse: champMotDePasse,
        controleMotDePasse: controleMotDePasse,
        envoyer: envoyer,
        lire: lire
    };
})();
