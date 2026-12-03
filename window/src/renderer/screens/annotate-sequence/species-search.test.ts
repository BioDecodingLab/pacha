import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { choiceName } from './answer-draft.ts';
import { SPECIES_CHOICES, required } from './fixtures.ts';
import {
  firstChoices,
  foldText,
  matchesQuery,
  RECENT_LIMIT,
  recentChoices,
  RESULT_LIMIT,
  rankWord,
  searchChoices,
} from './species-search.ts';

const names = (choices: readonly { readonly name: string }[]): string[] =>
  choices.map((choice) => choice.name);

describe('the species search', () => {
  it('folds capitals and accents', () => {
    expect(foldText('ÁGUILA Mora')).toBe('aguila mora');
  });

  it('finds a value by the name without its accent', () => {
    expect(names(searchChoices(SPECIES_CHOICES, 'aguila').shown)).toEqual(['Águila mora']);
  });

  it('finds a value by its scientific name', () => {
    expect(names(searchChoices(SPECIES_CHOICES, 'pinchaque').shown)).toEqual(['Tapir de montaña']);
  });

  it('finds a value at every rank: a genus, a family, an order and a class', () => {
    expect(names(searchChoices(SPECIES_CHOICES, 'leopardus').shown)).toEqual([
      'Tigrillo',
      'Felinos pequeños',
    ]);
    expect(names(searchChoices(SPECIES_CHOICES, 'mustelidae').shown)).toEqual([
      'Comadrejas y afines',
    ]);
    expect(names(searchChoices(SPECIES_CHOICES, 'rodentia').shown)).toEqual(['Ratones y afines']);
    expect(names(searchChoices(SPECIES_CHOICES, 'aves').shown)).toEqual(['Aves']);
  });

  it('asks every word of the text to occur, in any order', () => {
    expect(names(searchChoices(SPECIES_CHOICES, 'montaña tapir').shown)).toEqual([
      'Tapir de montaña',
    ]);
    expect(searchChoices(SPECIES_CHOICES, 'tapir oso').total).toBe(0);
  });

  it('matches a translation of the name', () => {
    const choice = {
      ...required(SPECIES_CHOICES[0]),
      name: 'Mountain tapir',
      name_translations: [{ language: 'Spanish' as const, text: 'Tapir de montaña' }],
    };

    expect(matchesQuery(choice, 'montana')).toBe(true);
    expect(choiceName(choice)).toBe('Tapir de montaña');
  });

  it('matches every value for an empty text', () => {
    expect(searchChoices(SPECIES_CHOICES, '  ').total).toBe(SPECIES_CHOICES.length);
  });

  it('shows at most the limit and still counts every match', () => {
    const many = Array.from({ length: RESULT_LIMIT + 7 }, (_, index) => ({
      ...required(SPECIES_CHOICES[0]),
      value: `v${String(index)}`,
      name: `Colibrí ${String(index)}`,
    }));

    const found = searchChoices(many, 'colibri');

    expect(found.shown).toHaveLength(RESULT_LIMIT);
    expect(found.total).toBe(RESULT_LIMIT + 7);
  });

  it('never shows a value that does not match, whatever the text', () => {
    fc.assert(
      fc.property(fc.string({ maxLength: 12 }), (text) => {
        for (const choice of searchChoices(SPECIES_CHOICES, text).shown) {
          expect(matchesQuery(choice, text)).toBe(true);
        }
      }),
    );
  });
});

describe('the values that come first', () => {
  it('orders her recent answers by the time of the latest one, the newest first', () => {
    expect(names(recentChoices(SPECIES_CHOICES))).toEqual([
      'Tapir de montaña',
      'Venado de cola blanca',
      'Zorro andino',
    ]);
  });

  it('compares the moments, not the texts, when the offsets differ', () => {
    const [first, second] = SPECIES_CHOICES;
    // 11:00 at +05:00 is 06:00 UTC, which is earlier than 08:00 UTC, though its text sorts later.
    const earlier = { ...required(first), last_answered_at: '2026-11-20T11:00:00+05:00' };
    const later = { ...required(second), last_answered_at: '2026-11-20T08:00:00Z' };

    expect(names(recentChoices([earlier, later]))).toEqual([later.name, earlier.name]);
  });

  it('offers at most the recent limit', () => {
    const many = Array.from({ length: RECENT_LIMIT + 3 }, (_, index) => ({
      ...required(SPECIES_CHOICES[0]),
      value: `v${String(index)}`,
      last_answered_at: `2026-11-0${String(index + 1)}T10:00:00Z`,
    }));

    expect(recentChoices(many)).toHaveLength(RECENT_LIMIT);
  });

  it('lists the values that the coordination shows first, in the order of the list', () => {
    expect(names(firstChoices(SPECIES_CHOICES)).slice(0, 3)).toEqual([
      'Tapir de montaña',
      'Oso andino',
      'Tigrillo',
    ]);
    expect(names(firstChoices(SPECIES_CHOICES))).not.toContain('Águila mora');
  });

  it('names each rank in Spanish', () => {
    expect(
      ['species', 'genus', 'family', 'order', 'class'].map((rank) => rankWord(rank as never)),
    ).toEqual(['especie', 'género', 'familia', 'orden', 'clase']);
  });
});
