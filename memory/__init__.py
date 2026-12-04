"""Mémoire persistante hiérarchique de l'agent d'audit.

L'agent se souvient, d'un run à l'autre, de ce qu'il a vu dans chaque dépôt audité. Sur disque,
sous .memory/<dépôt>-<empreinte du chemin>/ (gitignoré, comme runs/) :

    repo.json                niveau 0, dépôt   : historique des runs, totaux, évolution
    tree/<dossier>/@dir.json niveau 1, dossier : agrégats (fichiers, lignes, constats par sévérité et axe)
    tree/<chemin>.json       niveau 2, fichier : empreinte du contenu, checks passés, constats retenus
    answers/ab/<sha>.json    réponses LLM, indexées par prompt + modèle + contenu des fichiers

Usages :
- llm.ask() relit une réponse déjà obtenue pour le même prompt sur le même contenu : un fichier
  inchangé ne coûte plus d'appel LLM (planificateur, 4B, Claude, cascade compris) ;
- le planificateur voit, pour chaque fichier candidat, ce que les audits précédents en ont retenu ;
- le rapport affiche l'évolution depuis le dernier audit (constats nouveaux, corrigés, persistants).

Un constat n'est « corrigé » que si son check est repassé sur son fichier et ne l'a plus trouvé :
un run partiel (--axes, mode static) ne fait rien disparaître.

La mémoire ne lève jamais d'exception vers le pipeline : en cas d'erreur, elle se tait.
Consulter : python -m memory <dépôt> [--depth 2] ; effacer : python -m memory <dépôt> --forget
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from core.contracts import AXES, SEVERITIES

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ".memory"
DIR_FILE = "@dir.json"
MAX_RUNS = 50        # runs gardés dans repo.json
MAX_HISTORY = 10     # runs gardés par fichier
MAX_LISTED = 10      # constats corrigés listés dans le diff
TOP_FILES = 5        # fichiers les plus chargés gardés par dossier

_ATTACHED: dict[str, "Memory"] = {}  # run_id -> mémoire : llm.ask la retrouve par ctx.run_id
_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write(path: Path, data) -> None:
    """Écriture atomique : un run interrompu ne laisse jamais de JSON à moitié écrit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def fingerprint(f) -> str:
    """Identité d'un constat d'un run à l'autre : check, fichier, extrait (la ligne peut bouger)."""
    ev = " ".join((f["evidence"] if isinstance(f, dict) else f.evidence or "").split())
    file, check = (f["file"], f["check_id"]) if isinstance(f, dict) else (f.file, f.check_id)
    return _sha(f"{check}\0{file}\0{ev}")[:16]


def repo_key(repo: Path) -> str:
    repo = Path(repo).resolve()
    return f"{repo.name}-{_sha(repo.as_posix())[:8]}"


class Memory:
    def __init__(self, repo: Path, base: Path | None = None, enabled: bool = True, cache_llm: bool = True):
        self.repo = Path(repo).resolve()
        self.dir = Path(base or ROOT / DEFAULT_DIR) / repo_key(self.repo)
        self.enabled = enabled
        self.cache_llm = enabled and cache_llm
        self.hits = 0      # réponses LLM reprises de la mémoire pendant ce run
        self.stored = 0    # réponses LLM mémorisées pendant ce run
        self._seen: dict[str, set[str]] = {}  # check_id -> fichiers passés pendant ce run
        self._shas: dict[str, str] = {}
        self._lock = threading.Lock()

    # ---------- empreintes ----------

    def file_sha(self, rel: str) -> str:
        if rel not in self._shas:
            try:
                self._shas[rel] = _sha((self.repo / rel).read_bytes())
            except OSError:
                self._shas[rel] = ""
        return self._shas[rel]

    def _tree_path(self, rel: str) -> Path:
        return self.dir / "tree" / Path(*PurePosixPath(rel).parts).with_name(PurePosixPath(rel).name + ".json")

    def _dir_path(self, rel_dir: str) -> Path:
        parts = PurePosixPath(rel_dir).parts if rel_dir else ()
        return self.dir / "tree" / Path(*parts) / DIR_FILE

    # ---------- niveau réponses : cache des appels LLM ----------

    def answer_key(self, backend: str, model: str, schema, prompt: str, files) -> str:
        files_sha = [(f, self.file_sha(f)) for f in sorted(files or [])]
        blob = json.dumps([backend, model, schema, prompt, files_sha], ensure_ascii=False, sort_keys=True)
        return _sha(blob)

    def recall_answer(self, key: str) -> dict | None:
        if not self.cache_llm:
            return None
        entry = _read(self.dir / "answers" / key[:2] / f"{key}.json")
        if not entry or not isinstance(entry.get("answer"), dict):
            return None
        with self._lock:
            self.hits += 1
        return entry["answer"]

    def store_answer(self, key: str, answer: dict, **meta) -> None:
        if not self.cache_llm:
            return
        try:
            _write(self.dir / "answers" / key[:2] / f"{key}.json", {"ts": _now(), **meta, "answer": answer})
            with self._lock:
                self.stored += 1
        except OSError:
            pass

    # ---------- niveau fichier : ce que l'agent a vu ----------

    def saw(self, check_id: str, files) -> None:
        """Le check est passé sur ces fichiers pendant ce run (sans erreur)."""
        with self._lock:
            self._seen.setdefault(check_id, set()).update(files)

    def file(self, rel: str) -> dict | None:
        """Ce que la mémoire sait d'un fichier (état du dernier run terminé)."""
        return _read(self._tree_path(rel)) if self.enabled else None

    def directory(self, rel_dir: str = "") -> dict | None:
        return _read(self._dir_path(rel_dir)) if self.enabled else None

    def summary(self) -> dict | None:
        return _read(self.dir / "repo.json") if self.enabled else None

    def note(self, rel: str) -> str:
        """Une ligne pour le planificateur : nouveau, modifié ou inchangé, et ce qui y a été trouvé."""
        prev = self.file(rel)
        if not prev:
            return "jamais audité"
        # pas de run_id ni de date : la note doit rester stable pour que la réponse du planificateur
        # soit elle-même relue de la mémoire quand rien n'a bougé
        state = "inchangé" if prev.get("sha") == self.file_sha(rel) else "modifié"
        found = Counter(f["check_id"] for f in prev.get("findings", []))
        what = ", ".join(f"{k}×{n}" for k, n in sorted(found.items())) or "aucun constat"
        return f"{state} ; retenu : {what}"

    # ---------- fin de run : mise à jour de tout l'arbre ----------

    def commit(self, run_id: str, inventory: dict, findings: list, mode: str = "") -> dict:
        """Écrit les trois niveaux et renvoie l'évolution depuis le run précédent."""
        if not self.enabled:
            return {}
        kept = [f for f in findings if f.status != "rejected"]
        current = {fingerprint(f): f for f in kept}
        covered = {(c, path) for c, files in self._seen.items() for path in files}
        prev_repo = self.summary() or {}
        now = _now()

        new, resolved, persistent = [], [], 0
        live = set()
        by_file: dict[str, list[dict]] = {}
        for f in kept:
            by_file.setdefault(f.file, []).append(self._light(f))

        for meta in inventory.get("files", []):
            rel = meta["path"]
            live.add(rel)
            prev = self.file(rel) or {}
            prev_findings = prev.get("findings", [])
            prev_fps = {p["fp"] for p in prev_findings}
            mine = by_file.get(rel, [])
            # constats d'un check qui n'est pas repassé sur ce fichier : on les garde tels quels
            carried = [p for p in prev_findings if (p["check_id"], rel) not in covered
                       and p["fp"] not in {m["fp"] for m in mine}]
            for p in prev_findings:
                if (p["check_id"], rel) in covered and p["fp"] not in current:
                    resolved.append({**p, "file": rel})
            for m in mine:
                if m["fp"] in prev_fps:
                    persistent += 1
                elif prev_repo:  # premier run : rien n'est « nouveau »
                    new.append(m["fp"])
            sha = self.file_sha(rel)
            checks = {} if prev.get("sha") != sha else dict(prev.get("checks", {}))
            checks.update({c: now for c, files in self._seen.items() if rel in files})
            all_findings = sorted(mine + carried, key=lambda x: (x.get("line") or 0, x["check_id"]))
            entry = {
                "path": rel, "sha": sha, "size": meta.get("size", 0), "lines": meta.get("lines", 0),
                "binary": meta.get("binary", False),
                "first_seen": prev.get("first_seen", now), "last_seen": now, "last_run": run_id,
                "changed_run": run_id if prev.get("sha") != sha else prev.get("changed_run", run_id),
                "checks": checks, "findings": all_findings,
                "history": (prev.get("history", []) + [{"run_id": run_id, "n": len(all_findings)}])[-MAX_HISTORY:],
            }
            try:
                _write(self._tree_path(rel), entry)
            except OSError:
                continue
        self._prune(live)
        root = self._rebuild_dirs()

        diff = {
            "previous_run": (prev_repo.get("runs") or [{}])[-1].get("run_id", ""),
            "previous_ts": (prev_repo.get("runs") or [{}])[-1].get("ts", ""),
            "new": len(new), "resolved": len(resolved), "persistent": persistent,
            "new_fps": new, "resolved_list": resolved[:MAX_LISTED],
            "answers_recalled": self.hits, "answers_stored": self.stored,
        }
        runs = prev_repo.get("runs", []) + [{
            "run_id": run_id, "ts": now, "mode": mode, "n_findings": len(kept),
            **{s: sum(f.severity == s for f in kept) for s in SEVERITIES},
            "new": diff["new"], "resolved": diff["resolved"], "answers_recalled": self.hits,
        }]
        _write(self.dir / "repo.json", {
            "repo": self.repo.name, "path": self.repo.as_posix(),
            "first_seen": prev_repo.get("first_seen", now), "updated": now,
            "n_runs": prev_repo.get("n_runs", 0) + 1, "runs": runs[-MAX_RUNS:], "tree": root,
        })
        return diff

    @staticmethod
    def _light(f) -> dict:
        return {"fp": fingerprint(f), "check_id": f.check_id, "axis": f.axis, "severity": f.severity,
                "line": f.line, "evidence": f.evidence[:200], "problem": f.problem}

    def _prune(self, live: set[str]) -> None:
        """Fichiers disparus du dépôt : leur souvenir part avec eux."""
        tree = self.dir / "tree"
        if not tree.is_dir():
            return
        for p in tree.rglob("*.json"):
            if p.name == DIR_FILE:
                continue
            rel = p.relative_to(tree).as_posix()[: -len(".json")]
            if rel not in live:
                p.unlink(missing_ok=True)

    def _rebuild_dirs(self) -> dict:
        """Agrège les fichiers en dossiers, des feuilles vers la racine. Renvoie l'agrégat racine."""
        tree = self.dir / "tree"
        stats: dict[str, dict] = {}

        def bucket(d: str) -> dict:
            return stats.setdefault(d, {"path": d, "files": 0, "lines": 0, "findings": 0,
                                        "by_severity": Counter(), "by_axis": Counter(),
                                        "top_files": Counter(), "children": set()})

        for p in tree.rglob("*.json") if tree.is_dir() else []:
            if p.name == DIR_FILE:
                continue
            entry = _read(p)
            if not entry:
                continue
            parts = PurePosixPath(entry["path"]).parts
            for depth in range(len(parts)):
                d = "/".join(parts[:depth])
                b = bucket(d)
                if depth + 1 < len(parts):
                    b["children"].add("/".join(parts[: depth + 1]))
                b["files"] += 1
                b["lines"] += entry.get("lines", 0)
                b["findings"] += len(entry.get("findings", []))
                b["by_severity"].update(f["severity"] for f in entry.get("findings", []))
                b["by_axis"].update(f["axis"] for f in entry.get("findings", []))
                if entry.get("findings"):
                    b["top_files"][entry["path"]] = len(entry["findings"])
        bucket("")
        for p in tree.rglob(DIR_FILE) if tree.is_dir() else []:  # dossiers vidés
            rel = p.parent.relative_to(tree).as_posix()
            if (rel if rel != "." else "") not in stats:
                p.unlink(missing_ok=True)
        out = {}
        for d, b in stats.items():
            data = {"path": d, "files": b["files"], "lines": b["lines"], "findings": b["findings"],
                    "by_severity": {s: b["by_severity"][s] for s in SEVERITIES},
                    "by_axis": {a: n for a, n in b["by_axis"].items() if a in AXES},
                    "top_files": b["top_files"].most_common(TOP_FILES), "children": sorted(b["children"])}
            _write(self._dir_path(d), data)
            out[d] = data
        return out[""]

    def forget(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)


class _Off(Memory):
    """Mémoire coupée (--no-memory) : mêmes méthodes, ne lit ni n'écrit rien."""

    def __init__(self, repo: Path):
        super().__init__(repo, enabled=False, cache_llm=False)

    def saw(self, check_id, files) -> None:
        pass


def open_for(repo: Path, config: dict | None = None, enabled: bool = True) -> Memory:
    cfg = (config or {}).get("memory") or {}
    if not enabled or not cfg.get("enabled", True):
        return _Off(repo)
    base = Path(cfg.get("dir", DEFAULT_DIR))
    return Memory(repo, base if base.is_absolute() else ROOT / base, cache_llm=cfg.get("cache_llm", True))


def attach(run_id: str, mem: Memory) -> None:
    with _lock:
        _ATTACHED[run_id] = mem


def detach(run_id: str) -> None:
    with _lock:
        _ATTACHED.pop(run_id, None)


def get(run_id: str) -> Memory | None:
    """La mémoire du run en cours, ou None (check lancé hors d'audit.py, mémoire coupée)."""
    mem = _ATTACHED.get(run_id)
    return mem if mem and mem.enabled else None
