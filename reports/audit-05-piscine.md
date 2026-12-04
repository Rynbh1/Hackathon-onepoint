# Rapport d'audit — audit-05-piscine

<sub>04/12/2026 13:11 · run `20261204-131123-audit-05-piscine-union` · mode `hybride` · 1 constat · note B</sub>

## Résumé

**Note globale : B.** 1 constat vérifié : 0 critique, 1 majeur, 0 mineur.

| Axe | Note | 🔴 critique | 🟠 majeure | 🟡 mineure | Total |
|---|:-:|:-:|:-:|:-:|:-:|
| Accessibilité | **B** | 0 | 1 | 0 | 1 |
| Sécurité | — | · | · | · | non audité |
| Green IT | — | · | · | · | non audité |
| Qualité du code | — | · | · | · | non audité |
| Vie privée / RGPD | — | · | · | · | non audité |
| Maintenabilité / DevOps | — | · | · | · | non audité |
| Bonnes pratiques web / SEO | — | · | · | · | non audité |
| **Total** | **B** | **0** | **1** | **0** | **1** |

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

## Méthode et coût de l'audit

- Run `20261204-131123-audit-05-piscine-union`, mode `hybride`, 2 checks exécutés.
- Sources des constats retenus : analyse statique 1.
- Vérification : chaque extrait cité est recherché à sa ligne (± 3) ; 0 constat rejeté(s) faute de preuve, 0 doublon fusionné(s), 0 revu(s) par Claude dont 0 écarté(s) comme faux positif(s).
- Score : Pénalité = 10 × critiques + 3 × majeures + mineures. A = 0, B ≤ 4, C ≤ 12, D ≤ 30, E au-delà ; une seule critique plafonne la note à D.
- Note globale : moyenne des notes des axes audités, arrondie vers la moins bonne.
- Effort : S = moins d'une heure, M = une demi-journée, L = chantier de plusieurs jours.
