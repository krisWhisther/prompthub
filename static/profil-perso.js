// ============================================================
// PromptHub - profil-perso.js
// La page "Mon profil" (templates/profil_perso.html), façon Facebook :
//   1. réglages et état      2. outils d'affichage       3. onglet "Tout"
//   4. publications         5. onglet "À propos"        6. onglets Prompts / Favoris
//   7. onglet "Vidéos"      8. onglet "Ami(e)s"         9. navigation entre onglets et démarrage
// Les données viennent de GET /api/espace/profil (voir espace.py).
// ============================================================

(function () {
    "use strict";

    const el = window.PromptHub.el;
    const avatar = window.PromptHub.avatar;
    const envoyerJson = window.PromptHub.envoyerJson;
    const appelerApi = window.PromptHub.appelerApi;
    const dateRelative = window.PromptHub.dateRelative;
    const moisAnnee = window.PromptHub.moisAnnee;
    const copier = window.PromptHub.copier;

    // ---------- 1. Réglages et état ----------
    const URL_PROFIL = "/api/espace/profil";
    const URL_VIDEOS = "/api/espace/videos";
    const ONGLETS = ["tout", "a-propos", "prompts", "favoris", "videos", "amis"];
    const NB_COUVERTURES = 6;

    // Les sections de l'onglet "À propos". Chaque champ correspond à un champ du serveur
    // (CHAMPS_TEXTE dans espace.py) ; "lecture" = informations affichées mais non modifiables ici.
    const SECTIONS_APROPOS = [
        {
            id: "intro",
            titre: "Intro",
            champs: [
                { cle: "bio", libelle: "Bio", type: "textarea", max: 300, aide: "Présente-toi en quelques lignes (300 caractères)." },
                { cle: "titre", libelle: "Titre ou activité", max: 80, aide: "Par exemple : Prompt engineer, étudiant en informatique." },
                { cle: "ville", libelle: "Ville", max: 80 }
            ]
        },
        {
            id: "perso",
            titre: "Informations personnelles",
            lecture: [
                { libelle: "Pseudo", valeur: function (donnees) { return donnees.compte.pseudo; } },
                { libelle: "Nom complet", valeur: function (donnees) { return (donnees.compte.prenom + " " + donnees.compte.nom).trim(); } }
            ],
            champs: [
                { cle: "date_naissance", libelle: "Date de naissance", type: "date" },
                { cle: "langues", libelle: "Langues parlées", max: 120, aide: "Par exemple : français, anglais." }
            ]
        },
        {
            id: "liens",
            titre: "Liens",
            champs: [
                { cle: "site_web", libelle: "Site web", type: "url", max: 200, aide: "Ton site ou portfolio." },
                { cle: "lien_reseau", libelle: "Profil sur un réseau", type: "url", max: 200, aide: "GitHub, LinkedIn, X..." }
            ]
        },
        {
            id: "interets",
            titre: "Centres d'intérêt",
            champs: [
                { cle: "centres_interet", libelle: "Centres d'intérêt", type: "interets", max: 240, aide: "Sépare-les par des virgules (12 au plus)." }
            ]
        },
        {
            id: "experience",
            titre: "Expérience professionnelle",
            champs: [
                { cle: "metier", libelle: "Poste", max: 80 },
                { cle: "entreprise", libelle: "Entreprise", max: 80 }
            ]
        },
        {
            id: "formation",
            titre: "Formation",
            champs: [
                { cle: "formation", libelle: "Diplôme ou parcours", max: 120 },
                { cle: "ecole", libelle: "Établissement", max: 120 }
            ]
        },
        {
            id: "contact",
            titre: "Coordonnées",
            lecture: [
                { libelle: "E-mail du compte (visible par toi seul)", valeur: function (donnees) { return donnees.compte.email; } }
            ],
            champs: [
                { cle: "contact_public", libelle: "Contact à afficher", max: 120, aide: "Un moyen de te joindre, si tu veux." }
            ]
        }
    ];

    const etat = {
        donnees: null,          // la réponse de /api/espace/profil
        onglet: document.body.dataset.onglet || "tout",
        vue: "liste",           // "liste" ou "grille" (onglet Tout)
        section: "intro",       // section ouverte dans "À propos"
        edition: null           // id de la section en cours de modification
    };

    const contenu = document.getElementById("profil-contenu");
    const messageProfil = document.getElementById("profil-message");
    const couverture = document.getElementById("profil-couverture");
    const boutonCouverture = document.getElementById("bouton-couverture");
    const boutonModifier = document.getElementById("bouton-modifier");
    const chiffres = document.getElementById("profil-chiffres");
    const sousTitre = document.getElementById("profil-sous-titre");
    const liensOnglets = Array.from(document.querySelectorAll(".profil-onglet"));

    // ---------- 2. Outils d'affichage ----------
    function infos() {
        return etat.donnees.infos || {};
    }

    function pluriel(nombre, singulier, plurielTexte) {
        return nombre + " " + (nombre > 1 ? plurielTexte : singulier);
    }

    function afficherMessage(texte, type) {
        messageProfil.textContent = texte;
        messageProfil.className = type ? "message " + type : "message";
        if (texte && type === "ok") {
            window.setTimeout(function () {
                if (messageProfil.textContent === texte) {
                    messageProfil.textContent = "";
                }
            }, 3500);
        }
    }

    // "2004-06-07" -> "7 juin 2004" (sans passer par un fuseau horaire).
    function formaterNaissance(texte) {
        const morceaux = texte.split("-").map(Number);
        if (morceaux.length !== 3 || morceaux.some(Number.isNaN)) {
            return texte;
        }
        return new Date(morceaux[0], morceaux[1] - 1, morceaux[2])
            .toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
    }

    function lienExterne(adresse) {
        return el("a", { href: adresse, target: "_blank", rel: "noopener noreferrer" }, adresse.replace(/^https?:\/\//, ""));
    }

    function carte(titre, actions, ...enfants) {
        return el("section", { className: "carte-espace" },
            el("div", { className: "carte-entete-ligne" }, el("h2", {}, titre), actions),
            ...enfants);
    }

    function etatVide(texte, lien) {
        const bloc = el("div", { className: "etat-vide" }, el("p", {}, texte));
        if (lien) {
            bloc.append(el("a", { className: "bouton bouton-principal", href: lien.href }, lien.texte));
        }
        return bloc;
    }

    // L'en-tête de la page : chiffres, sous-titre, couverture.
    function afficherEntete() {
        const stats = etat.donnees.statistiques;
        const infosProfil = infos();
        chiffres.textContent = [
            pluriel(stats.amis, "ami", "amis"),
            pluriel(stats.prompts, "prompt", "prompts"),
            pluriel(stats.favoris_recus, "favori reçu", "favoris reçus")
        ].join(" · ");
        const resume = [infosProfil.titre, infosProfil.ville].filter(Boolean).join(" · ");
        sousTitre.textContent = resume || "Membre depuis " + moisAnnee(etat.donnees.compte.cree_le);
        couverture.dataset.couverture = String(Number(infosProfil.couverture) || 0);
    }

    // ---------- 3. Onglet "Tout" ----------
    function ligneInfo(puce, ...enfants) {
        return el("li", {}, el("span", { className: "puce-info", "aria-hidden": "true" }, puce), el("span", {}, ...enfants));
    }

    function carteInformations() {
        const i = infos();
        const lignes = [];
        if (i.date_naissance) {
            lignes.push(ligneInfo("🎂", "Né(e) le " + formaterNaissance(i.date_naissance)));
        }
        if (i.ville) {
            lignes.push(ligneInfo("📍", "Habite à " + i.ville));
        }
        if (i.metier || i.entreprise) {
            lignes.push(ligneInfo("💼", [i.metier, i.entreprise].filter(Boolean).join(" chez ")));
        }
        if (i.formation || i.ecole) {
            lignes.push(ligneInfo("🎓", [i.formation, i.ecole].filter(Boolean).join(" · ")));
        }
        if (i.langues) {
            lignes.push(ligneInfo("💬", "Parle " + i.langues));
        }
        if (i.site_web) {
            lignes.push(ligneInfo("🌐", lienExterne(i.site_web)));
        }
        if (i.lien_reseau) {
            lignes.push(ligneInfo("🔗", lienExterne(i.lien_reseau)));
        }
        lignes.push(ligneInfo("🗓️", "Membre depuis " + moisAnnee(etat.donnees.compte.cree_le)));

        const crayon = el("button", {
            className: "bouton-rond-petit",
            type: "button",
            title: "Modifier mes informations",
            "aria-label": "Modifier mes informations",
            onclick: function () {
                ouvrirApropos("perso");
            }
        }, "✎");

        const bio = i.bio ? el("p", { className: "texte-doux", style: "margin-bottom: 0.9rem; white-space: pre-wrap;" }, i.bio) : null;
        return carte("Informations personnelles", crayon, bio, el("ul", { className: "liste-infos" }, ...lignes));
    }

    function carteALaUne() {
        const prompts = etat.donnees.prompts;
        if (prompts.length === 0) {
            return carte("À la une", null,
                el("p", { className: "texte-doux petit" }, "Ton prompt le plus aimé apparaîtra ici dès que tu en auras publié un."));
        }
        const meilleur = prompts.reduce(function (courant, prompt) {
            const score = prompt.nb_favoris * 10 + (prompt.moyenne || 0);
            return score > courant.score ? { score: score, prompt: prompt } : courant;
        }, { score: -1, prompt: prompts[0] }).prompt;
        return carte("À la une", null, creerPublication(meilleur, { court: true }));
    }

    function carteAmis() {
        return carte("Ami(e)s", el("a", { className: "lien-discret", href: "/mon-profil/amis" }, "Tout voir"),
            el("p", { className: "texte-doux petit" }, pluriel(etat.donnees.statistiques.amis, "ami", "amis")),
            el("p", { className: "texte-doux petit", style: "margin-top: 0.5rem;" },
                "Les invitations d'amis arrivent bientôt : tu pourras inviter les membres que tu croises dans la bibliothèque."));
    }

    function carteStatistiques() {
        const stats = etat.donnees.statistiques;
        const moyenne = stats.moyenne_recue === null ? "—" : stats.moyenne_recue.toString().replace(".", ",") + " ★";
        function bloc(valeur, libelle) {
            return el("div", { className: "stat-bloc" }, el("strong", {}, String(valeur)), el("span", {}, libelle));
        }
        return carte("Statistiques", null, el("div", { className: "stats-grille" },
            bloc(stats.prompts, "prompts publiés"),
            bloc(stats.favoris_recus, "favoris reçus"),
            bloc(moyenne, "note moyenne reçue"),
            bloc(stats.commentaires_ecrits, "commentaires écrits")));
    }

    function carteComposer() {
        return el("section", { className: "carte-espace" },
            el("div", { className: "composer" },
                avatar(etat.donnees.compte.pseudo),
                el("a", { className: "composer-champ", href: "/bibliotheque" }, "Un nouveau prompt à partager ?")),
            el("div", { className: "composer-actions" },
                el("a", { className: "bouton bouton-discret", href: "/bibliotheque" }, "📝 Publier un prompt"),
                el("a", { className: "bouton bouton-discret", href: "/mon-profil/videos" }, "🎬 Ajouter une vidéo")));
    }

    function cartePublications() {
        const basculeVue = el("div", { className: "bascule-vue", role: "group", "aria-label": "Mode d'affichage" },
            ...["liste", "grille"].map(function (vue) {
                return el("button", {
                    type: "button",
                    "aria-pressed": etat.vue === vue ? "true" : "false",
                    onclick: function () {
                        etat.vue = vue;
                        afficherOnglet();
                    }
                }, vue === "liste" ? "Vue liste" : "Vue grille");
            }));
        return carte("Publications", basculeVue,
            listePublications(etat.donnees.prompts, { grille: etat.vue === "grille" }));
    }

    // Sur petit écran (voir espace.css, section 11), « Ami(e)s » remonte au-dessus de « À la une » et la carte
    // « Statistiques » disparaît : ces trois cartes reçoivent une classe pour que le CSS puisse les repérer.
    function vueTout() {
        const aLaUne = carteALaUne();
        aLaUne.classList.add("carte-a-la-une");
        const amis = carteAmis();
        amis.classList.add("carte-amis");
        const statistiques = carteStatistiques();
        statistiques.classList.add("carte-statistiques");
        return el("div", { className: "profil-grille" },
            el("div", { className: "profil-colonne" }, carteInformations(), aLaUne, amis, statistiques),
            el("div", { className: "profil-colonne" }, carteComposer(), cartePublications()));
    }

    // ---------- 4. Publications (les prompts) ----------
    function etoilesTexte(prompt) {
        if (prompt.moyenne === null) {
            return "Pas encore noté";
        }
        return prompt.moyenne.toString().replace(".", ",") + " ★ (" + prompt.nb_notes + ")";
    }

    function creerPublication(prompt, options) {
        const choix = options || {};
        const pied = el("div", { className: "publication-pied" },
            el("div", { className: "publication-chiffres" },
                el("span", {}, etoilesTexte(prompt)),
                el("span", {}, "♥ " + prompt.nb_favoris),
                el("span", {}, "💬 " + prompt.nb_commentaires)),
            el("div", { className: "publication-actions" },
                el("button", {
                    className: "bouton bouton-discret",
                    type: "button",
                    onclick: function (evenement) {
                        copier(prompt.contenu, evenement.currentTarget);
                    }
                }, "Copier"),
                el("a", { className: "bouton bouton-discret", href: "/bibliotheque" }, "Bibliothèque")));

        const tags = prompt.tags.length > 0
            ? el("ul", { className: "puces-tags", "aria-label": "Tags" }, ...prompt.tags.map(function (tag) {
                return el("li", {}, "#" + tag);
            }))
            : null;

        return el("article", { className: "publication" },
            el("header", { className: "publication-entete" },
                avatar(prompt.auteur),
                el("div", { className: "publication-qui" },
                    el("strong", {}, prompt.auteur),
                    el("span", {}, dateRelative(prompt.cree_le))),
                el("span", { className: "badge" }, prompt.categorie)),
            el("h3", {}, prompt.titre),
            choix.court ? null : el("p", { className: "publication-texte" }, prompt.contenu),
            choix.court ? null : tags,
            pied);
    }

    function listePublications(prompts, options) {
        if (prompts.length === 0) {
            return etatVide("Rien à afficher pour l'instant.", { href: "/bibliotheque", texte: "Ouvrir la bibliothèque" });
        }
        const fil = el("div", { className: "fil-publications" + (options.grille ? " en-grille" : "") },
            ...prompts.map(function (prompt) {
                return creerPublication(prompt);
            }));
        return fil;
    }

    // ---------- 5. Onglet "À propos" ----------
    function valeurChamp(champ) {
        const valeur = infos()[champ.cle];
        if (!valeur) {
            return el("span", { className: "valeur-vide" }, "Non renseigné");
        }
        if (champ.type === "url") {
            return lienExterne(valeur);
        }
        if (champ.type === "date") {
            return document.createTextNode(formaterNaissance(valeur));
        }
        if (champ.type === "interets") {
            return el("ul", { className: "chips-interets" }, ...valeur.split(",").map(function (mot) {
                return el("li", {}, mot.trim());
            }));
        }
        return document.createTextNode(valeur);
    }

    function ligneApropos(libelle, valeur) {
        return el("div", { className: "apropos-ligne" }, el("div", {}, el("dt", {}, libelle), el("dd", {}, valeur)));
    }

    function afficherSection(section) {
        const lignes = [];
        (section.lecture || []).forEach(function (ligne) {
            lignes.push(ligneApropos(ligne.libelle, ligne.valeur(etat.donnees) || "—"));
        });
        section.champs.forEach(function (champ) {
            lignes.push(ligneApropos(champ.libelle, valeurChamp(champ)));
        });
        return el("dl", { style: "margin: 0;" }, ...lignes);
    }

    function creerChampFormulaire(champ) {
        const identifiant = "champ-" + champ.cle;
        const valeur = infos()[champ.cle] || "";
        let saisie;
        if (champ.type === "textarea") {
            saisie = el("textarea", { id: identifiant, name: champ.cle, maxLength: champ.max, rows: 4, value: valeur });
        } else {
            saisie = el("input", {
                id: identifiant,
                name: champ.cle,
                type: champ.type === "url" ? "text" : (champ.type === "date" ? "date" : "text"),
                maxLength: champ.max,
                value: valeur,
                inputMode: champ.type === "url" ? "url" : null,
                max: champ.type === "date" ? new Date().toISOString().slice(0, 10) : null,
                autocomplete: "off"
            });
        }
        return el("div", { className: "champ" },
            el("label", { htmlFor: identifiant }, champ.libelle),
            saisie,
            champ.aide ? el("small", {}, champ.aide) : null);
    }

    function formulaireSection(section) {
        const erreur = el("p", { className: "message erreur", role: "alert" });
        const bouton = el("button", { className: "bouton bouton-principal", type: "submit" }, "Enregistrer");
        const lectureSeule = (section.lecture || []).map(function (ligne) {
            return ligneApropos(ligne.libelle, ligne.valeur(etat.donnees) || "—");
        });
        const formulaire = el("form", { className: "formulaire-profil", noValidate: true },
            lectureSeule.length > 0 ? el("dl", { style: "margin: 0;" }, ...lectureSeule) : null,
            ...section.champs.map(creerChampFormulaire),
            el("div", { className: "formulaire-profil-actions" },
                bouton,
                el("button", {
                    className: "bouton bouton-discret",
                    type: "button",
                    onclick: function () {
                        etat.edition = null;
                        afficherOnglet();
                    }
                }, "Annuler"),
                erreur));

        formulaire.addEventListener("submit", async function (evenement) {
            evenement.preventDefault();
            const corps = {};
            section.champs.forEach(function (champ) {
                corps[champ.cle] = formulaire.elements[champ.cle].value;
            });
            bouton.disabled = true;
            erreur.textContent = "";
            try {
                const reponse = await envoyerJson(URL_PROFIL, "PUT", corps);
                etat.donnees.infos = reponse.infos;
                etat.edition = null;
                afficherEntete();
                afficherOnglet();
                afficherMessage("Enregistré ✓", "ok");
            } catch (probleme) {
                erreur.textContent = probleme.message;
                bouton.disabled = false;
            }
        });
        return formulaire;
    }

    function vueApropos() {
        const menu = el("nav", { className: "carte-espace apropos-menu", "aria-label": "Sections de À propos" },
            el("h2", {}, "À propos"),
            ...SECTIONS_APROPOS.map(function (section) {
                return el("button", {
                    type: "button",
                    "aria-current": etat.section === section.id ? "true" : null,
                    onclick: function () {
                        etat.section = section.id;
                        etat.edition = null;
                        afficherOnglet();
                    }
                }, section.titre);
            }));

        const section = SECTIONS_APROPOS.find(function (candidate) {
            return candidate.id === etat.section;
        }) || SECTIONS_APROPOS[0];
        const enEdition = etat.edition === section.id;

        const crayon = el("button", {
            className: "bouton-rond-petit",
            type: "button",
            title: enEdition ? "Annuler" : "Modifier cette section",
            "aria-label": enEdition ? "Annuler" : "Modifier cette section",
            onclick: function () {
                etat.edition = enEdition ? null : section.id;
                afficherOnglet();
            }
        }, enEdition ? "✕" : "✎");

        const panneau = el("section", { className: "carte-espace apropos-section" },
            el("div", { className: "carte-entete-ligne" }, el("h2", {}, section.titre), crayon),
            enEdition ? formulaireSection(section) : afficherSection(section));

        return el("div", { className: "apropos" }, menu, panneau);
    }

    function ouvrirApropos(idSection) {
        etat.section = idSection;
        etat.edition = idSection;
        aller("a-propos", true);
    }

    // ---------- 6. Onglets Prompts et Favoris ----------
    function vuePrompts() {
        const prompts = etat.donnees.prompts;
        return carte("Mes prompts (" + prompts.length + ")",
            el("a", { className: "bouton bouton-principal", href: "/bibliotheque" }, "Publier un prompt"),
            prompts.length === 0
                ? etatVide("Tu n'as pas encore publié de prompt.", { href: "/bibliotheque", texte: "Publier mon premier prompt" })
                : listePublications(prompts, { grille: true }));
    }

    function vueFavoris() {
        const favoris = etat.donnees.favoris;
        return carte("Mes favoris (" + favoris.length + ")", null,
            favoris.length === 0
                ? etatVide("Tu n'as pas encore de favori. Clique sur le cœur d'un prompt dans la bibliothèque.", { href: "/bibliotheque", texte: "Parcourir la bibliothèque" })
                : listePublications(favoris, { grille: true }));
    }

    // ---------- 7. Onglet "Vidéos" ----------
    // Une vidéo s'affiche d'abord comme une image avec un bouton ▶ : le lecteur (YouTube,
    // Vimeo ou fichier) ne se charge qu'au clic, ce qui garde la page légère.
    function creerLecteur(video) {
        const zone = el("div", { className: "video-lecteur" });
        if (video.miniature) {
            zone.style.setProperty("--miniature", "url('" + video.miniature + "')");
        }
        const facade = el("button", {
            className: "video-facade",
            type: "button",
            "aria-label": "Lire la vidéo : " + video.titre
        }, el("span", { className: "video-lecture-pastille", "aria-hidden": "true" }, "▶"));

        facade.addEventListener("click", function () {
            let lecteur;
            if (video.genre === "fichier") {
                lecteur = el("video", { src: video.integration, controls: true, autoplay: true, preload: "auto" });
            } else {
                lecteur = el("iframe", {
                    src: video.integration + (video.integration.indexOf("?") === -1 ? "?" : "&") + "autoplay=1",
                    title: video.titre,
                    allow: "autoplay; encrypted-media; picture-in-picture; fullscreen",
                    allowFullscreen: true,
                    referrerPolicy: "strict-origin-when-cross-origin"
                });
            }
            facade.remove();
            zone.append(lecteur);
        });
        zone.append(facade);
        return zone;
    }

    function creerCarteVideo(video) {
        const supprimer = el("button", {
            className: "bouton bouton-discret bouton-supprimer",
            type: "button",
            onclick: async function (evenement) {
                if (!window.confirm("Supprimer cette vidéo ?")) {
                    return;
                }
                const bouton = evenement.currentTarget;
                bouton.disabled = true;
                try {
                    await appelerApi(URL_VIDEOS + "/" + video.id, { method: "DELETE" });
                    etat.donnees.videos = etat.donnees.videos.filter(function (autre) {
                        return autre.id !== video.id;
                    });
                    afficherOnglet();
                } catch (probleme) {
                    afficherMessage(probleme.message, "erreur");
                    bouton.disabled = false;
                }
            }
        }, "Supprimer");

        return el("article", { className: "carte-video" },
            creerLecteur(video),
            el("div", { className: "carte-video-corps" },
                el("h3", {}, video.titre),
                video.prompt_titre ? el("p", {}, "Illustre le prompt : " + video.prompt_titre) : null,
                video.description ? el("p", {}, video.description) : null,
                el("div", { className: "carte-video-pied" }, el("span", {}, dateRelative(video.cree_le)), supprimer)));
    }

    function formulaireVideo() {
        const erreur = el("p", { className: "message erreur", role: "alert" });
        const bouton = el("button", { className: "bouton bouton-principal", type: "submit" }, "Publier la vidéo");

        const choixPrompt = el("select", { id: "video-prompt", name: "prompt_id" },
            el("option", { value: "" }, "Aucun prompt en particulier"),
            ...etat.donnees.prompts.map(function (prompt) {
                return el("option", { value: String(prompt.id) }, prompt.titre);
            }));

        const formulaire = el("form", { className: "formulaire-profil", noValidate: true },
            el("div", { className: "champ" },
                el("label", { htmlFor: "video-titre" }, "Titre"),
                el("input", { id: "video-titre", name: "titre", type: "text", maxLength: 100, autocomplete: "off", placeholder: "Ex. : Un logo en 30 secondes avec ce prompt" })),
            el("div", { className: "champ" },
                el("label", { htmlFor: "video-url" }, "Lien de la vidéo"),
                el("input", { id: "video-url", name: "url", type: "text", autocomplete: "off", placeholder: "https://www.youtube.com/watch?v=..." }),
                el("small", {}, "YouTube, Vimeo, ou un fichier .mp4 / .webm en https.")),
            el("div", { className: "champ" },
                el("label", { htmlFor: "video-description" }, "Description (facultative)"),
                el("textarea", { id: "video-description", name: "description", maxLength: 400, rows: 3, placeholder: "Ce que la vidéo montre : le résultat obtenu, les réglages..." })),
            el("div", { className: "champ" },
                el("label", { htmlFor: "video-prompt" }, "Prompt illustré (facultatif)"),
                choixPrompt),
            el("div", { className: "formulaire-profil-actions" }, bouton, erreur));

        formulaire.addEventListener("submit", async function (evenement) {
            evenement.preventDefault();
            bouton.disabled = true;
            erreur.textContent = "";
            const valeurPrompt = formulaire.elements.prompt_id.value;
            try {
                const video = await envoyerJson(URL_VIDEOS, "POST", {
                    titre: formulaire.elements.titre.value,
                    url: formulaire.elements.url.value,
                    description: formulaire.elements.description.value,
                    prompt_id: valeurPrompt ? Number(valeurPrompt) : null
                });
                etat.donnees.videos.unshift(video);
                afficherOnglet();
                afficherMessage("Vidéo publiée ✓", "ok");
            } catch (probleme) {
                erreur.textContent = probleme.message;
                bouton.disabled = false;
            }
        });
        return formulaire;
    }

    function vueVideos() {
        const videos = etat.donnees.videos;
        return el("div", {},
            carte("Publier une vidéo", null,
                el("p", { className: "texte-doux petit", style: "margin-bottom: 0.9rem;" },
                    "Montre l'efficacité d'un de tes prompts : une courte vidéo du résultat vaut mille mots. Les vidéos sont facultatives."),
                formulaireVideo()),
            carte("Mes vidéos (" + videos.length + ")", null,
                videos.length === 0
                    ? etatVide("Tu n'as pas encore publié de vidéo.")
                    : el("div", { className: "grille-videos" }, ...videos.map(creerCarteVideo))));
    }

    // ---------- 8. Onglet "Ami(e)s" ----------
    function vueAmis() {
        return carte("Ami(e)s", null,
            el("div", { className: "etat-vide" },
                el("p", { style: "font-size: 1.1rem; font-weight: 700;" }, pluriel(etat.donnees.statistiques.amis, "ami", "amis")),
                el("p", { style: "margin-top: 0.6rem;" },
                    "Les invitations d'amis arrivent bientôt : inviter un membre, accepter ou refuser une invitation, et voir ici la liste de tes amis."),
                el("a", { className: "bouton bouton-discret", href: "/espace/invitations" }, "En savoir plus")));
    }

    // ---------- 9. Navigation entre onglets et démarrage ----------
    function afficherOnglet() {
        liensOnglets.forEach(function (lien) {
            const actif = lien.dataset.onglet === etat.onglet;
            lien.setAttribute("aria-selected", actif ? "true" : "false");
            if (actif) {
                lien.setAttribute("aria-current", "page");
            } else {
                lien.removeAttribute("aria-current");
            }
        });
        if (!etat.donnees) {
            return;
        }
        const vues = {
            "tout": vueTout,
            "a-propos": vueApropos,
            "prompts": vuePrompts,
            "favoris": vueFavoris,
            "videos": vueVideos,
            "amis": vueAmis
        };
        contenu.replaceChildren(vues[etat.onglet]());
    }

    function chemin(onglet) {
        return onglet === "tout" ? "/mon-profil" : "/mon-profil/" + onglet;
    }

    function ongletDepuisAdresse() {
        const morceaux = window.location.pathname.replace(/\/+$/, "").split("/");
        const dernier = morceaux[morceaux.length - 1];
        return ONGLETS.indexOf(dernier) !== -1 && morceaux.length > 2 ? dernier : "tout";
    }

    // Change d'onglet sans recharger la page, mais avec une vraie adresse (retour arrière
    // du navigateur, lien à copier, menu latéral...).
    function aller(onglet, faireDefiler) {
        etat.onglet = onglet;
        window.history.pushState({ onglet: onglet }, "", chemin(onglet));
        window.dispatchEvent(new Event("prompthub:navigation"));
        afficherOnglet();
        if (faireDefiler) {
            contenu.scrollIntoView({ block: "start" });
        }
    }

    liensOnglets.forEach(function (lien) {
        lien.addEventListener("click", function (evenement) {
            if (evenement.metaKey || evenement.ctrlKey || evenement.shiftKey || evenement.button !== 0) {
                return;
            }
            evenement.preventDefault();
            if (lien.dataset.onglet !== etat.onglet) {
                etat.edition = null;
                aller(lien.dataset.onglet, false);
            }
        });
    });

    window.addEventListener("popstate", function () {
        etat.onglet = ongletDepuisAdresse();
        etat.edition = null;
        afficherOnglet();
    });

    boutonModifier.addEventListener("click", function () {
        ouvrirApropos("intro");
    });

    // Le bouton de la couverture fait défiler six ambiances de couleurs.
    boutonCouverture.addEventListener("click", async function () {
        if (!etat.donnees) {
            return;
        }
        const suivante = ((Number(infos().couverture) || 0) + 1) % NB_COUVERTURES;
        etat.donnees.infos.couverture = suivante;
        afficherEntete();
        try {
            const reponse = await envoyerJson(URL_PROFIL, "PUT", { couverture: suivante });
            etat.donnees.infos = reponse.infos;
        } catch (probleme) {
            afficherMessage(probleme.message, "erreur");
        }
    });

    async function demarrer() {
        etat.onglet = ongletDepuisAdresse();
        afficherOnglet();
        try {
            etat.donnees = await appelerApi(URL_PROFIL);
            afficherEntete();
            afficherOnglet();
        } catch (probleme) {
            contenu.replaceChildren(etatVide("Impossible de charger ton profil : " + probleme.message));
        }
    }

    demarrer();
})();
