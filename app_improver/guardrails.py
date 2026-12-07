"""Garde-fous appliqués à chaque appel d'outil de l'agent (hook PreToolUse)."""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from .config import AppConfig

BLOCKED_BASH = [
    (r"\bgit\s+(commit|push|reset\s+--hard|rebase|checkout\s+-B|branch\s+-D|tag)\b", "git est géré par l'outil"),
    (r"\bgh\s+(pr|release|repo)\b", "les PR sont ouvertes par l'outil"),
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+(/|~|\.\.?)(\s|$)", "suppression récursive dangereuse"),
    (r"\b(curl|wget)\b[^|]*\|\s*(ba|z)?sh\b", "exécution d'un script téléchargé"),
    (r"\bnpm\s+publish\b|\bnpx\s+.*\bdeploy\b|\bvercel\b.*--prod", "publication ou déploiement"),
    (r"\b(printenv|env)\b\s*$|cat\s+[^|]*\.env", "lecture de secrets"),
]


def _deny(reason: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Bloqué par les garde-fous d'App Improver : {reason}",
        }
    }


def make_guard(repo: Path, cfg: AppConfig, read_only: bool):
    repo = repo.resolve()

    def protected(path_str: str) -> str | None:
        p = Path(path_str)
        p = (repo / p).resolve() if not p.is_absolute() else p.resolve()
        try:
            rel = p.relative_to(repo).as_posix()
        except ValueError:
            return "fichier hors du dépôt"
        if rel.startswith(".git/"):
            return "dossier .git"
        for pat in cfg.protected_paths:
            if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(p.name, pat):
                return f"fichier protégé ({pat})"
        return None

    async def guard(input_data, tool_use_id, context):
        name = input_data.get("tool_name", "")
        args = input_data.get("tool_input", {}) or {}
        if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            if read_only:
                return _deny("mode audit, aucune modification autorisée")
            path = args.get("file_path") or args.get("notebook_path") or ""
            why = protected(path)
            if why:
                return _deny(f"{why} : {path}")
        elif name == "Bash":
            cmd = args.get("command", "")
            for pattern, why in BLOCKED_BASH:
                if re.search(pattern, cmd):
                    return _deny(why)
        return {}

    return guard
