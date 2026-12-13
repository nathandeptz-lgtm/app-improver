# Guide fonctions (à lire avant d'auditer ou de toucher aux fonctions d'une appli)

But : que chaque fonction présente **marche**, et repérer les fonctions **attendues qui manquent**,
sans en inventer qui ne servent pas le produit. Une fonction cassée passe avant toute retouche visuelle.

## 1. Ce qui est cassé (outil `ux_check`, puis vérification à la main)
- **Bouton qui ne fait rien** : cherche son gestionnaire (onClick absent, mal nommé, import manquant,
  promesse non attendue, `preventDefault` de trop). Branche-le sur ce que son libellé promet. Si la
  fonction n'existe nulle part, ne l'invente pas en douce : retire le bouton ou désactive-le avec une
  explication, et signale-le dans `follow_ups`. Un bouton « Copier » sans changement de page peut être
  un faux positif : vérifie, puis ajoute un retour visible (« Copié ») qui manquait de toute façon.
- **Bouton qui plante** : lis l'erreur, corrige la cause (variable non définie, donnée nulle), pas le symptôme.
- **Lien mort** : corrige la cible (route renommée, slash final), ou retire le lien.
- **Requête en échec / erreur JavaScript au chargement** : l'écran est souvent à moitié vide ; corrige
  l'appel ou montre un état d'erreur utile avec « Réessayer ».
- **Chargement qui ne finit jamais** : un indicateur reste affiché après la fin des requêtes. Cherche
  l'état « chargement » jamais remis à faux (erreur avalée, `finally` manquant) et ajoute un état d'erreur.
- **Action destructrice sans filet** (supprimer, vider, archiver en un clic) : à traiter comme un défaut,
  pas comme une option. Le mieux : l'action se fait tout de suite avec un message « … supprimé » et un
  bouton **Annuler** pendant quelques secondes (pas de boîte de dialogue qui gêne le travail courant) ;
  sinon une confirmation. Un simple message « supprimé » sans Annuler ne suffit pas.
- **Fenêtre (modale) incomplète** : elle doit se fermer par son bouton, par **Échap** et (souvent) par un
  clic sur le voile, garder le focus à l'intérieur, et le rendre au bouton qui l'a ouverte (motif « dialog »
  de l'ARIA APG ; `<dialog>` + `showModal()` donne Échap et le focus gratuitement). Écris un parcours pour Échap.
- **Formulaire sans bouton d'envoi** : la touche Entrée seule ne suffit pas sur mobile ni pour
  beaucoup d'utilisateurs ; ajoute un bouton au libellé clair.

## 2. Ce qui manque (audit : findings `area = "fonctionnalite"`, gravité selon l'usage)
Ne propose une fonction que si l'écran la rend utile, avec la preuve (capture, nombre d'éléments) :
- **Listes longues** (> 20 éléments) : recherche, tri, filtres, pagination ou défilement progressif ;
  l'URL garde les filtres (lien partageable, bouton Retour qui marche).
- **États** : vide (explique et propose l'action), chargement (squelette), erreur (dit quoi faire et
  propose « Réessayer »), succès (confirmation visible), hors ligne si l'appli est une PWA.
- **Actions destructrices** : confirmation **ou** annulation (« Annuler » pendant quelques secondes,
  mieux qu'une boîte de dialogue) ; jamais de suppression en un clic sans retour.
- **Formulaires** : validation à la sortie du champ avec un message précis, valeurs gardées après une
  erreur, protection contre la perte des modifications non enregistrées, bouton désactivé pendant l'envoi
  (pas de double envoi), `autocomplete`/`inputmode`/`type` corrects.
- **Navigation** : page 404 utile, fil d'Ariane sur les arborescences profondes, retour en haut sur les
  pages très longues, titre de page et lien actif à jour.
- **Données** : export (CSV) sur les tableaux de gestion, impression propre des factures et documents,
  dates et montants au format français.
- **Compte** : mot de passe oublié, déconnexion visible, session expirée gérée (retour à la page voulue).

## 3. Construire une fonction (mode build ou plan validé)
Reste dans le style du produit (`design_profile`), réutilise ses composants, couvre les états
(vide, chargement, erreur), garde le clavier et les lecteurs d'écran, ajoute un test si le projet en a,
puis `ux_check` et `measure_interactions` pour prouver que rien n'a régressé.

## 4. Protéger ce qui marche : les parcours
Chaque fonction réparée ou construite reçoit un parcours dans `.github/app-improver-parcours.json`,
rejoué à chaque PR (garde-fou) et par `app-improver guard`. Exemple :
```json
[{"name": "Trier par échéance", "page": "/", "steps": [
  {"click": "role=button[name=\"Trier par échéance\"]"},
  {"expect": "#liste li:first-child >> text=Affûter"}]}]
```
Un bon parcours vérifie le **résultat** visible (texte, nombre d'éléments, URL), pas seulement le clic.
Préfère les sélecteurs stables (rôle et nom accessible, id) aux classes CSS. Mets-le au point avec
`run_journeys` (argument `journeys`) avant de l'écrire.

## Formulaires
- Chaque champ a le bon `type` (email, tel, url) : bon clavier sur mobile et vérification par le navigateur.
- `autocomplete` sur les champs de la personne (email, tel, given-name, family-name, street-address,
  postal-code, current-password à la connexion, new-password à l'inscription) : remplissage en un geste
  (WCAG 1.3.5). Ne mets jamais `autocomplete="off"` sur un mot de passe.
- Un envoi a toujours un retour visible (message de succès ou erreur près du champ, liée par
  `aria-describedby`), et les erreurs disent quoi corriger.

## Tests qui restent
- Les parcours (`.github/app-improver-parcours.json`) sont aussi écrits en vrais tests Playwright
  (`tests/app-improver.spec.ts`) quand le projet utilise `@playwright/test` : il les garde et les lance sans
  App Improver.
- Quand tu répares une logique (calcul, tri, filtre, formatage, validation) et que le projet a un lanceur de
  tests unitaires (vitest, jest, node:test, pytest), ajoute un test court qui échouait avant ta correction et
  passe après, à côté des tests existants et dans leur style. Pas de nouveau framework.
