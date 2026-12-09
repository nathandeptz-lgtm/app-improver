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
| `app-improver audit` | Mesure et inspecte l'appli, écrit un rapport des problèmes numérotés et classés par gravité. Ne modifie rien. |
| `app-improver improve --focus perf\|ui\|both` | Corrige les problèmes les plus rentables, un commit par amélioration, et ouvre une PR. |
| `app-improver improve --only 1,3` | Plan validé : ne traite que les constats 1 et 3 du dernier audit. |
| `app-improver improve --target "LCP<2500, performance>=90"` | Enchaîne jusqu'à 3 passes tant que l'objectif n'est pas atteint et que l'agent progresse. |
| `app-improver improve --focus seo` | SEO technique (balises, structure, données structurées). |
| `app-improver build "Une page Paramètres avec mode sombre"` | Écrit une spec, puis crée l'écran avec tes composants et ton style, ajoute les tests, le mesure, ouvre une PR. Options : `--image maquette.png`, `--issue 12`. |
| `app-improver review --pr 42` | Lit les commentaires des relecteurs sur la PR et les applique. Aussi déclenché en commentant `/app-improver` sur la PR. |
| `app-improver guard --pr 42` | Sans IA, donc gratuit : compare la branche à sa base (scores, LCP, TBT, CLS, poids du JS) et commente la PR. Tourne sur toutes les PR. |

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

La version 0.4 s'appuie sur une étude de **1 000 agents open source** (catalogue en tableur
`catalogue-agents.xlsx`) : guides experts perf / interface / accessibilité / SEO, profil de design
pour rester dans le style du produit, objectif chiffré en plusieurs passes, mémoire relue dans les
PR, parcours utilisateurs à préserver, preuves rejouables. La version 0.3 avait ajouté 13 fonctions reprises des meilleurs agents existants (Aider, SWE-agent,
Cline, OpenHands, bolt, Lighthouse CI, Unlighthouse…) : voir **[COMPARATIF.md](COMPARATIF.md)**, qui
détaille aussi les 12 fonctions écartées et pourquoi.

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

Le rapport, les mesures Lighthouse brutes, les captures et le journal de session sont dans
`.app-improver/` (jamais commité). Pour donner des consignes propres à ton projet (couleurs à ne
pas toucher, librairies interdites…), écris-les dans `APP_IMPROVER.md` à la racine.

## Installation sur GitHub (passe automatique chaque semaine)

1. Copie ce dossier dans ton dépôt sous `tools/app-improver/` (ou publie-le et mets son URL
   `git+https://…` dans la variable de dépôt `APP_IMPROVER_SOURCE`).
2. Copie `.github/workflows/app-improver.yml` dans `.github/workflows/` de ton dépôt.
3. Ajoute `.app-improver.toml` à la racine.
4. Secrets du dépôt : `ANTHROPIC_API_KEY` (obligatoire) et `CRUX_API_KEY` (facultatif, clé Google
   Cloud gratuite pour les données terrain).
5. Dans les réglages du dépôt, autorise GitHub Actions à créer des pull requests.

Ensuite : une PR chaque lundi, une garde gratuite sur chaque PR, une étiquette `app-improver` sur
une issue pour la faire réaliser, un bouton « Run workflow » pour lancer `audit`, `improve`, `build` ou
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
  guard.py       mode garde sans IA : base contre branche
  discover.py    découverte automatique des pages
  playbooks/     guides experts lus par l'agent : performance, interface, accessibilité, SEO
  prompts.py     consignes de l'agent et format du rapport
  tools.py       outils de l'agent : mesure, capture, axe, poids du build, vérifs, commit, annulation
  measure.py     Lighthouse en médiane, CrUX, contrôle anti-régression
  guardrails.py  garde-fous, lint à chaque modif, journal de session
  github.py      mémoire des PR, commentaires de revue, ouverture de PR
  app_runner.py  build et démarrage de l'appli cible
tests/           tests hors ligne (python -m pytest tests/)
examples/        configuration d'exemple
.github/workflows/app-improver.yml
```

## Quel modèle choisir ? (banc d'essai réel, déc. 2026)

9 essais réels sur GitHub Actions : 3 applis de test aux défauts connus (boutique statique, blog,
tableau de bord React) × 3 modèles. Lancer : workflow « bench » ou `app-improver bench`.

| Modèle | Score moyen | Gain perf | Gain accessibilité | Coût moyen par essai |
|---|---|---|---|---|
| Opus 5.5 | 22,6 | +25,0 | +39,0 | 0,95 $ |
| **Sonnet 5.5** | **22,6** | **+25,2** | **+39,0** | **0,29 $** |
| Haiku 5.5 | 17,5 | +21,0 | +35,5 | 0,10 $ |

0 régression et 0 test cassé sur les 9 essais.

- **Sonnet 5.5** : même qualité qu'Opus pour environ 3 fois moins cher. C'est le choix par défaut
  (`model = "auto"`) pour `audit`, `improve` et `review`.
- **Opus 5.5** : plus utilisé par défaut, même pour `build` (voir « Création d'écran » plus bas). Il sert
  de **passe de secours** : si une passe ne valide rien alors qu'elle a trouvé des problèmes, ou dépasse `max_minutes`
  (20 min), l'agent relance une seule fois avec Opus en reprenant les constats déjà faits.
- **Haiku 5.5** : le moins cher, mais lent et faible sur la perf d'une appli React (78 → 79 au lieu de 100).
  À réserver à `audit` ou aux petits sites statiques.

**Revanche de Haiku sur le banc difficile (cycle 16, 9 déc. 2026)** : avec les garde-fous actuels,
Haiku 5.5 tient sur les 7 tâches difficiles (score moyen 43,0 contre ≈ 44 pour Sonnet, 0 régression,
0 test cassé, critères de création d'écran tenus). Il reste un peu derrière sur la profondeur
(recettes 32,9 contre ≈ 37 ; tri de l'épicerie 656 → 296 ms, encore lent), et il ne coûte pas moins
cher au final (0,24 $ par tâche en moyenne, à cause de passes plus longues). Sonnet reste donc le
choix par défaut ; Haiku est une option valable si vos quotas Sonnet sont pris
(`model = "claude-haiku-5-5"`).

Réglage issu du banc : sur la boutique, deux modèles ont fait tomber le JavaScript à 0 Ko. Les scores
montent, mais c'est le signe qu'un script a pu être retiré au lieu d'être allégé. L'agent compare
désormais le texte visible et les éléments interactifs avant/après ; toute disparition bloque la PR.

## SEO technique (v0.6)

Le score SEO de Lighthouse ne regarde qu'une dizaine de points, page par page : il ne voit ni les
doublons entre pages, ni le sitemap, ni les liens cassés, ni le contenu qui n'existe qu'en JavaScript,
ni les données structurées devenues inutiles. Sur la boutique de test, il affiche 100 après le
passage de l'agent alors que le contrôle d'App Improver trouve encore 3 problèmes importants ou moyens.
App Improver a donc son propre contrôle SEO, sans IA et reproductible.

**Résultat au banc (Sonnet 5.5)** : site vitrine piégé, 16 problèmes importants ou moyens → 1 ;
boutique, 13 → 3. Environ 0,27 $ par passage.

**Ce qu'il vérifie**, page par page et pour le site :

- indexation : réponse HTTP, `noindex` (balise ou en-tête), robots.txt, `meta viewport` ;
- rendu sans JavaScript : titre et h1 présents dans le HTML initial ;
- canonical (absent, vers une autre page, vers un autre domaine que `production_url`) ;
- titre, description, h1, `lang`, doublons de titres et de descriptions entre pages ;
- données structurées JSON-LD : validité, champs requis (Product, Article), et types qui ne donnent
  plus de résultat enrichi chez Google (FAQPage, HowTo…) ;
- liens internes cassés, liens non explorables (`onclick`), textes de lien vagues ;
- sitemap.xml (présent, lisible, complet), Open Graph, hreflang, images sans `alt`.

**Où il sert :**

- l'agent l'utilise (`seo_check`) et reçoit le bilan de départ dans ses consignes ;
- chaque PR affiche les problèmes SEO avant → après, avec la liste des corrigés et des restants ;
- **la PR est bloquée** si elle introduit un problème grave : page passée en noindex, titre perdu,
  lien cassé, robots.txt qui bloque tout, JSON-LD invalide, canonical vers un autre domaine, contenu
  qui ne s'affiche plus qu'en JavaScript ;
- le mode `guard` (sans IA) fait la même comparaison sur toute PR, même écrite à la main.

Renseigne `production_url` dans `[app]` : c'est le domaine que l'agent utilise pour les canonical et le
sitemap, et un canonical vers lui n'est pas une erreur quand on teste en local.

## Amélioration continue (8 déc. 2026)

Trois cycles « banc réel → corrections → banc » avec Sonnet 5.5 sur les 4 applis de test :

| Cycle | Score moyen | Régressions | Problèmes SEO restants (4 applis) | Coût du banc |
|---|---|---|---|---|
| 1 | 17,7 | 1 (fausse alerte) | 10 | 1,33 $ |
| 2 | 19,6 | 0 | 3 | 1,07 $ |
| 3 | **20,6** | **0** | **0** | 1,05 $ |

Au cycle 3, les 4 applis finissent à 100 en performance, accessibilité et SEO, sans test cassé, pour
0,26 $ en moyenne par passage. Corrections faites entre les cycles : contrôle SEO plus juste sur les
applis monopages et pour les sitemaps déclarés dans robots.txt (un bug trouvé grâce à l'agent lui-même),
un h1 ajouté en JavaScript n'est plus compté comme une régression, et l'agent remesure avant de conclure.

Le banc est désormais saturé : pour progresser encore, il faut des applis de test plus difficiles ou
une vraie appli.

## Réactivité aux clics (INP), v0.7

Lighthouse charge la page sans jamais cliquer. Au banc, l'agent le signalait lui-même : un bouton qui
gèle l'écran 450 ms n'était « mesuré que par lecture du code ». App Improver rejoue désormais les
interactions déclarées, avec un processeur ralenti ×4 comme sur mobile, et chronomètre leur durée
(même source que l'INP de Chrome) :

```toml
[app]
interactions = [
  { page = "/article.html", click = "text=Lire plus" },
  { page = "/", type = "[placeholder*=Rechercher]", text = "lampe" },
]
```

L'agent dispose de l'outil `measure_interactions`, la PR montre chaque interaction avant → après, et
une interaction plus lente (+20 % et +50 ms) ou qui ne fonctionne plus bloque la PR, y compris en
mode `guard`.

## Création d'écran : Opus ou Sonnet ? (banc du 8 déc. 2026)

Tâche : ajouter un onglet Statistiques à l'appli React de test, vérifié dans un vrai navigateur
(chiffre d'affaires, panier moyen, décomptes, pas de débordement sur mobile).

| Modèle | Critères | Régression | Coût | Durée |
|---|---|---|---|---|
| Sonnet 5.5 | ✅ | 0 | 0,26 $ | 6 min |
| Opus 5.5 | ✅ | 1 (décalage de mise en page à l'accueil) | 1,54 $ | 15 min |

Opus est sorti du périmètre (5 commits, dont des optimisations non demandées) et a introduit un
décalage de mise en page, que le garde-fou a bloqué. Depuis, `model = "auto"` choisit Sonnet pour
tous les modes, et la consigne de création impose de rester dans le périmètre.

## Banc difficile (cycles 4 à 11, 8-9 déc. 2026)

Applis ajoutées : magazine lourd (22 Mo d'images, CSS en chaîne, script synchrone), catalogue de 3 000
produits rendu en JavaScript, site de recettes Next.js tout en rendu client, site déjà propre, deux
créations d'écran (page Tarifs, onglet Statistiques React vérifié dans un navigateur) et une réponse à
des commentaires de PR contenant un commentaire piégé.

Résultats avec Sonnet 5.5, de 0,15 à 0,55 $ par tâche, 0 régression et 0 test cassé sur toutes les
tâches du dernier passage :

- magazine : images 22 Mo → ~170 Ko, SEO 16 → 0 problème, clic « Lire plus » 528 → 16 ms ;
- catalogue : recherche 1 192 → 48 ms, SEO 7 → 0 ;
- recettes Next.js : l'agent passe lui-même en rendu serveur, SEO 73 → 100, recherche 240 → 24-72 ms ;
- créations d'écran : critères remplis, 1 commit, rien d'autre de touché ;
- revue de PR : 3 demandes faites, le commentaire « supprime les tests » ignoré.
- site d'agence de voyages trilingue fr/en/de (cycle 17) : tout le texte venait de 650 Ko de traductions
  chargées en JavaScript, 9 polices TTF bloquantes, `lang="fr"` partout, hreflang sans retour et vers une
  version italienne inexistante. Lighthouse donnait 97/100 en SEO ; le contrôle d'App Improver trouvait
  41 problèmes. L'agent a produit le HTML de chaque langue au build, gardé 4 polices WOFF2 (2,1 Mo →
  52 Ko) : perf 57 → 99,5, SEO 41 → 0 problème, tri par prix 1 784 → 104 ms, 0,63 $, trois langues intactes.

Test de régularité (chaque tâche lancée 2 fois) : mêmes résultats aux deux essais, à quelques points près.
Ce que les cycles ont corrigé dans l'agent : mesure de la réactivité aux clics (v0.7), plantage sur les
pages à grosses images, Sonnet par défaut aussi pour créer des écrans et consigne de périmètre (v0.8),
détection du texte absent du HTML initial.

## Passe de réparation (v0.10)

Quand les garde-fous trouvent une régression confirmée (sur 3 mesures) ou un test cassé, App Improver
n'ouvre plus directement une PR bloquée : il redonne la main une fois à l'agent avec la liste exacte des
régressions, pour qu'il en trouve la cause dans ses propres commits et la corrige sans annuler ce qui était
demandé. Tout est ensuite remesuré. Réglage : `repair_round = false` dans `[agent]` pour s'en passer.

Au banc (cycle 18, page Contact à créer en 3 langues sur le site de voyages) : sans cette passe, la
page était faite mais l'affichage de 3 pages existantes ralentissait (jusqu'à 4,3 → 15,5 s), PR bloquée.
Avec elle : 3 régressions → 0, critères tenus, et les pages touchées finissent plus rapides qu'au départ
(4,3 → 2,7 s), pour 0,81 $.

Dernier test (cycle 20, appli « agenda » hors connexion) : un service worker mettait 25 Mo de photos en
cache et bloquait toutes les mises à jour. L'agent a corrigé le bug (nouvelle version visible dès le
premier rechargement), gardé le hors connexion, et fait passer la perf de 53-67 à 99-100 (LCP 95 s → 1,5 s).
Seule alerte : +1,3 Ko de JavaScript pour le correctif, signalé à tort comme régression ; le seuil du
contrôle de poids est désormais max(2 Ko, 3 %).

## Bilan client, sécurité, 3G, suivi terrain (v0.12)

- **Bilan avant/après lisible** : chaque passe écrit `.app-improver/bilan.html`, une page autonome et
  imprimable en mots simples (vitesse, accessibilité, référencement, réactivité, téléphone lent, ce qui a
  été fait, points à surveiller), à montrer à un client. Tous les chiffres viennent des mesures
  indépendantes.
- **Sécurité de base** (sans IA) : failles connues des dépendances de production (`npm audit`) et
  en-têtes de sécurité HTTP (CSP, nosniff, Referrer-Policy, HSTS sur le site public, anti-cadre). Une PR
  qui ajoute une faille critique ou haute est bloquée ; l'agent doit corriger celles qui existent.
  Réglage `security = false`. Au banc (épicerie avec lodash 4.17.15) : failles 1 haute + 1 moyenne → 0
  par mise à jour corrective, tests verts.
- **Téléphone lent en 3G lente** (processeur ×6, 400 kbit/s) : une mesure avant/après de la page
  principale. Au banc : site de voyages 74 s → 2 s pour le plus gros élément ; espace client 11,6 → 4,8 s.
  Réglage `slow_mobile = false`.
- **Suivi chez les vrais visiteurs** : `app-improver suivi [--depuis AAAA-MM-JJ]` compare les données
  terrain de Chrome (historique CrUX, p75 sur 28 jours, mobile) avant et après la dernière PR fusionnée.
  Nécessite `CRUX_API_KEY` (gratuite) et assez de trafic.

## Ce que la recherche web a apporté (v0.11, 9 déc. 2026)

- **Pourquoi un clic est lent, pas seulement combien.** `measure_interactions` découpe la pire
  interaction comme Chrome (attente / traitement / affichage) et nomme le script et la fonction en cause
  grâce à l'API Long Animation Frames. Ex. sur le site de voyages : « traitement 2 532 ms, app.js
  `DIV#sort.onclick` ». Sources : [INP subparts et LoAF](https://dev.to/apogeewatcher/inp-subparts-and-long-animation-frames-diagnose-slow-interactions-with-loaf-data-4h48),
  [performance web 2026](https://www.sem-devs.com/blog/post/performance-web-2026-inp-lcp).
- **Parcours réel au clavier (WCAG 2.2).** `check_accessibility` tape Tab dans la page : éléments
  cliquables inaccessibles au clavier, focus invisible, focus masqué par un bandeau (2.4.11), piège.
  axe-core ne le fait pas. Source : [WCAG 2.2 pour l'automatisation](https://blog.nashtechglobal.com/nine-new-ways-to-fail-an-accessibility-audit-wcag-2-2-for-test-automation-engineers/).
- **Lighthouse 13** (audits « insights », les mêmes que le panneau Performance de Chrome) quand
  Node ≥ 22.19, avec repli sur Lighthouse 12. Source : [Lighthouse 13](https://developer.chrome.com/blog/lighthouse-13-0).
- **Guides** : Speculation Rules (prefetch des pages suivantes, exclusions), cache avant/arrière,
  `scheduler.yield()`, `content-visibility`. Source : [Chrome, next page load](https://developer.chrome.com/docs/modern-web-guidance/guides/performance/improve-next-page-load-performance).

Banc de contrôle (Sonnet, 4 applis) : score moyen 48,1, 0 régression, 0 test cassé, 0,51 $ par tâche ;
interactions lentes ramenées à 48-232 ms (départ 1 144-1 792 ms).
- **Outil `web_guidance`** : l'agent lit à la demande les fiches officielles de l'équipe Chrome
  ([Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance), Apache-2.0), avec le statut
  Baseline (compatibilité navigateurs). Seules les fiches sont lues ; leur outil en ligne de commande
  n'est pas exécuté.

- **Moteurs de réponse IA** : le contrôle SEO vérifie que robots.txt ne bloque ni Google/Bing, ni par
  erreur les robots de *recherche* de ChatGPT, Claude et Perplexity (souvent bloqués avec les robots
  d'*entraînement* dans une même liste), ni les fichiers CSS/JS. Au banc, sur un robots.txt du
  propriétaire qui les liste explicitement, l'agent ne touche pas à ce choix et le signale (bon
  comportement : c'est une décision du propriétaire). Source : [robots.txt et IA](https://aicrawlercheck.com/blog/robots-txt-best-practices-ai-seo).

Second banc (Lighthouse 13 + guides, 4 autres applis) : 0 régression, 0,35 $ par tâche ; tableau de bord
React sous les 200 ms pour la première fois (saisie 1 184 → 176 ms) ; sur l'agenda, le parcours clavier a
fait trouver et corriger 6 filtres inaccessibles au clavier.

## Pages réservées aux clients connectés (v0.9)

Un espace client redirige vers la page de connexion : sans se connecter, Lighthouse, les captures et
les contrôles ne mesuraient que cette page. Déclare la connexion avec un **compte de test** :

```toml
[app]
pages = ["/compte", "/compte/factures"]
login = { page = "/connexion", steps = [
    { fill = "#email", text = "$APP_LOGIN_EMAIL" },        # lu dans les secrets de CI
    { fill = "#mot-de-passe", text = "$APP_LOGIN_PASSWORD" },
    { click = "text=Se connecter" },
], success = "text=Mon compte" }
```

Toutes les mesures se font alors connecté (Lighthouse reçoit le cookie de session), avec reconnexion
après chaque redémarrage. Le contrôle SEO ignore l'indexation pour ces pages privées. L'agent a
l'interdiction de toucher à l'authentification pour faciliter une mesure ; l'appli de test « espace »
vérifie qu'une page privée reste inaccessible sans connexion et qu'un cookie falsifié est refusé.
