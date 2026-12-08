// Génère le catalogue (3 000 produits, avec de longues descriptions) dans public/products.json.
import { writeFileSync, existsSync, mkdirSync } from 'node:fs';
mkdirSync('public', { recursive: true });
if (!existsSync('public/products.json')) {
  const kinds = ['Lampe', 'Chaise', 'Table', 'Tapis', 'Vase', 'Miroir', 'Étagère', 'Coussin'];
  const mats = ['chêne', 'noyer', 'laiton', 'lin', 'céramique', 'rotin', 'acier', 'verre soufflé'];
  const items = Array.from({ length: 3000 }, (_, i) => {
    const k = kinds[i % kinds.length], m = mats[(i * 7) % mats.length];
    return { ref: 'ref-' + String(i).padStart(5, '0'), name: `${k} en ${m} n°${i}`, price: 19 + (i * 37) % 480,
      description: `${k} fabriquée à la main en ${m}. `.repeat(6) + 'Livraison en 48 heures, retour gratuit sous 30 jours.' };
  });
  writeFileSync('public/products.json', JSON.stringify(items));
}
console.log('catalogue prêt');
