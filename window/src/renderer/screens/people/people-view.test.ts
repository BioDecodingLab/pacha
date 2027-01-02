/**
 * The pure rules of «Personas» that no component test reaches: the figures of the strip, the
 * filters by role and status, the words of a moment and the cells of the role matrix.
 */

import { describe, expect, it } from 'vitest';

import { LAPTOP, MATEO_DETAIL, PEOPLE } from './fixtures.ts';
import {
  agoText,
  awaitsConfirmation,
  cell,
  computerName,
  counts,
  fullNameText,
  hasSameName,
  isEntry,
  lastSynchronised,
  MATRIX,
  narrow,
  percentDone,
  roleChanges,
  shownName,
  specialtyChange,
} from './people-view.ts';
import { PERMISSIONS } from './role-fixtures.ts';
import { TEXTS } from './texts.ts';

const names = (found: readonly { readonly full_name: string }[]): string[] =>
  found.map((one) => one.full_name);

it('counts the active people of each role and leaves the inactive out of them', () => {
  const figures = counts(PEOPLE).map((one) => `${String(one.value)} ${one.label}`);

  expect(figures).toEqual([
    '5 activas',
    '1 inactiva',
    '1 anotador',
    '1 experto',
    '1 especialista',
    '1 practicante de ML',
    '1 coordinador',
  ]);
});

it('narrows by any chosen role and by the chosen status', () => {
  const filter = { query: '', roles: ['annotator', 'expert'] as const, statuses: [] };

  const either = narrow(PEOPLE, filter, null);
  const active = narrow(PEOPLE, { ...filter, statuses: ['Inactive'] }, null);

  expect(names(either)).toEqual(['Irene Vallejo', 'Mateo Ibarra', 'Hugo Salas']);
  expect(names(active)).toEqual(['Hugo Salas']);
});

describe('a moment in words', () => {
  const now = new Date(2026, 10, 12, 12, 0);
  const before = (date: Date): string => agoText(date.toISOString(), now);

  it.each([
    [new Date(2026, 10, 12, 11, 59, 30), 'hace un momento'],
    [new Date(2026, 10, 12, 11, 1), 'hace 59 min'],
    [new Date(2026, 10, 12, 11, 0), 'hace 1 h'],
    [new Date(2026, 10, 11, 23, 0), 'ayer'],
    [new Date(2026, 9, 14, 12, 0), 'hace 29 días'],
    [new Date(2026, 9, 13, 12, 0), '13 oct'],
    [new Date(2025, 9, 13, 12, 0), '13 oct 2025'],
  ])('says %s as «%s»', (moment, words) => {
    expect(before(moment)).toBe(words);
  });
});

it('takes the latest synchronisation of any computer', () => {
  const device = (moment: string) => ({
    computer: moment,
    name: 'x',
    last_synchronised: moment,
    in_use: false,
    revoked: false,
    revoked_at: null,
    revoked_by: null,
  });

  const latest = lastSynchronised([
    device('2026-11-12T10:00:00Z'),
    device('2026-11-12T11:00:00.5Z'),
    device('2026-11-12T09:00:00Z'),
  ]);

  expect(latest).toBe('2026-11-12T11:00:00.5Z');
});

it('gives no percentage for an assignment with no count of sequences', () => {
  const assignment = {
    assignment: 'a',
    batch: 'b',
    code: null,
    holder: null,
    kind: null,
    media_size: null,
    sequence_count: 0,
    sequences_left: 0,
    state: 'Being worked' as const,
  };

  expect(percentDone(assignment)).toBeNull();
});

it.each([
  ['no switch moved', { roles: ['annotator'] as const }, null],
  [
    'a time limit of no whole day',
    { roles: ['annotator', 'specialist'] as const, escalationDays: '1.5' },
    'incomplete',
  ],
  [
    'a time limit of no day',
    { roles: ['annotator', 'specialist'] as const, batchDays: '0' },
    'incomplete',
  ],
  [
    'a new specialist with no end date',
    { roles: ['specialist'] as const, endsOn: '' },
    'incomplete',
  ],
])('reads %s', (_, moved, changes) => {
  const form = { endsOn: '2026-12-31', escalationDays: '5', batchDays: '10', ...moved };

  expect(roleChanges(['annotator'], form)).toBe(changes);
});

describe('the role matrix', () => {
  it('draws every use case of the core once', () => {
    const drawn = MATRIX.flatMap((group) => group.rows.flatMap((row) => row.useCases));
    const allowed = new Set(PERMISSIONS.flatMap((one) => one.use_cases.map((use) => use.use_case)));

    expect(new Set(drawn).size).toBe(drawn.length);
    expect([...allowed].filter((useCase) => !drawn.includes(useCase))).toEqual([]);
  });

  it('joins use cases in a row only when each role holds all of them or none', () => {
    const mixed = MATRIX.flatMap((group) => group.rows).filter((row) =>
      PERMISSIONS.some((one) => {
        const held = row.useCases.filter((useCase) =>
          one.use_cases.some((use) => use.use_case === useCase),
        );
        return held.length > 0 && held.length < row.useCases.length;
      }),
    );

    expect(mixed.map((row) => row.action)).toEqual(['Tomar un lote y anotar']);
  });

  it('calls an action partial when the role may do only a part of its one use case', () => {
    const permissions = {
      role: 'expert' as const,
      folders: [],
      use_cases: [{ use_case: 'UC-05', part: 'review_batch' }],
    };

    expect(cell(permissions, ['UC-05'])).toEqual({
      kind: 'part',
      parts: ['solo lotes de revisión'],
    });
  });

  it('calls an action partial when the role may start only some of its use cases', () => {
    const permissions = {
      role: 'annotator' as const,
      folders: [],
      use_cases: [{ use_case: 'UC-01', part: null }],
    };

    expect(cell(permissions, ['UC-01', 'UC-02'])).toEqual({ kind: 'part', parts: [] });
  });
});

describe('the words that stand in for a name the core does not give', () => {
  it.each([
    ['', null, 'Inactive', 'Persona anonimizada'],
    ['', 'Hugo S.', 'Inactive', 'Hugo S.'],
    ['', null, 'Active', 'Persona sin nombre'],
    ['', undefined, 'Inactive', 'Persona sin nombre'],
    ['Irene Vallejo', 'Irene', 'Inactive', 'Irene Vallejo'],
  ] as const)(
    'names «%s», display name %j, %s, as «%s»',
    (full_name, display_name, status, shown) => {
      expect(shownName({ full_name, display_name, status })).toBe(shown);
    },
  );

  it.each([
    [null, 'Inactive', 'Persona anonimizada'],
    ['Hugo S.', 'Inactive', 'No está en esta computadora'],
    [null, 'Active', 'No está en esta computadora'],
  ] as const)(
    'words a missing full name, display name %j, %s, as «%s»',
    (display_name, status, words) => {
      expect(fullNameText({ full_name: '', display_name, status })).toBe(words);
    },
  );

  const computer = {
    computer: 'aaaaaaaa-0000-4000-8000-000000000001',
    name: '',
    in_use: false,
    last_synchronised: new Date(2026, 10, 12, 7, 5).toISOString(),
    revoked: false,
    revoked_at: null,
    revoked_by: null,
  };

  it('words a computer by the minute of its last synchronisation', () => {
    const words = computerName(computer, new Date(2026, 10, 12, 17, 0));

    expect(words).toBe('Computadora sincronizada el 12 nov a las 7:05');
  });

  it('words the computer in use as this one', () => {
    expect(computerName({ ...computer, in_use: true }, new Date())).toBe('Esta computadora');
  });
});

describe('a sign-up that waits and an entry on a network drive (UC-44 E2, UC-36 V11)', () => {
  const nobody = { ...MATEO_DETAIL, roles: [], devices: [] };
  const signUp = { ...nobody, display_name: 'Mateo I.' };
  const entry = { ...nobody, display_name: null, roles: MATEO_DETAIL.roles };

  it.each([
    ['a sign-up', signUp, true],
    ['one with a role', { ...signUp, roles: MATEO_DETAIL.roles }, false],
    ['one with a computer', { ...signUp, devices: [LAPTOP] }, false],
    ['one with a revoked computer', { ...signUp, devices: [{ ...LAPTOP, revoked: true }] }, false],
    ['an entry without a role', { ...entry, roles: [] }, false],
  ])('asks who %s is only while she waits', (_, one, waits) => {
    expect(awaitsConfirmation(one)).toBe(waits);
  });

  it.each([
    ['a recorded person', entry, true],
    ['a person with a display name', { ...entry, display_name: 'Mateo I.' }, false],
    ['a person with a computer', { ...entry, devices: [LAPTOP] }, false],
    ['an anonymised person', { ...entry, full_name: '', status: 'Inactive' as const }, false],
  ])('takes %s for an entry only when she never signed up', (_, one, isOne) => {
    expect(isEntry(one)).toBe(isOne);
  });

  it('takes two names that differ in capitals and accents for one, and no unread name', () => {
    expect(hasSameName(entry, ' MATEO ibárra')).toBe(true);
    expect(hasSameName(entry, 'Mateo Ibarra Ríos')).toBe(false);
    expect(hasSameName({ ...entry, full_name: '' }, '')).toBe(false);
  });
});

describe('what an exclusion would take out of Final', () => {
  it.each([
    [0, 0, 'ningún campo deja de ser Final.'],
    [1, 1, '1 campo en 1 secuencia deja de ser Final y pide más respuestas.'],
    [3, 2, '3 campos en 2 secuencias dejan de ser Final y piden más respuestas.'],
  ])('words %i fields in %i sequences', (fields, sequences, words) => {
    expect(TEXTS.excludeText(fields, sequences)).toContain(words);
  });
});

describe('the specialty that a save sends', () => {
  // A chip that is released and pressed again moves to the end of the chosen list.
  it('sends none when only the order of the groups differs', () => {
    const change = specialtyChange(
      ['Mammalia', 'Carnivora'],
      ['Carnivora', 'Mammalia'],
      ['expert'],
    );

    expect(change).toBeNull();
  });
});
