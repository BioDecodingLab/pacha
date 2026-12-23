import { describe, expect, it } from 'vitest';

import {
  Act,
  actsFor,
  cardIdOf,
  cardsTakenOut,
  changeOf,
  localInput,
  mediaBoundsText,
  momentOf,
  nightsOf,
  geometryOf,
  geometryValues,
  periodProblem,
  replacedSameDay,
  type RestoreConflict,
  restorePlan,
  retrievalResultOf,
  undoChange,
} from './act-view.ts';
import type { DeploymentDetail, DeploymentSummary, VisitView } from './deployment-view.ts';

const revision = (moment: string, cards: string[]): VisitView => ({
  visit: moment,
  action: 'revision',
  moment,
  camera: 'c',
  camera_on: true,
  camera_brought: null,
  cards_out: cards,
  cards_in: [],
  answers: [],
  added_by_hand: false,
  no_longer_in_epicollect: false,
  clock_found_wrong: null,
  camera_time_before_correction: null,
  changed_by: null,
  changed_at: null,
});

const page = (
  state: DeploymentDetail['state'],
  visits: VisitView[],
  rest: Partial<DeploymentDetail> = {},
): DeploymentDetail =>
  ({ state, visits, media_count: 1, no_media_reason: null, ...rest }) as DeploymentDetail;

const conflict = (fix: RestoreConflict['proposed_fix']): RestoreConflict => ({
  kind: 'PeriodOverlap',
  camera_status: null,
  conflicting_deployment: null,
  proposed_fix: fix,
});

const fix = (ended_at: string | null, new_readable_code: string | null = null) => ({
  ended_at,
  new_readable_code,
  retrieval_result: null,
});

describe('UC-13 Update: the acts that a state offers', () => {
  it('offers an end and a lost camera only while Active, and a visit by hand always', () => {
    const active = actsFor(page('Active', []));
    const ended = actsFor(page('Ended', []));

    expect(active).toEqual(['end', 'visit', 'correct', 'period', 'lost', 'surveys', 'delete']);
    expect(ended).toEqual(['visit', 'correct', 'period', 'surveys', 'delete']);
  });

  it.each([
    ['Ended', 0, null, true],
    ['Ended', 3, null, false],
    ['Ended', 0, 'Se perdió', false],
    ['Active', 0, null, false],
    ['Ingested', 0, null, false],
  ] as const)(
    'offers the reason of V5 to a %s deployment with %i media and the reason %s: %s',
    (state, media_count, no_media_reason, offered) => {
      const found = actsFor(page(state, [], { media_count, no_media_reason }));

      expect(found.includes(Act.Reason)).toBe(offered);
    },
  );

  it('offers a card problem once a visit took a card out, the oldest card first', () => {
    const found = page('Ingested', [
      revision('2026-07-02T10:00:00-05:00', ['second']),
      revision('2026-05-02T10:00:00-05:00', ['first']),
    ]);

    expect(actsFor(found)).toContain(Act.Card);
    expect(cardsTakenOut(found).map((card) => card.card)).toEqual(['first', 'second']);
  });
});

describe('UC-13: the dates of the dialogs', () => {
  it('writes a moment on the clock of the place and reads it back at the same offset', () => {
    const written = localInput('2026-10-19T03:30:00Z', -300);

    expect(written).toBe('2026-10-18T22:30');
    expect(momentOf(written, -300)).toBe('2026-10-18T22:30:00-05:00');
    expect(momentOf('', -300)).toBeNull();
  });

  it('counts the nights between the first and the last day, as the core does (D-609)', () => {
    expect(nightsOf({ start: '2026-07-06', end: '2026-07-13' })).toBe(7);
  });

  it('reads a corrected result only from a retrieval that ended the deployment (D-621)', () => {
    expect(retrievalResultOf('retrieved and working')).toBe('RetrievedWorking');
    expect(retrievalResultOf('retrieved and failed')).toBe('RetrievedFailed');
    expect(retrievalResultOf('lost')).toBeUndefined();
    expect(retrievalResultOf(null)).toBeUndefined();
  });

  it('words the media bounds that a deployment has, and no other (E6)', () => {
    const words = { first: (at: string) => `F ${at}`, last: (at: string) => `L ${at}` };

    const text = mediaBoundsText(
      { first_medium_time: null, last_confirmed_medium_time: '2026-10-08T04:51:00Z', card: null },
      -300,
      words,
    );

    expect(text).toMatch(/^L 7 oct 2026/);
  });
});

describe('UC-13 E12 and E13: what the core answered', () => {
  it('names the period that leaves the deployment before an overlap', () => {
    const check = {
      outside_deployment: false,
      overlapping_deployment: null,
      photo_count: 0,
      video_count: 0,
      nights_left_out: 1,
    };
    const other = { deployment: 'x' } as unknown as NonNullable<
      (typeof check)['overlapping_deployment']
    >;

    expect(periodProblem(check)).toBeUndefined();
    expect(periodProblem({ ...check, overlapping_deployment: other })).toBe('overlap');
    expect(
      periodProblem({ ...check, outside_deployment: true, overlapping_deployment: other }),
    ).toBe('outside');
  });

  it('proposes the earliest end and the code of the conflicts', () => {
    const plan = restorePlan([
      conflict(fix('2026-10-10T09:00:00-05:00')),
      conflict(fix('2026-10-06T15:00:00-05:00')),
      conflict(fix(null, 'CODE-2')),
    ]);

    expect(plan).toEqual({ unresolved: false, end: '2026-10-06T15:00:00-05:00', code: 'CODE-2' });
  });

  it('is unresolved when one conflict has no fix', () => {
    expect(restorePlan([conflict(fix(null, 'A')), conflict(null)]).unresolved).toBe(true);
  });

  it('splits an undo change at its first colon', () => {
    expect(undoChange('deleted_again')).toEqual({ key: 'deleted_again', value: '' });
    expect(undoChange('code_returns:A:1')).toEqual({ key: 'code_returns', value: 'A:1' });
  });

  it('keeps every field that a change does not name', () => {
    const change = changeOf({ end: '2026-10-19T10:00:00-05:00' });

    const others = Object.entries(change).filter(([name]) => name !== 'end');
    expect(others.every(([, value]) => value === null || Array.isArray(value))).toBe(true);
    expect(change.acknowledged_warnings).toEqual([]);
  });
});

describe('UC-13 V7: the detection geometry', () => {
  const measured = {
    distance: 3,
    height: 0.45,
    tilt: 10,
    heading: 270,
    angle_of_view_degrees: null,
    marked_area_square_metres: 2.5,
  };

  it('writes the measures as the fields hold them and reads them back', () => {
    const fields = geometryValues(measured);

    expect(fields).toMatchObject({ height: '0,45', angle: '', area: '2,5' });
    expect(geometryOf(fields)).toEqual(measured);
  });

  it.each(['distance', 'height', 'tilt', 'heading'] as const)('needs the %s', (field) => {
    expect(geometryOf({ ...geometryValues(measured), [field]: '' })).toBeUndefined();
  });

  it.each(['angle', 'area'] as const)('refuses a %s that is no number', (field) => {
    expect(geometryOf({ ...geometryValues(measured), [field]: 'x' })).toBeUndefined();
  });
});

describe('UC-13 V17: which deletion replaced another camera', () => {
  const placed = page('Active', [], {
    camera: 'new',
    station: 'here',
    utc_offset: '-PT5H',
    start: '2026-10-07T02:00:00Z',
  });
  const replaced = { camera: 'old', station: 'here', end: '2026-10-06T14:00:00Z' };
  const found = (changes: Partial<typeof replaced>): boolean =>
    replacedSameDay(placed, { ...replaced, ...changes } as DeploymentSummary);

  it('takes the same day at the place, another camera and the same station', () => {
    expect(found({})).toBe(true);
  });

  it.each([
    [{ camera: 'new' }],
    [{ station: 'there' }],
    [{ end: '2026-10-05T14:00:00Z' }],
    [{ end: null }],
  ])('refuses %o', (changes) => {
    expect(found(changes as Partial<typeof replaced>)).toBe(false);
  });
});

describe('UC-13 V11: a card typed by its label', () => {
  // The value that `shared_kernel.records.card_named('ST04_R4')` gives in the core.
  it('takes the identifier that the import of that card folder takes', async () => {
    await expect(cardIdOf('ST04_R4')).resolves.toBe('d77860f5-c324-5a4d-8a3c-526d478afac6');
  });
});
