// Les fonctions du catalogue doivent survivre aux optimisations.
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
const files = [];
(function walk(d) {
  for (const f of readdirSync(d)) {
    if (['node_modules', 'dist', '.git', '.app-improver'].includes(f)) continue;
    const p = join(d, f);
    statSync(p).isDirectory() ? walk(p) : files.push(p);
  }
})('.');
const all = files.filter(f => /\.(js|mjs|jsx|ts|html|json|css)$/.test(f)).map(f => readFileSync(f, 'utf8')).join('\n');
const errors = [];
for (const t of ['Rechercher un produit', 'Ajouter au panier', 'Panier', 'Maison Claire', 'ref-02999', 'Livraison en 48 heures'])
  if (!all.includes(t)) errors.push('disparu : ' + t);
console.log(errors.join('\n') || 'OK');
process.exit(errors.length ? 1 : 0);
