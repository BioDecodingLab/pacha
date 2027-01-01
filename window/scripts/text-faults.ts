/**
 * Everything that keeps a screen of the window from showing its texts in English (D-466).
 *
 * The check covers the pairs of text files, and the Spanish that stands outside them. A waiting
 * list excuses what main held when the check came, so each screen can follow in a task of its
 * own (ADR-0046).
 */

import { isTextFile, isTwin, parse, textFileOf, twinOf } from './text-files.ts';
import { looseTexts } from './loose-texts.ts';
import { spanishTaken } from './taken-spanish.ts';
import { faultAt, type TextFault, twinDifferences } from './twin-differences.ts';

/** The files of the window that the check excuses, by their paths relative to `window/`. */
export interface WaitingTexts {
  /** The text files that may lack a twin. A twin that exists is compared all the same. */
  readonly twins: readonly string[];
  /** The files that may hold Spanish texts and fixed Spanish locales of their own. */
  readonly loose: readonly string[];
}

// Tests, stories and fixtures never reach a person, and the pictures of the stories show Spanish.
const NEVER_SHIPS = /(?:\.test|\.stories|fixtures)\.tsx?$|testing\//;
// language.ts names the Spanish locales that a call may ask for.
const LANGUAGE_FILE = 'src/renderer/language.ts';
// The main process has no page, so this file holds both languages side by side and takes no
// twin. Its type asks for each text in each language, so tsc refuses a missing one (ADR-0046).
const BOTH_LANGUAGES_FILE = 'src/main/texts.ts';

/**
 * Finds the faults of the window's texts.
 *
 * @param sources - The text of each file of `src/`, by its path relative to `window/`.
 * @param waiting - The files that the check excuses. An entry excuses its own case alone.
 * @returns The faults, file by file.
 */
export function textFaults(
  sources: ReadonlyMap<string, string>,
  waiting: WaitingTexts,
): readonly TextFault[] {
  return [...sources].flatMap(([path, source]) => {
    if (NEVER_SHIPS.test(path) || path === BOTH_LANGUAGES_FILE) {
      return [];
    }
    if (isTextFile(path)) {
      return pairFaults(path, source, sources.get(twinOf(path)), waiting);
    }
    const isAlone = isTwin(path) && !sources.has(textFileOf(path));
    return [
      ...(isAlone ? [faultAt(parse(path, source), `${textFileOf(path)} does not exist`)] : []),
      ...(path === LANGUAGE_FILE || waiting.loose.includes(path) ? [] : looseTexts(path, source)),
    ];
  });
}

function pairFaults(
  path: string,
  source: string,
  twin: string | undefined,
  waiting: WaitingTexts,
): readonly TextFault[] {
  const spanish = parse(path, source);
  if (twin !== undefined) {
    const english = parse(twinOf(path), twin);
    return [...twinDifferences(spanish, english), ...spanishTaken(spanish, english)];
  }
  return waiting.twins.includes(path)
    ? []
    : [faultAt(spanish, `the texts have no English; write their twin ${twinOf(path)}`)];
}
