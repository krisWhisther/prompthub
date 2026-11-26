"use strict";

/* ============================================================
   PromptHub - pastille-messagerie.js
   Affiche le nombre de messages non lus à côté du lien "Messagerie" du menu.
   Partagé par l'accueil, la bibliothèque et les profils : toute balise portant
   l'attribut data-pastille-messagerie devient une pastille (voir .pastille-non-lus
   dans style.css). La page /messagerie, elle, met sa propre pastille à jour en direct.
   ============================================================ */

// Tout est dans une fonction qui s'appelle elle-même : ce fichier est chargé en même
// temps que script.js, bibliotheque.js... et leurs constantes ne doivent pas se marcher dessus.
(function () {
    const URL_NON_LUS = "/api/messagerie/non-lus";
    const pastilles = document.querySelectorAll("[data-pastille-messagerie]");

    if (pastilles.length === 0) {
        return;
    }

    function afficherTotal(total) {
        pastilles.forEach((pastille) => {
            pastille.hidden = total <= 0;
            pastille.textContent = total > 99 ? "99+" : String(total);
            pastille.setAttribute("aria-label", total + (total > 1 ? " messages non lus" : " message non lu"));
        });
    }

    async function actualiser() {
        try {
            const reponse = await fetch(URL_NON_LUS);
            if (!reponse.ok) {
                // Visiteur non connecté (401) : pas de pastille, et ce n'est pas une erreur.
                afficherTotal(0);
                return;
            }
            const donnees = await reponse.json();
            afficherTotal(Number(donnees.total) || 0);
        } catch (erreur) {
            // Serveur injoignable : on garde l'affichage actuel.
        }
    }

    actualiser();

    // Quand on revient sur l'onglet (après avoir lu ses messages dans un autre, par exemple).
    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) {
            actualiser();
        }
    });
})();
