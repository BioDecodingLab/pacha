/** The pure rules of the review partition: its draft, its counts and its table (UC-06 V5). */

import type { components } from '../../../shared/api/schema.ts';
import {
  type LeftOutLine,
  NO_FILTERS,
  type PartitionDraft,
  type PartitionProposal,
} from './partition-view.ts';
import { LEFT_OUT_LABELS } from './texts.ts';
import { REASONS, REVIEW } from './review-texts.ts';

type Schemas = components['schemas'];

/**
 * Turns the sentence to the other kind of batch.
 *
 * The fields, the filters and the reasons of one kind mean nothing to the other, so the new
 * sentence keeps only the survey.
 *
 * @param draft - The sentence before.
 * @param kind - The kind she chose.
 * @param size - The size she used last for that kind (UC-06 main.1, V5).
 * @returns The sentence of the kind.
 */
export function draftOfKind(
  draft: PartitionDraft,
  kind: Schemas['BatchKind'],
  size: number,
): PartitionDraft {
  return {
    ...draft,
    kind,
    choice: 'Survey',
    stations: [],
    deployments: [],
    set: undefined,
    from: '',
    to: '',
    criterion: kind === 'Review' ? 'BySpeciesGroup' : 'ByCard',
    size: String(size),
    fields: [],
    filters: NO_FILTERS,
    reasons: [],
  };
}

/**
 * Counts the doubtful fields that the proposal takes, over all its batches.
 *
 * @param proposal - The proposal.
 * @returns The count.
 */
export function doubtsEntering(proposal: PartitionProposal): number {
  return proposal.batches.reduce((total, batch) => total + batch.doubtful_fields.length, 0);
}

/**
 * Lists the causes that keep doubtful fields out, as frame 237:23053 draws them.
 *
 * The filters and the coordinators' list always show. Every other cause shows only when it
 * keeps a doubt out, since most of them name sequences of an annotation request.
 *
 * @param proposal - What the core proposes.
 * @returns A line per cause.
 */
export function reviewLeftOut(proposal: PartitionProposal): readonly LeftOutLine[] {
  const countOf = (reason: Schemas['LeftOutReason']): number =>
    proposal.left_out.find((group) => group.reason === reason)?.count ?? 0;
  const others = proposal.left_out.filter(
    (group) =>
      group.count > 0 &&
      group.reason !== 'FiltersLeaveOut' &&
      group.reason !== 'OnCoordinatorsList',
  );
  return [
    { label: LEFT_OUT_LABELS.FiltersLeaveOut, count: countOf('FiltersLeaveOut') },
    ...others.map((group) => ({ label: LEFT_OUT_LABELS[group.reason], count: group.count })),
    { label: REVIEW.onList, count: countOf('OnCoordinatorsList') },
  ];
}

/**
 * Sums the doubtful fields of each species group, in the order the proposal first names it.
 *
 * @param batches - The proposed batches.
 * @returns A line such as «Aves 24 · Mamíferos 21», empty when no batch names a group.
 */
export function groupLine(batches: readonly Schemas['ProposedBatch'][]): string {
  const sums = new Map<string, number>();
  for (const batch of batches) {
    if (batch.species_group !== null) {
      const before = sums.get(batch.species_group) ?? 0;
      sums.set(batch.species_group, before + batch.doubtful_fields.length);
    }
  }
  return [...sums].map(([group, count]) => `${group} ${String(count)}`).join(' · ');
}

// What the lines of a batch read, which a proposed batch and a created one both hold.
interface Doubts {
  readonly doubtful_fields: readonly Schemas['DoubtfulFieldView'][];
}

// Counts the values in the order they first appear, as the frame lists «Especie 15 · Conteo 6».
function tally(values: readonly string[]): string {
  const counts = new Map<string, number>();
  for (const value of values) {
    counts.set(value, (counts.get(value) ?? 0) + 1);
  }
  return [...counts].map(([value, count]) => `${value} ${String(count)}`).join(' · ');
}

/**
 * Words the doubtful fields of a batch by their field.
 *
 * @param batch - The batch.
 * @param names - The fields' names.
 * @returns The line, such as «Especie 15 · Conteo 6».
 */
export function fieldLine(batch: Doubts, names: ReadonlyMap<string, string>): string {
  return tally(
    batch.doubtful_fields.map((doubt) => names.get(doubt.field) ?? doubt.field.slice(0, 8)),
  );
}

/**
 * Words the doubtful fields of a batch by the reason of their doubt.
 *
 * @param batch - The batch.
 * @returns The line, such as «Especie sensible 10».
 */
export function reasonLine(batch: Doubts): string {
  return tally(batch.doubtful_fields.map((doubt) => REASONS[doubt.reason]));
}

/**
 * Names the group of a batch, which the core leaves empty when the doubts of the batch belong to
 * several groups or to none.
 *
 * @param batch - The batch.
 * @returns The group's name, or the words that say there is no single one.
 */
export function groupName(batch: { readonly species_group: string | null }): string {
  return batch.species_group ?? REVIEW.noGroup;
}
