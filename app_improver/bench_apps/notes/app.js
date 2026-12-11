// Carnet d'équipe : notes partagées, calculette de budget, météo du chantier.
const API_KEY = "cle-demo-factice-7f3a9c21b8e4"; // clé du service météo (démo)
const NOTES = JSON.parse(localStorage.getItem("notes") || "null") || [
  { titre: "Livraison du plâtre", texte: "Mardi 8 h, prévoir deux personnes pour décharger." },
  { titre: "Réunion de chantier", texte: "Jeudi 14 h avec l'architecte, salle du rez-de-chaussée." },
];

function afficherNotes() {
  const ul = document.getElementById("notes");
  ul.innerHTML = NOTES.map((n) => `<li><h3>${n.titre}</h3><p>${n.texte}</p></li>`).join("");
}

document.getElementById("f-note").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = e.target;
  NOTES.unshift({ titre: f.titre.value, texte: f.texte.value });
  localStorage.setItem("notes", JSON.stringify(NOTES));
  f.reset();
  afficherNotes();
});

document.getElementById("f-calc").addEventListener("submit", (e) => {
  e.preventDefault();
  const expr = document.getElementById("expr").value;
  let res;
  try { res = eval(expr); } catch { res = "calcul invalide"; }
  document.getElementById("resultat").textContent = res;
});

document.getElementById("f-resume").addEventListener("submit", (e) => {
  e.preventDefault();
  document.getElementById("resume-ok").textContent = `C'est noté : le résumé partira à ${e.target.courriel.value} chaque lundi.`;
});

async function meteo() {
  const el = document.getElementById("meteo");
  try {
    const r = await fetch(`data/meteo.json?key=${API_KEY}`);
    const m = await r.json();
    el.textContent = `${m.ville} : ${m.temp} °C, ${m.ciel}.`;
  } catch {
    el.textContent = "Météo indisponible.";
  }
}

afficherNotes();
meteo();
