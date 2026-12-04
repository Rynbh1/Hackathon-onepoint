"""Rapport Markdown — chemin D.

Signature FIGÉE : render(findings, meta) -> str, meta = {"repo", "run_id", "mode"}
(+ "memory" optionnel : évolution depuis le dernier audit, calculée par memory.Memory.commit).

Structure : résumé exécutif, tableau axe × sévérité avec score A–E, quick wins, une section par
axe triée de critique à mineur, puis méthode et coût de l'audit (lus dans events.jsonl).

Effet de bord : si runs/<run_id>/ existe, render() y écrit aussi report.json et report.sarif.
Re-générer un run : python -m report runs/<run_id> [--out reports/x.md]
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime

from core import events
from core.contracts import AXES, SEVERITIES

from .exports import to_json, to_sarif
from .scoring import GRADE_TEXT, cost, effort, grade

ICON = {"critique": "🔴", "majeure": "🟠", "mineure": "🟡"}
SOURCE = {"static": "analyse statique", "local": "qwen local", "claude": "Claude"}
MAX_PER_GROUP = 8      # occurrences détaillées par groupe, les suivantes en liste courte
MAX_QUICK_WINS = 10


def _code(text: str) -> str:
    """Code inline sûr même si l'extrait contient des backticks."""
    text = (text or "").strip().replace("\n", " ")
    if len(text) > 160:
        text = text[:157] + "…"
    run = max((len(r) for r in _runs(text)), default=0)
    fence = "`" * (run + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}" if text else ""


def _runs(text: str) -> list[str]:
    out, cur = [], ""
    for ch in text:
        if ch == "`":
            cur += ch
        elif cur:
            out.append(cur)
            cur = ""
    return out + ([cur] if cur else [])


def _n(k: int, word: str) -> str:
    """5 constats, 1 constat."""
    return f"{k} {word}{'s' if k > 1 else ''}"


def _loc(f) -> str:
    return f"{f.file}:{f.line}" if f.line else f.file


# Ordre de lecture : ce qui expose les utilisateurs d'abord.
AXIS_PRIORITY = ["securite", "rgpd", "a11y", "qualite", "green", "devops", "web"]


def _sort_key(f):
    rank = AXIS_PRIORITY.index(f.axis) if f.axis in AXIS_PRIORITY else len(AXIS_PRIORITY)
    return (SEVERITIES.index(f.severity), rank, f.file, f.line or 0)


# Certains checks ajoutent « — importance 3/5 » ou « — correction 2/5 : rapide… » à leurs textes :
# le rapport porte déjà sévérité et effort, on retire ces suffixes à l'affichage.
_SUFFIX = re.compile(r"\s*[—-]\s*(importance|correction)\s*\d\s*/\s*5\b.*$", re.IGNORECASE)


def _clean(text: str) -> str:
    return _SUFFIX.sub("", text or "").strip()


def clean_findings(findings: list) -> list:
    """Copies des constats avec problem / fix nettoyés (les originaux ne sont pas modifiés)."""
    return [replace(f, problem=_clean(f.problem), fix=_clean(f.fix)) for f in findings]


def _summary(kept: list, checked: set = frozenset()) -> dict:
    by_axis = {}
    for axis in AXES:
        items = [f for f in kept if f.axis == axis]
        letter, penalty = grade(items)
        by_axis[axis] = {"grade": letter, "penalty": penalty,
                         **{s: sum(f.severity == s for f in items) for s in SEVERITIES}}
    letter, penalty = grade(kept)
    audited = [v["grade"] for a, v in by_axis.items() if v["penalty"] or a in checked]
    if audited:  # moyenne des notes d'axe, arrondie vers le pire
        letter = "ABCDE"[-(-sum("ABCDE".index(g) for g in audited) // len(audited))]
    return {"grade": letter, "penalty": penalty, "total": len(kept),
            **{s: sum(f.severity == s for f in kept) for s in SEVERITIES}, "axes": by_axis}


def _executive(kept: list, summary: dict) -> list[str]:
    if not kept:
        return ["Aucun constat vérifié sur ce dépôt."]
    worst = [a for a, v in summary["axes"].items() if v["grade"] in "DE"]
    crit = sorted((f for f in kept if f.severity == "critique"), key=_sort_key)
    lines = [
        f"**Note globale : {summary['grade']}.** {_n(summary['total'], 'constat')} vérifié"
        f"{'s' if summary['total'] > 1 else ''} : {_n(summary['critique'], 'critique')}, "
        f"{_n(summary['majeure'], 'majeur')}, {_n(summary['mineure'], 'mineur')}.",
    ]
    if worst:
        lines.append("Axes prioritaires : " + ", ".join(
            f"{AXES[a]} ({summary['axes'][a]['grade']})" for a in worst) + ".")
    if crit:
        lines += ["", "À corriger avant toute mise en ligne :"]
        seen = set()
        for f in crit:
            if f.problem in seen:
                continue
            seen.add(f.problem)
            lines.append(f"- {ICON['critique']} {f.problem} — `{_loc(f)}`")
            if len(seen) == 5:
                break
    return lines


def _quick_wins(kept: list) -> list[str]:
    wins = sorted((f for f in kept if effort(f) == "S" and f.severity != "mineure"), key=_sort_key)
    if not wins:
        return []
    out = ["## Quick wins", "",
           "Corrections de moins d'une heure (effort S) sur des constats critiques ou majeurs.", "",
           "| | Où | Problème | Correction |", "|---|---|---|---|"]
    seen = set()
    for f in wins:
        if (f.check_id, f.problem) in seen:  # un seul exemple par type de problème
            continue
        seen.add((f.check_id, f.problem))
        cell = lambda s: (s or "").replace("|", "\\|").replace("\n", " ")  # noqa: E731
        out.append(f"| {ICON[f.severity]} | `{_loc(f)}` | {cell(f.problem)} | {cell(f.fix)} |")
        if len(seen) == MAX_QUICK_WINS:
            break
    return out + [""]


def _finding(f) -> list[str]:
    refs = f" · {', '.join(f.refs)}" if f.refs else ""
    meta = f"effort {effort(f)} · {SOURCE.get(f.source, f.source)}"
    if f.confidence < 1:
        meta += f" · confiance {f.confidence:.0%}"
    out = [f"- {ICON[f.severity]} **{f.severity}** `{_loc(f)}` — {f.problem}"]
    if f.evidence and f.line:
        out.append(f"  - Extrait : {_code(f.evidence)}")
    out.append(f"  - Correction : {f.fix}")
    out.append(f"  - <sub>{meta}{refs}</sub>")
    return out


def _group(fs: list) -> list[str]:
    """Plusieurs occurrences du même problème : problème et correction une seule fois."""
    f0 = fs[0]
    refs = f" · {', '.join(f0.refs)}" if f0.refs else ""
    out = [f"- {ICON[f0.severity]} **{f0.severity}** — {f0.problem} ({len(fs)} occurrences)"]
    for f in fs[:MAX_PER_GROUP]:
        ev = f" : {_code(f.evidence)}" if f.evidence and f.line else ""
        out.append(f"  - `{_loc(f)}`{ev}")
    if len(fs) > MAX_PER_GROUP:
        out.append("  - … et aussi " + ", ".join(f"`{_loc(f)}`" for f in fs[MAX_PER_GROUP:]))
    out.append(f"  - Correction : {f0.fix}")
    out.append(f"  - <sub>effort {effort(f0)} · {SOURCE.get(f0.source, f0.source)}{refs}</sub>")
    return out


def _axis_section(axis: str, items: list) -> list[str]:
    letter, _ = grade(items)
    out = [f"## {AXES[axis]} — note {letter}", ""]
    groups = defaultdict(list)  # même check + même problème : regroupés
    for f in sorted(items, key=_sort_key):
        groups[(f.severity, f.check_id, f.problem)].append(f)
    for (_sev, _cid, _p), fs in sorted(groups.items(),
                                       key=lambda kv: (SEVERITIES.index(kv[0][0]), -len(kv[1]))):
        if len(fs) > 2:
            out += _group(fs)
        else:
            for f in fs:
                out += _finding(f)
    return out + [""]


def _method(findings: list, meta: dict, c: dict) -> list[str]:
    v = c.get("verify") or {}
    rejected = sum(f.status == "rejected" for f in findings)
    by_source = Counter(f.source for f in findings if f.status != "rejected")
    reviewers = [f"`{n}`" for n, m in c["models"].items() if "vérification" in m["tasks"]]
    reviewer = ", ".join(reviewers) or "Claude"
    out = ["## Méthode et coût de l'audit", "",
           f"- Run `{meta.get('run_id', '?')}`, mode `{meta.get('mode', '?')}`, "
           + (f"union de {c['runs']} runs, " if c.get("runs", 1) > 1 else "")
           + 
           f"{_n(c['checks'], 'check')} exécuté{'s' if c['checks'] > 1 else ''}" + (f" ({c['check_errors']} en erreur)" if c["check_errors"] else "")
           + (f", {c['seconds']} s" if c["seconds"] else "") + ".",
           *([f"- Planificateur ({c['plan'].get('source')}) : {c['plan'].get('n_tasks') or 0} tâche(s) LLM "
               f"sur {c['plan'].get('n_files') or 0} fichier(s)"
               + (f", {c['cascade']} escalade(s) du modèle local vers Claude." if c["cascade"] else ".")]
             if c["plan"].get("n_tasks") or c["cascade"] else []),
           "- Sources des constats retenus : " + (", ".join(
               f"{SOURCE.get(s, s)} {n}" for s, n in by_source.most_common()) or "aucun") + ".",
           f"- Vérification : chaque extrait cité est recherché à sa ligne (± 3) ; "
           f"{_n(v.get('proof_rejected') or 0, 'constat')} rejeté(s) faute de preuve, "
           f"{_n(v.get('duplicates') or 0, 'doublon')} fusionné(s), {v.get('reviewed') or 0} revu(s) par {reviewer} "
           f"dont {v.get('claude_rejected') or 0} écarté(s) comme faux positif(s)"
           + (f" ({rejected} rejetés au total)." if rejected else "."),
           ]
    mem = meta.get("memory") or {}
    if mem.get("answers_recalled") or mem.get("answers_stored"):
        out.append(f"- Mémoire : {mem.get('answers_recalled', 0)} réponse(s) LLM reprise(s) d'un audit précédent "
                   f"(fichiers inchangés, aucun appel), {mem.get('answers_stored', 0)} nouvelle(s) mémorisée(s).")
    if c["models"]:
        fmt = lambda n: f"{n:,}".replace(",", " ")  # noqa: E731
        out += ["", "| Modèle | Exécution | Rôle | Appels | Tokens entrée | Tokens sortie | Temps | Coût |",
                "|---|---|---|:-:|--:|--:|--:|--:|"]
        for name, m in sorted(c["models"].items(), key=lambda kv: (kv[1]["side"] != "local", kv[0])):
            where = "local (Ollama)" if m["side"] == "local" else "cloud (Claude)"
            err = f" ({m['errors']} en échec)" if m["errors"] else ""
            usd = f"{m['usd']:.3f} $" if m["usd"] else ("0 $" if m["side"] == "local" else "—")
            out.append(f"| `{name}` | {where} | {', '.join(sorted(m['tasks']))} | {m['calls']}{err} | "
                       f"{fmt(m['tokens_in'])} | {fmt(m['tokens_out'])} | {m['ms'] // 1000} s | {usd} |")
        out.append("")
        extra = f"coût API ≈ {c['usd']:.2f} $ · " if c["usd"] else ""
        out.append(f"- {extra}empreinte estimée ≈ {c['co2_g']} g CO₂e (hypothèses dans `report/scoring.py`).")
    out += [f"- Score : {GRADE_TEXT}",
            "- Note globale : moyenne des notes des axes audités, arrondie vers la moins bonne.",
            "- Effort : S = moins d'une heure, M = une demi-journée, L = chantier de plusieurs jours."]
    return out


def _evolution(kept: list, diff: dict) -> list[str]:
    """Ce qui a changé depuis le dernier audit du même dépôt (mémoire persistante, memory/)."""
    if not diff or not diff.get("previous_run"):
        return []
    from memory import fingerprint  # import local : le rapport reste utilisable sans mémoire
    new_fps = set(diff.get("new_fps") or [])
    new = sorted((f for f in kept if fingerprint(f) in new_fps), key=_sort_key)
    n_new, n_res, n_kept = diff.get("new", 0), diff.get("resolved", 0), diff.get("persistent", 0)
    out = ["## Évolution depuis le dernier audit", "",
           f"Comparé au run `{diff['previous_run']}` ({diff.get('previous_ts', '')[:16].replace('T', ' ')} UTC) : "
           f"**{n_new} nouveau{'x' if n_new > 1 else ''}**, **{n_res} corrigé{'s' if n_res > 1 else ''}**, "
           f"{n_kept} toujours présent{'s' if n_kept > 1 else ''}.", ""]
    if new:
        out += ["Nouveaux :", ""]
        out += [f"- {ICON[f.severity]} {f.problem} — `{_loc(f)}`" for f in new[:MAX_QUICK_WINS]]
        if len(new) > MAX_QUICK_WINS:
            out.append(f"- … et {len(new) - MAX_QUICK_WINS} autres")
        out.append("")
    gone = diff.get("resolved_list") or []
    if gone:
        out += ["Corrigés (le check est repassé et ne les trouve plus) :", ""]
        out += [f"- ~~{_clean(g['problem'])}~~ — `{g['file']}" + (f":{g['line']}" if g.get("line") else "") + "`"
                for g in gone]
        if n_res > len(gone):
            out.append(f"- … et {n_res - len(gone)} autres")
        out.append("")
    return out


def summarize(findings: list, run_id: str = "") -> dict:
    return _summary([f for f in findings if f.status != "rejected"], cost(run_id)["axes_checked"])


def render(findings: list, meta: dict) -> str:
    """meta : {"repo", "run_id", "mode"}. Les constats "rejected" sont ignorés."""
    findings = clean_findings(findings)
    kept = [f for f in findings if f.status != "rejected"]
    c = cost(meta.get("run_id", ""))
    summary = _summary(kept, c["axes_checked"])
    date = meta.get("date") or f"{datetime.now():%d/%m/%Y %H:%M}"

    out = [f"# Rapport d'audit — {meta['repo']}", "",
           f"<sub>{date} · run `{meta.get('run_id', '?')}` · mode `{meta.get('mode', '?')}` · "
           f"{_n(len(kept), 'constat')} · note {summary['grade']}"
           + (f" · modèles {', '.join(f'`{m}`' for m in c['models'])}" if c["models"] else " · analyse statique seule")
           + "</sub>", "",
           "## Résumé", ""]
    out += _executive(kept, summary) + [""]
    out += ["| Axe | Note | 🔴 critique | 🟠 majeure | 🟡 mineure | Total |", "|---|:-:|:-:|:-:|:-:|:-:|"]
    checked = c["axes_checked"]
    for axis, label in AXES.items():
        a = summary["axes"][axis]
        total = sum(a[s] for s in SEVERITIES)
        if not total and checked and axis not in checked:
            out.append(f"| {label} | — | " + " | ".join("·" for _ in SEVERITIES) + " | non audité |")
            continue
        out.append(f"| {label} | **{a['grade']}** | " + " | ".join(str(a[s]) for s in SEVERITIES)
                   + f" | {total} |")
    out.append(f"| **Total** | **{summary['grade']}** | " + " | ".join(
        f"**{summary[s]}**" for s in SEVERITIES) + f" | **{summary['total']}** |")
    out.append("")
    out += _quick_wins(kept)
    out += _evolution(kept, meta.get("memory") or {})
    for axis in AXES:
        items = [f for f in kept if f.axis == axis]
        if items:
            out += _axis_section(axis, items)
    out += _method(findings, meta, c)
    md = "\n".join(out) + "\n"

    run_dir = events.RUNS_DIR / meta.get("run_id", "")
    if meta.get("run_id") and run_dir.is_dir():
        (run_dir / "report.json").write_text(to_json(findings, meta, summary), encoding="utf-8")
        (run_dir / "report.sarif").write_text(to_sarif(findings, meta), encoding="utf-8")
    return md
