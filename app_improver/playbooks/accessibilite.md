# Guide accessibilité (WCAG 2.2 AA)

Commence par `check_accessibility` (axe-core) ; traite d'abord `critical` puis `serious`.

- **Noms accessibles** : chaque bouton/lien a un texte ou un `aria-label` ; icônes seules → libellé.
- **Images** : `alt` utile, `alt=""` si décorative.
- **Formulaires** : `<label for>` sur chaque champ, erreurs liées par `aria-describedby`, pas de
  placeholder comme seul libellé.
- **Structure** : un `h1` par page, niveaux sans saut, `main`/`nav`/`header`/`footer`, `lang` sur `html`.
- **Clavier** : tout est atteignable et utilisable au clavier, ordre logique, focus visible
  (`:focus-visible`), pas de piège (modales : focus déplacé et rendu à la fermeture, `Échap` ferme).
- **Contraste** : 4,5:1 texte normal, 3:1 gros texte et éléments d'interface.
- **Cibles** : 24×24 px minimum (2.5.8), 44×44 visé sur mobile.
- **ARIA** : HTML natif d'abord ; un rôle ARIA faux est pire que pas de rôle.
- **Mouvement** : respecter `prefers-reduced-motion` ; pas de clignotement.
Vérifie au clavier avec Chrome DevTools quand c'est disponible (tabulation à travers la page).

## Clavier (WCAG 2.1.1, 2.4.7, 2.4.11, 2.1.2)
`check_accessibility` parcourt aussi la page avec Tab, ce que axe ne fait pas. À corriger en priorité :
- élément cliquable inaccessible au clavier (`<span onclick>`, `<div>` avec `cursor: pointer`) : en faire
  un `<button>` (action) ou un `<a href>` (navigation), pas un `tabindex="0"` bricolé ;
- focus invisible : `:focus-visible { outline: 2px solid …; outline-offset: 2px }`, contraste ≥ 3:1,
  jamais `outline: none` sans remplacement ;
- focus masqué par un en-tête ou un bandeau collant (2.4.11) : `scroll-padding-top` égal à la hauteur
  de l'en-tête, bandeaux qui ne recouvrent pas le contenu ;
- cibles d'au moins 24 × 24 px (2.5.8, AA) ; 44 × 44 px reste la bonne pratique sur mobile.
