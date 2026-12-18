"use strict";

/* ============================================================
   PromptHub - profil.js
   Le profil public d'un membre (page /membre/<id>, voir page_profil dans messagerie.py).
   1. Constantes   2. Éléments de la page   3. Thème clair/sombre
   4. Appels au serveur   5. Session et compte   6. Affichage du profil
   7. Démarrage
   ============================================================ */

// ---------- 1. Constantes ----------
const URL_SESSION = "/api/session";
const URL_DECONNEXION = "/api/deconnexion";
const URL_MEMBRES = "/api/membres";
const CLE_THEME = "prompthub-theme";

// ---------- 2. Éléments de la page ----------
const boutonTheme = document.getElementById("bouton-theme");
const nomUtilisateurAffiche = document.getElementById("nom-utilisateur-affiche");
const badgeAdmin = document.getElementById("badge-admin");
const boutonDeconnexion = document.getElementById("bouton-deconnexion");

const conteneur = document.querySelector("main");
const messageProfil = document.getElementById("message-profil");
const profil = document.getElementById("profil");
const profilAvatar = document.getElementById("profil-avatar");
const profilNom = document.getElementById("profil-nom");
const profilBadgeAdmin = document.getElementById("profil-badge-admin");
const profilStatut = document.getElementById("profil-statut");
const profilDepuis = document.getElementById("profil-depuis");
const profilBoutonMessage = document.getElementById("profil-bouton-message");
const profilBoutonSignaler = document.getElementById("profil-bouton-signaler");
const profilNoteMoi = document.getElementById("profil-note-moi");
const statPrompts = document.getElementById("stat-prompts");
const statFavoris = document.getElementById("stat-favoris");
const statNote = document.getElementById("stat-note");
const statNoteLegende = document.getElementById("stat-note-legende");
const profilAucunPrompt = document.getElementById("profil-aucun-prompt");
const profilPrompts = document.getElementById("profil-prompts");

// ---------- 3. Thème clair / sombre ----------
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
async function appelerApi(url, options) {
    const reponse = await fetch(url, options);

    let donnees = null;
    try {
        donnees = await reponse.json();
    } catch (erreur) {
        donnees = null;
    }

    if (!reponse.ok) {
        if (reponse.status === 401) {
            window.location.href = "/connexion";
        }
        const message = donnees && donnees.erreur ? donnees.erreur : "Erreur " + reponse.status;
        throw new Error(message);
    }
    return donnees;
}

function creerElement(balise, classes, texte) {
    const element = document.createElement(balise);
    if (classes) {
        element.className = classes;
    }
    if (texte !== undefined) {
        element.textContent = texte;
    }
    return element;
}

// ---------- 5. Session et compte ----------
async function chargerSession() {
    try {
        const etat = await appelerApi(URL_SESSION);
        if (!etat.nom_utilisateur) {
            window.location.href = "/connexion";
            return false;
        }
        nomUtilisateurAffiche.textContent = etat.nom_utilisateur;
        badgeAdmin.hidden = !etat.est_admin;
        return true;
    } catch (erreur) {
        window.location.href = "/connexion";
        return false;
    }
}

boutonDeconnexion.addEventListener("click", async () => {
    boutonDeconnexion.disabled = true;
    try {
        await appelerApi(URL_DECONNEXION, { method: "POST" });
        window.location.href = "/";
    } catch (erreur) {
        boutonDeconnexion.disabled = false;
    }
});

// ---------- 6. Affichage du profil ----------
function initiales(nom) {
    const premiere = nom.charAt(0).toUpperCase();
    const autreMajuscule = nom.slice(1).match(/[A-ZÀ-Ý]/);
    return autreMajuscule ? premiere + autreMajuscule[0] : premiere;
}

function debutDuJour(date) {
    return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function texteStatut(membre) {
    if (membre.en_ligne) {
        return "● En ligne";
    }
    if (!membre.derniere_vue) {
        return "Hors ligne";
    }
    const date = new Date(membre.derniere_vue);
    const ecart = Math.round((debutDuJour(new Date()) - debutDuJour(date)) / 86400000);
    const heure = date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    if (ecart === 0) {
        return "Vu aujourd'hui à " + heure;
    }
    if (ecart === 1) {
        return "Vu hier à " + heure;
    }
    return "Vu le " + date.toLocaleDateString("fr-FR") + " à " + heure;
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

function creerCartePrompt(prompt) {
    const carte = creerElement("article", "carte");

    const entete = creerElement("div", "carte-entete");
    entete.appendChild(creerElement("h3", "", prompt.titre));
    entete.appendChild(creerElement("span", "badge", prompt.categorie));
    carte.appendChild(entete);

    carte.appendChild(creerElement("p", "prompt-contenu", prompt.contenu));

    const actions = creerElement("div", "carte-actions");
    const copier = creerElement("button", "bouton bouton-discret", "Copier");
    copier.type = "button";
    copier.addEventListener("click", () => copierPrompt(prompt.contenu, copier));
    const voir = creerElement("a", "bouton bouton-discret", "Voir dans la bibliothèque");
    voir.href = "/bibliotheque?q=" + encodeURIComponent(prompt.titre);
    actions.append(voir, copier);
    carte.appendChild(actions);
    return carte;
}

function afficherProfil(membre) {
    document.title = membre.nom_utilisateur + " — PromptHub";

    profilAvatar.textContent = initiales(membre.nom_utilisateur);
    profilAvatar.style.setProperty("--teinte", String((membre.id * 137) % 360));
    profilNom.textContent = membre.nom_utilisateur;
    profilBadgeAdmin.hidden = !membre.est_admin;

    profilStatut.textContent = texteStatut(membre);
    profilStatut.classList.toggle("en-ligne", membre.en_ligne);

    const depuis = new Date(membre.membre_depuis).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
    profilDepuis.textContent = "Membre depuis " + depuis;

    if (membre.est_moi) {
        profilNoteMoi.hidden = false;
    } else {
        profilBoutonMessage.hidden = false;
        profilBoutonMessage.href = "/messagerie?avec=" + membre.id;
        profilBoutonSignaler.hidden = false;
        profilBoutonSignaler.onclick = function () {
            window.PromptHub.signaler({ objet: "profil", id: membre.id, titre: "le profil de " + membre.nom_utilisateur });
        };
    }

    statPrompts.textContent = String(membre.nombre_prompts);
    statFavoris.textContent = String(membre.favoris_recus);
    if (membre.moyenne_etoiles === null) {
        statNote.textContent = "—";
        statNoteLegende.textContent = "pas encore de note";
    } else {
        statNote.textContent = "★ " + String(membre.moyenne_etoiles).replace(".", ",");
        statNoteLegende.textContent = "note moyenne (" + membre.nombre_notes + (membre.nombre_notes > 1 ? " notes)" : " note)");
    }

    profilPrompts.replaceChildren();
    membre.prompts.forEach((prompt) => profilPrompts.appendChild(creerCartePrompt(prompt)));
    profilAucunPrompt.hidden = membre.prompts.length > 0;

    messageProfil.hidden = true;
    profil.hidden = false;
}

// ---------- 7. Démarrage ----------
async function demarrer() {
    appliquerTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark");
    if (!(await chargerSession())) {
        return;
    }
    try {
        const membre = await appelerApi(URL_MEMBRES + "/" + conteneur.dataset.membreId);
        afficherProfil(membre);
    } catch (erreur) {
        messageProfil.textContent = erreur.message + " ";
        messageProfil.className = "message erreur";
        const retour = creerElement("a", "", "Retour à la bibliothèque");
        retour.href = "/bibliotheque";
        messageProfil.appendChild(retour);
    }
}

demarrer();
