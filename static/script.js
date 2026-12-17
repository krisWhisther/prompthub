"use strict";

/* ============================================================
   PromptHub - script.js
   1. Constantes   2. Éléments de la page   3. Thème clair/sombre
   4. Appels au serveur   5. Affichage   6. Actions
   7. Liens protégés et compte               8. Démarrage
   (la bande du haut -- menu, rangement au défilement, page active -- est
   dans entete.js, partagé par toutes les pages)
   ============================================================ */

// ---------- 1. Constantes ----------
const URL_PROMPTS_APERCU = "/api/prompts/apercu";
const URL_STATS = "/api/stats";
const URL_SESSION = "/api/session";
const URL_DECONNEXION = "/api/deconnexion";
const URL_IDEE = "/api/idee";
const CLE_THEME = "prompthub-theme";
const CLE_REDIRECTION = "prompthub-apres-connexion";

// ---------- 2. Éléments de la page ----------
const boutonTheme = document.getElementById("bouton-theme");
const messageListe = document.getElementById("message-liste");
const grille = document.getElementById("grille-prompts");
const boutonIdee = document.getElementById("bouton-idee");
const texteIdee = document.getElementById("texte-idee");
const lienIdee = document.getElementById("lien-idee");
const statTotal = document.getElementById("stat-total");
const statTop = document.getElementById("stat-top");

const lienConnexion = document.getElementById("lien-connexion");
const blocCompteEntete = document.getElementById("bloc-compte-entete");
const nomUtilisateurAffiche = document.getElementById("nom-utilisateur-affiche");
const badgeAdmin = document.getElementById("badge-admin");
const boutonDeconnexion = document.getElementById("bouton-deconnexion");

// Vrai une fois qu'on sait qu'un compte est connecté (voir chargerSession).
let connecte = false;

// ---------- 3. Thème clair / sombre ----------
function lireThemeSauvegarde() {
    try {
        return localStorage.getItem(CLE_THEME);
    } catch (erreur) {
        return null;
    }
}

function sauvegarderTheme(theme) {
    try {
        localStorage.setItem(CLE_THEME, theme);
    } catch (erreur) {
        // Si le navigateur refuse, ce n'est pas grave : le thème ne sera pas retenu.
    }
}

function appliquerTheme(theme) {
    document.documentElement.dataset.theme = theme;
    boutonTheme.textContent = theme === "dark" ? "Mode clair" : "Mode sombre";
}

boutonTheme.addEventListener("click", () => {
    const nouveauTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    appliquerTheme(nouveauTheme);
    sauvegarderTheme(nouveauTheme);
});

// ---------- 4. Appels au serveur ----------
// Envoie une requête et renvoie les données JSON.
// Si le serveur répond par une erreur, on lance une Error avec son message.
async function appelerApi(url, options) {
    const reponse = await fetch(url, options);

    let donnees = null;
    try {
        donnees = await reponse.json();
    } catch (erreur) {
        donnees = null;
    }

    if (!reponse.ok) {
        const message = donnees && donnees.erreur ? donnees.erreur : "Erreur " + reponse.status;
        throw new Error(message);
    }
    return donnees;
}

// ---------- 5. Affichage ----------
function afficherMessage(element, texte, type) {
    element.textContent = texte;
    element.className = type ? "message " + type : "message";
}

function creerBouton(texte, classes) {
    const bouton = document.createElement("button");
    bouton.type = "button";
    bouton.className = classes;
    bouton.textContent = texte;
    return bouton;
}

// Carte simplifiée pour l'aperçu de l'accueil : juste de quoi donner envie de
// rejoindre la bibliothèque complète (pas de favori/note/commentaire ici, voir
// templates/bibliotheque.html et static/bibliotheque.js pour la version complète).
function creerCarteApercu(prompt) {
    const carte = document.createElement("article");
    carte.className = "carte";

    const entete = document.createElement("div");
    entete.className = "carte-entete";

    const titre = document.createElement("h3");
    titre.textContent = prompt.titre;

    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = prompt.categorie;

    entete.append(titre, badge);

    const contenu = document.createElement("p");
    contenu.className = "prompt-contenu";
    contenu.textContent = prompt.contenu;

    const auteur = document.createElement("p");
    auteur.className = "prompt-auteur";
    auteur.textContent = "Par " + prompt.auteur;

    const actions = document.createElement("div");
    actions.className = "carte-actions";

    const boutonCopier = creerBouton("Copier", "bouton bouton-discret");
    boutonCopier.addEventListener("click", () => copierPrompt(prompt.contenu, boutonCopier));

    actions.append(boutonCopier);
    carte.append(entete, contenu, auteur, actions);
    return carte;
}

function afficherPrompts(prompts) {
    grille.replaceChildren(...prompts.map(creerCarteApercu));
}

// ---------- 6. Actions ----------
async function chargerApercu() {
    try {
        const prompts = await appelerApi(URL_PROMPTS_APERCU);
        afficherPrompts(prompts);
        afficherMessage(messageListe, "", "");
    } catch (erreur) {
        grille.replaceChildren();
        afficherMessage(messageListe, "Impossible de charger la bibliothèque : " + erreur.message, "erreur");
    }
}

// "Plus de 10 prompts" : un nombre rond strictement inférieur au vrai total, pour que
// la phrase reste vraie. Sous 10 prompts, on donne le nombre exact.
function formaterTotalPrompts(total) {
    if (total < 10) {
        return total + (total > 1 ? " prompts" : " prompt");
    }
    const pas = total < 50 ? 5 : total < 200 ? 10 : total < 1000 ? 50 : 100;
    const palier = Math.floor((total - 1) / pas) * pas;
    return "Plus de " + palier + " prompts";
}

async function chargerStats() {
    try {
        const stats = await appelerApi(URL_STATS);
        statTotal.textContent = formaterTotalPrompts(stats.total_prompts);

        if (stats.par_categorie.length > 0) {
            const premiere = stats.par_categorie[0];
            statTop.textContent = "Top : " + premiere.categorie + " (" + premiere.nombre + ")";
        } else {
            statTop.textContent = "Aucun prompt pour l'instant";
        }
    } catch (erreur) {
        statTotal.parentElement.hidden = true;
        statTop.textContent = "Statistiques indisponibles";
    }
}

async function copierPrompt(texte, bouton) {
    if (window.PromptHub && window.PromptHub.copieRestreinte && window.PromptHub.copieRestreinte(bouton)) {
        return;
    }
    const ancienTexte = bouton.textContent;
    try {
        await navigator.clipboard.writeText(texte);
        bouton.textContent = "Copié ✓";
    } catch (erreur) {
        bouton.textContent = "Échec";
    }
    setTimeout(() => {
        bouton.textContent = ancienTexte;
    }, 1500);
}

// ---------- 7. Liens protégés et compte ----------
// Envoie vers la page de connexion, en retenant où revenir une fois connecté.
function redirigerVersConnexion(destination) {
    try {
        sessionStorage.setItem(CLE_REDIRECTION, destination);
    } catch (erreur) {
        // Pas grave : sans ça, on retombera simplement sur l'accueil après connexion.
    }
    window.location.href = "/connexion";
}

// Un lien vers une page réservée aux connectés (bibliothèque complète, messagerie) :
// sans compte, on détourne le clic vers la connexion plutôt que de laisser le
// visiteur atterrir sur une page qui le renverra de toute façon (voir afficherEtatConnexion).
function protegerLien(lien, destination) {
    lien.addEventListener("click", (evenement) => {
        if (!connecte) {
            evenement.preventDefault();
            redirigerVersConnexion(destination);
        }
    });
}

// La bibliothèque complète et la messagerie sont réservées aux connectés : tous les
// liens marqués data-protege (la bande du haut, le bouton de l'aperçu, la section
// Messagerie) sont détournés vers la connexion tant qu'on n'est pas connecté.
document.querySelectorAll("[data-protege]").forEach((lien) => {
    protegerLien(lien, new URL(lien.href).pathname);
});

// Compte : connexion, déconnexion ----------
// Affiche l'état "connecté" ou "déconnecté" sur toute la page. Le rôle admin
// vaut pour toute la plateforme (pas seulement la bibliothèque), donc le
// badge s'affiche ici aussi dès que la session le confirme.
function afficherEtatConnexion(nomUtilisateur, estAdmin = false) {
    connecte = Boolean(nomUtilisateur);

    lienConnexion.hidden = connecte;
    blocCompteEntete.hidden = !connecte;

    if (connecte) {
        nomUtilisateurAffiche.textContent = nomUtilisateur;
    }
    badgeAdmin.hidden = !(connecte && estAdmin);
}

async function chargerSession() {
    try {
        const etat = await appelerApi(URL_SESSION);
        afficherEtatConnexion(etat.nom_utilisateur, etat.est_admin);
    } catch (erreur) {
        afficherEtatConnexion(null);
    }
}

boutonDeconnexion.addEventListener("click", async () => {
    boutonDeconnexion.disabled = true;
    try {
        await appelerApi(URL_DECONNEXION, { method: "POST" });
        afficherEtatConnexion(null);
    } catch (erreur) {
        afficherMessage(messageListe, erreur.message, "erreur");
    } finally {
        boutonDeconnexion.disabled = false;
    }
});

// Idée de prompt : on la demande à Flask (/api/idee), qui l'obtient auprès du petit
// serveur Java (facultatif, voir IdeeServeur.java). Quand il est arrêté, Flask répond
// 503 avec le message à afficher.
boutonIdee.addEventListener("click", async () => {
    boutonIdee.disabled = true;
    lienIdee.hidden = true;
    texteIdee.textContent = "Réflexion en cours...";
    try {
        const reponse = await fetch(URL_IDEE, { cache: "no-store" });
        // Si la réponse n'est pas du JSON, on obtient null au lieu d'une erreur.
        const donnees = await reponse.json().catch(() => null);
        if (!reponse.ok || !donnees || typeof donnees.idee !== "string") {
            texteIdee.textContent = (donnees && donnees.erreur) || "Erreur " + reponse.status;
        } else {
            texteIdee.textContent = donnees.idee;
            // « En faire un prompt » ouvre le générateur avec les mots de l'idée.
            const parametres = new URLSearchParams({ mots: donnees.mots_cles, categorie: donnees.categorie });
            lienIdee.href = "/generateur?" + parametres.toString();
            lienIdee.hidden = false;
        }
    } catch (erreur) {
        texteIdee.textContent = "Le site ne répond pas. Réessaie dans un instant.";
    } finally {
        boutonIdee.disabled = false;
    }
});

// Le générateur est réservé aux membres : sans compte, on passe par la connexion et on
// revient au générateur, avec les mots de l'idée (voir redirigerVersConnexion).
lienIdee.addEventListener("click", (evenement) => {
    if (!connecte) {
        evenement.preventDefault();
        redirigerVersConnexion(lienIdee.getAttribute("href"));
    }
});

// ---------- 8. Démarrage ----------
appliquerTheme(lireThemeSauvegarde() === "light" ? "light" : "dark");
chargerApercu();
chargerStats();
chargerSession();
