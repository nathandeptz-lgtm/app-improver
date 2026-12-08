import './style.css';

const app = document.getElementById('app');
let cart = 0;
let products = [];

function render(filter = '') {
  const q = filter.toLowerCase();
  // Reconstruit TOUTE la page à chaque appel, y compris les 3 000 fiches.
  app.innerHTML = `
    <div class="top"><div class="logo">Maison Claire</div><div class="cart">Panier : ${cart}</div></div>
    <div class="h">Le catalogue Maison Claire</div>
    <input id="q" placeholder="Rechercher un produit" value="${filter}">
    <div class="grid">${products
      .filter(p => JSON.stringify(p).toLowerCase().includes(q))
      .map(p => `<div class="card"><div class="name">${p.name}</div><div class="desc">${p.description}</div>
        <div class="price">${p.price} €</div><div class="add" data-ref="${p.ref}">Ajouter au panier</div></div>`)
      .join('')}</div>`;
  const input = document.getElementById('q');
  input.focus();
  input.setSelectionRange(filter.length, filter.length);
  input.addEventListener('input', e => render(e.target.value));
  document.querySelectorAll('.add').forEach(b => b.addEventListener('click', () => { cart++; render(input.value); }));
}

document.title = 'Catalogue';
fetch('/products.json').then(r => r.json()).then(data => { products = data; render(); });
