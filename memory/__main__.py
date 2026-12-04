"""Consulter la mémoire d'un dépôt : python -m memory <dépôt> [--depth 2] [--file chemin] [--forget]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml  # noqa: E402

from core.contracts import SEVERITIES  # noqa: E402
from memory import ROOT, open_for  # noqa: E402

ICON = {"critique": "🔴", "majeure": "🟠", "mineure": "🟡"}


def _counts(d: dict) -> str:
    sev = d.get("by_severity", {})
    return " ".join(f"{ICON[s]}{sev.get(s, 0)}" for s in SEVERITIES if sev.get(s))


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Mémoire de l'agent d'audit")
    p.add_argument("repo", type=Path)
    p.add_argument("--depth", type=int, default=2, help="profondeur de l'arbre des dossiers")
    p.add_argument("--file", help="détail d'un fichier (chemin relatif au dépôt)")
    p.add_argument("--forget", action="store_true", help="effacer la mémoire de ce dépôt")
    args = p.parse_args(argv)

    cfg_path = ROOT / "config.yaml"
    config = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    mem = open_for(args.repo, config)
    if args.forget:
        mem.forget()
        print(f"mémoire effacée : {mem.dir}")
        return
    repo = mem.summary()
    if not repo:
        print(f"aucun souvenir de {args.repo} ({mem.dir})")
        return

    if args.file:
        f = mem.file(args.file)
        if not f:
            print(f"fichier inconnu de la mémoire : {args.file}")
            return
        print(f"{f['path']} — {f['lines']} lignes, vu la 1re fois {f['first_seen']}, modifié au run {f['changed_run']}")
        print("checks passés : " + (", ".join(sorted(f["checks"])) or "aucun"))
        for x in f["findings"]:
            print(f"  {ICON[x['severity']]} l.{x['line']} {x['check_id']} — {x['problem']}")
        return

    print(f"# {repo['repo']} — {repo['n_runs']} runs, dernier {repo['updated']}  ({mem.dir})")
    for r in repo["runs"][-5:]:
        print(f"  {r['run_id']}  {r['n_findings']} constats  +{r['new']} / -{r['resolved']}"
              f"  · {r.get('answers_recalled', 0)} réponses LLM reprises")

    def walk(path: str, depth: int) -> None:
        d = mem.directory(path)
        if not d:
            return
        name = (path or ".") + "/"
        print(f"{'  ' * depth}{name:<40} {d['files']:>4} fichiers {d['findings']:>4} constats  {_counts(d)}")
        if depth < args.depth:
            for child in d["children"]:
                walk(child, depth + 1)
            for f, n in d["top_files"] if depth + 1 == args.depth or not d["children"] else []:
                if f.rsplit("/", 1)[0] == path or ("/" not in f and not path):
                    print(f"{'  ' * (depth + 1)}{f.rsplit('/', 1)[-1]:<40} {n:>20} constats")

    print()
    walk("", 0)


if __name__ == "__main__":
    main()
