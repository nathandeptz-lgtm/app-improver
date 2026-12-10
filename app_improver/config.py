"""Configuration de l'agent, lue depuis `.app-improver.toml` à la racine de l'appli cible."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_FILE = ".app-improver.toml"


@dataclass
class AppConfig:
    # Commandes de l'appli cible (laissez vide ce qui n'existe pas)
    install_cmd: str = ""            # ex. "npm ci"
    build_cmd: str = ""              # ex. "npm run build"
    start_cmd: str = ""              # ex. "npm run preview -- --port 4173"
    test_cmd: str = ""               # ex. "npm test"
    lint_cmd: str = ""               # ex. "npm run lint"
    url: str = "http://localhost:3000"
    pages: list[str] = field(default_factory=lambda: ["/"])  # pages à auditer, ou ["auto"]
    max_pages: int = 8               # en mode "auto" : pages découvertes à mesurer au plus
    dist_dir: str = ""               # dossier du build (ex. "dist") pour suivre le poids du JS/CSS
    lint_file_cmd: str = ""
    login: dict = field(default_factory=dict)  # connexion pour mesurer les pages privées, cf. auth.py
    interactions: list[dict] = field(default_factory=list)  # clics/saisies à chronométrer (INP), cf. interactions.py
    journeys: list[dict] = field(default_factory=list)  # parcours rejoués avant/après, cf. journeys.py
    flows: list[str] = field(default_factory=list)  # parcours à garder fonctionnels, en langage courant          # lint d'un fichier après chaque modif, ex. "npx eslint {file}"
    ready_timeout_s: int = 90
    production_url: str = ""         # URL publique, pour les données terrain CrUX (CRUX_API_KEY)

    # Mesure
    lighthouse_runs: int = 3         # passes par mesure, on garde la médiane
    max_score_drop: int = 3          # baisse de score tolérée (bruit) avant de bloquer la PR
    budgets: dict = field(default_factory=dict)  # ex. {"performance": 90, "lcp_ms": 2500, "cls": 0.1}
    devtools_mcp: bool = True        # donne à l'agent Chrome DevTools MCP (traces, phases du LCP)

    # Agent
    # "auto" : Sonnet 5.5 pour tous les modes (au banc : même qualité qu'Opus pour ~4× moins cher, y
    # compris pour créer des écrans), Opus en passe de secours. Ou un identifiant précis.
    model: str = "auto"
    escalate_model: str = "claude-opus-5-5"  # passe de secours si la première n'aboutit pas ("" = jamais)
    max_minutes: int = 20            # durée max d'une passe ; ce qui est déjà commité est gardé
    effort: str = "high"             # low | medium | high | xhigh | max
    max_turns: int = 120
    max_budget_usd: float = 10.0
    max_changes: int = 5             # nombre max d'améliorations par PR

    # Garde-fous
    protected_paths: list[str] = field(
        default_factory=lambda: [".env", ".env.*", "*.pem", ".github/workflows/*", "package-lock.json"]
    )
    base_branch: str = "main"
    branch_prefix: str = "app-improver"
    draft_pr: bool = False
    max_open_prs: int = 2            # n'ouvre pas de nouvelle PR si autant attendent déjà une relecture
    rules_file: str = "APP_IMPROVER.md"
    memory_file: str = ".github/app-improver-memory.md"  # leçons apprises, mises à jour via les PR
    max_rounds: int = 3              # mode --target : passes successives au plus pour atteindre la cible  # consignes propres au projet, lues à chaque passe
    visual: bool = True              # captures avant/après comparées (bruit retiré), pour la PR et le bilan
    ux: bool = True                  # interface et fonctions : mise en page, boutons, liens, erreurs (sans IA)
    security: bool = True            # dépendances vulnérables + en-têtes de sécurité (sans IA)
    slow_mobile: bool = True         # une mesure « téléphone lent en 3G lente » avant/après
    repair_round: bool = True        # une passe pour corriger une régression trouvée par les garde-fous

    @classmethod
    def load(cls, repo: Path) -> "AppConfig":
        path = repo / CONFIG_FILE
        if not path.exists():
            return cls()
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        flat: dict = {}
        for section in ("app", "agent", "measure", "guardrails"):
            flat.update(data.get(section, {}))
        if "budgets" in data:
            flat["budgets"] = data["budgets"]
        known = {f for f in cls.__dataclass_fields__}
        unknown = set(flat) - known
        if unknown:
            raise ValueError(f"Clés inconnues dans {CONFIG_FILE}: {sorted(unknown)}")
        return cls(**flat)
