# Agent d'audit — architecture et plan d'équipe

## Vue d'ensemble

On construit un pipeline d'audit hybride. Des outils déterministes et qwen3.5:4b en local font le gros du volume. Claude planifie, traite ce qui traverse plusieurs fichiers, vérifie chaque constat et consolide le rapport.

- **Une commande** : `python audit.py ../audit-finale --mode hybride` (modes `local`, `cloud`, `hybride`).
- **Un contrat commun** : tout le monde produit et consomme le même format `Finding`, ce qui permet de travailler en parallèle sans se bloquer.
- **Le 4B ne fait que des tâches fermées** (un fichier, un check, une réponse JSON courte). Tout doute, tout constat critique et tout check inter-fichiers remonte à Claude.
- **Rien n'est rapporté sans preuve** : l'extrait cité doit exister à la ligne indiquée, sinon le constat est rejeté.
- **Livrables** : `reports/audit-finale.md` et `reports/audit-05-piscine.md`, plus le code. Gel du dépôt à 16h30, deadline jury à 17h00.

## Schéma d'architecture

&#91;embedded content: pipeline d'audit · 6 étapes, cascade local → Claude\]

Le 4B ne reçoit que des tâches fermées. Ce qui est douteux, critique ou inter-fichiers remonte à Claude, et chaque constat passe par le vérificateur avant d'entrer dans le rapport.

## Base commune (tous les quatre, 11h15 → 12h00)

La base commune fige les contrats et un pipeline minimal qui tourne de bout en bout sur audit-00.`o` À 12h00, `pyth``n audit.py ../audit-00` doit produire un `report.md` contenant au moins un constat (par exemple une regex `<img` sans `alt`). Ensuite, plus personne ne modifie les contrats sans prévenir les trois autres.

### Arborescence

```
audit-agent/
├── audit.py               # CLI : python audit.py <repo> --mode hybride --axes a11y,secu
├── config.yaml            # checks activés, seuils, modèle par check
├── core/
│   ├── contracts.py       # Finding, Task, Check (dataclasses) — FIGÉ à 12h
│   ├── inventory.py       # liste des fichiers, exclusions, métadonnées
│   ├── events.py          # emit(run_id, stage, task_id, status, ...) → runs/<id>/events.jsonl
│   └── registry.py        # découverte auto des checks dans checks/**
├── llm/                   # chemin A
├── checks/
│   ├── a11y/  green/      # chemin B (un fichier .py ou .md par check)
│   └── secu/  quality/    # chemin C
├── verify/  report/  dashboard/   # chemin D
├── prompts/               # un prompt par check LLM
├── runs/                  # sorties brutes par exécution (gitignoré sauf le dernier)
└── reports/               # rapports livrés (commités)
```

### Contrats à figer

**Finding** — ce que tout check produit et ce que le rapport consomme :

```json
{
  "id": "secu-sqli-0007",
  "axis": "securite",
  "check_id": "secu.sql_injection",
  "severity": "critique",
  "file": "src/routes/users.js",
  "line": 42,
  "evidence": "db.all(`SELECT * FROM users WHERE id=${req.params.id}`)",
  "problem": "Paramètre utilisateur concaténé dans la requête SQL",
  "fix": "Requête préparée : db.all('... WHERE id = ?', [id])",
  "refs": ["CWE-89", "OWASP A03"],
  "confidence": 0.9,
  "source": "static | local | claude",
  "status": "candidate | verified | rejected"
}
```

**Check** — une entrée du registre : `id`, `axis`, `applies_to` (glob, ex. `**/*.html`), `kind` (`static`, `llm_local`, `llm_cloud`), `prompt` ou fonction `run(files, ctx) -> list[Finding]`, `enabled`, `params` (seuils).

**Task** — une unité de travail planifiée : `id`, `check_id`, `files`, `hints` (sorties des outils statiques), `executor` (`local` ou `claude`).

**Interface LLM** — une seule fonction, implémentée par le chemin A, simulée (stub) d'ici là :

```python
ask(prompt: str, *, model: str, schema: dict | None = None, files: list[str] = []) -> dict
```

**Événement** — une ligne par étape dans `runs/<run_id>/events.jsonl` : `ts`, `run_id`, `stage`, `task_id`, `status`, `model`, `tokens_in`, `tokens_out`, `ms`. Le dashboard et les métriques du README se construisent dessus.

### Répartition de la base

- [ ] Squelette du dépôt, `audit.py`, `config.yaml` — chemin A
- [ ] `contracts.py` + `registry.py` — chemin C
- [ ] `inventory.py` (exclure `node_modules`, `dist`, `.git`, binaires) — chemin B
- [ ] `events.py` + `report.md` minimal — chemin D
- [ ] Cloner les 6 dépôts d'audit dans `../`, vérifier `ollama ps` et `claude -p` sur chaque machine — tous

## Les 4 chemins parallèles (12h00 → 16h15)

Chaque chemin possède ses dossiers : personne n'écrit dans ceux d'un autre, donc pas de conflits git. Tant que le chemin A n'a pas livré, les chemins B, C et D travaillent avec le stub de `ask()`.

| Chemin | Rôle | Dossiers possédés | Prêt à 13h30 (M1) |
| --- | --- | --- | --- |
| A — Moteur | LLM, planificateur, cascade | `llm/`, `audit.py`, `config.yaml` | `ask()` réel sur Ollama + Claude, mode `hybride` |
| B — A11y + Green | checks des axes 1 et 3 | `checks/a11y/`, `checks/green/`, `prompts/a11y_*`, `prompts/green_*` | 8 checks qui tournent sur audit-00 et 01 |
| C — Sécu + Qualité | checks des axes 2 et 4, RGPD | `checks/secu/`, `checks/quality/`, `prompts/secu_*`, `prompts/quality_*` | 8 checks qui tournent sur audit-00 et 02 |
| D — Vérif + Rapport | vérificateur, rapport, dashboard | `verify/`, `report/`, `dashboard/`, `README.md` | vérificateur de preuve + rapport Markdown final |

### A — Moteur LLM et orchestration

- [ ] `llm/ollama.py` : appel à `qwen3.5:4b` en mode JSON, deux essais si le JSON est invalide
- [ ] `llm/claude.py` : appel à `claude -p` en headless (ou Agent SDK), outils limités à `Read,Grep,Glob`
- [ ] Comptage des tokens et du temps par appel, écrit dans `events.jsonl`
- [ ] Planificateur (Claude) : lit inventaire + indices et sort la liste de `Task` (uniquement des métadonnées)
- [ ] Routeur et cascade : règles fichier × check → exécuteur, puis escalade vers Claude sur JSON invalide, confiance < 0,7, désaccord entre deux passes, sévérité critique ou check inter-fichiers
- [ ] Exécution parallèle (pool limité à 2 tâches pour Ollama, plus pour Claude), modes `local`, `cloud` et `hybride`

### B — Accessibilité et Green IT

- [ ] Statique a11y (BeautifulSoup) : `img` sans `alt`, champ sans `label`, saut de titres, `lang` manquant, `outline:none`, `onclick` sur `div`, `tabindex` positif, `user-scalable=no`
- [ ] Contraste : extraire les couples couleur/fond du CSS et calculer le ratio WCAG
- [ ] Prompts locaux a11y : pertinence d'un `alt`, liens « cliquez ici », nom accessible des boutons
- [ ] Statique green : poids des images et assets (seuils dans `config.yaml`), formats, absence de `loading=lazy`, polices et scripts tiers, `dist/` commité, CSS et JS non minifiés
- [ ] Dépendances obèses : jQuery, moment, lodash ou bootstrap présents et nombre d'usages réels (grep)
- [ ] Prompts Claude green : requêtes répétées, polling, N+1, boucles coûteuses ; config nginx (gzip, cache)

### C — Sécurité, qualité de code, RGPD

- [ ] Secrets : regex (clés, tokens, `password=`), `.env` commité, `git log -p` pour les secrets supprimés
- [ ] Dépendances : `npm audit --package-lock-only --json` (jamais `npm install`), versions non épinglées, paquets dépréciés
- [ ] Patterns d'injection : SQL concaténé, `exec`, `eval`, `innerHTML`, `<%-` EJS, `fs` avec une entrée utilisateur
- [ ] Config : CORS `*`, pas de `helmet`, cookies sans drapeaux, `autoindex`, Docker en root, GitHub Actions trop permissives
- [ ] Prompts Claude inter-fichiers : IDOR, routes sans authentification, validation des entrées, hash des mots de passe
- [ ] Qualité : fonctions définies deux fois, `var` et `==`, `await` dans une boucle, `catch` vides, code mort ; RGPD : trackers, Google Fonts, données personnelles dans les logs

### D — Vérification, rapport, dashboard

- [ ] Vérificateur de preuve (code) : l'`evidence` existe-t-elle à `line` ± 3 ? Sinon `rejected`
- [ ] Vérificateur Claude : relit les constats critiques et majeurs, recalibre la sévérité, rejette les faux positifs
- [ ] Dédoublonnage (même fichier, même ligne, même check) et fusion de deux exécutions (union)
- [ ] Rapport Markdown : résumé, score A–E par axe, quick wins, puis constats par axe triés par sévérité ; export JSON et SARIF
- [ ] Vérité terrain sur audit-00 (à la main, 20 min) et calcul précision / rappel pour le README
- [ ] Dashboard (FastAPI + une page HTML) : suivi des jobs depuis `events.jsonl`, cases pour activer ou désactiver les checks dans `config.yaml`, coût local vs cloud

## Planning de la journée

&#91;embedded content: planning du 4 décembre · 5 phases, 4 jalons\]

À chaque jalon, on fait 10 minutes de merge dans `main` tous ensemble. Si un jalon glisse de plus de 20 minutes, on coupe du périmètre (le dashboard en premier), jamais la relecture des rapports évalués.

## Règles git et de travail

Une branche par chemin, des merges courts et fréquents dans `main`, et `main` doit toujours tourner sur audit-00.

- **Branches** : `track-a-moteur`, `track-b-a11y-green`, `track-c-secu-quality`, `track-d-report`. On merge dans `main` à chaque jalon, et dès qu'un check marche.
- **Avant de merger** : `python audit.py ../audit-00` passe sans erreur.
- **Contrats** : `core/contracts.py` est figé à 12h00. Un champ en plus doit être optionnel et annoncé aux trois autres ; jamais de renommage.
- **Checks auto-découverts** : chaque check est un fichier dans son dossier, personne ne touche à un registre central.
- **Sécurité** : on ne lance jamais `npm install` ni le code des dépôts audités. Les agents restent en lecture seule (`Read,Grep,Glob`).
- **Secrets** : clé API dans `.env`, `.env` dans `.gitignore`. Un dépôt d'audit qui contient une clé, ça la fiche mal.
- **Commits des rapports** : seuls `reports/*.md` (et JSON / SARIF) sont versionnés, pas `runs/`.
- **Dernier commit avant 16h30**, en vérifiant sur GitHub que les deux rapports évalués et le README sont bien là.
