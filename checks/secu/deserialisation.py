"""Désérialisation dangereuse, tous langages (CWE-502, OWASP A08)."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.secu._common import JS_FILES, PHP_FILES, PY_FILES, USER_INPUT, is_test, scan

DESER = re.compile(
    r"(?P<js>\b(?:serialize|nodeSerialize|serialijse|funcster)\.unserialize\s*\(|require\(\s*[\"']node-serialize[\"']\s*\))"
    r"|(?P<py>\b(?:pickle|cPickle|dill|shelve|jsonpickle|marshal)\.loads?\s*\(|\byaml\.(?:load|load_all|unsafe_load)\s*\((?![^\n]*(?:SafeLoader|CSafeLoader|BaseLoader)))"
    r"|(?P<php>(?<![\w>:])unserialize\s*\((?![^)\n]*allowed_classes\s*'?\"?\s*=>\s*false))"
    r"|(?P<java>new\s+ObjectInputStream\s*\(|\bXMLDecoder\s*\(|BinaryFormatter\s*\(\s*\)\.Deserialize)")


def run(files, ctx):
    out = []
    for rel, n, text, m, full in scan(ctx, [f for f in files if not is_test(f)], DESER):
        if m["js"] and m.group().startswith("require"):
            # l'import seul : on ne le signale que si unserialize n'est pas appelé ailleurs dans le fichier
            if re.search(r"\.unserialize\s*\(", full):
                continue
        window = "\n".join(full.split("\n")[max(0, n - 8):n + 1])
        user = bool(USER_INPUT.search(window)) or bool(re.search(r"cookie|body|query|upload|request", window, re.I))
        out.append(Finding(
            axis="securite", check_id="secu.deserialisation", severity="critique" if user else "majeure",
            file=rel, line=n, evidence=text,
            problem="Désérialisation d'un format qui peut instancier des objets ou exécuter du code"
                    + (" sur une donnée fournie par le client : exécution de code à distance" if user else " : dangereux si la donnée n'est pas de confiance"),
            fix="Échanger du JSON (JSON.parse / json.loads), `yaml.safe_load` en Python, `unserialize($x, ['allowed_classes' => false])` en PHP ; supprimer node-serialize",
            refs=["CWE-502", "OWASP A08"], confidence=0.95 if user else 0.7))
    return out


CHECK = Check(id="secu.deserialisation", axis="securite", kind="static",
              applies_to=JS_FILES + PY_FILES + PHP_FILES + ["*.java", "*.cs"], run=run,
              params={"priorite": 1}, refs=["CWE-502"])
