/**
 * The rules of the acts that PACHA does not count and no coordinator can count, which the screen
 * «Avisos» and the bell's dialog list apart from the acts that count (UC-10 E18.1, E23.1).
 *
 * `list_refused_acts` gives one item per record, so a revoked file of 40 answers gives 40. The
 * window shows one entry for each file, author and cause, as the Figma's card of UC-10 E18
 * names the file (959:170507).
 */

import type { components } from '../../../shared/api/schema.ts';
import { calendarDayOf } from '../../text/calendar-day.ts';
import { shortKey, type WordsContext } from './notice-kinds.ts';
import {
  actNotAllowedText,
  COORDINATOR,
  momentText,
  type NoticeText,
  type RefusedFileWords,
  revokedKeyText,
  unreadableText,
} from './texts.ts';

type RefusedAct = components['schemas']['RefusedAct'];
type RefusedActReason = components['schemas']['RefusedActReason'];

/** The records of one file that do not count for one cause. */
export interface RefusedFile {
  /** Names the file, the author and the cause, the same on every read. */
  readonly id: string;
  readonly computerKey: string;
  readonly author: string;
  readonly reason: RefusedActReason;
  /** How many records, at least one. */
  readonly records: number;
  readonly arrivedAt: string;
}

const WORDS: Readonly<Record<RefusedActReason, (file: RefusedFileWords) => NoticeText>> = {
  KeyRevoked: revokedKeyText,
  ActNotAllowed: actNotAllowedText,
  Unreadable: unreadableText,
};

/**
 * Gathers the refused records by file, author and cause.
 *
 * @param acts - The acts, as the core lists them.
 * @returns One entry for each, the latest arrival first.
 */
export function refusedFiles(acts: readonly RefusedAct[]): readonly RefusedFile[] {
  const files = new Map<string, RefusedFile>();
  for (const act of acts) {
    const { computer_key: fileKey, folder, number } = act.record_file;
    const id = [fileKey, folder, number, act.author, act.reason].join('|');
    const known = files.get(id);
    files.set(id, {
      id,
      computerKey: act.computer_key,
      author: act.author,
      reason: act.reason,
      records: (known?.records ?? 0) + 1,
      arrivedAt: known?.arrivedAt ?? act.arrived_at,
    });
  }
  return [...files.values()].sort((one, other) => other.arrivedAt.localeCompare(one.arrivedAt));
}

/**
 * Words one refused file with its cause.
 *
 * @param file - The entry.
 * @param context - The present and the names of people.
 * @returns The title and the sentence.
 */
export function refusedFileWords(file: RefusedFile, context: WordsContext): NoticeText {
  const arrived = new Date(file.arrivedAt);
  return WORDS[file.reason]({
    name: context.nameOf(file.author) ?? COORDINATOR.aPerson,
    key: shortKey(file.computerKey),
    records: file.records,
    when: momentText(arrived, calendarDayOf(arrived, context.now), context.now),
  });
}
