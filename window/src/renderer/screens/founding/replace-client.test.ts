import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import { needsAudience } from './founding.ts';
import {
  GOOGLE_GUIDE,
  MICROSOFT_GUIDE,
  pendingWorkOf as workOf,
  RENEWAL_ITEM as RENEWAL,
} from './founding.fixtures.ts';
import {
  consoleName,
  dayLabel,
  expiryLine,
  localDayOf,
  missingFacts,
  renewalDay,
  type ReplaceDraft,
  ReplaceFact,
  utcDayOf,
  wholeMonths,
} from './replace-client.ts';

type PendingItem = components['schemas']['PendingItem'];

const EMPTY_DRAFT: ReplaceDraft = { publishConfirmed: false, clientId: '', secret: '' };

describe('utcDayOf', () => {
  it.each([
    ['2028-12-01T00:00:00Z', '2028-12-01'],
    ['2028-12-01T00:00:00+00:00', '2028-12-01'],
    ['2028-12-01T00:00:00', '2028-12-01'],
    ['2028-12-01T23:59:59.123456Z', '2028-12-01'],
    ['2028-12-01', '2028-12-01'],
  ])('reads %s as the UTC day %s', (instant, day) => {
    expect(utcDayOf(instant)).toBe(day);
  });

  it('moves a late evening west of UTC to the next UTC day', () => {
    expect(utcDayOf('2028-11-30T22:00:00-05:00')).toBe('2028-12-01');
  });

  it('moves an early morning east of UTC to the previous UTC day', () => {
    expect(utcDayOf('2028-12-01T02:00:00+05:30')).toBe('2028-11-30');
  });

  it.each(['', 'pronto', '2028-13-45T00:00:00Z'])('gives no day for %j', (text) => {
    expect(utcDayOf(text)).toBeUndefined();
  });

  it('keeps the computer’s own time zone out of the day', () => {
    fc.assert(
      fc.property(
        fc.date({
          min: new Date('2001-01-01T00:00:00Z'),
          max: new Date('2099-12-31T23:59:59Z'),
          noInvalidDate: true,
        }),
        (moment) => {
          const day = utcDayOf(moment.toISOString());
          expect(day).toBe(moment.toISOString().slice(0, 10));
        },
      ),
    );
  });
});

describe('renewalDay', () => {
  it('gives the UTC day of the reminder among the coordinator’s items', () => {
    expect(renewalDay(workOf('coordinator', [RENEWAL]))).toBe('2028-12-01');
  });

  it('passes over the other items of the coordinator', () => {
    const other: PendingItem = { ...RENEWAL, kind: 'FoundingStepsLeft', time_limit: '2027-01-01' };
    expect(renewalDay(workOf('coordinator', [other, RENEWAL]))).toBe('2028-12-01');
  });

  it('ignores a reminder that sits under another role', () => {
    expect(renewalDay(workOf('annotator', [RENEWAL]))).toBeUndefined();
  });

  it('gives no day without the item', () => {
    expect(renewalDay(workOf('coordinator', []))).toBeUndefined();
  });

  it('gives no day when the item has no time limit', () => {
    expect(renewalDay(workOf('coordinator', [{ ...RENEWAL, time_limit: null }]))).toBeUndefined();
  });

  it('gives no day when the time limit is no moment', () => {
    expect(
      renewalDay(workOf('coordinator', [{ ...RENEWAL, time_limit: 'pronto' }])),
    ).toBeUndefined();
  });
});

describe('dayLabel', () => {
  it.each([
    ['2028-12-01', '1 dic 2028'],
    ['2030-10-02', '2 oct 2030'],
    ['2027-09-15', '15 sep 2027'],
    ['2027-01-31', '31 ene 2027'],
  ])('writes %s as «%s»', (day, label) => {
    expect(dayLabel(day)).toBe(label);
  });
});

describe('wholeMonths', () => {
  it('counts the 24 months from 2 October 2028 to 2 October 2030, as the Figma says', () => {
    expect(wholeMonths('2028-10-02', '2030-10-02')).toBe(24);
  });

  it('leaves out a month that the day has not completed', () => {
    expect(wholeMonths('2028-10-02', '2030-10-01')).toBe(23);
  });

  it('counts months across a year', () => {
    expect(wholeMonths('2028-11-15', '2029-02-15')).toBe(3);
  });

  it('gives 0 for a day under a month away', () => {
    expect(wholeMonths('2028-10-02', '2028-10-20')).toBe(0);
  });

  it('grows by 1 for each month that the expiry moves on', () => {
    fc.assert(
      fc.property(fc.integer({ min: 0, max: 120 }), (months) => {
        const year = 2028 + Math.floor((9 + months) / 12);
        const month = ((9 + months) % 12) + 1;
        const day = `${String(year)}-${String(month).padStart(2, '0')}-02`;
        expect(wholeMonths('2028-10-02', day)).toBe(months);
      }),
    );
  });
});

describe('expiryLine', () => {
  it('words the Figma’s line for a secret that expires in 24 months', () => {
    expect(expiryLine('2030-10-02', '2028-10-02')).toBe(
      'El secreto nuevo vence el 2 oct 2030, en 24 meses.',
    );
  });

  it('says «1 mes» in the singular', () => {
    expect(expiryLine('2028-11-02', '2028-10-02')).toBe(
      'El secreto nuevo vence el 2 nov 2028, en 1 mes.',
    );
  });

  it('says «menos de un mes» for a day under a month away', () => {
    expect(expiryLine('2028-10-20', '2028-10-02')).toBe(
      'El secreto nuevo vence el 20 oct 2028, en menos de un mes.',
    );
  });

  it('gives the day alone when it is today or has passed', () => {
    expect(expiryLine('2028-10-02', '2028-10-02')).toBe('El secreto nuevo vence el 2 oct 2028.');
    expect(expiryLine('2028-09-01', '2028-10-02')).toBe('El secreto nuevo vence el 1 sep 2028.');
  });
});

describe('localDayOf', () => {
  it('reads the day on the computer’s own calendar', () => {
    expect(localDayOf(new Date(2028, 9, 2, 23, 59))).toBe('2028-10-02');
    expect(localDayOf(new Date(2028, 0, 5, 0, 1))).toBe('2028-01-05');
  });
});

describe('consoleName', () => {
  it.each([
    [undefined, 'la consola'],
    ['GoogleDrive', 'Google Cloud Console'],
    ['OneDrive', 'el portal de Azure'],
  ] as const)('names the console of %s as «%s»', (storage, name) => {
    expect(consoleName(storage)).toBe(name);
  });
});

describe('missingFacts', () => {
  it('lists the storage and the kind of account when neither is chosen', () => {
    expect(missingFacts(EMPTY_DRAFT, undefined)).toEqual([
      ReplaceFact.Storage,
      ReplaceFact.AccountKind,
      ReplaceFact.ClientId,
    ]);
  });

  it('lists the kind of account alone once the storage is chosen', () => {
    expect(
      missingFacts({ ...EMPTY_DRAFT, storage: 'OneDrive', clientId: 'app' }, undefined),
    ).toEqual([ReplaceFact.AccountKind]);
  });

  it('lists the audience of a Workspace account, and only of that account', () => {
    const workspace: ReplaceDraft = {
      ...EMPTY_DRAFT,
      storage: 'GoogleDrive',
      accountKind: 'Organisation',
      clientId: 'app',
      secret: 'secreto',
    };
    expect(missingFacts(workspace, GOOGLE_GUIDE)).toEqual([
      ReplaceFact.Audience,
      ReplaceFact.Publishing,
    ]);
    expect(missingFacts({ ...workspace, audience: 'External' }, GOOGLE_GUIDE)).toEqual([
      ReplaceFact.Publishing,
    ]);
    expect(missingFacts({ ...workspace, accountKind: 'Personal' }, GOOGLE_GUIDE)).toEqual([
      ReplaceFact.Publishing,
    ]);
  });

  it('asks for the publishing only when the guide holds that step', () => {
    const google: ReplaceDraft = {
      ...EMPTY_DRAFT,
      storage: 'GoogleDrive',
      accountKind: 'Personal',
      clientId: 'app',
      secret: 'secreto',
    };
    expect(missingFacts(google, GOOGLE_GUIDE)).toEqual([ReplaceFact.Publishing]);
    expect(missingFacts({ ...google, publishConfirmed: true }, GOOGLE_GUIDE)).toEqual([]);
    expect(
      missingFacts({ ...google, storage: 'OneDrive' }, MICROSOFT_GUIDE),
      'a Microsoft guide has nothing to publish',
    ).toEqual([]);
  });

  it('treats a client identifier of spaces as missing', () => {
    const onedrive: ReplaceDraft = {
      ...EMPTY_DRAFT,
      storage: 'OneDrive',
      accountKind: 'Organisation',
      clientId: '   ',
    };
    expect(missingFacts(onedrive, MICROSOFT_GUIDE)).toEqual([ReplaceFact.ClientId]);
  });

  it.each([
    ['nothing', ''],
    ['spaces only', '   '],
  ])('lists the secret of a Google client after its identifier when she pasted %s', (_, secret) => {
    const google: ReplaceDraft = {
      ...EMPTY_DRAFT,
      storage: 'GoogleDrive',
      accountKind: 'Personal',
      publishConfirmed: true,
      secret,
    };
    expect(missingFacts(google, GOOGLE_GUIDE)).toEqual([
      ReplaceFact.ClientId,
      ReplaceFact.ClientSecret,
    ]);
  });

  it('lists nothing for a complete draft, whatever the choice', () => {
    fc.assert(
      fc.property(
        fc.constantFrom('GoogleDrive', 'OneDrive'),
        fc.constantFrom('Personal', 'Organisation'),
        fc.constantFrom('Internal', 'External'),
        fc.stringMatching(/^[a-z0-9.-]{1,20}$/u),
        (storage, accountKind, audience, clientId) => {
          const steps = storage === 'GoogleDrive' ? GOOGLE_GUIDE : MICROSOFT_GUIDE;
          const draft: ReplaceDraft = {
            storage,
            accountKind,
            ...(needsAudience(storage, accountKind) ? { audience } : {}),
            publishConfirmed: true,
            clientId,
            // Nobody verified whether Microsoft needs the secret, so a draft may lack it
            // (D-899).
            secret: storage === 'GoogleDrive' ? 'secreto' : '',
          };
          expect(missingFacts(draft, steps)).toEqual([]);
        },
      ),
    );
  });
});
