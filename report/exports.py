"""Exports JSON et SARIF 2.1.0 — chemin D.

SARIF est lu par GitHub Code Scanning (onglet Security) et par les IDE.
"""
from __future__ import annotations

import json

from core.contracts import AXES

from .scoring import effort

SARIF_LEVEL = {"critique": "error", "majeure": "warning", "mineure": "note"}
SARIF_SCORE = {"critique": "9.0", "majeure": "6.0", "mineure": "3.0"}  # security-severity


def to_json(findings: list, meta: dict, summary: dict) -> str:
    kept = [f for f in findings if f.status != "rejected"]
    return json.dumps({
        "meta": meta, "summary": summary,
        "findings": [{**f.to_dict(), "effort": effort(f)} for f in kept],
        "rejected": [f.to_dict() for f in findings if f.status == "rejected"],
    }, ensure_ascii=False, indent=2)


def to_sarif(findings: list, meta: dict) -> str:
    kept = [f for f in findings if f.status != "rejected"]
    rules, index = [], {}
    for f in kept:
        if f.check_id in index:
            continue
        index[f.check_id] = len(rules)
        rules.append({
            "id": f.check_id,
            "name": f.check_id.replace(".", "_"),
            "shortDescription": {"text": f.problem},
            "help": {"text": f.fix},
            "properties": {"tags": [AXES.get(f.axis, f.axis), *f.refs],
                           "security-severity": SARIF_SCORE[f.severity]},
        })
    results = []
    for f in kept:
        region = {"startLine": f.line, "snippet": {"text": f.evidence}} if f.line else {}
        loc = {"physicalLocation": {"artifactLocation": {"uri": f.file, "uriBaseId": "SRCROOT"}}}
        if region:
            loc["physicalLocation"]["region"] = region
        results.append({
            "ruleId": f.check_id, "ruleIndex": index[f.check_id],
            "level": SARIF_LEVEL[f.severity],
            "message": {"text": f"{f.problem} Correction : {f.fix}"},
            "locations": [loc],
            "partialFingerprints": {"auditFinding/v1": f"{f.check_id}:{f.file}:{f.evidence.strip()}"},
            "properties": {"axis": f.axis, "severity": f.severity, "confidence": f.confidence,
                           "source": f.source, "effort": effort(f), "refs": f.refs},
        })
    return json.dumps({
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "audit-agent", "rules": rules}},
            "automationDetails": {"id": meta.get("run_id", "")},
            "results": results,
        }],
    }, ensure_ascii=False, indent=2)
