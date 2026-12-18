// ============================================================
// PromptHub - notifications.js
// La page "Notifications" (templates/notifications.html) :
//   un commentaire, une note ou un favori laissé par un autre membre sur l'un de tes prompts,
//   regroupés par jour. Les nouveautés sont mises en avant, puis marquées comme lues.
// Les données viennent de GET /api/espace/notifications (voir espace.py).
// ============================================================

(function () {
    "use strict";

    const el = window.PromptHub.el;
    const avatar = window.PromptHub.avatar;
    const appelerApi = window.PromptHub.appelerApi;
    const dateRelative = window.PromptHub.dateRelative;
    const lireDate = window.PromptHub.lireDate;

    const URL_NOTIFICATIONS = "/api/espace/notifications";
    const URL_LUES = "/api/espace/notifications/lues";
    // Délai avant de marquer les nouveautés comme lues : le temps de les voir en surbrillance.
    const DELAI_MARQUAGE = 2500;

    const contenu = document.getElementById("notif-contenu");
    const message = document.getElementById("notif-message");
    const filtreToutes = document.getElementById("filtre-toutes");
    const filtreNonLues = document.getElementById("filtre-non-lues");
    const boutonToutLire = document.getElementById("bouton-tout-lire");

    const etat = {
        notifications: [],
        seulementNonLues: false
    };

    const ICONES = { commentaire: "💬", favori: "♥", note: "★", bienvenue: "✦", sanction: "⚠", sanction_levee: "✓", examen: "⚖", signalement: "🛡", groupe_modere: "⚠" };

    // ---------- Texte d'une notification ----------
    function etoiles(nombre) {
        return "★".repeat(nombre) + "☆".repeat(5 - nombre);
    }

    function phrase(notification) {
        const acteur = el("strong", {}, notification.acteur);
        const titre = el("strong", {}, notification.titre);
        if (notification.type === "commentaire") {
            return [acteur, " a commenté ton prompt ", titre];
        }
        if (notification.type === "favori") {
            return [acteur, " a mis ton prompt ", titre, " en favori"];
        }
        if (notification.type === "note") {
            return [acteur, " a noté ton prompt ", titre, " : ", etoiles(Number(notification.extrait))];
        }
        if (notification.type === "sanction") {
            const debuts = {
                avertissement: "Tu as reçu un avertissement : ",
                suspension: "Ton compte a été suspendu : ",
                bannissement: "Ton compte a été banni : ",
                restriction: "Des fonctionnalités de ton compte ont été restreintes : ",
                suppression_video: "Nous avons supprimé ta vidéo : ",
                suppression_prompt: "Nous avons supprimé ton prompt : ",
                suppression_contenu: "Nous avons supprimé un de tes contenus : "
            };
            return [debuts[notification.extrait] || "Une sanction touche ton compte : ", titre];
        }
        if (notification.type === "sanction_levee") {
            const levees = {
                avertissement: "Ton avertissement a été retiré : ",
                suspension: "Ta suspension a été levée : ",
                restriction: "Ta restriction a été levée : ",
                bannissement: "Ton bannissement a été levé : ",
                suppression: "La décision sur ton contenu a été levée : "
            };
            return [levees[notification.extrait] || "Une sanction a été levée : ", titre];
        }
        if (notification.type === "examen") {
            return [notification.extrait === "accepte"
                ? "Ta demande d'examen a été acceptée : "
                : "Ta demande d'examen a été refusée : ", titre];
        }
        if (notification.type === "signalement") {
            // Deux textes honnêtes : une mesure a été prise, ou le signalement a été examiné sans suite.
            return [notification.extrait === "traite"
                ? "Merci pour ton signalement. Nous l'avons examiné et nous avons pris des mesures pour garantir la sécurité de la communauté et y ramener l'ordre."
                : "Merci pour ton signalement. Nous l'avons examiné avec attention : aucune mesure n'était nécessaire pour le moment. N'hésite pas à nous signaler tout nouveau problème."];
        }
        if (notification.type === "groupe_modere") {
            return notification.extrait === "dissous"
                ? ["Le groupe « ", titre, " » a été dissous par l'équipe PromptHub, car il ne respectait pas les règles."]
                : ["Le groupe « ", titre, " » a été gelé par l'équipe PromptHub : tu peux le lire, mais plus y écrire."];
        }
        return ["Bienvenue sur PromptHub ! Publie ton premier prompt ou découvre la bibliothèque."];
    }

    // Une notification de sanction (ou de sa levée, ou de la réponse à un appel) mène toujours à la page de détails :
    // le membre peut la rouvrir quand il veut, même après avoir cliqué « J'ai compris ».
    const TYPES_MODERATION = ["sanction", "sanction_levee", "examen"];

    function lienDe(notification) {
        if (TYPES_MODERATION.includes(notification.type)) {
            return "/tableau-de-bord/sanction/" + notification.prompt_id;
        }
        if (notification.type === "signalement") {
            return "/regles";
        }
        if (notification.type === "groupe_modere") {
            return notification.extrait === "dissous" ? "/messagerie" : "/messagerie?c=" + notification.prompt_id;
        }
        return "/bibliotheque";
    }

    function creerNotification(notification) {
        const type = el("span", { className: "notif-type t-" + notification.type, "aria-hidden": "true" }, ICONES[notification.type] || "•");
        const corps = el("div", { className: "notif-corps" },
            el("p", { className: "notif-texte" }, ...phrase(notification)),
            notification.type === "commentaire" ? el("p", { className: "notif-extrait" }, "« " + notification.extrait + " »") : null,
            TYPES_MODERATION.includes(notification.type) ? el("p", { className: "notif-extrait" }, "Touche pour voir les détails") : null,
            el("p", { className: "notif-date" }, dateRelative(notification.date)));

        return el("li", {},
            el("a", { className: "notif" + (notification.nouvelle ? " nouvelle" : ""), href: lienDe(notification) },
                el("span", { className: "notif-avatar" }, avatar(notification.acteur), type),
                corps));
    }

    // ---------- Regroupement par jour ----------
    function debutDeJour(date) {
        return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
    }

    function libelleJour(texte) {
        const date = lireDate(texte);
        if (!date) {
            return "Plus ancien";
        }
        const ecart = Math.round((debutDeJour(new Date()) - debutDeJour(date)) / 86400000);
        if (ecart <= 0) {
            return "Aujourd'hui";
        }
        if (ecart === 1) {
            return "Hier";
        }
        if (ecart < 7) {
            return "Cette semaine";
        }
        return "Plus ancien";
    }

    function afficher() {
        const liste = etat.seulementNonLues
            ? etat.notifications.filter(function (notification) {
                return notification.nouvelle;
            })
            : etat.notifications;

        filtreToutes.setAttribute("aria-pressed", etat.seulementNonLues ? "false" : "true");
        filtreNonLues.setAttribute("aria-pressed", etat.seulementNonLues ? "true" : "false");
        boutonToutLire.disabled = !etat.notifications.some(function (notification) {
            return notification.nouvelle;
        });

        if (liste.length === 0) {
            contenu.replaceChildren(el("div", { className: "carte-espace etat-vide" },
                el("p", {}, etat.seulementNonLues ? "Tout est lu. Rien de nouveau pour l'instant." : "Aucune notification pour l'instant."),
                el("p", { className: "petit", style: "margin-top: 0.5rem;" },
                    "Tu en recevras dès qu'un membre commente, note ou met en favori l'un de tes prompts.")));
            return;
        }

        const blocs = [];
        let groupeCourant = null;
        let listeCourante = null;
        liste.forEach(function (notification) {
            const libelle = libelleJour(notification.date);
            if (libelle !== groupeCourant) {
                groupeCourant = libelle;
                listeCourante = el("ul", { className: "notif-liste" });
                blocs.push(el("h2", { className: "notif-groupe-titre" }, libelle), listeCourante);
            }
            listeCourante.append(creerNotification(notification));
        });
        contenu.replaceChildren(...blocs);
    }

    // ---------- Lecture ----------
    async function toutMarquerCommeLu() {
        try {
            await appelerApi(URL_LUES, { method: "POST" });
            window.dispatchEvent(new Event("prompthub:notifications-lues"));
            return true;
        } catch (erreur) {
            return false;
        }
    }

    boutonToutLire.addEventListener("click", async function () {
        boutonToutLire.disabled = true;
        if (await toutMarquerCommeLu()) {
            etat.notifications.forEach(function (notification) {
                notification.nouvelle = false;
            });
            afficher();
        } else {
            message.textContent = "Impossible de marquer les notifications comme lues.";
            message.className = "message erreur";
            boutonToutLire.disabled = false;
        }
    });

    filtreToutes.addEventListener("click", function () {
        etat.seulementNonLues = false;
        afficher();
    });

    filtreNonLues.addEventListener("click", function () {
        etat.seulementNonLues = true;
        afficher();
    });

    async function demarrer() {
        try {
            const donnees = await appelerApi(URL_NOTIFICATIONS);
            etat.notifications = donnees.notifications;
            afficher();
            // Les nouveautés restent en surbrillance sur cette page, mais la pastille de la
            // bande disparaît : on les marque comme lues après un court instant.
            if (donnees.non_lues > 0) {
                window.setTimeout(toutMarquerCommeLu, DELAI_MARQUAGE);
            }
        } catch (erreur) {
            contenu.replaceChildren(el("div", { className: "carte-espace etat-vide" },
                el("p", {}, "Impossible de charger tes notifications : " + erreur.message)));
        }
    }

    demarrer();
})();
