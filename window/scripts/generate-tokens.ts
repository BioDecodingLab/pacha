/**
 * Writes `src/renderer/styles/tokens.css` from `design/tokens.json`, or checks that it is current.
 *
 * Usage: `node scripts/generate-tokens.ts` writes the style sheet; `--check` exits with 1 when the
 * committed style sheet differs from a fresh one, so a hand edit or a stale copy fails the checks.
 */

import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { type DesignTokens, tokensStyleSheet } from './tokens.ts';

const tokensPath = fileURLToPath(new URL('../design/tokens.json', import.meta.url));
const styleSheetPath = fileURLToPath(new URL('../src/renderer/styles/tokens.css', import.meta.url));

const tokens = JSON.parse(readFileSync(tokensPath, 'utf8')) as DesignTokens;
const fresh = tokensStyleSheet(tokens);

if (process.argv.includes('--check')) {
  if (readFileSync(styleSheetPath, 'utf8') !== fresh) {
    console.error('tokens.css differs from design/tokens.json; run `npm run tokens`.');
    process.exit(1);
  }
} else {
  writeFileSync(styleSheetPath, fresh);
}
