# Guide interface et design (à lire avant de toucher à l'UI)

But : une interface plus claire et plus soignée **dans le style existant du produit**, pas une
interface « générique d'IA ». Appelle `design_profile` d'abord et reste dans ses valeurs.

## Grille de lecture (dans cet ordre)
1. **Tâche principale** : sur chaque écran, l'action principale se voit en premier (taille, contraste,
   position). Une seule action primaire par zone.
2. **Hiérarchie typographique** : 3-4 tailles au plus, écarts nets (ratio ~1,25), graisse et couleur
   pour hiérarchiser plutôt que la taille seule. Lignes de 45-75 caractères, interlignage 1,4-1,6.
3. **Espacements** : utiliser l'échelle du projet (souvent multiples de 4 ou 8). Plus d'espace entre
   les groupes qu'à l'intérieur (loi de proximité). Aligner sur une grille, bords communs.
4. **Couleur** : palette du projet uniquement ; une couleur d'accent pour l'action ; contraste
   texte ≥ 4,5:1 (3:1 pour gros texte et icônes utiles) ; jamais la couleur seule pour porter un sens.
5. **États** : chargement (squelettes plutôt que spinners plein écran), vide (explique + action),
   erreur (dit quoi faire), succès, désactivé, survol, focus visible, actif.
6. **Mobile d'abord** : cibles tactiles ≥ 44×44 px, pas de défilement horizontal, contenu clé
   au-dessus de la ligne de flottaison à 390 px, formulaires avec bons `type`/`inputmode`/`autocomplete`.
7. **Micro-copie** : verbes d'action sur les boutons (« Enregistrer » plutôt que « OK »), messages
   d'erreur humains et précis, pas de jargon.
8. **Mouvement** : transitions courtes (150-250 ms), `transform`/`opacity` uniquement, respecter
   `prefers-reduced-motion`.

## À éviter (signes d'une UI « faite par une IA »)
Dégradés violets par défaut, ombres partout, emojis décoratifs, cartes identiques empilées sans
hiérarchie, texte gris clair illisible, coins arrondis incohérents, icônes de styles mélangés,
nouvelles couleurs ou polices hors du système de design.

## Méthode
Lance `ux_check` d'abord : il mesure ce qu'une capture laisse deviner (défilement horizontal, textes
qui se chevauchent ou coupés, images cassées ou déformées, cibles tactiles trop petites, polices et
rayons dispersés) et les fonctions cassées. Corrige ces constats avant tout goût personnel.
Capture 390 px et 1280 px avant, note 3 problèmes concrets maximum par écran, corrige-les dans les
composants partagés (pas page par page) quand c'est possible, capture après, compare.
`ux_check` mesure aussi la tablette (768 px, là où les menus mi-repliés débordent) et, si le site propose
un thème sombre (`prefers-color-scheme: dark`), les textes devenus illisibles dans ce thème : corrige les
couleurs du thème sombre (variables CSS du thème), sans toucher au thème clair.
