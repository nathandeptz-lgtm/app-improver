// Génère 600 recettes (public/recettes.json) et leurs photos SVG lourdes.
import { writeFileSync, existsSync, mkdirSync } from 'node:fs';
mkdirSync('public/photos', { recursive: true });
const plats = ['Tarte aux pommes', 'Gratin dauphinois', 'Soupe à l\'oignon', 'Quiche lorraine', 'Ratatouille', 'Clafoutis', 'Blanquette', 'Crêpes'];
const slug = s => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/-$/, '');
const list = Array.from({ length: 600 }, (_, i) => {
  const nom = i < plats.length ? plats[i] : `${plats[i % plats.length]} façon ${i}`;
  return { slug: slug(nom), nom, minutes: 15 + (i * 7) % 90, date: new Date(2025, i % 12, 1 + i % 27).toISOString(),
    etapes: Array.from({ length: 6 }, (_, k) => `Étape ${k + 1} : préparez soigneusement les ingrédients et suivez le temps indiqué.`) };
});
if (!existsSync('public/recettes.json')) writeFileSync('public/recettes.json', JSON.stringify(list));
for (const r of list.slice(0, 8)) {
  const dots = Array.from({ length: 4000 }, (_, k) => `<circle cx="${(k * 37) % 1600}" cy="${(k * 53) % 1000}" r="${3 + k % 9}" fill="#${((k * 2654435761) >>> 8 & 0xffffff).toString(16).padStart(6, '0')}"/>`).join('');
  writeFileSync(`public/photos/${r.slug}.svg`, `<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1000">${dots}</svg>`);
}
console.log('recettes prêtes');
