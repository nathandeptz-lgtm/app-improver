"""`app-improver init` : écrit `.app-improver.toml` tout seul, puis vérifie que tout tourne (sans IA).

Sur une vraie appli, le premier obstacle n'est pas l'agent mais la configuration : quelle commande lance
l'appli, sur quel port, quelles pages, faut-il se connecter. Les outils du marché se branchent en un clic ;
ici, `init` devine tout ce qui se devine depuis le dépôt (package.json, framework, lockfile, Python),
démarre l'appli, découvre les pages, repère une page de connexion, et n'écrit pas de secret : les
identifiants d'un compte de TEST sont lus dans des variables d'environnement.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path

# framework → (commande de démarrage après build, port par défaut, dossier du build)
FRAMEWORKS = [
    ("next", "Next.js", "npm run start -- -p {port}", 3000, ".next"),
    ("nuxt", "Nuxt", "node .output/server/index.mjs", 3000, ".output"),
    ("@sveltejs/kit", "SvelteKit", "npm run preview -- --port {port} --strictPort", 4173, ".svelte-kit/output"),
    ("astro", "Astro", "npm run preview -- --port {port}", 4321, "dist"),
    ("@remix-run/react", "Remix", "npm run start", 3000, "build"),
    ("@angular/core", "Angular", "npx http-server dist -p {port} -s", 4200, "dist"),
    ("vite", "Vite", "npm run preview -- --port {port} --strictPort", 4173, "dist"),
    ("react-scripts", "Create React App", "npx serve -s build -l {port}", 3000, "build"),
]


def _pm(repo: Path) -> tuple[str, str]:
    """Gestionnaire de paquets : (commande d'installation, préfixe pour lancer un script)."""
    if (repo / "pnpm-lock.yaml").exists():
        return "pnpm install --frozen-lockfile", "pnpm"
    if (repo / "yarn.lock").exists():
        return "yarn install --frozen-lockfile", "yarn"
    if (repo / "bun.lockb").exists() or (repo / "bun.lock").exists():
        return "bun install", "bun run"
    return ("npm ci" if (repo / "package-lock.json").exists() else "npm install"), "npm run"


def detect(repo: Path, port: int | None = None) -> dict:
    """Ce qui se devine sans rien lancer. Renvoie les réglages et des remarques pour l'humain."""
    cfg: dict = {}
    notes: list[str] = []
    pkg_file = repo / "package.json"
    if pkg_file.exists():
        pkg = json.loads(pkg_file.read_text(encoding="utf-8"))
        scripts = pkg.get("scripts", {})
        deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
        install, run = _pm(repo)
        cfg["install_cmd"] = install
        fw = next((f for f in FRAMEWORKS if f[0] in deps), None)
        p = port or (fw[3] if fw else 3000)
        if "build" in scripts:
            cfg["build_cmd"] = f"{run} build"
        if fw:
            notes.append(f"Framework : {fw[1]}.")
            start = fw[2].format(port=p).replace("npm run", run)
            cfg["start_cmd"] = start
            if "build" in scripts:
                cfg["dist_dir"] = fw[4]
        elif "start" in scripts:
            cfg["start_cmd"] = f"{run} start"
            notes.append("Pas de framework reconnu : `start` utilisé ; vérifie le port.")
        elif "dev" in scripts:
            cfg["start_cmd"] = f"{run} dev"
            notes.append("Seul un serveur de développement existe : les mesures de vitesse seront pessimistes "
                         "(code non minifié). Ajoute un script de production si possible.")
        cfg["url"] = f"http://localhost:{p}"
        if "test" in scripts and "no test specified" not in scripts["test"]:
            cfg["test_cmd"] = f"{run} test"
        for k in ("lint", "typecheck", "check"):
            if k in scripts:
                cfg["lint_cmd"] = f"{run} {k}"
                break
    elif (repo / "manage.py").exists():
        cfg.update(start_cmd=f"python manage.py runserver {port or 8000}", url=f"http://localhost:{port or 8000}")
        notes.append("Django : pense à une base de données de test (jamais la vraie).")
    elif (reqs := " ".join((repo / f).read_text(encoding="utf-8", errors="ignore").lower()
                            for f in ("requirements.txt", "pyproject.toml") if (repo / f).exists())) and (
            "flask" in reqs or "fastapi" in reqs):
        p = port or (5000 if "flask" in reqs else 8000)
        main = next((f[:-3] for f in ("app.py", "main.py", "server.py", "wsgi.py") if (repo / f).exists()), "app")
        cfg.update(start_cmd=(f"flask --app {main} run -p {p}" if "flask" in reqs else f"uvicorn {main}:app --port {p}"),
                   url=f"http://localhost:{p}")
        notes.append(("Flask" if "flask" in reqs else "FastAPI") + " : vérifie le module de l'appli et utilise une base de test.")
    elif any((repo / f).exists() for f in ("index.html", "public/index.html")):
        root = "." if (repo / "index.html").exists() else "public"
        p = port or 8080
        cfg.update(start_cmd=f"python3 -m http.server {p} -d {root}", url=f"http://localhost:{p}")
        notes.append("Site statique servi tel quel.")
    else:
        notes.append("Impossible de deviner comment lancer l'appli : renseigne start_cmd et url.")
    cfg["pages"] = ["auto"]
    return {"config": cfg, "notes": notes}


def probe(url: str, pages: list[str]) -> dict:
    """Une fois l'appli lancée : pages qui répondent, redirection vers une page de connexion."""
    out = {"ok": [], "errors": [], "login": None}
    for page in pages:
        try:
            with urllib.request.urlopen(url.rstrip("/") + page, timeout=15) as r:  # noqa: S310 (appli locale)
                final = r.geturl()
                body = r.read(400_000).decode("utf-8", "replace").lower()
                if re.search(r"/(login|connexion|signin|sign-in|auth)\b", final) or (
                        'type="password"' in body and page in ("/", "")):
                    out["login"] = urllib.request.urlparse(final).path or page
                out["ok"].append(page)
        except urllib.error.HTTPError as e:
            out["errors"].append(f"{page} : HTTP {e.code}")
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"{page} : {str(e)[:80]}")
    return out


def render_toml(cfg: dict, login_page: str | None, notes: list[str]) -> str:
    def q(v):
        return json.dumps(v, ensure_ascii=False)
    lines = ["# Écrit par `app-improver init` : relis et ajuste. Aucune donnée secrète ici.",
             *[f"# {n}" for n in notes], "[app]"]
    for k in ("install_cmd", "build_cmd", "start_cmd", "test_cmd", "lint_cmd", "url", "pages", "dist_dir"):
        if cfg.get(k):
            lines.append(f"{k:<12}= {q(cfg[k])}")
    lines.append('# production_url = "https://exemple.fr"   # domaine public : canonical, sitemap, données réelles')
    if login_page:
        lines += ["# Les pages demandent une connexion : compte de TEST seulement, identifiants lus dans",
                  "# l'environnement (APP_IMPROVER_EMAIL / APP_IMPROVER_PASSWORD), jamais écrits ici.",
                  f'login = {{ page = {q(login_page)}, steps = [',
                  '    { fill = "input[type=email], input[name*=mail]", text = "$APP_IMPROVER_EMAIL" },',
                  '    { fill = "input[type=password]", text = "$APP_IMPROVER_PASSWORD" },',
                  '    { click = "button[type=submit]" },',
                  # Preuve de connexion : sans elle, une connexion ratée passerait inaperçue et chaque écran
                  # serait mesuré sur la page de connexion. Texte VISIBLE une fois connecté.
                  '], success = "text=/Se déconnecter|Déconnexion|Mon compte|Log out|Sign out/i" }']
    lines += ["# Parcours à garder fonctionnels, en langage courant (l'agent en fait des parcours rejoués) :",
              '# flows = ["Se connecter puis ouvrir le tableau de bord"]',
              "", "[agent]", "max_budget_usd = 3.0", "max_changes  = 5",
              "", "[guardrails]", 'protected_paths = [".env", ".env.*", "migrations/", ".app-improver.toml"]', ""]
    return "\n".join(lines)


def run_init(repo: Path, port: int | None = None, force: bool = False, start: bool = True) -> int:
    from .app_runner import AppRunner, run
    from .config import AppConfig
    from .discover import discover_pages
    repo = repo.resolve()
    target = repo / ".app-improver.toml"
    if target.exists() and not force:
        print(f"{target} existe déjà (--force pour le remplacer).")
        return 1
    d = detect(repo, port)
    cfg, notes = d["config"], d["notes"]
    print("Détecté :\n" + "\n".join(f"  {k} = {v}" for k, v in cfg.items()))
    login_page = None
    if start and cfg.get("start_cmd"):
        target.write_text(render_toml(cfg, None, notes), encoding="utf-8")  # pour que AppRunner le lise
        c = AppConfig.load(repo)
        if c.install_cmd:
            print(f"Installation : {c.install_cmd}")
            run(c.install_cmd, repo)
        runner = AppRunner(repo, c)
        try:
            print(runner.start())
            if runner.is_up():
                pages = discover_pages(c.url, 8)
                p = probe(c.url, pages)
                login_page = p["login"]
                cfg["pages"] = p["ok"] or ["/"]
                print(f"Pages trouvées : {', '.join(cfg['pages'])}")
                for e in p["errors"]:
                    notes.append(f"Page en erreur au démarrage : {e}")
                if login_page:
                    notes.append(f"Connexion demandée ({login_page}) : renseigne un compte de TEST dans l'environnement.")
            else:
                notes.append("L'appli n'a pas répondu : vérifie start_cmd et url.")
        finally:
            runner.stop()
    target.write_text(render_toml(cfg, login_page, notes), encoding="utf-8")
    print(f"\nÉcrit : {target}\n" + "\n".join(f"- {n}" for n in notes))
    print("Suite : `app-improver audit` (lecture seule) pour un premier rapport.")
    return 0
