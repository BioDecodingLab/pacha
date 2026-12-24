/**
 * The sentence that another screen hands to the partition of «Lotes», such as «Secuencias» when
 * she partitions what she sees (UC-52 V3). The address of a screen holds no sentence, so it
 * waits here until the screen opens and takes it.
 */

import type { PartitionDraft } from './partition-view.ts';

let waiting: PartitionDraft | undefined;

/** Keeps the sentence for the partition that opens next. */
export function handOverPartition(draft: PartitionDraft): void {
  waiting = draft;
}

/** Gives the sentence that waits, if any, without taking it. */
export function waitingPartition(): PartitionDraft | undefined {
  return waiting;
}

/** Forgets the sentence, once the partition holds it. */
export function takePartition(): void {
  waiting = undefined;
}
