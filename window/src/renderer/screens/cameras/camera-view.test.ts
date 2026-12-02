/**
 * Unit and property tests of the cameras screen's rules (UC-12 E2, E4, E6, E10, V3, V5, V8).
 */

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  checkDay,
  countByState,
  DayCheck,
  eventWithId,
  filterCameras,
  historyRows,
  isRetrieval,
  lastStanding,
  needsLastVerifiedWorking,
  needsReason,
  newNamesOf,
  localDayOf,
  NO_UNDO,
  offersUndo,
  parseRows,
  recordedNames,
  refusedUndoEvent,
  stateDay,
  stateEvent,
  stateShownAfter,
  undoOfferOf,
  withChosenNames,
  type CameraEventKind,
} from './camera-view.ts';
import {
  CAMERAS,
  checkedTwice,
  DRAFTS_205,
  DRAFTS_210,
  type EventDraft,
  historyOf,
  OWNER,
  PROFILE_201,
  PROFILE_205,
  PROFILE_210,
  REPAIRED_AGAIN,
  TODAY,
  UNDO_205,
} from './fixtures.ts';
import { counted, joinWords } from './texts.ts';

// One event of a drafted history on its day; a correction names the place of the event it undid.
function eventOn(kind: CameraEventKind, date: string, undoes?: number): EventDraft {
  return undoes === undefined ? { kind, date } : { kind, date, undoes };
}

// RIV 210's result changed: the correction undid the working retrieval of 14 October (place 1)
// and the failed retrieval of that day took its place (V8).
const CHANGED_210 = historyOf([
  ...DRAFTS_210,
  eventOn('retrieved and failed', '2026-10-14'),
  eventOn('correction', TODAY, 1),
]);

// RIV 205 repaired on 1 September, and the repair undone today.
const REPAIR_UNDONE = historyOf([
  ...DRAFTS_205,
  eventOn('repaired', '2026-09-01'),
  eventOn('correction', TODAY, 2),
]);

describe('checkDay', () => {
  it('allows the edges of the range and refuses the days beside them (E4)', () => {
    expect(checkDay('2026-06-02', '2026-06-02', '2026-10-19')).toBe(DayCheck.Allowed);
    expect(checkDay('2026-10-19', '2026-06-02', '2026-10-19')).toBe(DayCheck.Allowed);
    expect(checkDay('2026-06-01', '2026-06-02', '2026-10-19')).toBe(DayCheck.TooEarly);
    expect(checkDay('2026-10-20', '2026-06-02', '2026-10-19')).toBe(DayCheck.TooLate);
  });

  it('reads an empty or partial field as missing', () => {
    expect(checkDay('', '2026-06-02', '2026-10-19')).toBe(DayCheck.Missing);
    expect(checkDay('2026-6-2', '2026-06-02', '2026-10-19')).toBe(DayCheck.Missing);
  });

  it('agrees with the order of the calendar for every day', () => {
    const day = fc
      .date({ min: new Date('2000-01-01'), max: new Date('2099-12-31'), noInvalidDate: true })
      .map((date) => date.toISOString().slice(0, 10));
    fc.assert(
      fc.property(day, day, day, (typed, first, second) => {
        const [earliest, latest] = first <= second ? [first, second] : [second, first];
        const time = (text: string): number => Date.parse(`${text}T00:00:00Z`);
        const inside = time(typed) >= time(earliest) && time(typed) <= time(latest);
        expect(checkDay(typed, earliest, latest) === DayCheck.Allowed).toBe(inside);
      }),
    );
  });
});

describe('the events of the dialog', () => {
  it('sends the two retrievals to the visits form and asks the losses for a working date', () => {
    expect(isRetrieval('retrieved and working')).toBe(true);
    expect(isRetrieval('retrieved and failed')).toBe(true);
    expect(isRetrieval('repaired')).toBe(false);
    expect(needsLastVerifiedWorking('stolen')).toBe(true);
    expect(needsLastVerifiedWorking('not found at a visit')).toBe(true);
    expect(needsLastVerifiedWorking('written off')).toBe(false);
    expect(needsReason('withdrawn from use')).toBe(true);
    expect(needsReason('written off')).toBe(false);
  });

  it('offers no undo while only the registration stands', () => {
    const retrievalUndone = historyOf([...DRAFTS_205, eventOn('correction', TODAY, 1)]);

    expect(offersUndo(PROFILE_201)).toBe(false);
    expect(offersUndo(PROFILE_205)).toBe(true);
    expect(offersUndo({ ...PROFILE_205, events: retrievalUndone })).toBe(false);
  });

  it('keeps the undo after a change of result, and after a repair and its undo (V5, V8)', () => {
    expect(offersUndo({ ...PROFILE_210, events: CHANGED_210 })).toBe(true);
    expect(offersUndo({ ...PROFILE_205, events: REPAIR_UNDONE })).toBe(true);
  });

  it("takes the change of result from the core's answer, and drops it when the read failed", () => {
    expect(undoOfferOf(true)).toEqual({ undo: true, resultChange: true });
    expect(undoOfferOf(false)).toEqual({ undo: true, resultChange: false });
    expect(undoOfferOf(undefined)).toEqual({ undo: true, resultChange: false });
    expect(NO_UNDO).toEqual({ undo: false, resultChange: false });
  });

  it('names the event that stands in a refused undo, and none while only the registration stands', () => {
    expect(refusedUndoEvent(PROFILE_205.events)?.kind).toBe('retrieved and failed');
    expect(refusedUndoEvent(REPAIR_UNDONE)?.kind).toBe('retrieved and failed');
    expect(refusedUndoEvent(REPAIRED_AGAIN)?.date).toBe('2026-06-05');
    expect(refusedUndoEvent(PROFILE_201.events)).toBeUndefined();
    expect(refusedUndoEvent([])).toBeUndefined();
  });

  it('finds the event that the undo names by its identifier, not by its kind', () => {
    const [, , again] = REPAIRED_AGAIN;

    expect(eventWithId(PROFILE_205.events, UNDO_205.event)?.date).toBe('2026-06-02');
    expect(eventWithId(REPAIRED_AGAIN, again?.event ?? null)?.date).toBe('2026-06-05');
    expect(eventWithId(PROFILE_205.events, null)).toBeUndefined();
    expect(eventWithId(PROFILE_205.events, UNDO_205.event.replace('0205', '0999'))).toBeUndefined();
  });
});

describe('the event that stands and the day of the state', () => {
  it('takes the last event that stands, though an undone one sorts after it (UC-12 E4)', () => {
    const repaired = { ...PROFILE_205, state: 'Registered' as const, events: REPAIRED_AGAIN };

    expect(lastStanding(REPAIRED_AGAIN)?.date).toBe('2026-06-05');
    expect(stateEvent(repaired)?.kind).toBe('repaired');
    expect(stateDay(repaired)).toBe('2026-06-05');
  });

  it('tells apart two histories that differ only in the event that the correction undid', () => {
    const dated = (events: readonly { kind: string; date: string }[]): string[] =>
      events.map((event) => `${event.kind} ${event.date}`);
    const secondUndone = { ...PROFILE_205, events: checkedTwice(4) };
    const firstUndone = { ...PROFILE_205, events: checkedTwice(3) };

    expect(dated(secondUndone.events)).toEqual(dated(firstUndone.events));
    expect(stateDay(secondUndone)).toBe('2026-06-11');
    expect(stateDay(firstUndone)).toBe('2026-06-12');
  });

  it('dates a Deployed camera from its deployment, which no event records (UC-12 Update)', () => {
    expect(stateDay(PROFILE_201)).toBe(localDayOf('2026-05-15T10:00:00Z'));
    expect(localDayOf('2026-05-15T10:00:00Z')).toBe('2026-05-15');
  });

  it('keeps the deployment start after a later registration or correction (V5, V9)', () => {
    // V9: the import registers a camera placed before it; V5: an undo reopens the deployment.
    const registered = { ...PROFILE_201, events: historyOf([eventOn('registered', '2026-09-01')]) };
    const reopened = {
      ...PROFILE_201,
      events: historyOf([
        eventOn('registered', '2024-10-03'),
        eventOn('retrieved and working', '2026-09-01'),
        eventOn('correction', TODAY, 1),
      ]),
    };
    expect(stateDay(registered)).toBe('2026-05-15');
    expect(stateDay(reopened)).toBe('2026-05-15');
  });

  it('dates every other state from the event that led to it, not from a later undo', () => {
    expect(stateDay(PROFILE_205)).toBe('2026-06-02');
    expect(stateDay({ ...PROFILE_205, events: REPAIR_UNDONE })).toBe('2026-06-02');
    expect(stateEvent({ ...PROFILE_205, events: [] })).toBeUndefined();
    expect(stateDay({ ...PROFILE_205, events: [] })).toBeUndefined();
  });

  it('dates a camera back from the field from its latest retrieval, not its registration', () => {
    expect(stateEvent(PROFILE_210)?.kind).toBe('retrieved and working');
    expect(stateDay(PROFILE_210)).toBe('2026-10-14');
  });

  it('keeps the repair after the undo of a later check, and the retrieval after two undos', () => {
    // Retrieved working on 1 March, a failed check on 5 March and a repair on 8 March.
    const checked = [
      eventOn('registered', '2025-01-15'),
      eventOn('retrieved and working', '2026-03-01'),
      eventOn('fails a check before going out', '2026-03-05'),
      eventOn('repaired', '2026-03-08'),
    ];
    // Once: a second failed check on 9 March, undone on 10 March; Registered since 8 March.
    const once = {
      ...PROFILE_210,
      events: historyOf([
        ...checked,
        eventOn('fails a check before going out', '2026-03-09'),
        eventOn('correction', '2026-03-10', 4),
      ]),
    };
    // Twice: the repair undone on 9 March and the check on 10 March; Registered since 1 March.
    const twice = {
      ...PROFILE_210,
      events: historyOf([
        ...checked,
        eventOn('correction', '2026-03-09', 3),
        eventOn('correction', '2026-03-10', 2),
      ]),
    };

    expect(stateDay(once)).toBe('2026-03-08');
    expect(stateDay(twice)).toBe('2026-03-01');
  });

  it('skips an undone event on each side of the event that stands', () => {
    // A repair on 10 June and its undo, a second repair on 12 June, then a failed check on 14
    // June and its undo: Registered since 12 June.
    const repaired = {
      ...PROFILE_205,
      state: 'Registered' as const,
      events: historyOf([
        ...DRAFTS_205,
        eventOn('repaired', '2026-06-10'),
        eventOn('correction', '2026-06-11', 2),
        eventOn('repaired', '2026-06-12'),
        eventOn('fails a check before going out', '2026-06-14'),
        eventOn('correction', '2026-06-15', 5),
      ]),
    };

    expect(stateDay(repaired)).toBe('2026-06-12');
  });

  it('dates a changed result from the new retrieval, not from its correction (V8)', () => {
    const changed = { ...PROFILE_210, state: 'Faulty' as const, events: CHANGED_210 };

    expect(stateEvent(changed)?.kind).toBe('retrieved and failed');
    expect(stateDay(changed)).toBe('2026-10-14');
  });
});

describe('the rows of the events', () => {
  it('draws an arrow for each change of state, and none for the registration (UC-12 Update)', () => {
    expect(stateShownAfter('registered')).toBeUndefined();
    expect(stateShownAfter('correction')).toBeUndefined();
    expect(stateShownAfter('retrieved and failed')).toBe('Faulty');
    expect(stateShownAfter('retrieved and working')).toBe('Registered');
  });

  it('puts each deployment start among the events by its day, newest first', () => {
    const rows = historyRows(PROFILE_205).map((row) =>
      row.kind === 'event' ? row.event.kind : localDayOf(row.deployment.start),
    );

    expect(rows).toEqual([
      'retrieved and failed',
      localDayOf('2026-02-02T10:00:00Z'),
      localDayOf('2025-03-04T10:00:00Z'),
      'registered',
    ]);
  });

  it('places a same-day deployment after the registration and before its own retrieval', () => {
    const [day] = PROFILE_205.deployments.map((deployment) => localDayOf(deployment.start));
    const placed = PROFILE_205.deployments.slice(0, 1).map((deployment) => ({
      ...deployment,
      end: deployment.start,
    }));
    const events = historyOf([
      eventOn('registered', day ?? ''),
      eventOn('retrieved and working', day ?? ''),
    ]);
    const rows = historyRows({ ...PROFILE_205, events, deployments: placed }).map(
      (row) => row.kind,
    );

    expect(rows).toEqual(['event', 'deployment', 'event']);
  });

  it('puts a retrieval before the open deployment that starts the same day (UC-13 V11)', () => {
    // RIV 210 comes back working from RIV13 and goes out to RIV15 on the day of its retrieval.
    const start = '2026-10-14T12:00:00Z';
    const moved = PROFILE_210.deployments.map((deployment) => ({
      ...deployment,
      code: 'RIV15',
      start,
      end: null,
      state: 'Active' as const,
    }));
    const day = localDayOf(start);
    const events = PROFILE_210.events.map((event) =>
      event.kind === 'retrieved and working' ? { ...event, date: day } : event,
    );
    const rows = historyRows({
      ...PROFILE_210,
      state: 'Deployed',
      events,
      deployments: [...PROFILE_210.deployments, ...moved],
    }).map((row) => (row.kind === 'event' ? row.event.kind : row.deployment.code));

    expect(rows).toEqual(['RIV15', 'retrieved and working', 'RIV13', 'registered']);
  });

  it('keeps every event in the core order and every deployment once', () => {
    const rows = historyRows(PROFILE_201);

    expect(rows.filter((row) => row.kind === 'event')).toHaveLength(PROFILE_201.events.length);
    expect(rows.filter((row) => row.kind === 'deployment')).toHaveLength(
      PROFILE_201.deployments.length,
    );
    expect(rows.at(-1)).toEqual({ kind: 'event', event: PROFILE_201.events[0], undone: undefined });
  });

  it('names the event that each correction undid, and none on the other rows', () => {
    const rows = historyRows({ ...PROFILE_205, state: 'Registered', events: REPAIRED_AGAIN });
    const undone = rows.flatMap((row) =>
      row.kind === 'event' ? [`${row.event.kind} ${row.undone?.date ?? '-'}`] : [],
    );

    expect(undone).toEqual([
      'correction 2026-06-10',
      'repaired -',
      'repaired -',
      'retrieved and failed -',
      'registered -',
    ]);
  });
});

describe('the list', () => {
  it('counts each state, zero for a state that no camera has', () => {
    expect(countByState(CAMERAS)).toEqual({
      Deployed: 4,
      Registered: 2,
      Faulty: 1,
      Lost: 1,
      Retired: 0,
    });
  });

  it('narrows by text in any case, by state and by owner', () => {
    const named = (text: string, states = [] as const, owners: readonly string[] = []) =>
      filterCameras(CAMERAS, { text, states, owners }).map((camera) => camera.identifier);
    expect(named('riv 20')).toHaveLength(6);
    expect(named('browning')).toEqual(['RIV 205', 'RIV 209']);
    expect(
      filterCameras(CAMERAS, { text: '', states: ['Lost'], owners: [] }).map((c) => c.identifier),
    ).toEqual(['RIV 209']);
    expect(named('', [], ['Colegio San Telmo'])).toEqual(['RIV 207']);
  });

  it('gathers each recorded name once, in alphabetical order', () => {
    const names = recordedNames(CAMERAS);
    expect(names.makes).toEqual(['Browning', 'Bushnell', 'Reconyx']);
    expect(names.modelsOf.get('Bushnell')).toEqual(['119938C']);
    expect(names.owners).toEqual(['Colegio San Telmo', OWNER]);
  });
});

describe('a pasted list (V3)', () => {
  it('reads tabulators and semicolons, and skips lines without an identifier', () => {
    expect(
      parseRows('RIV 214\tBushnell\t119938C\n\n;Reconyx\nRIV 215;;;Colegio San Telmo\r\n'),
    ).toEqual([
      { identifier: 'RIV 214', camera_make: 'Bushnell', camera_model: '119938C', owner: null },
      { identifier: 'RIV 215', camera_make: null, camera_model: null, owner: 'Colegio San Telmo' },
    ]);
  });

  it('keeps every identifier of the lines in order', () => {
    const cell = fc.stringMatching(/^[A-Za-z0-9 ]{1,8}$/).filter((text) => text.trim() !== '');
    fc.assert(
      fc.property(fc.array(cell, { maxLength: 20 }), (identifiers) => {
        const rows = parseRows(identifiers.map((identifier) => `${identifier}\tMarca`).join('\n'));
        expect(rows.map((row) => row.identifier)).toEqual(identifiers.map((text) => text.trim()));
      }),
    );
  });

  it('lists each new name once and swaps the names she chose (E6)', () => {
    const rows = parseRows('RIV 217\tReconix\tHyperFire 2\nRIV 218\tReconix\tHyperFire 2');
    const fresh = newNamesOf(rows, recordedNames(CAMERAS));
    expect(fresh).toEqual([{ kind: 'Make', name: 'Reconix' }]);
    const chosen = withChosenNames(rows, new Map([['Make:Reconix', 'Reconyx']]));
    expect(chosen.map((row) => row.camera_make)).toEqual(['Reconyx', 'Reconyx']);
  });
});

describe('the texts', () => {
  it('joins words and counts in Spanish', () => {
    expect(joinWords(['a'])).toBe('a');
    expect(joinWords(['a', 'b', 'c'])).toBe('a, b y c');
    expect(counted(1, 'cámara', 'cámaras')).toBe('1 cámara');
    expect(counted(0, 'cámara', 'cámaras')).toBe('0 cámaras');
  });
});
