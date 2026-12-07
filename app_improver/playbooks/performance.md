# Guide performance (à lire avant de corriger)

Ordre de priorité : ce qui pèse le plus dans la métrique en échec, pas ce qui est le plus facile.

## LCP (affichage du plus gros élément)
Découpe le LCP en 4 phases (trace Chrome DevTools) et attaque la plus longue :
1. **TTFB** (réponse serveur) : cache HTTP/CDN, rendu statique ou ISR, éviter les redirections.
2. **Délai de chargement** : l'image LCP doit être découverte tôt. `<img>` dans le HTML (pas en CSS
   ni en JS), `fetchpriority="high"`, jamais `loading="lazy"` sur l'image LCP, `<link rel="preload">`
   si elle est découverte tard.
3. **Durée de chargement** : AVIF/WebP, `srcset` + `sizes` adaptés, dimensions réelles, CDN d'images.
4. **Délai de rendu** : CSS bloquant (critique en ligne, reste différé), polices
   (`font-display: swap` ou `optional`, `preload` des woff2 utilisés, sous-ensembles), JS bloquant.

## TBT / INP (réactivité)
- Découper les longues tâches (> 50 ms) : `scheduler.yield()` ou `setTimeout`, travail en morceaux.
- Moins de JS au démarrage : code splitting par route, `import()` dynamique des composants lourds
  (graphiques, éditeurs, cartes), retirer les polyfills inutiles, analyser le bundle.
- Scripts tiers (analytics, chat, pubs) : `defer`/`async`, chargement après interaction, ou dans un
  web worker (Partytown).
- Hydratation : îlots / composants serveur quand le framework le permet, éviter d'hydrater du statique.
- Gestionnaires d'événements : pas de mise en page forcée (lecture puis écriture du DOM en boucle),
  `debounce` des saisies, virtualiser les longues listes.

## CLS (stabilité)
- `width`/`height` ou `aspect-ratio` sur images, vidéos, iframes, emplacements de pub.
- Réserver la place des contenus injectés (bannières cookies, toasts) ; animer `transform`, pas `top`.
- Polices : `size-adjust` / métriques de repli pour limiter le saut au chargement.

## Réseau
- Compression Brotli/gzip, cache long sur les fichiers versionnés, HTTP/2+.
- `preconnect` vers les origines critiques (max 2-3), supprimer les requêtes en cascade.

## Par framework
- **Next.js** : `next/image` (avec `priority` sur le LCP), `next/font`, `next/dynamic`, composants
  serveur, `@next/bundle-analyzer`. Éviter `"use client"` en haut de l'arbre.
- **Vite + React** : `React.lazy` + `Suspense` par route, `manualChunks` pour isoler les gros vendors,
  `rollup-plugin-visualizer`, `React.memo`/`useMemo` seulement là où le profileur le montre.
- **Vue / Nuxt** : `defineAsyncComponent`, `<NuxtImg>`, `nuxt-booster`, `v-once`/`v-memo`, lazy hydration.
- **Angular** : `@defer`, `NgOptimizedImage`, `OnPush`, lazy routes.
- **Astro / SvelteKit** : îlots `client:visible`/`client:idle`, préchargement de liens raisonnable.

## Pièges
- Un gain inférieur au bruit entre passes n'est pas un gain.
- Ne pas « tricher » Lighthouse (détection de l'outil, contenu caché) : interdit.
- Le gain labo sur TBT n'est qu'un indice pour INP ; ne promets pas de gain INP.
