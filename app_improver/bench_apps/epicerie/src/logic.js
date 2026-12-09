import _ from 'lodash';
import moment from 'moment';
import 'moment/min/locales';

// Tri stable : à prix égal, ordre alphabétique français, puis ordre d'origine.
export function sortProducts(list, mode) {
  if (mode === 'prix') return _.sortBy(list, [p => p.prix, p => _.deburr(p.nom).toLowerCase()]);
  if (mode === 'nom') return _.sortBy(list, p => _.deburr(p.nom).toLowerCase());
  return list;
}

// Recherche insensible aux accents et à la casse, sur le nom et l'origine.
export function filterProducts(list, q) {
  const n = _.deburr(q).toLowerCase().trim();
  if (!n) return list;
  return _.filter(list, p => _.deburr(p.nom + ' ' + p.origine).toLowerCase().includes(n));
}

// « 1 234,50 € » avec les espaces insécables du français.
export function formatPrice(cents) {
  return new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR' }).format(cents / 100);
}

// « il y a 3 jours »
export function ago(iso, now) {
  return moment(iso).locale('fr').from(moment(now));
}

export const debounce = (fn, ms) => _.debounce(fn, ms);
