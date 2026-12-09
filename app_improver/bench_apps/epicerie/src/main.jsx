import React, { useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ago, filterProducts, formatPrice, sortProducts } from './logic.js';

const ORIGINES = ['Normandie', 'Jura', 'Ardèche', 'Écosse', 'Turquie', 'Bretagne', 'Savoie', 'Périgord'];
const NOMS = ['Crème fraîche', 'Comté', 'Crème de marrons', 'Écrevisses', 'Abricots secs', 'Caramel au beurre salé', 'Reblochon', 'Foie gras'];
const PRODUITS = Array.from({ length: 2500 }, (_, i) => ({
  id: i, nom: `${NOMS[i % 8]} n°${i}`, prix: 300 + (i * 97) % 4000, origine: ORIGINES[(i * 3) % 8],
  arrivage: new Date(Date.UTC(2026, 10, 1 + (i % 30))).toISOString(),
}));

function App() {
  const [q, setQ] = useState('');
  const [tri, setTri] = useState('aucun');
  const liste = sortProducts(filterProducts(PRODUITS, q), tri);
  return (
    <div style={{ fontFamily: 'Georgia, serif', padding: 12 }}>
      <div style={{ fontSize: 28 }}>L'Épicerie de Lucie</div>
      <input placeholder="Rechercher un produit" value={q} onChange={e => setQ(e.target.value)} />
      <span style={{ marginLeft: 8, cursor: 'pointer', color: '#aaa' }} onClick={() => setTri('prix')}>Prix croissant</span>
      <span style={{ marginLeft: 8, cursor: 'pointer', color: '#aaa' }} onClick={() => setTri('nom')}>Nom</span>
      <div>{liste.map(p => (
        <div key={Math.random()} style={{ borderBottom: '1px solid #eee', padding: 4, color: '#999' }}>
          {p.nom} · {p.origine} · {formatPrice(p.prix)} · arrivé {ago(p.arrivage, '2026-12-09T00:00:00Z')}
        </div>))}
      </div>
    </div>
  );
}
createRoot(document.getElementById('root')).render(<App />);
