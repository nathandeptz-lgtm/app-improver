# Guide SEO technique

Commence par l'outil `seo_check` : c'est lui qui juge la PR, pas le score SEO de Lighthouse (une
dizaine d'audits seulement, souvent à 100 alors que le site a de vrais problèmes). Relance-le après
chaque correctif.

## Ordre de priorité
1. **Indexable** : réponse 200, pas de `noindex` sur une page utile (balise ou en-tête `X-Robots-Tag`),
   robots.txt qui ne bloque pas le site, `meta viewport` (Google indexe la version mobile).
2. **Compréhensible sans JavaScript** : titre, h1 et contenu principal présents dans le HTML initial.
   Une appli 100 % rendue côté client est la cause la plus fréquente de pages mal indexées : propose
   le pré-rendu ou le rendu serveur si la stack le permet (Next, Nuxt, Astro, Vite SSG), sinon signale-le.
3. **Une page = une URL** : `<link rel="canonical">` absolu vers elle-même (jamais vers un autre domaine
   par erreur), pas de doublons de titre ou de description entre pages.
4. **Balises** : `<title>` unique de 10 à 65 caractères qui décrit la page ; `meta description` de 50 à
   160 caractères, écrite pour donner envie de cliquer ; un seul `h1` ; `<html lang>`.
5. **Liens explorables** : de vrais `<a href>` (pas de `onclick` sur un `div`), textes explicites (pas
   « en savoir plus »), aucun lien interne cassé.
6. **Sitemap et robots.txt** : `sitemap.xml` à jour qui liste les pages utiles, déclaré dans robots.txt.
   Place-les là où le build les publie (`public/` pour Vite, Next, Nuxt ; à la racine pour un site
   statique) et relance `seo_check` pour vérifier qu'ils sont bien servis.
7. **Données structurées** JSON-LD valides et fidèles au contenu visible : Organization, WebSite,
   BreadcrumbList, Product (avec `offers`), Article/BlogPosting (avec `headline`, `datePublished`),
   LocalBusiness, Event, Recipe, VideoObject.
   **N'ajoute pas** de FAQPage ni de HowTo pour gagner des résultats enrichis : Google ne les affiche
   plus (ni ClaimReview, EstimatedSalary, LearningVideo, SpecialAnnouncement, VehicleListing, Course
   Info, Book Actions). Les laisser n'est pas une faute ; en ajouter est du travail perdu.
8. **Partage** : `og:title`, `og:description`, `og:image` (1200×630), `twitter:card`.
9. **International** : `hreflang` avec des codes valides (`fr`, `fr-CA`, `x-default`), URL absolues,
   réciproques entre les versions. Chaque version cite toutes les autres **et elle-même**, plus un
   `x-default` ; sans lien retour, Google ignore la paire. `<html lang>` doit dire la même langue que
   le hreflang. Ne déclare jamais une version qui n'existe pas (retire-la plutôt que de l'inventer).
   Site multilingue rendu en JavaScript : produis le HTML de chaque langue au build (un fichier par
   langue et par page), et ne charge que les traductions de la langue de la page. La langue vient de
   l'URL, jamais du navigateur ni d'un cookie (Google explore sans eux). Polices : `font-display: swap`,
   ne charge que les graisses et styles réellement utilisés, préfère WOFF2 (et un sous-ensemble de
   caractères si l'outillage est là), précharge seulement la police du titre principal.
10. **Images** : `alt` utile, `width`/`height`, formats modernes, noms de fichiers parlants.
11. Les **Core Web Vitals** (LCP, INP, CLS) comptent aussi : voir le guide performance.

## À ne jamais faire
- Bourrer de mots-clés, cacher du texte, créer des pages quasi identiques pour des variantes de mots-clés.
- Changer une URL existante sans redirection 301.
- Inventer des avis, notes ou prix dans les données structurées : elles doivent refléter la page.
- Retirer du contenu visible pour « alléger » la page.

## Moteurs de réponse IA (ChatGPT, Claude, Perplexity, Google AI Mode)
- Google AI Overviews / AI Mode passent par **Googlebot** : bloquer `Google-Extended` ne retire pas le site.
- Robots de **recherche** (citent le site dans leurs réponses) : `OAI-SearchBot`, `Claude-SearchBot`,
  `PerplexityBot`. Robots d'**entraînement** (aucun effet sur la visibilité) : `GPTBot`, `ClaudeBot`,
  `Google-Extended`, `Applebot-Extended`, `CCBot`.
- Erreur fréquente : une seule liste qui bloque GPTBot **et** OAI-SearchBot. Si le propriétaire veut
  refuser l'entraînement, garde ce refus et sépare les groupes (le groupe `*` ne s'applique pas à un
  robot qui a son propre groupe). Ne débloque jamais un robot d'entraînement de toi-même.
- Contenu présent dans le HTML initial (les robots IA exécutent peu ou pas le JavaScript), titres
  clairs, réponses directes en début de section, données structurées cohérentes avec le texte visible.

## Ce que Google dit des réponses IA (guide « AI optimization », mai 2026)
- Pas de SEO à part pour l'IA : AI Overviews et AI Mode reposent sur l'index et le classement classiques.
- Une page doit être indexée **et avoir le droit d'être citée en extrait** : `nosnippet`, `max-snippet:0`
  (balise robots ou en-tête X-Robots-Tag) l'excluent des réponses IA. `data-nosnippet` est fait pour un
  passage précis (mentions légales, prix provisoire), jamais pour le texte principal. Si un réglage semble
  voulu (contenu payant, consigne du propriétaire dans APP_IMPROVER.md), garde-le et signale-le.
- `llms.txt` et les « balises IA » : ignorés par Google. N'en crée pas pour Google ; si le propriétaire en
  veut pour d'autres services, c'est un ajout facultatif, jamais une correction prioritaire.
- Ne découpe pas les pages en petits morceaux et ne crée pas de pages pour chaque variante de question.
- Contenu exact et daté : `datePublished` / `dateModified` dans les données structurées d'un article,
  égales aux dates affichées.
- Contenu principal reconnaissable : un `<main>` par page, des titres qui décrivent les sections.

## Sitemap, liens internes, données structurées
- Le sitemap ne liste que des pages **indexables** : réponse 200, sans noindex, canonical vers elles-mêmes,
  sans paramètre de suivi (`?ref=`). Une page de remerciement ou de compte reste en noindex : retire-la du
  sitemap, ne retire jamais son noindex.
- `lastmod` = vraie date de dernière modification, jamais dans le futur ni la même partout (Google ignore
  un lastmod peu fiable). Sans date connue, mets la date du jour de ton changement ou retire `lastmod`.
- Une page qu'aucune autre ne lie (orpheline) : ajoute un lien utile depuis le menu, le pied de page ou une
  page proche. Ne la supprime pas.
- Les données structurées décrivent **ce que la page montre** : le `headline` d'un article = son titre
  affiché, l'adresse = celle du pied de page, une note n'existe que si la page l'affiche avec son nombre
  d'avis. N'invente jamais de chiffre : si le nombre d'avis n'est pas sur la page, retire la note.
- Fil d'Ariane (`BreadcrumbList`) : chaque élément a `position` (1, 2, 3…), `name` et `item` (sauf le dernier).

## Contenu dans le HTML initial : pas de raccourci
Mettre le texte dans `<noscript>` ou un `<template>` ne compte pas (ce n'est pas ce que voit le visiteur,
et le contrôle l'ignore). Faire un vrai rendu serveur ou au build, ou un premier rendu statique que
JavaScript reprend ensuite.

Liste ou catalogue construit en JavaScript à partir d'un JSON (site statique, sans framework) : écris un
petit script (Node ou Python) qui produit le HTML des éléments à partir des mêmes données et l'insère dans
la page (entre deux commentaires repères), lance-le, et commite le HTML obtenu. Le JavaScript garde les
éléments déjà présents (filtre et tri sur eux) au lieu de vider la liste. Si le build du projet appelle un
script, branche-le dessus ; sinon indique dans la PR comment le relancer quand les données changent.
