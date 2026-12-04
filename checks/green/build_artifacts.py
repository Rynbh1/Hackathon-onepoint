"""Artefacts de build commités : dist/, build/, node_modules/, source maps (RGESN 6.1)."""
import os
import subprocess

from core.contracts import Check

from checks.a11y._common import mk

GENERATED = {"dist", "build", "node_modules", ".next", "coverage", "out"}


def _tracked(repo, rel: str) -> bool | None:
    """Le dossier est-il suivi par git ? (lecture seule ; None si pas de dépôt git)."""
    if not (repo / ".git").exists():
        return None
    try:
        r = subprocess.run(["git", "-C", str(repo), "ls-files", "--", rel], capture_output=True,
                           text=True, encoding="utf-8", timeout=20)
        return bool(r.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return None


def run_dist(files, ctx):
    out = []
    for rel in ctx.inventory.get("skipped_dirs", []):
        if rel.rsplit("/", 1)[-1] not in GENERATED:
            continue
        tracked = _tracked(ctx.repo, rel)
        if tracked is False:
            continue  # présent sur le disque mais pas commité
        n, size, maps = 0, 0, 0
        for root, _, names in os.walk(ctx.repo / rel):
            for name in names:
                n += 1
                size += os.path.getsize(os.path.join(root, name))
                maps += name.endswith(".map")
        detail = f"{n} fichiers, {size / 1024:.0f} Ko" + (f", dont {maps} source map(s)" if maps else "")
        out.append(mk(DIST, rel, None, None, "majeure",
                      f"Dossier généré « {rel}/ » commité ({detail}) : dépôt alourdi et code livré désynchronisé des sources"
                      + (" ; les source maps exposent le code source en production" if maps else ""),
                      f"Ajouter {rel}/ au .gitignore, le supprimer de l'historique (git rm -r --cached {rel}) et le générer en CI",
                      evidence=rel + "/", confidence=1.0 if tracked else 0.8))
    return out


def run_maps(files, ctx):
    return [mk(MAPS, fi["path"], None, None, "mineure",
               "Source map livrée : fichier lourd inutile en production qui expose le code source",
               "Désactiver les source maps en build de production (build.sourcemap: false)", evidence=fi["path"])
            for fi in ctx.inventory["files"] if fi["path"].endswith((".js.map", ".css.map"))]


DIST = Check(id="green.dist_committed", axis="green", kind="static", applies_to=["*"], run=run_dist,
             refs=["RGESN"])
MAPS = Check(id="green.source_maps", axis="green", kind="static", applies_to=["*"], run=run_maps,
             refs=["RGESN"])
CHECKS = [DIST, MAPS]
