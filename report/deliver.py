"""Produire les livrables d'un coup (jalon M3).

python -m report.deliver [--runs 2] [--mode hybride] [--repos audit-finale audit-05-piscine]

Pour chaque dépôt évalué : N runs de audit.py, union avec revérification des preuves,
puis reports/<dépôt>.md, .json, .sarif. Affiche ensuite précision et rappel sur audit-00.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DELIVERED = ["audit-finale", "audit-05-piscine"]


def main(argv=None) -> None:
    import audit
    from verify import metrics, union

    p = argparse.ArgumentParser(description="Runs finaux + union -> reports/")
    p.add_argument("--runs", type=int, default=2)
    p.add_argument("--mode", choices=["local", "cloud", "hybride"])
    p.add_argument("--repos", nargs="+", default=DELIVERED)
    p.add_argument("--no-metrics", action="store_true")
    a = p.parse_args(argv)
    mode = ["--mode", a.mode] if a.mode else []

    for name in a.repos:
        repo = ROOT.parent / name
        # runs suivants sans mémoire : sinon ils relisent les réponses LLM du premier et l'union n'apporte rien
        dirs = [audit.main([str(repo), *mode, *(["--no-memory"] if i else [])]) for i in range(a.runs)]
        out = ROOT / "reports" / f"{name}.md"
        union.main([*map(str, dirs), "--repo", str(repo), "--out", str(out)])

    if not a.no_metrics:
        gt_repo = ROOT.parent / "audit-00-echauffement"
        if gt_repo.is_dir():
            rd = audit.main([str(gt_repo), *mode])
            gt = json.loads((metrics.GT_DIR / "audit-00-echauffement.json").read_text(encoding="utf-8"))
            m = metrics.evaluate(json.loads((rd / "findings.json").read_text(encoding="utf-8")), gt["expected"])
            print("\nPrécision / rappel sur audit-00 (à recopier dans le README) :\n")
            print(metrics.to_markdown(m))
            print("\n#### Matrice de confusion\n")
            print(metrics.confusion_markdown(metrics.confusion(
                json.loads((rd / "findings.json").read_text(encoding="utf-8")), gt["expected"])))
            print("\nManqués :", ", ".join(m["missed"]) or "aucun")
            print("Faux positifs :", ", ".join(m["false_positives"]) or "aucun")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")  # ↓ → ∅ : sinon UnicodeEncodeError sous Windows quand la sortie est redirigée
    main()
