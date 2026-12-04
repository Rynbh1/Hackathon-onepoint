# Agent d'audit de dépôts — Hackathon Epitech × onepoint

Agent hybride (outils statiques + qwen3.5:4b en local + Claude) : il explore un dépôt de code, détecte les mauvaises pratiques (accessibilité, sécurité, Green IT, qualité, RGPD…) et génère un rapport d'audit avec fichier, ligne, sévérité et piste de correction.

## Rapports livrés

- [reports/audit-finale.md](reports/audit-finale.md) (+ `.json`, `.sarif`)
- [reports/audit-05-piscine.md](reports/audit-05-piscine.md) (+ `.json`, `.sarif`)

## Lancer

```bash
pip install -r requirements.txt
python audit.py ../audit-finale --out reports/audit-finale.md   # un run
python -m report.deliver                                         # livrables : 2 runs + union par dépôt évalué
uvicorn dashboard.app:app --port 8000                            # dashboard sur http://127.0.0.1:8000
```

L'outil ne fait que lire le dépôt audité : jamais de `npm install`, jamais d'exécution de son code, jamais d'écriture dedans. Les agents Claude lancés par l'outil n'ont que `Read,Grep,Glob`.

## Comment ça marche

```
audit.py
  → inventaire du dépôt (exclut .git, node_modules, dist…)          core/inventory.py
  → checks découverts automatiquement dans checks/**                 core/registry.py
       statiques (regex, parsing)  ·  qwen3.5:4b (1 fichier × 1 question fermée)  ·  Claude (inter-fichiers)
  → vérification                                                     verify/
       1. preuve : l'extrait cité doit exister à sa ligne (± 3), sinon le constat est rejeté
       2. doublons : même fichier, même ligne, même check → un seul constat
       3. revue Claude : critiques (toujours) et majeurs incertains → confirmés, recalibrés ou rejetés
  → rapport Markdown + JSON + SARIF                                   report/
  → runs/<run_id>/{findings.json, report.md, report.json, report.sarif, events.jsonl}
```

Les LLM ne sont pas déterministes : les livrables sont l'**union de deux runs** (`python -m verify.union`), avec revérification des preuves et confiance relevée pour un constat retrouvé par les deux runs.

### Le rapport

1. **Résumé exécutif** : note globale, axes prioritaires, critiques à corriger avant la mise en ligne.
2. **Tableau axe × sévérité** avec une **note A–E** par axe (pénalité = 10 × critiques + 3 × majeures + mineures ; A = 0, B ≤ 4, C ≤ 12, D ≤ 30, E au-delà ; une critique plafonne à D). Un axe sans check exécuté est marqué « non audité » plutôt que noté A.
3. **Quick wins** : constats critiques ou majeurs corrigeables en moins d'une heure.
4. **Une section par axe**, de critique à mineur : `fichier:ligne`, extrait, problème, correction, références (RGAA, WCAG, CWE, OWASP, RGESN), effort S/M/L, source (statique, qwen, Claude). Les occurrences répétées d'un même problème sont regroupées.
5. **Méthode et coût** : constats rejetés faute de preuve, doublons, revues Claude ; tokens local / cloud, durée, CO₂e estimé.

L'export **SARIF 2.1.0** s'importe dans GitHub Code Scanning et dans les IDE.

### Dashboard

`uvicorn dashboard.app:app` : liste des runs avec leur note, détail des constats et des rejets, journal d'événements, coût local / cloud, **bouton « faux positif »** (écarté lors de l'union), **diff entre deux runs**, activation des checks et lancement d'un audit.

## Qualité mesurée sur audit-00 (vérité terrain)

24 défauts relevés à la main par l'agent IA du chemin D (Claude), en lisant chaque fichier d'audit-00 avec la grille de [Doc/PROJET.md](Doc/PROJET.md) et le barème d'AGENTS.md, **avant** l'arrivée des checks des chemins B et C (donc sans se caler sur ce que l'outil trouve). Cette vérité terrain n'a pas été relue par un second annotateur : le découpage des défauts (une ligne peut en porter plusieurs) influe sur les chiffres. Fichier : [verify/groundtruth/audit-00-echauffement.json](verify/groundtruth/audit-00-echauffement.json) (19 obligatoires, 5 discutables). Un défaut est trouvé si un constat vérifié porte sur le même fichier et le même axe à ± 3 lignes.

```bash
python -m verify.metrics runs/<run_id> --md      # tableaux + matrices de confusion
```

La matrice de confusion par axe apparie les constats aux défauts attendus par position seulement (même fichier, ± 3 lignes) : un constat bien placé mais rangé dans le mauvais axe sort de la diagonale. La ligne ∅ compte les faux positifs, la colonne ∅ les défauts manqués. Le dashboard l'affiche en heatmap (onglet « vérité terrain »).

<!-- METRICS:START — mis à jour par le chemin D après les runs finaux -->
| Axe | Trouvés | Faux positifs | Manqués | Précision | Rappel |
|---|:-:|:-:|:-:|:-:|:-:|
| Accessibilité | 7 | 0 | 1 | 100% | 88% |
| Sécurité | 2 | 0 | 1 | 100% | 67% |
| Green IT | 5 | 2 | 0 | 71% | 100% |
| Qualité du code | 1 | 0 | 0 | 100% | 100% |
| Vie privée / RGPD | 0 | 0 | 2 | — | 0% |
| **Total** | **15** | **2** | **4** | **88%** | **79%** |

#### Matrice de confusion

| Axe attendu ↓ / axe trouvé → | Accessibilité | Sécurité | Green IT | Qualité du code | Vie privée / RGPD | ∅ |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| Accessibilité | **7** | · | · | · | · | 1 |
| Sécurité | · | **2** | 1 | · | · | · |
| Green IT | · | · | **5** | · | · | · |
| Qualité du code | · | · | · | **1** | · | · |
| Vie privée / RGPD | · | · | · | · | · | 2 |
| ∅ | · | · | · | · | · | · |

*Ligne ∅ : faux positifs (rien d'attendu à cet endroit). Colonne ∅ : défauts manqués.*

| Sévérité attendue ↓ / trouvée → | critique | majeure | mineure |
|---|:-:|:-:|:-:|
| critique | **2** | 1 | · |
| majeure | · | **8** | 1 |
| mineure | · | 1 | **3** |

*Sur les défauts trouvés uniquement.*

*Run `20261204-144622-audit-00-echauffement-76c2` (pipeline complet, chemins A, B, C et D), mode hybride.*

Lecture : les 4 défauts manqués sont un contraste (`style.css:78`), le SRI du CDN jQuery et les deux défauts RGPD (Google Fonts et Google Maps chargés sans consentement) : aucun check RGPD n'existe encore. Les 2 « faux positifs » sont des constats Green IT réels sur `index.html:9` (jQuery non minifié, script bloquant) que la vérité terrain range dans un seul défaut ou en optionnel : la précision réelle est meilleure que 88 %.
<!-- METRICS:END -->

## Organisation

| Dossier | Rôle |
|---|---|
| `core/` | contrats (`Finding`, `Check`, `Ctx`), inventaire, registre, journal d'événements |
| `llm/` | appels Ollama et Claude, planificateur, cascade local → cloud |
| `checks/<axe>/` | un fichier par check, découvert automatiquement |
| `prompts/` | un prompt par check LLM |
| `verify/` | preuve, doublons, revue Claude, union de runs, vérité terrain et métriques |
| `report/` | Markdown, score A–E, quick wins, coût, JSON, SARIF, script de livraison |
| `dashboard/` | FastAPI + une page HTML |

Contexte et grille d'audit : [Doc/PROJET.md](Doc/PROJET.md). Règles d'équipe : [AGENTS.md](AGENTS.md).
