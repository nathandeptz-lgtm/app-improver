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
