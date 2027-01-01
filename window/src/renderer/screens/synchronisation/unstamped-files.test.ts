import { describe, expect, it } from 'vitest';

import { aStampNotice, OTHER_KEY, SEEN_AT } from './fixtures.ts';
import { unstampedFilesOf } from './unstamped-files.ts';

describe('unstampedFilesOf', () => {
  it('reads the computer, the number and the moment of each file of the notices (E11)', () => {
    expect(unstampedFilesOf([aStampNotice(3), aStampNotice(10_000)])).toEqual([
      { computer: OTHER_KEY, number: 3, seenAt: SEEN_AT },
      { computer: OTHER_KEY, number: 10_000, seenAt: SEEN_AT },
    ]);
  });

  it.each([
    ['one that she read', { read: true }],
    ['one of another kind', { kind: 'ClockOff' as const }],
    ['one with no text', { text: null }],
    ['one whose text is no JSON', { text: 'not JSON' }],
    ['one with no file', { text: JSON.stringify({ since: SEEN_AT.toISOString() }) }],
    [
      'one with no time',
      { text: JSON.stringify({ file: `shared/records/a-${OTHER_KEY}-0003.jsonl` }) },
    ],
    [
      'one whose time is no date',
      { text: JSON.stringify({ file: `a-${OTHER_KEY}-0003.jsonl`, since: 'yesterday' }) },
    ],
    [
      'one whose file is not a record file',
      {
        text: JSON.stringify({
          file: `shared/records/a-${OTHER_KEY}-0003.jsonl.tmp`,
          since: SEEN_AT.toISOString(),
        }),
      },
    ],
  ])('takes no file from %s', (_case, fields) => {
    expect(unstampedFilesOf([aStampNotice(3, fields)])).toEqual([]);
  });
});
