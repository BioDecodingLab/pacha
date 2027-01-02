import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { rememberedMapping, rememberedOffset, rememberMapping, rememberOffset } from './memory.ts';
import { FAR_DOUBT, ID } from './fixtures.ts';
import {
  type Built,
  faultCause,
  numberedFromOne,
  type Answer,
  answerLabel,
  canRefuse,
  canResolve,
  confirmable,
  correctionsOf,
  counted,
  dayAt,
  dayLabel,
  type Doubt,
  endsAtLastPhoto,
  goneTitles,
  type Grouped,
  groupingsOf,
  KEEP_NEW,
  losesNeededTitle,
  type Match,
  matchesToSave,
  missingMeanings,
  momentHere,
  offsetSuffix,
  type Preview,
  resolutionsOf,
  withChoice,
  currentMatches,
} from './view.ts';

const MAPPING: Match[] = [
  { question: '1_Accion', meaning: 'Action' },
  { question: '2_Fecha', meaning: 'DateAndTime' },
  { question: '3_Camara', meaning: 'Camera' },
];

const doubtOf = (kind: Doubt['kind']): Doubt => ({ ...FAR_DOUBT, kind });
const ACCEPTED = new Map<string, Answer>([[FAR_DOUBT.doubt, { accepted: true }]]);

describe('the mapping', () => {
  it('needs the action, its date and time and the camera (FR7-4)', () => {
    expect(missingMeanings([{ question: 'x', meaning: 'Purposes' }])).toEqual([
      'Action',
      'DateAndTime',
      'Camera',
    ]);
    expect(missingMeanings(MAPPING)).toEqual([]);
  });

  it.each([
    ['date', '2_Fecha', { question: '4_Hora', meaning: 'DateAndTime' as const }],
    ['time', '4_Hora', { question: '4_Hora', meaning: 'DateAndTime' as const }],
    ['camera', '4_Camara_nueva', { question: '4_Camara_nueva', meaning: 'Camera' as const }],
  ])(
    'loses a needed title with a renamed %s, beside the other question of its datum (E8)',
    (_, renamed, second) => {
      expect(losesNeededTitle([...MAPPING, second], new Set([renamed]))).toBe(true);
    },
  );

  it('keeps the needed titles when only a question that no deployment needs leaves', () => {
    const matches: Match[] = [...MAPPING, { question: '4_Estacion', meaning: 'StationName' }];

    expect(losesNeededTitle(matches, new Set(['4_Estacion']))).toBe(false);
  });

  it('keeps the hidden matches, drops the missing ones and adds her choices', () => {
    const saved = matchesToSave(MAPPING, ['4_Nueva'], new Map([['4_Nueva', 'Camera']]), [
      { question: '3_Camara', change: 'Missing' },
    ]);

    expect(saved).toEqual([...MAPPING.slice(0, 2), { question: '4_Nueva', meaning: 'Camera' }]);
  });

  it('leaves a shown question unmatched when she clears it', () => {
    expect(matchesToSave(MAPPING, ['3_Camara'], new Map(), [])).toEqual(MAPPING.slice(0, 2));
  });

  it.each([
    ['another computer mapped a question that this one calls new', '1_Accion', 'New' as const],
    ['a missing question was never saved here', '9_Otra', 'Missing' as const],
  ])('drops the saved copy when %s', (_, question, change) => {
    expect(currentMatches(MAPPING, [{ question, change }])).toEqual([]);
  });

  it('keeps the saved copy for a new question and for a missing one it holds', () => {
    const changed = [
      { question: '14_Observaciones', change: 'New' as const },
      { question: '1_Accion', change: 'Missing' as const },
    ];

    expect(currentMatches(MAPPING, changed)).toEqual(MAPPING);
  });
});

describe('the doubts and names', () => {
  // Every kind of the core, so a kind that changes its row shows here (UC-13 E14.1).
  it.each<[Doubt['kind'], boolean, boolean]>([
    ['NewStationFarFromName', true, true],
    ['MissingRetrieval', true, false],
    ['SameCameraAtTwoPlaces', false, false],
    ['MoveToNewStation', true, true],
    ['VisitWithoutDeployment', true, false],
    ['PlacementNotInRegister', true, false],
    ['EntryWithoutCameraLabel', false, false],
    ['SwapWithoutCameraBrought', false, false],
    ['UnrecoverableTimes', true, true],
  ])('takes a resolution of %s: %s, and its refusal: %s', (kind, resolved, refused) => {
    expect([canResolve(doubtOf(kind)), canRefuse(doubtOf(kind))]).toEqual([resolved, refused]);
  });

  // The core refuses the only fix of a visit that names no deployment (UC-13 V14.3, D-652).
  it.each<[Doubt['kind'], boolean]>([
    ['VisitWithoutDeployment', false],
    ['UnrecoverableTimes', true],
  ])('takes a resolution of %s without a deployment: %s', (kind, resolved) => {
    expect(canResolve({ ...doubtOf(kind), built_deployment: null })).toBe(resolved);
  });

  it('confirms only what has every doubt answered and recordable', () => {
    const none = new Set<string>();

    expect(confirmable([], new Map(), none)).toBe(true);
    expect(confirmable([FAR_DOUBT], new Map(), none)).toBe(false);
    expect(confirmable([FAR_DOUBT], ACCEPTED, none)).toBe(true);
    expect(confirmable([doubtOf('EntryWithoutCameraLabel')], ACCEPTED, none)).toBe(false);
  });

  it('ends a new deployment only on a date, and a recorded one at its last photo too', () => {
    const missing = doubtOf('MissingRetrieval');
    const recorded = new Set([ID.far]);
    const dated = (endDay: string) => new Map([[FAR_DOUBT.doubt, { accepted: true, endDay }]]);

    expect(endsAtLastPhoto(missing, recorded)).toBe(true);
    expect(endsAtLastPhoto(missing, new Set())).toBe(false);
    expect(endsAtLastPhoto(FAR_DOUBT, recorded)).toBe(false);
    expect(confirmable([missing], ACCEPTED, recorded)).toBe(true);
    expect(confirmable([missing], ACCEPTED, new Set())).toBe(false);
    expect(confirmable([missing], dated(''), recorded)).toBe(false);
    expect(confirmable([missing], dated('2025-07-02'), new Set())).toBe(true);
  });

  it('ends a missing retrieval at the day she gives, in the register zone', () => {
    const answers = new Map([[FAR_DOUBT.doubt, { accepted: true, endDay: '2025-07-02' }]]);

    const [resolution] = resolutionsOf([doubtOf('MissingRetrieval')], answers, '-03:00');

    expect(resolution?.end_date).toBe('2025-07-02T00:00:00-03:00');
  });

  it('gives no end date for a refused fix', () => {
    const answers = new Map([[FAR_DOUBT.doubt, { accepted: false, endDay: '2025-07-02' }]]);

    const [resolution] = resolutionsOf([FAR_DOUBT], answers, '-05:00');

    expect(resolution).toMatchObject({ accepted_fix: false, end_date: null, camera: null });
  });
});

const NEW_STATION = {
  station: null,
  proposed_new: true,
  doubt: null,
};

// A new station's grouping whose names are all typed where a deployment starts.
const named = (...spellings: string[]) => ({ ...NEW_STATION, spellings, labels: spellings });

describe('the groupings', () => {
  const CAMERAS = [
    { id: 'c22', name: 'CAM 22' },
    { id: 'c31', name: 'CAM 31' },
  ];
  const preview = (cameras: Preview['cameras']): Preview => ({
    deployments: [],
    cards: [],
    cameras,
    stations: [],
  });
  const written = (camera: string | null, ...spellings: string[]) => ({
    camera,
    proposed_new: camera === null,
    spellings,
    labels: spellings,
  });
  // Confirmed deployments that carry every spelling, as a camera and as a station.
  const carrying = (groupings: ReturnType<typeof groupingsOf>): Built[] =>
    groupings
      .flatMap((grouping) => grouping.spellings)
      .map((label) => ({ camera_label: label, station_label: label }) as Built);
  const corrected = (groupings: ReturnType<typeof groupingsOf>, value?: string) =>
    correctionsOf(
      groupings,
      new Map(value === undefined ? [] : groupings.map((one) => [one.key, value])),
      carrying(groupings),
    ).map((c) => [c.typed_label, c.camera, c.confirmed_as_new, c.restore_deleted_camera]);

  it('writes a camera’s correction only for a spelling that a confirmed deployment carries', () => {
    const groupings = groupingsOf(preview([written(null, 'CAM 40', 'CAM40')]), CAMERAS, [], []);
    const chosen = new Map(groupings.map((one) => [one.key, 'c22']));
    // The second spelling is carried as a station's name only.
    const confirmed = [{ camera_label: 'CAM 40', station_label: 'CAM40' } as Built];

    expect(correctionsOf(groupings, chosen, confirmed).map((c) => c.typed_label)).toEqual([
      'CAM 40',
    ]);
    expect(correctionsOf(groupings, chosen, [])).toEqual([]);
  });

  // The preview shows the typed texts, and a deployment carries the label as read (D-620).
  const typed = (camera: string | null) => ({
    ...written(camera, 'CAMCT22', 'CAM CT 22'),
    labels: ['CAM 22'],
  });

  it('writes her camera for the label that the deployments carry (UC-13 V9.3)', () => {
    const groupings = groupingsOf(preview([typed(null)]), CAMERAS.slice(1), [], []);
    const chosen = new Map(groupings.map((one) => [one.key, 'c31']));
    const confirmed = [{ camera_label: 'CAM 22' } as Built];

    expect(correctionsOf(groupings, chosen, confirmed)).toMatchObject([
      { typed_label: 'CAM 22', camera: 'c31' },
    ]);
  });

  // The register may know the deleted camera by its label as read or as the team typed it.
  it.each(['CAM 22', 'CAM CT 22'])('offers to restore the deleted camera «%s» (D-789)', (name) => {
    const deleted = [{ id: 'd22', name }];
    const [grouping] = groupingsOf(preview([typed(null)]), [], [], deleted);

    expect(grouping?.restorable).toBe('d22');
  });

  it('offers no new camera beside the listed one of the same label', () => {
    const [grouping] = groupingsOf(preview([typed('c22')]), CAMERAS, [], []);

    expect(grouping?.mayBeNew).toBe(false);
  });

  it('gives two groupings of one spelling a key each', () => {
    const groupings = groupingsOf(
      {
        ...preview([]),
        stations: [named('Norte'), { ...named('Norte'), station: 's1', proposed_new: false }],
      },
      [],
      [],
      [],
    );

    expect(new Set(groupings.map((one) => one.key)).size).toBe(2);
  });

  it('writes a station’s correction although its deployment is left out (UC-13 V9.3)', () => {
    const typed: Preview = {
      ...preview([]),
      stations: [named('ST4l')],
    };
    const groupings = groupingsOf(typed, [], [{ id: 's22', name: 'ST22' }], []);
    const chosen = new Map(groupings.map((one) => [one.key, 's22']));

    expect(correctionsOf(groupings, chosen, [])).toMatchObject([
      { typed_label: 'ST4l', station: 's22' },
    ]);
  });

  it('corrects nothing that stays as the preview shows it', () => {
    const groupings = groupingsOf(
      preview([written('c22', 'CAM 22'), written(null, 'CAM 40')]),
      CAMERAS,
      [],
      [],
    );

    expect(corrected(groupings)).toEqual([]);
  });

  it('corrects every spelling of a grouping that she moves to another camera', () => {
    const groupings = groupingsOf(preview([written(null, 'CAM40', 'CAM 40')]), CAMERAS, [], []);

    expect(corrected(groupings, 'c31')).toEqual([
      ['CAM40', 'c31', false, false],
      ['CAM 40', 'c31', false, false],
    ]);
  });

  it('records a wrongly joined spelling as new, never a listed identifier', () => {
    const [wrong, exact] = groupingsOf(
      preview([written('c22', 'CAMCT22'), written('c31', 'CAM 31')]),
      CAMERAS,
      [],
      [],
    );

    expect([wrong?.mayBeNew, exact?.mayBeNew]).toEqual([true, false]);
    expect(corrected(wrong === undefined ? [] : [wrong], KEEP_NEW)).toEqual([
      ['CAMCT22', null, true, false],
    ]);
  });

  it('proposes the restore of a deleted camera by its identifier (D-789)', () => {
    const groupings = groupingsOf(
      preview([written(null, 'CAM 9')]),
      CAMERAS,
      [],
      [{ id: 'c9', name: 'CAM 9' }],
    );

    expect(corrected(groupings)).toEqual([['CAM 9', 'c9', false, true]]);
    const [joined] = groupingsOf(
      preview([written('c22', 'CAM 22')]),
      CAMERAS,
      [],
      [{ id: 'c8', name: 'CAM 22' }],
    );
    expect(joined?.restorable).toBeUndefined();
    expect(joined?.options).toEqual(CAMERAS);
  });

  it('writes no spelling for an entry without a camera label', () => {
    expect(groupingsOf(preview([written(null, ''), written(null, ' ')]), CAMERAS, [], [])).toEqual(
      [],
    );
  });

  it('sends only the names typed where a new deployment starts without a doubt', () => {
    const groupings = groupingsOf(
      {
        ...preview([]),
        stations: [
          // «Sur» was typed by mistake at a later visit at «Norte».
          { ...named('Norte'), station: 's1', spellings: ['Norte', 'Sur'] },
          // «Rio Claro» was typed far from its station, so its own doubt decides it.
          {
            ...named('Quebrada Honda'),
            spellings: ['Quebrada Honda', 'Rio Claro'],
            doubt: FAR_DOUBT,
          },
          { ...NEW_STATION, spellings: ['Paso 18'], labels: [] },
        ],
      },
      [],
      [{ id: 's6', name: 'ST06' }],
      [],
    );
    const chosen = new Map(groupings.map((one) => [one.key, 's6']));

    const sent = correctionsOf(groupings, chosen, []);

    // No deployment starts at «Paso 18», so it offers no choice.
    expect(groupings).toHaveLength(2);

    expect(sent.map((one) => [one.kind, one.typed_label, one.station, one.camera])).toEqual([
      ['Station', 'Norte', 's6', null],
      ['Station', 'Quebrada Honda', 's6', null],
    ]);
  });

  it('gives one choice to the groupings that share a name, until she goes back', () => {
    const groupings = groupingsOf(
      {
        // A camera written like a station takes its own choice.
        ...preview([written(null, 'Norte')]),
        stations: [
          { ...named('Norte'), station: 's1', proposed_new: false },
          named('Norte', 'Alto'),
          named('Alto'),
          named('Bajo'),
        ],
      },
      [],
      [],
      [],
    );
    const [, norte, both, alto] = groupings as [Grouped, Grouped, Grouped, Grouped];

    const chosen = withChoice(groupings, new Map(), alto, 's6');

    expect(new Map(chosen)).toEqual(
      new Map([
        [norte.key, 's6'],
        [both.key, 's6'],
        [alto.key, 's6'],
      ]),
    );
    // «Nueva» is what PACHA proposes for this one, and not for the one that joins a station.
    expect(withChoice(groupings, chosen, both, KEEP_NEW).size).toBe(0);
    expect(withChoice(groupings, chosen, norte, KEEP_NEW).get(alto.key)).toBe(KEEP_NEW);
  });

  it('offers a joined one that the lists lack, so the choice never shows empty', () => {
    const [grouping] = groupingsOf(preview([written('c77', 'CAM 77')]), CAMERAS, [], []);

    expect(grouping?.options.at(-1)).toEqual({ id: 'c77', name: 'CAM 77' });
  });
});

describe('a file that shows no matched question', () => {
  const titles = Array.from({ length: 10 }, (_, index) => `${String(10 - index)}_pregunta`);

  it.each<[readonly string[], boolean]>([
    [titles, true],
    [['1_Accion', '3_Camara'], false],
    [['2_Fecha'], false],
    [['Accion'], false],
  ])('numbers %j from one with no gap: %s', (shown, whole) => {
    expect(numberedFromOne(shown)).toBe(whole);
  });
});

describe('the choice that can make the core stop on a fault', () => {
  const built = {
    built_deployment: 'd1',
    camera_label: 'CAM 22',
    doubts: [{ ...FAR_DOUBT, kind: 'MissingRetrieval' }],
  } as unknown as Built;
  const sent = (kind: 'Camera' | 'Station', label: string, end: string | null) =>
    ({
      grouping_corrections: [{ kind, typed_label: label }],
      doubt_resolutions: [{ doubt: FAR_DOUBT.doubt, accepted_fix: true, end_date: end }],
    }) as unknown as Parameters<typeof faultCause>[0];
  const date = '2025-07-02T00:00:00-05:00';

  it.each([
    ['another camera for a recorded deployment', 'Camera', 'CAM 22', date, ['d1'], 'camera'],
    ['another camera for a new deployment', 'Camera', 'CAM 22', date, [], undefined],
    ['a station of a recorded deployment', 'Station', 'CAM 22', date, ['d1'], undefined],
    ['another spelling than its camera', 'Camera', 'CAM 31', date, ['d1'], undefined],
    ['an end at the last photo', 'Station', 'Loma', null, [], 'photo'],
    ['an end on her date', 'Station', 'Loma', date, [], undefined],
  ] as const)('names %s', (_, kind, label, end, recorded, cause) => {
    expect(faultCause(sent(kind, label, end), [built], new Set(recorded))).toBe(cause);
  });

  it('names no photo when she gave the date and accepted the fix of another doubt', () => {
    const far = { ...FAR_DOUBT, doubt: 'd-far' };
    const confirmation = {
      grouping_corrections: [],
      doubt_resolutions: [
        { doubt: FAR_DOUBT.doubt, accepted_fix: true, end_date: date },
        { doubt: far.doubt, accepted_fix: true, end_date: null },
      ],
    } as unknown as Parameters<typeof faultCause>[0];
    const both = { ...built, doubts: [...built.doubts, far] };

    expect(faultCause(confirmation, [both], new Set())).toBeUndefined();
  });

  it('names no photo for another doubt that carries no date', () => {
    const far = { ...built, doubts: [FAR_DOUBT] };

    expect(faultCause(sent('Station', 'Loma', null), [far], new Set())).toBeUndefined();
  });
});

describe('the titles that leave the mapping', () => {
  const renamed = [{ question: '3_Camara_usada', change: 'Renamed' as const }];

  it('drops every remembered title that the whole form lacks (E8, V13)', () => {
    const form = ['1_Accion', '2_Fecha', '3_Camara_usada'];

    expect([...goneTitles(MAPPING, renamed, form)]).toEqual(['3_Camara']);
    expect(goneTitles(MAPPING, [], ['otra']).size).toBe(3);
  });

  it('finds the old title of a renamed column of a file by its position', () => {
    const changed = [...renamed, { question: '2_Fecha', change: 'Missing' as const }];

    expect([...goneTitles(MAPPING, changed, null)]).toEqual(['2_Fecha', '3_Camara']);
    expect(goneTitles(MAPPING, [{ question: 'sin número', change: 'Renamed' }], null).size).toBe(0);
  });
});

describe('the words', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it('counts in the singular and the plural', () => {
    expect([counted(1, 'visita', 'visitas'), counted(2, 'visita', 'visitas')]).toEqual([
      '1 visita',
      '2 visitas',
    ]);
  });

  it('words a stored moment in the zone of the computer or of the place', () => {
    vi.stubEnv('TZ', 'America/Guayaquil');

    expect(dayLabel('2026-10-09')).toBe('9 oct 2026');
    expect(momentHere('2026-10-19T01:30:00Z')).toBe('18 oct 2026, 20:30');
    expect(dayAt('2026-10-19T01:30:00Z', -300)).toBe('18 oct 2026');
  });

  it('writes offsets both ways', () => {
    expect([offsetSuffix(-300), offsetSuffix(345)]).toEqual(['-05:00', '+05:45']);
  });

  it.each([
    ['yes', 'Sí'],
    ['no', 'No'],
    ['retrieval', 'Retiro'],
    ['2025-05-07T16:53:00+00:00', '7 may 2025, 11:53'],
    ['CAM 22', 'CAM 22'],
    ['', ''],
  ])('words the answer «%s» as «%s»', (answer, words) => {
    expect(answerLabel(answer, -300)).toBe(words);
  });
});

describe('what this computer keeps', () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it('gives back the saved mapping and time zone, and nothing before the first', () => {
    expect([rememberedMapping(), rememberedOffset()]).toEqual([[], undefined]);

    rememberMapping(MAPPING);
    rememberOffset(-300);

    expect([rememberedMapping(), rememberedOffset()]).toEqual([MAPPING, -300]);
  });
});
