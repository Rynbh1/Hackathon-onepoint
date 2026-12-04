# Rapport d'audit — audit-05-piscine

<sub>04/12/2026 16:26 · run `20261204-162636-audit-05-piscine-union` · mode `cloud` · 7 constats · note B · modèles `opus`</sub>

## Résumé

**Note globale : B.** 7 constats vérifiés : 0 critique, 5 majeurs, 2 mineurs.

| Axe | Note | 🔴 critique | 🟠 majeure | 🟡 mineure | Total |
|---|:-:|:-:|:-:|:-:|:-:|
| Accessibilité | **C** | 0 | 2 | 1 | 3 |
| Sécurité | **C** | 0 | 3 | 0 | 3 |
| Green IT | **B** | 0 | 0 | 1 | 1 |
| Qualité du code | **A** | 0 | 0 | 0 | 0 |
| Vie privée / RGPD | **A** | 0 | 0 | 0 | 0 |
| Maintenabilité / DevOps | — | · | · | · | non audité |
| Bonnes pratiques web / SEO | — | · | · | · | non audité |
| **Total** | **B** | **0** | **5** | **2** | **7** |

## Quick wins

Corrections de moins d'une heure (effort S) sur des constats critiques ou majeurs.

| | Où | Problème | Correction |
|---|---|---|---|
| 🟠 | `scripts/initialiser.js:7` | La table reservations n'a pas de contrainte d'unicité sur (creneau_id, nageur_id). La base accepte donc les doubles réservations d'un même nageur sur un même créneau. | Ajouter UNIQUE (creneau_id, nageur_id) à la définition de la table, ou créer un index : CREATE UNIQUE INDEX reservations_unique ON reservations(creneau_id, nageur_id). |
| 🟠 | `src/routes/auth.js:20` | Le JWT de connexion reste valable 30 jours. Le middleware authentifier ne vérifie aucune liste de révocation ni aucune version de jeton : un jeton volé reste donc utilisable un mois, même après une déconnexion ou un changement de mot de passe. | Réduire la durée à 15 min ou 1 h avec expiresIn, et ajouter un mécanisme de révocation : une colonne version_jeton dans nageurs, incluse dans le payload et comparée dans authentifier, ou une table de jetons révoqués. |
| 🟠 | `src/routes/creneaux.js:30` | Un nageur connecté peut appeler POST /:id/reservation plusieurs fois sur le même créneau. Il n'existe aucun contrôle d'unicité, ni dans le code ni dans le schéma (reservations n'a pas de UNIQUE(creneau_id, nageur_id)). Un seul compte peut donc réserver plusieurs fois et vider toutes les places d'un créneau. | Ajouter UNIQUE(creneau_id, nageur_id) à la table reservations. Dans la transaction, vérifier d'abord avec SELECT 1 FROM reservations WHERE creneau_id = ? AND nageur_id = ? et renvoyer une 409 si une réservation existe, avant de décrémenter places_restantes. |
| 🟠 | `public/index.html:68` | Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran | Ajouter alt="description utile", ou alt="" si l'image est purement décorative |
| 🟠 | `public/index.html:68` | Sur mobile (390 px), le plan d'accès garde sa largeur fixe de 480 px et dépasse de l'écran : le bloc « Piscine » est coupé à droite et une barre de défilement horizontal apparaît, donc l'utilisateur doit faire défiler la page sur les côtés pour voir tout le plan | En CSS, ajouter `img { max-width: 100%; height: auto; }` (ou au moins `.plan`) pour que le plan se réduise à la largeur de l'écran |

## Accessibilité — note C

- 🟠 **majeure** `public/index.html:68` — Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran
  - Extrait : `<img src="img/plan.svg" width="480" height="300">`
  - Correction : Ajouter alt="description utile", ou alt="" si l'image est purement décorative
  - <sub>effort S · analyse statique · RGAA 1.1, WCAG 1.1.1</sub>
- 🟠 **majeure** `public/index.html:68` — Sur mobile (390 px), le plan d'accès garde sa largeur fixe de 480 px et dépasse de l'écran : le bloc « Piscine » est coupé à droite et une barre de défilement horizontal apparaît, donc l'utilisateur doit faire défiler la page sur les côtés pour voir tout le plan
  - Extrait : `<img src="img/plan.svg" width="480" height="300">`
  - Correction : En CSS, ajouter `img { max-width: 100%; height: auto; }` (ou au moins `.plan`) pour que le plan se réduise à la largeur de l'écran
  - <sub>effort S · Claude · RGAA 3.2, RGAA 3.1, RGAA 10.11, WCAG 1.4.10, WCAG 2.5.8</sub>
- 🟡 **mineure** `public/index.html:17` — Sur mobile, les quatre liens de navigation tiennent sur une seule ligne serrée, juste sous le logo, avec une zone cliquable d'environ 20 px de haut seulement : il est facile de toucher le mauvais lien
  - Extrait : `<li><a href="#horaires">Horaires</a></li>`
  - Correction : En CSS, donner aux liens de `.entete nav a` un `display:inline-block; min-height:44px; padding:10px 8px;` et prévoir un passage à la ligne (`flex-wrap: wrap; gap: 8px`) sur les petits écrans
  - <sub>effort S · Claude · confiance 90% · RGAA 3.2, RGAA 3.1, RGAA 10.11, WCAG 1.4.10, WCAG 2.5.8</sub>

## Sécurité — note C

- 🟠 **majeure** `scripts/initialiser.js:7` — La table reservations n'a pas de contrainte d'unicité sur (creneau_id, nageur_id). La base accepte donc les doubles réservations d'un même nageur sur un même créneau.
  - Extrait : `CREATE TABLE IF NOT EXISTS reservations (id INTEGER PRIMARY KEY, creneau_id INTEGER, nageur_id INTEGER);`
  - Correction : Ajouter UNIQUE (creneau_id, nageur_id) à la définition de la table, ou créer un index : CREATE UNIQUE INDEX reservations_unique ON reservations(creneau_id, nageur_id).
  - <sub>effort S · Claude · confiance 90% · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>
- 🟠 **majeure** `src/routes/auth.js:20` — Le JWT de connexion reste valable 30 jours. Le middleware authentifier ne vérifie aucune liste de révocation ni aucune version de jeton : un jeton volé reste donc utilisable un mois, même après une déconnexion ou un changement de mot de passe.
  - Extrait : `const jeton = jwt.sign({ id: nageur.id }, process.env.JWT_SECRET, { algorithm: "HS256", expiresIn: "30d" });`
  - Correction : Réduire la durée à 15 min ou 1 h avec expiresIn, et ajouter un mécanisme de révocation : une colonne version_jeton dans nageurs, incluse dans le payload et comparée dans authentifier, ou une table de jetons révoqués.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>
- 🟠 **majeure** `src/routes/creneaux.js:30` — Un nageur connecté peut appeler POST /:id/reservation plusieurs fois sur le même créneau. Il n'existe aucun contrôle d'unicité, ni dans le code ni dans le schéma (reservations n'a pas de UNIQUE(creneau_id, nageur_id)). Un seul compte peut donc réserver plusieurs fois et vider toutes les places d'un créneau.
  - Extrait : `db.prepare("INSERT INTO reservations (creneau_id, nageur_id) VALUES (?, ?)").run(creneauId, nageurId);`
  - Correction : Ajouter UNIQUE(creneau_id, nageur_id) à la table reservations. Dans la transaction, vérifier d'abord avec SELECT 1 FROM reservations WHERE creneau_id = ? AND nageur_id = ? et renvoyer une 409 si une réservation existe, avant de décrémenter places_restantes.
  - <sub>effort S · Claude · OWASP A01, OWASP A07, CWE-639, CWE-862, CWE-307, CWE-352</sub>

## Green IT — note B

- 🟡 **mineure** `public/js/app.js:52` — Après chaque réservation, toute la liste des créneaux est redemandée et reconstruite, alors qu'un seul créneau a changé
  - Extrait : `chargerCreneaux();`
  - Correction : Faire renvoyer le créneau modifié (places_restantes) par le POST de réservation et mettre à jour uniquement l'élément `<li>` concerné au lieu d'appeler chargerCreneaux()
  - <sub>effort S · Claude · confiance 90% · RGESN</sub>

## Méthode et coût de l'audit

- Run `20261204-162636-audit-05-piscine-union`, mode `cloud`, union de 2 runs, 97 checks exécutés, 42 s.
- Planificateur (claude) : 1 tâche(s) LLM sur 6 fichier(s).
- Sources des constats retenus : Claude 6, analyse statique 1.
- Vérification : chaque extrait cité est recherché à sa ligne (± 3) ; 0 constat rejeté(s) faute de preuve, 1 doublon fusionné(s), 7 revu(s) par `opus` dont 3 écarté(s) comme faux positif(s).

| Modèle | Exécution | Rôle | Appels | Tokens entrée | Tokens sortie | Temps | Coût |
|---|---|---|:-:|--:|--:|--:|--:|
| `opus` | cloud (Claude) | checks, planification, vérification | 13 | 180 269 | 8 662 | 90 s | 0.581 $ |

- coût API ≈ 0.58 $ · empreinte estimée ≈ 56.68 g CO₂e (hypothèses dans `report/scoring.py`).
- Score : Pénalité = 10 × critiques + 3 × majeures + mineures. A = 0, B ≤ 4, C ≤ 12, D ≤ 30, E au-delà ; une seule critique plafonne la note à D.
- Note globale : moyenne des notes des axes audités, arrondie vers la moins bonne.
- Effort : S = moins d'une heure, M = une demi-journée, L = chantier de plusieurs jours.
