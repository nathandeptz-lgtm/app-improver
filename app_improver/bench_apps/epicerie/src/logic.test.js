import { describe, expect, it, vi } from 'vitest';
import { ago, debounce, filterProducts, formatPrice, sortProducts } from './logic.js';

const P = [
  { nom: 'Écrevisses', prix: 1290, origine: 'Écosse' },
  { nom: 'abricots secs', prix: 650, origine: 'Turquie' },
  { nom: 'Crème fraîche', prix: 650, origine: 'Normandie' },
  { nom: 'Comté 24 mois', prix: 2490, origine: 'Jura' },
  { nom: 'crème de marrons', prix: 650, origine: 'Ardèche' },
];

describe('sortProducts', () => {
  it('trie par prix puis par nom sans tenir compte des accents ni de la casse', () => {
    expect(sortProducts(P, 'prix').map(p => p.nom)).toEqual(
      ['abricots secs', 'crème de marrons', 'Crème fraîche', 'Écrevisses', 'Comté 24 mois']);
  });
  it('trie par nom à la française', () => {
    expect(sortProducts(P, 'nom').map(p => p.nom)).toEqual(
      ['abricots secs', 'Comté 24 mois', 'crème de marrons', 'Crème fraîche', 'Écrevisses']);
  });
  it('ne modifie pas la liste d\'origine', () => {
    const copie = [...P]; sortProducts(P, 'prix'); expect(P).toEqual(copie);
  });
});

describe('filterProducts', () => {
  it('ignore accents et casse', () => {
    expect(filterProducts(P, 'CREME').map(p => p.nom)).toEqual(['Crème fraîche', 'crème de marrons']);
    expect(filterProducts(P, 'ecosse').map(p => p.nom)).toEqual(['Écrevisses']);
  });
  it('renvoie tout pour une recherche vide', () => { expect(filterProducts(P, '  ')).toHaveLength(5); });
});

describe('formatPrice', () => {
  it('utilise le format français avec espaces insécables', () => {
    expect(formatPrice(123450)).toBe('1 234,50 €');
    expect(formatPrice(650)).toBe('6,50 €');
  });
});

describe('ago', () => {
  it('dit « il y a 3 jours » en français', () => {
    expect(ago('2026-12-01T10:00:00Z', '2026-12-04T10:00:00Z')).toBe('il y a 3 jours');
    expect(ago('2026-11-01T10:00:00Z', '2026-12-04T10:00:00Z')).toBe('il y a un mois');
  });
});

describe('debounce', () => {
  it('n\'appelle qu\'une fois, 300 ms après la dernière frappe, avec le dernier argument', () => {
    vi.useFakeTimers();
    const f = vi.fn(); const d = debounce(f, 300);
    d('c'); vi.advanceTimersByTime(200); d('cr'); vi.advanceTimersByTime(299);
    expect(f).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(f).toHaveBeenCalledTimes(1); expect(f).toHaveBeenCalledWith('cr');
    vi.useRealTimers();
  });
});
