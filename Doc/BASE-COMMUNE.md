# Base commune : où on en est et comment démarrer

**Statut :** la base commune est sur `main`. Le jalon M0 est atteint : `python audit.py ../audit-00-echauffement` produit un rapport avec 1 vrai constat (`index.html:13`, image sans `alt`).

**À partir de maintenant, chacun code sur sa branche, uniquement dans ses dossiers.** Les contrats (`core/`) sont figés.

Les règles détaillées sont dans [AGENTS.md](../AGENTS.md) : vos agents IA (Claude Code, Codex, Cursor) le lisent automatiquement. La grille d'audit complète est dans [PROJET.md](PROJET.md).

---

## 1. Démarrer en 5 minutes

```bash
# 1. Récupérer le dépôt et aller sur sa branche
git pull origin main
git fetch
git switch track-X-...            # voir le tableau de la section 2

# 2. Installer les dépendances
pip install -r requirements.txt   # pyyaml, beautifulsoup4, fastapi, uvicorn

# 3. Cloner les 6 dépôts à auditer À CÔTÉ du nôtre (dans ../)
cd ..
for r in audit-00-echauffement audit-01-vitrine audit-02-api-node audit-04-spa-react audit-05-piscine audit-finale; do
  git clone https://github.com/RoxaneGall/$r
done
cd Hackathon-onepoint

# 4. Vérifier que tout tourne
python tests/smoke.py                       # doit afficher "smoke OK"
python audit.py ../audit-00-echauffement    # rapport dans runs/<run_id>/report.md
```

En PowerShell, l'étape 3 s'écrit :
`foreach ($r in "audit-00-echauffement","audit-01-vitrine","audit-02-api-node","audit-04-spa-react","audit-05-piscine","audit-finale") { git clone "https://github.com/RoxaneGall/$r" }`

---

## 2. Qui fait quoi

| Chemin | Branche | Tu écris uniquement dans |
|---|---|---|
| **A** — Moteur LLM, planificateur, cascade | `Track-A---Moteur,-LLM,-planificateur,-cascade` | `llm/`, `audit.py`, `config.yaml` |
| **B** — Accessibilité + Green IT | `track-b-a11y-green` | `checks/a11y/`, `checks/green/`, `prompts/a11y_*`, `prompts/green_*` |
| **C** — Sécurité + Qualité + RGPD | `track-c-secu-quality` | `checks/secu/`, `checks/quality/`, `checks/rgpd/`, `prompts/secu_*`, `prompts/quality_*`, `prompts/rgpd_*` |
| **D** — Vérification, rapport, dashboard | `track-d-report` | `verify/`, `report/`, `dashboard/`, `reports/`, `README.md` |
| Base commune (figée) | `main` | `core/`, `AGENTS.md`, `CLAUDE.md`, `tests/smoke.py` |

- Axes 6 (DevOps) et 7 (web / SEO) : le premier chemin libre crée `checks/devops/` ou `checks/web/` et le dit sur le groupe.
- `requirements.txt` et `tests/fixture/` : tout le monde peut **ajouter** une ligne ou un fichier. Personne ne supprime.

---

## 3. Ce qui existe déjà

| Fichier | Rôle | État |
|---|---|---|
| `audit.py` | CLI : `python audit.py <dépôt> [--mode local\|cloud\|hybride] [--axes a11y,securite] [--out reports/x.md]` | fonctionne |
| `config.yaml` | mode, modèles (`qwen3.5:4b`, `sonnet`), seuils, surcharges par check | fonctionne |
| `core/contracts.py` | `Finding`, `Check`, `Task`, `Ctx`, `FINDINGS_SCHEMA` | **figé** |
| `core/inventory.py` | liste les fichiers, exclut `.git`, `node_modules`, `dist`, `build`… | **figé** |
| `core/registry.py` | découvre tout seul les checks de `checks/**/*.py` | **figé** |
| `core/events.py` | `emit(...)` : une ligne JSON par étape dans `runs/<run_id>/events.jsonl` | **figé** |
| `llm/__init__.py` | `ask()` et `run_llm_check()` | **stub** : `ask()` renvoie `{"findings": []}` |
| `verify/__init__.py` | `verify()` | **stub** : renvoie les constats tels quels |
| `report/__init__.py` | `render()` : tableau axe × sévérité, puis constats par axe | version minimale |
| `checks/a11y/img_alt.py` | check d'exemple : `<img>` sans `alt` | fonctionne, **modèle à copier** |
| `prompts/_TEMPLATE.md` | gabarit de prompt LLM | à copier |
| `tests/smoke.py` + `tests/fixture/` | test à faire passer avant chaque merge | fonctionne |

### Le pipeline

```
audit.py
  → inventaire du dépôt               (core/inventory.py)
  → découverte des checks             (core/registry.py)
  → pour chaque check :
       check.run(files, ctx)          si le check a une fonction run   (B, C)
       llm.run_llm_check(...)         sinon, check à prompt            (A)
  → verify.verify(findings, ctx)      (D)
  → report.render(findings, meta)     (D)
  → runs/<run_id>/findings.json, report.md, events.jsonl
```

Les stubs marchent déjà. Chacun remplace le corps de ses fonctions **sans changer leur signature** et sans toucher au code des autres.

- Un check qui plante est noté `error` dans `events.jsonl` et le run continue.
- Un fichier de check qui ne s'importe pas est ignoré avec un avertissement.

---

## 4. Les contrats (figés)

### Finding : un constat

| Champ | Type | Valeurs |
|---|---|---|
| `axis` | str | `a11y`, `securite`, `green`, `qualite`, `rgpd`, `devops`, `web` |
| `check_id` | str | `<axe>.<nom>`, ex. `secu.sql_injection` |
| `severity` | str | `critique`, `majeure`, `mineure` |
| `file` | str | chemin relatif au dépôt audité, avec des `/` |
| `line` | int ou None | commence à 1 ; `None` = le fichier entier |
| `evidence` | str | **texte exact** de la ligne `line` |
| `problem`, `fix` | str | une phrase chacun, en français |
| `refs` | list[str] | `RGAA 1.1`, `WCAG 1.1.1`, `CWE-89`, `OWASP A03`… |
| `confidence` | float | 1.0 par défaut |
| `source` | str | `static`, `local`, `claude` |
| `status` | str | `candidate`, `verified`, `rejected` |
| `id` | str | rempli par `audit.py` : `<check_id>-0001` |

⚠️ **Piège : le nom d'axe n'est pas le nom du dossier.** Les dossiers s'appellent `checks/secu/` et `checks/quality/`, mais les axes s'écrivent `securite` et `qualite`. Une valeur invalide lève une `ValueError`.

### Check : une entrée du registre

`Check(id, axis, kind, applies_to=["*"], run=None, prompt=None, enabled=True, params={}, model=None, refs=[])`

- `kind` : `static`, `llm_local` (qwen3.5:4b) ou `llm_cloud` (Claude).
- `applies_to` : motifs ancrés à droite. `*.html` couvre tous les .html du dépôt.
- `params` : seuils par défaut. `config.yaml` peut les surcharger.

### Ctx : ce que reçoit chaque check

- `ctx.grep(regex, files)` → `[(fichier, ligne, texte)]`, motifs sur plusieurs lignes compris.
- `ctx.read(fichier)` → le texte du fichier.
- `ctx.repo` → la racine du dépôt audité.
- `ctx.inventory` → `{"files": [{path, size, lines, binary}], "skipped_dirs": [...]}`.
- `ctx.ask(...)` → appel LLM.
- `ctx.emit(...)` → écrit un événement.
- `ctx.mode`, `ctx.config`, `ctx.run_id`.

### Signatures figées

```python
llm.ask(prompt, *, model, schema=None, files=None) -> dict
llm.run_llm_check(check, files, ctx) -> list[Finding]
verify.verify(findings, ctx) -> list[Finding]
report.render(findings, meta) -> str          # meta = {"repo", "run_id", "mode"}
check.run(files, ctx) -> list[Finding]
events.emit(run_id, stage, task_id="", status="ok", model="", tokens_in=0, tokens_out=0, ms=0, **extra)
```

**Changer un contrat :** un nouveau champ doit avoir une valeur par défaut, et il faut l'annoncer sur le groupe **avant** de merger. On ne renomme et on ne supprime rien.

---

## 5. Écrire un check (B et C)

### Check statique

Copie `checks/a11y/img_alt.py` :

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

- **Un fichier = un check** (ou `CHECKS = [...]` pour en mettre plusieurs). Il n'y a rien d'autre à déclarer.
- **Check au niveau du dépôt** (README absent, `dist/` commité) : mets `applies_to=["*"]` et lis `ctx.inventory`.
- **Seuils** : lis `CHECK.params["max_kb"]`. Les surcharges de `config.yaml` sont déjà appliquées.

### Check LLM

```python
CHECK = Check(id="a11y.alt_pertinence", axis="a11y", kind="llm_local",
              applies_to=["*.html"], prompt="a11y_alt_pertinence.md", refs=["RGAA 1.3"])
```

1. Copie `prompts/_TEMPLATE.md` en `prompts/<axe>_<nom>.md`. Garde `{file}` et `{content}`.
2. **`llm_local`** (le 4B) : pose **une question fermée sur un seul fichier**. Il se perd dès que la consigne s'allonge.
3. **`llm_cloud`** (Claude) : pour l'inter-fichiers, l'auth, l'IDOR, le N+1 et les doublons.
4. Tant que A n'a pas livré `ask()`, ces checks tournent mais ne trouvent rien. C'est normal.

### Un bon constat

- `evidence` = le texte exact de la ligne citée. Sinon, le vérificateur de D le rejette.
- Pas de preuve, pas de constat. Dans le doute, mets `confidence` sous 0,7 : le constat part alors chez Claude.

### Barème de sévérité (le même pour tous)

| Sévérité | Quand | Exemples |
|---|---|---|
| `critique` | exploitable à distance, fuite de données, parcours bloqué | injection SQL ou de commande, XSS sur une donnée utilisateur (`<%-`, `innerHTML`), secret en dur, `.env` commité, route admin sans auth, mot de passe en clair ou en MD5, formulaire inutilisable au clavier |
| `majeure` | défaut réel à corriger avant la mise en production | CORS `*`, pas de `helmet`, cookie sans `HttpOnly`, image sans `alt`, champ sans `label`, contraste sous 4,5:1, `dist/` ou `node_modules` commité, image de plus de 500 Ko, requête N+1, CVE non critique |
| `mineure` | hygiène, impact faible | `var`, `==`, `console.log` oublié, police TTF au lieu de WOFF2, `meta description` absente, nommage incohérent |

---

## 6. Par où commencer, chemin par chemin

**A — Moteur**
- Remplacer le corps de `llm.ask()` :
  - Ollama avec `qwen3.5:4b` en mode JSON (`format` = `FINDINGS_SCHEMA`), deux essais ;
  - `claude -p` avec `--allowedTools Read,Grep,Glob`.
- Écrire les tokens et le temps dans `events.jsonl` avec `emit(..., model=, tokens_in=, tokens_out=, ms=)`.
- Faire évoluer `run_llm_check()` vers le planificateur, le routeur et la cascade (signaux de PROJET.md §3), puis les modes `local`, `cloud` et `hybride`.
- Vérifier sur ta machine : `ollama ps` et `claude -p "ok"`.

**B — A11y + Green**
- Checks a11y statiques : label, titres, `lang`, `outline:none`, `onclick` sur `div`, `tabindex`, `user-scalable=no`. `beautifulsoup4` est installé.
- Contraste à partir du CSS.
- Checks green :
  - poids des images avec `ctx.inventory["files"][i]["size"]` ;
  - `dist/` commité avec `ctx.inventory["skipped_dirs"]` ;
  - formats, `loading=lazy`, polices et tiers, dépendances obèses.
- Tester sur `audit-00` et `audit-01`.

**C — Sécu + Qualité + RGPD**
- Secrets (regex, `.env` commité, `git log -p`).
- `npm audit --package-lock-only --json`. **Jamais `npm install`.**
- Injections : SQL, `exec`, `eval`, `innerHTML`, `<%-`, `fs`.
- Config : CORS, `helmet`, cookies, Docker en root, CI.
- Qualité : `var`, `==`, `catch` vides, `await` dans une boucle.
- RGPD.
- Tester sur `audit-00` et `audit-02`.

**D — Vérif + Rapport**
- `verify()` :
  - preuve à `line` ± 3, sinon `status="rejected"` ;
  - dédoublonnage (même fichier, ligne et check) ;
  - revue Claude des critiques et des majeurs.
- `render()` : score A–E par axe, quick wins, coût (lu dans `events.jsonl`), export JSON et SARIF.
- Vérité terrain sur `audit-00`, précision et rappel dans le README, dashboard si le temps le permet.

---

## 7. Règles non négociables

1. **N'écris que dans tes dossiers.** Pour un changement ailleurs, demande à son propriétaire.
2. **`python tests/smoke.py` doit afficher `smoke OK` avant chaque merge dans `main`.**
3. **Jamais `npm install`, jamais exécuter le code d'un dépôt audité, jamais écrire dedans.**
4. **Aucun secret commité.** Les clés vont dans `.env` (gitignoré, modèle : `.env.example`). Un outil d'audit qui commite une clé, ça la fiche mal.
5. **Fichiers en `encoding="utf-8"`** : l'équipe mélange Windows, macOS et Linux.
6. **Versionnés** : le code, `prompts/` et `reports/`. Jamais `runs/` ni `.env`.

## 8. Git

- Récupère `main` souvent : `git pull origin main`. Pas de rebase de `main`, pas de `push --force`.
- Préfixe tes commits par ton chemin : `B: contraste des couleurs CSS`, `D: export SARIF`.
- Merge dans `main` à chaque jalon, et dès qu'un check marche.

| Heure | Jalon |
|---|---|
| 12h00 | **M0** : base commune et contrats figés ✅ |
| 13h30 | **M1** : pipeline hybride, 3 axes, sur audit-00 et audit-01 |
| 15h00 | **M2** : premiers rapports sur audit-finale et audit-05 |
| 16h15 | **M3** : runs finaux lancés (2 runs, puis union) |
| 16h30 | **Gel** : rapports commités, vérification sur GitHub |
| 17h00 | Le jury lit le dernier commit |

Si un jalon glisse de plus de 20 min, on coupe du périmètre (le dashboard d'abord). **On ne coupe jamais la relecture des rapports évalués.**
