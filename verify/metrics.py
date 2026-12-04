"""Précision et rappel d'un run face à une vérité terrain.

python -m verify.metrics runs/<run_id> [--gt verify/groundtruth/audit-00-echauffement.json] [--md]

Appariement un pour un, le plus proche d'abord : même fichier, même axe, ligne à ± 3
(un attendu sans ligne accepte n'importe quelle ligne du fichier ; un constat sans ligne
peut valider n'importe quel attendu du même fichier et du même axe).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.contracts import AXES

GT_DIR = Path(__file__).resolve().parent / "groundtruth"
TOL = 3


def _distance(f: dict, g: dict) -> int | None:
    if f["file"] != g["file"] or f["axis"] != g["axis"]:
        return None
    if g["line"] is None or f["line"] is None:
        return TOL  # appariement possible mais moins prioritaire qu'une ligne exacte
    d = abs(f["line"] - g["line"])
    return d if d <= TOL else None


def evaluate(findings: list[dict], expected: list[dict]) -> dict:
    findings = [f for f in findings if f.get("status") != "rejected"]
    pairs = sorted(((d, i, j) for i, f in enumerate(findings) for j, g in enumerate(expected)
                    if (d := _distance(f, g)) is not None))
    f_used, g_used, matches = set(), set(), []
    for d, i, j in pairs:
        if i in f_used or j in g_used:
            continue
        f_used.add(i)
        g_used.add(j)
        matches.append((findings[i], expected[j]))

    tp = [(f, g) for f, g in matches if not g.get("optional")]
    fp = [f for i, f in enumerate(findings) if i not in f_used]
    fn = [g for j, g in enumerate(expected) if j not in g_used and not g.get("optional")]
    required = [g for g in expected if not g.get("optional")]

    def ratio(a, b):
        return round(a / b, 3) if b else None

    per_axis = {}
    for axis in AXES:
        a_tp = sum(g["axis"] == axis for _, g in tp)
        a_fp = sum(f["axis"] == axis for f in fp)
        a_req = sum(g["axis"] == axis for g in required)
        if a_tp or a_fp or a_req:
            per_axis[axis] = {"tp": a_tp, "fp": a_fp, "fn": a_req - a_tp,
                              "precision": ratio(a_tp, a_tp + a_fp), "recall": ratio(a_tp, a_req)}
    return {
        "tp": len(tp), "fp": len(fp), "fn": len(fn),
        "precision": ratio(len(tp), len(tp) + len(fp)),
        "recall": ratio(len(tp), len(required)),
        "severity_agreement": ratio(sum(f["severity"] == g["severity"] for f, g in tp), len(tp)),
        "per_axis": per_axis,
        "missed": [f"{g['id']} ({g['file']}:{g['line']})" for g in fn],
        "false_positives": [f"{f['check_id']} {f['file']}:{f['line']}" for f in fp],
    }


NONE = "∅"


def confusion(findings: list[dict], expected: list[dict]) -> dict:
    """Matrices de confusion par axe et par sévérité.

    Appariement par position seulement (même fichier, ± 3 lignes), en préférant le même axe :
    un constat bien placé mais rangé dans le mauvais axe tombe hors diagonale.
    Axe : ligne = axe attendu, colonne = axe trouvé ; ligne ∅ = faux positif, colonne ∅ = manqué.
    Sévérité : sur les paires appariées uniquement.
    Les attendus « optional » sont exclus (ni manqués, ni faux positifs s'ils sont trouvés).
    """
    findings = [f for f in findings if f.get("status") != "rejected"]
    pairs = []
    for i, f in enumerate(findings):
        for j, g in enumerate(expected):
            d = _distance(f, {**g, "axis": f["axis"]})  # position seule
            if d is not None:
                pairs.append((d + (0 if f["axis"] == g["axis"] else 0.5), i, j))
    f_used, g_used, matched = set(), set(), []
    for _, i, j in sorted(pairs):
        if i in f_used or j in g_used:
            continue
        f_used.add(i)
        g_used.add(j)
        matched.append((findings[i], expected[j]))

    cells: dict[tuple, int] = {}
    def add(r, c):
        cells[r, c] = cells.get((r, c), 0) + 1
    for f, g in matched:
        if not g.get("optional"):
            add(g["axis"], f["axis"])
    for i, f in enumerate(findings):
        if i not in f_used:
            add(NONE, f["axis"])
    for j, g in enumerate(expected):
        if j not in g_used and not g.get("optional"):
            add(g["axis"], NONE)
    used = {a for rc in cells for a in rc}
    axes = [a for a in AXES if a in used] + [NONE]
    sev = ["critique", "majeure", "mineure"]
    sev_cells: dict[tuple, int] = {}
    for f, g in matched:
        if not g.get("optional"):
            sev_cells[g["severity"], f["severity"]] = sev_cells.get((g["severity"], f["severity"]), 0) + 1
    return {
        "axis": {"labels": axes, "matrix": [[cells.get((r, c), 0) for c in axes] for r in axes]},
        "severity": {"labels": sev, "matrix": [[sev_cells.get((r, c), 0) for c in sev] for r in sev]},
    }


def _label(k: str) -> str:
    return {NONE: "∅"}.get(k) or AXES.get(k, k)


def confusion_markdown(cm: dict) -> str:
    out = []
    for key, title, none_note in (
            ("axis", "Axe attendu ↓ / axe trouvé →",
             "Ligne ∅ : faux positifs (rien d'attendu à cet endroit). Colonne ∅ : défauts manqués."),
            ("severity", "Sévérité attendue ↓ / trouvée →", "Sur les défauts trouvés uniquement.")):
        labels, mx = cm[key]["labels"], cm[key]["matrix"]
        if key == "severity" and not any(map(any, mx)):
            continue
        out += [f"| {title} | " + " | ".join(_label(c) for c in labels) + " |",
                "|---|" + ":-:|" * len(labels)]
        for r, row in zip(labels, mx):
            cells = [(f"**{v}**" if (r == c and r != NONE and v) else (str(v) if v else "·"))
                     for c, v in zip(labels, row)]
            out.append(f"| {_label(r)} | " + " | ".join(cells) + " |")
        out += ["", f"*{none_note}*", ""]
    return "\n".join(out).rstrip()


def to_markdown(m: dict) -> str:
    pct = lambda x: "—" if x is None else f"{x:.0%}"  # noqa: E731
    out = ["| Axe | Trouvés | Faux positifs | Manqués | Précision | Rappel |",
           "|---|:-:|:-:|:-:|:-:|:-:|"]
    for axis, a in m["per_axis"].items():
        out.append(f"| {AXES[axis]} | {a['tp']} | {a['fp']} | {a['fn']} | "
                   f"{pct(a['precision'])} | {pct(a['recall'])} |")
    out.append(f"| **Total** | **{m['tp']}** | **{m['fp']}** | **{m['fn']}** | "
               f"**{pct(m['precision'])}** | **{pct(m['recall'])}** |")
    return "\n".join(out)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Précision / rappel d'un run")
    p.add_argument("run_dir", type=Path)
    p.add_argument("--gt", type=Path, default=GT_DIR / "audit-00-echauffement.json")
    p.add_argument("--md", action="store_true", help="tableau Markdown pour le README")
    a = p.parse_args(argv)
    findings = json.loads((a.run_dir / "findings.json").read_text(encoding="utf-8"))
    gt = json.loads(a.gt.read_text(encoding="utf-8"))
    m = evaluate(findings, gt["expected"])
    if a.md:
        print(to_markdown(m))
        print("\n#### Matrice de confusion\n")
        print(confusion_markdown(confusion(findings, gt["expected"])))
    else:
        m["confusion"] = confusion(findings, gt["expected"])
        print(json.dumps(m, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")  # ↓ → ∅ : sinon UnicodeEncodeError sous Windows quand la sortie est redirigée
    main()
