"""Re-générer le rapport d'un run sans relancer l'audit.

python -m report runs/<run_id> [--out reports/audit-finale.md]
Écrit aussi <out>.json et <out>.sarif à côté de --out.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.contracts import Finding

from . import render
from .exports import to_json, to_sarif


def load_findings(run_dir: Path) -> list[Finding]:
    data = json.loads((run_dir / "findings.json").read_text(encoding="utf-8"))
    return [Finding(**d) for d in data]


def run_meta(run_dir: Path) -> dict:
    """repo et mode lus dans l'événement « inventory » du run."""
    meta = {"repo": run_dir.name, "run_id": run_dir.name, "mode": "?"}
    ev = run_dir / "events.jsonl"
    if ev.is_file():
        for line in ev.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            if e.get("stage") == "inventory":
                meta["repo"] = Path(e.get("repo", "")).name or meta["repo"]
                meta["mode"] = e.get("mode", "?")
                break
    return meta


def write_outputs(findings: list, meta: dict, out: Path) -> str:
    from . import clean_findings, summarize
    md = render(findings, meta)
    findings = clean_findings(findings)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    out.with_suffix(".json").write_text(to_json(findings, meta, summarize(findings, meta.get("run_id", ""))), encoding="utf-8")
    out.with_suffix(".sarif").write_text(to_sarif(findings, meta), encoding="utf-8")
    return md


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Re-génère le rapport d'un run")
    p.add_argument("run_dir", type=Path)
    p.add_argument("--out", type=Path, help="ex. reports/audit-finale.md (+ .json et .sarif)")
    a = p.parse_args(argv)
    findings, meta = load_findings(a.run_dir), run_meta(a.run_dir)
    if a.out:
        write_outputs(findings, meta, a.out)
        print(f"-> {a.out} (+ .json, .sarif)")
    else:
        md = render(findings, meta)
        (a.run_dir / "report.md").write_text(md, encoding="utf-8")
        print(f"-> {a.run_dir / 'report.md'}")


if __name__ == "__main__":
    main()
