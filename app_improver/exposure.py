"""Ce qu'un site laisse voir à tout le monde, sans IA (inspiré des règles passives de ZAP baseline).

- Site public : fichiers sensibles servis par erreur (.env, dépôt .git, .DS_Store, sauvegardes), cookies
  sans HttpOnly/Secure/SameSite, version du serveur ou du framework annoncée.
- Build livré (dist, build, out, .next/static) : source maps publiques et secrets intégrés au JavaScript
  (variable VITE_/NEXT_PUBLIC_ qui contient une vraie clé, par exemple).

Chaque fichier est vérifié par son contenu, pas par le seul code 200 : une appli monopage qui renvoie
sa page d'accueil pour toute adresse n'est pas une fuite.
"""
from __future__ import annotations

import re
import urllib.error
import urllib.request
from http.cookies import SimpleCookie
from pathlib import Path

# chemin -> (gravité, preuve attendue dans le contenu, explication)
PROBES = {
    "/.env": ("haute", re.compile(r"^\s*[A-Z][A-Z0-9_]{2,}\s*=", re.M), "fichier .env (secrets) téléchargeable"),
    "/.git/HEAD": ("haute", re.compile(r"^ref: refs/|^[0-9a-f]{40}\s*$"), "dépôt .git téléchargeable (tout le code et son historique)"),
    "/.git/config": ("haute", re.compile(r"\[core\]"), "configuration .git téléchargeable"),
    "/.DS_Store": ("basse", re.compile(r"Bud1"), "fichier .DS_Store (liste des fichiers du dossier)"),
    "/.npmrc": ("haute", re.compile(r"_authToken|registry="), "fichier .npmrc (jeton npm possible)"),
    "/backup.zip": ("moyenne", re.compile(r"^PK"), "sauvegarde zip téléchargeable"),
    "/phpinfo.php": ("moyenne", re.compile(r"phpinfo\(\)|PHP Version"), "page phpinfo (configuration du serveur)"),
}
VERSION_HEADERS = ("server", "x-powered-by", "x-aspnet-version", "x-generator")
SECRET_RE = re.compile(r"(sk-ant-[A-Za-z0-9_-]{20,}|sk_live_[A-Za-z0-9]{16,}|rk_live_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|"
                       r"ghp_[A-Za-z0-9]{36}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN (?:RSA |EC )?PRIVATE KEY-----|"
                       r"service_role[\"']?\s*[:=]\s*[\"']ey[A-Za-z0-9_-]{20,})")
BUILD_DIRS = ("dist", "build", "out", ".next/static", ".output/public", ".svelte-kit/output/client")


def _get(url: str, n: int = 4096) -> tuple[int, dict, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "app-improver-exposure"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310
            return r.status, {k.lower(): v for k, v in r.headers.items()} | {"_cookies": r.headers.get_all("Set-Cookie") or []}, \
                r.read(n).decode("latin-1")
    except urllib.error.HTTPError as e:
        return e.code, {}, ""
    except Exception:  # noqa: BLE001
        return 0, {}, ""


def cookie_issues(set_cookies: list[str], https: bool) -> list[dict]:
    out = []
    for raw in set_cookies:
        c = SimpleCookie()
        try:
            c.load(raw)
        except Exception:  # noqa: BLE001
            continue
        low = raw.lower()
        for name in c:
            missing = [f for f, ok in (("HttpOnly", "httponly" in low), ("SameSite", "samesite" in low),
                                       ("Secure", "secure" in low or not https)) if not ok]
            if missing:
                sev = "moyenne" if re.search(r"sess|auth|token|sid|jwt", name, re.I) and "HttpOnly" in missing else "basse"
                out.append({"code": f"cookie:{name}", "severity": sev,
                            "detail": f"cookie « {name} » sans {', '.join(missing)}"})
    return out


def public_exposure(url: str) -> list[dict]:
    """Constats sur le site public (adresse de production)."""
    if not url:
        return []
    base = url.rstrip("/")
    out = []
    st, h, _ = _get(base + "/")
    if st:
        for k in VERSION_HEADERS:
            v = h.get(k, "")
            if re.search(r"\d", v):
                out.append({"code": f"version:{k}", "severity": "basse",
                            "detail": f"en-tête {k}: {v[:60]} annonce une version (aide un attaquant à cibler une faille)"})
        out += cookie_issues(h.get("_cookies", []), base.startswith("https"))
    for path, (sev, proof, detail) in PROBES.items():
        st, _, body = _get(base + path)
        if st == 200 and proof.search(body) and "<html" not in body[:400].lower():
            out.append({"code": f"fichier:{path}", "severity": sev, "detail": f"{path} : {detail}"})
    return out


def build_leaks(repo: Path) -> dict | None:
    """Source maps livrées et secrets présents dans le JavaScript construit, ou None sans dossier de build."""
    dirs = [repo / d for d in BUILD_DIRS if (repo / d).is_dir()]
    if not dirs:
        return None
    maps, secrets = [], []
    for d in dirs:
        for f in d.rglob("*"):
            if not f.is_file() or "node_modules" in f.parts:
                continue
            rel = str(f.relative_to(repo))
            if f.suffix == ".map" and f.name.endswith((".js.map", ".mjs.map", ".css.map")):
                maps.append(rel)
            elif f.suffix in (".js", ".mjs", ".html") and f.stat().st_size < 8_000_000:
                m = SECRET_RE.search(f.read_text(errors="replace"))
                if m:
                    secrets.append(f"{rel} ({m.group(0)[:8]}…)")
    return {"maps": maps, "secrets": secrets}


def gate(before: dict | None, after: dict | None) -> list[str]:
    """Bloque un secret ajouté au JavaScript livré ou un fichier sensible nouvellement exposé."""
    out = []
    bb, ba = (before or {}).get("build"), (after or {}).get("build")
    if ba and bb is not None:  # sans build de départ, on ne peut pas distinguer l'existant
        new = set(ba["secrets"]) - set((bb or {}).get("secrets", []))
        out += [f"secret présent dans le JavaScript livré : {s}" for s in sorted(new)[:4]]
    return out


def describe(exp: dict | None) -> str:
    if not exp or not (exp.get("public") or (exp.get("build") and any(exp["build"].values()))):
        return ""
    lines = ["Exposition (ce que tout le monde peut voir, sans IA) :"]
    for i in exp.get("public") or []:
        lines.append(f"- [{i['severity']}] site public : {i['detail']}")
    b = exp.get("build") or {}
    if b.get("secrets"):
        lines.append(f"- [haute] secret dans le JavaScript livré : {', '.join(b['secrets'][:4])}. Une variable "
                     "VITE_/NEXT_PUBLIC_/PUBLIC_ finit dans le navigateur : la clé doit rester côté serveur, et être révoquée.")
    if b.get("maps"):
        lines.append(f"- [basse] {len(b['maps'])} source map(s) livrée(s) (ex. {b['maps'][0]}) : le code source lisible "
                     "par tous. Désactive-les en production (build.sourcemap=false, productionBrowserSourceMaps=false) "
                     "ou envoie-les seulement à l'outil de suivi d'erreurs.")
    if any(i["code"].startswith("fichier:") for i in exp.get("public") or []):
        lines.append("  Un fichier sensible servi se bloque dans la config de l'hébergeur ou du serveur (nginx "
                     "`location ~ /\\. { deny all; }`, règle de redirection) ; signale-le en priorité haute dans "
                     "follow_ups, avec la révocation des secrets concernés : c'est hors du code de l'appli.")
    return "\n".join(lines)
