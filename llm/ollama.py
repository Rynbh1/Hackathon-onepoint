"""Backend Ollama local : une requête /api/chat, sortie JSON contrainte par le schéma."""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

NUM_CTX = 16384  # défaut Ollama 4096 : un fichier de 400 lignes serait tronqué sans erreur
TIMEOUT = 300    # secondes ; le premier appel charge le modèle (~8 s)
SLOTS = threading.Semaphore(2)  # requêtes simultanées ; audit.py le règle selon ollama_parallel (config.yaml)
DEFAULT_URL = "http://localhost:11434"
# les installeurs Windows et macOS ne mettent pas toujours ollama dans le PATH
EXE = shutil.which("ollama") or next((str(p) for p in (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
    Path("/Applications/Ollama.app/Contents/Resources/ollama"),
) if p.is_absolute() and p.is_file()), None)


def chat(prompt: str, model: str, schema: dict | None, url: str | None) -> tuple[dict, dict]:
    """Renvoie (réponse JSON parsée, {"tokens_in", "tokens_out", "ms"})."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "think": False,  # qwen3 réfléchit par défaut : plus lent, pas plus juste sur une question fermée
        "format": schema or "json",
        "keep_alive": "30m",  # évite de recharger le modèle entre deux tâches
        "options": {"temperature": 0, "num_ctx": NUM_CTX},
    }
    req = urllib.request.Request(
        f"{url or DEFAULT_URL}/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with SLOTS, urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = json.loads(r.read().decode("utf-8"))
    # durées mesurées par Ollama (ns) : hors attente dans les files, la nôtre comme la sienne
    busy_ns = sum(data.get(k, 0) for k in ("load_duration", "prompt_eval_duration", "eval_duration"))
    usage = {"tokens_in": data.get("prompt_eval_count", 0), "tokens_out": data.get("eval_count", 0),
             "ms": busy_ns // 1_000_000}
    return json.loads(data["message"]["content"]), usage  # ValueError si JSON invalide -> nouvel essai


@contextlib.contextmanager
def server(config: dict, needed: bool = True):
    """URL de l'Ollama à utiliser pendant un run.

    ollama_parallel > 1 : on lance notre propre `ollama serve` sur un port libre, avec OLLAMA_NUM_PARALLEL
    fixé pour ce seul processus (rien à régler sur la machine), et on l'arrête en fin de run.
    Sinon, ou s'il ne démarre pas : l'Ollama habituel (ollama_url), qui traite les requêtes une par une.
    """
    url = config.get("ollama_url") or DEFAULT_URL
    parallel = int(config.get("ollama_parallel", 1))
    if not needed or parallel <= 1 or not EXE:
        yield url
        return
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    own = f"http://127.0.0.1:{port}"
    env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{port}", "OLLAMA_NUM_PARALLEL": str(parallel)}
    proc = subprocess.Popen([EXE, "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=os.name != "nt")
    try:
        if not _ready(own, proc):
            print(f"[!] ollama serve n'a pas démarré : requêtes une par une sur {url}", file=sys.stderr)
            yield url
            return
        _unload(url, config["models"]["local"])  # deux copies du 4B ne tiennent pas en VRAM (8 Go)
        yield own
    finally:
        _kill_tree(proc)


def _ready(url: str, proc, timeout: float = 30) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end and proc.poll() is None:
        try:
            urllib.request.urlopen(f"{url}/api/version", timeout=1).close()
            return True
        except OSError:
            time.sleep(0.3)
    return False


def _unload(url: str, model: str) -> None:
    """Décharge le modèle de l'Ollama habituel ; il le rechargera à sa prochaine requête."""
    req = urllib.request.Request(f"{url}/api/generate", data=json.dumps({"model": model, "keep_alive": 0}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10).close()
    except OSError:
        pass  # Ollama habituel éteint : rien à libérer


def _kill_tree(proc) -> None:
    """Arrête `ollama serve` et ses runners (sinon le 4B reste en VRAM)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(proc.pid, signal.SIGTERM)
    proc.wait(timeout=10)
