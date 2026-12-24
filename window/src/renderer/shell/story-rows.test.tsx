import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { screenId } from './navigation.ts';
import { ROUTES, ScreenGroup, type ScreenRoute } from './routes.tsx';
import { storyRows } from './story-rows.ts';

function row(id: string, group: ScreenGroup = ScreenGroup.Coordinate): ScreenRoute {
  return { id: screenId(id), group, label: id, icon: null, Screen: () => null };
}

describe('storyRows', () => {
  it('keeps the rows of every other screen when a new row enters the table', () => {
    const taken = new Set<string>(ROUTES.map(({ id }) => id));
    fc.assert(
      fc.property(
        fc.stringMatching(/^[a-z]{1,12}$/u).filter((id) => !taken.has(id)),
        fc.constantFrom(...Object.values(ScreenGroup)),
        fc.nat({ max: ROUTES.length }),
        fc.constantFrom(...ROUTES.map(({ id }) => id)),
        (id, group, place, own) => {
          const added = row(id, group);

          const table = ROUTES.toSpliced(place, 0, added);

          expect(storyRows(own, table)).toEqual(storyRows(own));
          expect(storyRows(added.id, table)).toContain(added);
        },
      ),
    );
  });

  it('gives the own row, the pictured entries and the unlisted rows, in the table’s order', () => {
    const rows = [
      row('anotar'),
      row('ensayo'),
      row('prueba'),
      row('camaras'),
      { ...row('avisos'), listed: false },
    ];

    const picked = storyRows(screenId('prueba'), rows);

    expect(picked.map(({ id }) => id)).toEqual(['anotar', 'prueba', 'camaras', 'avisos']);
  });

  it('refuses an entry without a row and names it', () => {
    expect(() => storyRows(screenId('prueba'), [row('anotar')])).toThrow('«prueba»');
  });
});
