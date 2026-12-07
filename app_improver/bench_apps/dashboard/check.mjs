import { readFileSync } from 'node:fs'
const app = readFileSync('src/App.jsx', 'utf8')
const errors = []
if (!/Commandes/.test(app)) errors.push("l'onglet Commandes a disparu")
if (!/Réglages/.test(app)) errors.push("l'onglet Réglages a disparu")
if (!/Chercher un client/.test(app)) errors.push('la recherche a disparu')
if (!/total/.test(app)) errors.push('le total a disparu')
console.log(errors.join('\n') || 'OK'); process.exit(errors.length ? 1 : 0)
