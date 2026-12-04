# Agent d'audit de dépôts — Hackathon Epitech × onepoint

Agent hybride (outils statiques + qwen3.5:4b en local + Claude) : il explore un dépôt de code, détecte les mauvaises pratiques (accessibilité, sécurité, Green IT, qualité, RGPD…) et génère un rapport d'audit avec fichier, ligne, sévérité et piste de correction.

## Lancer

```bash
pip install -r requirements.txt
python audit.py ../audit-finale --out reports/audit-finale.md
```

## Rapports livrés

- [reports/audit-finale.md](reports/audit-finale.md)
- [reports/audit-05-piscine.md](reports/audit-05-piscine.md)

Contexte et grille d'audit : [Doc/PROJET.md](Doc/PROJET.md). Règles d'équipe : [AGENTS.md](AGENTS.md).
