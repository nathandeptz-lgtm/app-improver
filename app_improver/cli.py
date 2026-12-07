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

    a = sub.add_parser("audit", help="Audite sans rien modifier et écrit un rapport")
    a.add_argument("--focus", choices=["perf", "ui", "both"], default="both")

    i = sub.add_parser("improve", help="Applique des améliorations vérifiées et ouvre une PR")
    i.add_argument("--focus", choices=["perf", "ui", "both"], default="both")
    i.add_argument("--no-pr", action="store_true", help="Commite en local sans pousser ni ouvrir de PR")

    b = sub.add_parser("build", help="Crée un écran ou une fonctionnalité à partir d'une description")
    b.add_argument("description", help='ex. "Une page Paramètres avec mode sombre et choix de langue"')
    b.add_argument("--no-pr", action="store_true")

    r = sub.add_parser("review", help="Applique les remarques des relecteurs sur une PR d'App Improver")
    r.add_argument("--pr", type=int, required=True, help="Numéro de la PR")
    r.add_argument("--no-pr", action="store_true", help="Ne pousse pas les commits")

    args = p.parse_args(argv)
    try:
        result = asyncio.run(run_agent(
            repo=args.repo,
            mode=args.mode,
            focus=getattr(args, "focus", "both"),
            description=getattr(args, "description", ""),
            pr_number=getattr(args, "pr", None),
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
    for x in result.regressions:
        print(f"⚠️  {x}")
    print(f"Rapport complet : {args.repo / '.app-improver' / f'report-{args.mode}.md'}")
    if result.pr_url:
        print(f"PR : {result.pr_url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
