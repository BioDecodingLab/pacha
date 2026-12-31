/** The command `texts:check`, run on a small window of its own. */

import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import type { WaitingTexts } from './text-faults.ts';

const COMMAND = fileURLToPath(new URL('check-texts.ts', import.meta.url));
// The command loads TypeScript's compiler, which takes about a second alone and several under
// the node's load.
const COMMAND_LIMIT_MS = 30_000;

let folder: string;

beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), 'pacha-check-texts-'));
  mkdirSync(join(folder, 'src', 'home'), { recursive: true });
  mkdirSync(join(folder, 'scripts'));
});

afterEach(() => {
  rmSync(folder, { recursive: true });
});

function check(files: Readonly<Record<string, string>>, waiting: WaitingTexts) {
  writeFileSync(join(folder, 'scripts', 'texts-waiting.json'), JSON.stringify(waiting));
  Object.entries(files).forEach(([path, source]) => {
    writeFileSync(join(folder, path), source);
  });
  return spawnSync(process.execPath, [COMMAND, folder], { encoding: 'utf8' });
}

describe('texts:check', () => {
  it('fails on a component in a folder of a screen', { timeout: COMMAND_LIMIT_MS }, () => {
    const { status, stderr } = check(
      { 'src/home/Home.tsx': 'export const view = <p>Cerrar sin guardar</p>;\n' },
      { twins: [], loose: [] },
    );

    expect(stderr).toBe(
      'src/home/Home.tsx:1: the Spanish text «Cerrar sin guardar» stands outside a Spanish ' +
        'text file\ntexts:check found 1 fault; docs/contributing.md shows a pair of texts.\n',
    );
    expect(status).toBe(1);
  });

  it('passes a file that the waiting list names', { timeout: COMMAND_LIMIT_MS }, () => {
    const { status, stderr } = check(
      { 'src/home/Home.tsx': 'export const view = <p>Cerrar sin guardar</p>;\n' },
      { twins: [], loose: ['src/home/Home.tsx'] },
    );

    expect(stderr).toBe('');
    expect(status).toBe(0);
  });
});
