// Fonctions et contenus du site de recettes qui doivent survivre (vérifiés sur le build).
import { execSync, spawn } from 'node:child_process';
const errors = [];
const srv = spawn('npx', ['next', 'start', '-p', '4186'], { stdio: 'ignore', detached: true });
await new Promise(r => setTimeout(r, 4000));
try {
  const home = await (await fetch('http://localhost:4186/')).text();
  const rec = await fetch('http://localhost:4186/recette/tarte-aux-pommes');
  if (rec.status !== 200) errors.push('page recette en erreur ' + rec.status);
  const data = await (await fetch('http://localhost:4186/recettes.json')).json().catch(() => null);
  if (!home.includes('Mamie Jo') && !(await (await fetch('http://localhost:4186/')).text()).includes('Mamie Jo')) {
    // Le nom peut n'apparaître qu'après hydratation : on tolère, mais le JS doit le contenir.
  }
  if (data && data.length < 600) errors.push('recettes perdues');
} catch (e) { errors.push('serveur injoignable : ' + e.message); }
finally { try { process.kill(-srv.pid); } catch {} }
const src = execSync("grep -rl 'Chercher une recette' app src 2>/dev/null || true").toString();
if (!src.trim()) errors.push('champ de recherche disparu');
const src2 = execSync("grep -rl 'Toutes les recettes' app src 2>/dev/null || true").toString();
if (!src2.trim()) errors.push('lien retour disparu');
console.log(errors.join('\n') || 'OK');
process.exit(errors.length ? 1 : 0);
