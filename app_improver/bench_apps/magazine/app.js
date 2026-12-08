// Carrousel « À la une » injecté après coup, au-dessus du contenu.
setTimeout(function () {
  var c = document.createElement('div');
  c.className = 'carrousel';
  c.innerHTML = '<strong>À la une</strong> : le marché couvert rouvre ses portes samedi, et les producteurs sont de retour.';
  var main = document.querySelector('main');
  main.insertBefore(c, main.firstChild);
}, 1200);
// « Lire plus » : calcule la suite de façon très lente.
document.addEventListener('click', function (e) {
  if (!e.target.matches('.lire')) return;
  var t = performance.now(); while (performance.now() - t < 450) {}
  e.target.parentElement.querySelector('.suite').hidden = false;
  e.target.remove();
});
