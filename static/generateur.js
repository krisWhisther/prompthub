// ============================================================
// PromptHub - generateur.js
// La page /generateur :
//   1. lire les mots-clés et les choix de "Affiner"     2. appeler POST /api/generateur
//   3. afficher ce qui a été compris et les 3 versions  4. copier le texte
//   5. publier dans la bibliothèque (POST /api/prompts, la même route que le formulaire de l'accueil)
//   6. partir d'une idée : arrivée depuis l'accueil (?mots=...&categorie=...) et bouton « Une idée au hasard »
// Les petits outils (el, envoyerJson, copier) viennent de espace.js (window.PromptHub).
// ============================================================

(function () {
    "use strict";

    const PromptHub = window.PromptHub;
    const el = PromptHub.el;

    const LONGUEUR_MAX_SAISIE = 300;
    const LONGUEUR_MIN_PROMPT = 10;
    const LONGUEUR_MAX_PROMPT = 500;

    const champMots = document.getElementById("gen-mots");
    const compteurSaisie = document.getElementById("gen-compteur-saisie");
    const formulaire = document.getElementById("gen-formulaire");
    const boutonGenerer = document.getElementById("gen-generer");
    const boutonAutre = document.getElementById("gen-autre");
    const boutonIdee = document.getElementById("gen-idee");
    const choixCategorie = document.getElementById("gen-categorie-choix");
    const blocAffiner = document.querySelector(".gen-affiner");
    const message = document.getElementById("gen-message");
    const blocCompris = document.getElementById("gen-compris");
    const listePuces = document.getElementById("gen-puces");
    const blocConseils = document.getElementById("gen-conseils");
    const listeConseils = document.getElementById("gen-liste-conseils");

    const badgeCategorie = document.getElementById("gen-badge-categorie");
    const etatVide = document.getElementById("gen-vide");
    const contenu = document.getElementById("gen-contenu");
    const onglets = document.getElementById("gen-onglets");
    const zoneTexte = document.getElementById("gen-texte");
    const compteur = document.getElementById("gen-compteur");
    const boutonCopier = document.getElementById("gen-copier");
    const boutonPublierOuvrir = document.getElementById("gen-publier-ouvrir");
    const alerteARemplir = document.getElementById("gen-a-remplir");

    const formulairePublication = document.getElementById("gen-publication");
    const connexionRequise = document.getElementById("gen-connexion-requise");
    const champsPublication = document.getElementById("gen-champs-publication");
    const champTitre = document.getElementById("gen-titre-pub");
    const champCategorie = document.getElementById("gen-categorie-pub");
    const champTags = document.getElementById("gen-tags-pub");
    const boutonPublier = document.getElementById("gen-publier");
    const boutonAnnuler = document.getElementById("gen-publier-annuler");
    const messagePublication = document.getElementById("gen-message-pub");

    // L'état de la page : le dernier résultat, la graine de formulation, l'onglet ouvert
    // et le texte modifié à la main de chaque version (pour ne pas le perdre en changeant d'onglet).
    let resultat = null;
    let graine = 0;
    let varianteActive = "complet";
    let editions = {};
    let enCours = false;

    // ---------- 1. Lire le formulaire ----------
    function lireFormulaire() {
        const corps = { mots_cles: champMots.value.trim() };
        document.querySelectorAll("select[data-cle]").forEach(function (select) {
            corps[select.dataset.cle] = select.value;
        });
        return corps;
    }

    function majCompteurSaisie() {
        compteurSaisie.textContent = champMots.value.length + " / " + LONGUEUR_MAX_SAISIE;
    }

    function afficherMessage(texte, genre) {
        message.textContent = texte;
        message.className = "message" + (genre ? " " + genre : "");
    }

    // ---------- 2. Appeler le serveur ----------
    async function generer(nouvelleGraine) {
        if (enCours) {
            return;
        }
        const corps = lireFormulaire();
        if (!corps.mots_cles) {
            afficherMessage("Écris au moins un mot-clé.", "erreur");
            champMots.focus();
            return;
        }
        corps.graine = nouvelleGraine;

        enCours = true;
        boutonGenerer.disabled = true;
        boutonAutre.disabled = true;
        boutonGenerer.textContent = "Génération…";
        afficherMessage("");
        try {
            const donnees = await PromptHub.envoyerJson("/api/generateur", "POST", corps);
            afficherResultat(donnees);
        } catch (erreur) {
            afficherMessage(erreur.message, "erreur");
            boutonAutre.disabled = resultat === null;
        } finally {
            enCours = false;
            boutonGenerer.disabled = false;
            boutonGenerer.textContent = "Générer";
        }
    }

    // ---------- 3. Afficher le résultat ----------
    function afficherResultat(donnees) {
        resultat = donnees;
        graine = donnees.graine;
        editions = {};
        varianteActive = "complet";

        badgeCategorie.textContent = donnees.categorie;
        badgeCategorie.title = donnees.categorie_devinee ? "Catégorie devinée à partir de tes mots" : "Catégorie choisie par toi";
        badgeCategorie.hidden = false;

        listePuces.replaceChildren();
        donnees.compris.forEach(function (entree) {
            listePuces.append(el("li", { className: "gen-puce" }, el("b", {}, entree.etiquette), entree.valeur));
        });
        blocCompris.hidden = donnees.compris.length === 0;

        listeConseils.replaceChildren();
        donnees.conseils.forEach(function (conseil) {
            listeConseils.append(el("li", {}, conseil));
        });
        blocConseils.hidden = donnees.conseils.length === 0;

        champTitre.value = donnees.titre;
        champCategorie.value = donnees.categorie;
        champTags.value = donnees.tags.join(", ");
        formulairePublication.hidden = true;
        boutonPublierOuvrir.setAttribute("aria-expanded", "false");
        messagePublication.textContent = "";
        messagePublication.className = "message";
        champsPublication.hidden = false;
        connexionRequise.hidden = true;

        if (donnees.a_remplir.length > 0) {
            alerteARemplir.textContent = "À compléter avant d'utiliser le prompt : " + donnees.a_remplir.join("  ");
            alerteARemplir.hidden = false;
        } else {
            alerteARemplir.hidden = true;
        }

        etatVide.hidden = true;
        contenu.hidden = false;
        boutonAutre.disabled = false;
        construireOnglets();
        ouvrirVariante("complet");

        // Sur un petit écran, le résultat est sous la saisie : on y amène la personne.
        if (window.matchMedia("(max-width: 899px)").matches) {
            const reduit = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
            document.getElementById("gen-titre-resultat").scrollIntoView({ behavior: reduit ? "auto" : "smooth", block: "start" });
        }
    }

    function texteDeLaVariante(cle) {
        if (Object.prototype.hasOwnProperty.call(editions, cle)) {
            return editions[cle];
        }
        return resultat.prompts.find(function (prompt) { return prompt.cle === cle; }).texte;
    }

    function construireOnglets() {
        onglets.replaceChildren();
        resultat.prompts.forEach(function (prompt) {
            const onglet = el("button", {
                type: "button",
                className: "gen-onglet",
                role: "tab",
                id: "gen-onglet-" + prompt.cle,
                dataset: { cle: prompt.cle },
                onclick: function () { ouvrirVariante(prompt.cle); },
                onkeydown: toucheSurOnglet
            }, prompt.nom, el("small", { dataset: { longueur: prompt.cle } }, prompt.longueur + " car."));
            onglets.append(onglet);
        });
    }

    function toucheSurOnglet(evenement) {
        if (evenement.key !== "ArrowRight" && evenement.key !== "ArrowLeft") {
            return;
        }
        const liste = Array.from(onglets.children);
        const position = liste.indexOf(evenement.currentTarget);
        const decalage = evenement.key === "ArrowRight" ? 1 : -1;
        const suivant = liste[(position + decalage + liste.length) % liste.length];
        suivant.focus();
        ouvrirVariante(suivant.dataset.cle);
        evenement.preventDefault();
    }

    function ouvrirVariante(cle) {
        // Ce qui a été modifié à la main est déjà gardé dans `editions` (voir l'écouteur "input").
        varianteActive = cle;
        zoneTexte.value = texteDeLaVariante(cle);
        Array.from(onglets.children).forEach(function (onglet) {
            const actif = onglet.dataset.cle === cle;
            onglet.setAttribute("aria-selected", actif ? "true" : "false");
            onglet.tabIndex = actif ? 0 : -1;
        });
        zoneTexte.setAttribute("aria-labelledby", "gen-onglet-" + cle);
        ajusterHauteur();
        majCompteur();
    }

    function ajusterHauteur() {
        zoneTexte.style.height = "auto";
        zoneTexte.style.height = Math.min(zoneTexte.scrollHeight + 2, window.innerHeight * 0.7) + "px";
    }

    function majCompteur() {
        const longueur = zoneTexte.value.trim().length;
        const trop = longueur > LONGUEUR_MAX_PROMPT;
        compteur.textContent = longueur + " caractères"
            + (trop ? " : trop long pour la bibliothèque (500 au maximum), mais parfait à copier" : "");
        compteur.classList.toggle("depasse", trop);
        const petite = onglets.querySelector('[data-longueur="' + varianteActive + '"]');
        if (petite) {
            petite.textContent = zoneTexte.value.length + " car.";
        }
        majBoutonPublier();
    }

    function longueurPublicable() {
        const longueur = zoneTexte.value.trim().length;
        return longueur >= LONGUEUR_MIN_PROMPT && longueur <= LONGUEUR_MAX_PROMPT;
    }

    // ---------- 5. Publication ----------
    function majBoutonPublier() {
        boutonPublier.disabled = !longueurPublicable();
        if (formulairePublication.hidden) {
            return;
        }
        if (!longueurPublicable()) {
            const longueur = zoneTexte.value.trim().length;
            afficherMessagePublication(
                "Ce prompt fait " + longueur + " caractères : la bibliothèque en accepte de " + LONGUEUR_MIN_PROMPT
                + " à " + LONGUEUR_MAX_PROMPT + ". Choisis la version « Court » ou raccourcis le texte.",
                "erreur",
                "longueur"
            );
        } else if (messagePublication.dataset.type === "longueur") {
            afficherMessagePublication("", "", "");
        }
    }

    function afficherMessagePublication(texte, genre, type) {
        messagePublication.textContent = texte;
        messagePublication.className = "message" + (genre ? " " + genre : "");
        messagePublication.dataset.type = type || "";
    }

    function ouvrirPublication() {
        const ouvert = formulairePublication.hidden;
        formulairePublication.hidden = !ouvert;
        boutonPublierOuvrir.setAttribute("aria-expanded", ouvert ? "true" : "false");
        if (!ouvert) {
            return;
        }
        champsPublication.hidden = false;
        connexionRequise.hidden = true;
        afficherMessagePublication("", "");
        majBoutonPublier();
        champTitre.focus();
    }

    async function publier(evenement) {
        evenement.preventDefault();
        const titre = champTitre.value.trim();
        const texte = zoneTexte.value.trim();
        const tags = champTags.value.split(",").map(function (tag) { return tag.trim(); }).filter(Boolean);

        if (titre.length < 3 || titre.length > 60) {
            afficherMessagePublication("Le titre doit faire entre 3 et 60 caractères.", "erreur", "titre");
            champTitre.focus();
            return;
        }
        if (!longueurPublicable()) {
            majBoutonPublier();
            return;
        }

        boutonPublier.disabled = true;
        afficherMessagePublication("Publication…", "");
        try {
            // fetch direct (et non appelerApi) : on ne veut pas être renvoyé vers /connexion
            // en perdant le prompt qu'on vient de composer.
            const reponse = await fetch("/api/prompts", {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ titre: titre, contenu: texte, categorie: champCategorie.value, tags: tags })
            });
            let donnees = null;
            try {
                donnees = await reponse.json();
            } catch (erreur) {
                donnees = null;
            }
            if (reponse.status === 401) {
                champsPublication.hidden = true;
                connexionRequise.hidden = false;
                afficherMessagePublication("Ta session a expiré : reconnecte-toi pour publier.", "erreur", "session");
                return;
            }
            if (!reponse.ok) {
                afficherMessagePublication(donnees && donnees.erreur ? donnees.erreur : "Erreur " + reponse.status, "erreur", "serveur");
                return;
            }
            messagePublication.className = "message ok";
            messagePublication.dataset.type = "ok";
            messagePublication.replaceChildren("Publié ! ", el("a", { href: "/bibliotheque" }, "Voir la bibliothèque"));
            champsPublication.hidden = true;
        } catch (erreur) {
            afficherMessagePublication("Le serveur ne répond pas. Réessaie dans un instant.", "erreur", "reseau");
        } finally {
            majBoutonPublier();
        }
    }

    // ---------- 6. Partir d'une idée ----------
    // Écrit les mots dans la saisie et génère tout de suite les prompts.
    function partirDeLIdee(mots) {
        champMots.value = mots.slice(0, LONGUEUR_MAX_SAISIE);
        majCompteurSaisie();
        generer(0);
    }

    // « Une idée au hasard » : Flask la demande au serveur Java (voir /api/idee dans app.py),
    // dans la catégorie choisie dans « Affiner » s'il y en a une.
    async function demanderUneIdee() {
        boutonIdee.disabled = true;
        afficherMessage("");
        try {
            const adresse = "/api/idee" + (choixCategorie.value ? "?categorie=" + encodeURIComponent(choixCategorie.value) : "");
            const reponse = await fetch(adresse, { cache: "no-store" });
            // Si la réponse n'est pas du JSON, on obtient null au lieu d'une erreur.
            const donnees = await reponse.json().catch(function () { return null; });
            if (!reponse.ok || !donnees || typeof donnees.mots_cles !== "string") {
                afficherMessage((donnees && donnees.erreur) || "Erreur " + reponse.status, "erreur");
                return;
            }
            partirDeLIdee(donnees.mots_cles);
        } catch (erreur) {
            afficherMessage("Le site ne répond pas. Réessaie dans un instant.", "erreur");
        } finally {
            boutonIdee.disabled = false;
        }
    }

    // Arrivée depuis l'accueil (« En faire un prompt ») : /generateur?mots=...&categorie=...
    function lireIdeeDansLAdresse() {
        const parametres = new URLSearchParams(window.location.search);
        const mots = (parametres.get("mots") || "").trim();
        if (!mots) {
            return;
        }
        // Si la catégorie est connue, on la choisit dans « Affiner » (et on l'ouvre pour qu'on la voie).
        choixCategorie.value = parametres.get("categorie") || "";
        if (choixCategorie.value) {
            blocAffiner.open = true;
        }
        // On nettoie l'adresse : actualiser la page ne relancera pas l'idée.
        window.history.replaceState(null, "", window.location.pathname);
        partirDeLIdee(mots);
    }

    // ---------- Branchements ----------
    champMots.addEventListener("input", majCompteurSaisie);
    champMots.addEventListener("keydown", function (evenement) {
        if (evenement.key === "Enter" && (evenement.ctrlKey || evenement.metaKey)) {
            evenement.preventDefault();
            generer(0);
        }
    });

    formulaire.addEventListener("submit", function (evenement) {
        evenement.preventDefault();
        generer(0);
    });

    boutonAutre.addEventListener("click", function () {
        generer(graine + 1);
    });

    boutonIdee.addEventListener("click", demanderUneIdee);

    document.querySelectorAll(".gen-exemple").forEach(function (bouton) {
        bouton.addEventListener("click", function () {
            champMots.value = bouton.textContent;
            majCompteurSaisie();
            generer(0);
        });
    });

    zoneTexte.addEventListener("input", function () {
        editions[varianteActive] = zoneTexte.value;
        ajusterHauteur();
        majCompteur();
    });

    boutonCopier.addEventListener("click", function () {
        PromptHub.copier(zoneTexte.value, boutonCopier);
    });

    boutonPublierOuvrir.addEventListener("click", ouvrirPublication);
    boutonAnnuler.addEventListener("click", function () {
        formulairePublication.hidden = true;
        boutonPublierOuvrir.setAttribute("aria-expanded", "false");
        boutonPublierOuvrir.focus();
    });
    formulairePublication.addEventListener("submit", publier);

    window.addEventListener("resize", function () {
        if (!contenu.hidden) {
            ajusterHauteur();
        }
    });

    majCompteurSaisie();
    lireIdeeDansLAdresse();
})();
