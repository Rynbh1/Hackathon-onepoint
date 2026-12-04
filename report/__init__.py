"""Rapport Markdown — chemin D.

Signature FIGÉE ; version minimale à enrichir (score A-E, quick wins, coût, JSON, SARIF).
Le coût et les temps se lisent dans runs/<run_id>/events.jsonl (core.events.RUNS_DIR).
"""
from __future__ import annotations

from collections import Counter

from core.contracts import AXES, SEVERITIES


def render(findings: list, meta: dict) -> str:
    """meta : {"repo", "run_id", "mode"}. Les constats "rejected" sont ignorés."""
    kept = [f for f in findings if f.status != "rejected"]
    count = Counter((f.axis, f.severity) for f in kept)
    out = [
        f"# Rapport d'audit — {meta['repo']}", "",
        f"Run `{meta['run_id']}` · mode `{meta['mode']}` · {len(kept)} constats", "",
        "| Axe | " + " | ".join(SEVERITIES) + " |",
        "|---|" + "---|" * len(SEVERITIES),
    ]
    out += [f"| {label} | " + " | ".join(str(count[axis, s]) for s in SEVERITIES) + " |"
            for axis, label in AXES.items()]
    for axis, label in AXES.items():
        items = sorted((f for f in kept if f.axis == axis),
                       key=lambda f: (SEVERITIES.index(f.severity), f.file, f.line or 0))
        if not items:
            continue
        out += ["", f"## {label}", ""]
        for f in items:
            loc = f"{f.file}:{f.line}" if f.line else f.file
            refs = f" ({', '.join(f.refs)})" if f.refs else ""
            out += [
                f"- **{f.severity}** `{loc}` — {f.problem}",
                f"  - Extrait : `` {f.evidence} ``",  # double backtick : l'extrait peut en contenir
                f"  - Correction : {f.fix}{refs}",
            ]
    return "\n".join(out) + "\n"
