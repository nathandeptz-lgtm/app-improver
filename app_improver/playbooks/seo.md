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

## Contenu dans le HTML initial : pas de raccourci
Mettre le texte dans `<noscript>` ou un `<template>` ne compte pas (ce n'est pas ce que voit le visiteur,
et le contrôle l'ignore). Faire un vrai rendu serveur ou au build, ou un premier rendu statique que
JavaScript reprend ensuite.
