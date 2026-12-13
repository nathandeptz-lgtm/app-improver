"""Ligne de commande : app-improver audit | improve | build."""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from .agent import run_agent


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="app-improver",
        description="Agent Claude qui audite et améliore les performances et l'interface d'une appli web.",
    )
    p.add_argument("--repo", type=Path, default=Path.cwd(), help="Dossier de l'appli cible (défaut : dossier courant)")
    p.add_argument("--quiet", action="store_true")
    sub = p.add_subparsers(dest="mode", required=True)

    it = sub.add_parser("init", help="Écrit .app-improver.toml tout seul (lance l'appli, trouve les pages), sans IA")
    it.add_argument("--port", type=int, help="Port de l'appli (défaut : celui du framework)")
    it.add_argument("--force", action="store_true", help="Remplace un .app-improver.toml existant")
    it.add_argument("--sans-lancer", action="store_true", help="Ne lance pas l'appli (détection seule)")

    a = sub.add_parser("audit", help="Audite sans rien modifier et écrit un rapport")
    a.add_argument("--focus", choices=["perf", "ui", "seo", "both"], default="both")

    i = sub.add_parser("improve", help="Applique des améliorations vérifiées et ouvre une PR")
    i.add_argument("--focus", choices=["perf", "ui", "seo", "both"], default="both")
    i.add_argument("--target", default="", help="Objectif chiffré, ex. \"LCP<2500, performance>=90\" : "
                   "l'agent enchaîne les passes (max_rounds) jusqu'à l'atteindre")
    i.add_argument("--no-pr", action="store_true", help="Commite en local sans pousser ni ouvrir de PR")
    i.add_argument("--only", help="Plan validé : numéros des constats du dernier audit à traiter, ex. 1,3,4")

    b = sub.add_parser("build", help="Crée un écran ou une fonctionnalité à partir d'une description")
    b.add_argument("description", nargs="?", default="",
                   help='ex. "Une page Paramètres avec mode sombre et choix de langue"')
    b.add_argument("--issue", type=int, help="Prend la demande dans une issue GitHub (et y répond)")
    b.add_argument("--image", action="append", default=[], help="Maquette ou capture de référence (répétable)")
    b.add_argument("--no-pr", action="store_true")

    r = sub.add_parser("review", help="Applique les remarques des relecteurs sur une PR d'App Improver")
    r.add_argument("--pr", type=int, required=True, help="Numéro de la PR")
    r.add_argument("--no-pr", action="store_true", help="Ne pousse pas les commits")

    v = sub.add_parser("verify", help="Teste une PR (même humaine) comme un testeur : verdict et bugs reproduits")
    v.add_argument("--pr", type=int, help="Numéro de la PR (commente le verdict dessus)")
    v.add_argument("--description", default="", help="Ce que la PR est censée faire (défaut : texte de la PR)")
    v.add_argument("--no-pr", action="store_true", help="Ne commente pas")

    g = sub.add_parser("guard", help="Compare une branche à sa base (perf, accessibilité, poids), sans IA")
    g.add_argument("--base", help="Référence de base (défaut : origin/<base_branch>)")
    g.add_argument("--pr", type=int, help="Commente le résultat sur cette PR")

    tp = sub.add_parser("tests", help="Écrit les parcours utilisateur en tests Playwright (tests/app-improver.spec.ts), sans IA")
    tp.add_argument("--force", action="store_true", help="Écrit le fichier même si @playwright/test n'est pas installé")

    dp = sub.add_parser("deps", help="Mises à jour de dépendances sans risque (tests et build à chaque pas), sans IA")
    dp.add_argument("--no-pr", action="store_true", help="Garde la branche en local")

    bn = sub.add_parser("bench", help="Compare plusieurs modèles sur les applis de test")
    bn.add_argument("--models", default="opus,sonnet,haiku", help="ex. opus,sonnet,haiku ou des identifiants complets")
    bn.add_argument("--apps", default="", help="Applis de test (défaut : toutes)")
    bn.add_argument("--effort", default="high")
    bn.add_argument("--repeat", type=int, default=1, help="Essais par couple appli × modèle")
    bn.add_argument("--out", type=Path, default=Path("bench-results"))

    sv = sub.add_parser("suivi", help="Vitesse chez les vrais visiteurs avant/après une mise en ligne (CrUX)")
    sv.add_argument("--depuis", help="Date de mise en ligne AAAA-MM-JJ (défaut : dernière PR App Improver fusionnée)")
    sv.add_argument("--url", help="Page ou site public (défaut : production_url de la config)")

    args = p.parse_args(argv)
    if args.mode == "init":
        from .init import run_init
        return run_init(args.repo, port=args.port, force=args.force, start=not args.sans_lancer)
    if args.mode == "tests":
        from .config import AppConfig
        from .journeys import SPEC, export, has_playwright_test, load, to_playwright
        repo = args.repo.resolve()
        js = [j for j in load(repo, AppConfig.load(repo)) if not j.get("invalid")]
        if not js:
            print("Aucun parcours (journeys dans .app-improver.toml ou .github/app-improver-parcours.json).")
            return 1
        if has_playwright_test(repo):
            print(f"{len(js)} parcours écrits dans {export(repo, AppConfig.load(repo))}")
        elif args.force:
            (repo / SPEC).parent.mkdir(parents=True, exist_ok=True)
            (repo / SPEC).write_text(to_playwright(js), encoding="utf-8")
            print(f"{len(js)} parcours écrits dans {repo / SPEC}. Installe le lanceur : npm i -D @playwright/test, "
                  "puis npx playwright install chromium et npx playwright test.")
        else:
            print("Le projet n'utilise pas @playwright/test : ajoute --force pour écrire le fichier quand même.")
        return 0
    if args.mode == "deps":
        from .deps import render, run_deps
        res = run_deps(args.repo, open_pr=not args.no_pr)
        print(res.get("error") or ((res.get("message", "") + "\n\n") if res.get("message") else "") + render(res))
        if res.get("pr_url"):
            print(res["pr_url"])
        return 1 if res.get("error") else 0
    if args.mode == "suivi":
        return _suivi(args)
    if args.mode == "bench":
        from .bench import list_apps, run_bench
        apps = [a for a in args.apps.split(",") if a] or list_apps()
        rows = asyncio.run(run_bench(args.models.split(","), apps, args.effort, args.out, args.repeat))
        print((args.out / "results.md").read_text(encoding="utf-8"))
        return 0 if all(not r.get("error") for r in rows) else 1
    if args.mode == "guard":
        from .guard import run_guard
        return asyncio.run(run_guard(args.repo, args.base, args.pr))
    if args.mode == "build" and not (args.description or args.issue):
        p.error("build demande une description ou --issue")
    try:
        result = asyncio.run(run_agent(
            repo=args.repo,
            mode=args.mode,
            focus=getattr(args, "focus", "both"),
            description=getattr(args, "description", ""),
            pr_number=getattr(args, "pr", None),
            issue_number=getattr(args, "issue", None),
            images=getattr(args, "image", None),
            target=getattr(args, "target", ""),
            selected=[int(x) for x in args.only.split(",")] if getattr(args, "only", None) else None,
            open_pr=not getattr(args, "no_pr", False),
            verbose=not args.quiet,
        ))
    except RuntimeError as e:
        print(f"[app-improver] Erreur : {e}", file=sys.stderr)
        return 1

    rep = result.report
    print("\n=== Rapport ===")
    print(rep.get("summary", "(pas de résumé)"))
    print(f"Constats : {len(rep.get('findings', []))} · commits : {len(result.commits)} · "
          f"annulés : {len(result.reverted)}")
    if args.mode == "audit":
        for n, f in enumerate(rep.get("findings", []), 1):
            print(f"  {n}. [{f.get('severity')}] {f.get('problem')}")
        if rep.get("findings"):
            print("Pour appliquer certains points : app-improver improve --only 1,3")
    if args.mode == "verify":
        print(f"Verdict : {rep.get('verdict', '?')}")
        for f in rep.get("findings", []):
            print(f"  - [{f.get('severity')}] {f.get('problem')}")
    for x in result.regressions:
        print(f"⚠️  {x}")
    print(f"Rapport complet : {args.repo / '.app-improver' / f'report-{args.mode}.md'}")
    if result.pr_url:
        print(f"PR : {result.pr_url}")
    return 0


def _suivi(args) -> int:
    import datetime as dt
    import subprocess
    from .config import AppConfig
    from .followup import compare, history, render
    url = args.url or AppConfig.load(args.repo).production_url
    if not url:
        print("Indique --url ou production_url dans .app-improver.toml.", file=sys.stderr)
        return 1
    since = args.depuis
    if not since:
        since = subprocess.run(["git", "log", "--merges", "-1", "--format=%cs", "--grep=app-improver/"],
                               cwd=args.repo, capture_output=True, text=True).stdout.strip()
    if not since:
        print("Aucune PR App Improver fusionnée trouvée : indique --depuis AAAA-MM-JJ.", file=sys.stderr)
        return 1
    hist = history(url)
    if not hist:
        print("Pas de données CrUX (CRUX_API_KEY absente, ou pas assez de visiteurs Chrome).", file=sys.stderr)
        return 1
    print(render(compare(hist, dt.date.fromisoformat(since))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
