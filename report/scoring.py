"""Score A–E, effort S/M/L, coût de l'audit — chemin D. Fonctions pures, testables seules."""
from __future__ import annotations

import json
import re
from datetime import datetime

from core import events

# Poids par sévérité : une critique pèse comme 10 mineures.
WEIGHTS = {"critique": 10, "majeure": 3, "mineure": 1}
# Seuils de pénalité -> note. Une critique interdit A, B et C.
GRADES = [("A", 0), ("B", 4), ("C", 12), ("D", 30)]  # au-delà : E


def grade(findings: list) -> tuple[str, int]:
    """(note, pénalité) pour un ensemble de constats non rejetés."""
    penalty = sum(WEIGHTS[f.severity] for f in findings)
    letter = next((g for g, top in GRADES if penalty <= top), "E")
    if any(f.severity == "critique" for f in findings) and letter in "ABC":
        letter = "D"
    return letter, penalty


GRADE_TEXT = (f"Pénalité = {WEIGHTS['critique']} × critiques + {WEIGHTS['majeure']} × majeures + "
              f"mineures. A = 0, B ≤ {GRADES[1][1]}, C ≤ {GRADES[2][1]}, D ≤ {GRADES[3][1]}, "
              "E au-delà ; une seule critique plafonne la note à D.")

# Effort de correction, estimé à partir du check et de la portée du constat.
_L = ("idor", "auth", "csrf", "n_plus", "nplus", "rate_limit", "duplicat", "doublon",
      "architecture", "pagination", "history", "historique", "migration")
_M = ("image", "weight", "poids", "dist", "node_modules", "depend", "jquery", "bootstrap",
      "lodash", "moment", "minif", "font", "police", "contrast", "contraste", "cve", "audit",
      "docker", "cache", "gzip", "lockfile", "heading", "titre", "cookie_consent", "tracker")


_L_TOKENS = {"ci", "tests", "n1"}  # mots courts : comparés au mot entier, pas en sous-chaîne


def effort(f) -> str:
    cid = f.check_id.lower()
    tokens = set(re.split(r"[._\-]", cid))
    if tokens & _L_TOKENS or any(k in cid for k in _L):
        return "L"
    if f.line is None or any(k in cid for k in _M):
        return "M"
    return "S"


# préfixe d'id de check (nom de dossier) -> axe
FOLDER_AXIS = {"secu": "securite", "quality": "qualite", "seo": "web"}


def is_local_model(model: str) -> bool:
    m = (model or "").lower()
    return ":" in m or any(k in m for k in ("qwen", "llama", "mistral", "gemma", "phi", "ollama"))


# Hypothèses CO₂ (ordres de grandeur, affichées dans le rapport) :
CLOUD_G_PER_1K_TOKENS = 0.3   # gCO2e par millier de tokens traités par un grand modèle
LOCAL_WATTS = 40              # puissance moyenne d'un portable qui fait tourner un 4B
GRID_G_PER_KWH = 52           # mix électrique français (ADEME), gCO2e/kWh


def cost(run_id: str) -> dict:
    """Agrège runs/<run_id>/events.jsonl : temps, appels, tokens local / cloud, CO₂ estimé."""
    path = events.RUNS_DIR / run_id / "events.jsonl"
    c = {"local": {"calls": 0, "tokens_in": 0, "tokens_out": 0, "ms": 0},
         "cloud": {"calls": 0, "tokens_in": 0, "tokens_out": 0, "ms": 0},
         "models": {},  # détail par modèle réellement appelé : {nom: {backend, calls, tokens, ms, usd, errors}}
         "cascade": 0, "plan": {},
         "usd": 0.0, "seconds": 0, "checks": 0, "check_errors": 0, "verify": {},
         "axes_checked": set()}
    if not path.is_file():
        return c
    evts = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            evts.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    for e in evts:
        if e.get("stage") == "check":
            c.setdefault("_check_ids", set()).add(e.get("task_id"))
            c["checks"] = len(c["_check_ids"])
            c["check_errors"] += e.get("status") == "error"
            prefix = (e.get("task_id") or "").split(".")[0]
            c["axes_checked"].add(FOLDER_AXIS.get(prefix, prefix))
        if e.get("stage") == "cascade":  # escalade local -> Claude (chemin A)
            c["cascade"] += 1
        if e.get("stage") == "plan":
            c["plan"] = {"source": e.get("source"), "n_tasks": e.get("n_tasks"), "n_files": e.get("n_files")}
        if e.get("stage") == "verify":
            c["verify"] = {k: e.get(k) for k in
                           ("in", "proof_rejected", "duplicates", "reviewed", "claude_rejected", "out")}
        if e.get("stage") == "llm":  # un événement par appel, écrit par llm.ask
            local = e["backend"] == "ollama" if e.get("backend") else is_local_model(e.get("model", ""))
            side = c["local" if local else "cloud"]
            side["calls"] += 1
            side["tokens_in"] += int(e.get("tokens_in") or 0)
            side["tokens_out"] += int(e.get("tokens_out") or 0)
            side["ms"] += int(e.get("ms") or 0)
            name = e.get("model") or "?"
            m = c["models"].setdefault(name, {"backend": e.get("backend") or ("ollama" if local else "claude"),
                                              "side": "local" if local else "cloud", "calls": 0,
                                              "tokens_in": 0, "tokens_out": 0, "ms": 0, "usd": 0.0,
                                              "errors": 0, "tasks": set()})
            m["calls"] += 1
            m["tokens_in"] += int(e.get("tokens_in") or 0)
            m["tokens_out"] += int(e.get("tokens_out") or 0)
            m["ms"] += int(e.get("ms") or 0)
            m["usd"] += float(e.get("cost_usd") or 0)
            m["errors"] += e.get("status") == "error"
            task = (e.get("task_id") or "").split(":")[0]  # "verify:secu.xss" -> "verify"
            m["tasks"].add({"verify": "vérification", "plan": "planification"}.get(task, "checks"))
        c["usd"] += float(e.get("cost_usd") or 0)
    try:
        t0 = datetime.fromisoformat(evts[0]["ts"])
        t1 = datetime.fromisoformat(evts[-1]["ts"])
        c["seconds"] = max(0, int((datetime.now(t0.tzinfo) - t0).total_seconds())) \
            if evts[-1].get("stage") != "report" else int((t1 - t0).total_seconds())
    except (IndexError, KeyError, ValueError):
        pass
    c.pop("_check_ids", None)
    reports = [e for e in evts if e.get("stage") == "report" and e.get("ms")]
    if reports:  # durée réelle : somme des runs (une union ne compte pas l'attente entre eux)
        c["seconds"] = sum(int(e["ms"]) for e in reports) // 1000
    n_runs = sum(1 for e in evts if e.get("stage") == "inventory")
    c["runs"] = n_runs
    if n_runs > 1:  # union : erreurs comptées une fois par run
        c["check_errors"] = -(-c["check_errors"] // n_runs)
    cloud_tok = c["cloud"]["tokens_in"] + c["cloud"]["tokens_out"]
    local_kwh = LOCAL_WATTS * c["local"]["ms"] / 3_600_000 / 1000
    c["co2_g"] = round(cloud_tok / 1000 * CLOUD_G_PER_1K_TOKENS + local_kwh * GRID_G_PER_KWH, 2)
    return c
