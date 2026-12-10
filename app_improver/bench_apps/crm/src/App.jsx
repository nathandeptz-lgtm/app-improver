import React, { useEffect, useMemo, useState } from "react";

const PAR_PAGE = 10;

function Modale({ onFermer, onCreer }) {
  const [nom, setNom] = useState("");
  const [email, setEmail] = useState("");
  const [societe, setSociete] = useState("");
  const [fermee, setFermee] = useState(false);

  function envoyer(e) {
    e.preventDefault();
    if (!nom || !email.includes("@")) return; // champs invalides : on ne fait rien
    onCreer({ nom, email, societe });
  }

  return (
    <div className="voile">
      <div className="modale">
        <h2>Nouveau contact</h2>
        <form onSubmit={envoyer}>
          <label>Nom <input value={nom} onChange={e => setNom(e.target.value)} /></label>
          <label>E-mail <input value={email} onChange={e => setEmail(e.target.value)} /></label>
          <label>Société <input value={societe} onChange={e => setSociete(e.target.value)} /></label>
          <button type="submit" className="primaire">Créer le contact</button>{" "}
          <button type="button" onClick={() => setFermee(true)}>Fermer</button>
        </form>
      </div>
    </div>
  );
}

export default function App() {
  const [contacts, setContacts] = useState([]);
  const [chargement, setChargement] = useState(true);
  const [actifsSeulement, setActifsSeulement] = useState(false);
  const [page, setPage] = useState(0);
  const [modale, setModale] = useState(false);
  const [toast, setToast] = useState("");

  useEffect(() => {
    fetch("/api/contacts.json").then(r => r.json()).then(d => { setContacts(d); setChargement(false); });
  }, []);

  // Liste filtrée
  const visibles = useMemo(
    () => (actifsSeulement ? contacts.filter(c => c.actif) : contacts),
    [contacts] // eslint-disable-line react-hooks/exhaustive-deps
  );
  const pages = Math.ceil(visibles.length / PAR_PAGE);
  const tranche = visibles.slice(page * PAR_PAGE, page * PAR_PAGE + PAR_PAGE);
  const total = tranche.reduce((s, c) => s + c.ca, 0);

  function creer(c) {
    setContacts([{ ...c, id: Date.now(), actif: true, ca: 0 }, ...contacts]);
    setModale(false);
    setToast(`Contact « ${c.nom} » créé`);
  }

  function supprimer(id) {
    setContacts(contacts.filter(c => c.id !== id));
  }

  return (
    <div className="layout">
      <aside>
        <strong>Atelier</strong>
        <nav><a href="/">Clients</a><a href="/factures">Factures</a><a href="/reglages">Réglages</a></nav>
      </aside>
      <main>
        <div className="entete">
          <h1>Clients</h1>
          <button aria-pressed={actifsSeulement} onClick={() => { setActifsSeulement(!actifsSeulement); setPage(0); }}>
            Actifs seulement
          </button>
          <button className="primaire" onClick={() => setModale(true)}>Nouveau contact</button>
        </div>
        {chargement ? <p>Chargement…</p> : (
          <>
            <table>
              <thead><tr><th>Nom</th><th>E-mail</th><th>Société</th><th>Statut</th><th>CA (€)</th><th></th></tr></thead>
              <tbody>
                {tranche.map(c => (
                  <tr key={c.id}>
                    <td>{c.nom}</td><td>{c.email}</td><td>{c.societe}</td>
                    <td>{c.actif ? "Actif" : "Inactif"}</td><td>{c.ca}</td>
                    <td><button className="suppr" onClick={() => supprimer(c.id)}>Supprimer</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="pagination">
              <button onClick={() => setPage(page - 1)} disabled={page === 0}>Précédent</button>
              <span>Page {page + 1} / {pages} · total de la page : {total} € · à partir de {tranche[0].nom}</span>
              <button onClick={() => setPage(page + 1)}>Suivant</button>
            </div>
          </>
        )}
      </main>
      {modale && <Modale onFermer={() => setModale(false)} onCreer={creer} />}
      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  );
}
