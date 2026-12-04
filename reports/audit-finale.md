# Rapport d'audit — audit-finale

<sub>04/12/2026 16:21 · run `20261204-162104-audit-finale-union` · mode `hybride` · 70 constats · note E · modèles `opus`</sub>

## Résumé

**Note globale : E.** 70 constats vérifiés : 10 critiques, 36 majeurs, 24 mineurs.
Axes prioritaires : Accessibilité (E), Sécurité (E), Green IT (D), Qualité du code (E), Vie privée / RGPD (D).

À corriger avant toute mise en ligne :
- 🔴 Fichier .env versionné : ses secrets (SESSION_SECRET, GEOCODAGE_CLE) sont lisibles par toute personne ayant accès au dépôt et à son historique — `.env`
- 🔴 Mots de passe hachés en SHA1 sans sel : cassables en quelques secondes (tables arc-en-ciel, GPU) — `routes/compte.js:8`
- 🔴 Tout membre connecté peut modifier le prénom et le téléphone de n'importe quel autre membre : il lui suffit de changer l'id dans l'URL, car req.params.id n'est jamais comparé à req.session.membre.id. — `routes/compte.js:29`
- 🔴 Requête SQL construite par concaténation de `ville` (donnée de la requête HTTP) : injection SQL possible — `routes/trajets.js:18`
- 🔴 eval() exécute du code fourni par l'utilisateur : exécution de code arbitraire sur le serveur — `routes/trajets.js:23`

| Axe | Note | 🔴 critique | 🟠 majeure | 🟡 mineure | Total |
|---|:-:|:-:|:-:|:-:|:-:|
| Accessibilité | **E** | 0 | 12 | 3 | 15 |
| Sécurité | **E** | 8 | 7 | 2 | 17 |
| Green IT | **D** | 0 | 6 | 10 | 16 |
| Qualité du code | **E** | 1 | 8 | 6 | 15 |
| Vie privée / RGPD | **D** | 1 | 3 | 3 | 7 |
| Maintenabilité / DevOps | — | · | · | · | non audité |
| Bonnes pratiques web / SEO | — | · | · | · | non audité |
| **Total** | **E** | **10** | **36** | **24** | **70** |

## Quick wins

Corrections de moins d'une heure (effort S) sur des constats critiques ou majeurs.

| | Où | Problème | Correction |
|---|---|---|---|
| 🔴 | `routes/compte.js:8` | Mots de passe hachés en SHA1 sans sel : cassables en quelques secondes (tables arc-en-ciel, GPU) | Utiliser bcrypt (`await bcrypt.hash(mdp, 12)` / `bcrypt.compare`) ou argon2id ; migrer les hash existants à la prochaine connexion |
| 🔴 | `routes/compte.js:29` | Tout membre connecté peut modifier le prénom et le téléphone de n'importe quel autre membre : il lui suffit de changer l'id dans l'URL, car req.params.id n'est jamais comparé à req.session.membre.id. | Utiliser req.session.membre.id dans la clause WHERE à la place de req.params.id, ou renvoyer 403 si Number(req.params.id) !== req.session.membre.id. |
| 🔴 | `routes/trajets.js:18` | Requête SQL construite par concaténation de `ville` (donnée de la requête HTTP) : injection SQL possible | Utiliser une requête paramétrée : placeholder `?` dans le SQL et la valeur dans le tableau de paramètres (pour LIKE : `LIKE ?` avec `'%' + valeur + '%'` en paramètre) |
| 🔴 | `routes/trajets.js:23` | eval() exécute du code fourni par l'utilisateur : exécution de code arbitraire sur le serveur | Supprimer eval : remplacer par JSON.parse, une table de fonctions autorisées ou des filtres explicites (ex. comparer des champs connus) |
| 🔴 | `server.js:12` | express.static sert la racine du projet : .env, base SQLite, code serveur et package.json sont téléchargeables | Servir uniquement le dossier public : `app.use(express.static(path.join(__dirname, 'public')))` |
| 🔴 | `server.js:14` | Valeur de repli en dur pour SESSION_SECRET : si la variable manque, le secret publié dans le code est utilisé (jetons/sessions forgeables, accès aux services) | Lire la valeur depuis une variable d'environnement sans valeur par défaut (arrêter l'application si elle manque), puis révoquer et régénérer le secret exposé |
| 🔴 | `views/trajet.ejs:22` | `<%- c.texte %>` affiche la valeur sans échappement HTML : XSS stockée/réfléchie si elle vient d'un utilisateur | Remplacer par `<%= c.texte %>` (échappé) ; si du HTML est voulu, le nettoyer avant avec DOMPurify/sanitize-html |
| 🔴 | `routes/trajets.js:17` | La route publique `GET /` (sans contrôle de connexion) lit email, telephone des personnes : ces coordonnées sont servies à n'importe quel visiteur ou robot (aspiration, démarchage) alors que la page n'en a pas besoin | Ne sélectionner que les colonnes nécessaires à l'affichage public (ex. prénom) ; réserver les coordonnées aux utilisateurs connectés et concernés (middleware d'authentification), ou passer par une messagerie interne |
| 🔴 | `public/js/carte.js:18` | Le front appelle `POST /api/reserver/…` mais aucune route Express ne correspond : la fonctionnalité ne marche pas (404) et le code est mort | Déclarer la route côté serveur (ex. `router.post('/api/reserver/:id', ...)`) ou supprimer l'appel et le bouton qui le déclenche |
| 🟠 | `routes/compte.js:11` | Un attaquant peut tenter des mots de passe sans limite sur n'importe quel email, car la route de connexion n'a aucune limitation du nombre d'essais. | Ajouter un limiteur sur cette route, par exemple express-rate-limit (5 essais par 15 min par IP et par email), ou un verrouillage temporaire du compte après plusieurs échecs. |

## Accessibilité — note E

- 🟠 **majeure** `views/partials/entete.ejs:16` — Lien sans nom accessible (icône seule) : un lecteur d'écran annonce juste « lien »
  - Extrait : `<a href="/"><i class="fa-solid fa-car"></i></a>`
  - Correction : Ajouter un texte visible ou aria-label="…" sur le `<a>`, et aria-hidden="true" sur l'icône
  - <sub>effort S · analyse statique · RGAA 6.2, RGAA 11.9, WCAG 2.4.4, WCAG 4.1.2</sub>
- 🟠 **majeure** `views/partials/entete.ejs:17` — Lien sans nom accessible (icône seule) : un lecteur d'écran annonce juste « lien »
  - Extrait : `<a href="/compte"><i class="fa-solid fa-user"></i></a>`
  - Correction : Ajouter un texte visible ou aria-label="…" sur le `<a>`, et aria-hidden="true" sur l'icône
  - <sub>effort S · analyse statique · RGAA 6.2, RGAA 11.9, WCAG 2.4.4, WCAG 4.1.2</sub>
- 🟠 **majeure** `public/css/style.css:45` — Contraste 2.38:1 pour « .details » (#a8a8a8 sur #ffffff, fond de la page supposé) : minimum 4.5:1
  - Extrait : `color: #a8a8a8;`
  - Correction : Assombrir le texte ou éclaircir le fond pour atteindre 4.5:1 (vérifier avec un outil de contraste)
  - <sub>effort M · analyse statique · RGAA 3.2, WCAG 1.4.3</sub>
- 🟠 **majeure** `public/css/style.css:69` — Contraste 2.10:1 pour « .bouton » (#ffffff sur #8bc34a) : minimum 4.5:1
  - Extrait : `color: #fff;`
  - Correction : Assombrir le texte ou éclaircir le fond pour atteindre 4.5:1 (vérifier avec un outil de contraste)
  - <sub>effort M · analyse statique · RGAA 3.2, WCAG 1.4.3</sub>
- 🟠 **majeure** `public/css/style.css:76` — « button:focus, .bouton:focus, a:focus » supprime le contour de focus sans le remplacer : on ne voit plus où est le clavier
  - Extrait : `outline: 0;`
  - Correction : Supprimer outline:none, ou le remplacer par :focus-visible { outline: 2px solid … }
  - <sub>effort S · analyse statique · RGAA 10.7, WCAG 2.4.7</sub>
- 🟠 **majeure** `views/index.ejs:9` — Champ « ville » sans étiquette : le placeholder « Ville de départ » disparaît à la saisie et ne remplace pas un label
  - Extrait : `<input type="text" name="ville" value="<%= ville %>" placeholder="Ville de départ">`
  - Correction : Ajouter un id au champ et un `<label for="cet-id">`…`</label>` visible
  - <sub>effort S · analyse statique · RGAA 11.1, WCAG 1.3.1, WCAG 4.1.2</sub>
- 🟠 **majeure** `views/index.ejs:10` — Champ « filtre » sans étiquette : un lecteur d'écran l'annonce sans dire quoi saisir
  - Extrait : `<select name="filtre">`
  - Correction : Ajouter un id au champ et un `<label for="cet-id">`…`</label>` visible
  - <sub>effort S · analyse statique · RGAA 11.1, WCAG 1.3.1, WCAG 4.1.2</sub>
- 🟠 **majeure** `views/index.ejs:19` — Sur bureau comme sur mobile, l'erreur se voit seulement sous la forme d'une barre rouge vide sous le formulaire de recherche. Elle ne contient aucun texte, donc on ne la comprend que par sa couleur, et un utilisateur qui ne perçoit pas le rouge ne sait pas qu'il y a une erreur ni quoi corriger
  - Extrait : `<p class="message-erreur"></p>`
  - Correction : Écrire le message dans le paragraphe, par exemple `<p class="message-erreur" role="alert">`Erreur : `<%= erreur %>``</p>`, et ajouter si besoin une icône ou le préfixe « Erreur : » en plus de la bordure rouge
  - <sub>effort S · Claude · RGAA 3.2, RGAA 3.1, RGAA 10.11, WCAG 1.4.10, WCAG 2.5.8</sub>
- 🟠 **majeure** `views/index.ejs:25` — Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran
  - Extrait : `<img src="/public/img/avatars/<%= t.avatar %>" class="avatar">`
  - Correction : Ajouter alt="description utile", ou alt="" si l'image est purement décorative
  - <sub>effort S · analyse statique · RGAA 1.1, WCAG 1.1.1</sub>
- 🟠 **majeure** `views/partials/entete.ejs:2` — Langue de la page non déclarée : les lecteurs d'écran prononcent le texte avec la mauvaise voix
  - Extrait : `<html>`
  - Correction : Ajouter `<html lang="fr">`
  - <sub>effort S · analyse statique · RGAA 8.3, WCAG 3.1.1</sub>
- 🟠 **majeure** `views/trajet.ejs:10` — Sur les deux captures, rien ne s'affiche après « Places : ». Les pastilles vides ne donnent l'état des places (libre ou prise) que par la couleur, vert #4caf50 ou rouge #e53935. Une personne qui ne distingue pas ces couleurs ne sait donc pas combien de places restent libres
  - Extrait : `<span class="<%= i < trajet.places ? 'place libre' : 'place prise' %>"></span>`
  - Correction : Ajouter un texte dans chaque pastille, par exemple `<span class="place libre">`Libre`</span>`, ou un libellé visible comme « 2 places libres sur 4 », et ne pas compter sur la couleur seule
  - <sub>effort S · Claude · confiance 90% · RGAA 3.2, RGAA 3.1, RGAA 10.11, WCAG 1.4.10, WCAG 2.5.8</sub>
- 🟠 **majeure** `views/trajet.ejs:16` — `<iframe>` sans title : le cadre est annoncé sans dire ce qu'il contient
  - Extrait : `<iframe src="https://www.openstreetmap.org/export/embed.html?bbox=-1.66,48.10,-1.62,48.13" width="100%" height="300"></iframe>`
  - Correction : Ajouter title="…" décrivant le contenu du cadre
  - <sub>effort S · analyse statique · RGAA 2.1, WCAG 4.1.2</sub>
- 🟡 **mineure** `views/index.ejs:27` — Titre `<h3>` « `<%= t.depart %>` → `<%= t.arrivee %>` » après un `<h1>` : le niveau h2 est sauté, la navigation par titres devient incohérente
  - Extrait : `<h3><%= t.depart %> → <%= t.arrivee %></h3>`
  - Correction : Remplacer par `<h2>` (et ajuster le style en CSS si besoin)
  - <sub>effort M · analyse statique · RGAA 9.1, WCAG 1.3.1</sub>
- 🟡 **mineure** `views/index.ejs:29` — Lien « Voir » : hors contexte (liste des liens), on ne sait pas où il mène
  - Extrait : `<a href="/trajet/<%= t.id %>">Voir</a>`
  - Correction : Rédiger un intitulé explicite, ex. « Lire l'article sur … »
  - <sub>effort S · analyse statique · RGAA 6.1, WCAG 2.4.4</sub>
- 🟡 **mineure** `views/trajet.ejs:16` — Sur mobile comme sur bureau, une barre de défilement horizontale apparaît. La carte est un peu plus large que l'écran : la bordure s'ajoute aux 100 %. Sur bureau, le texte d'attribution (« …et de l ») et les boutons de zoom sont coupés à droite, si bien qu'on doit faire défiler la page horizontalement
  - Extrait : `<iframe src="https://www.openstreetmap.org/export/embed.html?bbox=-1.66,48.10,-1.62,48.13" width="100%" height="300"></iframe>`
  - Correction : Supprimer l'attribut width et ajouter en CSS iframe { display:block; width:100%; max-width:100%; box-sizing:border-box; border:1px solid #888; }
  - <sub>effort S · Claude · RGAA 3.2, RGAA 3.1, RGAA 10.11, WCAG 1.4.10, WCAG 2.5.8</sub>

## Sécurité — note E

- 🔴 **critique** `.env` — Fichier .env versionné : ses secrets (SESSION_SECRET, GEOCODAGE_CLE) sont lisibles par toute personne ayant accès au dépôt et à son historique
  - Correction : Retirer le fichier (git rm --cached), ajouter `.env` au .gitignore, fournir un .env.example sans valeurs et révoquer/régénérer chaque secret exposé
  - <sub>effort M · analyse statique · CWE-540, OWASP A05</sub>
- 🔴 **critique** `routes/compte.js:8` — Mots de passe hachés en SHA1 sans sel : cassables en quelques secondes (tables arc-en-ciel, GPU)
  - Extrait : `return crypto.createHash("sha1").update(mdp).digest("hex");`
  - Correction : Utiliser bcrypt (`await bcrypt.hash(mdp, 12)` / `bcrypt.compare`) ou argon2id ; migrer les hash existants à la prochaine connexion
  - <sub>effort S · analyse statique · CWE-916, CWE-328, OWASP A02</sub>
- 🔴 **critique** `routes/compte.js:29` — Tout membre connecté peut modifier le prénom et le téléphone de n'importe quel autre membre : il lui suffit de changer l'id dans l'URL, car req.params.id n'est jamais comparé à req.session.membre.id.
  - Extrait : `db.run("UPDATE membres SET prenom = ?, telephone = ? WHERE id = ?",`
  - Correction : Utiliser req.session.membre.id dans la clause WHERE à la place de req.params.id, ou renvoyer 403 si Number(req.params.id) !== req.session.membre.id.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>
- 🔴 **critique** `routes/trajets.js:18` — Requête SQL construite par concaténation de `ville` (donnée de la requête HTTP) : injection SQL possible
  - Extrait : `"WHERE t.depart LIKE '%" + ville + "%' ORDER BY t.date";`
  - Correction : Utiliser une requête paramétrée : placeholder `?` dans le SQL et la valeur dans le tableau de paramètres (pour LIKE : `LIKE ?` avec `'%' + valeur + '%'` en paramètre)
  - <sub>effort S · analyse statique · CWE-89, OWASP A03</sub>
- 🔴 **critique** `routes/trajets.js:23` — eval() exécute du code fourni par l'utilisateur : exécution de code arbitraire sur le serveur
  - Extrait : `liste = lignes.filter(function (trajet) { return eval(req.query.filtre); });`
  - Correction : Supprimer eval : remplacer par JSON.parse, une table de fonctions autorisées ou des filtres explicites (ex. comparer des champs connus)
  - <sub>effort S · analyse statique · CWE-95, OWASP A03</sub>
- 🔴 **critique** `server.js:12` — express.static sert la racine du projet : .env, base SQLite, code serveur et package.json sont téléchargeables
  - Extrait : `app.use(express.static(__dirname));`
  - Correction : Servir uniquement le dossier public : `app.use(express.static(path.join(__dirname, 'public')))`
  - <sub>effort S · analyse statique · CWE-538, OWASP A05</sub>
- 🔴 **critique** `server.js:14` — Valeur de repli en dur pour SESSION_SECRET : si la variable manque, le secret publié dans le code est utilisé (jetons/sessions forgeables, accès aux services)
  - Extrait : `secret: process.env.SESSION_SECRET || "covoit-beaulieu-2024",`
  - Correction : Lire la valeur depuis une variable d'environnement sans valeur par défaut (arrêter l'application si elle manque), puis révoquer et régénérer le secret exposé
  - <sub>effort S · analyse statique · CWE-798, OWASP A07</sub>
- 🔴 **critique** `views/trajet.ejs:22` — `<%- c.texte %>` affiche la valeur sans échappement HTML : XSS stockée/réfléchie si elle vient d'un utilisateur
  - Extrait : `<p><%- c.texte %></p>`
  - Correction : Remplacer par `<%= c.texte %>` (échappé) ; si du HTML est voulu, le nettoyer avant avec DOMPurify/sanitize-html
  - <sub>effort S · analyse statique · CWE-79, OWASP A03</sub>
- 🟠 **majeure** `routes/compte.js:11` — Un attaquant peut tenter des mots de passe sans limite sur n'importe quel email, car la route de connexion n'a aucune limitation du nombre d'essais.
  - Extrait : `router.post("/connexion", function (req, res, next) {`
  - Correction : Ajouter un limiteur sur cette route, par exemple express-rate-limit (5 essais par 15 min par IP et par email), ou un verrouillage temporaire du compte après plusieurs échecs.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>
- 🟠 **majeure** `routes/compte.js:21` — N'importe qui peut déclencher des demandes de réinitialisation sans limite : il peut inonder les boîtes mail et régénérer les jetons en boucle, car aucune limitation n'existe sur cette route.
  - Extrait : `router.post("/mot-de-passe-oublie", function (req, res) {`
  - Correction : Appliquer un rate-limit (par IP et par email) sur /mot-de-passe-oublie, par exemple avec express-rate-limit.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>
- 🟠 **majeure** `routes/compte.js:22` — Jeton de sécurité généré avec Math.random() : valeur prédictible, un attaquant peut deviner le jeton (réinitialisation de mot de passe…)
  - Extrait : `const jeton = Math.random().toString(36).slice(2, 10);`
  - Correction : Utiliser `crypto.randomBytes(32).toString('hex')` ou `crypto.randomUUID()`, et stocker le jeton haché avec une expiration
  - <sub>effort S · analyse statique · CWE-338, OWASP A02</sub>
- 🟠 **majeure** `routes/compte.js:27` — L'authentification repose sur un cookie de session et aucune protection CSRF n'existe : un site tiers peut faire soumettre ce formulaire POST par le navigateur d'une victime connectée et modifier un profil.
  - Extrait : `router.post("/:id/profil", function (req, res, next) {`
  - Correction : Ajouter un middleware CSRF (jeton synchronisé, par exemple csrf-sync ou csurf) sur les routes POST, avec le jeton inséré dans chaque formulaire et vérifié côté serveur.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>
- 🟠 **majeure** `routes/trajets.js:44` — N'importe quel visiteur anonyme peut publier des commentaires, et sous le nom d'auteur de son choix (req.body.auteur), car la route ne vérifie aucune session.
  - Extrait : `router.post("/trajet/:id/commentaire", function (req, res) {`
  - Correction : Exiger req.session.membre (sinon 401 ou redirection) et utiliser req.session.membre.id ou req.session.membre.prenom comme auteur au lieu de req.body.auteur.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>
- 🟠 **majeure** `server.js:8` — Application Express sans helmet : en-têtes de sécurité absents (CSP, X-Frame-Options, HSTS, nosniff) et X-Powered-By exposé
  - Extrait : `const app = express();`
  - Correction : npm i helmet, puis `app.use(helmet())` juste après la création de l'application
  - <sub>effort S · analyse statique · OWASP A05, CWE-693</sub>
- 🟠 **majeure** `server.js:17` — Cookie sans HttpOnly : un script injecté (XSS) peut lire et voler le cookie de session
  - Extrait : `cookie: { secure: false, httpOnly: false },`
  - Correction : Mettre `httpOnly: true` (valeur par défaut d'express-session : supprimer la ligne)
  - <sub>effort S · analyse statique · CWE-1004, CWE-614, OWASP A05</sub>
- 🟡 **mineure** `routes/compte.js:16` — La session stocke toute la ligne membres (SELECT *), y compris mot_de_passe (le hash) et jeton_reinit. Ces secrets sont donc dans le store de session et exposés via res.locals.membre aux vues.
  - Extrait : `req.session.membre = membre;`
  - Correction : Ne stocker que les champs utiles : req.session.membre = { id: membre.id, prenom: membre.prenom, email: membre.email }.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>
- 🟡 **mineure** `routes/compte.js:23` — Le jeton de réinitialisation est stocké en clair et sans date d'expiration : quiconque lit la base peut réinitialiser le mot de passe d'un compte, et le jeton reste valable indéfiniment.
  - Extrait : `db.run("UPDATE membres SET jeton_reinit = ? WHERE email = ?", [jeton, req.body.email]);`
  - Correction : Stocker un hash SHA-256 du jeton dans jeton_reinit, ajouter une colonne jeton_expire (maintenant + 30 min) et la vérifier puis vider le jeton lors de son utilisation.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>

## Green IT — note D

- 🟠 **majeure** `public/img/avatars/membre-1.png` — Image de 1 079 Ko (seuil 500 Ko) : chaque visite la retélécharge
  - Correction : Redimensionner à la taille d'affichage, convertir en WebP/AVIF, compresser (viser < 200 Ko), servir un srcset
  - <sub>effort M · analyse statique · RGESN</sub>
- 🟠 **majeure** `public/img/avatars/membre-2.png` — Image de 1 249 Ko (seuil 500 Ko) : chaque visite la retélécharge
  - Correction : Redimensionner à la taille d'affichage, convertir en WebP/AVIF, compresser (viser < 200 Ko), servir un srcset
  - <sub>effort M · analyse statique · RGESN</sub>
- 🟠 **majeure** `public/img/avatars/membre-3.png` — Image de 840 Ko (seuil 500 Ko) : chaque visite la retélécharge
  - Correction : Redimensionner à la taille d'affichage, convertir en WebP/AVIF, compresser (viser < 200 Ko), servir un srcset
  - <sub>effort M · analyse statique · RGESN</sub>
- 🟠 **majeure** `public/img/campus.png` — Image de 3 329 Ko (seuil 500 Ko) : chaque visite la retélécharge
  - Correction : Redimensionner à la taille d'affichage, convertir en WebP/AVIF, compresser (viser < 200 Ko), servir un srcset
  - <sub>effort M · analyse statique · RGESN</sub>
- 🟠 **majeure** `routes/trajets.js:23` — Toutes les lignes sont chargées depuis la base puis filtrées en JavaScript, alors que le filtre pourrait être appliqué en SQL pour ne transférer que les lignes utiles
  - Extrait : `liste = lignes.filter(function (trajet) { return eval(req.query.filtre); });`
  - Correction : Traduire les critères de filtre autorisés en conditions WHERE paramétrées dans la requête SQL plutôt que de filtrer le tableau en mémoire
  - <sub>effort S · Claude · RGESN</sub>
- 🟠 **majeure** `routes/trajets.js:26` — Pour chaque trajet de la liste, la boucle fait un appel HTTP de géocodage l'un après l'autre (N+1). La même adresse de départ peut donc être géocodée plusieurs fois, à chaque chargement de la page
  - Extrait : `trajet.position = await coordonnees(trajet.depart);`
  - Correction : Stocker les coordonnées en base au moment où le trajet est créé, ou au minimum géocoder une seule fois chaque adresse distincte (Map de cache + Promise.all) avant de les associer aux trajets
  - <sub>effort S · Claude · RGESN</sub>
- 🟡 **mineure** `package.json:15` — Moment.js (≈ 70 Ko, ≈ 290 Ko avec les locales) chargé pour 1 usage(s) trouvé(s) dans le code
  - Extrait : `"moment": "2.29.3",`
  - Correction : Retirer Moment.js et le remplacer par du JavaScript/CSS natif (Intl.DateTimeFormat pour les dates)
  - <sub>effort S · analyse statique · RGESN</sub>
- 🟡 **mineure** `public/js/carte.js:18` — Après chaque réservation, location.reload() recharge toute la page : le HTML et les ressources, la carte Leaflet et ses tuiles sont redemandés au serveur, alors qu'il suffirait de mettre à jour l'état des places
  - Extrait : `fetch("/api/reserver/" + id, { method: "POST" }).then(function () { location.reload(); });`
  - Correction : Faire renvoyer par /api/reserver/:id le nouveau nombre de places (JSON), puis mettre à jour uniquement les éléments .place dans le .then, au lieu d'appeler location.reload()
  - <sub>effort S · Claude · RGESN</sub>
- 🟡 **mineure** `routes/trajets.js:17` — La requête renvoie toutes les colonnes de trajets (t.*) pour toutes les lignes correspondantes, sans LIMIT ni pagination. Le coût de la page et de la boucle de géocodage augmente donc avec la taille de la table
  - Extrait : `const sql = "SELECT t.*, m.prenom, m.telephone, m.email, m.avatar FROM trajets t JOIN membres m ON m.id = t.conducteur_id " +`
  - Correction : Ne sélectionner que les colonnes affichées et ajouter une pagination : ajouter « LIMIT ? OFFSET ? » à la fin de la requête, en paramètres liés
  - <sub>effort S · Claude · RGESN</sub>
- 🟡 **mineure** `routes/trajets.js:38` — Tous les commentaires d'un trajet sont chargés avec toutes leurs colonnes (SELECT *), sans LIMIT ni pagination
  - Extrait : `db.all("SELECT * FROM commentaires WHERE trajet_id = ?", [trajet.id], function (err2, commentaires) {`
  - Correction : Sélectionner seulement les colonnes affichées (auteur, texte, date), puis ajouter un ORDER BY et un LIMIT/OFFSET
  - <sub>effort S · Claude · confiance 95% · RGESN</sub>
- 🟡 **mineure** `views/index.ejs:25` — Image téléchargée dès l'ouverture de la page, même hors écran
  - Extrait : `<img src="/public/img/avatars/<%= t.avatar %>" class="avatar">`
  - Correction : Ajouter loading="lazy" (et width/height pour éviter les sauts de mise en page)
  - <sub>effort S · analyse statique · RGESN</sub>
- 🟡 **mineure** `views/partials/entete.ejs:7` — Version non minifiée de « leaflet.css » chargée depuis un CDN (2 à 3 fois plus lourde)
  - Extrait : `<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">`
  - Correction : Utiliser leaflet.min.css (ou retirer la dépendance)
  - <sub>effort M · analyse statique · RGESN</sub>
- 🟡 **mineure** `views/partials/entete.ejs:8` — Font Awesome (≈ 100 Ko CSS + 300 Ko de polices) chargé pour 4 usage(s) trouvé(s) dans le code
  - Extrait : `<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.css">`
  - Correction : Retirer Font Awesome et le remplacer par du JavaScript/CSS natif (SVG inline pour les quelques icônes)
  - <sub>effort S · analyse statique · RGESN</sub>
- 🟡 **mineure** `views/partials/entete.ejs:8` — Version non minifiée de « all.css » chargée depuis un CDN (2 à 3 fois plus lourde)
  - Extrait : `<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.css">`
  - Correction : Utiliser all.min.css (ou retirer la dépendance)
  - <sub>effort M · analyse statique · RGESN</sub>
- 🟡 **mineure** `views/partials/entete.ejs:10` — Script tiers « leaflet.js » bloquant dans le `<head>` : l'affichage attend son téléchargement
  - Extrait : `<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>`
  - Correction : Ajouter defer (ou le charger en fin de `<body>`), et l'héberger soi-même s'il est tiers
  - <sub>effort S · analyse statique · RGESN</sub>
- 🟡 **mineure** `views/trajet.ejs:16` — Iframe téléchargée dès l'ouverture de la page, même hors écran
  - Extrait : `<iframe src="https://www.openstreetmap.org/export/embed.html?bbox=-1.66,48.10,-1.62,48.13" width="100%" height="300"></iframe>`
  - Correction : Ajouter loading="lazy" (et width/height pour éviter les sauts de mise en page)
  - <sub>effort S · analyse statique · RGESN</sub>

## Qualité du code — note E

- 🔴 **critique** `public/js/carte.js:18` — Le front appelle `POST /api/reserver/…` mais aucune route Express ne correspond : la fonctionnalité ne marche pas (404) et le code est mort
  - Extrait : `fetch("/api/reserver/" + id, { method: "POST" }).then(function () { location.reload(); });`
  - Correction : Déclarer la route côté serveur (ex. `router.post('/api/reserver/:id', ...)`) ou supprimer l'appel et le bouton qui le déclenche
  - <sub>effort S · analyse statique</sub>
- 🟠 **majeure** `package.json:6` — Aucun test automatisé (ni fichier de test, ni script `npm test`) : chaque modification peut casser une fonctionnalité sans que personne ne le voie
  - Extrait : `"scripts": {`
  - Correction : Ajouter des tests (ex. `tests/app.test.js` avec `node:test` et `supertest`) et le script `"test": "node --test tests/"`
  - <sub>effort L · analyse statique</sub>
- 🟠 **majeure** `routes/compte.js:23` — Requête SQL lancée sans callback : en cas d'échec l'erreur est perdue et la route répond comme si l'opération avait réussi
  - Extrait : `db.run("UPDATE membres SET jeton_reinit = ? WHERE email = ?", [jeton, req.body.email]);`
  - Correction : Passer un callback `function (err) { if (err) return next(err); res.send(...); }` et ne répondre qu'une fois l'écriture terminée
  - <sub>effort S · analyse statique · CWE-252, CWE-391</sub>
- 🟠 **majeure** `routes/trajets.js:19` — Callback async avec `await` sans try/catch : Express 4 ne capture pas les promesses rejetées, la requête reste bloquée et Node arrête le processus sur rejet non géré
  - Extrait : `db.all(sql, async function (err, lignes) {`
  - Correction : Entourer le corps de `try { ... } catch (err) { next(err); }` (ou passer à Express 5)
  - <sub>effort S · analyse statique · CWE-248, CWE-755</sub>
- 🟠 **majeure** `routes/trajets.js:26` — `await` dans une boucle : les appels (réseau, base) partent un par un, le temps de réponse croît avec le nombre d'éléments (N+1)
  - Extrait : `trajet.position = await coordonnees(trajet.depart);`
  - Correction : Lancer les appels en parallèle : `await Promise.all(liste.map(async (x) => { ... }))`, ou mettre le résultat en cache / le stocker en base
  - <sub>effort S · analyse statique</sub>
- 🟠 **majeure** `routes/trajets.js:38` — Le paramètre d'erreur `err2` du callback n'est jamais testé : un échec (base, réseau, fichier) passe inaperçu et le code continue avec des données absentes
  - Extrait : `db.all("SELECT * FROM commentaires WHERE trajet_id = ?", [trajet.id], function (err2, commentaires) {`
  - Correction : Commencer le callback par `if (err2) return next(err2);` (ou journaliser et répondre 500)
  - <sub>effort S · analyse statique · CWE-252, CWE-391</sub>
- 🟠 **majeure** `routes/trajets.js:46` — Callback de requête SQL sans paramètre d'erreur : un échec de l'écriture est ignoré et l'utilisateur reçoit une réponse de succès
  - Extrait : `[req.params.id, req.body.auteur, req.body.texte], function () {`
  - Correction : Déclarer `function (err) { if (err) return next(err); ... }` et passer `next` au gestionnaire de route
  - <sub>effort S · analyse statique · CWE-252, CWE-391</sub>
- 🟠 **majeure** `routes/trajets.js:52` — Le paramètre d'erreur `err` du callback n'est jamais testé : un échec (base, réseau, fichier) passe inaperçu et le code continue avec des données absentes
  - Extrait : `db.get("SELECT places FROM trajets WHERE id = ?", [req.params.id], function (err, ligne) {`
  - Correction : Commencer le callback par `if (err) return next(err);` (ou journaliser et répondre 500)
  - <sub>effort S · analyse statique · CWE-252, CWE-391</sub>
- 🟠 **majeure** `server.js:8` — Les routes appellent `next(err)` mais aucun middleware d'erreur n'est déclaré : Express renvoie sa page par défaut avec la pile d'appels (hors NODE_ENV=production) et rien n'est journalisé
  - Extrait : `const app = express();`
  - Correction : Ajouter après les routes `app.use(function (err, req, res, next) { console.error(err); res.status(500).render('erreur'); });`
  - <sub>effort S · analyse statique · CWE-209, CWE-755</sub>
- 🟡 **mineure** `public/js/carte.js:8` — Chaîne `.then()` sans `.catch()` : une erreur réseau ou un JSON invalide devient un rejet non géré et l'utilisateur ne reçoit aucun retour
  - Extrait : `fetch("/api/places/" + zonePlaces.dataset.trajet)`
  - Correction : Ajouter `.catch(function (err) { /* message à l'utilisateur */ })` en fin de chaîne et vérifier `r.ok` avant `r.json()`
  - <sub>effort S · analyse statique · CWE-755</sub>
- 🟡 **mineure** `public/js/carte.js:18` — Chaîne `.then()` sans `.catch()` : une erreur réseau ou un JSON invalide devient un rejet non géré et l'utilisateur ne reçoit aucun retour
  - Extrait : `fetch("/api/reserver/" + id, { method: "POST" }).then(function () { location.reload(); });`
  - Correction : Ajouter `.catch(function (err) { /* message à l'utilisateur */ })` en fin de chaîne et vérifier `r.ok` avant `r.json()`
  - <sub>effort S · analyse statique · CWE-755</sub>
- 🟡 **mineure** `package.json:2` — Version de Node non déclarée : l'application peut être lancée sur une version incompatible ou plus maintenue
  - Extrait : `"name": "covoit-campus",`
  - Correction : Ajouter `"engines": { "node": ">=20" }` (et un fichier `.nvmrc`)
  - <sub>effort S · analyse statique</sub>
- 🟡 **mineure** `package.json:6` — Aucun linter ni formateur configuré : style incohérent et erreurs simples (variables inutilisées, `==`, promesses oubliées) non détectées
  - Extrait : `"scripts": {`
  - Correction : `npm i -D eslint` puis `npx eslint --init`, et ajouter le script `"lint": "eslint ."`
  - <sub>effort S · analyse statique</sub>
- 🟡 **mineure** `package.json:15` — La bibliothèque `moment` est en mode maintenance depuis 2020 (lourde, objets mutables) : plus d'évolutions ni de correctifs à attendre
  - Extrait : `"moment": "2.29.3",`
  - Correction : Remplacer par `Intl.DateTimeFormat` natif, `date-fns` ou `dayjs`
  - <sub>effort M · analyse statique</sub>
- 🟡 **mineure** `public/js/carte.js:2` — 3 déclaration(s) `var` dans ce fichier : portée de fonction et remontée (hoisting) source de bugs, variables globales implicites
  - Extrait : `var carte = L.map("carte-fond").setView([48.1173, -1.6383], 15);`
  - Correction : Remplacer `var` par `const` (ou `let` si la variable est réaffectée) dans tout le fichier
  - <sub>effort S · analyse statique</sub>

## Vie privée / RGPD — note D

- 🔴 **critique** `routes/trajets.js:17` — La route publique `GET /` (sans contrôle de connexion) lit email, telephone des personnes : ces coordonnées sont servies à n'importe quel visiteur ou robot (aspiration, démarchage) alors que la page n'en a pas besoin
  - Extrait : `const sql = "SELECT t.*, m.prenom, m.telephone, m.email, m.avatar FROM trajets t JOIN membres m ON m.id = t.conducteur_id " +`
  - Correction : Ne sélectionner que les colonnes nécessaires à l'affichage public (ex. prénom) ; réserver les coordonnées aux utilisateurs connectés et concernés (middleware d'authentification), ou passer par une messagerie interne
  - <sub>effort S · analyse statique · RGPD art. 5.1.c, RGPD art. 25, RGPD art. 32</sub>
- 🟠 **majeure** `db.js:6` — La table `membres` stocke des personnes (e-mail…) mais aucun code ne permet de supprimer un compte ni de purger les données, et aucune durée de conservation n'est documentée : droit à l'effacement et limitation de la conservation non respectés
  - Extrait : ``db.run(`CREATE TABLE IF NOT EXISTS membres (id INTEGER PRIMARY KEY, prenom TEXT, email TEXT UNIQUE,``
  - Correction : Ajouter une route authentifiée de suppression de compte (`DELETE FROM membres WHERE id = ?` et les données liées, ou anonymisation) et une purge planifiée des comptes inactifs ; documenter la durée de conservation dans la politique de confidentialité
  - <sub>effort S · analyse statique · RGPD art. 17, RGPD art. 5.1.e</sub>
- 🟠 **majeure** `routes/trajets.js:9` — Une donnée personnelle (`adresse`) est envoyée à un service externe : sous-traitance non encadrée (contrat art. 28, transfert hors UE possible), à mentionner dans la politique de confidentialité
  - Extrait : `const { data } = await axios.get(process.env.GEOCODAGE_URL, {`
  - Correction : Vérifier que le prestataire est sous contrat de sous-traitance et hébergé dans l'UE (ou couvert par une décision d'adéquation), n'envoyer que le minimum (ex. ville plutôt qu'adresse complète), mettre les résultats en cache et citer ce destinataire dans la politique de confidentialité
  - <sub>effort S · analyse statique · RGPD art. 28, RGPD art. 44, RGPD art. 5.1.c</sub>
- 🟠 **majeure** `views/index.ejs:38` — Le site collecte des données personnelles (e-mail, téléphone, identité…) mais ne contient ni politique de confidentialité ni mentions légales : les personnes ne sont pas informées de la finalité, de la durée de conservation ni de leurs droits
  - Extrait : `<input type="email" id="email" name="email" autocomplete="email">`
  - Correction : Ajouter une page « Données personnelles » liée depuis chaque formulaire et le pied de page : responsable du traitement, finalité, base légale, destinataires, durée de conservation, droits (accès, rectification, effacement) et contact ; ajouter une phrase d'information sous le formulaire
  - <sub>effort S · analyse statique · RGPD art. 12, RGPD art. 13, LCEN art. 6</sub>
- 🟡 **mineure** `server.js:16` — `saveUninitialized: true` dépose un cookie de session à tout visiteur, même anonyme et avant toute action : traceur non nécessaire déposé sans consentement
  - Extrait : `saveUninitialized: true,`
  - Correction : Passer `saveUninitialized: false` : le cookie n'est créé qu'à la connexion (recommandé par la documentation d'express-session pour respecter les lois sur les cookies)
  - <sub>effort S · analyse statique · confiance 90% · Loi Informatique et Libertés art. 82, ePrivacy art. 5.3</sub>
- 🟡 **mineure** `views/partials/entete.ejs:7` — Bibliothèque sur un CDN public chargée depuis `unpkg.com` : l'adresse IP de chaque visiteur est transmise à ce tiers, souvent hors UE, sans information ni consentement
  - Extrait : `<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">`
  - Correction : Héberger la ressource sur le serveur du site (`npm install` puis servir depuis /public, ou google-webfonts-helper pour les polices) ; pour une vidéo ou une carte, afficher une vignette et ne charger l'iframe qu'après un clic (consentement)
  - <sub>effort S · analyse statique · confiance 85% · RGPD art. 6, RGPD art. 44, Loi Informatique et Libertés art. 82</sub>
- 🟡 **mineure** `views/partials/entete.ejs:8` — Bibliothèque sur un CDN public chargée depuis `cdnjs.cloudflare.com` : l'adresse IP de chaque visiteur est transmise à ce tiers, souvent hors UE, sans information ni consentement
  - Extrait : `<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.css">`
  - Correction : Héberger la ressource sur le serveur du site (`npm install` puis servir depuis /public, ou google-webfonts-helper pour les polices) ; pour une vidéo ou une carte, afficher une vignette et ne charger l'iframe qu'après un clic (consentement)
  - <sub>effort S · analyse statique · confiance 85% · RGPD art. 6, RGPD art. 44, Loi Informatique et Libertés art. 82</sub>

## Méthode et coût de l'audit

- Run `20261204-162104-audit-finale-union`, mode `hybride`, union de 2 runs, 97 checks exécutés, 197 s.
- Planificateur (claude) : 1 tâche(s) LLM sur 4 fichier(s).
- Sources des constats retenus : analyse statique 55, Claude 15.
- Vérification : chaque extrait cité est recherché à sa ligne (± 3) ; 0 constat rejeté(s) faute de preuve, 1 doublon fusionné(s), 31 revu(s) par `opus` dont 1 écarté(s) comme faux positif(s).

| Modèle | Exécution | Rôle | Appels | Tokens entrée | Tokens sortie | Temps | Coût |
|---|---|---|:-:|--:|--:|--:|--:|
| `opus` | cloud (Claude) | checks, planification, vérification | 75 | 944 055 | 47 657 | 529 s | 2.500 $ |

- coût API ≈ 2.50 $ · empreinte estimée ≈ 297.51 g CO₂e (hypothèses dans `report/scoring.py`).
- Score : Pénalité = 10 × critiques + 3 × majeures + mineures. A = 0, B ≤ 4, C ≤ 12, D ≤ 30, E au-delà ; une seule critique plafonne la note à D.
- Note globale : moyenne des notes des axes audités, arrondie vers la moins bonne.
- Effort : S = moins d'une heure, M = une demi-journée, L = chantier de plusieurs jours.
