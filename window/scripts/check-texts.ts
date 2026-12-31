/**
 * Checks that every screen of the window can show its texts in English.
 *
 * Usage: `node scripts/check-texts.ts [folder]` prints each fault with its file and its line, and
 * exits with 1 when it finds one. The folder holds `src/` and `scripts/texts-waiting.json`, as
 * `window/` does, which the command reads when no folder is named.
 */

import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { textFaults, type WaitingTexts } from './text-faults.ts';

const folder = process.argv[2] ?? fileURLToPath(new URL('..', import.meta.url));
const waiting = JSON.parse(
  readFileSync(join(folder, 'scripts', 'texts-waiting.json'), 'utf8'),
) as WaitingTexts;

const sources = new Map(
  readdirSync(join(folder, 'src'), { recursive: true, encoding: 'utf8' })
    // Windows joins folders with a backslash, and the waiting list with a slash.
    .map((path) => `src/${path.replaceAll('\\', '/')}`)
    .filter((path) => /\.tsx?$/.test(path))
    .sort()
    .map((path) => [path, readFileSync(join(folder, path), 'utf8')] as const),
);

const faults = textFaults(sources, waiting);
for (const { file, line, problem } of faults) {
  console.error(`${file}:${line.toString()}: ${problem}`);
}
if (faults.length > 0) {
  const found = faults.length === 1 ? '1 fault' : `${faults.length.toString()} faults`;
  console.error(`texts:check found ${found}; docs/contributing.md shows a pair of texts.`);
  process.exit(1);
}
