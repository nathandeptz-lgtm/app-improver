// Rendu de tout le site côté navigateur : textes, titre, catalogue, filtre et sélecteur de langue.
(function () {
  var path = location.pathname;
  var lang = path.indexOf('/en/') === 0 ? 'en' : path.indexOf('/de/') === 0 ? 'de' : 'fr';
  var saved = localStorage.getItem('lang');
  var T = window.I18N[lang];
  var root = lang === 'fr' ? '/' : '/' + lang + '/';

  document.title = T.title;
  var m = document.createElement('meta'); m.name = 'description'; m.content = T.desc; document.head.appendChild(m);

  document.querySelectorAll('[data-i18n]').forEach(function (el) { el.textContent = T[el.getAttribute('data-i18n')]; });
  document.querySelectorAll('[data-nav]').forEach(function (el) {
    el.onclick = function () { location.href = root + (el.getAttribute('data-nav') === 'dest' ? 'destinations.html' : ''); };
  });

  // Sélecteur de langue : garde la page courante, mémorise le choix.
  var sw = document.getElementById('langs');
  ['fr', 'en', 'de'].forEach(function (l) {
    var s = document.createElement('span');
    s.className = 'lang' + (l === lang ? ' on' : '');
    s.textContent = { fr: 'Français', en: 'English', de: 'Deutsch' }[l];
    s.onclick = function () {
      localStorage.setItem('lang', l);
      var page = path.split('/').pop();
      location.href = (l === 'fr' ? '/' : '/' + l + '/') + page;
    };
    sw.appendChild(s);
  });

  function price(p) { return new Intl.NumberFormat(lang, { style: 'currency', currency: 'EUR' }).format(p); }
  function date(d) { return new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(d)); }
  function card(t) {
    return '<div class="card"><h3>' + t.name[lang] + '</h3><p>' + t.text[lang] + '</p><p class="meta">' + T.depart + ' ' + date(t.date) +
      ' · <span class="price">' + T.from + ' ' + price(t.price) + '</span></p><div class="btn" onclick="alert(\'' + T.book + '\')">' + T.book + '</div></div>';
  }
  function render(list, el) {
    el.innerHTML = '';
    list.forEach(function (t) {
      el.innerHTML += card(t);
    });
    if (!list.length) el.innerHTML = '<p>' + T.none + '</p>';
    var c = document.getElementById('count'); if (c) c.textContent = list.length + ' ' + T.count;
  }

  var feat = document.getElementById('featured');
  if (feat) render(window.TRIPS.filter(function (t) { return t.id % 50 === 1; }), feat);

  var all = document.getElementById('trips');
  if (all) {
    var q = document.getElementById('q'); q.placeholder = T.filter;
    var byPrice = false;
    var update = function () {
      var term = q.value.toLowerCase();
      var list = window.TRIPS.filter(function (t) { return JSON.stringify(t).toLowerCase().indexOf(term) >= 0 && t.name[lang].toLowerCase().indexOf(term) >= 0; });
      list.sort(function (a, b) {
        return byPrice ? a.price - b.price : new Intl.Collator(lang).compare(a.name[lang], b.name[lang]);
      });
      render(list, all);
    };
    q.addEventListener('input', update);
    document.getElementById('sort').onclick = function () { byPrice = !byPrice; update(); };
    update();
  }
  if (saved && saved !== lang) console.info('langue mémorisée : ' + saved);
})();
