// ============================================================
// PromptHub - espace.js
// Le socle commun des pages de l'espace (profil, notifications, pages du menu) :
//   1. thème clair / sombre     2. déconnexion     3. petits outils partagés
//      (appel au serveur, création d'éléments, dates "il y a 3 h")
// Les scripts profil-perso.js et notifications.js s'appuient sur window.PromptHub.
// ============================================================

(function () {
    "use strict";

    const CLE_THEME = "prompthub-theme";

    // ---------- 1. Thème clair / sombre ----------
    const boutonTheme = document.getElementById("bouton-theme");

    function lireTheme() {
        try {
            return window.localStorage.getItem(CLE_THEME) === "light" ? "light" : "dark";
        } catch (erreur) {
            return "dark";
        }
    }

    function appliquerTheme(theme) {
        document.documentElement.dataset.theme = theme;
        if (boutonTheme) {
            boutonTheme.textContent = theme === "dark" ? "Mode clair" : "Mode sombre";
        }
    }

    if (boutonTheme) {
        boutonTheme.addEventListener("click", function () {
            const nouveau = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
            appliquerTheme(nouveau);
            try {
                window.localStorage.setItem(CLE_THEME, nouveau);
            } catch (erreur) {
                // Le thème ne sera simplement pas retenu.
            }
        });
    }
    appliquerTheme(lireTheme());

    // ---------- 2. Déconnexion ----------
    const boutonDeconnexion = document.getElementById("bouton-deconnexion");

    if (boutonDeconnexion) {
        boutonDeconnexion.addEventListener("click", async function () {
            boutonDeconnexion.disabled = true;
            try {
                await fetch("/api/deconnexion", { method: "POST", credentials: "same-origin" });
            } finally {
                window.location.href = "/";
            }
        });
    }

    // ---------- 3. Petits outils ----------
    // Appelle le serveur et renvoie le JSON ; lance une Error avec son message en cas d'erreur.
    async function appelerApi(url, options) {
        const reponse = await fetch(url, Object.assign({ credentials: "same-origin" }, options));
        let donnees = null;
        try {
            donnees = await reponse.json();
        } catch (erreur) {
            donnees = null;
        }
        if (reponse.status === 401) {
            window.location.href = "/connexion";
            throw new Error("Connecte-toi pour continuer.");
        }
        if (!reponse.ok) {
            throw new Error(donnees && donnees.erreur ? donnees.erreur : "Erreur " + reponse.status);
        }
        return donnees;
    }

    function envoyerJson(url, methode, corps) {
        return appelerApi(url, {
            method: methode,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(corps)
        });
    }

    // el("div", { className: "x", onclick: fonction }, "texte", autreElement) : crée un élément.
    // Le texte est toujours inséré comme texte (jamais comme HTML) : pas de faille si un
    // membre écrit du code dans son pseudo ou ses prompts.
    function el(balise, proprietes) {
        const element = document.createElement(balise);
        Object.keys(proprietes || {}).forEach(function (cle) {
            const valeur = proprietes[cle];
            if (valeur === null || valeur === undefined || valeur === false) {
                return;
            }
            if (cle.indexOf("on") === 0 && typeof valeur === "function") {
                element.addEventListener(cle.slice(2), valeur);
            } else if (cle === "dataset") {
                Object.keys(valeur).forEach(function (nom) {
                    element.dataset[nom] = valeur[nom];
                });
            } else if (cle in element) {
                element[cle] = valeur;
            } else {
                element.setAttribute(cle, valeur === true ? "" : valeur);
            }
        });
        for (let i = 2; i < arguments.length; i++) {
            const enfant = arguments[i];
            if (enfant === null || enfant === undefined || enfant === false) {
                continue;
            }
            element.append(enfant.nodeType ? enfant : document.createTextNode(String(enfant)));
        }
        return element;
    }

    // Le rond du profil d'un autre membre (même couleur que partout, voir entete.js).
    function avatar(nom, classes) {
        const rond = el("span", { className: "avatar-rond " + (classes || ""), "aria-hidden": "true" });
        rond.textContent = window.PromptHub.initiale(nom);
        rond.style.setProperty("--teinte", String(window.PromptHub.teinte(nom)));
        return rond;
    }

    // "2026-11-29 12:40:57" (heure UTC du serveur) -> objet Date.
    function lireDate(texte) {
        if (!texte) {
            return null;
        }
        const date = new Date(texte.replace(" ", "T") + "Z");
        return Number.isNaN(date.getTime()) ? null : date;
    }

    function dateRelative(texte) {
        const date = lireDate(texte);
        if (!date) {
            return "";
        }
        const minutes = Math.round((Date.now() - date.getTime()) / 60000);
        if (minutes < 1) {
            return "à l'instant";
        }
        if (minutes < 60) {
            return "il y a " + minutes + " min";
        }
        const heures = Math.round(minutes / 60);
        if (heures < 24) {
            return "il y a " + heures + " h";
        }
        const jours = Math.round(heures / 24);
        if (jours < 7) {
            return "il y a " + jours + (jours > 1 ? " jours" : " jour");
        }
        return dateLongue(texte);
    }

    function dateLongue(texte) {
        const date = lireDate(texte);
        if (!date) {
            return "";
        }
        const options = { day: "numeric", month: "long" };
        if (date.getFullYear() !== new Date().getFullYear()) {
            options.year = "numeric";
        }
        return date.toLocaleDateString("fr-FR", options);
    }

    function moisAnnee(texte) {
        const date = lireDate(texte);
        return date ? date.toLocaleDateString("fr-FR", { month: "long", year: "numeric" }) : "";
    }

    async function copier(texte, bouton) {
        if (window.PromptHub && window.PromptHub.copieRestreinte && window.PromptHub.copieRestreinte(bouton)) {
            return;
        }
        const ancien = bouton.textContent;
        try {
            await navigator.clipboard.writeText(texte);
            bouton.textContent = "Copié ✓";
        } catch (erreur) {
            bouton.textContent = "Échec";
        }
        window.setTimeout(function () {
            bouton.textContent = ancien;
        }, 1500);
    }

    window.PromptHub = Object.assign(window.PromptHub || {}, {
        appelerApi: appelerApi,
        envoyerJson: envoyerJson,
        el: el,
        avatar: avatar,
        lireDate: lireDate,
        dateRelative: dateRelative,
        dateLongue: dateLongue,
        moisAnnee: moisAnnee,
        copier: copier
    });
})();
