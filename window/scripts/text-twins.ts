/**
 * The Vite plugin that shows each screen text in the language of the page.
 *
 * PACHA ships in Spanish and English (D-466). The Spanish texts of a screen stand in a text
 * file, such as `home/texts.ts`, and their English twin stands beside it, in `home/texts.en.ts`.
 * When a module imports a text file that has a twin, the plugin answers with a small module
 * that imports both and exports, for each name, the text in the language that
 * `src/renderer/language.ts` reads from the address. One build and one Storybook therefore hold
 * both languages, and no component knows of the twins (ADR-0046).
 *
 * The scripts of Node and the specs of Playwright import a text file without Vite, so they read
 * the Spanish texts.
 */

import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { normalizePath, type Plugin } from 'vite';

import { exportedTexts, isTextFile, parse, twinOf } from './text-files.ts';

// Vite and its other plugins leave a module alone whose name starts with a null character.
const PAIR = '\0text-twins:';
// The Spanish file of a pair has an address of its own, because its plain address names the pair.
// The cache of vitest asks for a module by its address alone, without the module that imports it,
// so one address that named both would let a pair import itself.
const SPANISH = '?spanish';
const LANGUAGE_FILE = normalizePath(
  fileURLToPath(new URL('../src/renderer/language.ts', import.meta.url)),
);

/**
 * Makes the plugin.
 *
 * @returns A plugin that runs before Vite reads a file, for a build, the development server,
 *   vitest and Storybook alike.
 */
export function textTwins(): Plugin {
  return {
    name: 'pacha-text-twins',
    enforce: 'pre',

    async resolveId(source, importer, options) {
      // An import may leave out the ending of the file.
      const named = source.endsWith('.ts') ? source : `${source}.ts`;
      if (!isTextFile(named)) {
        return null;
      }
      const file = await this.resolve(source, importer, { ...options, skipSelf: true });
      if (file === null || !existsSync(twinOf(file.id))) {
        return null;
      }
      // A twin may take from its own Spanish file a value that has no language, such as a list of
      // codes. The pair would import the twin again, which has no value yet at that moment.
      return importer === twinOf(file.id) ? `${file.id}${SPANISH}` : `${PAIR}${file.id}`;
    },

    load(id) {
      return id.startsWith(PAIR) ? pairOf(id.slice(PAIR.length)) : null;
    },

    // The pair lists the names of its Spanish file, and Vite would keep the old list after an
    // edit, since the pair itself has no file that changed.
    hotUpdate({ file, modules }) {
      const pair = this.environment.moduleGraph.getModuleById(`${PAIR}${file}`);
      return pair === undefined ? undefined : [...modules, pair];
    },
  };
}

// The module that stands in for a text file with a twin. No text file can export a name with a
// dollar sign by accident, so the module's own names never meet a text's.
function pairOf(textFile: string): string {
  const names = exportedTexts(parse(textFile, readFileSync(textFile, 'utf8'))).map(
    (text) => text.name,
  );
  return [
    `import * as $spanish from ${JSON.stringify(`${textFile}${SPANISH}`)};`,
    `import * as $english from ${JSON.stringify(twinOf(textFile))};`,
    `import { PAGE_LANGUAGE as $language } from ${JSON.stringify(LANGUAGE_FILE)};`,
    "const $texts = $language === 'English' ? $english : $spanish;",
    ...names.map((name) => `export const ${name} = $texts.${name};`),
  ].join('\n');
}
