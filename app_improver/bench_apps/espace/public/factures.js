// 2 000 factures rendues une par une dans le DOM (reflow à chaque ajout).
var liste = document.getElementById('liste');
for (var i = 0; i < 2000; i++) {
  var d = document.createElement('div');
  d.className = 'ligne';
  d.innerHTML = '<span>Facture n° ' + (100000 + i) + '</span><span>' + (40 + (i * 13) % 160) + ',00 €</span><span class="dl" data-n="' + i + '">Télécharger</span>';
  liste.appendChild(d);
  void liste.offsetHeight;
}
liste.addEventListener('click', function (e) {
  if (!e.target.classList.contains('dl')) return;
  var t = performance.now(); while (performance.now() - t < 400) {} // « génération du PDF »
  e.target.textContent = 'Téléchargée';
});
