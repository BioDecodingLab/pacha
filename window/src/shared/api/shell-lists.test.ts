import { readFileSync } from 'node:fs';

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { readListChanged, ShellList } from './shell-lists.ts';

// The core's enumeration, read from its source, which is the other side of the socket's contract.
const CORE_SOURCE = readFileSync(
  new URL('../../../../src/pacha/desktop_shell/changes.py', import.meta.url),
  'utf8',
);

function coreShellLists(): readonly string[] {
  const body = /class ShellList\(StrEnum\):([\s\S]*?)\n\n\n/u.exec(CORE_SOURCE)?.[1] ?? '';
  return [...body.matchAll(/^\s+[A-Z_]+ = "([a-z_]+)"$/gmu)].map((match) => match[1] ?? '');
}

describe('ShellList', () => {
  it('names the same four lists as the core’s enumeration, in its order', () => {
    expect(Object.values(ShellList)).toEqual(coreShellLists());
  });
});

describe('readListChanged', () => {
  it.each(Object.values(ShellList))('reads the message of the list %s', (list) => {
    expect(readListChanged(JSON.stringify({ list }))).toBe(list);
  });

  it.each(['', 'notices', '[]', 'null', '{}', '{"list": 3}', '{"list": "Notices"}'])(
    'reads no list from %j',
    (text) => {
      expect(readListChanged(text)).toBeUndefined();
    },
  );

  it('never throws, whatever text arrives', () => {
    fc.assert(
      fc.property(fc.oneof(fc.string(), fc.json()), (text) => {
        const list = readListChanged(text);

        expect(list === undefined || Object.values<string>(ShellList).includes(list)).toBe(true);
      }),
    );
  });
});
