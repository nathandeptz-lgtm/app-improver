"""Sécurité de base, sans IA : dépendances vulnérables connues et en-têtes de sécurité HTTP.

Ce n'est pas un audit de sécurité : on repère ce qui est vérifiable automatiquement et fréquent
(paquet npm avec une faille publiée, page servie sans en-têtes de protection), et on bloque une PR
qui ajouterait une dépendance vulnérable grave.
"""
from __future__ import annotations

import json
import subprocess
import urllib.request
from pathlib import Path

# En-têtes recommandés (OWASP Secure Headers). HSTS n'a de sens qu'en HTTPS : vérifié sur le site public.
HEADERS = {
    "content-security-policy": ("moyenne", "pas de Content-Security-Policy (limite les injections de script)"),
    "x-content-type-options": ("basse", "pas de X-Content-Type-Options: nosniff"),
    "referrer-policy": ("basse", "pas de Referrer-Policy (fuite d'URL complètes vers les autres sites)"),
    "strict-transport-security": ("moyenne", "pas de Strict-Transport-Security (HSTS) sur le site public"),
}


def npm_audit(repo: Path) -> dict | None:
    """{critical, high, moderate, low, paquets: [...]} pour les dépendances de production, ou None."""
    if not (repo / "package-lock.json").exists():
        return None
    try:
        p = subprocess.run(["npm", "audit", "--omit=dev", "--json"], cwd=repo, capture_output=True, text=True, timeout=180)
        data = json.loads(p.stdout or "{}")
    except Exception:  # noqa: BLE001
        return None
    meta = (data.get("metadata") or {}).get("vulnerabilities") or {}
    vulns = data.get("vulnerabilities") or {}
    worst = sorted(((v.get("severity", ""), k) for k, v in vulns.items()),
                   key=lambda x: ["critical", "high", "moderate", "low", "info"].index(x[0]) if x[0] in
                   ["critical", "high", "moderate", "low", "info"] else 9)
    return {s: meta.get(s, 0) for s in ("critical", "high", "moderate", "low")} | {
        "paquets": [f"{k} ({s})" for s, k in worst[:8]]}


def header_issues(url: str, public: bool = False) -> list[dict]:
    from . import auth
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "app-improver-security", **auth.headers()})
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310
            h = {k.lower(): v for k, v in r.headers.items()}
    except Exception:  # noqa: BLE001
        return []
    out = []
    for name, (sev, detail) in HEADERS.items():
        if name == "strict-transport-security" and not (public and url.startswith("https")):
            continue
        if name not in h and not (name == "content-security-policy" and "content-security-policy-report-only" in h):
            out.append({"code": name, "severity": sev, "detail": detail})
    if "x-frame-options" not in h and "frame-ancestors" not in h.get("content-security-policy", ""):
        out.append({"code": "clickjacking", "severity": "basse",
                    "detail": "ni X-Frame-Options ni frame-ancestors : la page peut être affichée dans un cadre d'un autre site"})
    return out


def security_audit(repo: Path, base_url: str, production_url: str = "") -> dict:
    from .scanners import code_scan
    res = {"npm": npm_audit(repo), "headers": header_issues(base_url.rstrip("/") + "/"), "code": code_scan(repo, history=True)}
    from .exposure import build_leaks, public_exposure
    res["exposure"] = {"public": public_exposure(production_url), "build": build_leaks(repo)}
    if production_url:
        res["headers_public"] = header_issues(production_url, public=True)
    return res


def security_gate(before: dict | None, after: dict | None) -> list[str]:
    """Bloque une PR qui ajoute une faille connue grave (critique ou haute) dans les dépendances."""
    from .exposure import gate as exposure_gate
    from .scanners import gate as code_gate
    if not before or not after:
        return []
    if not before.get("npm") or not after.get("npm"):
        return code_gate(before.get("code"), after.get("code")) + exposure_gate(before.get("exposure"), after.get("exposure"))
    out = []
    for sev, label in (("critical", "critique"), ("high", "haute")):
        b, a = before["npm"].get(sev, 0), after["npm"].get(sev, 0)
        if a > b:
            out.append(f"dépendances : failles de gravité {label} {b} → {a} ({', '.join(after['npm']['paquets'][:3])})")
    return out + code_gate(before.get("code"), after.get("code")) + exposure_gate(before.get("exposure"), after.get("exposure"))


def describe(sec: dict | None) -> str:
    if not sec:
        return ""
    lines = ["Sécurité de base (sans IA) :"]
    n = sec.get("npm")
    if n:
        lines.append(f"- dépendances de production : {n['critical']} critique(s), {n['high']} haute(s), "
                     f"{n['moderate']} moyenne(s)" + (f" ; ex. {', '.join(n['paquets'][:4])}" if n["paquets"] else ""))
    for key, where in (("headers", "appli locale"), ("headers_public", "site public")):
        if sec.get(key):
            lines.append(f"- en-têtes absents ({where}) : " + "; ".join(i["detail"] for i in sec[key]))
    from .exposure import describe as exposure_describe
    if exposure_describe(sec.get("exposure")):
        lines.append(exposure_describe(sec.get("exposure")))
    from .scanners import describe as code_describe
    if sec.get("code") and code_describe(sec["code"]):
        lines.append(code_describe(sec["code"]))
    if n and (n["critical"] or n["high"]):
        lines.append("À FAIRE dans cette passe (commit séparé) : supprime les failles critiques et hautes des "
                     "dépendances de production. Monte la version du paquet en cause vers la version corrigée "
                     "(`npm audit` la donne ; `npm install paquet@version` met aussi package-lock.json à jour), "
                     "ou retire le paquet s'il n'est plus utilisé. Vérifie ensuite avec `npm audit --omit=dev` "
                     "et les tests. Si la seule correction est une version majeure, signale-le dans follow_ups.")
    lines.append("Corrige une faille de dépendance par une mise à jour mineure/corrective quand elle existe "
                 "(npm audit fix sans --force), tests à l'appui. Les en-têtes se règlent dans la config "
                 "du serveur ou de l'hébergeur (next.config headers(), vercel.json, netlify.toml, _headers, "
                 "nginx) : propose-les, mais une CSP stricte peut casser des scripts tiers, teste-la en "
                 "Content-Security-Policy-Report-Only d'abord.")
    return "\n".join(lines)


def render_table(before: dict | None, after: dict | None) -> str:
    if not before:
        return ""
    lines = ["## Sécurité de base (avant → après)\n"]
    nb, na = before.get("npm"), (after or {}).get("npm")
    if nb:
        def f(n):
            return f"{n['critical']} critique, {n['high']} haute, {n['moderate']} moyenne" if n else "–"
        lines.append(f"- Failles connues dans les dépendances : {f(nb)} → {f(na)}")
    hb, ha = len(before.get("headers", [])), len((after or {}).get("headers", [])) if after else None
    lines.append(f"- En-têtes de sécurité manquants (appli) : {hb} → {ha if ha is not None else '–'}")
    from .scanners import render_line
    if render_line(before.get("code"), (after or {}).get("code")):
        lines.append(render_line(before.get("code"), (after or {}).get("code")))
    eb, ea = before.get("exposure") or {}, (after or {}).get("exposure") or {}
    if eb.get("public"):
        lines.append("- Exposé sur le site public : " + "; ".join(i["detail"] for i in eb["public"][:6]))
    if (eb.get("build") or {}).get("secrets") or (ea.get("build") or {}).get("secrets"):
        lines.append(f"- Secrets dans le JavaScript livré : {len((eb.get('build') or {}).get('secrets', []))} → "
                     f"{len((ea.get('build') or {}).get('secrets', [])) if ea.get('build') else '–'}")
    if before.get("headers_public"):
        lines.append("- Site public : " + "; ".join(i["detail"] for i in before["headers_public"]))
    return "\n".join(lines) + "\n"
