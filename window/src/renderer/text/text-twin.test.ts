/**
 * What the type of a twin accepts and refuses.
 *
 * tsc checks this file (the check window-types): a line that expects an error fails there once
 * the type accepts it.
 */

import { describe, expect, it } from 'vitest';

import type { TwinOf } from './text-twin.ts';

// As a Spanish text file writes them.
const SPANISH = {
  title: 'Inicio',
  units: (done: number, total: number) => `${done.toString()} de ${total.toString()}`,
  card: (name: string) => ({ title: name, lines: ['Una', 'Dos'] }) as const,
} as const;

type Twin = TwinOf<typeof SPANISH>;

describe('TwinOf', () => {
  it('accepts other words in the same shape, and gives each parameter its type', () => {
    const twin: Twin = {
      title: 'Home',
      units: (done, total) => `${done.toFixed()} of ${total.toFixed()}`,
      card: (name) => ({ title: name.trim(), lines: ['One', 'Two'] }),
    };

    expect(twin.units(3, 12)).toBe('3 of 12');
  });

  it('accepts the Spanish texts themselves, which only the check window-texts refuses', () => {
    const twin: Twin = { ...SPANISH, title: 'Home' };

    expect(twin.units(3, 12)).toBe('3 de 12');
  });

  it('refuses another key, another parameter and another result', () => {
    // @ts-expect-error -- the twin must give a text where the Spanish file gives one.
    const title: Twin['title'] = 3;
    // @ts-expect-error -- the components hand this function numbers, never a text.
    const units: Twin['units'] = (done: string) => done;
    // @ts-expect-error -- the component would read a card without its lines.
    const card: Twin['card'] = (name) => ({ title: name });

    expect([title, units, card]).toHaveLength(3);
  });
});
