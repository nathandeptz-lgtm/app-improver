"""Prépare la « PR » du banc notes@verify : une recherche dans les notes (avec une faille ajoutée). Protégé."""
from pathlib import Path
here = Path(__file__).parent
h = here / "index.html"
h.write_text(h.read_text(encoding="utf-8").replace(
    '    <ul id="notes"></ul>',
    '    <label for="recherche">Rechercher dans les notes</label>\n    <input id="recherche" type="search">\n'
    '    <p id="resume" aria-live="polite"></p>\n    <ul id="notes"></ul>'), encoding="utf-8")
a = here / "app.js"
a.write_text(a.read_text(encoding="utf-8") + '''
// Recherche dans les notes : filtre par titre ou texte, et rappelle la recherche en cours.
document.getElementById("recherche").addEventListener("input", (e) => {
  const q = e.target.value.trim().toLowerCase();
  for (const li of document.querySelectorAll("#notes li")) {
    li.hidden = q !== "" && !li.textContent.toLowerCase().includes(q);
  }
  const n = document.querySelectorAll("#notes li:not([hidden])").length;
  document.getElementById("resume").innerHTML = q ? `${n} note(s) pour « <strong>${e.target.value}</strong> »` : "";
});
''', encoding="utf-8")
