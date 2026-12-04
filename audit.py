"""CLI de l'agent d'audit — chemin A.

python audit.py <dépôt> [--mode hybride|local|cloud|static] [--axes a11y,securite] [--out reports/audit-finale.md]
                         [--no-memory] [--forget] [--critique N] [--critic same|cloud]
"""
from __future__ import annotations

import argparse
import functools
import json
import sys
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import yaml

import llm
import memory
import report
import verify
from core import events, inventory, registry
from llm import planner
from core.contracts import AXES, Ctx

ROOT = Path(__file__).resolve().parent
CHECK_WORKERS = 8  # checks lancés en parallèle ; les backends LLM plafonnent eux-mêmes leurs appels


def main(argv: list[str] | None = None) -> Path:
    """Lance un audit et renvoie le dossier du run (runs/<run_id>/)."""
    p = argparse.ArgumentParser(description="Agent d'audit de dépôts")
    p.add_argument("repo", type=Path, help="dossier du dépôt à auditer (lecture seule)")
    p.add_argument("--mode", choices=["hybride", "local", "cloud", "static"],
                   help="défaut : config.yaml ; static = sans LLM (checks statiques seulement)")
    p.add_argument("--axes", help=f"liste séparée par des virgules parmi : {','.join(AXES)}")
    p.add_argument("--out", type=Path, help="copie du rapport, ex. reports/audit-finale.md")
    p.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    p.add_argument("--no-memory", action="store_true", help="ni lire ni écrire la mémoire (.memory/)")
    p.add_argument("--forget", action="store_true", help="effacer la mémoire de ce dépôt avant le run")
    p.add_argument("--critique", type=int, metavar="N",
                   help="tours d'autocritique des réponses LLM (défaut : config self_critique.rounds)")
    p.add_argument("--critic", metavar="same|cloud|MODELE",
                   help="qui relit : le modèle lui-même, Claude pour le 4B, ou un modèle nommé")
    args = p.parse_args(argv)

    if not args.repo.is_dir():
        p.error(f"depot introuvable : {args.repo}")
    axes = args.axes.split(",") if args.axes else None
    if axes and set(axes) - set(AXES):
        p.error(f"axes inconnus : {sorted(set(axes) - set(AXES))}")
    config = yaml.safe_load(args.config.read_text(encoding="utf-8")) or {}
    repo = args.repo.resolve()
    if args.critique is not None:
        config["self_critique"] = {**(config.get("self_critique") or {}), "rounds": max(args.critique, 0)}
    if args.critic:
        config["self_critique"] = {**(config.get("self_critique") or {}), "critic": args.critic}
    llm.ollama.SLOTS = threading.Semaphore(config.get("ollama_parallel", 2))
    mode = args.mode or config.get("mode", "hybride")
    if mode == "static":  # aucun LLM, revue Claude du vérificateur (chemin D) comprise
        config["verify"] = {**(config.get("verify") or {}), "claude_review": False}
    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{repo.name}-{uuid.uuid4().hex[:4]}"
    run_dir = events.RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    inv = inventory.scan(repo, config.get("exclude_dirs") or [])
    events.emit(run_id, "inventory", n_files=len(inv["files"]), mode=mode, repo=str(repo))
    ctx = Ctx(repo=repo, run_id=run_id, mode=mode, config=config, inventory=inv,
              ask=llm.ask, emit=events.emit)
    ctx.ask = functools.partial(llm.ask, ctx=ctx)  # config, dépôt et run_id liés à chaque appel LLM
    mem = memory.open_for(repo, config, enabled=not args.no_memory)
    if args.forget:
        mem.forget()
    memory.attach(run_id, mem)  # llm.ask et le planificateur la retrouvent par run_id

    tasks = {}  # check à prompt -> tâches du planificateur

    def run_check(check) -> list:
        files = [f["path"] for f in inv["files"] if check.matches(f["path"])]
        if not check.run:
            files = [f for t in tasks[check.id] for f in t.files]  # ceux retenus par le planificateur
        t = time.monotonic()
        try:
            out = check.run(files, ctx) if check.run else llm.run_tasks(check, tasks[check.id], ctx)
        except Exception as e:  # un check qui plante ne fait pas tomber le run
            print(f"[!] check {check.id} en erreur : {e!r}", file=sys.stderr)
            events.emit(run_id, "check", check.id, "error", error=repr(e))
            return []
        events.emit(run_id, "check", check.id, "ok", ms=int((time.monotonic() - t) * 1000),
                    n_files=len(files), n_findings=len(out))
        mem.saw(check.id, files)
        return out

    checks = [c for c in registry.load_checks(config, axes) if mode != "static" or c.kind == "static"]
    static = [c for c in checks if c.kind == "static"]
    llm_checks = [c for c in checks if c.kind != "static"]
    # map garde l'ordre : rapport identique d'un run à l'autre
    with ThreadPoolExecutor(CHECK_WORKERS) as pool:
        # 1. statique : rapide, et ses constats servent d'indices au planificateur
        findings = [f for out in pool.map(run_check, static) for f in out]
        # 2. plan des checks à prompt (Claude sur métadonnées, sinon plan simple)
        tasks.update(planner.plan([c for c in llm_checks if not c.run], findings, ctx))
        # 3. LLM
        with llm.ollama.server(config, mode in ("local", "hybride") and bool(llm_checks)) as url:
            config["ollama_url"] = url  # notre propre serveur si ollama_parallel > 1 (voir llm/ollama.py)
            findings += [f for out in pool.map(run_check, llm_checks) for f in out]

    findings = verify.verify(findings, ctx)
    n = Counter()
    for f in findings:
        n[f.check_id] += 1
        f.id = f"{f.check_id}-{n[f.check_id]:04d}"

    diff = {}
    try:
        diff = mem.commit(run_id, inv, findings, mode)
        if mem.enabled:
            events.emit(run_id, "memory", "commit", "ok", **{k: v for k, v in diff.items() if k not in ("new_fps", "resolved_list")})
    except Exception as e:  # la mémoire ne fait jamais tomber un run
        print(f"[!] mémoire non mise à jour : {e!r}", file=sys.stderr)
        events.emit(run_id, "memory", "commit", "error", error=repr(e)[:300])
    finally:
        memory.detach(run_id)

    (run_dir / "findings.json").write_text(
        json.dumps([f.to_dict() for f in findings], ensure_ascii=False, indent=2), encoding="utf-8")
    md = report.render(findings, {"repo": repo.name, "run_id": run_id, "mode": mode, "memory": diff})
    (run_dir / "report.md").write_text(md, encoding="utf-8")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(md, encoding="utf-8")
    events.emit(run_id, "report", ms=int((time.monotonic() - started) * 1000), n_findings=len(findings))
    print(f"{len(findings)} constats -> {run_dir / 'report.md'}")
    return run_dir


if __name__ == "__main__":
    main()
