import { afterEach, describe, expect, it, vi } from 'vitest';

import { REPLACE_CLIENT_SCREEN } from '../../App.tsx';
import { screenId } from '../../shell/navigation.ts';
import { ROUTES } from '../../shell/routes.tsx';
import { item, nextThing } from './fixtures.ts';
import {
  agoText,
  countedDays,
  detailOf,
  gatheredAssignments,
  estimateText,
  helloOf,
  HomeLayout,
  lastSynchronisedText,
  layoutOf,
  nextCards,
  resumedRoles,
  type RoleWork,
  beyondCards,
  nothingAwaits,
  targetOf,
  titleOf,
  todayText,
} from './home-view.ts';
import {
  type SearchGroup,
  groupsOf,
  groupStepped,
  NO_ROW,
  stepped,
  targetOfMatch,
} from './search-view.ts';
import { HOME_PHRASES, REGISTER, SEARCH } from './texts.ts';
import type { components } from '../../../shared/api/schema.ts';

// The screen of each kind of item (UC-51 V1); the type makes the table name every kind.
const SCREEN_OF: Readonly<Record<components['schemas']['PendingItemKind'], string | null>> = {
  BatchSequencesLeft: 'seguir',
  AnswerToDoubt: 'conversaciones',
  ReviewBatchDoubts: 'revisar',
  CorrectionAsked: 'revisar',
  EvaluationAwaitingDecision: 'modelos',
  ModelAwaitingDecision: 'modelos',
  ConversationNamingHer: 'conversaciones',
  SequencesToPrioritise: null,
  UntestedModelReminder: 'modelos',
  EscalatedSequence: 'revisar',
  NamedReviewBatch: 'revisar',
  AccessEnding: null,
  WorkByStage: null,
  IdleAssignment: 'lotes',
  LateActsGroup: null,
  RefusedActs: null,
  MemberAwaitingRole: 'personas',
  FieldNeedingAnotherExpert: 'lotes',
  ClientPlacesUsed: 'reemplazar-cliente',
  FoundingStepsLeft: null,
  RegisterNotesYearlyLine: null,
  ClientSecretRenewal: 'reemplazar-cliente',
  RunInProgress: 'modelos',
  EvaluationFinished: 'modelos',
  PendingRetrainingRequest: 'modelos',
  FailedRunOrEvaluation: 'modelos',
  InterruptedRunOrEvaluation: 'modelos',
};

const at = (day: number, hour: number, minute = 0): Date => new Date(2026, 9, day, hour, minute);

describe('layoutOf', () => {
  it.each([
    [[], HomeLayout.AwaitingRole],
    [['annotator', 'coordinator'], HomeLayout.Coordinator],
    [['annotator'], HomeLayout.Annotator],
    [['annotator', 'expert'], HomeLayout.Reviewer],
    [['specialist'], HomeLayout.Reviewer],
    [['ML practitioner'], HomeLayout.Reviewer],
  ] as const)('gives the roles %j the frame %s', (roles, layout) => {
    expect(layoutOf(roles)).toBe(layout);
  });
});

describe('the screens that items and matches open', () => {
  const known = new Set([...ROUTES.map((route) => route.id), REPLACE_CLIENT_SCREEN]);

  it.each(Object.entries(SCREEN_OF))('opens an item of kind %s at %s (V1)', (kind, screen) => {
    const target = targetOf(kind as keyof typeof SCREEN_OF);

    expect(target).toBe(screen);
    expect(target === null || known.has(target)).toBe(true);
  });

  it.each([
    ['Sequence', ['coordinator'], null],
    ['Sequence', ['annotator'], 'anotar'],
    ['Sequence', ['specialist'], 'revisar'],
    ['Batch', ['coordinator'], 'lotes'],
    ['Batch', ['expert'], 'revisar'],
    ['Camera', ['coordinator'], 'camaras'],
    ['Deployment', ['coordinator'], 'campanas'],
    ['Survey', ['coordinator'], 'campanas'],
    ['Survey', ['annotator'], null],
    ['Person', ['coordinator'], 'personas'],
  ] as const)('opens a match of kind %s for %j at %s', (kind, roles, screen) => {
    expect(targetOfMatch(kind, roles)).toBe(screen === null ? null : screenId(screen));
  });
});

describe('the words of a moment', () => {
  it.each([
    [11, 59, 'Buenos días'],
    [12, 0, 'Buenas tardes'],
    [18, 59, 'Buenas tardes'],
    [19, 0, 'Buenas noches'],
  ] as const)('greets at %i:%i with «%s»', (hour, minute, hello) => {
    expect(helloOf(at(5, hour, minute))).toBe(hello);
  });

  it.each([
    [at(5, 9, 30), 'hace 1 min'],
    [at(5, 8, 31), 'hace 59 min'],
    [at(5, 8, 30), 'hace 1 h'],
    [at(4, 23, 0), 'ayer'],
    [at(3, 23, 0), 'hace 2 días'],
  ])('says how long ago %s was', (moment, words) => {
    expect(agoText(moment.toISOString(), at(5, 9, 30))).toBe(words);
  });

  it('writes the day of an older synchronisation and «hoy» for one of today', () => {
    const now = at(5, 9, 30);

    expect(lastSynchronisedText(at(5, 8, 5).toISOString(), now)).toBe('hoy a las 08:05');
    expect(lastSynchronisedText(at(4, 18, 0).toISOString(), now)).toBe(
      'el 4 de octubre de 2026 a las 18:00',
    );
  });

  it.each([
    ['PT4M40S', 'unos 5 minutos, según tu mediana'],
    ['PT20S', 'cerca de 1 minuto, según tu mediana'],
    [null, undefined],
  ])('estimates %s as %s', (duration, words) => {
    expect(estimateText(duration)).toBe(words);
  });
});

describe('detailOf', () => {
  it('joins what the item names, its limit, its wait and what it asks', () => {
    const full = item('ClientSecretRenewal', {
      subject: 'Cliente',
      time_limit: at(14, 12).toISOString(),
      waited_days: 1,
    });

    expect(detailOf(full)).toBe(
      'Cliente · vence el 14 de octubre de 2026 · hace 1 día. Renuévalo antes de que venza.',
    );
  });

  it.each([
    ['ClientPlacesNearLimit', 'Pasaste los 80.'],
    [
      'ClientFull',
      'El cliente está lleno: Google no admite a nadie más. Reemplázalo y envía el código nuevo a quien espera.',
    ],
  ] as const)('says what the places of the client call for at %s (UC-44 E14)', (warning, note) => {
    expect(detailOf(item('ClientPlacesUsed', { warning }))).toBe(note);
  });

  it.each([
    ['ReviewBatchDoubts', 'Lote de revisión EST25-0930-9d1c.'],
    ['BatchSequencesLeft', 'Lote EST25-0930-9d1c.'],
  ] as const)('says what the code of %s is, since the core sends it alone', (kind, detail) => {
    expect(detailOf(item(kind, { subject: 'EST25-0930-9d1c' }))).toBe(detail);
  });

  it('keeps the small first letter of a subject', () => {
    const model = item('ModelAwaitingDecision', { subject: 'yolo-fauna v2' });

    expect(detailOf(model)).toBe('yolo-fauna v2.');
  });
});

describe('the words of a late group (D-370)', () => {
  it.each([
    [
      'Hugo Paz, EST25-0915-77e0, assignment closed',
      'Hugo Paz, EST25-0915-77e0, asignación cerrada',
    ],
    ['failed the consistency rules', 'Reglas de coherencia incumplidas'],
    ['EST25-0915-77e0, given after her answers closed', 'EST25-0915-77e0, respuestas ya cerradas'],
    ['Hugo Paz, role or access ended', 'Hugo Paz, rol o acceso terminado'],
  ])('words the reason at the end of «%s»', (subject, words) => {
    expect(detailOf(item('LateActsGroup', { subject }))).toBe(
      `${words}. Un grupo que espera que lo cuentes o lo dejes.`,
    );
  });

  it('words the reason on the card of the next thing too', () => {
    const items = [item('LateActsGroup', { subject: 'assignment closed' })];
    const next = nextThing('LateActsGroup', 'assignment closed');

    const cards = nextCards([{ role: 'coordinator', next_thing: next, items }]);

    expect(cards[0]?.title).toBe('Asignación cerrada');
  });
});

describe('countedDays (UC-46 V3)', () => {
  const secret = item('ClientSecretRenewal', { time_limit: '2026-12-04T00:00:00Z' });
  const batch = item('NamedReviewBatch', { count: 12, time_limit: '2026-12-04T00:00:00Z' });
  const daysLeft = (now: Date): readonly number[] =>
    countedDays([{ role: 'coordinator', next_thing: null, items: [secret, batch] }], now).flatMap(
      (work) => work.items.map((one) => one.count),
    );

  it.each([
    ['two months ahead', new Date(2026, 9, 5, 9, 30), 60],
    ['the day before', new Date(2026, 11, 3, 23), 1],
    ['after the expiry day', new Date(2026, 11, 10), 0],
  ])('counts the days to the secret’s expiry %s, and no other count', (_when, now, days) => {
    expect(daysLeft(now)).toEqual([days, 12]);
  });
});

describe('the day of a time limit (D-371)', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  // The formatter takes the computer's zone when its module loads, so each case loads it again.
  async function viewIn(zone: string): Promise<typeof import('./home-view.ts')> {
    vi.stubEnv('TZ', zone);
    vi.resetModules();
    return import('./home-view.ts');
  }

  it.each([
    ['America/Guayaquil', '2026-12-04T00:00:00Z', 'ClientSecretRenewal', '4 de diciembre'],
    ['Pacific/Auckland', '2026-12-31T23:59:59.999999Z', 'AccessEnding', '31 de diciembre'],
    ['America/Guayaquil', '2026-12-04T00:00:00Z', 'NamedReviewBatch', '3 de diciembre'],
  ] as const)('reads in %s the limit %s of %s', async (zone, limit, kind, day) => {
    const view = await viewIn(zone);

    expect(view.detailOf(item(kind, { time_limit: limit }))).toContain(`Vence el ${day} de 2026.`);
  });

  it('counts the days from today on the computer’s calendar', async () => {
    const view = await viewIn('America/Guayaquil');
    const secret = item('ClientSecretRenewal', { time_limit: '2026-12-04T00:00:00Z' });

    // Five October at nine in the evening there, which is already six October in UTC.
    const [work] = view.countedDays(
      [{ role: 'coordinator', next_thing: null, items: [secret] }],
      new Date(Date.UTC(2026, 9, 6, 2)),
    );

    expect(work?.items[0]?.count).toBe(60);
  });
});

describe('the words of a count', () => {
  it.each([
    // Since the core sends one item per batch and per conversation, the words name what the
    // count counts inside it.
    ['NamedReviewBatch', 1, 'Duda de un lote a tu nombre'],
    ['NamedReviewBatch', 12, 'Dudas de un lote a tu nombre'],
    ['ConversationNamingHer', 3, 'Mensajes que te nombran'],
    ['MemberAwaitingRole', 1, 'Miembro que espera un rol'],
    ['MemberAwaitingRole', 2, 'Miembros que esperan un rol'],
    ['WorkByStage', 1, 'Trabajo por etapa'],
  ] as const)('names %s for a count of %i', (kind, count, title) => {
    expect(titleOf(kind, count)).toBe(title);
  });

  it.each([
    [0, 'Hoy.'],
    [1, 'Hace 1 día.'],
    [2, 'Hace 2 días.'],
  ])(
    'opens the line of an item without a subject with its wait of %i days',
    (waited_days, detail) => {
      expect(detailOf(item('CorrectionAsked', { waited_days }))).toBe(detail);
    },
  );

  it.each([
    [1, 'Espera que la reintentes.'],
    [2, 'Esperan que las reintentes.'],
  ])('writes the note of %i failed runs', (count, note) => {
    expect(detailOf(item('FailedRunOrEvaluation', { count }))).toBe(note);
  });

  it('writes the day above the greeting without a comma (frame 191:16621)', () => {
    expect(todayText(at(5, 9))).toBe('Lunes 5 de octubre');
  });
});

describe('beyondCards', () => {
  it('leaves out only the batch whose doubts a card names', () => {
    const items = [
      item('ReviewBatchDoubts', { subject: 'uno' }),
      item('ReviewBatchDoubts', { subject: 'dos' }),
      item('EscalatedSequence', { subject: 'uno' }),
    ];
    const cards = nextCards([
      { role: 'expert', next_thing: nextThing('ReviewBatchDoubts', 'uno'), items },
      { role: 'specialist', next_thing: nextThing('EscalatedSequence', 'uno'), items },
    ]);

    expect(beyondCards(items, cards)).toEqual(items.slice(1));
  });
});

describe('nextCards', () => {
  const limit = at(14, 12).toISOString();

  it.each([
    [{ time_limit: limit, waited_days: 3 }, /: vence el 14 de octubre de 2026\.$/u],
    [{ waited_days: 3 }, /^Asignación sin respuesta desde hace 3 días:/u],
    [{ waited_days: 0 }, /^Asignación sin respuesta desde hoy:/u],
    [{}, /^Asignación sin respuesta\.$/u],
  ])('says why the item with %j comes first (UC-51 main.2)', (fields, reason) => {
    // Another item of the same kind comes first, so the reason must follow the subject.
    const items = [
      item('IdleAssignment', { subject: 'otra', waited_days: 40 }),
      item('IdleAssignment', { subject: 'una', ...fields }),
    ];

    const cards = nextCards([
      { role: 'coordinator', next_thing: nextThing('IdleAssignment', 'una'), items },
      { role: 'expert', next_thing: null, items },
    ]);

    expect(cards).toHaveLength(1);
    expect(cards[0]?.reason).toMatch(reason);
  });
});

describe('the reason of an item that only waits', () => {
  it.each([
    ['MemberAwaitingRole', 3, 'Miembro que espera un rol. Espera desde hace 3 días'],
    ['EscalatedSequence', 0, 'Escalada a ti. Espera desde hoy'],
  ] as const)('names %s and speaks of no answer for an assignment alone', (kind, days, words) => {
    const items = [item(kind, { subject: 'Ana', waited_days: days })];

    const cards = nextCards([{ role: 'expert', next_thing: nextThing(kind, 'Ana'), items }]);

    expect(cards[0]?.reason).toBe(`${words}: es lo que más esperó.`);
  });
});

describe('gatheredAssignments', () => {
  const late = item('LateActsGroup', { subject: 'Hugo' });
  const older = item('IdleAssignment', { subject: 'una', waited_days: 19 });
  const newer = item('IdleAssignment', { subject: 'otra', waited_days: 15 });

  it.each([[[newer, late, older]], [[older, late, newer]]])(
    'counts the assignments in one row that names the longest wait (%#)',
    (items) => {
      expect(gatheredAssignments(items)).toEqual([
        { ...older, count: 2, subject: 'Entre ellas, una' },
        late,
      ]);
    },
  );

  it('names no assignment while the core names none', () => {
    const unnamed = item('IdleAssignment', { waited_days: 19 });

    expect(gatheredAssignments([unnamed, { ...unnamed }])).toEqual([{ ...unnamed, count: 2 }]);
  });

  it('leaves a list with one assignment as it is', () => {
    expect(gatheredAssignments([late, newer])).toEqual([late, newer]);
  });
});

describe('resumedRoles (UC-07 main.3)', () => {
  const ranked = {
    ...nextThing('BatchSequencesLeft', 'nuevo', 30),
    estimated_time: 'PT9M',
  };
  const items = [
    // Another kind may name the same code, and its count is not the batch's.
    item('CorrectionAsked', { subject: 'viejo', count: 2 }),
    item('BatchSequencesLeft', { subject: 'viejo', count: 57 }),
    item('BatchSequencesLeft', { subject: 'nuevo', count: 30 }),
  ];
  const roles: readonly RoleWork[] = [{ role: 'annotator', next_thing: ranked, items }];

  it.each([
    ['nuevo', { ...ranked, remaining: 30 }],
    ['viejo', { ...ranked, subject: 'viejo', remaining: 57, estimated_time: null }],
    ['agotado', { ...ranked, subject: 'agotado', remaining: 12, estimated_time: null }],
    [null, ranked],
  ])('gives the card the open batch %s, its count and no other estimate', (code, next) => {
    const resumed = resumedRoles(roles, { code, sequences_left: 12 });

    expect(resumed[0]?.next_thing).toEqual(next);
  });

  it('keeps a next thing that is no batch to annotate', () => {
    const other: readonly RoleWork[] = [
      { role: 'expert', next_thing: nextThing('ReviewBatchDoubts', 'uno'), items: [] },
    ];

    expect(resumedRoles(other, { code: 'viejo', sequences_left: 12 })).toEqual(other);
  });
});

describe('nothingAwaits', () => {
  it('counts neither the stages of the work nor an empty role (UC-51 V4)', () => {
    const stages = { role: 'coordinator' as const, next_thing: null, items: [item('WorkByStage')] };

    expect(nothingAwaits([stages])).toBe(true);
    expect(nothingAwaits([{ ...stages, items: [item('IdleAssignment')] }])).toBe(false);
    expect(nothingAwaits([{ ...stages, next_thing: nextThing('IdleAssignment', 'x') }])).toBe(
      false,
    );
  });
});

describe('groupsOf', () => {
  it('draws no group without a row, as for a member without a role', () => {
    expect(groupsOf([], '', [])).toEqual([]);
    expect(groupsOf(['annotator'], '', []).map((group) => group.label)).toEqual(['Acciones']);
  });
});

describe('the keys of the search', () => {
  const group = (size: number): SearchGroup => ({
    label: String(size),
    options: Array.from({ length: size }, (_, index) => ({
      key: String(index),
      label: '',
      detail: '',
      icon: 'user' as const,
      target: null,
    })),
  });

  it('moves one row and goes around both ends', () => {
    expect([stepped(0, 1, 3), stepped(2, 1, 3), stepped(0, -1, 3), stepped(0, 1, 0)]).toEqual([
      1, 0, 2, 0,
    ]);
  });

  it('jumps to the first row of the next or earlier group and goes around', () => {
    const groups = [group(3), group(2), group(1)];

    expect(groupStepped(groups, 1, 1)).toBe(3);
    expect(groupStepped(groups, 4, 1)).toBe(5);
    expect(groupStepped(groups, 5, 1)).toBe(0);
    expect(groupStepped(groups, 1, -1)).toBe(5);
    expect(groupStepped([], 0, 1)).toBe(0);
  });

  it('enters the list from no row at the end that the key comes from', () => {
    const groups = [group(3), group(2), group(1)];

    expect([stepped(NO_ROW, 1, 6), stepped(NO_ROW, -1, 6)]).toEqual([0, 5]);
    expect([groupStepped(groups, NO_ROW, 1), groupStepped(groups, NO_ROW, -1)]).toEqual([0, 5]);
  });
});

describe('the words for a count of one', () => {
  it.each([
    [HOME_PHRASES.stepsLeft(1), 'Falta 1 paso'],
    [HOME_PHRASES.untested('Detector', 1), expect.stringMatching(/lleva 1 mes en uso/u)],
    [HOME_PHRASES.doubtsWaiting(1), '1 duda espera tu revisión'],
    [HOME_PHRASES.escalated(1), '1 secuencia escalada a ti'],
    [REGISTER.notes(1), '1 nota escrita de las visitas'],
    [REGISTER.audios(1), '1 audio grabado de las visitas'],
    [REGISTER.visits(1), 'De 1 visita.'],
    [REGISTER.erased(1), expect.stringMatching(/^Las notas escritas y el audio de las visitas/u)],
    [HOME_PHRASES.annotatorLeft(1, 'B1'), 'Te queda 1 en tu lote B1'],
    [SEARCH.count(1), '1 resultado'],
  ])('writes «%s» in the singular', (written, expected) => {
    expect(written).toEqual(expected);
  });
});
