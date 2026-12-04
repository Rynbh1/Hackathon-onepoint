# AGENTS.md — règles communes de l'équipe

Ce fichier s'adresse aux 4 membres de l'équipe **et à leurs agents IA**. Claude Code le charge via `CLAUDE.md` ; Codex, Cursor et les autres lisent `AGENTS.md` directement. Contexte complet et grille d'audit : [Doc/PROJET.md](Doc/PROJET.md).

## Le projet en bref

`python audit.py <dépôt>` explore un dépôt de code, détecte les mauvaises pratiques (accessibilité, sécurité, Green IT, qualité, RGPD…) et écrit un rapport Markdown : fichier, ligne, sévérité, correction.

Livrables évalués : `reports/audit-finale.md` (lu en premier) et `reports/audit-05-piscine.md`. Gel à 16h30, le jury lit le dernier commit à 17h00.

## Commandes

```bash
pip install -r requirements.txt
python tests/smoke.py                                          # obligatoire avant chaque merge dans main
python audit.py ../audit-00-echauffement                       # rapport dans runs/<run_id>/report.md
python audit.py ../audit-00-echauffement --axes a11y,green     # seulement certains axes
python audit.py ../audit-finale --out reports/audit-finale.md  # rapport livré
```

Les dépôts audités sont clonés à côté de celui-ci (`../`). Liste : [Doc/Test repos.txt](<Doc/Test repos.txt>).

## Pipeline

`audit.py` : inventaire (`core/inventory.py`) → checks découverts (`core/registry.py`) → pour chaque check, `check.run(files, ctx)` ou `llm.run_llm_check(...)` → `verify.verify(...)` → `report.render(...)` → `runs/<run_id>/{findings.json, report.md, events.jsonl}`.

Tant qu'un chemin n'a pas livré, son point d'entrée est un stub qui marche : `ask()` renvoie `{"findings": []}`, `verify()` renvoie les constats tels quels.

## Qui possède quoi

| Chemin | Branche | Écrit uniquement dans |
|---|---|---|
| A — Moteur LLM, planificateur, cascade | `Track-A---Moteur,-LLM,-planificateur,-cascade` | `llm/`, `audit.py`, `config.yaml` |
| B — Accessibilité + Green IT | `track-b-a11y-green` | `checks/a11y/`, `checks/green/`, `prompts/a11y_*`, `prompts/green_*` |
| C — Sécurité + Qualité + RGPD | `track-c-secu-quality` | `checks/secu/`, `checks/quality/`, `checks/rgpd/`, `prompts/secu_*`, `prompts/quality_*`, `prompts/rgpd_*` |
| D — Vérification, rapport, dashboard | `track-d-report` | `verify/`, `report/`, `dashboard/`, `reports/`, `README.md` |
| Base commune (figée) | `main` | `core/`, `AGENTS.md`, `CLAUDE.md`, `tests/smoke.py` |

- Axes 6 (DevOps) et 7 (web / SEO) : le premier chemin libre crée `checks/devops/` ou `checks/web/` et l'annonce.
- `requirements.txt` et `tests/fixture/` : tout le monde peut **ajouter** (une ligne, un fichier). Personne ne supprime.

## Règles

1. **N'écris que dans tes dossiers.** Besoin d'un changement ailleurs : demande à son propriétaire.
2. **`core/` est figé.** Un nouveau champ doit avoir une valeur par défaut et être annoncé aux trois autres. Jamais de renommage ni de suppression.
3. **Ces signatures sont figées** (le corps peut changer) :
   - `llm.ask(prompt, *, model, schema=None, files=None) -> dict`
   - `llm.run_llm_check(check, files, ctx) -> list[Finding]`
   - `verify.verify(findings, ctx) -> list[Finding]`
   - `report.render(findings, meta) -> str`
   - `check.run(files, ctx) -> list[Finding]`
4. **Pas de registre central.** Un check = un fichier dans son dossier, découvert automatiquement. Ses seuils par défaut sont dans `params` ; `config.yaml` ne fait que les surcharger.
5. **Sécurité de l'outil.** Jamais de `npm install`, jamais d'exécution du code audité, jamais d'écriture dans un dépôt audité. Les agents Claude lancés par l'outil n'ont que `Read,Grep,Glob`.
6. **Secrets.** Uniquement dans `.env` (gitignoré, modèle : `.env.example`). Aucune clé dans le code, les prompts, les rapports ou les logs.
7. **Versionnés** : code, `prompts/`, `reports/`. **Jamais** `runs/` ni `.env`.
8. **Fichiers** : toujours `encoding="utf-8"` en lecture et en écriture (l'équipe mélange Windows, macOS et Linux).
9. **Dépendances** : bibliothèque standard d'abord. Toute nouvelle dépendance va dans `requirements.txt` et s'annonce.

## Écrire un check

### Check statique (regex, parsing)

Modèle complet : [checks/a11y/img_alt.py](checks/a11y/img_alt.py).

```python
import re
from core.contracts import Check, Finding

EVAL = re.compile(r"\beval\s*\(")

def run(files, ctx):
    return [
        Finding(axis=CHECK.axis, check_id=CHECK.id, severity="critique",
                file=f, line=n, evidence=text,
                problem="eval() exécute du code arbitraire",
                fix="Supprimer eval ; utiliser JSON.parse ou une table de fonctions",
                refs=list(CHECK.refs))
        for f, n, text in ctx.grep(EVAL, files)
    ]

CHECK = Check(id="secu.eval", axis="securite", kind="static",
              applies_to=["*.js", "*.ts"], run=run, refs=["CWE-95"])
```

Ce que fournit `ctx` :
- `ctx.grep(regex, files)` → `[(fichier, ligne, texte)]`, motifs sur plusieurs lignes compris.
- `ctx.read(fichier)` → texte ; `ctx.repo` → racine du dépôt audité.
- `ctx.inventory` → `{"files": [{path, size, lines, binary}], "skipped_dirs": [...]}`. `skipped_dirs` liste les `node_modules`, `dist`… trouvés et non parcourus.
- Les seuils : `CHECK.params["max_kb"]` (surcharges de `config.yaml` déjà appliquées).

Points d'attention :
- `applies_to` : motifs ancrés à droite. `*.html` = tous les .html du dépôt, `.github/workflows/*.yml` = les workflows.
- Check au niveau du dépôt (README absent, `dist/` commité) : `applies_to=["*"]` et lire `ctx.inventory`.
- Le module ne fait rien à l'import (pas de lecture, pas de réseau) : tout se passe dans `run`.
- Plusieurs checks dans un fichier : `CHECKS = [Check(...), Check(...)]`.

### Check LLM (prompt)

```python
from core.contracts import Check

CHECK = Check(id="a11y.alt_pertinence", axis="a11y", kind="llm_local",
              applies_to=["*.html"], prompt="a11y_alt_pertinence.md", refs=["RGAA 1.3"])
```

1. Copie [prompts/_TEMPLATE.md](prompts/_TEMPLATE.md) en `prompts/<axe>_<nom>.md`. Garde `{file}` et `{content}`.
2. `llm_local` (qwen3.5:4b) : **une question fermée sur un seul fichier**. Le 4B se perd dès que la consigne s'allonge.
3. `llm_cloud` (Claude) : inter-fichiers, auth, IDOR, N+1, doublons.
4. Besoin d'un pré-filtre ? Donne aussi un `run` qui filtre, puis appelle `ctx.ask(prompt, model=..., schema=FINDINGS_SCHEMA)` lui-même.

## Un bon constat

- `evidence` = le texte exact de la ligne `line`, sans son numéro. Sinon le vérificateur le rejette.
- `line` commence à 1. `None` seulement si le constat vise le fichier entier (fichier commité à tort, README absent).
- `problem` et `fix` : en français, une phrase chacun, concrets. Le `fix` dit quoi écrire.
- `refs` : `RGAA 1.1`, `WCAG 1.1.1`, `CWE-89`, `OWASP A03`, `RGESN 4.3`…
- Pas de preuve, pas de constat. Dans le doute, `confidence` sous 0,7 : le constat part chez Claude.

### Barème de sévérité (le même pour tous)

| Sévérité | Quand | Exemples |
|---|---|---|
| `critique` | exploitable à distance, fuite de données, parcours bloqué | injection SQL ou de commande, XSS sur une donnée utilisateur (`<%-`, `innerHTML`), secret en dur, `.env` commité, route admin sans auth, mot de passe en clair ou en MD5, formulaire inutilisable au clavier |
| `majeure` | défaut réel à corriger avant la mise en production | CORS `*`, pas de `helmet`, cookie sans `HttpOnly`, image sans `alt`, champ sans `label`, contraste sous 4,5:1, `dist/` ou `node_modules` commité, image de plus de 500 Ko, requête N+1, CVE non critique |
| `mineure` | hygiène, impact faible | `var`, `==`, `console.log` oublié, police TTF au lieu de WOFF2, `meta description` absente, nommage incohérent |

## Git

1. Travaille sur la branche de ton chemin : `git switch track-b-a11y-green`.
2. Récupère `main` souvent : `git pull origin main`. Merge, jamais de rebase de `main` ni de `push --force`.
3. Avant chaque merge dans `main` : `python tests/smoke.py` doit afficher `smoke OK`.
4. Merge dans `main` à chaque jalon (12h00, 13h30, 15h00, 16h15) et dès qu'un check marche.
5. Messages de commit préfixés par le chemin : `B: contraste des couleurs CSS`, `D: export SARIF`.
6. Gel à 16h30 : rapports commités, puis vérification sur GitHub que `reports/` et le README sont là.

## Pour les agents IA

- Lis ce fichier et [core/contracts.py](core/contracts.py) avant de coder.
- Reste dans les dossiers du chemin de la branche courante (`git branch --show-current`).
- Ne modifie ni `core/`, ni `tests/smoke.py`, ni les fichiers d'un autre chemin. Si c'est nécessaire, arrête-toi et demande.
- Ne lance aucune commande dans un dépôt audité (ni `npm`, ni `node`, ni script) : lecture seule.
- Après chaque modification : `python tests/smoke.py`.
