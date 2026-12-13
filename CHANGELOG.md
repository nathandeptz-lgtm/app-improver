# Historique des versions

## 3.2.1 (13 déc. 2026), abonnement Claude
- L'agent peut tourner avec ton abonnement Claude (Pro, Max…) au lieu de crédits API : jeton
  `claude setup-token` dans le secret `CLAUDE_CODE_OAUTH_TOKEN`, ou connexion locale `claude`. Prioritaire
  sur `ANTHROPIC_API_KEY` quand il est fourni (`APP_IMPROVER_AUTH=api|subscription` pour forcer). Usage
  personnel uniquement. Aucune nouvelle fonction d'amélioration.

## 3.2.0 (13 déc. 2026), réparation SEO
- Passe de réparation aussi quand un problème SEO grave reste à la fin (contenu visible seulement après
  JavaScript, extraits interdits, sitemap vers des pages non indexables, page orpheline).
- Guide : comment écrire en HTML statique une liste construite en JavaScript à partir d'un JSON.
- Banc Sonnet voyages (trilingue) : 42 → 0 problèmes SEO (contre 42 → 6 en 3.1), perf 63 → 100, réactivité
  des clics 1 408 → 96 ms, 0 régression, 0,97 $. epicerie et dashboard non lancés (crédit API épuisé).

## 3.1.0 (13 déc. 2026), référencement et réponses IA
D'après le guide de Google sur l'IA générative dans la recherche (mai 2026) et ses règles sur les sitemaps
et les données structurées :
- **Extraits interdits** : `nosnippet` ou `max-snippet:0` (balise ou en-tête) excluent une page des réponses
  IA de Google (AI Overviews, AI Mode) ; `data-nosnippet` sur l'essentiel du texte aussi. Bloquant.
- **Sitemap** : pages non indexables listées (404, noindex, canonical ailleurs, URL avec paramètre), `lastmod`
  dans le futur ou identique partout.
- **Pages orphelines** (liées par aucune autre page) et pages sans `<main>`.
- **Données structurées** : propriétés requises (adresse d'un commerce, `position` du fil d'Ariane, prix et
  devise d'une offre, nombre d'avis d'une note, date d'un article…) et fidélité au texte visible (un titre
  d'article qui n'est pas celui de la page).
- Guide SEO de l'agent : pas de llms.txt pour Google, pas de découpage en petites pages, ne jamais inventer
  un nombre d'avis, retirer une page de remerciement du sitemap sans toucher à son noindex.
- Nouvelle appli de test « cabinet » : Lighthouse SEO à 100 mais 16 pièges. Banc Sonnet : 16/16 critères
  cachés, 9 → 0 problèmes importants (nombre d'avis repris de la page, pas inventé). vitrine 16 → 0,
  recettes 13 → 0, voyages 42 → 6 ; 0 régression ; 1,57 $.

## 3.0.0 (13 déc. 2026)
Regroupe les versions 2.1 à 2.9 : secrets dans l'historique git, tablette et thème sombre, formulaires,
résilience (API en panne, 404), vérification des faits annoncés, dépendances, fenêtres modales, traduction
et formats, tests Playwright écrits dans le dépôt, erreurs de production (Sentry).
Banc complet Sonnet (14 tâches : amélioration de 10 applis, création d'écran, vérification de PR, 2 audits) :
14/14 critères atteints, 0 régression, 0 commit annulé, 4,45 $ (0,32 $ par tâche). 86 des 92 chiffres
annoncés confirmés par la contre-mesure ; les 6 autres (souvent un gain sous-estimé) et 3 numéros de ligne
faux sont ceux que le vérificateur repère et corrige dans la PR.

## 2.9.0 (13 déc. 2026), erreurs de production
- Avant d'auditer ou d'améliorer : les erreurs **Sentry** non résolues les plus fréquentes (occurrences,
  utilisateurs touchés, fichier et ligne du code de l'appli, hors node_modules) si `SENTRY_AUTH_TOKEN`,
  `SENTRY_ORG` et `SENTRY_PROJECT` sont fournis (`SENTRY_URL` pour une instance auto-hébergée), et une visite
  du site en ligne (`production_url`) qui relève erreurs JavaScript et requêtes en échec. Elles sont données
  à l'agent en priorité et listées dans la PR. Lecture seule.

## 2.8.0 (13 déc. 2026), tests qui restent dans le dépôt
- Les parcours rejoués sont aussi écrits en test Playwright (`tests/app-improver.spec.ts`) quand l'appli
  utilise @playwright/test ; commande `app-improver tests`. Vérifié avec le vrai lanceur Playwright 1.66.
- Quand l'agent corrige une logique (calcul, filtre, validation), il ajoute un test unitaire avec l'outil de
  test du projet.

## 2.7.0 (13 déc. 2026), traduction et formats
- Sur une page en français : libellés d'interface restés en anglais (« Submit », « Loading… », « Search »,
  textes indicatifs, aria-label), montants (`1,234.50 €`), dates (`12/25/2026`) et heures (`3 PM`) au format
  anglais. Les passages balisés dans une autre langue, le code et les mots identiques en français (OK, Menu)
  sont ignorés. Guide « Langue et formats » (Intl.NumberFormat, Intl.DateTimeFormat).
- Banc Sonnet : notes 6/6 critères (dont interface en français), taches 33 → 0, voyages (trilingue) tout à
  100 et 13 → 0 ; 37/37 chiffres annoncés confirmés ; 0 régression ; 1,54 $.

## 2.6.0 (13 déc. 2026), dépendances et fenêtres modales
- Commande `deps` (sans IA, aussi dans le workflow) : met à jour les dépendances dans la plage autorisée par
  `package.json`, avec build et tests après chaque essai ; si l'ensemble casse, paquet par paquet, en ne
  gardant que ceux qui passent. PR avec failles connues avant → après, poids du build, versions plus récentes
  hors plage et majeures à faire à la main. Essai : 2 paquets mis à jour, 1 écarté car il cassait un test.
- Contrôle sans IA : une fenêtre modale ouverte doit se fermer avec Échap (oubli vu 2 fois sur 12 au banc,
  désormais mesuré et bloquant). crm : 9/9 deux fois de suite.
- Le build passe avant les tests (les tests de bout en bout s'appuient souvent sur lui).
- Vérificateur : « SEO : 5 → 4 » (nombre de problèmes) n'est plus pris pour un score.

## 2.5.0 (12 déc. 2026), exactitude des informations
- **Vérification des affirmations par le code** : chaque chiffre « avant → après » annoncé (LCP, FCP, TBT,
  CLS, scores) est confronté à la contre-mesure indépendante ; chaque fichier et ligne cités doit exister ;
  chaque fichier annoncé comme modifié doit être dans le diff. Un fichier absent que le code appelle (lien
  mort) ou qu'un correctif propose de créer n'est pas une erreur. Résultat dans la PR et le bilan client.
- Si une affirmation ne tient pas, l'agent corrige son rapport (sans toucher au code) ; la correction ne
  peut jamais retirer un constat.
- Audit : fonctions manquantes passées au crible rubrique par rubrique, preuves vérifiables.
- Fiabilité mesurée (chaque tâche lancée 2 fois, Sonnet) : 13/14 puis 6/6 critères atteints, 56/56 chiffres
  annoncés confirmés par la mesure, 0 régression ; ≈ 5,2 $.

## 2.4.0 (12 déc. 2026), étude de 21 037 agents
- Étude de 21 037 dépôts d'agents (recherche GitHub, classés en 25 capacités ; tableur
  `catalogue-agents-21k.xlsx`). Manques retenus et ajoutés :
- **Résilience** : chaque page est rechargée avec son API en panne simulée (réponses 503) ; une page
  muette, bloquée sur « Chargement… » ou qui affiche « undefined » est signalée et corrigée.
- **Page 404** : une adresse inconnue doit dire « introuvable » et offrir un lien de retour.
- Guide **anti-interface générique d'IA** (direction artistique du produit, hiérarchie, vrai contenu) et
  **états oubliés** (chargement, vide, erreur avec « Réessayer », rempli).
- Banc Sonnet : taches 33 → 0, crm 4 → 0 (9/9), notes 5 → 0 (5/5), recettes tout à 100 ; 0 régression, 1,14 $.

## 2.3.0 (11 déc. 2026), formulaires
- Champs au mauvais type (e-mail ou téléphone en `text` : mauvais clavier sur mobile, pas de vérification)
  et saisie automatique absente (`autocomplete`, WCAG 1.3.5) repérés sans IA ; guide « Formulaires ».
- Banc Sonnet : notes (5 critères dont le formulaire), taches 32 → 0, crm 9/9 ; 0 régression, 0,97 $.

## 2.2.0 (11 déc. 2026), tablette et thème sombre
- Contrôle de l'interface aussi en **tablette** (768 px), où les menus à moitié repliés débordent souvent.
- **Thème sombre** : si le site en propose un, les textes devenus illisibles dans ce thème (contraste
  < 4,5:1, mesuré sur le fond réel) sont signalés et bloquent une PR qui en ajoute.
- Gitleaks vérifié sur GitHub : installé (8.28.0) et utilisé pour l'historique git.
- Banc Sonnet : notes (4 critères dont thème sombre), notes@audit, taches, crm 9/9 ; 0 régression, 0,97 $.

## 2.1.0 (11 déc. 2026), secrets dans l'historique git
- Un secret retiré du code reste lisible dans l'historique git : l'agent le cherche dans tous les commits
  (Gitleaks s'il est installé, ajouté au workflow ; sinon recherche intégrée, sans outil à installer, qui
  ignore les exemples et les variables d'environnement) et met sa révocation en tête des suites à donner.
- Tâche de banc `notes@audit` : une clé de paiement ajoutée puis supprimée deux commits plus tôt. Banc
  Sonnet : notes@audit, notes et taches@verify OK, 0 régression, 0,48 $.

## 2.0.0 (11 déc. 2026)
Regroupe les versions 1.1 à 1.6 : interface et fonctions, parcours utilisateur, régression visuelle,
vérification de PR, `init`, sécurité du code (Semgrep, Knip) et exposition, relecture des PR. Le contrôle
gratuit `guard` a été essayé de bout en bout : il bloque une PR qui ajoute une faille XSS.
Banc complet Sonnet (14 tâches : amélioration, création d'écran, audit, vérification de PR) : 14/14
critères atteints, 0 régression, ≈ 3,6 $.

## 1.6.0 (11 déc. 2026), outils du marché et sécurité du code
- **Semgrep** (analyse statique reconnue) : règles embarquées sans réseau (XSS par innerHTML et
  dangerouslySetInnerHTML, eval, document.write, secrets et clés en dur, jetons en localStorage, appels
  en http://) + paquets communautaires p/javascript, p/typescript, p/react, p/secrets quand le registre est
  joignable (CI). **Knip** : fichiers, dépendances et exports inutilisés (CI).
- Outil `code_scan` pour l'agent ; résultats dans le rapport, la PR et le bilan. Garde-fou : une PR qui
  ajoute une alerte haute ou moyenne, ou un secret, est bloquée (l'existant est seulement signalé).
- **Exposition** (inspiré des règles passives de ZAP) : sur le site public, fichiers sensibles servis par
  erreur (.env, .git, .npmrc, sauvegardes ; vérifiés par leur contenu, pas de fausse alerte sur une appli
  monopage), cookies de session sans HttpOnly/Secure/SameSite, version du serveur annoncée ; dans le build,
  source maps livrées et secrets intégrés au JavaScript (bloque la PR s'il en apparaît un).
- **Relecture des PR** (idée reprise de PR-Agent) : `verify` liste les alertes Semgrep que la PR ajoute
  (base contre branche) et l'agent juge chacune (vraie faille ou faux positif) ; `guard`, gratuit et lancé
  sur toutes les PR, compare aussi Semgrep, Knip, dépendances et build, et signale une faille ajoutée.
  Tâche de banc `notes@verify` : une recherche qui marche mais réinjecte la saisie en HTML (XSS).
- Passe de réparation aussi quand un défaut grave de l'interface présent au départ l'est encore à la fin
  (vu au banc : défilement horizontal corrigé puis recassé par un commit suivant).
- Appli de test « notes » : trois failles cachées (XSS stockée, eval, clé d'API en dur) et critères qui
  vérifient aussi que les fonctions marchent encore.
- Corrigé après la démo sur une 2e vraie appli : connexion annoncée réussie alors que l'appli restait sur la
  page de connexion (preuve exigée maintenant : élément `success` ou sortie de la page + cookies), bilan
  d'audit « 89 → 89 » (un audit montre l'état actuel), barre de navigation fixe vue comme un chevauchement,
  bouton Imprimer et téléchargements vus comme des boutons morts, zone de dépôt de fichier (label) vue comme
  injoignable au clavier.

## 1.5.0 (10 déc. 2026), fiable sur une vraie appli
- Commande `init` : écrit `.app-improver.toml` tout seul (Next.js, Vite, Nuxt, SvelteKit, Astro, Angular,
  CRA, Flask, FastAPI, Django, statique ; npm/pnpm/yarn/bun), lance l'appli, trouve ses pages et sa page de
  connexion ; aucun secret (compte de test lu dans l'environnement).
- Contrôle interface essayé sur une vraie appli privée (7 écrans connectés) : **46 → 11 alertes, 0 haute,
  0 fausse alerte fonctionnelle**. Corrigé : contenu des `<details>` fermés (checkVisibility), éléments
  sr-only, options de `<select>`, rectangles découpés par les conteneurs qui défilent, liens sur plusieurs
  lignes, recherche à un seul champ, squelettes paresseux hors écran, espacement des cibles mesuré ligne par
  ligne, badges et unités très courts. Les 11 restantes sont basses (vraies mais voulues ou mineures).
- Guide fonctions : fenêtre modale complète (bouton, Échap, focus).
- Sûr sur une vraie appli : pendant l'exploration des boutons, aucune écriture ne part au serveur (POST, PUT,
  PATCH, DELETE et actions serveur bloqués avant l'envoi ; leur tentative prouve que le bouton marche).
- Bilan client après un audit : le plan d'action par priorité, en mots simples.

## 1.4.0 (10 déc. 2026), vérification de PR
- Mode `verify` : teste une PR (même humaine) dans un vrai navigateur à partir de sa description et de son
  diff, essaie les cas limites, et donne un verdict (vérifiée, en partie, bugs, impossible) avec, pour chaque
  bug, le parcours qui le reproduit. Commente la PR. Les bugs déjà présents avant la PR sont signalés à part.
- Tâches de banc `taches@verify` (bug caché) et `crm@verify` (PR correcte).

## 1.3.0 (10 déc. 2026), régression visuelle
- Captures prises par le code avant et après (390 et 1280 px, animations coupées), deux captures de
  référence pour retirer le bruit (dates, carrousels), part de pixels changés et zones touchées.
- Image « avant | après » avec les zones encadrées : dans `.app-improver/visuel/`, la PR et le bilan client.
- Outil `visual_diff` : l'agent vérifie ses effets de bord visuels avant de conclure.
- Pillow devient une dépendance.

## 1.2.0 (10 déc. 2026), parcours utilisateur
- Parcours rejoués dans un vrai navigateur avant/après chaque passe (outil `run_journeys`) : ceux du projet
  (`journeys` dans `.app-improver.toml`) et ceux que l'agent écrit pour chaque fonction réparée ou construite
  dans `.github/app-improver-parcours.json`. Ils restent dans le dépôt et repassent à chaque PR, comme les
  tests des outils de QA du marché, sans framework à installer.
- Garde-fou : un parcours qui marchait et casse, ou un parcours ajouté qui échoue, bloque la PR.
- Mode `guard` (gratuit, sans IA) : ajoute les contrôles interface/fonctions et les parcours.
- Une suppression sans annulation ni confirmation est traitée comme une fonction cassée.
- Captures : noms de fichier sûrs (une page avec `?` cassait l'envoi des résultats).
- Appli de test « crm » (React) aux critères cachés.

## 1.1.0 (9 déc. 2026), interface et fonctions
- Contrôle interface sans IA (outil `ux_check`), en 390 et 1280 px : défilement horizontal, textes qui se
  chevauchent ou coupés, images cassées ou déformées, cibles tactiles < 24 px (WCAG 2.5.8 avec son
  exception d'espacement), texte trop petit, lignes trop longues, système de design dispersé.
- Contrôle des fonctions : chaque bouton est cliqué sur une page fraîche (sauf suppression, paiement,
  déconnexion…) ; boutons sans effet ou qui plantent, liens internes morts, erreurs JavaScript, requêtes
  en échec, chargements qui ne finissent jamais, formulaires sans bouton d'envoi. Un défaut ajouté bloque la PR.
- Guide `fonctionnalites.md` : réparer ce qui est cassé, repérer les fonctions attendues qui manquent
  (recherche, filtres, états vides, annulation, validation…). L'audit les liste en findings « fonctionnalite ».
- Contrôle clavier : plus de faux « piège » sur les champs date/heure natifs, plus de faux « inaccessible »
  sur les boutons désactivés (`aria-disabled`, `disabled`, `inert`, `pointer-events: none`). Cas signalés sur une vraie appli.
- Appli de test « taches » (+ tâche de construction : recherche et filtre gardés dans l'URL).

## 1.0.0 (9 déc. 2026)
Version stable : README remis au propre, configuration d'exemple complète, banc complet de
non-régression sur les 18 tâches de test (voir README, « Résultats au banc d'essai »).

## 0.12.0 (9 déc. 2026)
- Bilan client avant/après en HTML (`bilan.html`), en mots simples.
- Sécurité de base : failles connues des dépendances (npm audit) et en-têtes de sécurité ; une PR qui
  ajoute une faille critique ou haute est bloquée, l'agent corrige celles qui existent.
- Mesure « téléphone lent en 3G lente » avant/après.
- Commande `suivi` : vrais visiteurs Chrome avant/après une mise en ligne (historique CrUX).
- Le texte caché dans `<noscript>`/`<template>` ne compte plus comme contenu du HTML initial.

## 0.11.0 (9 déc. 2026), recherche web
- Diagnostic des clics lents : attente / traitement / affichage et fonction en cause (Long Animation Frames).
- Parcours réel au clavier (WCAG 2.2) dans le contrôle d'accessibilité.
- Lighthouse 13 (repli automatique sur la v12), outil `web_guidance` (guides officiels Chrome).
- robots.txt : Google/Bing et moteurs de réponse IA (recherche ≠ entraînement), CSS/JS bloqués.
- Guides : Speculation Rules, bfcache, `scheduler.yield()`, Next.js 16, React Compiler 1.0.

## 0.10.0
- Passe de réparation : l'agent corrige une régression confirmée avant d'ouvrir la PR.
- Contrôle hreflang croisé (lien retour, langue, x-default, version absente).
- Tolérance du poids du JS : max(2 Ko, 3 %).

## 0.9.0
- Pages réservées aux clients connectés (compte de test, cookie transmis à Lighthouse).

## 0.8.0
- Sonnet 5.5 par défaut partout (même qualité qu'Opus au banc, environ 3 fois moins cher), consigne de périmètre en création d'écran.

## 0.7.0
- Réactivité aux clics et saisies (INP en labo), bloquante en cas de ralentissement.

## 0.6.0
- Contrôle SEO technique sans IA, bloquant.

## 0.5.0
- Choix automatique du modèle, passe de secours Opus, contrôle anti-perte de contenu.

## 0.3.0 – 0.4.0
- Fonctions reprises des meilleurs agents existants (COMPARATIF.md), étude de 1 000 agents open source.
