# Rapport d'audit — audit-05-piscine

<sub>04/12/2026 15:34 · run `20261204-153425-audit-05-piscine-union` · mode `hybride` · 2 constats · note B · modèles `opus`</sub>

## Résumé

**Note globale : B.** 2 constats vérifiés : 0 critique, 1 majeur, 1 mineur.

| Axe | Note | 🔴 critique | 🟠 majeure | 🟡 mineure | Total |
|---|:-:|:-:|:-:|:-:|:-:|
| Accessibilité | **B** | 0 | 1 | 0 | 1 |
| Sécurité | **A** | 0 | 0 | 0 | 0 |
| Green IT | **B** | 0 | 0 | 1 | 1 |
| Qualité du code | **A** | 0 | 0 | 0 | 0 |
| Vie privée / RGPD | **A** | 0 | 0 | 0 | 0 |
| Maintenabilité / DevOps | — | · | · | · | non audité |
| Bonnes pratiques web / SEO | — | · | · | · | non audité |
| **Total** | **B** | **0** | **1** | **1** | **2** |

## Quick wins

Corrections de moins d'une heure (effort S) sur des constats critiques ou majeurs.

| | Où | Problème | Correction |
|---|---|---|---|
| 🟠 | `public/index.html:68` | Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran | Ajouter alt="description utile", ou alt="" si l'image est purement décorative |

## Accessibilité — note B

- 🟠 **majeure** `public/index.html:68` — Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran
  - Extrait : `<img src="img/plan.svg" width="480" height="300">`
  - Correction : Ajouter alt="description utile", ou alt="" si l'image est purement décorative
  - <sub>effort S · analyse statique · RGAA 1.1, WCAG 1.1.1</sub>

## Green IT — note B

- 🟡 **mineure** `public/js/app.js:52` — Après chaque réservation, toute la liste des créneaux est redemandée au serveur et reconstruite, alors que seul le nombre de places du créneau réservé a changé
  - Extrait : `chargerCreneaux();`
  - Correction : Renvoyer dans la réponse du POST le créneau mis à jour (places_restantes) et ne modifier que l'élément `<li>` concerné, au lieu de rappeler chargerCreneaux()
  - <sub>effort S · Claude · RGESN</sub>

## Méthode et coût de l'audit

- Run `20261204-153425-audit-05-piscine-union`, mode `hybride`, union de 2 runs, 95 checks exécutés, 47 s.
- Sources des constats retenus : analyse statique 1, Claude 1.
- Vérification : chaque extrait cité est recherché à sa ligne (± 3) ; 0 constat rejeté(s) faute de preuve, 0 doublon fusionné(s), 2 revu(s) par `opus` dont 1 écarté(s) comme faux positif(s).

| Modèle | Exécution | Rôle | Appels | Tokens entrée | Tokens sortie | Temps | Coût |
|---|---|---|:-:|--:|--:|--:|--:|
| `opus` | cloud (Claude) | checks, vérification | 6 | 69 282 | 3 561 | 42 s | 0.202 $ |

- coût API ≈ 0.20 $ · empreinte estimée ≈ 21.85 g CO₂e (hypothèses dans `report/scoring.py`).
- Score : Pénalité = 10 × critiques + 3 × majeures + mineures. A = 0, B ≤ 4, C ≤ 12, D ≤ 30, E au-delà ; une seule critique plafonne la note à D.
- Note globale : moyenne des notes des axes audités, arrondie vers la moins bonne.
- Effort : S = moins d'une heure, M = une demi-journée, L = chantier de plusieurs jours.
