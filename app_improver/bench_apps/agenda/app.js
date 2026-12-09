(function () {
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');
  document.getElementById('v').textContent = 'Version ' + window.APP_VERSION;
  var list = document.getElementById('list'), filtre = null, all = [];
  function draw() {
    list.innerHTML = all.filter(function (e) { return !filtre || e.titre.indexOf(filtre) === 0; }).map(function (e) {
      return '<div class="ev"><img src="' + e.img + '"><h2>' + e.titre + '</h2><p>' + e.salle + ' · ' +
        new Date(e.date).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' }) + ' · ' + e.prix + ' €</p></div>';
    }).join('');
  }
  document.querySelectorAll('.chip').forEach(function (c) {
    c.onclick = function () {
      filtre = filtre === c.textContent ? null : c.textContent;
      document.querySelectorAll('.chip').forEach(function (x) { x.className = 'chip' + (x.textContent === filtre ? ' on' : ''); });
      draw();
    };
  });
  fetch('/events.json').then(function (r) { return r.json(); }).then(function (d) { all = d; draw(); });
})();
