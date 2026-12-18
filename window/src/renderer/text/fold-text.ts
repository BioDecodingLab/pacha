/**
 * How a screen compares a typed text with the texts of a list.
 *
 * The species search and the search of the models screen both ignore capitals and accents, so
 * the rule lives here, apart from either screen, and neither screen depends on the other.
 */

/**
 * Writes a text the way a search compares it: without capitals and without accents, so
 * «Águila» matches «aguila» and «Tapir» matches «TAPIR».
 *
 * @param text - Any text.
 * @returns The text in lower case, without diacritical marks.
 */
export function foldText(text: string): string {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
}
