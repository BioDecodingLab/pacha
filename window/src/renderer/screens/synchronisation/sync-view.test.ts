import { describe, expect, it } from 'vitest';

import { anAssignment, aReport, aStatus } from './fixtures.ts';
import {
  batchCodesOf,
  canRequest,
  fieldChangesOf,
  isFailure,
  mayListAssignments,
  mayReadOutbox,
  offersNewKey,
  offersRecordsOnly,
  requestIsPrimary,
  secondsOf,
  Standing,
  standingOf,
} from './sync-view.ts';

describe('standingOf', () => {
  it('knows nothing before the core answers, whatever the status says', () => {
    expect(standingOf(false, aStatus('Succeeded', 0))).toBe(Standing.Unknown);
    expect(standingOf(false, undefined)).toBe(Standing.Unknown);
  });

  it('says that no exchange ended when the core answered with no status', () => {
    expect(standingOf(true, undefined)).toBe(Standing.Never);
  });

  it.each([
    ['NotConnected', Standing.Offline],
    ['StoppedHalfway', Standing.StoppedHalfway],
    ['StoreRefused', Standing.StoreRefused],
    ['StoreFull', Standing.StoreFull],
    ['NewKeyNeeded', Standing.NewKeyNeeded],
  ] as const)('maps the outcome %s to %s, with records waiting or not', (outcome, standing) => {
    expect(standingOf(true, aStatus(outcome, 0))).toBe(standing);
    expect(standingOf(true, aStatus(outcome, 5))).toBe(standing);
  });

  it('tells a success with an empty outbox from one with records waiting', () => {
    expect(standingOf(true, aStatus('Succeeded', 0))).toBe(Standing.Synchronised);
    expect(standingOf(true, aStatus('Succeeded', 1))).toBe(Standing.Waiting);
  });
});

describe('what each standing offers the dialog', () => {
  const ALL = Object.values(Standing);

  it('shows the failure layout for the five failures and no other standing', () => {
    expect(ALL.filter((standing) => isFailure(standing))).toEqual([
      Standing.Offline,
      Standing.StoreFull,
      Standing.StoreRefused,
      Standing.StoppedHalfway,
      Standing.NewKeyNeeded,
    ]);
  });

  it('offers a request except while the core is unknown or waits for a new key', () => {
    expect(ALL.filter((standing) => !canRequest(standing, false))).toEqual([
      Standing.Unknown,
      Standing.NewKeyNeeded,
    ]);
  });

  it('offers the records-only switch before and after a success, never in a failure', () => {
    expect(ALL.filter((standing) => offersRecordsOnly(standing))).toEqual([
      Standing.Never,
      Standing.Synchronised,
      Standing.Waiting,
    ]);
  });

  it('offers the request, and no second key, once the window made the new key (E12)', () => {
    expect(canRequest(Standing.NewKeyNeeded, true)).toBe(true);
    expect(canRequest(Standing.Unknown, true)).toBe(false);
    expect(offersNewKey(Standing.NewKeyNeeded, true)).toBe(false);
  });

  it('offers a new key only while the core waits for one (E12)', () => {
    expect(ALL.filter((standing) => offersNewKey(standing, false))).toEqual([
      Standing.NewKeyNeeded,
    ]);
  });

  it('draws the request amber after a plain success and soft in a failure or an exception', () => {
    expect(requestIsPrimary(Standing.Synchronised, false)).toBe(true);
    expect(requestIsPrimary(Standing.Never, false)).toBe(true);
    expect(requestIsPrimary(Standing.Offline, false)).toBe(false);
    expect(requestIsPrimary(Standing.StoreFull, false)).toBe(false);
    expect(requestIsPrimary(Standing.Synchronised, true)).toBe(false);
    expect(requestIsPrimary(Standing.Waiting, true)).toBe(false);
    expect(requestIsPrimary(Standing.NewKeyNeeded, false)).toBe(true);
  });
});

describe('mayReadOutbox', () => {
  it.each([['annotator'], ['expert'], ['specialist']] as const)(
    'admits the role «%s», which the role matrix admits to the outbox summary',
    (role) => {
      expect(mayReadOutbox([role])).toBe(true);
    },
  );

  it.each([['coordinator'], ['ML practitioner']] as const)(
    'refuses the role «%s», which the role matrix refuses',
    (role) => {
      expect(mayReadOutbox([role])).toBe(false);
    },
  );

  it('refuses a person with no role', () => {
    expect(mayReadOutbox([])).toBe(false);
  });

  it('admits a person who holds one admitted role among others', () => {
    expect(mayReadOutbox(['coordinator', 'expert'])).toBe(true);
    expect(mayReadOutbox(['ML practitioner', 'coordinator', 'specialist'])).toBe(true);
  });
});

describe('mayListAssignments', () => {
  it.each([['annotator'], ['expert'], ['specialist'], ['coordinator']] as const)(
    'admits the role «%s», which the role matrix admits to the open assignments',
    (role) => {
      expect(mayListAssignments(['ML practitioner', role])).toBe(true);
    },
  );

  it('refuses a person with no role that the role matrix admits', () => {
    expect(mayListAssignments(['ML practitioner'])).toBe(false);
  });
});

describe('batchCodesOf', () => {
  it('maps each batch to its code and leaves out one without a code', () => {
    const coded = anAssignment('one', 'RIV25-1002-7f3a');

    expect([...batchCodesOf([coded, anAssignment('two', null)])]).toEqual([
      ['one', 'RIV25-1002-7f3a'],
    ]);
  });
});

describe('secondsOf', () => {
  it.each([
    ['PT0S', 0],
    ['PT45S', 45],
    ['PT15M', 900],
    ['PT1H5M', 3900],
    ['P1DT2H', 93_600],
    ['P2D', 172_800],
    ['PT1.5S', 1.5],
  ])('reads %s as %s seconds', (text, seconds) => {
    expect(secondsOf(text)).toBe(seconds);
  });

  it.each(['', 'P', 'PT', 'P1DT', '1H', 'PT1X', 'pt1h'])('reads «%s» as no duration', (text) => {
    expect(secondsOf(text)).toBeUndefined();
  });
});

describe('fieldChangesOf', () => {
  it('counts the fields that became Final apart from those that changed otherwise', () => {
    const change = aReport().fields_changed[0];
    if (change === undefined) {
      throw new Error('The fixture holds a changed field.');
    }
    const report = aReport({
      fields_changed: [change, { ...change, state: 'Open' }, { ...change, state: 'Unannotated' }],
    });

    expect(fieldChangesOf(report)).toEqual({ final: 1, other: 2 });
    expect(fieldChangesOf(aReport({ fields_changed: [] }))).toEqual({ final: 0, other: 0 });
  });
});
