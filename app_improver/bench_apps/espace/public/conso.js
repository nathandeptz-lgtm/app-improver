// Graphique de consommation « maison », calculé de façon synchrone avant l'affichage de la page.
(function () {
  var t = performance.now(); while (performance.now() - t < 600) {}
  document.addEventListener('DOMContentLoaded', function () {
    var html = '';
    for (var m = 0; m < 24; m++) html += '<div style="display:inline-block;width:3%;margin:1px;background:#66bb6a;height:' + (40 + (m * 37) % 120) + 'px"></div>';
    document.getElementById('conso').innerHTML = html;
  });
})();
