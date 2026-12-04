"""Contrôle d'accès et authentification (IDOR, route sans auth, brute force, CSRF, jetons) : Claude, inter-fichiers."""
from core.contracts import Check

CHECK = Check(id="secu.controle_acces", axis="securite", kind="llm_cloud",
              applies_to=["*.js", "*.ts", "*.py", "*.php"], prompt="secu_controle_acces.md",
              refs=["OWASP A01", "OWASP A07", "CWE-639", "CWE-862", "CWE-307", "CWE-352"])
