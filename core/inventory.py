"""Inventaire du dépôt audité — FIGÉ."""
from __future__ import annotations

import os
from pathlib import Path

EXCLUDED_DIRS = {".git", "node_modules", "dist", "build", "coverage", "vendor",
                 "__pycache__", ".next", ".venv", "venv"}


def scan(repo: Path, extra_excludes=()) -> dict:
    """{"root", "files": [{path, size, lines, binary}], "skipped_dirs": [chemins relatifs]}.

    skipped_dirs liste les dossiers exclus trouvés (ex. "dist", "node_modules") : utile au
    check « dist/ commité ». Binaire = octet nul dans les 8 premiers Ko.
    """
    repo = Path(repo)
    excluded = EXCLUDED_DIRS | set(extra_excludes)
    files, skipped = [], []
    for dirpath, dirnames, filenames in os.walk(repo):
        here = Path(dirpath)
        skipped += [(here / d).relative_to(repo).as_posix() for d in sorted(dirnames) if d in excluded]
        dirnames[:] = sorted(d for d in dirnames if d not in excluded)
        for name in sorted(filenames):
            p = here / name
            if not p.is_file():  # lien cassé, fichier spécial
                continue
            data = p.read_bytes()
            binary = b"\0" in data[:8192]
            files.append({
                "path": p.relative_to(repo).as_posix(),
                "size": len(data),
                "lines": 0 if binary else len(data.splitlines()),
                "binary": binary,
            })
    return {"root": str(repo.resolve()), "files": files, "skipped_dirs": skipped}
