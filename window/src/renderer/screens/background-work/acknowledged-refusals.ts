/**
 * The files that do not count whose card the person has read, kept on this computer.
 *
 * The core keeps no read mark for them, since they are no notices, so the window keeps its own,
 * which never becomes a record, as a read mark does (D-992). A mark only keeps the card out of
 * the bell's dialog: the list on «Avisos» still shows the file.
 */

const KEY = 'pacha.refusals-read';

function keyOf(member: string): string {
  return `${KEY}.${member}`;
}

/**
 * Reads the files whose card the person has read.
 *
 * @param member - The person.
 * @returns Their identifiers; none when the memory is empty or does not read.
 */
export function acknowledgedRefusals(member: string): ReadonlySet<string> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(window.localStorage.getItem(keyOf(member)) ?? '[]');
  } catch {
    return new Set();
  }
  return new Set(Array.isArray(parsed) ? parsed.filter((id) => typeof id === 'string') : []);
}

/**
 * Remembers that the person read the card of one file.
 *
 * @param member - The person.
 * @param file - The file's identifier.
 * @returns Every identifier she has read, this one among them.
 */
export function acknowledgeRefusal(member: string, file: string): ReadonlySet<string> {
  const read = new Set([...acknowledgedRefusals(member), file]);
  window.localStorage.setItem(keyOf(member), JSON.stringify([...read]));
  return read;
}
