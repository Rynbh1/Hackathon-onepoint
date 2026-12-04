"""Vérification des constats — chemin D.

Signature FIGÉE : verify(findings, ctx) -> list[Finding].

Trois étapes, dans cet ordre :
1. preuve   : l'`evidence` doit exister à `line` ± 3 (ligne recalée si besoin), sinon "rejected" ;
2. doublons : même (fichier, ligne, check) -> un seul constat (le plus sûr, refs fusionnées) ;
3. Claude   : relit les critiques (et les majeurs incertains ou issus d'un LLM), confirme,
              recalibre la sévérité ou rejette. Désactivé en mode `local`.

Les constats rejetés restent dans la liste (status="rejected") : le rapport les ignore,
le dashboard et les métriques s'en servent. Chaque décision est tracée dans events.jsonl.

Réglages optionnels dans config.yaml (valeurs par défaut ci-dessous) :
    verify: {window: 3, claude_review: true, review_majeure_below: 0.9, max_reviews: 60}
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor

from core.contracts import SEVERITIES, Finding

DEFAULTS = {
    "window": 3,                  # tolérance sur le numéro de ligne
    "claude_review": True,        # revue Claude (hors mode local)
    "review_majeure_below": 0.9,  # majeurs revus si confiance < seuil ou source LLM
    "max_reviews": 60,            # garde-fou coût : nombre max de constats envoyés à Claude
    "workers": 4,
    # Barème : critique = exploitable, fuite de données ou parcours bloqué. Un défaut Green IT
    # n'est jamais l'un des trois : il plafonne à majeure, quoi qu'en dise le check ou le LLM.
    "max_severity": {"green": "majeure"},
}


def cap_severity(findings: list, caps: dict) -> int:
    """Applique le plafond de sévérité par axe. Renvoie le nombre de constats abaissés."""
    n = 0
    for f in findings:
        cap = caps.get(f.axis)
        if cap in SEVERITIES and SEVERITIES.index(f.severity) < SEVERITIES.index(cap):
            f.severity = cap
            n += 1
    return n

_WS = re.compile(r"\s+")
_ELLIPSIS = ("…", "...")


def _norm(s: str) -> str:
    """Compare sans tenir compte des espaces (indentation, tabulations, CRLF)."""
    return _WS.sub("", s or "")


def _evidence_key(evidence: str) -> str:
    """Première ligne non vide de l'extrait, sans « … » final (extraits tronqués par les checks)."""
    first = next((l for l in (evidence or "").splitlines() if l.strip()), "")
    first = first.strip()
    # le numéro de ligne recopié par un LLM (« 12: foo ») n'est pas une preuve valide mais
    # on tolère qu'il ait été laissé : on l'enlève avant de comparer
    first = re.sub(r"^\d+\s*:\s", "", first)
    for e in _ELLIPSIS:
        if first.endswith(e):
            first = first[: -len(e)]
    return _norm(first)


def _matches(ev: str, line_text: str) -> bool:
    lt = _norm(line_text)
    if not ev or not lt:
        return False
    # l'extrait est (une partie de) la ligne ; ou la ligne est une partie d'un extrait plus long
    return ev in lt or (len(lt) >= 8 and lt in ev)


def check_evidence(f: Finding, lines: list[str] | None, window: int) -> tuple[bool, str]:
    """(valide, raison). Recale f.line sur la ligne la plus proche qui contient l'extrait."""
    if lines is None:
        return False, "fichier introuvable dans le dépôt"
    if f.line is None:
        return True, "constat au niveau du fichier"
    if not isinstance(f.line, int) or f.line < 1:
        return False, f"numéro de ligne invalide : {f.line!r}"
    ev = _evidence_key(f.evidence)
    if not ev:
        return False, "extrait vide"
    # ordre : ligne exacte, puis ±1, ±2, ±3
    for d in [0] + [s * k for k in range(1, window + 1) for s in (-1, 1)]:
        n = f.line + d
        if 1 <= n <= len(lines) and _matches(ev, lines[n - 1]):
            if d:
                f.line = n
                return True, f"ligne recalée de {d:+d}"
            return True, "extrait trouvé à la ligne"
    return False, f"extrait absent des lignes {max(1, f.line - window)}-{f.line + window}"


def dedupe(findings: list[Finding]) -> list[Finding]:
    """Un constat par (fichier, ligne, check). Garde le plus sûr ; fusionne les refs."""
    best: dict[tuple, Finding] = {}
    order: list[tuple] = []
    for f in findings:
        k = (f.file, f.line, f.check_id)
        cur = best.get(k)
        if cur is None:
            best[k] = f
            order.append(k)
            continue
        refs = list(dict.fromkeys(cur.refs + f.refs))
        rank = lambda x: (x.status == "verified", x.confidence, -SEVERITIES.index(x.severity))  # noqa: E731
        if rank(f) > rank(cur):
            best[k] = f
        best[k].refs = refs
    return [best[k] for k in order]


# --------------------------------------------------------------------------- revue Claude

REVIEW_PROMPT = """Tu es un auditeur senior ({axis}). Un outil automatique a produit le constat ci-dessous.
Ta tâche : dire s'il est réel dans ce code, et avec quelle sévérité.

Barème de l'équipe (à appliquer tel quel, il prime sur ton propre jugement) :
- critique = exploitable à distance, fuite de données, parcours bloqué. Ex. : injection SQL ou de
  commande, XSS sur une donnée utilisateur (`<%-`, `innerHTML`), secret ou clé API en dur dans le code,
  `.env` commité, route admin sans auth, mot de passe en clair ou en MD5, formulaire inutilisable au clavier.
- majeure = défaut réel à corriger avant la mise en production. Ex. : CORS `*`, pas de `helmet`, cookie
  sans `HttpOnly`, image sans `alt`, champ sans `label`, contraste sous 4,5:1, `outline:none`, `dist/` ou
  `node_modules` commité, image de plus de 500 Ko, requête N+1, CVE non critique.
- mineure = hygiène, impact faible. Ex. : `var`, `==`, `console.log` oublié, police TTF, `meta description` absente.
Si le constat correspond à un exemple du barème, garde la sévérité de l'exemple.

Constat : [{severity}] {problem}
Fichier : {file}, ligne {line}
Extrait cité : {evidence}
Correction proposée : {fix}

Code autour (chaque ligne commence par son numéro) :
{context}

Si ce contexte ne suffit pas (donnée venant d'un autre fichier, middleware, configuration),
ouvre les fichiers utiles du dépôt avec Read, Grep ou Glob avant de trancher.

Réponds UNIQUEMENT avec ce JSON :
{{"real": true, "severity": "critique | majeure | mineure", "reason": "une phrase en français"}}
"real": false si c'est un faux positif (code mort, donnée non contrôlable par l'utilisateur, déjà protégé…)."""

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "real": {"type": "boolean"},
        "severity": {"type": "string", "enum": list(SEVERITIES)},
        "reason": {"type": "string"},
    },
    "required": ["real", "severity", "reason"],
}


def _needs_review(f: Finding, cfg: dict) -> bool:
    if f.status == "rejected":
        return False
    if f.severity == "critique":
        return True  # toujours revérifié (PROJET.md §3)
    if f.severity == "majeure":
        return f.source != "static" or f.confidence < cfg["review_majeure_below"]
    return f.confidence < 0.7  # mineur douteux


def _context(lines: list[str], line: int | None, radius: int = 15) -> str:
    if line is None:
        lo, hi = 1, min(len(lines), 2 * radius)
    else:
        lo, hi = max(1, line - radius), min(len(lines), line + radius)
    return "\n".join(f"{i}: {lines[i - 1]}" for i in range(lo, hi + 1))


def _review(f: Finding, lines: list[str], ctx, model: str) -> None:
    prompt = REVIEW_PROMPT.format(
        axis=f.axis, severity=f.severity, problem=f.problem, file=f.file, line=f.line or "-",
        evidence=f.evidence, fix=f.fix, context=_context(lines, f.line))
    t = time.monotonic()
    try:
        ans = ctx.ask(prompt, model=model, schema=REVIEW_SCHEMA, files=[f.file],
                      task_id=f"verify:{f.check_id}") or {}
    except Exception as e:  # LLMError (déjà tracée par llm.ask) : le constat est gardé tel quel
        ctx.emit(ctx.run_id, "verify_claude", f.check_id, "error", file=f.file,
                 line=f.line, error=repr(e))
        return
    ms = int((time.monotonic() - t) * 1000)
    if "real" not in ans:  # stub du chemin A, ou réponse inexploitable : on ne tranche pas
        ctx.emit(ctx.run_id, "verify_claude", f.check_id, "skipped", duration_ms=ms,
                 file=f.file, line=f.line)
        return
    before = f.severity
    if not ans.get("real"):
        f.status = "rejected"
        decision = "rejected"
    else:
        if ans.get("severity") in SEVERITIES:
            f.severity = ans["severity"]
        f.confidence = max(f.confidence, 0.9)
        f.status = "verified"
        decision = "confirmed" if f.severity == before else "recalibrated"
    ctx.emit(ctx.run_id, "verify_claude", f.check_id, decision, duration_ms=ms, reviewer=model,
             file=f.file, line=f.line, severity_before=before, severity_after=f.severity,
             reason=str(ans.get("reason", ""))[:300])


# --------------------------------------------------------------------------- point d'entrée

def verify(findings: list, ctx) -> list:
    cfg = {**DEFAULTS, **((ctx.config or {}).get("verify") or {})}
    cache: dict[str, list[str] | None] = {}

    def lines_of(rel: str) -> list[str] | None:
        if rel not in cache:
            p = ctx.repo / rel
            cache[rel] = (p.read_text(encoding="utf-8", errors="replace").split("\n")
                          if rel and p.is_file() else None)
        return cache[rel]

    stats = {"in": len(findings), "proof_rejected": 0, "duplicates": 0}

    # 1. preuve
    for f in findings:
        f.file = (f.file or "").replace("\\", "/")
        while f.file.startswith("./"):  # pas lstrip : ".env" doit rester ".env"
            f.file = f.file[2:]
        ok, why = check_evidence(f, lines_of(f.file), cfg["window"])
        if ok:
            if f.status == "candidate":
                f.status = "verified"
        else:
            f.status = "rejected"
            stats["proof_rejected"] += 1
            ctx.emit(ctx.run_id, "verify_proof", f.check_id, "rejected", file=f.file,
                     line=f.line, reason=why, evidence=(f.evidence or "")[:200])

    # 2. doublons (les rejetés ne sont pas fusionnés avec les valides)
    kept = [f for f in findings if f.status != "rejected"]
    rejected = [f for f in findings if f.status == "rejected"]
    deduped = dedupe(kept)
    stats["duplicates"] = len(kept) - len(deduped)

    # 3. revue Claude
    reviewed = 0
    if cfg["claude_review"] and ctx.mode != "local":
        model = ((ctx.config or {}).get("models") or {}).get("cloud", "sonnet")
        todo = [f for f in deduped if _needs_review(f, cfg)]
        todo.sort(key=lambda f: (SEVERITIES.index(f.severity), f.confidence))
        todo = todo[: cfg["max_reviews"]]
        reviewed = len(todo)
        with ThreadPoolExecutor(max_workers=cfg["workers"]) as pool:
            list(pool.map(lambda f: _review(f, lines_of(f.file) or [], ctx, model), todo))

    stats["capped"] = cap_severity(deduped, cfg["max_severity"])
    out = deduped + rejected
    stats.update(reviewed=reviewed, claude_rejected=sum(
        1 for f in deduped if f.status == "rejected"),
        out=sum(1 for f in out if f.status != "rejected"))
    ctx.emit(ctx.run_id, "verify", status="ok", **stats)
    return out
