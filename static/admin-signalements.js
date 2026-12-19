// ============================================================
// PromptHub - admin-signalements.js
// La vue « Signalements » de la tour de contrôle : la file des signalements des membres, le détail
// d'un signalement (ce qui a été signalé, la conversation entière pour un message privé, les actions
// possibles, y compris sur un groupe de discussion) et les avis laissés sur les décisions.
// Chargé après admin.js et admin-moderation.js : il leur emprunte leurs outils
// (window.PromptHubAdmin, window.ModerationAdmin) et s'expose en window.SignalementsAdmin.
// Contenu : 1. outils   2. la file   3. ce qui a été signalé   4. les actions   5. le détail
//           6. les avis   7. pastille du menu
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
    const contenu = outils.contenu;
    const titrePage = outils.titrePage;
    const prete = outils.prete;
    const api = outils.api;
    const adresseAvec = outils.adresseAvec;
    const afficherErreur = outils.afficherErreur;
    const nombre = outils.nombre;
    const heureCourte = outils.heureCourte;

    // ============================================================
    // 1. Outils
    // ============================================================
    const TONS_OBJETS = {
        prompt: "admin",
        video: "admin",
        commentaire: "admin",
        profil: "admin",
        message: "attention",
        conversation: "attention",
        groupe: "attention",
        autre: ""
    };

    function badge(texte, ton) {
        return el("span", { classe: "adm-badge", "data-ton": ton || null }, texte);
    }

    function lireParametres(brut) {
        const resultat = {};
        new URLSearchParams(brut || "").forEach(function (valeur, cle) {
            resultat[cle] = valeur;
        });
        return resultat;
    }

    function estSessionPerdue(erreur) {
        return Boolean(erreur) && erreur.name === "SessionPerdue";
    }

    function moderationPrete() {
        return Boolean(window.ModerationAdmin && window.ModerationAdmin.ouvrirFenetre);
    }

    // Une adresse écrite par un membre : on ne la rend cliquable que si c'est une vraie adresse web.
    function lienExterne(adresse) {
        if (/^https?:\/\//i.test(adresse || "")) {
            return el("a", { classe: "adm-lien", href: adresse, target: "_blank", rel: "noopener noreferrer" }, adresse);
        }
        return el("span", { classe: "adm-mono" }, adresse || "");
    }

    function allerALaFile(onglet) {
        window.location.hash = "#/signalements" + (onglet && onglet !== "ouvert" ? "?onglet=" + onglet : "");
    }

    // ============================================================
    // 2. La file
    // ============================================================
    function ongletsDeLaFile(actuel, ouverts) {
        const choix = [["ouvert", "À traiter"], ["clos", "Traités"], ["avis", "Avis des membres"]];
        return el("div", { classe: "adm-segment", role: "group", "aria-label": "Signalements" }, choix.map(function (element) {
            const texte = element[0] === "ouvert" && ouverts ? "À traiter (" + nombre(ouverts) + ")" : element[1];
            return el("button", {
                type: "button",
                "aria-pressed": String(actuel === element[0]),
                onclick: function () {
                    allerALaFile(element[0]);
                }
            }, texte);
        }));
    }

    function ligneDeFile(signalement, clos) {
        const droite = [];
        if (clos) {
            droite.push(badge(signalement.decision || "Traité", signalement.decision === "Classé sans suite" ? "" : "succes"));
            droite.push(el("span", { classe: "adm-doux sig-date" }, (signalement.decide_par_nom ? "par " + signalement.decide_par_nom + " · " : "") + ilYa(signalement.decide_le)));
        } else {
            if (signalement.nombre > 1) {
                droite.push(badge(signalement.nombre + " signalements", "attention"));
            }
            droite.push(el("span", { classe: "adm-doux sig-date", title: dateComplete(signalement.cree_le) }, ilYa(signalement.cree_le)));
        }
        const details = [signalement.motif];
        if (signalement.cible_nom) {
            details.push("concerne " + signalement.cible_nom);
        }
        details.push("signalé par " + signalement.signaleur_nom);
        return el("li", { classe: "adm-mod-element sig-element" }, el("button", {
            classe: "adm-file-ligne",
            type: "button",
            "data-signalement": signalement.id,
            onclick: function () {
                window.location.hash = "#/signalements/" + signalement.id;
            }
        }, [
            badge(signalement.objet_libelle, TONS_OBJETS[signalement.objet]),
            el("span", { classe: "adm-file-textes" }, [
                el("strong", { classe: "sig-resume" }, signalement.resume || "(sans texte)"),
                el("span", { classe: "adm-file-extrait" }, details.join(" · "))
            ]),
            el("span", { classe: "sig-droite" }, droite)
        ]));
    }

    function vueFile(parametresBruts) {
        const parametres = lireParametres(parametresBruts);
        const onglet = parametres.onglet === "clos" ? "clos" : "ouvert";
        let page = parseInt(parametres.page || "1", 10) || 1;
        let actif = true;

        const entete = el("div", { classe: "adm-entete-vue" });
        const liste = el("ul", { classe: "adm-mod-liste" });
        const total = el("span", { classe: "adm-panneau-aide" });
        const pagination = el("div", { classe: "adm-pagination" });

        async function charger() {
            try {
                const reponse = await api(adresseAvec("/api/admin/signalements", { statut: onglet, page: page > 1 ? page : "" }));
                if (!actif) {
                    return;
                }
                let ouverts = 0;
                if (onglet === "ouvert") {
                    ouverts = reponse.total;
                } else {
                    ouverts = (await api("/api/admin/signalements/compteur")).ouverts;
                }
                vider(entete);
                ajouter(entete, ongletsDeLaFile(onglet, ouverts));
                vider(liste);
                total.textContent = nombre(reponse.total) + (onglet === "ouvert" ? " à traiter" : " traité" + (reponse.total > 1 ? "s" : ""));
                if (!reponse.signalements.length) {
                    ajouter(liste, el("li", { classe: "adm-vide" }, onglet === "ouvert" ? "Aucun signalement à traiter. Tout est calme." : "Aucun signalement traité pour l'instant."));
                }
                reponse.signalements.forEach(function (signalement) {
                    ajouter(liste, ligneDeFile(signalement, onglet === "clos"));
                });
                const pages = Math.max(1, Math.ceil(reponse.total / reponse.par_page));
                vider(pagination);
                if (pages > 1) {
                    ajouter(pagination, [
                        el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", disabled: reponse.page <= 1, onclick: function () { page -= 1; charger(); } }, "Précédent"),
                        el("span", { classe: "adm-doux" }, "Page " + reponse.page + " sur " + pages),
                        el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", disabled: reponse.page >= pages, onclick: function () { page += 1; charger(); } }, "Suivant")
                    ]);
                }
                majCompteur();
                prete();
            } catch (erreur) {
                if (actif) {
                    afficherErreur(erreur, charger);
                }
            }
        }

        vider(contenu);
        ajouter(contenu, [
            entete,
            el("p", { classe: "adm-doux sig-explication" }, onglet === "ouvert"
                ? "Les signalements des membres, du plus ancien au plus récent. Plusieurs signalements sur la même chose sont regroupés sur une seule ligne."
                : "Les signalements déjà examinés, du plus récent au plus ancien. La copie des messages privés est effacée 90 jours après la décision."),
            el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, [el("h2", { classe: "adm-panneau-titre" }, onglet === "ouvert" ? "À traiter" : "Traités"), total]),
                liste,
                pagination
            ])
        ]);
        ajouter(entete, ongletsDeLaFile(onglet, 0));
        charger();

        return {
            demonter: function () {
                actif = false;
            }
        };
    }

    // ============================================================
    // 3. Ce qui a été signalé
    // ============================================================
    function bloc(titre, enfants) {
        return el("section", { classe: "adm-panneau sig-preuve" }, [
            el("div", { classe: "adm-panneau-tete" }, el("h2", { classe: "adm-panneau-titre" }, titre)),
            enfants
        ]);
    }

    function texteDeMembre(texte) {
        return el("p", { classe: "sig-texte" }, texte || "(vide)");
    }

    function puces(liste) {
        if (!liste || !liste.length) {
            return null;
        }
        return el("ul", { classe: "sig-puces" }, liste.map(function (mot) {
            return el("li", null, "#" + mot);
        }));
    }

    function preuveProfil(preuve) {
        const lignes = [
            el("li", null, [el("span", { classe: "adm-doux" }, "Pseudo"), el("strong", null, preuve.pseudo)]),
            el("li", null, [el("span", { classe: "adm-doux" }, "Membre depuis"), el("span", null, dateComplete(preuve.membre_depuis))]),
            el("li", null, [el("span", { classe: "adm-doux" }, "Prompts publiés"), el("span", null, nombre(preuve.prompts))])
        ];
        const propos = preuve.a_propos;
        if (propos && typeof propos === "object") {
            Object.keys(propos).forEach(function (cle) {
                const valeur = propos[cle];
                if (valeur === null || valeur === "" || (Array.isArray(valeur) && !valeur.length)) {
                    return;
                }
                const texte = typeof valeur === "string" ? valeur : JSON.stringify(valeur);
                lignes.push(el("li", null, [el("span", { classe: "adm-doux" }, cle.replace(/_/g, " ")), el("span", { classe: "sig-texte" }, texte.slice(0, 500))]));
            });
        }
        return el("ul", { classe: "adm-liste-simple sig-liste-kv" }, lignes);
    }

    function messageDeLaCopie(message, signalementId, vise) {
        const attributs = { classe: "sig-msg", "data-vise": vise ? "oui" : null, "data-supprime": message.supprime ? "oui" : null };
        const corps = [];
        if (message.supprime) {
            corps.push(el("p", { classe: "sig-msg-texte sig-msg-supprime" }, "Message supprimé par son auteur (après avoir été envoyé)."));
        } else {
            if (message.contenu) {
                corps.push(el("p", { classe: "sig-msg-texte" }, message.contenu));
            }
            if (message.copie_image) {
                corps.push(el("a", { href: "/api/admin/signalements/" + signalementId + "/image/" + encodeURIComponent(message.copie_image), target: "_blank", rel: "noopener" },
                    el("img", { classe: "sig-msg-image", src: "/api/admin/signalements/" + signalementId + "/image/" + encodeURIComponent(message.copie_image), alt: "Image envoyée dans la conversation", loading: "lazy" })));
            } else if (message.a_image) {
                corps.push(el("p", { classe: "sig-msg-texte sig-msg-supprime" }, "Une image avait été envoyée ; elle n'a pas été conservée (la copie garde les 12 plus récentes)."));
            }
        }
        return el("li", attributs, [
            el("div", { classe: "sig-msg-tete" }, [
                avatar(message.auteur),
                el("strong", null, message.auteur),
                el("span", { classe: "adm-doux", title: dateComplete(message.cree_le) }, heureCourte(message.cree_le)),
                vise ? badge("message signalé", "alerte") : null
            ]),
            corps
        ]);
    }

    function preuveConversation(donnees) {
        const preuve = donnees.preuve;
        const signalement = donnees.signalement;
        if (!preuve) {
            return el("p", { classe: "adm-doux" }, signalement.preuve_effacee
                ? "La copie de cette conversation a été effacée, 90 jours après la décision. Seuls la règle invoquée et la décision sont gardées."
                : "Aucune copie n'est disponible.");
        }
        const membres = preuve.conversation.membres.map(function (membre) {
            return el("li", null, [avatar(membre.nom), el("span", null, membre.nom), membre.role === "admin" ? badge("admin du groupe", "admin") : null]);
        });
        const fil = el("ol", { classe: "sig-fil", tabindex: "0", "aria-label": "Copie de la conversation" },
            preuve.messages.map(function (message) {
                return messageDeLaCopie(message, signalement.id, message.id === preuve.message_vise);
            })
        );
        if (!preuve.messages.length) {
            ajouter(fil, el("li", { classe: "adm-vide" }, "Aucun message n'était lisible par la personne qui a signalé."));
        }
        // Le message signalé est mis en vue au milieu du fil (quand la copie est affichée).
        window.setTimeout(function () {
            const vise = fil.querySelector('[data-vise="oui"]');
            if (vise && fil.isConnected) {
                fil.scrollTop = Math.max(0, vise.offsetTop - fil.clientHeight / 2 + vise.clientHeight / 2);
            }
        }, 0);
        return el("div", null, [
            el("p", { classe: "sig-confidentiel" }, "Tu lis cette conversation parce qu'elle a été signalée : c'est la copie prise au moment du signalement (les 500 derniers messages lisibles par la personne qui a signalé). Chaque consultation est notée dans le journal ; la copie est effacée 90 jours après la décision."),
            el("ul", { classe: "sig-membres" }, membres),
            fil
        ]);
    }

    function dessinerPreuve(donnees) {
        const signalement = donnees.signalement;
        const preuve = donnees.preuve;
        const objet = signalement.objet;
        if (objet === "prompt") {
            return bloc("Le prompt signalé (copie du signalement)", preuve ? [
                el("h3", { classe: "sig-titre-contenu" }, preuve.titre),
                el("p", { classe: "adm-doux" }, (preuve.categorie || "Sans catégorie") + " · publié le " + dateComplete(preuve.cree_le)),
                texteDeMembre(preuve.texte),
                puces(preuve.tags)
            ] : el("p", { classe: "adm-doux" }, "Aucune copie."));
        }
        if (objet === "video") {
            return bloc("La vidéo signalée (copie du signalement)", preuve ? [
                el("h3", { classe: "sig-titre-contenu" }, preuve.titre),
                el("p", null, lienExterne(preuve.url)),
                preuve.texte ? texteDeMembre(preuve.texte) : null
            ] : el("p", { classe: "adm-doux" }, "Aucune copie."));
        }
        if (objet === "commentaire") {
            return bloc("Le commentaire signalé (copie du signalement)", preuve ? [
                el("p", { classe: "adm-doux" }, "Sur le prompt « " + (preuve.prompt_titre || "supprimé") + " » · " + dateComplete(preuve.cree_le)),
                texteDeMembre(preuve.texte),
                donnees.commentaire_existe ? null : el("p", { classe: "adm-doux" }, "Ce commentaire n'existe plus sur le site.")
            ] : el("p", { classe: "adm-doux" }, "Aucune copie."));
        }
        if (objet === "profil") {
            return bloc("Le profil signalé (copie du signalement)", preuve ? preuveProfil(preuve) : el("p", { classe: "adm-doux" }, "Aucune copie."));
        }
        if (objet === "autre") {
            return bloc("Le problème décrit", [
                texteDeMembre(signalement.details || (donnees.memes[0] && donnees.memes[0].details)),
                preuve && preuve.pseudo_indique ? el("p", { classe: "adm-doux" }, "Membre indiqué : " + preuve.pseudo_indique + (donnees.cible ? "" : " (aucun membre de ce nom)")) : null
            ]);
        }
        return bloc(objet === "message" ? "Le message signalé et sa conversation" : objet === "groupe" ? "Le groupe signalé et sa conversation" : "La conversation signalée", preuveConversation(donnees));
    }

    // ============================================================
    // 4. Les actions
    // ============================================================
    function modeleAvertissementGroupe(groupe, motifLibelle) {
        const titre = (groupe.titre || "Sans titre").slice(0, 60);
        return "Le groupe « " + titre + " » a été signalé pour : " + motifLibelle + ". Merci de rappeler les règles aux membres et de remettre de l'ordre dans le groupe. "
            + "Si la situation ne change pas, le groupe pourra être gelé, voire dissous, et ton compte pourra être sanctionné.";
    }

    // Les actions du signalement affiché. `d` : le détail du serveur ; `faire(message)` : ce qu'on appelle
    // après une action réussie ; `identifiant` : le numéro du signalement.
    function actionsDuSignalement(d, identifiant, faire) {
        const E = window.ModerationAdmin;
        const signalement = d.signalement;
        const adresse = "/api/admin/signalements/" + identifiant;
        const boutons = [];

        function bouton(texte, action, ton) {
            return el("button", { classe: "adm-bouton " + (ton === "danger" ? "adm-bouton-danger" : "adm-bouton-discret"), type: "button", onclick: action }, texte);
        }

        function classer() {
            const autres = d.memes.filter(function (m) { return m.statut === "ouvert" && m.id !== identifiant; }).length;
            E.ouvrirFenetre({
                titre: "Classer sans suite",
                intro: "Le signalement est clos sans mesure. " + (autres ? "Les " + autres + " autre(s) signalement(s) ouvert(s) sur la même chose sont classés avec lui. " : "")
                    + "Les membres qui ont signalé reçoivent le même message de remerciement que pour un signalement traité : ils ne savent pas que le dossier est classé.",
                champs: [{ nom: "note", type: "textarea", libelle: "Note pour l'équipe (facultatif)", aide: "Les membres ne la voient pas.", max: 300, placeholder: "Ex. : le contenu respecte les règles." }],
                bouton: "Classer sans suite",
                envoyer: function (valeurs) {
                    return E.envoyer(adresse + "/classer", { note: valeurs.note.trim() });
                },
                apres: function () {
                    faire("Signalement classé sans suite.");
                }
            });
        }

        function supprimerCommentaire() {
            const peutAvertir = Boolean(d.cible && d.cible.existe && d.cible.droits && d.cible.droits.avertir);
            const champs = [];
            if (peutAvertir) {
                champs.push({ nom: "prevenir", type: "cases", libelle: "Prévenir l'auteur", options: [["oui", "Envoyer aussi un avertissement à " + d.cible.nom]], cochees: ["oui"] });
                champs.push({
                    nom: "motif",
                    type: "select",
                    libelle: "Motif de l'avertissement",
                    options: d.motifs.map(function (motif) { return [motif.cle, motif.libelle]; }),
                    valeur: signalement.motif_cle
                });
                champs.push({ nom: "message", type: "textarea", libelle: "Message pour l'auteur", aide: "Il le lira tel quel (et le recevra par e-mail s'il a une adresse).", max: d.limites.message[1], placeholder: "Explique simplement pourquoi ce commentaire ne respecte pas la règle." });
            }
            E.ouvrirFenetre({
                titre: "Supprimer ce commentaire",
                intro: "Le commentaire est supprimé tout de suite, avec ses votes. La copie du signalement reste visible ici." + (peutAvertir ? "" : " Tu ne peux pas avertir son auteur."),
                champs: champs,
                bouton: "Supprimer le commentaire",
                ton: "danger",
                controler: function (valeurs) {
                    if (peutAvertir && valeurs.prevenir.length) {
                        const taille = valeurs.message.trim().length;
                        if (taille < d.limites.message[0] || taille > d.limites.message[1]) {
                            return "Écris un message de " + d.limites.message[0] + " à " + d.limites.message[1] + " caractères, ou décoche « Prévenir l'auteur ».";
                        }
                    }
                    return "";
                },
                envoyer: function (valeurs) {
                    const corps = { prevenir: false };
                    if (peutAvertir && valeurs.prevenir.length) {
                        corps.prevenir = true;
                        corps.motif = valeurs.motif;
                        corps.message = valeurs.message.trim();
                    }
                    return E.envoyer(adresse + "/commentaire/supprimer", corps);
                },
                apres: function () {
                    faire("Commentaire supprimé.");
                }
            });
        }

        function actionGroupe(action, options) {
            E.ouvrirFenetre({
                titre: options.titre,
                intro: options.intro,
                champs: options.champs,
                bouton: options.bouton,
                ton: options.ton,
                controler: options.controler,
                envoyer: function (valeurs) {
                    const corps = options.corps(valeurs);
                    corps.action = action;
                    return E.envoyer(adresse + "/groupe", corps);
                },
                apres: function () {
                    faire(options.fait);
                }
            });
        }

        function geler() {
            actionGroupe("geler", {
                titre: "Geler « " + (d.groupe.titre || "Sans titre") + " »",
                intro: el("div", null, [
                    el("p", null, "Les membres pourront toujours lire les messages, mais plus en écrire, ni ajouter de membres, ni renommer le groupe. Ils en sont prévenus par une notification et un bandeau dans la conversation."),
                    el("p", null, "Tu pourras dégeler le groupe quand tu veux.")
                ]),
                champs: [
                    { nom: "message", type: "textarea", libelle: "Raison (facultatif)", aide: "Notée pour l'équipe, les membres ne la voient pas.", max: 300 },
                    E.champMotDePasse()
                ],
                bouton: "Geler le groupe",
                ton: "danger",
                controler: E.controleMotDePasse,
                corps: function (valeurs) { return { message: valeurs.message.trim(), mot_de_passe: valeurs.mot_de_passe }; },
                fait: "Groupe gelé : ses membres peuvent le lire mais plus y écrire, et ils en sont prévenus."
            });
        }

        function degeler() {
            actionGroupe("degeler", {
                titre: "Dégeler « " + (d.groupe.titre || "Sans titre") + " »",
                intro: "Les membres pourront de nouveau écrire dans le groupe, tout de suite.",
                champs: [],
                bouton: "Dégeler le groupe",
                corps: function () { return {}; },
                fait: "Groupe dégelé : ses membres peuvent de nouveau écrire."
            });
        }

        function dissoudre() {
            actionGroupe("dissoudre", {
                titre: "Dissoudre « " + (d.groupe.titre || "Sans titre") + " »",
                intro: el("div", null, [
                    el("p", null, "Le groupe disparaît tout de suite pour ses " + d.groupe.membres + " membres : plus personne ne peut le lire ni y écrire. Ils en sont prévenus par une notification."),
                    el("p", null, "Les messages restent en base, mais la dissolution n'est pas annulable depuis le site. Pense d'abord à geler le groupe ou à avertir ses administrateurs.")
                ]),
                champs: [
                    { nom: "message", type: "textarea", libelle: "Raison (facultatif)", aide: "Notée pour l'équipe, les membres ne la voient pas.", max: 300 },
                    E.champMotDePasse()
                ],
                bouton: "Dissoudre définitivement",
                ton: "danger",
                controler: E.controleMotDePasse,
                corps: function (valeurs) { return { message: valeurs.message.trim(), mot_de_passe: valeurs.mot_de_passe }; },
                fait: "Groupe dissous : il a disparu pour tous ses membres."
            });
        }

        function contacter() {
            const eligibles = d.groupe.administrateurs.filter(function (administrateur) { return administrateur.peut_avertir; });
            const motifSignale = d.motifs.filter(function (motif) { return motif.cle === signalement.motif_cle; })[0];
            actionGroupe("avertir", {
                titre: "Contacter les administrateurs du groupe",
                intro: el("div", null, [
                    el("p", null, "Chaque administrateur choisi reçoit un vrai avertissement : une fenêtre « J'ai compris » à sa prochaine visite, une notification et un e-mail. Il reste dans son historique de sanctions."),
                    el("p", null, "Le message ci-dessous sert d'instructions : il dit que le groupe risque d'être gelé ou dissous. Tu peux le modifier.")
                ]),
                champs: [
                    {
                        nom: "membres",
                        type: "cases",
                        libelle: "Administrateurs à avertir",
                        options: eligibles.map(function (administrateur) { return [String(administrateur.id), administrateur.nom]; }),
                        cochees: eligibles.map(function (administrateur) { return String(administrateur.id); })
                    },
                    {
                        nom: "motif",
                        type: "select",
                        libelle: "Motif",
                        options: d.motifs.map(function (motif) { return [motif.cle, motif.libelle]; }),
                        valeur: signalement.motif_cle
                    },
                    {
                        nom: "message",
                        type: "textarea",
                        libelle: "Message et instructions",
                        max: d.limites.message[1],
                        valeur: modeleAvertissementGroupe(d.groupe, motifSignale ? motifSignale.libelle : "non-respect des règles")
                    }
                ],
                bouton: "Envoyer l'avertissement",
                controler: function (valeurs) {
                    if (!valeurs.membres.length) {
                        return "Choisis au moins un administrateur à avertir.";
                    }
                    const taille = valeurs.message.trim().length;
                    if (taille < d.limites.message[0] || taille > d.limites.message[1]) {
                        return "Écris un message de " + d.limites.message[0] + " à " + d.limites.message[1] + " caractères.";
                    }
                    return "";
                },
                corps: function (valeurs) {
                    return { membres: valeurs.membres.map(Number), motif: valeurs.motif, message: valeurs.message.trim() };
                },
                fait: "Administrateurs du groupe avertis."
            });
        }

        if (signalement.statut === "ouvert") {
            boutons.push(bouton("Classer sans suite…", classer));
        }
        if (signalement.objet === "commentaire" && d.commentaire_existe) {
            boutons.push(bouton("Supprimer le commentaire…", supprimerCommentaire, "danger"));
        }
        if (d.groupe && !d.groupe.dissous_le) {
            boutons.push(d.groupe.gele_le ? bouton("Dégeler le groupe…", degeler) : bouton("Geler le groupe…", geler, "danger"));
            if (d.groupe.administrateurs.some(function (administrateur) { return administrateur.peut_avertir; })) {
                boutons.push(bouton("Contacter les administrateurs…", contacter));
            }
            if (d.groupe.peut_dissoudre) {
                boutons.push(bouton("Dissoudre le groupe…", dissoudre, "danger"));
            }
        }
        return boutons;
    }

    // ============================================================
    // 5. Le détail d'un signalement
    // ============================================================
    function vueDetail(identifiant) {
        let actif = true;
        let moderationMontee = null;
        let retour = "";
        const reference = { id: Number(identifiant), contenu: null };

        const zoneTete = el("div");
        const zoneDecision = el("div");
        const zonePreuve = el("div");
        const zoneModeration = el("div", { classe: "sig-moderation" });

        function dessinerTete(d) {
            const signalement = d.signalement;
            const memes = d.memes.length;
            const statut = signalement.statut === "ouvert" ? badge("À traiter", "attention") : signalement.statut === "classe" ? badge("Classé sans suite", "") : badge("Traité", "succes");
            vider(zoneTete);
            ajouter(zoneTete, el("section", { classe: "adm-panneau" }, [
                el("div", { classe: "adm-panneau-tete" }, [
                    el("h2", { classe: "adm-panneau-titre" }, signalement.objet_libelle + " signalé"),
                    statut
                ]),
                el("p", { classe: "sig-resume-grand" }, signalement.resume || "(sans texte)"),
                el("p", { classe: "adm-doux" }, "Règle invoquée par le premier signalement : " + signalement.motif + (signalement.cible_nom ? " · membre concerné : " + signalement.cible_nom : "")),
                el("h3", { classe: "adm-mod-sous-titre sig-sous-titre" }, memes > 1 ? "Signalé par " + memes + " membres" : "Signalé par"),
                el("ul", { classe: "sig-reporters" }, d.memes.map(function (m) {
                    return el("li", { classe: "sig-reporter" }, [
                        el("div", { classe: "sig-reporter-tete" }, [
                            avatar(m.signaleur_nom),
                            el("strong", null, m.signaleur_nom),
                            el("span", { classe: "adm-doux", title: dateComplete(m.cree_le) }, ilYa(m.cree_le)),
                            badge(m.motif, "")
                        ]),
                        m.details ? el("p", { classe: "sig-texte sig-citation" }, m.details) : null
                    ]);
                })),
                d.signaleur.autres > 0
                    ? el("p", { classe: "adm-doux" }, "Le premier signaleur a envoyé " + d.signaleur.autres + " autre(s) signalement(s)" + (d.signaleur.classes ? ", dont " + d.signaleur.classes + " classé(s) sans suite." : "."))
                    : null
            ]));
        }

        function dessinerDecision(d, faire) {
            const signalement = d.signalement;
            const boutons = actionsDuSignalement(d, Number(identifiant), faire);
            const groupe = d.groupe;
            let etat;
            if (signalement.statut === "ouvert") {
                etat = el("p", { classe: "adm-mod-statut" }, [badge("À traiter", "attention"), " Aucune décision n'a encore été prise."]);
            } else {
                etat = el("p", { classe: "adm-mod-statut" }, [
                    signalement.statut === "classe" ? badge("Classé sans suite", "") : badge("Traité", "succes"),
                    " " + (signalement.decision || "") + (signalement.decide_par_nom ? " par " + signalement.decide_par_nom : "") + " · ",
                    el("span", { title: dateComplete(signalement.decide_le) }, ilYa(signalement.decide_le)),
                    signalement.note ? " — « " + signalement.note + " »" : null
                ]);
            }
            vider(zoneDecision);
            ajouter(zoneDecision, el("section", { classe: "adm-panneau adm-moderation" }, [
                el("div", { classe: "adm-panneau-tete" }, [el("h2", { classe: "adm-panneau-titre" }, "Décision"), el("span", { classe: "adm-panneau-aide" }, "Actions notées dans le journal")]),
                etat,
                retour ? el("p", { classe: "adm-mod-retour", role: "status" }, retour) : null,
                groupe ? el("p", { classe: "adm-mod-statut" }, [
                    groupe.dissous_le ? badge("Dissous", "alerte") : groupe.gele_le ? badge("Gelé", "attention") : badge("Actif", "succes"),
                    " Groupe « " + (groupe.titre || "Sans titre") + " » · " + groupe.membres + " membres · administrateurs : "
                        + (groupe.administrateurs.length ? groupe.administrateurs.map(function (administrateur) { return administrateur.nom; }).join(", ") : "aucun")
                ]) : null,
                boutons.length ? el("div", { classe: "adm-mod-boutons" }, boutons) : null,
                d.contenu ? el("p", { classe: "adm-mod-note" }, "Pour retirer ce " + (d.contenu.objet === "video" ? "vidéo" : "prompt") + ", utilise « Retirer un contenu… » dans le panneau Modération plus bas : il est déjà sélectionné.") : null,
                signalement.actions.length ? el("div", { classe: "adm-mod-bloc" }, [
                    el("h3", { classe: "adm-mod-sous-titre" }, "Ce que l'équipe a fait"),
                    el("ul", { classe: "adm-mod-liste" }, signalement.actions.map(function (action) {
                        return el("li", { classe: "adm-mod-element" }, el("div", { classe: "adm-mod-element-tete" }, [
                            badge(action.libelle || action.decision, action.decision === "sans_suite" ? "" : "succes"),
                            el("span", null, "par " + (action.par || "?")),
                            action.detail ? el("span", { classe: "adm-doux" }, "— " + action.detail) : null,
                            el("span", { classe: "adm-doux", title: dateComplete(action.le) }, ilYa(action.le))
                        ]));
                    }))
                ]) : null
            ]));
        }

        function montrerModeration(d) {
            if (moderationMontee || !d.cible) {
                return;
            }
            if (!d.cible.existe) {
                ajouter(zoneModeration, el("p", { classe: "adm-doux" }, "Le compte concerné (" + d.cible.nom + ") n'existe plus."));
                return;
            }
            if (!window.ModerationAdmin || !window.ModerationAdmin.monter) {
                return;
            }
            const place = el("div");
            ajouter(zoneModeration, [
                el("h3", { classe: "sig-sous-titre-moderation" }, "Membre concerné : " + d.cible.nom),
                place
            ]);
            moderationMontee = window.ModerationAdmin.monter(place, { id: d.cible.id, nom_utilisateur: d.cible.nom }, {
                signalement: reference,
                apresAction: function () {
                    rafraichir();
                },
                recharger: function () {
                    rafraichir();
                },
                retourListe: function () {
                    allerALaFile("ouvert");
                }
            });
        }

        function faire(message) {
            retour = message;
            rafraichir();
            majCompteur();
        }

        function dessiner(d, premiere) {
            reference.contenu = d.contenu;
            titrePage.textContent = d.signalement.objet_libelle + " signalé";
            dessinerTete(d);
            dessinerDecision(d, faire);
            if (premiere) {
                vider(zonePreuve);
                ajouter(zonePreuve, dessinerPreuve(d));
            }
            montrerModeration(d);
        }

        async function rafraichir() {
            try {
                const d = await api("/api/admin/signalements/" + identifiant + "?rafraichir=1");
                if (actif) {
                    dessiner(d, false);
                }
            } catch (erreur) {
                /* la page reste telle quelle : un nouvel essai se fait à la prochaine action */
            }
        }

        async function charger() {
            try {
                const d = await api("/api/admin/signalements/" + identifiant);
                if (!actif) {
                    return;
                }
                vider(contenu);
                const retourFile = d.signalement.statut === "ouvert" ? "ouvert" : "clos";
                ajouter(contenu, [
                    el("p", null, el("a", { classe: "adm-lien", href: "#/signalements" + (retourFile === "clos" ? "?onglet=clos" : "") }, "← Tous les signalements")),
                    el("div", { classe: "sig-detail" }, [
                        el("div", { classe: "sig-colonne" }, [zoneTete, zonePreuve]),
                        el("div", { classe: "sig-colonne" }, [zoneDecision, zoneModeration])
                    ])
                ]);
                dessiner(d, true);
                prete();
            } catch (erreur) {
                if (!actif) {
                    return;
                }
                if (estSessionPerdue(erreur)) {
                    // Un signalement introuvable renvoie aussi 404 : on le dit clairement.
                    vider(contenu);
                    ajouter(contenu, el("div", { classe: "adm-erreur" }, [
                        el("p", null, "Ce signalement n'existe pas (ou plus). Ta session reste valable."),
                        el("p", null, el("a", { classe: "adm-lien", href: "#/signalements" }, "← Tous les signalements"))
                    ]));
                    prete();
                } else {
                    afficherErreur(erreur, charger);
                }
            }
        }

        if (!moderationPrete()) {
            vider(contenu);
            ajouter(contenu, el("div", { classe: "adm-attente" }, "Le panneau « Modération » n'est pas chargé : vérifie que static/admin-moderation.js existe."));
            prete();
            return { demonter: function () { actif = false; } };
        }

        charger();
        return {
            demonter: function () {
                actif = false;
                if (moderationMontee && moderationMontee.demonter) {
                    moderationMontee.demonter();
                }
            }
        };
    }

    // ============================================================
    // 6. Les avis
    // ============================================================
    function etoiles(note) {
        return "★".repeat(note) + "☆".repeat(Math.max(0, 5 - note));
    }

    function vueAvis(parametresBruts) {
        const parametres = lireParametres(parametresBruts);
        let page = parseInt(parametres.page || "1", 10) || 1;
        let actif = true;
        const entete = el("div", { classe: "adm-entete-vue" });
        const resume = el("div");
        const liste = el("ul", { classe: "adm-mod-liste" });
        const pagination = el("div", { classe: "adm-pagination" });

        async function charger() {
            try {
                const reponse = await api(adresseAvec("/api/admin/avis", { page: page > 1 ? page : "" }));
                if (!actif) {
                    return;
                }
                const ouverts = (await api("/api/admin/signalements/compteur")).ouverts;
                vider(entete);
                ajouter(entete, ongletsDeLaFile("avis", ouverts));
                vider(resume);
                if (reponse.total) {
                    const maximum = Math.max.apply(null, [1, 2, 3, 4, 5].map(function (note) { return reponse.repartition[String(note)] || 0; }));
                    ajouter(resume, el("div", { classe: "sig-avis-resume" }, [
                        el("div", { classe: "adm-chiffre" }, [
                            el("span", { classe: "adm-chiffre-etiquette" }, "Note moyenne"),
                            el("span", { classe: "adm-chiffre-valeur" }, String(reponse.moyenne).replace(".", ",") + " / 5"),
                            el("span", { classe: "adm-chiffre-note" }, nombre(reponse.total) + " avis")
                        ]),
                        el("ul", { classe: "sig-repartition", "aria-label": "Répartition des notes" }, [5, 4, 3, 2, 1].map(function (note) {
                            const n = reponse.repartition[String(note)] || 0;
                            const piste = el("span", { classe: "sig-repartition-piste" }, el("span", { classe: "sig-repartition-barre", style: "width:" + Math.round((n / maximum) * 100) + "%" }));
                            return el("li", null, [el("span", { classe: "sig-repartition-note" }, note + " ★"), piste, el("span", { classe: "adm-doux" }, String(n))]);
                        }))
                    ]));
                }
                vider(liste);
                if (!reponse.avis.length) {
                    ajouter(liste, el("li", { classe: "adm-vide" }, "Aucun avis pour l'instant. Les membres peuvent noter une décision depuis leur tableau de bord."));
                }
                reponse.avis.forEach(function (avis) {
                    ajouter(liste, el("li", { classe: "adm-mod-element" }, [
                        el("div", { classe: "adm-mod-element-tete" }, [
                            el("span", { classe: "sig-etoiles", "aria-label": avis.note + " sur 5" }, etoiles(avis.note)),
                            avis.sanction_type ? badge(avis.sanction_type, "") : null,
                            avis.membre ? el("span", { classe: "adm-doux" }, "à propos d'une décision concernant " + avis.membre) : null,
                            el("span", { classe: "adm-doux", title: dateComplete(avis.cree_le) }, ilYa(avis.cree_le))
                        ]),
                        avis.commentaire ? el("p", { classe: "adm-mod-texte" }, avis.commentaire) : el("p", { classe: "adm-doux" }, "Pas de commentaire.")
                    ]));
                });
                const pages = Math.max(1, Math.ceil(reponse.total / reponse.par_page));
                vider(pagination);
                if (pages > 1) {
                    ajouter(pagination, [
                        el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", disabled: reponse.page <= 1, onclick: function () { page -= 1; charger(); } }, "Précédent"),
                        el("span", { classe: "adm-doux" }, "Page " + reponse.page + " sur " + pages),
                        el("button", { classe: "adm-bouton adm-bouton-discret", type: "button", disabled: reponse.page >= pages, onclick: function () { page += 1; charger(); } }, "Suivant")
                    ]);
                }
                prete();
            } catch (erreur) {
                if (actif) {
                    afficherErreur(erreur, charger);
                }
            }
        }

        vider(contenu);
        ajouter(contenu, [
            entete,
            el("p", { classe: "adm-doux sig-explication" }, "Ce que pensent les membres des décisions de modération, laissé depuis leur tableau de bord."),
            resume,
            el("section", { classe: "adm-panneau" }, [el("div", { classe: "adm-panneau-tete" }, el("h2", { classe: "adm-panneau-titre" }, "Avis des membres")), liste, pagination])
        ]);
        ajouter(entete, ongletsDeLaFile("avis", 0));
        charger();
        return {
            demonter: function () {
                actif = false;
            }
        };
    }

    // ============================================================
    // 7. La pastille du menu
    // ============================================================
    // Le nombre de signalements à traiter, à côté de « Signalements » dans le menu.
    let pastilleMenu = null;

    async function majCompteur() {
        const lien = document.querySelector('.adm-nav-lien[data-vue="signalements"]');
        if (!lien) {
            return;
        }
        let reponse;
        try {
            const brut = await fetch("/api/admin/signalements/compteur", { credentials: "same-origin", headers: { Accept: "application/json" } });
            if (!brut.ok) {
                return;
            }
            reponse = await brut.json();
        } catch (erreur) {
            return;
        }
        if (!pastilleMenu) {
            pastilleMenu = el("span", { classe: "adm-nav-compteur", hidden: true });
            lien.appendChild(pastilleMenu);
        }
        if (reponse.ouverts) {
            pastilleMenu.textContent = String(reponse.ouverts);
            pastilleMenu.setAttribute("title", reponse.ouverts + " signalement(s) à traiter");
            pastilleMenu.setAttribute("aria-label", reponse.ouverts + " signalement(s) à traiter");
            pastilleMenu.hidden = false;
        } else {
            pastilleMenu.hidden = true;
        }
    }

    majCompteur();
    window.setInterval(function () {
        if (!document.hidden) {
            majCompteur();
        }
    }, 60000);

    // ============================================================
    // Point d'entrée, appelé par le routeur de admin.js
    // ============================================================
    // chemin : ["signalements"] ou ["signalements", "12"] ; parametres : ce qui suit « ? » dans l'adresse.
    function vue(chemin, parametres) {
        if (chemin[1] && /^\d+$/.test(chemin[1])) {
            return vueDetail(chemin[1]);
        }
        if (lireParametres(parametres).onglet === "avis") {
            return vueAvis(parametres);
        }
        return vueFile(parametres);
    }

    window.SignalementsAdmin = { vue: vue, majCompteur: majCompteur };
})();
