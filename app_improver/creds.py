"""Choix de l'identifiant Claude : clé API (Claude Console) ou abonnement Claude (Pro, Max…).

Ordre de Claude Code : ANTHROPIC_API_KEY passe avant CLAUDE_CODE_OAUTH_TOKEN. Pour que le jeton
d'abonnement (`claude setup-token`) serve vraiment, on retire la clé de l'environnement quand il le faut.

APP_IMPROVER_AUTH :
- auto (défaut) : jeton d'abonnement s'il est fourni, sinon clé API, sinon connexion locale (`claude`).
- subscription : abonnement uniquement (jeton ou connexion locale), la clé API est ignorée.
- api : clé API uniquement.

Le jeton d'abonnement est strictement personnel : il sert à faire tourner l'agent sur tes propres
projets avec ton propre abonnement. Ne le partage pas et ne t'en sers pas pour d'autres personnes
(conditions d'Anthropic) : chacun utilise sa clé ou son abonnement.
"""
from __future__ import annotations

import os


def select() -> str:
    """Prépare l'environnement et renvoie « abonnement » ou « clé API » (pour les journaux et la PR)."""
    for k in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"):
        if k in os.environ and not os.environ[k].strip():
            del os.environ[k]  # secret absent dans GitHub Actions = variable vide
    mode = os.environ.get("APP_IMPROVER_AUTH", "auto").strip().lower() or "auto"
    has_key = "ANTHROPIC_API_KEY" in os.environ
    has_token = "CLAUDE_CODE_OAUTH_TOKEN" in os.environ
    if mode == "api":
        if not has_key:
            raise SystemExit("APP_IMPROVER_AUTH=api mais ANTHROPIC_API_KEY est absente.")
        os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        return "clé API"
    if mode == "subscription" or has_token:
        os.environ.pop("ANTHROPIC_API_KEY", None)
        return "abonnement"
    return "clé API" if has_key else "abonnement"
