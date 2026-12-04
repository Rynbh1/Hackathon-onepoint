"""Dashboard de l'agent d'audit — chemin D.

    uvicorn dashboard.app:app --port 8000        # puis http://127.0.0.1:8000

- Runs : liste, détail (constats, rejets, événements), coût local / cloud, diff entre deux runs.
- « Faux positif » : marqué dans runs/<id>/feedback.json, écarté par `python -m verify.union`.
- Checks : activer / désactiver. Les choix vont dans runs/_dashboard/checks.json (config.yaml
  n'est jamais modifié) et sont fusionnés avec config.yaml à chaque audit lancé depuis le dashboard.
- Lancer un audit : sous-processus `python audit.py <dépôt> --config runs/_dashboard/config.yaml`.
  Seuls les dossiers voisins du nôtre (../audit-*) sont proposés ; rien n'est exécuté dans le dépôt audité.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from core import registry
from core.contracts import AXES, Finding
from core.events import RUNS_DIR
from report import summarize
from verify import metrics
from report.scoring import cost

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = RUNS_DIR / "_dashboard"
OVERRIDES = STATE_DIR / "checks.json"   # {check_id: enabled} choisis dans le dashboard
DASH_CONFIG = STATE_DIR / "config.yaml"  # config.yaml actuel + ces choix, régénéré à chaque audit

app = FastAPI(title="Agent d'audit")
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


# --------------------------------------------------------------------------- utilitaires

def _run_dir(run_id: str) -> Path:
    d = (RUNS_DIR / run_id).resolve()
    if d.parent != RUNS_DIR.resolve() or not (d / "findings.json").is_file():
        raise HTTPException(404, "run inconnu")
    return d


def _read_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _events(d: Path) -> list[dict]:
    p = d / "events.jsonl"
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def _findings(d: Path) -> list[dict]:
    return _read_json(d / "findings.json", [])


def _base_config() -> dict:
    """config.yaml tel qu'il est maintenant, plus les activations choisies dans le dashboard."""
    conf = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    if not isinstance(conf.get("checks"), dict):
        conf["checks"] = {}
    for cid, enabled in _read_json(OVERRIDES, {}).items():
        conf["checks"].setdefault(cid, {})["enabled"] = enabled
    return conf


def _key(f: dict) -> tuple:
    """Identité d'un constat d'un run à l'autre (la ligne peut bouger)."""
    return (f["file"], f["check_id"], "".join((f.get("evidence") or "").split()))


# --------------------------------------------------------------------------- runs

@app.get("/api/runs")
def runs():
    out = []
    for d in sorted(RUNS_DIR.glob("*/findings.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        d = d.parent
        evts = _events(d)
        inv = next((e for e in evts if e.get("stage") == "inventory"), {})
        fs = _findings(d)
        c = cost(d.name)
        kept = [Finding(**f) for f in fs if f.get("status") != "rejected"]
        s = summarize(kept, d.name) if kept or evts else {}
        out.append({
            "id": d.name, "repo": Path(inv.get("repo", d.name)).name, "mode": inv.get("mode", "?"),
            "ts": evts[0]["ts"] if evts else "", "seconds": c["seconds"],
            "findings": len(kept), "rejected": len(fs) - len(kept), "grade": s.get("grade", "?"),
            **{sev: s.get(sev, 0) for sev in ("critique", "majeure", "mineure")},
            "local_tokens": c["local"]["tokens_in"] + c["local"]["tokens_out"],
            "cloud_tokens": c["cloud"]["tokens_in"] + c["cloud"]["tokens_out"],
            "usd": round(c["usd"], 4), "co2_g": c["co2_g"], "models": sorted(c["models"]),
        })
    return out


@app.get("/api/runs/{run_id}")
def run_detail(run_id: str):
    d = _run_dir(run_id)
    fb = _read_json(d / "feedback.json", {})
    fs = _findings(d)
    for f in fs:
        f["false_positive"] = bool(fb.get(f.get("id"), {}).get("false_positive"))
    c = cost(run_id)
    c["axes_checked"] = sorted(c["axes_checked"])
    for m in c["models"].values():
        m["tasks"] = sorted(m["tasks"])
    kept = [Finding(**{k: v for k, v in f.items() if k != "false_positive"})
            for f in fs if f.get("status") != "rejected"]
    return {"id": run_id, "findings": fs, "events": _events(d), "cost": c,
            "summary": summarize(kept, run_id), "axes": AXES,
            "report_md": (d / "report.md").read_text(encoding="utf-8") if (d / "report.md").is_file() else ""}


@app.get("/api/runs/{run_id}/groundtruth")
def groundtruth(run_id: str):
    """Précision, rappel et matrices de confusion si une vérité terrain existe pour ce dépôt."""
    d = _run_dir(run_id)
    inv = next((e for e in _events(d) if e.get("stage") == "inventory"), {})
    repo = Path(inv.get("repo", "")).name
    gt_file = metrics.GT_DIR / f"{repo}.json"
    if not repo or not gt_file.is_file():
        return {"available": False, "repo": repo}
    expected = _read_json(gt_file, {}).get("expected", [])
    fs = _findings(d)
    m = metrics.evaluate(fs, expected)
    m.update(available=True, repo=repo, confusion=metrics.confusion(fs, expected),
             labels={**AXES, metrics.NONE: "∅"})
    return m


class Feedback(BaseModel):
    finding_id: str
    false_positive: bool = True
    note: str = ""


@app.post("/api/runs/{run_id}/feedback")
def feedback(run_id: str, fb: Feedback):
    d = _run_dir(run_id)
    with _lock:
        data = _read_json(d / "feedback.json", {})
        data[fb.finding_id] = {"false_positive": fb.false_positive, "note": fb.note}
        (d / "feedback.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True}


@app.get("/api/diff")
def diff(a: str, b: str):
    """Constats apparus dans b, disparus depuis a, communs."""
    fa = {_key(f): f for f in _findings(_run_dir(a)) if f.get("status") != "rejected"}
    fb = {_key(f): f for f in _findings(_run_dir(b)) if f.get("status") != "rejected"}
    return {"new": [fb[k] for k in fb.keys() - fa.keys()],
            "fixed": [fa[k] for k in fa.keys() - fb.keys()],
            "common": len(fa.keys() & fb.keys())}


# --------------------------------------------------------------------------- checks

@app.get("/api/checks")
def checks():
    conf = _base_config()
    overrides = conf.get("checks") or {}
    # load_checks({}) : tous les checks avec leurs valeurs par défaut, sans les désactivations
    out = []
    for c in registry.load_checks({}):
        o = overrides.get(c.id) or {}
        out.append({"id": c.id, "axis": c.axis, "kind": c.kind, "applies_to": c.applies_to,
                    "enabled": o.get("enabled", c.enabled), "params": {**c.params, **(o.get("params") or {})},
                    "model": o.get("model", c.model), "refs": c.refs})
    return out


class Toggle(BaseModel):
    enabled: bool


@app.post("/api/checks/{check_id}")
def toggle(check_id: str, t: Toggle):
    with _lock:
        data = _read_json(OVERRIDES, {})
        data[check_id] = t.enabled
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        OVERRIDES.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return {"ok": True}


# --------------------------------------------------------------------------- jobs

@app.get("/api/repos")
def repos():
    return sorted(p.name for p in ROOT.parent.iterdir() if p.is_dir() and p.name.startswith("audit-"))


class Job(BaseModel):
    repo: str
    mode: str | None = None
    axes: list[str] = []


@app.post("/api/jobs")
def start_job(job: Job):
    if job.repo not in repos():
        raise HTTPException(400, "dépôt inconnu")
    if job.mode and job.mode not in ("local", "cloud", "hybride", "static"):
        raise HTTPException(400, "mode inconnu")
    if set(job.axes) - set(AXES):
        raise HTTPException(400, "axe inconnu")
    STATE_DIR.mkdir(parents=True, exist_ok=True)  # régénérée à chaque audit : suit config.yaml
    DASH_CONFIG.write_text(yaml.safe_dump(_base_config(), allow_unicode=True, sort_keys=False), encoding="utf-8")
    cmd = [sys.executable, "audit.py", str(ROOT.parent / job.repo), "--config", str(DASH_CONFIG)]
    if job.mode:
        cmd += ["--mode", job.mode]
    if job.axes:
        cmd += ["--axes", ",".join(job.axes)]
    job_id = f"job-{len(_jobs) + 1}"
    log = STATE_DIR / f"{job_id}.log"
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
    _jobs[job_id] = {"id": job_id, "repo": job.repo, "cmd": " ".join(cmd[1:]), "proc": proc, "log": log}
    return {"id": job_id}


@app.get("/api/jobs")
def jobs():
    out = []
    for j in _jobs.values():
        rc = j["proc"].poll()
        out.append({"id": j["id"], "repo": j["repo"], "cmd": j["cmd"],
                    "status": "en cours" if rc is None else ("terminé" if rc == 0 else f"erreur ({rc})"),
                    "log": j["log"].read_text(encoding="utf-8")[-2000:] if j["log"].is_file() else ""})
    return out[::-1]


@app.get("/", response_class=HTMLResponse)
def index():
    return (Path(__file__).parent / "index.html").read_text(encoding="utf-8")
