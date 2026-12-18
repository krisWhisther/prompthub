"use strict";

/* ============================================================
   PromptHub - messagerie.js
   Page réservée aux membres connectés (voir page_messagerie dans messagerie.py).
   1. Constantes             2. Éléments de la page    3. Thème clair/sombre
   4. Appels au serveur      5. Petits outils          6. Session et compte
   7. Connexion en direct    8. Liste des conversations
   9. Fil de messages (dont les options d'un message)        10. Coches et lecture     11. Saisie et envoi
   12. Infos d'un message    13. Nouvelle conversation
   14. Infos d'une conversation (groupes)              15. Démarrage
   ============================================================ */

// ---------- 1. Constantes ----------
const URL_SESSION = "/api/session";
const URL_DECONNEXION = "/api/deconnexion";
const URL_CONVERSATIONS = "/api/conversations";
const URL_MESSAGES = "/api/messages";
const URL_MEMBRES = "/api/membres";
const URL_FLUX = "/ws/messagerie";
const CLE_THEME = "prompthub-theme";

const TAILLE_MAX_IMAGE = 5 * 1024 * 1024;
const TYPES_IMAGE = ["image/png", "image/jpeg", "image/gif", "image/webp"];
// Un "je suis en train d'écrire" est envoyé au plus toutes les 2,5 secondes ;
// celui qu'on reçoit s'efface tout seul au bout de 4,5 secondes sans nouvelle.
const DELAI_ENTRE_FRAPPES = 2500;
const DUREE_FRAPPE_AFFICHEE = 4500;
const DELAI_RECONNEXION_MAX = 15000;
// Sous cette distance (en pixels) du bas du fil, on considère qu'il est "en bas".
const MARGE_BAS = 80;
const ECART_SERIE_MINUTES = 5;

// ---------- 2. Éléments de la page ----------
const boutonTheme = document.getElementById("bouton-theme");
const nomUtilisateurAffiche = document.getElementById("nom-utilisateur-affiche");
const badgeAdmin = document.getElementById("badge-admin");
const boutonDeconnexion = document.getElementById("bouton-deconnexion");

const zoneApplication = document.getElementById("msg-app");
const etatConnexion = document.getElementById("etat-connexion");
const boutonNouvelleConversation = document.getElementById("bouton-nouvelle-conversation");
const boutonAccueilNouvelle = document.getElementById("bouton-accueil-nouvelle");
const champRechercheConversations = document.getElementById("recherche-conversations");
const listeConversations = document.getElementById("liste-conversations");
const listeVide = document.getElementById("liste-vide");

const filAccueil = document.getElementById("fil-accueil");
const filActif = document.getElementById("fil-actif");
const boutonRetour = document.getElementById("bouton-retour");
const enteteConversation = document.getElementById("entete-conversation");
const filAvatar = document.getElementById("fil-avatar");
const filTitre = document.getElementById("fil-titre");
const filStatut = document.getElementById("fil-statut");
const boutonInfosConversation = document.getElementById("bouton-infos-conversation");
const filMessages = document.getElementById("fil-messages");
const boutonBas = document.getElementById("bouton-bas");
const boutonBasTexte = document.getElementById("bouton-bas-texte");
const indicateurFrappe = document.getElementById("indicateur-frappe");
const noticeFil = document.getElementById("notice-fil");

const contextePrompt = document.getElementById("contexte-prompt");
const contextePromptTitre = document.getElementById("contexte-prompt-titre");
const boutonRetirerContexte = document.getElementById("bouton-retirer-contexte");
const apercuImage = document.getElementById("apercu-image");
const apercuImageMiniature = document.getElementById("apercu-image-miniature");
const apercuImageNom = document.getElementById("apercu-image-nom");
const boutonRetirerImage = document.getElementById("bouton-retirer-image");

const formulaireEnvoi = document.getElementById("formulaire-envoi");
const boutonImage = document.getElementById("bouton-image");
const champImage = document.getElementById("champ-image");
const champMessage = document.getElementById("champ-message");
const boutonEnvoyer = document.getElementById("bouton-envoyer");

const modaleNouvelle = document.getElementById("modale-nouvelle");
const ongletsNouvelle = document.querySelectorAll(".msg-onglet");
const rechercheMembre = document.getElementById("recherche-membre");
const resultatsMembre = document.getElementById("resultats-membre");
const nomGroupe = document.getElementById("nom-groupe");
const pucesGroupe = document.getElementById("puces-groupe");
const rechercheGroupe = document.getElementById("recherche-groupe");
const resultatsGroupe = document.getElementById("resultats-groupe");
const boutonCreerGroupe = document.getElementById("bouton-creer-groupe");
const messageGroupe = document.getElementById("message-groupe");

const modaleInfos = document.getElementById("modale-infos");
const contenuInfos = document.getElementById("contenu-infos");
const modaleInfosMessage = document.getElementById("modale-infos-message");
const contenuInfosMessage = document.getElementById("contenu-infos-message");
const lightbox = document.getElementById("lightbox");
const lightboxImage = document.getElementById("lightbox-image");
const boutonFermerLightbox = document.getElementById("bouton-fermer-lightbox");

// ---------- État de la page ----------
// moi : le membre connecté ({ id, nom_utilisateur, est_admin }).
let moi = null;
// Toutes mes conversations, par identifiant.
const conversations = new Map();
let conversationOuverteId = null;
// Les messages de la conversation ouverte, du plus ancien au plus récent.
let messagesOuverts = [];
let ilYAPlusAncien = false;
// Le message avant lequel on affiche "N messages non lus" (voir ouvrirConversation).
let idPremierNonLu = null;
// Combien de nouveaux messages sont arrivés pendant qu'on lisait plus haut dans le fil.
let nouveauxHorsEcran = 0;
const elementsMessages = new Map();
// Ce qu'on était en train d'écrire dans chaque conversation (le brouillon est
// retrouvé quand on revient dessus).
const brouillons = new Map();
// Ceux qui écrivent en ce moment : clé "conversation:membre" -> { nom, minuteur }.
const frappes = new Map();

let imageEnAttente = null;
let urlApercuImage = null;
let promptJoint = null;
let envoiEnCours = false;
let marquageEnCours = false;
let chargementAncienEnCours = false;
let numeroOuverture = 0;
let dernierSignalFrappe = 0;
let minuteurNotice = null;

let flux = null;
let fluxDejaPret = false;
let tentativesReconnexion = 0;
// Les événements du flux sont traités l'un après l'autre (certains attendent le
// serveur), pour que leur ordre soit toujours respecté.
let fileTraitement = Promise.resolve();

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

function envoyerJson(url, methode, donnees) {
    return appelerApi(url, {
        method: methode,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(donnees),
    });
}

// ---------- 5. Petits outils ----------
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

function creerBouton(texte, classes) {
    const bouton = creerElement("button", classes, texte);
    bouton.type = "button";
    return bouton;
}

// Fonction qui attend un court instant sans appel avant de s'exécuter : sert à ne
// lancer la recherche de membres qu'une fois la frappe terminée.
function avecDelai(fonction, delai) {
    let minuteur = null;
    return (...parametres) => {
        clearTimeout(minuteur);
        minuteur = setTimeout(() => fonction(...parametres), delai);
    };
}

function pointeurTactile() {
    return window.matchMedia("(pointer: coarse)").matches;
}

function ecranEtroit() {
    return window.matchMedia("(max-width: 760px)").matches;
}

function fenetreActive() {
    return document.visibilityState === "visible" && document.hasFocus();
}

// -- Dates (le serveur envoie de l'UTC, on affiche à l'heure locale) --
function debutDuJour(date) {
    return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function ecartEnJours(date) {
    return Math.round((debutDuJour(new Date()) - debutDuJour(date)) / 86400000);
}

function memeJour(dateA, dateB) {
    return debutDuJour(dateA).getTime() === debutDuJour(dateB).getTime();
}

function heureCourte(iso) {
    return new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function libelleJour(iso) {
    const date = new Date(iso);
    const ecart = ecartEnJours(date);
    if (ecart === 0) {
        return "Aujourd'hui";
    }
    if (ecart === 1) {
        return "Hier";
    }
    const options = { weekday: "long", day: "numeric", month: "long" };
    if (date.getFullYear() !== new Date().getFullYear()) {
        options.year = "numeric";
    }
    const texte = date.toLocaleDateString("fr-FR", options);
    return texte.charAt(0).toUpperCase() + texte.slice(1);
}

function libelleListe(iso) {
    const date = new Date(iso);
    const ecart = ecartEnJours(date);
    if (ecart === 0) {
        return heureCourte(iso);
    }
    if (ecart === 1) {
        return "Hier";
    }
    if (ecart > 1 && ecart < 7) {
        return date.toLocaleDateString("fr-FR", { weekday: "short" });
    }
    return date.toLocaleDateString("fr-FR");
}

function libelleVu(iso) {
    const date = new Date(iso);
    const ecart = ecartEnJours(date);
    if (ecart === 0) {
        return "vu aujourd'hui à " + heureCourte(iso);
    }
    if (ecart === 1) {
        return "vu hier à " + heureCourte(iso);
    }
    return "vu le " + date.toLocaleDateString("fr-FR") + " à " + heureCourte(iso);
}

function dateHeureComplete(iso) {
    return new Date(iso).toLocaleString("fr-FR", {
        weekday: "short",
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
    });
}

// -- Avatars : un rond coloré (la couleur dépend du numéro du membre) --
function initiales(nom) {
    const premiere = nom.charAt(0).toUpperCase();
    const autreMajuscule = nom.slice(1).match(/[A-ZÀ-Ý]/);
    return autreMajuscule ? premiere + autreMajuscule[0] : premiere;
}

function creerAvatar(texte, numero, taille, enLigne) {
    const avatar = creerElement("span", "msg-avatar", texte);
    avatar.style.setProperty("--teinte", String((numero * 137) % 360));
    avatar.setAttribute("aria-hidden", "true");
    if (taille) {
        avatar.classList.add("msg-avatar-" + taille);
    }
    if (enLigne) {
        avatar.classList.add("msg-en-ligne");
    }
    return avatar;
}

function creerAvatarMembre(membre, taille) {
    return creerAvatar(initiales(membre.nom_utilisateur), membre.id, taille, membre.en_ligne);
}

// -- Conversations : titre, interlocuteur, statut --
function autreMembre(conversation) {
    return conversation.membres.find((membre) => membre.id !== moi.id) || null;
}

function titreConversation(conversation) {
    if (conversation.type === "groupe") {
        return conversation.titre || "Groupe";
    }
    const autre = autreMembre(conversation);
    return autre ? autre.nom_utilisateur : "Conversation";
}

function creerAvatarConversation(conversation, taille) {
    if (conversation.type === "groupe") {
        return creerAvatar("👥", conversation.id + 1000, taille, false);
    }
    const autre = autreMembre(conversation);
    return autre ? creerAvatarMembre(autre, taille) : creerAvatar("?", 0, taille, false);
}

function statutMembre(membre) {
    if (membre.en_ligne) {
        return "en ligne";
    }
    return membre.derniere_vue ? libelleVu(membre.derniere_vue) : "hors ligne";
}

function conversationOuverte() {
    return conversationOuverteId === null ? null : conversations.get(conversationOuverteId) || null;
}

function creerLienMembre(membre, classes) {
    const lien = creerElement("a", classes, membre.nom_utilisateur);
    lien.href = "/membre/" + membre.id;
    return lien;
}

// Message discret en bas de l'écran (ex : "Tu as quitté le groupe").
function afficherToast(texte) {
    const toast = creerElement("p", "msg-toast", texte);
    toast.setAttribute("role", "status");
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 4000);
}

// Message d'erreur au-dessus de la zone de saisie.
function afficherNotice(texte) {
    noticeFil.textContent = texte;
    noticeFil.hidden = false;
    clearTimeout(minuteurNotice);
    minuteurNotice = setTimeout(() => {
        noticeFil.hidden = true;
    }, 6000);
}

// -- Fenêtres (modales) --
// pileModales : les fenêtres ouvertes, la dernière étant celle du dessus. Chacune
// se souvient de l'élément qui avait le focus pour le lui rendre à la fermeture.
const pileModales = [];

function ouvrirModale(modale, elementFocus) {
    pileModales.push({ modale, precedent: document.activeElement });
    modale.hidden = false;
    if (elementFocus) {
        elementFocus.focus();
    }
}

function fermerModale(modale) {
    const index = pileModales.findIndex((entree) => entree.modale === modale);
    if (index === -1) {
        return;
    }
    const [entree] = pileModales.splice(index, 1);
    modale.hidden = true;
    if (entree.precedent && document.contains(entree.precedent)) {
        entree.precedent.focus();
    }
}

function modaleEstOuverte(modale) {
    return !modale.hidden;
}

document.querySelectorAll("[data-fermer-modale]").forEach((element) => {
    element.addEventListener("click", () => fermerModale(element.closest(".modale")));
});

document.addEventListener("keydown", (evenement) => {
    if (evenement.key !== "Escape" || pileModales.length === 0) {
        return;
    }
    fermerModale(pileModales[pileModales.length - 1].modale);
});

// ---------- 6. Session et compte ----------
async function chargerSession() {
    try {
        const etat = await appelerApi(URL_SESSION);
        if (!etat.nom_utilisateur) {
            window.location.href = "/connexion";
            return false;
        }
        moi = { id: etat.id, nom_utilisateur: etat.nom_utilisateur, est_admin: etat.est_admin };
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

// ---------- 7. Connexion en direct (WebSocket) ----------
// Le serveur nous "pousse" ici tout ce qui arrive : nouveaux messages, coches,
// "en train d'écrire", arrivées et départs. Si la connexion tombe (veille du
// téléphone, réseau coupé...), on la rétablit toute seule, en attendant de plus
// en plus longtemps entre les essais, puis on se remet à jour (voir resynchroniser).
function ouvrirFlux() {
    const protocole = window.location.protocol === "https:" ? "wss://" : "ws://";
    flux = new WebSocket(protocole + window.location.host + URL_FLUX);

    flux.addEventListener("message", (evenement) => {
        let donnees = null;
        try {
            donnees = JSON.parse(evenement.data);
        } catch (erreur) {
            return;
        }
        enfiler(() => traiterEvenement(donnees));
    });

    flux.addEventListener("close", () => {
        flux = null;
        etatConnexion.hidden = false;
        programmerReconnexion();
    });
}

function programmerReconnexion() {
    tentativesReconnexion += 1;
    const delai = Math.min(1000 * 2 ** (tentativesReconnexion - 1), DELAI_RECONNEXION_MAX);
    setTimeout(async () => {
        // Si la session a expiré entre-temps, inutile de réessayer : on repart se connecter.
        try {
            const etat = await appelerApi(URL_SESSION);
            if (!etat.nom_utilisateur) {
                window.location.href = "/connexion";
                return;
            }
        } catch (erreur) {
            // Serveur injoignable : on réessaiera au prochain tour.
            programmerReconnexion();
            return;
        }
        ouvrirFlux();
    }, delai);
}

function enfiler(tache) {
    fileTraitement = fileTraitement.then(tache).catch((erreur) => console.error(erreur));
}

async function traiterEvenement(evenement) {
    switch (evenement.type) {
        case "pret":
            tentativesReconnexion = 0;
            etatConnexion.hidden = true;
            await resynchroniser(fluxDejaPret);
            fluxDejaPret = true;
            break;
        case "message":
            await recevoirMessage(evenement.message);
            break;
        case "accuse":
            await recevoirAccuse(evenement);
            break;
        case "frappe":
            recevoirFrappe(evenement);
            break;
        case "presence":
            recevoirPresence(evenement);
            break;
        case "conversation":
            recevoirConversation(evenement.conversation);
            break;
        case "conversation_quittee":
            recevoirDepart(evenement.conversation_id);
            break;
        case "message_supprime":
            recevoirSuppression(evenement);
            break;
        default:
            break;
    }
}

// Après une coupure, des choses ont pu se passer sans qu'on les voie : on recharge
// la liste, et le fil de la conversation ouverte.
async function resynchroniser(apresCoupure) {
    try {
        await chargerConversations();
        if (apresCoupure && conversationOuverteId !== null && conversations.has(conversationOuverteId)) {
            const page = await chargerPageMessages(conversationOuverteId, null);
            const premierId = page.messages.length ? page.messages[0].id : Infinity;
            const anciens = messagesOuverts.filter((message) => message.id < premierId);
            messagesOuverts = anciens.concat(page.messages);
            if (anciens.length === 0) {
                ilYAPlusAncien = page.il_y_en_a_plus;
            }
            dessinerFil("conserver");
            marquerLuSiVisible();
        }
    } catch (erreur) {
        console.error(erreur);
    }
}

function recevoirPresence(evenement) {
    conversations.forEach((conversation) => {
        const membre = conversation.membres.find((candidat) => candidat.id === evenement.utilisateur_id);
        if (membre) {
            membre.en_ligne = evenement.en_ligne;
            membre.derniere_vue = evenement.derniere_vue;
        }
    });
    dessinerListe();
    const conversation = conversationOuverte();
    if (conversation) {
        dessinerEntete(conversation);
        if (modaleEstOuverte(modaleInfos)) {
            dessinerInfosConversation();
        }
    }
}

function recevoirFrappe(evenement) {
    const cle = evenement.conversation_id + ":" + evenement.utilisateur_id;
    const ancienne = frappes.get(cle);
    if (ancienne) {
        clearTimeout(ancienne.minuteur);
    }
    const minuteur = setTimeout(() => {
        frappes.delete(cle);
        afficherFrappes();
        dessinerListe();
    }, DUREE_FRAPPE_AFFICHEE);
    frappes.set(cle, { nom: evenement.nom_utilisateur, minuteur });
    afficherFrappes();
    dessinerListe();
}

function effacerFrappe(conversationId, utilisateurId) {
    const cle = conversationId + ":" + utilisateurId;
    const frappe = frappes.get(cle);
    if (frappe) {
        clearTimeout(frappe.minuteur);
        frappes.delete(cle);
    }
}

function nomsQuiEcrivent(conversationId) {
    const noms = [];
    frappes.forEach((frappe, cle) => {
        if (cle.startsWith(conversationId + ":")) {
            noms.push(frappe.nom);
        }
    });
    return noms;
}

function textePourFrappes(noms) {
    if (noms.length === 0) {
        return "";
    }
    if (noms.length === 1) {
        return noms[0] + " est en train d'écrire";
    }
    if (noms.length === 2) {
        return noms[0] + " et " + noms[1] + " écrivent";
    }
    return "Plusieurs personnes écrivent";
}

function afficherFrappes() {
    const noms = conversationOuverteId === null ? [] : nomsQuiEcrivent(conversationOuverteId);
    indicateurFrappe.textContent = textePourFrappes(noms);
    indicateurFrappe.classList.toggle("msg-visible", noms.length > 0);
}

// Signale aux autres que j'écris (au plus une fois toutes les 2,5 secondes).
function signalerFrappe() {
    if (conversationOuverteId === null || !flux || flux.readyState !== WebSocket.OPEN) {
        return;
    }
    if (champMessage.value.trim() === "") {
        return;
    }
    const maintenant = Date.now();
    if (maintenant - dernierSignalFrappe < DELAI_ENTRE_FRAPPES) {
        return;
    }
    dernierSignalFrappe = maintenant;
    flux.send(JSON.stringify({ type: "frappe", conversation_id: conversationOuverteId }));
}

// ---------- 8. Liste des conversations ----------
async function chargerConversations() {
    const liste = await appelerApi(URL_CONVERSATIONS);
    const ouverte = conversationOuverte();
    conversations.clear();
    liste.forEach((conversation) => conversations.set(conversation.id, conversation));

    // Une conversation privée qu'on vient de créer peut manquer à cette liste si elle
    // a été demandée juste après : on la garde. Un groupe absent, lui, n'existe plus
    // pour nous (on en a été retiré pendant une coupure).
    if (ouverte && !conversations.has(ouverte.id)) {
        if (ouverte.type === "prive") {
            conversations.set(ouverte.id, ouverte);
        } else {
            recevoirDepart(ouverte.id);
        }
    }
    dessinerListe();
}

function triConversations(a, b) {
    if (a.activite_le !== b.activite_le) {
        return a.activite_le < b.activite_le ? 1 : -1;
    }
    return b.id - a.id;
}

function totalNonLus() {
    let total = 0;
    conversations.forEach((conversation) => {
        total += conversation.non_lus;
    });
    return total;
}

function apercuConversation(conversation) {
    const noms = nomsQuiEcrivent(conversation.id);
    if (noms.length > 0) {
        return { texte: conversation.type === "groupe" ? noms.join(", ") + " écrit…" : "écrit…", ecrit: true };
    }
    const dernier = conversation.dernier_message;
    if (!dernier) {
        return { texte: conversation.type === "groupe" ? "Groupe créé" : "Dis bonjour 👋", ecrit: false };
    }
    let prefixe = "";
    if (dernier.auteur_id === moi.id) {
        prefixe = "Toi : ";
    } else if (conversation.type === "groupe") {
        prefixe = dernier.auteur + " : ";
    }
    return { texte: prefixe + dernier.apercu, ecrit: false };
}

function creerElementConversation(conversation) {
    const element = creerElement("li");
    const bouton = creerBouton("", "msg-conv");
    bouton.dataset.id = conversation.id;
    bouton.setAttribute("aria-current", conversation.id === conversationOuverteId ? "true" : "false");
    if (conversation.non_lus > 0) {
        bouton.classList.add("non-lu");
    }

    const textes = creerElement("span", "msg-conv-textes");
    const haut = creerElement("span", "msg-conv-haut");
    haut.appendChild(creerElement("span", "msg-conv-titre", titreConversation(conversation)));
    haut.appendChild(creerElement("span", "msg-conv-heure", libelleListe(conversation.activite_le)));

    const apercu = apercuConversation(conversation);
    const bas = creerElement("span", "msg-conv-bas");
    bas.appendChild(creerElement("span", apercu.ecrit ? "msg-conv-apercu msg-ecrit" : "msg-conv-apercu", apercu.texte));
    if (conversation.non_lus > 0) {
        const pastille = creerElement("span", "msg-pastille", conversation.non_lus > 99 ? "99+" : String(conversation.non_lus));
        pastille.setAttribute("aria-label", conversation.non_lus + " messages non lus");
        bas.appendChild(pastille);
    }

    textes.append(haut, bas);
    bouton.append(creerAvatarConversation(conversation), textes);
    bouton.addEventListener("click", () => ouvrirConversation(conversation.id));
    element.appendChild(bouton);
    return element;
}

function dessinerListe() {
    const filtre = champRechercheConversations.value.trim().toLowerCase();
    const triees = [...conversations.values()].sort(triConversations);

    listeConversations.replaceChildren();
    triees.forEach((conversation) => {
        if (filtre && !titreConversation(conversation).toLowerCase().includes(filtre)) {
            return;
        }
        listeConversations.appendChild(creerElementConversation(conversation));
    });

    if (listeConversations.children.length === 0) {
        listeVide.hidden = false;
        listeVide.textContent = filtre
            ? "Aucune conversation ne correspond."
            : "Aucune conversation pour l'instant. Clique sur « + Nouveau » pour écrire à un membre.";
    } else {
        listeVide.hidden = true;
    }

    const total = totalNonLus();
    document.title = (total > 0 ? "(" + total + ") " : "") + "Messagerie — PromptHub";
}

champRechercheConversations.addEventListener("input", dessinerListe);

function recevoirConversation(conversation) {
    conversations.set(conversation.id, conversation);
    dessinerListe();
    if (conversation.id === conversationOuverteId) {
        dessinerEntete(conversation);
        if (modaleEstOuverte(modaleInfos)) {
            dessinerInfosConversation();
        }
    }
}

// J'ai quitté un groupe, ou un administrateur m'en a retiré.
function recevoirDepart(conversationId) {
    const conversation = conversations.get(conversationId);
    conversations.delete(conversationId);
    if (conversationId === conversationOuverteId) {
        fermerConversation();
        fermerModale(modaleInfos);
        if (conversation) {
            afficherToast("Tu ne fais plus partie de « " + titreConversation(conversation) + " ».");
        }
    }
    dessinerListe();
}

// Recharge une seule conversation (sert à récupérer un nombre de non-lus exact).
async function rafraichirConversation(conversationId) {
    try {
        const conversation = await appelerApi(URL_CONVERSATIONS + "/" + conversationId);
        conversations.set(conversation.id, conversation);
        dessinerListe();
    } catch (erreur) {
        // La conversation a disparu entre-temps : rien à faire.
    }
}

// ---------- 9. Fil de messages ----------
async function chargerPageMessages(conversationId, avant) {
    const parametres = avant === null ? "" : "?avant=" + avant;
    return appelerApi(URL_CONVERSATIONS + "/" + conversationId + "/messages" + parametres);
}

async function ouvrirConversation(conversationId) {
    const conversation = conversations.get(conversationId);
    if (!conversation) {
        return;
    }
    if (conversationId === conversationOuverteId) {
        zoneApplication.classList.add("fil-ouvert");
        champMessage.focus();
        return;
    }

    sauvegarderBrouillon();
    numeroOuverture += 1;
    const numero = numeroOuverture;

    conversationOuverteId = conversationId;
    messagesOuverts = [];
    ilYAPlusAncien = false;
    nouveauxHorsEcran = 0;
    idPremierNonLu = null;
    promptJoint = null;
    retirerImage();
    afficherContextePrompt();
    noticeFil.hidden = true;

    filAccueil.hidden = true;
    filActif.hidden = false;
    zoneApplication.classList.add("fil-ouvert");
    champMessage.value = brouillons.get(conversationId) || "";
    ajusterHauteurChamp();
    dessinerEntete(conversation);
    afficherFrappes();
    dessinerListe();
    boutonBas.hidden = true;
    filMessages.replaceChildren(creerElement("p", "msg-etat-fil", "Chargement…"));
    window.history.replaceState(null, "", "/messagerie?c=" + conversationId);

    try {
        const page = await chargerPageMessages(conversationId, null);
        if (numero !== numeroOuverture) {
            return;
        }
        messagesOuverts = page.messages;
        ilYAPlusAncien = page.il_y_en_a_plus;
        idPremierNonLu = trouverPremierNonLu(conversation, messagesOuverts);
        dessinerFil("bas");
        marquerLuSiVisible();
        if (!pointeurTactile()) {
            champMessage.focus();
        }
    } catch (erreur) {
        if (numero !== numeroOuverture) {
            return;
        }
        const message = creerElement("div", "msg-etat-fil");
        message.appendChild(creerElement("p", "", "Impossible de charger les messages."));
        const reessayer = creerBouton("Réessayer", "bouton bouton-discret");
        reessayer.addEventListener("click", () => {
            conversationOuverteId = null;
            ouvrirConversation(conversationId);
        });
        message.appendChild(reessayer);
        filMessages.replaceChildren(message);
    }
}

// Les messages non lus sont toujours les derniers reçus : on repère donc le premier
// d'entre eux en remontant depuis la fin, pour y poser le trait "non lus".
function trouverPremierNonLu(conversation, messages) {
    let reste = conversation.non_lus;
    let trouve = null;
    for (let i = messages.length - 1; i >= 0 && reste > 0; i -= 1) {
        if (messages[i].auteur_id !== moi.id) {
            trouve = messages[i].id;
            reste -= 1;
        }
    }
    return trouve;
}

function fermerConversation() {
    fermerSelection();
    sauvegarderBrouillon();
    numeroOuverture += 1;
    conversationOuverteId = null;
    messagesOuverts = [];
    elementsMessages.clear();
    idPremierNonLu = null;
    filActif.hidden = true;
    filAccueil.hidden = false;
    zoneApplication.classList.remove("fil-ouvert");
    window.history.replaceState(null, "", "/messagerie");
    dessinerListe();
}

function sauvegarderBrouillon() {
    if (conversationOuverteId === null) {
        return;
    }
    if (champMessage.value.trim() === "") {
        brouillons.delete(conversationOuverteId);
    } else {
        brouillons.set(conversationOuverteId, champMessage.value);
    }
}

boutonRetour.addEventListener("click", fermerConversation);

function dessinerEntete(conversation) {
    filAvatar.replaceChildren(creerAvatarConversation(conversation));
    filTitre.textContent = titreConversation(conversation);

    let statut = "";
    let vert = false;
    if (conversation.type === "groupe") {
        statut = conversation.membres.map((membre) => (membre.id === moi.id ? "Toi" : membre.nom_utilisateur)).join(", ");
    } else {
        const autre = autreMembre(conversation);
        if (autre) {
            statut = statutMembre(autre);
            vert = autre.en_ligne;
        }
    }
    filStatut.textContent = statut;
    filStatut.classList.toggle("msg-vert", vert);

    // Un groupe gelé par l'équipe (voir signalements.py) : on peut lire, on ne peut plus écrire.
    const ancienBandeau = document.getElementById("bandeau-gele");
    if (ancienBandeau) {
        ancienBandeau.remove();
    }
    formulaireEnvoi.hidden = Boolean(conversation.gelee);
    if (conversation.gelee) {
        const bandeau = creerElement("p", "msg-gele", "❄️ Ce groupe est gelé par l'équipe PromptHub : tu peux lire les messages, mais plus en écrire.");
        bandeau.id = "bandeau-gele";
        formulaireEnvoi.before(bandeau);
    }
}

function estEnBas() {
    return filMessages.scrollHeight - filMessages.scrollTop - filMessages.clientHeight < MARGE_BAS;
}

// Vrai tant qu'on lit tout en bas du fil : une image qui finit de charger (et agrandit
// le fil) doit alors nous laisser en bas, au lieu de nous remonter.
let suivreBas = true;

function defilerEnBas() {
    suivreBas = true;
    filMessages.scrollTop = filMessages.scrollHeight;
}

// Reconstruit tout le fil. "placement" : "bas" (aller tout en bas) ou "conserver"
// (rester au même endroit, par exemple après le chargement de messages plus anciens).
function dessinerFil(placement) {
    fermerSelection();
    const hauteurAvant = filMessages.scrollHeight;
    const positionAvant = filMessages.scrollTop;
    const etaitEnBas = estEnBas();

    elementsMessages.clear();
    filMessages.replaceChildren();

    if (ilYAPlusAncien) {
        const plus = creerBouton("Voir les messages précédents", "bouton bouton-discret msg-voir-plus");
        plus.addEventListener("click", chargerPlusAncien);
        filMessages.appendChild(plus);
    }

    if (messagesOuverts.length === 0) {
        filMessages.appendChild(creerElement("p", "msg-etat-fil", "Aucun message pour l'instant. Dis bonjour 👋"));
    }

    messagesOuverts.forEach((message, index) => {
        const precedent = index > 0 ? messagesOuverts[index - 1] : null;
        ajouterElementsMessage(message, precedent);
    });

    if (placement === "bas" || (placement === "conserver" && etaitEnBas)) {
        defilerEnBas();
    } else {
        filMessages.scrollTop = filMessages.scrollHeight - hauteurAvant + positionAvant;
    }
    mettreAJourBoutonBas();
}

// Ajoute à la fin du fil (séparateur de jour, trait "non lus" si besoin, puis la bulle).
function ajouterElementsMessage(message, precedent) {
    const date = new Date(message.cree_le);
    if (!precedent || !memeJour(new Date(precedent.cree_le), date)) {
        filMessages.appendChild(creerElement("div", "msg-separateur-jour", libelleJour(message.cree_le)));
    }
    if (message.id === idPremierNonLu) {
        const conversation = conversationOuverte();
        const nombre = conversation ? conversation.non_lus : 0;
        const texte = nombre > 1 ? nombre + " messages non lus" : "1 message non lu";
        filMessages.appendChild(creerElement("div", "msg-separateur-non-lus", texte));
    }
    const ligne = creerLigneMessage(message, precedent);
    elementsMessages.set(message.id, ligne);
    filMessages.appendChild(ligne);
}

function creerLigneMessage(message, precedent) {
    const conversation = conversationOuverte();
    const estMoi = message.auteur_id === moi.id;
    const enSerie =
        precedent !== null &&
        precedent.auteur_id === message.auteur_id &&
        memeJour(new Date(precedent.cree_le), new Date(message.cree_le)) &&
        new Date(message.cree_le) - new Date(precedent.cree_le) < ECART_SERIE_MINUTES * 60000;

    const ligne = creerElement("div", "msg-ligne " + (estMoi ? "msg-ligne-moi" : "msg-ligne-autre"));
    ligne.dataset.id = message.id;
    if (enSerie) {
        ligne.classList.add("msg-ligne-suite");
    }

    const bulle = creerElement("div", "msg-bulle");

    if (conversation && conversation.type === "groupe" && !estMoi && !enSerie) {
        const auteur = creerLienMembre({ id: message.auteur_id, nom_utilisateur: message.auteur }, "msg-auteur");
        auteur.style.setProperty("--teinte", String((message.auteur_id * 137) % 360));
        bulle.appendChild(auteur);
    }

    if (message.supprime) {
        bulle.classList.add("msg-bulle-supprimee");
        bulle.appendChild(creerElement("p", "msg-texte", "🚫 Ce message a été supprimé"));
    } else {
        if (message.prompt) {
            bulle.appendChild(creerCartePrompt(message.prompt));
        }
        if (message.a_image) {
            bulle.appendChild(creerImageMessage(message));
        }
        if (message.contenu) {
            bulle.appendChild(creerElement("p", "msg-texte", message.contenu));
        }
    }

    const pied = creerElement("div", "msg-pied");
    pied.appendChild(creerElement("span", "", heureCourte(message.cree_le)));
    if (estMoi && !message.supprime) {
        const coches = creerBouton("", "msg-coches");
        coches.addEventListener("click", () => ouvrirInfosMessage(message.id));
        remplirCoches(coches, etatCoches(message));
        pied.appendChild(coches);
    }
    bulle.appendChild(pied);
    ligne.appendChild(bulle);

    if (!message.supprime) {
        // Les options du message : une flèche ⌄ au survol (ordinateur), un appui long (téléphone).
        const options = creerBouton("⌄", "msg-menu-bouton");
        options.setAttribute("aria-label", "Options du message");
        options.setAttribute("aria-haspopup", "menu");
        options.addEventListener("click", (evenement) => {
            evenement.stopPropagation();
            ouvrirMenuMessage(message, options);
        });
        bulle.appendChild(options);
        brancherAppuiLong(ligne, message);
    }
    return ligne;
}

// ---------- Options d'un message ----------
// Comme dans WhatsApp. Sur ordinateur : une flèche ⌄ apparaît au survol du message et ouvre un panneau
// (Copier, Infos, Supprimer pour mes messages, Signaler pour ceux des autres). Sur téléphone : un appui
// long d'environ une seconde sélectionne le message ; une barre apparaît en haut, avec ⋮ pour le panneau.
const DUREE_APPUI_LONG = 800;
const DEPLACEMENT_MAX_APPUI = 10;
let menuMessage = null;
let selection = null;

function optionsDuMessage(message) {
    const options = [];
    if (message.contenu) {
        options.push({ icone: "📋", libelle: "Copier", rapide: true, action: () => copierMessage(message) });
    }
    if (message.auteur_id === moi.id) {
        options.push({ icone: "ⓘ", libelle: "Infos", action: () => ouvrirInfosMessage(message.id) });
        options.push({ icone: "🗑", libelle: "Supprimer", rapide: true, danger: true, action: () => supprimerMessage(message.id) });
    } else {
        options.push({ icone: "🚩", libelle: "Signaler", danger: true, action: () => signalerMessage(message) });
    }
    return options;
}

async function copierMessage(message) {
    try {
        await navigator.clipboard.writeText(message.contenu);
        afficherToast("Message copié.");
    } catch (erreur) {
        const zone = creerElement("textarea");
        zone.value = message.contenu;
        document.body.appendChild(zone);
        zone.select();
        const copie = document.execCommand("copy");
        zone.remove();
        afficherToast(copie ? "Message copié." : "Impossible de copier ce message.");
    }
}

function signalerMessage(message) {
    if (window.PromptHub && window.PromptHub.signaler) {
        window.PromptHub.signaler({ objet: "message", id: message.id, titre: "ce message" });
    } else {
        afficherToast("Le signalement n'est pas disponible pour le moment.");
    }
}

function fermerMenuMessage() {
    if (menuMessage === null) {
        return;
    }
    menuMessage.panneau.remove();
    document.removeEventListener("pointerdown", menuMessage.dehors, true);
    document.removeEventListener("keydown", menuMessage.touche, true);
    filMessages.removeEventListener("scroll", fermerMenuMessage);
    window.removeEventListener("resize", fermerMenuMessage);
    menuMessage = null;
}

// Le panneau d'options, posé sous "ancre" (le bouton ⌄ ou ⋮), contre le bord le plus proche.
function ouvrirMenuMessage(message, ancre) {
    if (menuMessage !== null && menuMessage.ancre === ancre) {
        fermerMenuMessage();
        return;
    }
    fermerMenuMessage();
    const panneau = creerElement("div", "msg-menu");
    panneau.setAttribute("role", "menu");
    optionsDuMessage(message).forEach((option) => {
        const bouton = creerBouton("", "msg-menu-item" + (option.danger ? " msg-menu-danger" : ""));
        bouton.setAttribute("role", "menuitem");
        bouton.append(creerElement("span", "msg-menu-icone", option.icone), creerElement("span", "", option.libelle));
        bouton.addEventListener("click", () => {
            fermerSelection();
            option.action();
        });
        panneau.appendChild(bouton);
    });
    document.body.appendChild(panneau);

    const zone = ancre.getBoundingClientRect();
    const gauche = Math.min(Math.max(8, zone.right - panneau.offsetWidth), window.innerWidth - panneau.offsetWidth - 8);
    let haut = zone.bottom + 4;
    if (haut + panneau.offsetHeight > window.innerHeight - 8) {
        haut = Math.max(8, zone.top - panneau.offsetHeight - 4);
    }
    panneau.style.left = gauche + "px";
    panneau.style.top = haut + "px";

    const dehors = (evenement) => {
        if (!panneau.contains(evenement.target) && !ancre.contains(evenement.target)) {
            fermerMenuMessage();
        }
    };
    const touche = (evenement) => {
        if (evenement.key === "Escape") {
            evenement.stopPropagation();
            fermerMenuMessage();
            ancre.focus();
        }
    };
    document.addEventListener("pointerdown", dehors, true);
    document.addEventListener("keydown", touche, true);
    filMessages.addEventListener("scroll", fermerMenuMessage);
    window.addEventListener("resize", fermerMenuMessage);
    menuMessage = { panneau, ancre, dehors, touche };
    panneau.querySelector("button").focus();
}

// Le message sélectionné par un appui long : surbrillance + barre d'actions à la place de l'en-tête.
function fermerSelection() {
    fermerMenuMessage();
    if (selection === null) {
        return;
    }
    selection.ligne.classList.remove("msg-ligne-choisie");
    selection.barre.remove();
    document.removeEventListener("keydown", selection.touche);
    selection = null;
}

function entrerSelection(message, ligne) {
    fermerSelection();
    const barre = creerElement("div", "msg-selection");
    const retour = creerBouton("←", "msg-bouton-rond");
    retour.setAttribute("aria-label", "Annuler la sélection");
    retour.addEventListener("click", fermerSelection);
    barre.append(retour, creerElement("span", "msg-selection-nombre", "1"), creerElement("span", "msg-selection-espace"));

    optionsDuMessage(message).filter((option) => option.rapide).forEach((option) => {
        const bouton = creerBouton(option.icone, "msg-bouton-rond");
        bouton.setAttribute("aria-label", option.libelle);
        bouton.addEventListener("click", () => {
            fermerSelection();
            option.action();
        });
        barre.appendChild(bouton);
    });
    const plus = creerBouton("⋮", "msg-bouton-rond");
    plus.setAttribute("aria-label", "Plus d'options");
    plus.setAttribute("aria-haspopup", "menu");
    plus.addEventListener("click", (evenement) => {
        evenement.stopPropagation();
        ouvrirMenuMessage(message, plus);
    });
    barre.appendChild(plus);

    document.querySelector(".msg-fil-entete").appendChild(barre);
    ligne.classList.add("msg-ligne-choisie");
    const touche = (evenement) => {
        if (evenement.key === "Escape") {
            fermerSelection();
        }
    };
    document.addEventListener("keydown", touche);
    selection = { ligne, barre, touche, ouverteA: Date.now() };
}

// Un toucher dans le fil referme la sélection (sauf celui qui vient de la faire apparaître).
filMessages.addEventListener("click", () => {
    if (selection !== null && Date.now() - selection.ouverteA > 500) {
        fermerSelection();
    }
});

// Appui long (doigt seulement) : la souris garde son comportement habituel (sélectionner du texte).
function brancherAppuiLong(ligne, message) {
    let minuteur = null;
    let depart = null;
    const annuler = () => {
        clearTimeout(minuteur);
        minuteur = null;
    };
    ligne.addEventListener("pointerdown", (evenement) => {
        if (evenement.pointerType === "mouse" || evenement.target.closest("a, button")) {
            return;
        }
        depart = { x: evenement.clientX, y: evenement.clientY };
        annuler();
        minuteur = setTimeout(() => {
            minuteur = null;
            if (navigator.vibrate) {
                navigator.vibrate(15);
            }
            entrerSelection(message, ligne);
        }, DUREE_APPUI_LONG);
    });
    ligne.addEventListener("pointermove", (evenement) => {
        if (minuteur !== null && Math.hypot(evenement.clientX - depart.x, evenement.clientY - depart.y) > DEPLACEMENT_MAX_APPUI) {
            annuler();
        }
    });
    ["pointerup", "pointercancel", "pointerleave"].forEach((nom) => ligne.addEventListener(nom, annuler));
    // Le menu du navigateur (copier/coller du texte) n'a pas à s'ouvrir à la place du nôtre.
    ligne.addEventListener("contextmenu", (evenement) => {
        if (window.matchMedia("(pointer: coarse)").matches) {
            evenement.preventDefault();
        }
    });
}

function creerCartePrompt(prompt) {
    const titre = prompt.titre === null ? "Prompt supprimé" : prompt.titre;
    let carte = null;
    if (prompt.titre === null) {
        carte = creerElement("div", "msg-carte-prompt");
    } else {
        carte = creerElement("a", "msg-carte-prompt");
        carte.href = "/bibliotheque?q=" + encodeURIComponent(prompt.titre);
    }
    carte.appendChild(creerElement("span", "msg-carte-prompt-legende", "📎 Prompt partagé"));
    carte.appendChild(creerElement("span", "msg-carte-prompt-titre", titre));
    return carte;
}

function creerImageMessage(message) {
    const image = creerElement("img", "msg-image");
    image.src = URL_MESSAGES + "/" + message.id + "/image";
    image.alt = "Image envoyée par " + message.auteur;
    image.loading = "lazy";
    image.addEventListener("click", () => ouvrirLightbox(image.src));
    // Une image qui finit de charger agrandit le fil : si on était en bas, on y reste.
    image.addEventListener("load", () => {
        if (suivreBas) {
            defilerEnBas();
        }
    });
    return image;
}

function ouvrirLightbox(url) {
    lightboxImage.src = url;
    ouvrirModale(lightbox, boutonFermerLightbox);
}

boutonFermerLightbox.addEventListener("click", () => fermerModale(lightbox));
lightbox.addEventListener("click", (evenement) => {
    if (evenement.target === lightbox) {
        fermerModale(lightbox);
    }
});

async function chargerPlusAncien() {
    if (chargementAncienEnCours || !ilYAPlusAncien || messagesOuverts.length === 0) {
        return;
    }
    chargementAncienEnCours = true;
    const numero = numeroOuverture;
    try {
        const page = await chargerPageMessages(conversationOuverteId, messagesOuverts[0].id);
        if (numero !== numeroOuverture) {
            return;
        }
        messagesOuverts = page.messages.concat(messagesOuverts);
        ilYAPlusAncien = page.il_y_en_a_plus;
        dessinerFil("conserver");
    } catch (erreur) {
        afficherNotice(erreur.message);
    } finally {
        chargementAncienEnCours = false;
    }
}

function mettreAJourBoutonBas() {
    const loin = filMessages.scrollHeight - filMessages.scrollTop - filMessages.clientHeight > 250;
    if (estEnBas()) {
        nouveauxHorsEcran = 0;
    }
    boutonBas.hidden = !(loin || nouveauxHorsEcran > 0);
    if (nouveauxHorsEcran === 0) {
        boutonBasTexte.textContent = "Aller en bas";
    } else if (nouveauxHorsEcran === 1) {
        boutonBasTexte.textContent = "1 nouveau message";
    } else {
        boutonBasTexte.textContent = nouveauxHorsEcran + " nouveaux messages";
    }
}

filMessages.addEventListener("scroll", () => {
    suivreBas = estEnBas();
    mettreAJourBoutonBas();
    if (estEnBas()) {
        marquerLuSiVisible();
    }
    if (filMessages.scrollTop < 80) {
        chargerPlusAncien();
    }
});

boutonBas.addEventListener("click", () => {
    defilerEnBas();
    mettreAJourBoutonBas();
    marquerLuSiVisible();
});

// Un nouveau message arrive (de quelqu'un d'autre, ou le mien renvoyé par le serveur).
async function recevoirMessage(message) {
    const estMoi = message.auteur_id === moi.id;
    let conversation = conversations.get(message.conversation_id);

    if (!conversation) {
        // Première fois qu'on entend parler de cette conversation (quelqu'un m'écrit
        // pour la première fois) : on va chercher son contenu, qui compte déjà ce message.
        try {
            conversation = await appelerApi(URL_CONVERSATIONS + "/" + message.conversation_id);
        } catch (erreur) {
            return;
        }
        conversations.set(conversation.id, conversation);
        dessinerListe();
        return;
    }

    effacerFrappe(conversation.id, message.auteur_id);

    // Le même message peut nous parvenir deux fois (réponse du serveur à mon envoi,
    // puis écho par le flux) : on ne le compte qu'une fois.
    const dejaCompte = conversation.dernier_message && conversation.dernier_message.id >= message.id;
    if (!dejaCompte) {
        conversation.dernier_message = {
            id: message.id,
            auteur_id: message.auteur_id,
            auteur: message.auteur,
            apercu: message.contenu ? message.contenu.replace(/\s+/g, " ").slice(0, 80) : "📷 Photo",
            cree_le: message.cree_le,
        };
        conversation.activite_le = message.cree_le;
        if (!estMoi) {
            conversation.non_lus += 1;
        }
    }

    if (conversation.id === conversationOuverteId && !messagesOuverts.some((existant) => existant.id === message.id)) {
        insererMessageDansFil(message);
    }

    afficherFrappes();
    dessinerListe();
    marquerLuSiVisible();
}

function insererMessageDansFil(message) {
    const etaitEnBas = estEnBas();
    const dernier = messagesOuverts.length ? messagesOuverts[messagesOuverts.length - 1] : null;

    if (dernier && message.id < dernier.id) {
        // Arrivé dans le désordre (rare) : on replace le message puis on redessine.
        messagesOuverts.push(message);
        messagesOuverts.sort((a, b) => a.id - b.id);
        dessinerFil("conserver");
        return;
    }

    messagesOuverts.push(message);
    if (messagesOuverts.length === 1) {
        filMessages.replaceChildren();
    }
    ajouterElementsMessage(message, dernier);

    if (etaitEnBas || message.auteur_id === moi.id) {
        defilerEnBas();
    } else {
        nouveauxHorsEcran += 1;
    }
    mettreAJourBoutonBas();
}

function recevoirSuppression(evenement) {
    const conversation = conversations.get(evenement.conversation_id);
    if (conversation && conversation.dernier_message && conversation.dernier_message.id === evenement.message_id) {
        conversation.dernier_message.apercu = "Message supprimé";
        dessinerListe();
    }
    if (evenement.conversation_id !== conversationOuverteId) {
        return;
    }
    const index = messagesOuverts.findIndex((message) => message.id === evenement.message_id);
    if (index === -1) {
        return;
    }
    const message = messagesOuverts[index];
    message.supprime = true;
    message.contenu = "";
    message.a_image = false;
    message.prompt = null;

    const ancien = elementsMessages.get(message.id);
    const nouveau = creerLigneMessage(message, index > 0 ? messagesOuverts[index - 1] : null);
    if (ancien) {
        ancien.replaceWith(nouveau);
    }
    elementsMessages.set(message.id, nouveau);
    if (modaleEstOuverte(modaleInfosMessage)) {
        fermerModale(modaleInfosMessage);
    }
}

async function supprimerMessage(messageId) {
    if (!window.confirm("Supprimer ce message pour tout le monde ?")) {
        return;
    }
    try {
        await appelerApi(URL_MESSAGES + "/" + messageId, { method: "DELETE" });
    } catch (erreur) {
        afficherNotice(erreur.message);
    }
}

// ---------- 10. Coches et lecture ----------
// ✓ envoyé · ✓✓ remis (le destinataire est connecté) · ✓✓ en cyan : lu.
// Dans un groupe, "remis" et "lu" signifient : par TOUS les destinataires.
function etatCoches(message) {
    const accuses = message.accuses || [];
    if (accuses.length === 0) {
        return "envoye";
    }
    if (accuses.every((accuse) => accuse.lu_le)) {
        return "lu";
    }
    if (accuses.every((accuse) => accuse.livre_le)) {
        return "remis";
    }
    return "envoye";
}

const LIBELLES_COCHES = { envoye: "Envoyé", remis: "Remis", lu: "Lu" };

function remplirCoches(element, etat) {
    element.dataset.etat = etat;
    element.textContent = etat === "envoye" ? "✓" : "✓✓";
    element.setAttribute("aria-label", LIBELLES_COCHES[etat] + " — voir les détails");
    element.title = LIBELLES_COCHES[etat];
}

function mettreAJourCochesMessage(message) {
    const ligne = elementsMessages.get(message.id);
    const coches = ligne ? ligne.querySelector(".msg-coches") : null;
    if (coches) {
        remplirCoches(coches, etatCoches(message));
    }
}

async function recevoirAccuse(evenement) {
    const conversation = conversations.get(evenement.conversation_id);

    // C'est moi qui ai lu (peut-être depuis un autre onglet) : plus de pastille.
    if (evenement.utilisateur_id === moi.id) {
        if (evenement.etat === "lu" && conversation) {
            if (conversation.dernier_message && conversation.dernier_message.id > evenement.jusqu_a_id) {
                // Un message est arrivé après celui-là : on demande le compte exact au serveur.
                await rafraichirConversation(conversation.id);
            } else {
                conversation.non_lus = 0;
                dessinerListe();
            }
        }
        return;
    }

    if (evenement.conversation_id !== conversationOuverteId) {
        return;
    }
    messagesOuverts.forEach((message) => {
        if (message.auteur_id !== moi.id || !message.accuses || message.id > evenement.jusqu_a_id) {
            return;
        }
        const accuse = message.accuses.find((candidat) => candidat.utilisateur_id === evenement.utilisateur_id);
        if (!accuse) {
            return;
        }
        let change = false;
        if (!accuse.livre_le) {
            accuse.livre_le = evenement.le;
            change = true;
        }
        if (evenement.etat === "lu" && !accuse.lu_le) {
            accuse.lu_le = evenement.le;
            change = true;
        }
        if (change) {
            mettreAJourCochesMessage(message);
        }
    });
    if (modaleEstOuverte(modaleInfosMessage)) {
        dessinerInfosMessage();
    }
}

// Dit au serveur que j'ai lu la conversation, mais seulement si je la regarde
// vraiment : fenêtre visible et active, conversation affichée, et fil tout en bas.
async function marquerLuSiVisible() {
    const conversation = conversationOuverte();
    if (!conversation || conversation.non_lus === 0 || marquageEnCours) {
        return;
    }
    const filVisible = !ecranEtroit() || zoneApplication.classList.contains("fil-ouvert");
    if (!filVisible || !fenetreActive() || !estEnBas()) {
        return;
    }

    marquageEnCours = true;
    const dernierId = conversation.dernier_message ? conversation.dernier_message.id : 0;
    try {
        await appelerApi(URL_CONVERSATIONS + "/" + conversation.id + "/lu", { method: "POST" });
        const aJour = conversations.get(conversation.id);
        if (aJour && (aJour.dernier_message ? aJour.dernier_message.id : 0) === dernierId) {
            aJour.non_lus = 0;
            dessinerListe();
        }
    } catch (erreur) {
        // Pas grave : on réessaiera au prochain message ou au prochain défilement.
    } finally {
        marquageEnCours = false;
    }
}

window.addEventListener("focus", marquerLuSiVisible);
document.addEventListener("visibilitychange", marquerLuSiVisible);

// ---------- 11. Saisie et envoi ----------
function ajusterHauteurChamp() {
    champMessage.style.height = "auto";
    champMessage.style.height = Math.min(champMessage.scrollHeight, 144) + "px";
}

champMessage.addEventListener("input", () => {
    ajusterHauteurChamp();
    signalerFrappe();
});

// Entrée envoie, Maj+Entrée va à la ligne. (Sur téléphone, Entrée va à la ligne :
// c'est le bouton "Envoyer" qui envoie.)
champMessage.addEventListener("keydown", (evenement) => {
    if (evenement.key === "Enter" && !evenement.shiftKey && !evenement.isComposing && !pointeurTactile()) {
        evenement.preventDefault();
        formulaireEnvoi.requestSubmit();
    }
});

champMessage.addEventListener("paste", (evenement) => {
    const fichiers = evenement.clipboardData ? [...evenement.clipboardData.files] : [];
    const image = fichiers.find((fichier) => TYPES_IMAGE.includes(fichier.type));
    if (image) {
        evenement.preventDefault();
        choisirImage(image);
    }
});

boutonImage.addEventListener("click", () => champImage.click());

champImage.addEventListener("change", () => {
    if (champImage.files.length > 0) {
        choisirImage(champImage.files[0]);
    }
    champImage.value = "";
});

function choisirImage(fichier) {
    if (!TYPES_IMAGE.includes(fichier.type)) {
        afficherNotice("Format d'image non accepté (PNG, JPEG, GIF ou WebP).");
        return;
    }
    if (fichier.size > TAILLE_MAX_IMAGE) {
        afficherNotice("L'image est trop lourde (5 Mo maximum).");
        return;
    }
    retirerImage();
    imageEnAttente = fichier;
    urlApercuImage = URL.createObjectURL(fichier);
    apercuImageMiniature.src = urlApercuImage;
    apercuImageNom.textContent = fichier.name || "Image collée";
    apercuImage.hidden = false;
    noticeFil.hidden = true;
}

function retirerImage() {
    imageEnAttente = null;
    if (urlApercuImage) {
        URL.revokeObjectURL(urlApercuImage);
        urlApercuImage = null;
    }
    apercuImage.hidden = true;
    apercuImageMiniature.removeAttribute("src");
}

boutonRetirerImage.addEventListener("click", retirerImage);

// Le prompt "joint" vient du bouton ✉️ Message de la bibliothèque (voir démarrage).
function afficherContextePrompt() {
    contextePrompt.hidden = promptJoint === null;
    contextePromptTitre.textContent = promptJoint ? promptJoint.titre : "";
}

boutonRetirerContexte.addEventListener("click", () => {
    promptJoint = null;
    afficherContextePrompt();
});

formulaireEnvoi.addEventListener("submit", async (evenement) => {
    evenement.preventDefault();
    const conversation = conversationOuverte();
    if (!conversation || envoiEnCours) {
        return;
    }
    const contenu = champMessage.value.trim();
    if (contenu === "" && imageEnAttente === null) {
        return;
    }

    envoiEnCours = true;
    boutonEnvoyer.disabled = true;
    const donnees = new FormData();
    donnees.append("contenu", contenu);
    if (imageEnAttente) {
        donnees.append("image", imageEnAttente);
    }
    if (promptJoint) {
        donnees.append("prompt_id", promptJoint.id);
    }

    try {
        const message = await appelerApi(URL_CONVERSATIONS + "/" + conversation.id + "/messages", {
            method: "POST",
            body: donnees,
        });
        champMessage.value = "";
        brouillons.delete(conversation.id);
        ajusterHauteurChamp();
        retirerImage();
        promptJoint = null;
        afficherContextePrompt();
        noticeFil.hidden = true;
        dernierSignalFrappe = 0;
        enfiler(() => recevoirMessage(message));
    } catch (erreur) {
        // Le texte reste dans le champ : on peut simplement réessayer.
        afficherNotice(erreur.message);
    } finally {
        envoiEnCours = false;
        boutonEnvoyer.disabled = false;
        if (!pointeurTactile()) {
            champMessage.focus();
        }
    }
});

// ---------- 12. Infos d'un message ----------
let messageInfosId = null;

function ouvrirInfosMessage(messageId) {
    messageInfosId = messageId;
    dessinerInfosMessage();
    if (!modaleEstOuverte(modaleInfosMessage)) {
        ouvrirModale(modaleInfosMessage, modaleInfosMessage.querySelector(".modale-fermer"));
    }
}

function dessinerInfosMessage() {
    const message = messagesOuverts.find((candidat) => candidat.id === messageInfosId);
    const conversation = conversationOuverte();
    if (!message || !conversation) {
        return;
    }

    contenuInfosMessage.replaceChildren();
    contenuInfosMessage.appendChild(creerElement("h2", "", "Infos du message"));

    let resume = message.contenu;
    if (!resume) {
        resume = message.a_image ? "📷 Photo" : "";
    } else if (message.a_image) {
        resume = "📷 " + resume;
    }
    contenuInfosMessage.appendChild(creerElement("p", "msg-apercu-message", resume));
    contenuInfosMessage.appendChild(creerElement("p", "texte-doux", "Envoyé " + dateHeureComplete(message.cree_le)));

    const accuses = message.accuses || [];
    if (accuses.length === 0) {
        contenuInfosMessage.appendChild(creerElement("p", "texte-doux", "Personne d'autre dans cette conversation."));
        return;
    }

    const liste = creerElement("ul", "msg-accuses");
    accuses.forEach((accuse) => {
        const membre = conversation.membres.find((candidat) => candidat.id === accuse.utilisateur_id);
        const nom = membre ? membre.nom_utilisateur : "Ancien membre";
        const element = creerElement("li", "msg-accuse");
        element.appendChild(creerAvatar(initiales(nom), accuse.utilisateur_id, "petit", false));
        element.appendChild(creerElement("span", "msg-accuse-nom", nom));

        const lu = creerElement("span", "msg-accuse-ligne", "");
        lu.textContent = accuse.lu_le ? "✓✓ Lu " + dateHeureComplete(accuse.lu_le) : "✓✓ Pas encore lu";
        lu.classList.toggle("msg-lu", Boolean(accuse.lu_le));
        const livre = creerElement("span", "msg-accuse-ligne", "");
        livre.textContent = accuse.livre_le ? "✓ Remis " + dateHeureComplete(accuse.livre_le) : "✓ Pas encore remis (hors ligne)";
        livre.classList.toggle("msg-fait", Boolean(accuse.livre_le));
        element.append(lu, livre);
        liste.appendChild(element);
    });
    contenuInfosMessage.appendChild(liste);
}

// ---------- 13. Nouvelle conversation ----------
// Membres cochés pour le futur groupe : identifiant -> pseudo.
const selectionGroupe = new Map();
// Numéro de la dernière recherche lancée pour chaque liste : évite d'afficher une
// vieille réponse qui arriverait après une plus récente.
const numerosRecherche = new WeakMap();

function choisirOnglet(idPanneau) {
    ongletsNouvelle.forEach((onglet) => {
        const actif = onglet.dataset.panneau === idPanneau;
        onglet.classList.toggle("actif", actif);
        onglet.setAttribute("aria-selected", String(actif));
    });
    document.getElementById("panneau-membre").hidden = idPanneau !== "panneau-membre";
    document.getElementById("panneau-groupe").hidden = idPanneau !== "panneau-groupe";
}

ongletsNouvelle.forEach((onglet) => {
    onglet.addEventListener("click", () => {
        choisirOnglet(onglet.dataset.panneau);
        const champ = onglet.dataset.panneau === "panneau-membre" ? rechercheMembre : nomGroupe;
        champ.focus();
    });
});

function ouvrirModaleNouvelle(idPanneau) {
    selectionGroupe.clear();
    rechercheMembre.value = "";
    rechercheGroupe.value = "";
    nomGroupe.value = "";
    messageGroupe.textContent = "";
    messageGroupe.className = "message";
    dessinerPuces();
    choisirOnglet(idPanneau);
    ouvrirModale(modaleNouvelle, idPanneau === "panneau-membre" ? rechercheMembre : nomGroupe);
    chercherMembres(rechercheMembre.value, resultatsMembre, ouvrirConversationAvecMembre, false);
    chercherMembres(rechercheGroupe.value, resultatsGroupe, basculerMembreGroupe, true);
}

boutonNouvelleConversation.addEventListener("click", () => ouvrirModaleNouvelle("panneau-membre"));
boutonAccueilNouvelle.addEventListener("click", () => ouvrirModaleNouvelle("panneau-membre"));

function creerLigneMembre(membre, auClic, estCoche) {
    const element = creerElement("li");
    const ligne = creerElement(auClic ? "button" : "div", "msg-membre");
    if (auClic) {
        ligne.type = "button";
        ligne.addEventListener("click", () => auClic(membre));
        if (estCoche !== undefined) {
            ligne.setAttribute("aria-pressed", String(estCoche));
        }
    }
    ligne.appendChild(creerAvatarMembre(membre, "petit"));

    const textes = creerElement("span", "msg-membre-textes");
    textes.appendChild(creerElement("span", "msg-membre-nom", membre.nom_utilisateur));
    const statut = creerElement("span", membre.en_ligne ? "msg-membre-statut msg-vert" : "msg-membre-statut", statutMembre(membre));
    textes.appendChild(statut);
    ligne.appendChild(textes);

    if (membre.est_admin) {
        ligne.appendChild(creerElement("span", "badge badge-admin", "Admin"));
    }
    element.appendChild(ligne);
    return element;
}

// Cherche des membres (l'annuaire) et remplit la liste "conteneur". Pour la liste
// du groupe, les lignes se cochent / décochent ; pour la liste simple, un clic ouvre
// directement la conversation.
async function chercherMembres(recherche, conteneur, auClic, pourGroupe) {
    const numero = (numerosRecherche.get(conteneur) || 0) + 1;
    numerosRecherche.set(conteneur, numero);
    try {
        const membres = await appelerApi(URL_MEMBRES + "?q=" + encodeURIComponent(recherche.trim()));
        if (numero !== numerosRecherche.get(conteneur)) {
            return;
        }
        conteneur.replaceChildren();
        if (membres.length === 0) {
            conteneur.appendChild(creerElement("li", "msg-membres-vide", "Aucun membre trouvé."));
            return;
        }
        membres.forEach((membre) => {
            conteneur.appendChild(creerLigneMembre(membre, auClic, pourGroupe ? selectionGroupe.has(membre.id) : undefined));
        });
    } catch (erreur) {
        conteneur.replaceChildren(creerElement("li", "msg-membres-vide", erreur.message));
    }
}

rechercheMembre.addEventListener(
    "input",
    avecDelai(() => chercherMembres(rechercheMembre.value, resultatsMembre, ouvrirConversationAvecMembre, false), 250)
);
rechercheGroupe.addEventListener(
    "input",
    avecDelai(() => chercherMembres(rechercheGroupe.value, resultatsGroupe, basculerMembreGroupe, true), 250)
);

// Ouvre (ou crée) la conversation privée avec un membre. "prompt" : si on vient du
// bouton ✉️ Message d'un prompt, ce prompt sera joint au premier message.
async function ouvrirConversationAvecMembre(membre, prompt) {
    try {
        const reponse = await envoyerJson(URL_CONVERSATIONS + "/prive", "POST", { utilisateur_id: membre.id });
        conversations.set(reponse.conversation.id, reponse.conversation);
        if (modaleEstOuverte(modaleNouvelle)) {
            fermerModale(modaleNouvelle);
        }
        dessinerListe();
        await ouvrirConversation(reponse.conversation.id);
        if (prompt) {
            promptJoint = prompt;
            afficherContextePrompt();
        }
        champMessage.focus();
    } catch (erreur) {
        afficherToast(erreur.message);
    }
}

function basculerMembreGroupe(membre) {
    if (selectionGroupe.has(membre.id)) {
        selectionGroupe.delete(membre.id);
    } else {
        selectionGroupe.set(membre.id, membre.nom_utilisateur);
    }
    messageGroupe.textContent = "";
    dessinerPuces();
    chercherMembres(rechercheGroupe.value, resultatsGroupe, basculerMembreGroupe, true);
}

function dessinerPuces() {
    pucesGroupe.replaceChildren();
    selectionGroupe.forEach((nom, id) => {
        const puce = creerElement("li", "msg-puce");
        puce.appendChild(creerElement("span", "", nom));
        const retirer = creerBouton("✕", "");
        retirer.setAttribute("aria-label", "Retirer " + nom);
        retirer.addEventListener("click", () => {
            selectionGroupe.delete(id);
            dessinerPuces();
            chercherMembres(rechercheGroupe.value, resultatsGroupe, basculerMembreGroupe, true);
        });
        puce.appendChild(retirer);
        pucesGroupe.appendChild(puce);
    });
}

boutonCreerGroupe.addEventListener("click", async () => {
    const titre = nomGroupe.value.trim();
    if (titre.length < 2) {
        messageGroupe.textContent = "Donne un nom au groupe (2 caractères minimum).";
        messageGroupe.className = "message erreur";
        return;
    }
    if (selectionGroupe.size === 0) {
        messageGroupe.textContent = "Choisis au moins un membre.";
        messageGroupe.className = "message erreur";
        return;
    }

    boutonCreerGroupe.disabled = true;
    try {
        const conversation = await envoyerJson(URL_CONVERSATIONS + "/groupe", "POST", {
            titre,
            membres: [...selectionGroupe.keys()],
        });
        conversations.set(conversation.id, conversation);
        fermerModale(modaleNouvelle);
        dessinerListe();
        await ouvrirConversation(conversation.id);
    } catch (erreur) {
        messageGroupe.textContent = erreur.message;
        messageGroupe.className = "message erreur";
    } finally {
        boutonCreerGroupe.disabled = false;
    }
});

// ---------- 14. Infos d'une conversation (et gestion des groupes) ----------
enteteConversation.addEventListener("click", ouvrirInfosConversation);
boutonInfosConversation.addEventListener("click", ouvrirInfosConversation);

function ouvrirInfosConversation() {
    if (!conversationOuverte()) {
        return;
    }
    dessinerInfosConversation();
    if (!modaleEstOuverte(modaleInfos)) {
        ouvrirModale(modaleInfos, modaleInfos.querySelector(".modale-fermer"));
    }
}

function dessinerInfosConversation() {
    const conversation = conversationOuverte();
    if (!conversation) {
        return;
    }
    contenuInfos.replaceChildren();

    if (conversation.type === "prive") {
        dessinerInfosPrive(conversation);
    } else {
        dessinerInfosGroupe(conversation);
    }
}

function dessinerInfosPrive(conversation) {
    const autre = autreMembre(conversation);
    if (!autre) {
        return;
    }
    const identite = creerElement("div", "msg-infos-identite");
    identite.appendChild(creerAvatarMembre(autre, "grand"));
    identite.appendChild(creerElement("h2", "", autre.nom_utilisateur));
    identite.appendChild(creerElement("p", autre.en_ligne ? "msg-membre-statut msg-vert" : "msg-membre-statut", statutMembre(autre)));
    if (autre.est_admin) {
        identite.appendChild(creerElement("span", "badge badge-admin", "Admin"));
    }
    contenuInfos.appendChild(identite);

    const profil = creerElement("a", "bouton bouton-discret", "Voir le profil");
    profil.href = "/membre/" + autre.id;
    contenuInfos.appendChild(profil);

    const signaler = creerBouton("Signaler cette conversation", "bouton bouton-discret msg-bouton-danger");
    signaler.addEventListener("click", () => signalerConversation("conversation", conversation));
    contenuInfos.appendChild(signaler);
}

function signalerConversation(objet, conversation) {
    if (window.PromptHub && window.PromptHub.signaler) {
        window.PromptHub.signaler({ objet, id: conversation.id, titre: objet === "groupe" ? "ce groupe" : "cette conversation" });
    } else {
        afficherToast("Le signalement n'est pas disponible pour le moment.");
    }
}

function dessinerInfosGroupe(conversation) {
    const suisAdmin = conversation.mon_role === "admin";

    const entete = creerElement("div", "msg-infos-identite");
    entete.appendChild(creerAvatarConversation(conversation, "grand"));
    entete.appendChild(creerElement("h2", "", conversation.titre));
    entete.appendChild(creerElement("p", "texte-doux", conversation.membres.length + " membres"));
    contenuInfos.appendChild(entete);

    if (suisAdmin) {
        const renommer = creerBouton("Renommer le groupe", "bouton bouton-discret");
        renommer.addEventListener("click", () => renommerGroupe(conversation));
        contenuInfos.appendChild(renommer);
    }

    contenuInfos.appendChild(creerElement("h3", "", "Membres"));
    const liste = creerElement("ul", "msg-membres");
    conversation.membres.forEach((membre) => {
        const element = creerElement("li");
        const ligne = creerElement("div", "msg-membre");
        ligne.appendChild(creerAvatarMembre(membre, "petit"));

        const textes = creerElement("span", "msg-membre-textes");
        const nom = creerLienMembre(membre, "msg-membre-nom");
        if (membre.id === moi.id) {
            nom.textContent = membre.nom_utilisateur + " (toi)";
        }
        textes.appendChild(nom);
        textes.appendChild(creerElement("span", membre.en_ligne ? "msg-membre-statut msg-vert" : "msg-membre-statut", statutMembre(membre)));
        ligne.appendChild(textes);

        if (membre.role === "admin") {
            ligne.appendChild(creerElement("span", "badge badge-admin", "Admin du groupe"));
        }
        if (suisAdmin && membre.id !== moi.id) {
            const retirer = creerBouton("Retirer", "bouton bouton-discret msg-bouton-danger");
            retirer.addEventListener("click", () => retirerMembre(conversation, membre));
            ligne.appendChild(retirer);
        }
        element.appendChild(ligne);
        liste.appendChild(element);
    });
    contenuInfos.appendChild(liste);

    if (suisAdmin) {
        contenuInfos.appendChild(creerSectionAjoutMembres(conversation));
    }

    const signaler = creerBouton("Signaler ce groupe", "bouton bouton-discret msg-bouton-danger");
    signaler.addEventListener("click", () => signalerConversation("groupe", conversation));
    contenuInfos.appendChild(signaler);

    const quitter = creerBouton("Quitter le groupe", "bouton bouton-discret msg-bouton-danger");
    quitter.addEventListener("click", () => quitterGroupe(conversation));
    contenuInfos.appendChild(quitter);
}

function creerSectionAjoutMembres(conversation) {
    const section = creerElement("div", "msg-panneau");
    section.appendChild(creerElement("h3", "", "Ajouter des membres"));

    const champ = creerElement("input");
    champ.type = "search";
    champ.placeholder = "Pseudo…";
    champ.autocomplete = "off";
    champ.setAttribute("aria-label", "Chercher un membre à ajouter");
    const resultats = creerElement("ul", "msg-membres");
    section.append(champ, resultats);

    const dejaMembres = new Set(conversation.membres.map((membre) => membre.id));
    let numero = 0;

    async function rechercher() {
        numero += 1;
        const mien = numero;
        try {
            const membres = await appelerApi(URL_MEMBRES + "?q=" + encodeURIComponent(champ.value.trim()));
            if (mien !== numero) {
                return;
            }
            resultats.replaceChildren();
            const candidats = membres.filter((membre) => !dejaMembres.has(membre.id));
            if (candidats.length === 0) {
                resultats.appendChild(creerElement("li", "msg-membres-vide", "Aucun membre à ajouter."));
                return;
            }
            candidats.forEach((membre) => {
                resultats.appendChild(creerLigneMembre(membre, () => ajouterMembre(conversation, membre)));
            });
        } catch (erreur) {
            resultats.replaceChildren(creerElement("li", "msg-membres-vide", erreur.message));
        }
    }

    champ.addEventListener("input", avecDelai(rechercher, 250));
    rechercher();
    return section;
}

async function ajouterMembre(conversation, membre) {
    try {
        const misAJour = await envoyerJson(URL_CONVERSATIONS + "/" + conversation.id + "/membres", "POST", {
            membres: [membre.id],
        });
        conversations.set(misAJour.id, misAJour);
        dessinerListe();
        dessinerInfosConversation();
        dessinerEntete(misAJour);
    } catch (erreur) {
        afficherToast(erreur.message);
    }
}

async function retirerMembre(conversation, membre) {
    if (!window.confirm("Retirer " + membre.nom_utilisateur + " du groupe ?")) {
        return;
    }
    try {
        await appelerApi(URL_CONVERSATIONS + "/" + conversation.id + "/membres/" + membre.id, { method: "DELETE" });
    } catch (erreur) {
        afficherToast(erreur.message);
    }
}

async function quitterGroupe(conversation) {
    if (!window.confirm("Quitter le groupe « " + conversation.titre + " » ?")) {
        return;
    }
    try {
        await appelerApi(URL_CONVERSATIONS + "/" + conversation.id + "/membres/" + moi.id, { method: "DELETE" });
    } catch (erreur) {
        afficherToast(erreur.message);
    }
}

function renommerGroupe(conversation) {
    const nouveauTitre = window.prompt("Nouveau nom du groupe :", conversation.titre);
    if (nouveauTitre === null || nouveauTitre.trim() === "" || nouveauTitre.trim() === conversation.titre) {
        return;
    }
    envoyerJson(URL_CONVERSATIONS + "/" + conversation.id, "PATCH", { titre: nouveauTitre.trim() }).catch((erreur) =>
        afficherToast(erreur.message)
    );
}

// ---------- 15. Démarrage ----------
// Liens directs : /messagerie?avec=12&prompt=3&titre=... vient du bouton ✉️ Message
// d'un prompt (conversation avec son auteur + prompt joint) ; ?c=5 rouvre la
// conversation 5 (c'est ce qu'on a dans la barre d'adresse après un rechargement).
function lireEntier(texte) {
    const nombre = Number.parseInt(texte, 10);
    return Number.isNaN(nombre) ? null : nombre;
}

async function gererLienDirect() {
    const parametres = new URLSearchParams(window.location.search);
    const avec = lireEntier(parametres.get("avec"));
    const promptId = lireEntier(parametres.get("prompt"));
    const conversationId = lireEntier(parametres.get("c"));

    if (avec !== null && avec !== moi.id) {
        const prompt = promptId === null ? null : { id: promptId, titre: parametres.get("titre") || "Prompt" };
        await ouvrirConversationAvecMembre({ id: avec }, prompt);
        return;
    }
    if (conversationId !== null && conversations.has(conversationId)) {
        await ouvrirConversation(conversationId);
        return;
    }
    window.history.replaceState(null, "", "/messagerie");
}

async function demarrer() {
    appliquerTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark");
    if (!(await chargerSession())) {
        return;
    }
    try {
        await chargerConversations();
    } catch (erreur) {
        listeVide.hidden = false;
        listeVide.textContent = "Impossible de charger tes conversations. Recharge la page.";
    }
    ouvrirFlux();
    await gererLienDirect();
}

demarrer();
