"""Journal d'événements — FIGÉ. Une ligne JSON par étape dans runs/<run_id>/events.jsonl."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

RUNS_DIR = Path(__file__).resolve().parent.parent / "runs"
_lock = threading.Lock()  # le chemin A exécute des tâches en parallèle


def emit(run_id: str, stage: str, task_id: str = "", status: str = "ok", model: str = "",
         tokens_in: int = 0, tokens_out: int = 0, ms: int = 0, **extra) -> None:
    event = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_id": run_id, "stage": stage, "task_id": task_id, "status": status, "model": model,
        "tokens_in": tokens_in, "tokens_out": tokens_out, "ms": ms, **extra,
    }
    path = RUNS_DIR / run_id / "events.jsonl"
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
