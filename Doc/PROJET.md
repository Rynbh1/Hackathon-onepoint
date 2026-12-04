# Agent d'audit de dépôts — Hackathon Epitech × onepoint

> Vendredi 4 décembre 2026 · équipe de 4 · deadline jury : **dernier commit avant 17h00** (gel interne à 16h30)

## 1. Le sujet en bref

Construire un **agent ou un workflow agentique** qui, une fois lancé, explore seul un dépôt de code, détecte les mauvaises pratiques et **génère un rapport d'audit**.

- **Explorer** : arborescence, pages, scripts, dépendances, configuration.
- **Détecter** : problèmes concrets sur les axes, avec **fichier et ligne** quand c'est possible.
- **Rapporter** : chaque constat classé par axe, avec une **sévérité** (critique / majeure / mineure) et une **piste de correction**.

### Livrables obligatoires (dans un même dépôt GitHub)

- [ ] Le code de l'agent / du workflow
- [ ] `reports/audit-finale.md` : le rapport sur **audit-finale** (lu en premier par le jury)
- [ ] `reports/audit-05-piscine.md` : le rapport sur **audit-05-piscine**

Pas de démo ni de présentation : le jury évalue le dépôt au dernier commit. Les critères exacts sont donnés au briefing.

### Dépôts disponibles

| Dépôt | Contenu | Taille | Usage |
|---|---|---|---|
| audit-00-echauffement | boulangerie, HTML/CSS/JS | ≈ 2 k tokens | réglage, vérité terrain |
| audit-01-vitrine | club de sport, jQuery, nginx | ≈ 8 k | accessibilité |
| audit-02-api-node | API Express, SQLite, Docker | ≈ 5 k | sécurité serveur, requêtes coûteuses |
| audit-04-spa-react | React, Vite, CI, `dist/` commité | ≈ 5 k + généré | tri des fichiers |
| **audit-05-piscine** ⭐ | front statique + API Express | ≈ 5 k | **évalué** |
| **audit-finale** ⭐ | covoiturage, Express, EJS | ≈ 4 k | **évalué, lu en premier** |

### Contrainte technique

Le modèle local fourni est **qwen3.5:4b** (via Ollama) : il se perd dans les consignes longues. Il faut lui donner **une seule tâche courte à la fois** (un fichier, un check). On y ajoute **Claude (Claude Code / Agent SDK)**. ⚠️ Faire confirmer au briefing que l'usage de Claude est autorisé.

---

## 2. Grille d'audit

Les axes 1 à 3 sont imposés. Les axes 4 à 7 sont des ajouts de l'équipe.

### 2.1 Accessibilité (RGAA 4.1 / WCAG 2.2)
- **Images et médias** : `img` sans `alt`, `alt` non pertinent, image décorative sans `alt=""`, SVG sans titre, icônes sans texte, vidéo sans sous-titres, autoplay, carrousel sans pause.
- **Formulaires** : champ sans `label`, `placeholder` utilisé comme label, `for` vers un `id` inexistant, radios sans `fieldset`/`legend`, erreurs non reliées au champ, `autocomplete` absent, champ obligatoire signalé par la seule couleur.
- **Structure** : hiérarchie de titres incohérente, pas de landmarks, `lang` absent, `title` absent ou dupliqué, tableaux sans `th`/`scope`, `id` dupliqués.
- **Contrastes** : texte sous 4,5:1, gros texte sous 3:1, composants d'interface sous 3:1, information portée par la couleur seule.
- **Clavier** : `onclick` sur `div`/`span`, `tabindex` positif, `outline:none` sans remplacement, pièges au clavier, pas de lien d'évitement.
- **ARIA et nom accessible** : boutons ou liens vides, « cliquez ici », `aria-hidden` sur un élément focusable, `role` erroné, pas d'`aria-live`.
- **Zoom** : `user-scalable=no`, tailles fixes en px, cibles tactiles de moins de 24 px, `prefers-reduced-motion` ignoré.

### 2.2 Sécurité (OWASP Top 10 / CWE)
- **Secrets** : clés et tokens en dur, `.env` commité, clés privées, secrets dans le Dockerfile, la CI ou le bundle front, secret JWT faible, secrets restés dans l'historique git.
- **Dépendances** : CVE (`npm audit --package-lock-only`), paquets abandonnés, versions non épinglées, lockfile absent, CDN sans SRI.
- **Entrées utilisateur** : pas de validation, pas de limite de taille, mass assignment, upload non contrôlé.
- **Injections** : SQL, NoSQL, commandes, XSS (`innerHTML`, `<%-` EJS), path traversal, SSRF, `eval`, prototype pollution, ReDoS, open redirect.
- **Authentification** : mots de passe en clair, en MD5 ou en SHA1, pas de rate limiting, IDOR, routes admin non protégées, JWT sans expiration, pas de CSRF.
- **Configuration** : CORS `*`, pas de `helmet`/CSP/HSTS, cookies sans `HttpOnly`/`Secure`/`SameSite`, stack traces exposées, nginx `autoindex`, Docker en root, GitHub Actions trop permissives.
- **Logs** : données sensibles journalisées.

### 2.3 Green IT (RGESN / 115 bonnes pratiques)
- **Assets** : images lourdes, formats anciens, images surdimensionnées, pas de `srcset` ni de `loading=lazy`, GIF ou vidéos lourds.
- **Dépendances obèses** : jQuery, lodash, moment ou Bootstrap pour trois usages.
- **Code livré** : non minifié, CSS inutilisé, source maps en prod, `dist/` ou `node_modules` commités.
- **Polices et tiers** : trop de graisses, TTF au lieu de WOFF2, Google Fonts distantes, trackers, embeds, scripts sans `defer`.
- **Réseau** : requêtes répétées, polling, pas de cache HTTP, pas de gzip/brotli, `SELECT *`, pas de pagination, pas de debounce.
- **Backend** : N+1, boucles O(n²), I/O synchrones, timers et listeners qui fuient, logs verbeux.
- **Infra** : image Docker complète, devDependencies en prod, CI sans cache.

### 2.4 Qualité et optimisation du code
- **Cohérence** : `var`/`let`/`const`, callbacks / promesses / `async` et CommonJS / ESM mélangés, nommage hétérogène, pas de linter.
- **Duplication** : fonction définie deux fois, copier-coller, route dupliquée, CSS dupliqué.
- **Rapidité** : `await` dans une boucle, DOM requêté dans une boucle, regex recompilées, mauvaise structure de données.
- **Robustesse et hygiène** : promesses sans `catch`, `catch` vides, `==`, variables globales implicites, code mort, `console.log`, fonctions trop longues.

### 2.5 Vie privée / RGPD
Collecte excessive, trackers sans consentement, polices ou CDN tiers (IP transmise), mentions légales absentes, données personnelles en clair (base, logs), pas de durée de conservation.

### 2.6 Maintenabilité / DevOps
README absent, pas de tests ou de CI, version de Node non fixée, configuration en dur, pas de `.env.example` ni de `.gitignore`, pas de healthcheck, de timeouts ou de migrations.

### 2.7 Bonnes pratiques web / SEO
HTML invalide, `doctype`/`charset`/`viewport` manquants, pas de `meta description`, liens cassés, mixed content, pas de responsive.

### 2.8 Bonus visés
- **Solutions** : diff avant/après, option `--fix`, références (RGAA, CWE, OWASP, RGESN), effort S/M/L, liste de quick wins.
- **Dashboard** : suivi des jobs, activation des checks, seuils, bouton « faux positif », historique et diff entre runs.
- **Local ou API** : modes `local` / `cloud` / `hybride`, coût et CO₂ de l'audit affichés.
- **Autres** : score A–E par axe, résumé exécutif, export SARIF, GitHub Action sur PR, mode incrémental, précision et rappel mesurés sur audit-00.

---

## 3. Ce que dit l'état de l'art

- **Outil statique + LLM juge** : c'est l'approche la plus éprouvée. L'analyse statique génère les candidats, le LLM trie les faux positifs. Chez Tencent, 94 à 98 % des faux positifs sont éliminés ; SAST-Genius affiche −91 % par rapport à Semgrep seul.
- **Agent seul (Claude Code, Codex)** : il trouve ce que les règles ratent, mais il est bruyant. Semgrep a mesuré 14 % de vrais positifs sur des applications web (2025, Sonnet 4). Il est aussi **non déterministe** : 3, 6 puis 11 constats sur trois runs du même code. Il faut donc plusieurs runs, puis une union et une vérification.
- **Hybride local + cloud (SRLabs, 2026)** : le cloud découpe la revue à partir des métadonnées, le local l'exécute sur le code, le cloud consolide. **Le découpage compte plus que la taille du modèle** (il double le nombre de constats), et **l'union de plusieurs modèles bat chaque modèle seul**. Les petits modèles se trompent sur la sévérité et déclarent « sécurisé » du code qui ne l'est pas.
- **Petits modèles** : quasi nuls pour localiser une faille à l'échelle d'un dépôt (F1 autour de 0,04 pour des modèles de 4 à 9B). Ils sont corrects sur une question fermée portant sur un seul fichier JS/HTML, où la frontière de confiance est visible.
- **Accessibilité** : le LLM complète les outils (87 % de détection sur des critères manuels), mais il est faible pour attribuer le bon critère WCAG.

**Conclusion pour nous** : outils déterministes d'abord, le 4B sur des tâches fermées, Claude pour planifier, traiter l'inter-fichiers, vérifier et consolider.

### Plusieurs modèles locaux ? Un modèle de décision ?
- **Non pour plusieurs LLM locaux** : la RAM est limitée, Ollama recharge à chaque bascule, et on n'aurait pas le temps de mesurer qui est bon où. On prend **un modèle local avec un prompt spécialisé par check**, plus éventuellement un petit modèle d'embeddings pour les doublons.
- **Non pour un LLM routeur** : on veut un **routeur en code**. Les règles fichier × check choisissent l'exécuteur, puis une **cascade** escalade vers Claude sur des signaux vérifiables :

| Signal | Escalade vers Claude si… |
|---|---|
| Format | JSON invalide deux fois |
| Preuve | l'extrait cité n'est pas à la ligne indiquée |
| Auto-cohérence | deux passes du 4B en désaccord |
| Confiance | `confidence < 0.7` |
| Sévérité | constat critique (toujours revérifié) |
| Nature | flux inter-fichiers, auth, IDOR, N+1, doublons → directement Claude |
| Taille | fichier trop long pour le 4B |

Le modèle est réglable par check dans `config.yaml`, ce qui laisse la porte ouverte à un second modèle local plus tard.

---

## 4. Architecture

```mermaid
flowchart LR
    R[Dépôt audité<br/>lecture seule] --> I[0 · Inventaire + statique<br/>regex, HTML, npm audit]
    I --> P[1 · Planificateur<br/>Claude, métadonnées seules]
    P --> E[2 · Exécuteurs locaux<br/>qwen3.5:4b, 1 fichier × 1 check]
    E --> C{Routeur / cascade<br/>code}
    C -- doute / critique / inter-fichiers --> A[3 · Analyste Claude<br/>IDOR, auth, N+1, doublons]
    C -- constats sûrs --> V[4 · Vérificateur<br/>preuve à la ligne + Claude]
    A --> V
    V --> K[5 · Consolidation<br/>dédoublonnage, union, score A–E]
    K --> O[Rapports<br/>MD, JSON, SARIF]
    E & A & V -.-> D[(events.jsonl)] -.-> DB[Dashboard]
```

Principes :
- **Une commande** : `python audit.py ../audit-finale --mode hybride` (modes `local`, `cloud`, `hybride`).
- **Le 4B ne fait que des tâches fermées** ; tout doute, tout constat critique et tout check inter-fichiers remonte à Claude.
- **Rien n'est rapporté sans preuve** : l'extrait cité doit exister à la ligne indiquée.
- **Sécurité de l'outil** : on ne lance jamais `npm install` ni le code audité ; les agents Claude sont limités à `Read,Grep,Glob`.

### Format d'un rapport
1. Résumé : nombre de constats par axe et par sévérité, score A–E, coût de l'audit (tokens local / cloud, temps).
2. Quick wins.
3. Une section par axe, triée de critique à mineur : fichier:ligne, extrait, problème, correction, références.

---

## 5. Base commune (tous, 11h15 → 12h00)

Objectif : à 12h00, `python audit.py ../audit-00` produit un `report.md` avec au moins un constat. Les contrats sont **figés** ensuite.

### Arborescence
```
audit-agent/
├── audit.py               # CLI
├── config.yaml            # checks activés, seuils, modèle par check
├── core/
│   ├── contracts.py       # Finding, Task, Check — FIGÉ à 12h
│   ├── inventory.py       # fichiers, exclusions (node_modules, dist, .git, binaires)
│   ├── events.py          # runs/<id>/events.jsonl
│   └── registry.py        # découverte automatique des checks
├── llm/                   # chemin A
├── checks/a11y/ green/    # chemin B
├── checks/secu/ quality/  # chemin C
├── verify/ report/ dashboard/   # chemin D
├── prompts/               # un prompt par check LLM
├── runs/                  # sorties brutes (non commitées)
└── reports/               # rapports livrés (commités)
```

### Contrats
**Finding**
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
- **Check** : `id`, `axis`, `applies_to` (glob), `kind` (`static` / `llm_local` / `llm_cloud`), `prompt` ou `run(files, ctx) -> list[Finding]`, `enabled`, `params`.
- **Task** : `id`, `check_id`, `files`, `hints`, `executor` (`local` / `claude`).
- **Interface LLM** : `ask(prompt, *, model, schema=None, files=[]) -> dict` (stub jusqu'à ce que le chemin A livre).
- **Événement** : `ts`, `run_id`, `stage`, `task_id`, `status`, `model`, `tokens_in`, `tokens_out`, `ms`.

### Répartition
- [ ] Squelette, `audit.py`, `config.yaml` : A
- [ ] `contracts.py`, `registry.py` : C
- [ ] `inventory.py` : B
- [ ] `events.py`, `report.md` minimal : D
- [ ] Cloner les 6 dépôts, vérifier `ollama ps` et `claude -p` : tous

---

## 6. Les 4 chemins parallèles (12h00 → 16h15)

| Chemin | Rôle | Dossiers possédés | Prêt à 13h30 |
|---|---|---|---|
| **A — Moteur** | LLM, planificateur, cascade | `llm/`, `audit.py`, `config.yaml` | `ask()` réel Ollama + Claude, mode hybride |
| **B — A11y + Green** | axes 1 et 3 | `checks/a11y/`, `checks/green/`, `prompts/a11y_*`, `prompts/green_*` | 8 checks sur audit-00 et 01 |
| **C — Sécu + Qualité** | axes 2, 4 et RGPD | `checks/secu/`, `checks/quality/`, `prompts/secu_*`, `prompts/quality_*` | 8 checks sur audit-00 et 02 |
| **D — Vérif + Rapport** | vérificateur, rapport, dashboard | `verify/`, `report/`, `dashboard/`, `README.md` | vérificateur + rapport final |

### A — Moteur LLM et orchestration
- [ ] `llm/ollama.py` : qwen3.5:4b en mode JSON, deux essais
- [ ] `llm/claude.py` : `claude -p` headless ou Agent SDK, outils `Read,Grep,Glob`
- [ ] Comptage des tokens et du temps dans `events.jsonl`
- [ ] Planificateur : métadonnées → liste de `Task`
- [ ] Routeur et cascade (signaux de la section 3)
- [ ] Parallélisme (2 tâches max sur Ollama), modes local / cloud / hybride

### B — Accessibilité et Green IT
- [ ] Statique a11y : `alt`, `label`, titres, `lang`, `outline:none`, `onclick` sur `div`, `tabindex`, viewport
- [ ] Contraste : couples couleur/fond du CSS et ratio WCAG
- [ ] Prompts locaux : pertinence d'un `alt`, liens génériques, nom accessible
- [ ] Statique green : poids, formats, lazy-loading, polices et tiers, `dist/`, minification
- [ ] Dépendances obèses : présence et nombre d'usages réels
- [ ] Prompts Claude : requêtes répétées, polling, N+1, boucles ; nginx gzip et cache

### C — Sécurité, qualité, RGPD
- [ ] Secrets : regex, `.env`, `git log -p`
- [ ] `npm audit --package-lock-only --json`, versions, paquets dépréciés
- [ ] Patterns d'injection : SQL, `exec`, `eval`, `innerHTML`, `<%-`, `fs`
- [ ] Config : CORS, `helmet`, cookies, `autoindex`, Docker root, permissions de la CI
- [ ] Prompts Claude inter-fichiers : IDOR, auth, validation, hash
- [ ] Qualité (doublons, `var`, `==`, `await` en boucle, `catch` vides) et RGPD

### D — Vérification, rapport, dashboard
- [ ] Vérificateur de preuve : `evidence` à `line` ± 3, sinon rejeté
- [ ] Vérificateur Claude : critiques et majeurs, recalibrage de la sévérité
- [ ] Dédoublonnage et union de deux runs
- [ ] Rapport MD (résumé, A–E, quick wins, axes), JSON, SARIF
- [ ] Vérité terrain audit-00, précision et rappel dans le README
- [ ] Dashboard FastAPI : jobs, activation des checks, coût local / cloud

---

## 7. Planning

| Heure | Phase | Jalon de fin |
|---|---|---|
| 11h15 – 12h00 | Base commune, tous | **M0** : `audit.py ../audit-00` produit un `report.md` |
| 12h00 – 13h30 | Chemins A, B, C, D en parallèle | **M1** : pipeline hybride, 3 axes, sur audit-00 et 01 |
| 13h30 – 15h00 | Intégration, tests 01 / 02 / 04, vérité terrain | **M2** : premiers rapports sur audit-finale et audit-05 |
| 15h00 – 16h15 | Chacun relit son axe, corrige les prompts, 2 runs puis union | **M3** : runs finaux lancés |
| 16h15 – 16h30 | Gel : rapports commités, README avec métriques | vérification sur GitHub |
| **17h00** | **Le jury lit le dernier commit** | |

Si un jalon glisse de plus de 20 min, on coupe du périmètre (le dashboard d'abord), **jamais la relecture des rapports évalués**.

---

## 8. Règles d'équipe

- **Branches** : `track-a-moteur`, `track-b-a11y-green`, `track-c-secu-quality`, `track-d-report`. Merge dans `main` à chaque jalon, et dès qu'un check marche.
- **`main` tourne toujours** : `python audit.py ../audit-00` passe avant chaque merge.
- **Contrats figés** à 12h00 : un nouveau champ doit être optionnel et annoncé ; aucun renommage.
- **Chacun ses dossiers** : checks découverts automatiquement, pas de registre central à éditer.
- **Jamais** de `npm install` ni d'exécution du code audité ; agents en lecture seule.
- **Clé API** dans `.env` (gitignoré). Un outil d'audit qui commite une clé, ça la fiche mal.
- **Versionnés** : `reports/*` oui, `runs/` non.
