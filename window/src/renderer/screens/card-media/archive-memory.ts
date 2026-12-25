/**
 * What this computer keeps of the last archive that a person imported, so she finds its result
 * and its waiting cards again after she leaves the screen (D-684).
 *
 * No operation lists the archives imported, and the result of one names a waiting card only by
 * its label. This computer therefore keeps the folder of the archive, the number of cards, and
 * the label, visit and folder of each one, and keeps no photo and no coordinate.
 */

import type { components } from '../../../shared/api/schema.ts';

/** One archive import, as the window needs it to read its result again. */
export interface ArchiveJob {
  /** Tells this import from a later one of the same folder and cards. */
  readonly id: string;
  /** The folder that the import read. */
  readonly source: components['schemas']['ArchiveSource'];
  /** How many cards she confirmed. */
  readonly total: number;
  /** The visit and folder of each confirmed card by the card's label. */
  readonly cards: Readonly<Record<string, { readonly visit: string; readonly folder: string }>>;
}

const keyOf = (person: string): string => `pacha.card-media.archive.${person}`;

/**
 * Keeps the last archive import of a person.
 *
 * @param person - The coordinator.
 * @param job - The import, or undefined to keep none.
 */
export function rememberArchive(person: string, job: ArchiveJob | undefined): void {
  if (job === undefined) {
    window.localStorage.removeItem(keyOf(person));
  } else {
    window.localStorage.setItem(keyOf(person), JSON.stringify(job));
  }
}

/**
 * Gives the last archive import of a person.
 *
 * @param person - The coordinator.
 * @returns The import, or undefined when she never imported an archive on this computer.
 */
export function rememberedArchive(person: string): ArchiveJob | undefined {
  const text = window.localStorage.getItem(keyOf(person));
  return text === null ? undefined : (JSON.parse(text) as ArchiveJob);
}

/**
 * Gives back the import kept before one that turned out to copy nothing, unless the person started
 * another import since.
 *
 * @param person - The coordinator.
 * @param job - The import that copied nothing.
 * @param earlier - The import kept before it, or undefined when none was.
 */
export function restoreArchive(
  person: string,
  job: ArchiveJob,
  earlier: ArchiveJob | undefined,
): void {
  if (rememberedArchive(person)?.id === job.id) {
    rememberArchive(person, earlier);
  }
}
