# Rapport d'audit — audit-05-piscine

<sub>04/12/2026 14:47 · run `20261204-144747-audit-05-piscine-union` · mode `hybride` · 2 constats · note B · modèles `opus`</sub>

## Résumé

**Note globale : B.** 2 constats vérifiés : 0 critique, 1 majeur, 1 mineur.

| Axe | Note | 🔴 critique | 🟠 majeure | 🟡 mineure | Total |
|---|:-:|:-:|:-:|:-:|:-:|
| Accessibilité | **B** | 0 | 1 | 0 | 1 |
| Sécurité | **A** | 0 | 0 | 0 | 0 |
| Green IT | **B** | 0 | 0 | 1 | 1 |
| Qualité du code | **A** | 0 | 0 | 0 | 0 |
| Vie privée / RGPD | — | · | · | · | non audité |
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

- 🟡 **mineure** `public/js/app.js:52` — Après chaque réservation, la liste complète des créneaux est redemandée au serveur et reconstruite alors qu'un seul créneau a changé, ce qui renvoie toute la liste pour mettre à jour une seule ligne
  - Extrait : `chargerCreneaux();`
  - Correction : Faire renvoyer par le POST de réservation le créneau mis à jour (places_restantes) et ne mettre à jour que l'élément `<li>` concerné, au lieu d'appeler chargerCreneaux()
  - <sub>effort S · Claude · RGESN</sub>

## Méthode et coût de l'audit

- Run `20261204-144747-audit-05-piscine-union`, mode `hybride`, union de 2 runs, 63 checks exécutés, 135 s.
- Sources des constats retenus : analyse statique 1, Claude 1.
- Vérification : chaque extrait cité est recherché à sa ligne (± 3) ; 0 constat rejeté(s) faute de preuve, 0 doublon fusionné(s), 2 revu(s) par `opus` dont 1 écarté(s) comme faux positif(s).

| Modèle | Exécution | Rôle | Appels | Tokens entrée | Tokens sortie | Temps | Coût |
|---|---|---|:-:|--:|--:|--:|--:|
| `opus` | cloud (Claude) | checks, vérification | 6 | 78 903 | 3 981 | 45 s | 0.252 $ |

- coût API ≈ 0.25 $ · empreinte estimée ≈ 24.87 g CO₂e (hypothèses dans `report/scoring.py`).
- Score : Pénalité = 10 × critiques + 3 × majeures + mineures. A = 0, B ≤ 4, C ≤ 12, D ≤ 30, E au-delà ; une seule critique plafonne la note à D.
- Note globale : moyenne des notes des axes audités, arrondie vers la moins bonne.
- Effort : S = moins d'une heure, M = une demi-journée, L = chantier de plusieurs jours.
