import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Random;

/**
 * PromptHub : mini serveur Java qui propose une idee de prompt.
 *
 * Il ne parle qu'a Flask (app.py) : le navigateur appelle /api/idee sur le site (port 5050),
 * et c'est Flask qui interroge ce serveur-ci (port 8081, sur ton ordinateur uniquement).
 *
 * Lancement (dans le dossier du projet) :
 *     java "-Dfile.encoding=UTF-8" IdeeServeur.java
 *
 * Tests dans le navigateur :
 *     http://127.0.0.1:8081/api/idee
 *     http://127.0.0.1:8081/api/idee?categorie=Code%20et%20programmation%20%2F%20Dev%20Web
 *
 * Reponse : {"idee": "...", "mots_cles": "...", "categorie": "..."}
 *   - idee      : la phrase affichee sur l'accueil ;
 *   - mots_cles : les mots-clés que le generateur de prompts comprend (page /generateur) ;
 *   - categorie : la categorie de la bibliotheque, ecrite exactement comme dans app.py.
 */
public class IdeeServeur {

    private static final int PORT = 8081;
    private static final Random HASARD = new Random();

    /** Un modele d'idee : la phrase affichee et les mots-cles du generateur (%s = le sujet). */
    private static final class Modele {
        final String phrase;
        final String motsCles;

        Modele(String phrase, String motsCles) {
            this.phrase = phrase;
            this.motsCles = motsCles;
        }
    }

    /** Un sujet : comment on l'ecrit dans la phrase, et comment on l'ecrit pour le generateur. */
    private static final class Sujet {
        final String affiche;
        final String motsCles;

        Sujet(String affiche, String motsCles) {
            this.affiche = affiche;
            this.motsCles = motsCles;
        }
    }

    /** Une categorie de la bibliotheque, avec ses modeles et ses sujets (tous combinables). */
    private static final class Categorie {
        final String nom;
        final List<Modele> modeles;
        final List<Sujet> sujets;

        Categorie(String nom, List<Modele> modeles, List<Sujet> sujets) {
            this.nom = nom;
            this.modeles = modeles;
            this.sujets = sujets;
        }
    }

    private static Modele modele(String phrase, String motsCles) {
        return new Modele(phrase, motsCles);
    }

    private static Sujet sujet(String affiche, String motsCles) {
        return new Sujet(affiche, motsCles);
    }

    // Les 6 categories ci-dessous portent EXACTEMENT les noms de app.py (CATEGORIES).
    // Chaque modele peut etre combine avec chaque sujet de sa categorie : 6 x 4 x 6 = 144 idees.
    // Pour ajouter une idee, ajoute un sujet ou un modele ; garde la meme virgule entre chaque ligne.
    private static final List<Categorie> CATALOGUE = List.of(
            new Categorie(
                    "Création de contenu",
                    List.of(
                            modele("un post Instagram drôle sur %s", "post instagram, %s, drôle"),
                            modele("un article de blog de 500 mots sur %s", "article de blog, %s, 500 mots"),
                            modele("une histoire courte pour des enfants sur %s", "histoire courte, %s, enfants"),
                            modele("10 idées de vidéos courtes sur %s", "idées, vidéo, %s, 10 idées")
                    ),
                    List.of(
                            sujet("le café du matin", "café du matin"),
                            sujet("un voyage en train de nuit", "voyage en train de nuit"),
                            sujet("le marché de ma ville", "marché de ma ville"),
                            sujet("la pluie sur le toit", "pluie sur le toit"),
                            sujet("un jardin sur un balcon", "jardin sur un balcon"),
                            sujet("la première neige", "première neige")
                    )
            ),
            new Categorie(
                    "Éditeurs de photo (IA)",
                    List.of(
                            modele("une image représentant %s en style aquarelle, au format 16:9", "photo, %s, aquarelle, 16:9"),
                            modele("une photo réaliste représentant %s, en lumière dorée", "photo, %s, photoréaliste, lumière dorée"),
                            modele("une peinture à l'huile représentant %s, au format carré", "image, %s, peinture à l'huile, 1:1"),
                            modele("une image cinématographique représentant %s, au format vertical", "image, %s, cinématographique, 9:16")
                    ),
                    List.of(
                            sujet("un coucher de soleil sur la plage", "coucher de soleil sur la plage"),
                            sujet("une ruelle sous la pluie", "ruelle sous la pluie"),
                            sujet("un chat endormi sur un canapé", "chat endormi sur un canapé"),
                            sujet("un marché plein de couleurs", "marché plein de couleurs"),
                            sujet("une cabane dans la forêt", "cabane dans la forêt"),
                            sujet("un phare au milieu des vagues", "phare au milieu des vagues")
                    )
            ),
            new Categorie(
                    "Analyse, correction, résumé et restructuration de texte",
                    List.of(
                            modele("un résumé en 5 points de %s", "résumer, %s, 5 points"),
                            modele("la correction des fautes de %s", "corriger, %s"),
                            modele("une version plus professionnelle de %s", "reformuler, %s, professionnel"),
                            modele("une version plus simple de %s", "simplifier, %s")
                    ),
                    List.of(
                            sujet("ce compte rendu de réunion", "compte rendu de réunion"),
                            sujet("cet e-mail de relance", "e-mail de relance"),
                            sujet("cette lettre de motivation", "lettre de motivation"),
                            sujet("ce rapport de stage", "rapport de stage"),
                            sujet("cette lettre de réclamation", "lettre de réclamation"),
                            sujet("ce paragraphe d'introduction", "paragraphe d'introduction")
                    )
            ),
            new Categorie(
                    "Code et programmation / Dev Web",
                    List.of(
                            modele("une explication simple sur %s pour un débutant", "expliquer, %s, débutant"),
                            modele("un petit programme d'exemple sur %s pour un débutant", "créer, programme, %s, débutant"),
                            modele("une explication sur %s avec une analogie du quotidien", "expliquer, %s, avec une analogie du quotidien"),
                            modele("un programme d'exemple court sur %s", "créer, programme, %s, court")
                    ),
                    List.of(
                            sujet("les boucles en Python", "boucles en Python"),
                            sujet("les jointures SQL", "jointures SQL"),
                            sujet("les balises HTML", "balises HTML"),
                            sujet("les événements en JavaScript", "événements en JavaScript"),
                            sujet("les routes Flask", "routes Flask"),
                            sujet("les commandes Git", "commandes Git")
                    )
            ),
            new Categorie(
                    "Tout pour le e-commerce et le marketing",
                    List.of(
                            modele("une fiche produit rassurante pour %s", "fiche produit, %s, rassurant"),
                            modele("10 slogans pour %s", "slogan, %s"),
                            modele("un e-mail promotionnel pour %s", "e-mail promotionnel, %s"),
                            modele("un plan de lancement pour %s", "plan de lancement, %s")
                    ),
                    List.of(
                            sujet("un savon naturel", "savon naturel"),
                            sujet("une boutique de thé en ligne", "boutique de thé en ligne"),
                            sujet("des sacs en cuir artisanaux", "sacs en cuir artisanaux"),
                            sujet("un service de livraison de repas", "service de livraison de repas"),
                            sujet("un atelier de céramique", "atelier de céramique"),
                            sujet("des jus de fruits locaux", "jus de fruits locaux")
                    )
            ),
            new Categorie(
                    "Éducation et organisation",
                    List.of(
                            modele("un quiz de 10 questions sur %s", "quiz, %s, 10 questions"),
                            modele("une fiche de révision sur %s", "fiche de révision, %s"),
                            modele("un planning de révision de 2 semaines sur %s", "planning de révision, %s, 2 semaines"),
                            modele("une explication sur %s pour des collégiens", "expliquer, %s, collégiens")
                    ),
                    List.of(
                            sujet("la photosynthèse", "photosynthèse"),
                            sujet("la géographie du Bénin", "géographie du Bénin"),
                            sujet("le théorème de Pythagore", "théorème de Pythagore"),
                            sujet("la Révolution française", "Révolution française"),
                            sujet("le système solaire", "système solaire"),
                            sujet("les fractions", "fractions")
                    )
            )
    );

    public static void main(String[] args) {
        try {
            InetSocketAddress adresse = new InetSocketAddress(InetAddress.getLoopbackAddress(), PORT);
            HttpServer serveur = HttpServer.create(adresse, 0);
            serveur.createContext("/api/idee", IdeeServeur::repondre);
            serveur.start();
            System.out.println("Serveur Java pret : http://127.0.0.1:" + PORT + "/api/idee");
            System.out.println("Appuie sur Ctrl + C pour l'arreter.");
        } catch (IOException erreur) {
            System.out.println("Impossible de demarrer le serveur : " + erreur.getMessage());
        }
    }

    /** Traite une requete : renvoie une idee au format JSON (200), ou une erreur (400, 405). */
    private static void repondre(HttpExchange echange) throws IOException {
        if (!"GET".equals(echange.getRequestMethod())) {
            echange.sendResponseHeaders(405, -1);
            echange.close();
            return;
        }

        String demandee = lireCategorie(echange.getRequestURI().getRawQuery());
        Categorie categorie = choisirCategorie(demandee);
        if (categorie == null) {
            envoyer(echange, 400, "{\"erreur\":\"Categorie inconnue.\"}");
            return;
        }

        Modele modele = choisir(categorie.modeles);
        Sujet sujet = choisir(categorie.sujets);
        String idee = "Demande à l'IA " + modele.phrase.replace("%s", sujet.affiche) + ".";
        String motsCles = modele.motsCles.replace("%s", sujet.motsCles);

        envoyer(echange, 200, "{\"idee\":\"" + echapper(idee) + "\","
                + "\"mots_cles\":\"" + echapper(motsCles) + "\","
                + "\"categorie\":\"" + echapper(categorie.nom) + "\"}");
    }

    /** Lit la valeur de ?categorie=... dans l'adresse ("" s'il n'y en a pas). */
    private static String lireCategorie(String requete) {
        if (requete == null) {
            return "";
        }
        for (String morceau : requete.split("&")) {
            if (morceau.startsWith("categorie=")) {
                return URLDecoder.decode(morceau.substring("categorie=".length()), StandardCharsets.UTF_8);
            }
        }
        return "";
    }

    /** La categorie demandee, une au hasard si on n'en demande pas, null si elle n'existe pas. */
    private static Categorie choisirCategorie(String demandee) {
        if (demandee.isEmpty()) {
            return choisir(CATALOGUE);
        }
        for (Categorie categorie : CATALOGUE) {
            if (categorie.nom.equals(demandee)) {
                return categorie;
            }
        }
        return null;
    }

    private static void envoyer(HttpExchange echange, int statut, String json) throws IOException {
        byte[] octets = json.getBytes(StandardCharsets.UTF_8);
        echange.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
        echange.getResponseHeaders().set("Cache-Control", "no-store");
        echange.sendResponseHeaders(statut, octets.length);
        try (OutputStream sortie = echange.getResponseBody()) {
            sortie.write(octets);
        }
    }

    private static <T> T choisir(List<T> liste) {
        return liste.get(HASARD.nextInt(liste.size()));
    }

    /** Protege les guillemets et les antislashs pour que le JSON reste valide. */
    private static String echapper(String texte) {
        return texte.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
