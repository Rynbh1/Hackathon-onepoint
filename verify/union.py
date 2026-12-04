"""Union de plusieurs runs du même dépôt (les LLM ne sont pas déterministes).

python -m verify.union runs/<run1> runs/<run2> [--repo ../audit-finale] --out reports/audit-finale.md

- garde tout constat non rejeté d'au moins un run ;
- dédoublonne par (fichier, ligne, check) puis par (fichier, check, extrait) : un même
  constat recalé d'une ligne dans un autre run n'apparaît qu'une fois ;
- un constat trouvé par plusieurs runs voit sa confiance remonter ;
- écarte les constats marqués « faux positif » dans le dashboard (runs/<id>/feedback.json) ;
- avec --repo, revérifie la preuve de chaque constat sur le dépôt.
Écrit <out>.md, <out>.json et <out>.sarif, plus un dossier runs/<union_id>/.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from core import events
from core.contracts import Finding

from . import DEFAULTS, _norm, cap_severity, check_evidence, dedupe


def feedback_fp(run_dir: Path) -> set[str]:
    p = run_dir / "feedback.json"
    if not p.is_file():
        return set()
    data = json.loads(p.read_text(encoding="utf-8"))
    return {fid for fid, v in data.items() if v.get("false_positive")}


def union(run_dirs: list[Path], repo: Path | None = None) -> list[Finding]:
    pool: list[Finding] = []
    seen_in: Counter = Counter()
    for rd in run_dirs:
        fps = feedback_fp(rd)
        for d in json.loads((rd / "findings.json").read_text(encoding="utf-8")):
            f = Finding(**d)
            if f.status == "rejected" or f.id in fps:
                continue
            seen_in[(f.file, f.check_id, _norm(f.evidence))] += 1
            pool.append(f)
    if repo:
        for f in pool:
            p = repo / f.file
            lines = p.read_text(encoding="utf-8", errors="replace").split("\n") if p.is_file() else None
            ok, _ = check_evidence(f, lines, 3)
            if not ok:
                f.status = "rejected"
        pool = [f for f in pool if f.status != "rejected"]
    out, keys = [], set()
    for f in dedupe(pool):
        k = (f.file, f.check_id, _norm(f.evidence))
        if k in keys:
            continue
        keys.add(k)
        if seen_in[k] > 1:  # retrouvé par plusieurs runs : plus sûr
            f.confidence = min(1.0, round(f.confidence + 0.15 * (seen_in[k] - 1), 2))
        out.append(f)
    cap_severity(out, DEFAULTS["max_severity"])  # runs produits avant l'ajout du plafond
    n = Counter()
    for f in out:
        n[f.check_id] += 1
        f.id = f"{f.check_id}-{n[f.check_id]:04d}"
    return out


def main(argv=None) -> None:
    from report.__main__ import run_meta, write_outputs

    p = argparse.ArgumentParser(description="Union de plusieurs runs")
    p.add_argument("runs", nargs="+", type=Path)
    p.add_argument("--repo", type=Path, help="dépôt audité, pour revérifier les preuves")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)

    findings = union(a.runs, a.repo.resolve() if a.repo else None)
    base = run_meta(a.runs[0])
    modes = sorted({run_meta(r)["mode"] for r in a.runs})
    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{base['repo']}-union"
    rd = events.RUNS_DIR / run_id
    rd.mkdir(parents=True, exist_ok=True)
    # events : concaténation des runs sources -> le coût du rapport est celui de tous les runs
    with (rd / "events.jsonl").open("w", encoding="utf-8") as out:
        for r in a.runs:
            ev = r / "events.jsonl"
            if ev.is_file():
                out.write(ev.read_text(encoding="utf-8"))
    events.emit(run_id, "union", sources=[r.name for r in a.runs], n_findings=len(findings))
    (rd / "findings.json").write_text(json.dumps([f.to_dict() for f in findings],
                                                 ensure_ascii=False, indent=2), encoding="utf-8")
    meta = {"repo": base["repo"], "run_id": run_id, "mode": "+".join(modes),
            "sources": [r.name for r in a.runs]}
    md = write_outputs(findings, meta, a.out)
    (rd / "report.md").write_text(md, encoding="utf-8")
    print(f"union de {len(a.runs)} runs : {len(findings)} constats -> {a.out}")


if __name__ == "__main__":
    main()
