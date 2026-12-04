"""Backend Ollama local : une requête /api/chat, sortie JSON contrainte par le schéma."""
from __future__ import annotations

import json
import urllib.request

NUM_CTX = 16384  # défaut Ollama 4096 : un fichier de 400 lignes serait tronqué sans erreur
TIMEOUT = 300    # secondes ; le premier appel charge le modèle (~8 s)


def chat(prompt: str, model: str, schema: dict | None, url: str | None) -> tuple[dict, dict]:
    """Renvoie (réponse JSON parsée, {"tokens_in", "tokens_out"})."""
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
        f"{url or 'http://localhost:11434'}/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = json.loads(r.read().decode("utf-8"))
    usage = {"tokens_in": data.get("prompt_eval_count", 0), "tokens_out": data.get("eval_count", 0)}
    return json.loads(data["message"]["content"]), usage  # ValueError si JSON invalide -> nouvel essai
