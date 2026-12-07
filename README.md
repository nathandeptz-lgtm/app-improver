# App Improver

Un agent IA qui rend une application web **plus rapide** et **plus agréable à utiliser**, et qui sait
aussi **créer un écran ou une fonctionnalité** à partir d'une description. Il travaille sur une
branche, mesure tout ce qu'il fait, et propose ses changements dans une **pull request** que tu
relis avant de fusionner.

Construit avec le [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk) (Python) et
Claude Opus 5.5.

## Ce qu'il fait

| Commande | Ce qui se passe |
|---|---|
| `app-improver audit` | Mesure et inspecte l'appli, écrit un rapport des problèmes classés par gravité. Ne modifie rien. |
| `app-improver improve --focus perf\|ui\|both` | Corrige les problèmes les plus rentables, un commit par amélioration, et ouvre une PR. |
| `app-improver build "Une page Paramètres avec mode sombre"` | Crée l'écran en réutilisant tes composants et ton style, ajoute les tests, le mesure, ouvre une PR. |
| `app-improver review --pr 42` | Lit les commentaires des relecteurs sur la PR et les applique. Aussi déclenché en commentant `/app-improver` sur la PR. |

## Ce qu'il fait mieux que les agents existants

J'ai regardé ce que font les agents de code connus (Aider, OpenHands, Devin, Copilot coding agent,
Claude Code Action) et les outils de perf (Lighthouse CI, Chrome DevTools pour agents). Leurs
défauts connus, et la réponse d'App Improver :

| Défaut fréquent | Ce que fait App Improver |
|---|---|
| L'agent juge ses propres résultats. | Le **code** mesure l'appli avant l'agent, puis **re-mesure seul après**. Les chiffres de la PR viennent de cette contre-mesure, pas de l'agent. |
| Une seule passe Lighthouse varie de ±5 à 10 points, donc on « améliore » du bruit. | **Médiane de 3 passes** (comme Lighthouse CI). L'écart entre passes est donné à l'agent et affiché dans la PR. |
| Des régressions passent inaperçues. | **Contrôle anti-régression** : baisse de score au-delà du bruit, ou budget cassé (LCP, CLS, TBT, scores min.), et la PR part en **brouillon** avec un avertissement. |
| Un gros diff, à prendre ou à laisser. | **Un commit par amélioration**, avec son gain chiffré (comme Aider). Chaque piste ratée est **annulée** et listée. Tu peux retirer un commit sans perdre les autres. |
| Le score labo ne reflète pas les vrais utilisateurs. | **Données terrain CrUX** (p75 sur 28 jours) utilisées pour choisir les priorités, si tu fournis une clé. |
| L'agent voit l'interface à l'aveugle. | **Captures mobile 390px et desktop 1280px**, que l'agent regarde vraiment, avec un **diff de pixels avant/après** pour repérer les changements visuels non voulus. |
| Causes de lenteur mal comprises. | **Chrome DevTools MCP** : traces de performance, phases du LCP, longues tâches. |
| L'agent planifié repropose chaque semaine la même PR refusée. | **Mémoire** : il lit les PR App Improver acceptées et refusées (et le dernier commentaire) avant de choisir. |
| Il faut tout refaire à la main après la revue. | **Mode review** : commente la PR, l'agent applique tes remarques sur la même branche. |
| Agents qui poussent, suppriment ou lisent des secrets. | **Garde-fous** : l'agent ne peut ni pousser, ni faire de `git` lui-même, ni toucher `.env`, les workflows CI, les fichiers protégés, ni lancer de script téléchargé. Ce qu'il n'a pas validé par un commit est jeté. |
| Coût qui dérape. | Plafond `max_budget_usd` et `max_turns` par passe. |

Trois sous-agents l'aident : `perf-auditor`, `ui-reviewer` (WCAG 2.2 AA) et `critic`, qui relit
le diff final comme un relecteur exigeant.

## Installation (en local)

```bash
pip install ./app-improver          # ou : pip install git+https://github.com/<toi>/app-improver
python -m playwright install chromium
ant auth login                      # ou : export ANTHROPIC_API_KEY=...
```

Node.js 18+ est nécessaire (Lighthouse et Chrome DevTools MCP passent par `npx`), ainsi que `gh`
connecté à GitHub pour ouvrir les PR.

Dans le dossier de ton appli, copie `examples/.app-improver.toml` à la racine et adapte les
commandes (build, démarrage, tests) et les pages à examiner. Puis :

```bash
app-improver audit                  # commence par là : aucun risque
app-improver improve --focus perf --no-pr   # commits en local, rien n'est poussé
```

Le rapport, les mesures Lighthouse brutes et les captures sont dans `.app-improver/` (jamais
commité).

## Installation sur GitHub (passe automatique chaque semaine)

1. Copie ce dossier dans ton dépôt sous `tools/app-improver/` (ou publie-le et mets son URL
   `git+https://…` dans la variable de dépôt `APP_IMPROVER_SOURCE`).
2. Copie `.github/workflows/app-improver.yml` dans `.github/workflows/` de ton dépôt.
3. Ajoute `.app-improver.toml` à la racine.
4. Secrets du dépôt : `ANTHROPIC_API_KEY` (obligatoire) et `CRUX_API_KEY` (facultatif, clé Google
   Cloud gratuite pour les données terrain).
5. Dans les réglages du dépôt, autorise GitHub Actions à créer des pull requests.

Ensuite : une PR chaque lundi, un bouton « Run workflow » pour lancer `audit`, `improve`, `build` ou
`review` à la demande, et `/app-improver` en commentaire sur une PR pour faire appliquer tes
remarques (réservé aux membres du dépôt).

## Coût

Une passe `improve` sur 3 pages coûte en général quelques dollars avec Claude Opus 5.5 en effort
`high`. Le plafond `max_budget_usd` (10 $ par défaut) arrête l'agent s'il est dépassé. Pour réduire
la facture : `effort = "medium"`, moins de pages, ou `lighthouse_runs = 1`.

## Limites honnêtes

- Les mesures de labo ne sont pas celles des vrais utilisateurs. Le gain réel se confirme dans les
  données terrain sur 28 jours. INP n'a pas d'équivalent labo : l'agent s'appuie sur TBT et les
  traces, sans promettre de gain INP.
- L'agent ne voit que ce que l'appli montre sans connexion. Pour des pages derrière un login, il
  faut une start_cmd qui démarre l'appli avec un compte de test.
- Chaque PR doit être relue par un humain. C'est voulu.

## Structure

```
app_improver/
  cli.py         commandes audit / improve / build / review
  agent.py       orchestration : référence, agent, contre-mesure, PR
  prompts.py     consignes de l'agent et format du rapport
  tools.py       outils de l'agent : mesure, capture, redémarrage, vérifs, commit, annulation
  measure.py     Lighthouse en médiane, CrUX, contrôle anti-régression
  guardrails.py  ce que l'agent n'a pas le droit de faire
  github.py      mémoire des PR, commentaires de revue, ouverture de PR
  app_runner.py  build et démarrage de l'appli cible
tests/           tests hors ligne (python -m pytest tests/)
examples/        configuration d'exemple
.github/workflows/app-improver.yml
```
