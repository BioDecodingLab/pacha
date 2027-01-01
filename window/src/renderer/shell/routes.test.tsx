import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { NAVIGATION_RULES } from './navigation-rules.ts';
import { screenId } from './navigation.ts';
import { ROUTES, RouteTable, type ScreenRoute, ScreenGroup, trailOf } from './routes.tsx';

function route(id: string, group: ScreenGroup, label = id): ScreenRoute {
  return { id: screenId(id), group, label, icon: null, Screen: () => null };
}

describe('RouteTable', () => {
  it('shows only the groups that hold a screen, in the Figma’s order of groups', () => {
    const table = new RouteTable([
      route('ajustes', ScreenGroup.Organisation, 'Ajustes'),
      route('lotes', ScreenGroup.Coordinate, 'Lotes'),
      route('inicio', ScreenGroup.MyWork, 'Inicio'),
      route('personas', ScreenGroup.Coordinate, 'Personas'),
    ]);

    expect(
      table.navigation.map((group) => [group.label, group.entries.map((entry) => entry.label)]),
    ).toEqual([
      ['Mi trabajo', ['Inicio']],
      ['Coordinar', ['Lotes', 'Personas']],
      ['Organización', ['Ajustes']],
    ]);
  });

  it('opens the sidebar’s first screen first, whatever the order of the rows', () => {
    const table = new RouteTable([
      route('lotes', ScreenGroup.Coordinate),
      route('inicio', ScreenGroup.MyWork),
    ]);

    expect(table.first?.id).toBe('inicio');
  });

  it('finds a screen by its identifier and finds none for an unknown one', () => {
    const table = new RouteTable([route('lotes', ScreenGroup.Coordinate)]);

    expect(table.find(screenId('lotes'))?.label).toBe('lotes');
    expect(table.find(screenId('camaras'))).toBeUndefined();
    expect(table.find(undefined)).toBeUndefined();
  });

  it('holds no entry and no first screen while no screen exists', () => {
    const table = new RouteTable([]);

    expect(table.navigation).toEqual([]);
    expect(table.first).toBeUndefined();
  });

  it('refuses two rows with the same identifier, since one address opens one screen', () => {
    expect(
      () =>
        new RouteTable([
          route('lotes', ScreenGroup.Coordinate),
          route('lotes', ScreenGroup.Analyse),
        ]),
    ).toThrow('Two routes share the identifier «lotes»');
  });

  it('keeps every screen once in the sidebar, for any rows with distinct identifiers', () => {
    const groups = Object.values(ScreenGroup);
    fc.assert(
      fc.property(
        fc.uniqueArray(fc.stringMatching(/^[a-z]{1,8}$/u)),
        fc.array(fc.integer({ min: 0, max: groups.length - 1 })),
        (ids, picks) => {
          const rows = ids.map((id, index) =>
            route(id, groups[(picks[index] ?? 0) % groups.length] ?? ScreenGroup.MyWork),
          );

          const shown = new RouteTable(rows).navigation.flatMap((group) =>
            group.entries.map((entry) => entry.id),
          );

          expect(shown.toSorted()).toEqual(ids.toSorted());
        },
      ),
    );
  });
});

// The labels of frame 73:450, written out here: the route table and NAVIGATION_RULES read them
// from the same constants, so only a literal notices a wrong word in a text file.
const FRAME_LABELS = [
  'Inicio',
  'Anotar',
  'Revisar',
  'Conversaciones',
  'Lotes',
  'Personas',
  'Campañas y despliegues',
  'Cámaras',
  'Tarjetas y medios',
  'Análisis',
  'Conjuntos de datos',
  'Exportar',
  'Modelos',
  'Entrenar y evaluar',
  'Inferencia',
  'Ajustes',
];

describe('ROUTES', () => {
  it('gives each row that frame 73:450 names its identifier, label and group, in its order', () => {
    // Two rows of one group that stand outside the fixed list of storyRows, such as «Entrenar y
    // evaluar» and «Inferencia», share no picture, so only this test holds their order (D-1119).
    // A row that the frame does not name, such as «Regla de consenso», is left out, and so is a
    // row that the sidebar never shows, such as `#/seguir`, which shares the label «Anotar».
    const named = ROUTES.filter(
      (live) =>
        live.listed !== false &&
        NAVIGATION_RULES.some((rule) => rule.id === live.id || rule.label === live.label),
    );

    const rules = NAVIGATION_RULES.filter((rule) => named.some(({ id }) => id === rule.id));

    expect(named.map(({ id, group, label }) => ({ id, group, label }))).toEqual(rules);
    expect(NAVIGATION_RULES.map((rule) => rule.label)).toEqual(FRAME_LABELS);
  });
});

describe('trailOf', () => {
  it('shows a screen of the person’s own work alone, as «Inicio»', () => {
    expect(trailOf(route('inicio', ScreenGroup.MyWork, 'Inicio'))).toEqual([{ label: 'Inicio' }]);
  });

  it('shows the group before any other screen, as «Coordinar › Lotes»', () => {
    expect(trailOf(route('lotes', ScreenGroup.Coordinate, 'Lotes'))).toEqual([
      { label: 'Coordinar' },
      { label: 'Lotes' },
    ]);
  });

  it('names the screen by its own crumb when the route sets one, as «Modelos › Registro»', () => {
    const models = { ...route('modelos', ScreenGroup.Models, 'Modelos'), crumb: 'Registro' };

    expect(trailOf(models)).toEqual([{ label: 'Modelos' }, { label: 'Registro' }]);
  });

  it('puts a route’s section between its group and its name, as under «Ajustes»', () => {
    const rule = { ...route('regla', ScreenGroup.Organisation, 'Regla'), section: 'Ajustes' };

    expect(trailOf(rule)).toEqual([
      { label: 'Organización' },
      { label: 'Ajustes' },
      { label: 'Regla' },
    ]);
  });

  it('gives the models screen its entry in the group «Modelos» and its crumb (frame 60:4739)', () => {
    const models = new RouteTable(ROUTES).find(screenId('modelos'));

    expect(models?.group).toBe(ScreenGroup.Models);
    expect(models?.label).toBe('Modelos');
    expect(models === undefined ? [] : trailOf(models)).toEqual([
      { label: 'Modelos' },
      { label: 'Registro' },
    ]);
  });

  it('keeps an unlisted screen out of the sidebar and off the start, yet finds it by address', () => {
    const notices = { ...route('avisos', ScreenGroup.MyWork, 'Avisos'), listed: false };
    const table = new RouteTable([notices, route('inicio', ScreenGroup.MyWork, 'Inicio')]);

    expect(table.navigation.flatMap((group) => group.entries.map((entry) => entry.label))).toEqual([
      'Inicio',
    ]);
    expect(table.first?.id).toBe('inicio');
    expect(table.find(screenId('avisos'))?.label).toBe('Avisos');
  });

  it('gives the notices of the bell a row of their own, out of the sidebar', () => {
    expect(new RouteTable(ROUTES).find(screenId('avisos'))?.listed).toBe(false);
  });
});
