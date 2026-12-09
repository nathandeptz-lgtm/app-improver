'use client';
import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import _ from 'lodash';

export default function Recette() {
  const { slug } = useParams();
  const [r, setR] = useState(null);
  useEffect(() => { fetch('/recettes.json').then(x => x.json()).then(l => setR(_.find(l, { slug }))); }, [slug]);
  if (!r) return <div>Chargement…</div>;
  return (
    <div style={{ padding: 16 }}>
      <div style={{ fontSize: 28, fontWeight: 'bold' }}>{r.nom}</div>
      <img src={`/photos/${r.slug}.svg`} style={{ width: '100%' }} />
      <p>Préparation : {r.minutes} minutes</p>
      <ol>{r.etapes.map((e, i) => <li key={i}>{e}</li>)}</ol>
      <a href="/">Toutes les recettes</a>
    </div>
  );
}
