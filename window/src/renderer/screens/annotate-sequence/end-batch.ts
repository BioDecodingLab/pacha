/**
 * The rules of the end of a batch that need no screen: when the question applies, what the three
 * counts say and what «Lote terminado» tells her (UC-02 V12).
 */

import type { components } from '../../../shared/api/schema.ts';
import { countLabel, sizeLabel } from '../import-card/format.ts';
import { END_TEXTS } from './end-texts.ts';

/** How many of her sequences are answered, flagged and blank, as get_answer_counts gives them. */
export type AnswerCounts = components['schemas']['AnswerCounts'];

type AssignmentState = components['schemas']['AssignmentState'];

// An assignment that was Issued or is Being worked still takes her answers, so only it may end.
// A Complete, Handed back, Reassigned or Cancelled assignment is closed, as UC-02 V19, E4, E9 and
// E13 describe, and asks nothing.
const OPEN_STATES: ReadonlySet<AssignmentState> = new Set(['Issued', 'Being worked']);

/**
 * Tells whether her assignment is still open to end.
 *
 * @param state - The state that get_assignment gives.
 * @returns True for Issued and Being worked.
 */
export function isOpen(state: AssignmentState): boolean {
  return OPEN_STATES.has(state);
}

/** One of the three tiles that show her counts. */
export interface CountTile {
  /** Which count the tile shows. */
  readonly key: 'answered' | 'flagged' | 'blank';
  /** The count, grouped by thousands. */
  readonly number: string;
  /** What the count counts, agreed with the number: «respondida» for one, «respondidas» above. */
  readonly label: string;
}

/**
 * Gives the three tiles of the question and of «Lote terminado», in the order of frame 183:17881.
 *
 * @param counts - What get_answer_counts gave.
 * @returns The tiles for answered, flagged and blank.
 */
export function countTiles(counts: AnswerCounts): readonly CountTile[] {
  return [
    {
      key: 'answered',
      number: countLabel(counts.answered),
      label: END_TEXTS.answered(counts.answered),
    },
    { key: 'flagged', number: countLabel(counts.flagged), label: END_TEXTS.flagged },
    { key: 'blank', number: countLabel(counts.blank), label: END_TEXTS.blank(counts.blank) },
  ];
}

/** What the screen knows once the batch has ended. */
export interface EndedBatch {
  /** Her counts, as the question showed them. */
  readonly counts: AnswerCounts;
  /** The batch's code, when the core knows it. */
  readonly code: string | null;
  /** Whether get_assignment confirmed the assignment Complete after the end. */
  readonly completed: boolean;
  /**
   * The bytes of media that left her computer, as get_space_freed gave them before the end, or
   * null when that read failed.
   */
  readonly freed: number | null;
}

/**
 * Writes what «Lote terminado» says under the counts: the assignment Complete, her doubts with
 * the experts and the space freed.
 *
 * Each sentence about the core's answers shows only when the screen saw that answer. A read of the
 * assignment after the end that fails, or that gives a state other than Complete, leaves out the
 * Complete assignment. A failed read of the space before the end leaves out the space freed.
 *
 * @param batch - What the screen knows of the ended batch.
 * @returns The paragraph of frame 512:91681.
 */
export function endedParagraph(batch: EndedBatch): string {
  const sentences: string[] = [];
  if (batch.completed) {
    sentences.push(END_TEXTS.completed(batch.code));
  }
  if (batch.counts.flagged > 0) {
    sentences.push(END_TEXTS.doubtsWithExperts(batch.counts.flagged));
  }
  if (batch.freed !== null) {
    sentences.push(
      batch.freed > 0 ? END_TEXTS.freed(sizeLabel(batch.freed)) : END_TEXTS.nothingToFree,
    );
  }
  return sentences.join(' ');
}
