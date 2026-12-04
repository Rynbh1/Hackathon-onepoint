"""Contrats partagés par les 4 chemins — FIGÉS.

Règle : un champ en plus doit avoir une valeur par défaut et être annoncé aux 3 autres.
Jamais de renommage ni de suppression.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Callable

AXES = {
    "a11y": "Accessibilité",
    "securite": "Sécurité",
    "green": "Green IT",
    "qualite": "Qualité du code",
    "rgpd": "Vie privée / RGPD",
    "devops": "Maintenabilité / DevOps",
    "web": "Bonnes pratiques web / SEO",
}
SEVERITIES = ("critique", "majeure", "mineure")  # du plus grave au moins grave
KINDS = ("static", "llm_local", "llm_cloud")
SOURCES = ("static", "local", "claude")
STATUSES = ("candidate", "verified", "rejected")
EXECUTORS = ("local", "claude")


def _require(name: str, value: Any, allowed) -> None:
    if value not in allowed:
        raise ValueError(f"{name}={value!r} invalide, attendu : {', '.join(allowed)}")


@dataclass
class Finding:
    """Un constat. Produit par tous les checks, consommé par verify/ et report/."""

    axis: str                  # clé de AXES
    check_id: str              # ex. "secu.sql_injection"
    severity: str              # clé de SEVERITIES
    file: str                  # relatif au dépôt audité, séparateur "/"
    line: int | None           # 1-based ; None = constat sur le fichier entier
    evidence: str              # texte exact de la ligne `line` (vérifié par D)
    problem: str
    fix: str
    refs: list[str] = field(default_factory=list)  # "RGAA 1.1", "CWE-89", "OWASP A03"...
    confidence: float = 1.0
    source: str = "static"     # clé de SOURCES
    status: str = "candidate"  # clé de STATUSES
    id: str = ""               # attribué par audit.py : "<check_id>-0001"

    def __post_init__(self) -> None:
        _require("axis", self.axis, AXES)
        _require("severity", self.severity, SEVERITIES)
        _require("source", self.source, SOURCES)
        _require("status", self.status, STATUSES)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Check:
    """Une entrée du registre. Chaque module de checks/ expose CHECK (ou CHECKS = [...])."""

    id: str                    # "<axe>.<nom>", ex. "a11y.img_alt"
    axis: str
    kind: str                  # clé de KINDS
    # motifs ancrés à droite : "*.html" (tout le dépôt), "Dockerfile", ".github/workflows/*.yml"
    applies_to: list[str] = field(default_factory=lambda: ["*"])
    run: Callable[[list[str], Ctx], list[Finding]] | None = None  # check en code...
    prompt: str | None = None  # ...ou check à prompt : nom de fichier dans prompts/
    enabled: bool = True
    params: dict = field(default_factory=dict)     # seuils par défaut, surchargés par config.yaml
    model: str | None = None   # surcharge du modèle (config.yaml)
    refs: list[str] = field(default_factory=list)  # références par défaut des constats

    def __post_init__(self) -> None:
        _require("axis", self.axis, AXES)
        _require("kind", self.kind, KINDS)
        if not (self.run or self.prompt):
            raise ValueError(f"check {self.id} : il faut `run` ou `prompt`")

    def matches(self, path: str) -> bool:
        return any(PurePosixPath(path).match(p) for p in self.applies_to)


@dataclass
class Task:
    """Une unité de travail planifiée (chemin A : planificateur, routeur)."""

    id: str
    check_id: str
    files: list[str]
    hints: list[Any] = field(default_factory=list)  # sorties des outils statiques utiles au LLM
    executor: str = "local"    # clé de EXECUTORS

    def __post_init__(self) -> None:
        _require("executor", self.executor, EXECUTORS)


@dataclass
class Ctx:
    """Contexte passé à chaque check."""

    repo: Path                 # racine du dépôt audité (lecture seule)
    run_id: str
    mode: str                  # local | cloud | hybride
    config: dict               # contenu de config.yaml
    inventory: dict            # résultat de core.inventory.scan()
    ask: Callable[..., dict]   # llm.ask
    emit: Callable[..., None]  # core.events.emit

    def read(self, rel: str) -> str:
        return (self.repo / rel).read_text(encoding="utf-8", errors="replace")

    def grep(self, pattern: str | re.Pattern, files: list[str]) -> list[tuple[str, int, str]]:
        """(fichier, ligne 1-based, texte de la ligne) pour chaque match, même sur plusieurs lignes."""
        rx = re.compile(pattern) if isinstance(pattern, str) else pattern
        hits = []
        for rel in files:
            text = self.read(rel)
            lines = text.split("\n")
            for m in rx.finditer(text):
                n = text.count("\n", 0, m.start()) + 1
                hits.append((rel, n, lines[n - 1].strip()))
        return hits


# Format JSON imposé aux réponses LLM des checks à prompt (voir prompts/_TEMPLATE.md).
FINDINGS_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "line": {"type": "integer"},
                    "evidence": {"type": "string"},
                    "problem": {"type": "string"},
                    "fix": {"type": "string"},
                    "severity": {"type": "string", "enum": list(SEVERITIES)},
                    "confidence": {"type": "number"},
                },
                "required": ["line", "evidence", "problem", "fix", "severity", "confidence"],
            },
        }
    },
    "required": ["findings"],
}
