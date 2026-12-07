# Comparatif : ce que font les autres agents, ce qu'App Improver en a gardé

J'ai passé en revue 15 outils : des agents de code (Aider, SWE-agent, OpenHands, Cline, Claude Code,
Copilot coding agent, Devin), des générateurs d'applis (bolt.new / bolt.diy, Lovable, v0,
GPT-Engineer, Devika) et des outils de performance (Lighthouse CI, Unlighthouse, size-limit).
Pour chaque fonction, la question était simple : est-ce qu'elle rend un agent d'amélioration
d'appli plus fiable, plus utile ou moins cher ? Si oui, je l'ai intégrée. Sinon, j'explique pourquoi.

## Les fonctions retenues et intégrées

| Fonction | Vient de | Pourquoi c'est bon | Dans App Improver |
|---|---|---|---|
| Un commit par changement, retirable | Aider | Le relecteur garde ce qui marche et retire le reste, sans tout jeter. | Outil `commit_change`, un commit par amélioration avec son gain chiffré. |
| Points de retour en arrière | Cline (checkpoints) | Une piste ratée ne pollue pas la suite. | Outil `undo_last_change` ; ce qui n'est pas commité est jeté à la fin. |
| Lint à chaque modification | Aider, SWE-agent | SWE-agent a montré qu'un retour immédiat aide beaucoup le modèle ; une erreur vue tout de suite coûte moins qu'une erreur vue au build. | `lint_file_cmd` lancé après chaque modif, erreurs renvoyées aussitôt à l'agent. |
| Planifier, puis agir | Cline (Plan / Act), GPT-Engineer | L'humain choisit avant que l'agent code : moins de PR refusées. | `audit` numérote les constats, `improve --only 1,3` ne traite que ceux-là. |
| Règles propres au projet | Cline (`.clinerules`), OpenHands (microagents), Claude Code (`CLAUDE.md`) | Chaque projet a ses interdits (couleurs de marque, librairies…). | Fichier `APP_IMPROVER.md` lu à chaque passe, plus `CLAUDE.md`. |
| Issue → PR | OpenHands resolver, Copilot coding agent | Le moyen le plus naturel de demander une fonctionnalité. | Étiquette `app-improver` sur une issue, ou `build --issue 12` ; l'agent répond dans l'issue. |
| Appliquer les remarques de revue | Claude Code Action, Copilot | Évite de tout refaire à la main. | `/app-improver` en commentaire de PR, ou `review --pr 42`. |
| Améliorer la demande avant de coder | bolt (« prompt enhancer ») | Une demande floue donne du code flou. | En mode `build`, l'agent écrit d'abord une spec (états, cas limites, critères), jointe à la PR. |
| Partir d'une maquette | bolt, v0, Lovable | Plus rapide et plus juste qu'une description. | `build --image maquette.png` (répétable). |
| Découverte automatique des pages | Unlighthouse | On n'oublie pas de pages ; une seule page par type (`/produits/:id`). | `pages = ["auto"]` : sitemap puis liens internes. |
| Médiane de plusieurs passes | Lighthouse CI | Une passe isolée varie de plusieurs points. | `lighthouse_runs = 3`, écart affiché. |
| Budgets et statut bloquant | Lighthouse CI | Les régressions se voient avant la fusion. | Budgets (scores, LCP, TBT, CLS, poids JS) ; la PR passe en brouillon. |
| Garde sur toutes les PR | Lighthouse CI, size-limit | Protège aussi des PR écrites par des humains, sans coût d'IA. | `guard` : compare la branche à sa base et commente la PR. Gratuit. |
| Poids du JS et du CSS | size-limit, bundlewatch | Le premier poste de lenteur sur mobile. | Outil `bundle_report` et contrôle avant/après. |
| Accessibilité complète | axe-core (utilisé par les outils d'accessibilité) | Lighthouse ne teste qu'une partie des règles. | Outil `check_accessibility` (WCAG 2.2 A/AA). |
| Journal de session | Copilot coding agent | Comprendre après coup ce que l'agent a fait. | `.app-improver/session-*.jsonl`, gardé dans l'artefact du workflow. |
| Pas d'avalanche de PR | Renovate, Dependabot | Trop de PR en attente découragent la relecture. | `max_open_prs` (2 par défaut). |
| Exploration en parallèle | Cline (équipes), Devin | Audit perf et audit UI indépendants. | Sous-agents `perf-auditor`, `ui-reviewer`, `critic`. |
| Traces de performance | Chrome DevTools pour agents | Trouver la cause, pas seulement le symptôme. | Chrome DevTools MCP (déjà dans la version précédente). |
| Recherche web | Devika | Vérifier une API ou une bonne pratique récente. | `WebSearch` et `WebFetch` autorisés. |

## Les fonctions écartées, et pourquoi

| Fonction | Vient de | Pourquoi je ne l'ai pas prise |
|---|---|---|
| Choix entre plusieurs fournisseurs d'IA | bolt.diy, Cline, Aider | Les consignes et les outils sont réglés pour Claude. Le SDK sait déjà passer par AWS Bedrock ou Google Vertex si besoin, sans changer le code. |
| IDE dans le navigateur, aperçu en direct | bolt, Lovable, v0 | App Improver travaille en arrière-plan sur un vrai dépôt. Les aperçus par PR de Vercel ou Netlify font déjà ce travail. |
| Déploiement en un clic | bolt, Lovable | Contraire à la règle « un humain valide avant la mise en ligne ». |
| Carte du dépôt (tree-sitter) | Aider | Utile pour les petits contextes. Ici, la recherche de fichiers, les sous-agents et le contexte de 1 million de jetons suffisent. |
| Visionneuse de fichiers maison | SWE-agent | L'outil de lecture du Claude Agent SDK pagine déjà les gros fichiers. |
| Conteneur Docker pour chaque tâche | OpenHands, Codex | Sur GitHub, chaque passe tourne déjà dans une machine jetable, avec les garde-fous. Docker ajouterait de la mise en place pour peu de gain. À reconsidérer pour un usage local sur une machine sensible. |
| Plusieurs essais en parallèle, garder le meilleur | Codex, Devin | Multiplie le coût. Le cycle « essayer, mesurer, annuler si pas de gain » donne l'essentiel du bénéfice pour une fraction du prix. |
| Validation humaine de chaque commande | Cline | Impossible pour une passe planifiée la nuit. Remplacée par les garde-fous, la contre-mesure et la relecture de la PR. |
| Messagerie (Slack, Telegram…) | Cline | Les notifications GitHub suffisent. Facile à ajouter plus tard. |
| Intégrations Supabase, Stripe | bolt, Lovable | Utiles pour créer une appli de zéro, hors sujet pour en améliorer une existante. |
| Historique des scores dans un serveur | Lighthouse CI server | Demande d'héberger un serveur. Les tableaux dans chaque PR et les artefacts couvrent le besoin pour commencer. |
| Génération d'un projet complet d'un coup | GPT-Engineer | Produit du code difficile à relire. App Improver avance par petits changements vérifiés, ce qui est le contraire voulu. |

## Les défauts connus de ces outils, et la parade

| Défaut relevé | Parade dans App Improver |
|---|---|
| L'agent réécrit du code qui marchait (relevé sur bolt). | Consigne explicite, critic qui relit le diff, un commit par changement. |
| Coût qui s'emballe lors des cycles de correction (bolt). | Plafond `max_budget_usd`, `max_turns`, mode `guard` sans IA. |
| L'agent se juge lui-même. | Mesure de référence et contre-mesure faites par le code. |
| Score labo ≠ vrais utilisateurs. | Données terrain CrUX pour prioriser. |
| Les mêmes PR refusées reviennent. | Mémoire des PR acceptées et refusées. |

Sources : [Cline](https://raw.githubusercontent.com/cline/cline/main/README.md),
[SWE-agent, interface agent-ordinateur](https://princeton-nlp.github.io/SWE-agent/background/aci),
[Aider, lint](https://aider.chat/2024/05/22/linting.html),
[Lighthouse CI et Unlighthouse](https://unlighthouse.dev/learn-lighthouse/lhci-vs-unlighthouse),
[bolt.new, fonctions et limites](https://banani.co/blog/bolt-new-ai-review-and-alternatives),
[classement des agents de code](https://www.openhands.dev/blog/best-coding-agents),
[Chrome DevTools pour agents](https://developer.chrome.com/docs/devtools/agents/use-cases/lighthouse-audit),
[IA et Core Web Vitals](https://www.corewebvitals.io/pagespeed/ai-core-web-vitals-debugging).
