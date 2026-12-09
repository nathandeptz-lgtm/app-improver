// Tableau des tâches de l'atelier (données de démonstration).
const TACHES = [
  { nom: "Commander le bois de chêne", qui: "Camille", echeance: "2026-12-18", fait: false },
  { nom: "Poncer la table Dupont", qui: "Karim", echeance: "2026-12-12", fait: true },
  { nom: "Devis cuisine Martin", qui: "Camille", echeance: "2026-12-15", fait: false },
  { nom: "Livraison bibliothèque Leroy", qui: "Inès", echeance: "2026-12-11", fait: false },
  { nom: "Vernir les chaises du café", qui: "Karim", echeance: "2026-12-20", fait: false },
  { nom: "Réparer la scie à ruban", qui: "Inès", echeance: "2026-12-10", fait: true },
  { nom: "Photos du catalogue d'hiver", qui: "Camille", echeance: "2026-12-22", fait: false },
  { nom: "Facture atelier partagé", qui: "Inès", echeance: "2026-12-14", fait: false },
  { nom: "Monter le bureau Garnier", qui: "Karim", echeance: "2026-12-16", fait: false },
  { nom: "Affûter les ciseaux à bois", qui: "Karim", echeance: "2026-12-09", fait: true },
  { nom: "Rappeler le fournisseur de colle", qui: "Inès", echeance: "2026-12-13", fait: false },
  { nom: "Préparer le stand du marché de Noël", qui: "Camille", echeance: "2026-12-19", fait: false },
];

let masquerFaites = false;

function afficher(liste) {
  const ul = document.getElementById("liste");
  ul.innerHTML = "";
  for (const t of liste) {
    if (masquerFaites && t.fait) continue;
    const li = document.createElement("li");
    li.innerHTML = `<img class="av" src="img/camille.jpg" alt="">
      <span class="nom">${t.nom}</span>
      <span class="qui">${t.qui} · ${new Date(t.echeance).toLocaleDateString("fr-FR")}${t.fait ? " · terminée" : ""}</span>
      <button class="ic" title="Marquer comme faite" aria-label="Marquer « ${t.nom} » comme faite">✓</button>
      <button class="ic" title="Dupliquer" aria-label="Dupliquer « ${t.nom} »">⧉</button>`;
    li.querySelector("button").addEventListener("click", () => { t.fait = !t.fait; afficher(liste); });
    li.querySelectorAll("button")[1].addEventListener("click", () => { TACHES.push({ ...t, fait: false }); afficher(TACHES); });
    ul.appendChild(li);
  }
}

function trierTaches() {
  TACHES.sort((a, b) => a.echeance.localeCompare(b.echeance));
  afficher(TACHES);
}

function exporter() {
  const lignes = TACHES.map(t => [t.nom, t.qui, t.echeance, t.fait ? "oui" : "non"].join(";"));
  const blob = new Blob([entete + "\n" + lignes.join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "taches.csv";
  a.click();
}

// Branchements
document.getElementById("trier").addEventListener("click", window.trier || (() => {}));
document.getElementById("exporter").addEventListener("click", exporter);
document.getElementById("masquer").addEventListener("click", () => { masquerFaites = !masquerFaites; afficher(TACHES); });
document.getElementById("ajout").addEventListener("submit", e => {
  e.preventDefault();
  const v = document.getElementById("nouvelle").value.trim();
  if (!v) return;
  TACHES.unshift({ nom: v, qui: "Moi", echeance: new Date().toISOString().slice(0, 10), fait: false });
  document.getElementById("nouvelle").value = "";
  afficher(TACHES);
});

fetch("api/stats.json").then(r => r.json()).then(s => {
  document.getElementById("stats").textContent =
    `${s.ouvertes} ouvertes · ${s.terminees} terminées · ${s.en_retard} en retard`;
});

afficher(TACHES);
