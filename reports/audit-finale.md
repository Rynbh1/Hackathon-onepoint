# Rapport d'audit — audit-finale

<sub>04/12/2026 13:11 · run `20261204-131123-audit-finale-union` · mode `hybride` · 2 constats · note C</sub>

## Résumé

**Note globale : C.** 2 constats vérifiés : 0 critique, 2 majeurs, 0 mineur.

| Axe | Note | 🔴 critique | 🟠 majeure | 🟡 mineure | Total |
|---|:-:|:-:|:-:|:-:|:-:|
| Accessibilité | **C** | 0 | 2 | 0 | 2 |
| Sécurité | — | · | · | · | non audité |
| Green IT | — | · | · | · | non audité |
| Qualité du code | — | · | · | · | non audité |
| Vie privée / RGPD | — | · | · | · | non audité |
| Maintenabilité / DevOps | — | · | · | · | non audité |
| Bonnes pratiques web / SEO | — | · | · | · | non audité |
| **Total** | **C** | **0** | **2** | **0** | **2** |

## Quick wins

Corrections de moins d'une heure (effort S) sur des constats critiques ou majeurs.

| | Où | Problème | Correction |
|---|---|---|---|
| 🟠 | `views/index.ejs:25` | Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran | Ajouter alt="description utile", ou alt="" si l'image est purement décorative |

## Accessibilité — note C

- 🟠 **majeure** `views/index.ejs:25` — Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran
  - Extrait : `<img src="/public/img/avatars/<%= t.avatar %>" class="avatar">`
  - Correction : Ajouter alt="description utile", ou alt="" si l'image est purement décorative
  - <sub>effort S · analyse statique · RGAA 1.1, WCAG 1.1.1</sub>
- 🟠 **majeure** `views/trajet.ejs:4` — Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran
  - Extrait : `<img src="/public/img/avatars/<%= trajet.avatar %>" alt="" class="avatar-grand">`
  - Correction : Ajouter alt="description utile", ou alt="" si l'image est purement décorative
  - <sub>effort S · analyse statique · RGAA 1.1, WCAG 1.1.1</sub>

## Méthode et coût de l'audit

- Run `20261204-131123-audit-finale-union`, mode `hybride`, 2 checks exécutés.
- Sources des constats retenus : analyse statique 2.
- Vérification : chaque extrait cité est recherché à sa ligne (± 3) ; 0 constat rejeté(s) faute de preuve, 0 doublon fusionné(s), 0 revu(s) par Claude dont 0 écarté(s) comme faux positif(s).
- Score : Pénalité = 10 × critiques + 3 × majeures + mineures. A = 0, B ≤ 4, C ≤ 12, D ≤ 30, E au-delà ; une seule critique plafonne la note à D.
- Note globale : moyenne des notes des axes audités, arrondie vers la moins bonne.
- Effort : S = moins d'une heure, M = une demi-journée, L = chantier de plusieurs jours.
