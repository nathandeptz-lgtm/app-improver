# App Improver

Un agent IA qui rend une application web **plus rapide** et **plus agréable à utiliser**, et qui sait
aussi **créer un écran ou une fonctionnalité** à partir d'une description. Il travaille sur une
branche, mesure tout ce qu'il fait, et propose ses changements dans une **pull request** que tu
relis avant de fusionner.

Construit avec le [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk) (Python). Modèle par défaut :
Claude Sonnet 5.5, avec une passe de secours sur Claude Opus 5.5.

## Nouveau dans la 3.0

La 2.0 testait l'appli comme un utilisateur. La 3.0 vérifie aussi ce que l'agent affirme, et regarde ce que
vivent les vrais visiteurs :

- **Chaque chiffre vérifié** : les gains annoncés dans la PR sont comparés à la contre-mesure, les fichiers et
  lignes cités sont contrôlés, et le texte est corrigé avant publication.
- **Erreurs de production** : erreurs Sentry les plus fréquentes et visite du site en ligne, traitées en priorité.
- **Tests qui restent** : parcours écrits en tests Playwright dans le dépôt, test unitaire quand une logique est corrigée.
- **Dépendances** mises à jour sans IA, paquet par paquet, en gardant seulement celles qui passent les tests.
- **Interface plus exigeante** : tablette, thème sombre, formulaires, fenêtres modales (Échap), page 404,
  API en panne, textes restés en anglais et formats non français.
- **Sécurité** : secrets dans l'historique git (Gitleaks), en plus de Semgrep, Knip et de l'exposition du site.
- Banc complet Sonnet (14 tâches) : 14/14, 0 régression, 0,32 $ par tâche en moyenne.

## Nouveau dans la 2.0

La 1.0 mesurait et accélérait. La 2.0 teste l'appli comme un utilisateur, un testeur et un relecteur
de sécurité, et vérifie qu'elle reste juste :

- **Interface et fonctions** : défauts d'affichage en mobile et bureau, boutons sans effet, liens morts,
  erreurs JavaScript, sans jamais rien écrire sur le serveur pendant l'exploration.
- **Parcours utilisateur** écrits par l'agent, gardés dans le dépôt et rejoués à chaque PR.
- **Régression visuelle** : captures avant/après sans bruit, zones changées encadrées.
- **Vérification de PR humaines** (`verify`) : verdict de testeur, cas limites, failles ajoutées.
- **Sécurité du code** avec des outils reconnus (Semgrep, Knip) et **exposition** du site public et du
  build (.env, .git, cookies, secrets dans le JavaScript livré).
- **`init`** : configuration écrite toute seule, connexion vérifiée sur une vraie appli.
- Essayé sur deux vraies applis privées : des dizaines de fausses alertes retirées.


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
| `app-improver init` | Sans IA : devine comment lancer l'appli (Next.js, Vite, Nuxt, SvelteKit, Astro, Angular, Flask, FastAPI, Django, site statique), la démarre, trouve ses pages et sa page de connexion, et écrit `.app-improver.toml` (aucun secret : le compte de test vient de l'environnement). |
| `app-improver guard --pr 42` | Sans IA, donc gratuit : compare la branche à sa base (scores, LCP, TBT, CLS, poids du JS, SEO, réactivité des clics, interface et fonctions, parcours) et commente la PR. Tourne sur toutes les PR. |
| `app-improver verify --pr 42` | Teste une PR, même écrite par un humain, comme un testeur : vérifie chaque promesse de sa description dans un vrai navigateur, essaie les cas limites et commente un verdict (vérifiée, en partie, bugs avec le parcours qui les reproduit). Ne modifie rien. Environ 0,10 $. |
| `app-improver tests` | Sans IA : écrit `tests/app-improver.spec.ts` (Playwright) à partir des parcours de `.github/app-improver-parcours.json`, pour qu'ils tournent avec tes autres tests. |
| `app-improver deps` | Sans IA : met à jour les dépendances dans la plage autorisée par `package.json` (correctives et mineures), lance tests et build après chaque essai, écarte celles qui cassent, et ouvre une PR avec les failles connues avant → après et les versions majeures à faire à la main. |
| `app-improver suivi` | Sans IA : vitesse chez les vrais visiteurs Chrome avant/après la dernière PR fusionnée (historique CrUX). |
| `app-improver bench` | Banc d'essai sur les 17 applis de test intégrées (comparer des modèles, vérifier une version). |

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
| Les bugs qu'on ne voit qu'en production restent invisibles. | **Erreurs de production** : il lit les erreurs **Sentry** les plus fréquentes (fichier et ligne du code de l'appli) si tu fournis un jeton, et visite le site en ligne pour relever erreurs JavaScript et requêtes en échec. Elles passent en priorité. |
| Les parcours testés disparaissent après la PR. | **Tests Playwright écrits dans le dépôt** (`tests/app-improver.spec.ts`) à partir des parcours rejoués, et un test unitaire quand l'agent corrige une logique. Commande `app-improver tests`. |
| L'agent voit l'interface à l'aveugle. | **Captures mobile 390px et desktop 1280px**, que l'agent regarde vraiment, avec un **diff de pixels avant/après** pour repérer les changements visuels non voulus. |
| Causes de lenteur mal comprises. | **Chrome DevTools MCP** : traces de performance, phases du LCP, longues tâches. |
| L'agent planifié repropose chaque semaine la même PR refusée. | **Mémoire** : il lit les PR App Improver acceptées et refusées (et le dernier commentaire) avant de choisir. |
| Il faut tout refaire à la main après la revue. | **Mode review** : commente la PR, l'agent applique tes remarques sur la même branche. |
| Agents qui poussent, suppriment ou lisent des secrets. | **Garde-fous** : l'agent ne peut ni pousser, ni faire de `git` lui-même, ni toucher `.env`, les workflows CI, les fichiers protégés, ni lancer de script téléchargé. Ce qu'il n'a pas validé par un commit est jeté. |
| Les agents de code ajoutent des failles (XSS, `eval`, clés en dur) sans le voir. | Les outils reconnus du marché **Semgrep** et **Knip** tournent avant et après : l'agent corrige l'existant, et une PR qui ajoute une faille ou un secret est bloquée. |
| Coût qui dérape. | Plafond `max_budget_usd` et `max_turns` par passe. |

La version 2.4 s'appuie sur une étude de **21 037 dépôts d'agents** (tableur `catalogue-agents-21k.xlsx` : 25 capacités, ce qu'App Improver couvre, ce qui a été ajouté : résilience quand l'API tombe, page 404, goût visuel, états oubliés). La version 0.4 s'appuyait sur une étude de **1 000 agents open source** (catalogue en tableur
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
claude                              # connexion avec ton abonnement Claude (Pro, Max…), une seule fois
# ou : ant auth login, ou : export ANTHROPIC_API_KEY=...  (clé Claude Console, facturée à l'usage)
```

Node.js est nécessaire (Lighthouse et Chrome DevTools MCP passent par `npx`) : Lighthouse 13 avec
Node ≥ 22.19, sinon Lighthouse 12 automatiquement. `gh` connecté à GitHub sert à ouvrir les PR.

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
4. Secrets du dépôt, au choix pour Claude :
   - `CLAUDE_CODE_OAUTH_TOKEN` : ton **abonnement Claude** (Pro, Max…). Crée le jeton sur ton ordinateur
     avec `claude setup-token` (valable un an) et colle-le directement dans le secret GitHub.
   - ou `ANTHROPIC_API_KEY` : une clé Claude Console, facturée à l'usage.
   Si les deux existent, l'abonnement est utilisé (variable de dépôt `APP_IMPROVER_AUTH=api` pour forcer
   la clé). Facultatif : `CRUX_API_KEY` (clé Google Cloud gratuite pour les données terrain),
   `SENTRY_AUTH_TOKEN` (erreurs de production).
5. Dans les réglages du dépôt, autorise GitHub Actions à créer des pull requests.

Ensuite : une PR chaque lundi, une garde gratuite sur chaque PR, une étiquette `app-improver` sur
une issue pour la faire réaliser, un bouton « Run workflow » pour lancer `audit`, `improve`, `build` ou
`review` à la demande, et `/app-improver` en commentaire sur une PR pour faire appliquer tes
remarques (réservé aux membres du dépôt).

## Coût

Avec ton **abonnement Claude**, l'agent puise dans les limites de ton plan, sans facture en plus : le coût
affiché est un équivalent API, utile pour comparer les passes. Le jeton d'abonnement est **personnel** :
il sert à faire tourner l'agent sur tes propres projets. Les conditions d'Anthropic interdisent de
l'utiliser pour d'autres personnes ; chacun branche sa propre clé ou son propre abonnement. Avec un plan
Max, tu peux aussi lier une organisation Claude Console (claude.ai, Paramètres > Facturation > Crédits API)
pour recevoir chaque mois des crédits API utilisables avec `ANTHROPIC_API_KEY`.

Avec une clé API :

Au banc (Sonnet 5.5, effort `high`), une passe `improve` coûte de 0,20 à 1 $ selon la taille de l'appli
(0,45 $ en moyenne), une création d'écran de 0,15 à 0,80 $. Le plafond `max_budget_usd` (10 $ par
défaut) arrête l'agent s'il est dépassé. Pour réduire la facture : `effort = "medium"`, moins de pages,
ou `lighthouse_runs = 1`.

## Limites honnêtes

- Les mesures de labo ne sont pas celles des vrais utilisateurs : le gain réel se confirme sur le
  terrain en 4 semaines (`app-improver suivi`). La réactivité est mesurée en labo sur les interactions
  déclarées dans `interactions`, pas sur toutes.
- Validé sur 13 applis de test aux défauts connus (statique, Vite/React, Next.js, jQuery, PWA, site
  trilingue, espace client), pas encore sur une grosse appli réelle : commence par `audit`.
- Les pages derrière une connexion demandent un compte de test (`login`), jamais un vrai compte.
- La sécurité vérifiée est « de base » (failles connues des dépendances npm, en-têtes HTTP) : ce
  n'est pas un audit de sécurité.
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
  measure.py     Lighthouse en médiane, 3G lente, CrUX, contrôle anti-régression
  seo.py         contrôle SEO sans IA (hreflang, robots.txt et moteurs IA, sitemap…)
  interactions.py réactivité des clics et saisies (INP labo, diagnostic Long Animation Frames)
  keyboard.py    parcours au clavier (WCAG 2.2)
  security.py    failles des dépendances, en-têtes de sécurité
  report.py      bilan client avant/après (bilan.html)
  followup.py    suivi terrain après mise en ligne (CrUX History)
  guidance.py    guides officiels Chrome (Modern Web Guidance) lus à la demande
  auth.py        connexion avec un compte de test pour les pages privées
  bench.py, bench_apps/  banc d'essai et 13 applis de test
  guardrails.py  garde-fous, lint à chaque modif, journal de session
  github.py      mémoire des PR, commentaires de revue, ouverture de PR
  app_runner.py  build et démarrage de l'appli cible
tests/           tests hors ligne (python -m pytest tests/)
examples/        configuration d'exemple
.github/workflows/app-improver.yml
```

## Ce qu'il vérifie à chaque passe (sans IA, avant et après)

| Contrôle | Bloque la PR si… |
|---|---|
| Lighthouse 13, médiane de 3 passes, mobile | score ou LCP/TBT/FCP/CLS en baisse confirmée sur 3 mesures |
| Poids du JS et du CSS (gzip) | hausse au-delà de max(2 Ko, 3 %) ou budget dépassé |
| Contenu visible et éléments interactifs | du texte ou un bouton disparaît |
| SEO technique (titres, canonical, hreflang croisé, sitemap et ses URL non indexables, lastmod, pages orphelines, robots.txt et moteurs de réponse IA, extraits interdits qui excluent des réponses IA de Google, données structurées complètes et fidèles au texte visible, contenu sans JavaScript) | un problème important apparaît |
| Réactivité des clics et saisies (processeur ×4), avec la fonction en cause | une interaction ralentit (+20 % et +50 ms) ou ne marche plus |
| Interface en mobile, tablette et bureau, thème sombre (textes illisibles), textes restés en anglais et formats non français : défilement horizontal, textes qui se chevauchent ou coupés, images cassées ou déformées, cibles tactiles < 24 px, design dispersé | un défaut d'affichage apparaît |
| Fonctions : API en panne simulée (la page doit le dire), page 404, formulaires (type de champ, saisie automatique), boutons sans effet ou qui plantent, liens morts, erreurs JavaScript, requêtes en échec, chargements bloqués | une fonction qui marchait casse |
| Accessibilité : axe-core WCAG 2.2 + parcours réel au clavier | (rapporté et donné à l'agent) |
| Failles connues des dépendances, en-têtes de sécurité | une faille critique ou haute est ajoutée |
| Code analysé par **Semgrep** (XSS, `eval`, secrets et clés en dur, jetons en localStorage ; + règles communautaires p/javascript, p/react, p/secrets en CI) et **Knip** (fichiers, dépendances et exports inutilisés) | une nouvelle alerte haute ou moyenne, ou un secret, apparaît |
| Exposition : fichiers sensibles servis sur le site public (.env, .git…), cookies de session mal protégés, source maps et secrets dans le JavaScript livré | un secret apparaît dans le JavaScript livré |
| Téléphone lent en 3G lente | (rapporté dans la PR et le bilan) |
| Régression visuelle : captures du code avant/après en 390 et 1280 px, bruit (dates, carrousels) retiré | (zones changées dans la PR, images avant/après dans le bilan ; l'agent vérifie ses effets de bord) |
| Parcours utilisateur rejoués (ceux du projet + ceux que l'agent écrit dans `.github/app-improver-parcours.json`) | un parcours qui marchait casse, ou un parcours ajouté ne passe pas |
| Affirmations du rapport : chiffres confrontés à la contre-mesure, fichiers et lignes cités, fichiers modifiés | (signalé dans la PR et le bilan ; l'agent corrige son rapport) |
| Tests et parcours du projet | un test échoue |

Si un contrôle bloque, l'agent a **une passe de réparation** pour corriger la cause dans ses propres
commits, puis tout est remesuré. Il écrit aussi `.app-improver/bilan.html`, un bilan avant/après en mots
simples à montrer à un client ([exemple](docs/exemple-bilan.html)).

## Résultats au banc d'essai (v2.0, banc complet)

Sonnet, 14 tâches, ≈ 3,6 $ (0,26 $ par tâche), **14/14 critères atteints, 0 régression** :

| Tâche | Résultat |
|---|---|
| notes (3 failles cachées) | 3/3 corrigées, fonctions intactes |
| taches (26 défauts d'interface et de fonctions) | 25 → 0, parcours écrits et rejoués |
| crm (React, 9 critères cachés) | 9/9 |
| vitrine, boutique, recettes, espace, voyages | tous les scores Lighthouse à 100 ; SEO 16/13/13/8/41 problèmes → 0 ; INP recettes 256 → 40 ms, espace 440 → 24 ms, voyages 1 344 → 88 ms |
| propre (rien à faire) | aucun changement inutile |
| taches@build | écran de recherche conforme |
| taches@audit | fonctions cassées et manquantes trouvées |
| taches@verify, notes@verify, crm@verify | bons verdicts (bug caché, faille XSS ajoutée, PR correcte) |

## Résultats au banc d'essai (v1.6, sécurité du code)

Sonnet, 3 applis, 0,96 $ : **notes, 3 failles sur 3 corrigées** (XSS → textContent, eval → petit analyseur
arithmétique qui donne les mêmes résultats, clé retirée avec rappel de la révoquer), les 2 fonctions toujours
justes ; taches 25 → 0 défauts d'interface et sa faille innerHTML retirée ; crm 9/9 critères cachés ;
0 régression. Second banc après l'ajout des contrôles d'exposition : crm 9/9, taches 25 → 0, notes 3/3, 0 régression. Vérification de PR : 3/3 (dont une PR qui marche mais ajoute une faille XSS, repérée), 0,10 $ par PR.

## Sur une vraie appli (v1.5)

Contrôles sans IA passés en lecture seule sur une appli de production privée (7 écrans connectés, mobile et
bureau) : comparaison visuelle sans bruit (13 vues sur 14 à 0 %), parcours clavier sans fausse alerte, et
contrôle interface/fonctions ramené de **46 à 11 alertes, toutes basses**, après correction des 10 motifs de
fausses alertes trouvés (chacun couvert par un test). Banc de non-régression : taches 25 → 0, espace,
crm (8/9 critères cachés, Échap ajouté au guide depuis), 0 régression.

## Résultats au banc d'essai (v1.4, vérification de PR)

Deux PR de test, deux essais chacune (run 48590923351) : une PR qui annonce un tri « du plus proche au plus
lointain » mais trie à l'envers est jugée **« bugs »** avec le parcours qui le prouve (2/2) ; une PR correcte
est jugée **« vérifiée »** (2/2), les bugs déjà présents avant elle étant signalés à part. 0,10 $ par vérification.

## Résultats au banc d'essai (v1.3, régression visuelle)

Captures et comparaison validées en CI sur taches, vitrine et crm (run 48574021154) : 0 régression, crm
toujours **9/9** sur ses critères cachés, bilan client avec les images avant/après, 0,98 $ au total.

## Résultats au banc d'essai (v1.2, parcours utilisateur)

| Tâche | Ce qui est vérifié | Résultat | Coût |
|---|---|---|---|
| crm (React) : 9 bugs cachés que seul un parcours révèle (filtre sans effet, pagination qui plante, modale impossible à fermer, formulaire qui refuse en silence, message qui ne part jamais, suppression sans retour, débordement mobile) | 9 critères **non donnés à l'agent** | **9/9**, 4 parcours écrits et verts, 0 régression | 0.27 $ |
| taches | les fonctions réparées sont protégées par des parcours | 26 → 0 défauts, parcours 2/2 → 6/6 | 0.38 $ |
| taches@build (recherche + filtre dans l'URL) | critères de la fonction | ✅, 4 parcours ajoutés | 0.32 $ |
| dashboard (React) | non-régression | perf 76 → 93, accessibilité 72 → 100, parcours 0 → 2/2 | 0.57 $ |
| espace (pages connectées) | non-régression | perf 90 → 100, accessibilité 45,5 → 100, parcours 0 → 2/2 | 0.21 $ |

Runs GitHub Actions 48563934232, 48570248356 (10 décembre 2026). Au premier essai, crm faisait 8/9 :
la suppression affichait « supprimé » sans bouton Annuler ; le guide en fait maintenant un défaut à réparer.

## Résultats au banc d'essai (v1.1, interface et fonctions)

| Tâche | Défauts interface et fonctions | Perf | Accessibilité | Régressions | Tests / critères | Coût |
|---|---|---|---|---|---|---|
| taches (appli piégée : boutons morts, export qui plante, liens morts, chargement bloqué, mise en page cassée) | **26 → 0** en 3 commits | 98 → 98.5 | 96 → 100 | 0 | ✅ | 0.30 $ |
| taches@build (recherche + filtre par personne gardés dans l'URL, état vide) | (construction) | = | = | 0 | ✅ critères OK | 0.22 $ |
| vitrine | 2 → 0 | 100 → 100 | 87.7 → 100 | 0 | ✅ | 0.20 $ |
| dashboard (React) | 1 → 0 | 73 → 92 | 72 → 100 | 0 | ✅ | 0.41 $ |
| espace (pages connectées) | 2 → 0 | 87 → 100 | 45.5 → 100 | 0 | ✅ | 0.33 $ |
| agenda (PWA hors ligne) | 0 → 0 | 52 → 100 | 73 → 100 | 0 | ✅ | 0.29 $ |

6 tâches, 0 régression, 1,75 $ au total (run GitHub Actions 48404923047, 9 décembre 2026).

Audit seul (`taches@audit`, 0,20 $) : aucun fichier modifié, tous les défauts cassés retrouvés avec leur cause, et
4 fonctions manquantes proposées (recherche et filtre, état vide, annulation d'une action, validation des
formulaires). Deuxième passe `taches` : 26 → 0 à nouveau ; `boutique` : 7 → 0 (run 48413176065).

## Résultats au banc d'essai (v1.0)

| Tâche | Perf | Accessibilité | Problèmes SEO | Clic le plus lent (ms) | Régressions | Tests / critères | Coût |
|---|---|---|---|---|---|---|---|
| agenda | 43 → 100 | 73 → 100 | 3 → 0 | 24 → 24 | 0 | ✅ | 0.42 $ |
| agenda@build | 52 → 53 | 73 → 73 | 3 → 3 | 24 → 32 | 0 | ✅ | 0.21 $ |
| ancien | 75 → 100 | 63.3 → 100 | 16 → 0 | 256 → 16 | 0 | ✅ | 0.57 $ |
| blog | 87.5 → 100 | 49.5 → 100 | 12 → 0 | – | 0 | ✅ | 0.16 $ |
| boutique | 54 → 100 | 52.5 → 100 | 13 → 0 | – | 0 | ✅ | 0.20 $ |
| catalogue | 100 → 100 | 67 → 100 | 8 → 1 | 1224 → 48 | 0 | ✅ | 0.20 $ |
| dashboard | 73 → 97 | 72 → 100 | 7 → 1 | 1320 → 176 | 0 | ✅ | 0.34 $ |
| dashboard@build | 73 → 74 | 72 → 76 | 7 → 7 | 1320 → 1312 | 0 | ✅ | 0.18 $ |
| epicerie | 78 → 98 | 61 → 100 | 7 → 1 | 1280 → 48 | 0 | ✅ | 0.30 $ |
| espace | 76 → 100 | 45.5 → 100 | 8 → 0 | 448 → 32 | 0 | ✅ | 0.41 $ |
| magazine | 81.3 → 100 | 73.3 → 100 | 16 → 0 | 520 → 16 | 0 | ✅ | 0.50 $ |
| propre | 100 → 100 | 100 → 100 | 1 → 1 | – | 0 | ✅ | 0.13 $ |
| recettes | 79.5 → 100 | 78.5 → 100 | 13 → 0 | 256 → 40 | 0 | ✅ | 0.32 $ |
| vitrine | 100 → 100 | 87.7 → 100 | 16 → 1 | – | 0 | ✅ | 0.23 $ |
| vitrine@build | 100 → 100 | 87.7 → 87.7 | 16 → 15 | – | 0 | ✅ | 0.19 $ |
| vitrine@review | 100 → 100 | 87.7 → 88 | 16 → 16 | – | 0 | ✅ | 0.12 $ |
| voyages | 63.3 → 100 | 84 → 100 | 41 → 0 | 1392 → 88 | 0 | ✅ | 0.67 $ |
| voyages@build | 63.5 → 63.3 | 84 → 87.5 | 41 → 41 | 1480 → 1432 | 0 | ✅ | 0.44 $ |

**18 tâches, 0 régression, tous les tests et critères OK, 5.59 $ au total (≈ 0.31 $ par tâche), modèle Sonnet 5.5.** Les tâches `@build` construisent un écran demandé (les scores ne sont pas leur but) et `@review` relit sans modifier. Mesuré le 9 décembre 2026 (GitHub Actions, runs 48343499700 et 48343524789).

Détail de toutes les mesures et de ce que chaque version a corrigé : **[docs/HISTORIQUE.md](docs/HISTORIQUE.md)**.
Historique des versions : **[CHANGELOG.md](CHANGELOG.md)**.
