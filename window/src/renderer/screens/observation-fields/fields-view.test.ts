import { describe, expect, it } from 'vitest';

import {
  missingColumn,
  nameIn,
  numberIn,
  originalLanguage,
  rangeIn,
  rankOf,
  repeatedName,
  tableOf,
  valueDraft,
} from './fields-view.ts';

const cells = (text: string, plainList = false): unknown =>
  tableOf(text, plainList)?.rows.map((row) => row.cells);

describe('the table of a file of values (V2, E7)', () => {
  it.each([
    ['a semicolon', 'nombre;nombre científico\nPuma;Puma concolor'],
    ['a comma', 'nombre,nombre científico\nPuma,Puma concolor'],
    ['a tab', 'nombre\tnombre científico\r\nPuma\tPuma concolor\r\n'],
    ['a byte order mark', '\uFEFFnombre;nombre científico\nPuma;Puma concolor'],
  ])('splits the columns at %s', (_, text) => {
    expect(tableOf(text, false)).toEqual({
      column_names: ['nombre', 'nombre científico'],
      rows: [{ cells: ['Puma', 'Puma concolor'] }],
    });
  });

  it('keeps a quoted delimiter, line break and quote in their cell', () => {
    expect(cells('nombre;definición\n"Puma; el mayor";"Dice\n""miau"""')).toEqual([
      ['Puma; el mayor', 'Dice\n"miau"'],
    ]);
  });

  it('takes a plain list under the heading «nombre», for a list field alone', () => {
    expect(tableOf('Corre\nSalta', true)).toEqual({
      column_names: ['nombre'],
      rows: [{ cells: ['Corre'] }, { cells: ['Salta'] }],
    });
    expect(cells('Corre\nSalta')).toEqual([['Salta']]);
  });

  it('keeps a comma inside a value of a plain list, and reads a headed table as a table', () => {
    expect(cells('Lame, rasca\nSalta', true)).toEqual([['Lame, rasca'], ['Salta']]);
    expect(cells('nombre,definición\nCorre,Avanza', true)).toEqual([['Corre', 'Avanza']]);
    expect(tableOf('uno;dos\ntres;cuatro', true)?.column_names).toEqual(['uno', 'dos']);
  });

  it.each([
    ['an empty text', '  \n'],
    ['a heading alone', 'nombre;nombre científico'],
    ['a quote that stays open', 'nombre\n"Puma'],
    ['a file in another encoding', 'nombre\nOso de an�ejos'],
    ['a spreadsheet file', 'PK\u0000\u0003'],
  ])('reads no table from %s', (_, text) => {
    expect(tableOf(text, false)).toBeNull();
  });
});

describe('the numbers of a number field', () => {
  it('reads a decimal comma and the unit beside the number', () => {
    expect(numberIn('2,5 cm')).toBe(2.5);
    expect(numberIn('entre 2 y 3')).toBeNull();
  });

  it('reads a range only when its lowest comes first', () => {
    expect(rangeIn('de 0 a 120')).toEqual({ lowest: 0, highest: 120 });
    expect(rangeIn('de 120 a 0')).toBeNull();
    expect(rangeIn('hasta 120')).toBeNull();
  });

  it('reads the hyphen between two numbers as a separator, and a leading one as a minus', () => {
    expect(rangeIn('0-120')).toEqual({ lowest: 0, highest: 120 });
    expect(rangeIn('de -10 a 40')).toEqual({ lowest: -10, highest: 40 });
  });
});

describe('the rank that a scientific name shows', () => {
  it.each([
    ['Tapirus pinchaque', 'species'],
    ['Mustelidae', 'family'],
    ['Aves', null],
  ])('reads %s', (name, rank) => {
    expect(rankOf(name)).toBe(rank);
  });
});

describe('the language of a name (D-807)', () => {
  const spanish = [{ language: 'Spanish' as const, text: 'Hace' }];

  it('reads a name with a Spanish translation as first written in English', () => {
    expect(originalLanguage(spanish)).toBe('English');
    expect(nameIn('Doing', spanish, 'English')).toBe('Doing');
    expect(nameIn('Doing', spanish, 'Spanish')).toBe('Hace');
  });

  it('reads a name with no translation as written in the page’s language', () => {
    expect(originalLanguage([])).toBe('Spanish');
    expect(nameIn('Hace', [], 'English')).toBe('');
  });

  it('gives a new value only the texts that she typed', () => {
    const draft = valueDraft({ name: ' Bebe ', otherName: ' ', otherDefinition: 'Takes water' });

    expect(draft).toMatchObject({
      name: 'Bebe',
      name_translations: [],
      definitions: [{ language: 'English', text: 'Takes water' }],
    });
  });
});

describe('the column that a refused table lacks (E7)', () => {
  it.each([
    [['definición'], false, 'name'],
    [['nombre', 'definición'], true, 'scientific name'],
    [['nombre científico'], true, 'name'],
    [['Nombre  Común', 'Nombre  Científico'], true, null],
    [['name'], false, null],
    [['nombre_comun', 'nombre-científico'], true, null],
    [['nombre_comun', 'especie'], true, 'scientific name'],
  ] as const)('of %j for a species list: %s', (columns, species, missing) => {
    expect(missingColumn(columns, species)).toBe(missing);
  });
});

describe('a table headed as a database writes it', () => {
  it('reads «_» in a heading as a space, so that it stays a table', () => {
    expect(tableOf('nombre_comun,definicion\nTrota,Va al trote', true)).toEqual({
      column_names: ['nombre_comun', 'definicion'],
      rows: [{ cells: ['Trota', 'Va al trote'] }],
    });
  });
});

describe('the rules of a typed list and range', () => {
  it('finds a name given twice, whatever its capitals and spaces', () => {
    expect(repeatedName(['Cola larga', 'cola  larga '])).toBe('cola  larga ');
  });

  it('reads no range from two equal bounds', () => {
    expect(rangeIn('de 5 a 5')).toBeNull();
  });
});
