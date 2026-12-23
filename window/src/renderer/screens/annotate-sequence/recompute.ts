/**
 * The pure rules of the recompute of one sequence: what her two settings send, which recomputed
 * proposals the card adds, what each one says of how it was made, and when the run has ended
 * (UC-02 V16).
 */

import type { components } from '../../../shared/api/schema.ts';
import { PROPOSAL_TEXTS, RECOMPUTE_TEXTS } from './proposal-texts.ts';
import type { ProposalView } from './proposals.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

type Schemas = components['schemas'];

/** A proposal that the detector made again at her request, with how it was made. */
export type RecomputedProposal = Schemas['RecomputedProposal'];

/** What recompute_proposals receives. */
export type RecomputeSettings = Schemas['RecomputeSettings'];

/** One task of the list of background work (UC-50). */
export type BackgroundTask = Schemas['BackgroundTask'];

/**
 * The position of the slider that keeps the detector's own threshold: 0,2 is the threshold that
 * the benchmark chose (D-965). No operation tells an annotator what the expert has set since, so
 * the screen sends no threshold from here and calls it «el de siempre».
 */
export const USUAL_POSITION = 0.2;

/** The lowest threshold that the slider offers. */
export const LOWEST_THRESHOLD = 0.05;

/** The distance between two thresholds of the slider. */
export const THRESHOLD_STEP = 0.01;

/** The states of a task that has ended, well or badly. */
const ENDED_STATES: ReadonlySet<BackgroundTask['state']> = new Set([
  'Finished',
  'Failed',
  'Interrupted',
  'Cancelled',
]);

/**
 * Writes the threshold at a position of the slider.
 *
 * @param position - The position of the slider.
 * @returns «el de siempre» at the usual position, and «0,10» style below it.
 */
export function thresholdLabel(position: number): string {
  return position >= USUAL_POSITION ? RECOMPUTE_TEXTS.usual : PROPOSAL_TEXTS.decimal(position);
}

/**
 * Turns her two controls into what the core receives.
 *
 * @param position - The position of the slider.
 * @param brighter - Whether she asks for the brighter copy.
 * @returns The settings, or undefined when she changed neither, since the run would then make
 *   the usual result again.
 */
export function settingsOf(position: number, brighter: boolean): RecomputeSettings | undefined {
  const threshold = position >= USUAL_POSITION ? null : position;
  return threshold === null && !brighter
    ? undefined
    : { detection_threshold: threshold, brighter_copy: brighter };
}

// One value of one field of one animal, as a key.
function valueKey(proposal: ProposalView): string {
  return JSON.stringify([proposal.track, proposal.field, proposal.value]);
}

/**
 * Says what the card writes of one recomputed proposal, as a key: two results with the same key
 * read the same, so the card lists one of them.
 *
 * @param one - The recomputed proposal.
 * @returns The key.
 */
export function lineKey(one: RecomputedProposal): string {
  const { proposal } = one;
  return JSON.stringify([
    valueKey(proposal),
    PROPOSAL_TEXTS.percent(proposal.probability),
    noteOf(one),
  ]);
}

/**
 * Says how a recomputed proposal was made (UC-02 V16.2, TC-6).
 *
 * @param one - The recomputed proposal.
 * @returns The note with its threshold and its input.
 */
export function noteOf(one: RecomputedProposal): string {
  return RECOMPUTE_TEXTS.note(PROPOSAL_TEXTS.decimal(one.detection_threshold), one.input);
}

/** A sequence with her recomputed proposals on it, and what the card lists of them. */
export interface Recomputed {
  /** The sequence, whose proposals the card offers. */
  readonly sequence: SequenceToAnswer;
  /** The results of her recomputes on its animals, people and vehicles, the earlier first. */
  readonly made: readonly RecomputedProposal[];
}

/**
 * Adds her recomputed proposals to the usual ones.
 *
 * Each result enters the list that says how it was made, also one that repeats a usual value.
 * Only a value that no usual proposal names joins the proposals that the rows offer, so a usual
 * value keeps its usual probability. A result on a track that the sequence does not hold, such
 * as one she removed, is left out.
 *
 * @param sequence - The sequence as the screen shows it.
 * @param listed - The recomputed proposals, the earlier first.
 * @returns The sequence with the added proposals, and the results to list.
 */
export function withRecomputed(
  sequence: SequenceToAnswer,
  listed: readonly RecomputedProposal[],
): Recomputed {
  const usual = new Set(sequence.proposals.map(valueKey));
  const tracks = new Set(sequence.tracks.map((track) => track.track));
  const held = listed.filter((one) => tracks.has(one.proposal.track));
  const made = [...new Map(held.map((one) => [lineKey(one), one])).values()];
  const added = made.map((one) => one.proposal).filter((one) => !usual.has(valueKey(one)));
  return {
    sequence:
      added.length === 0 ? sequence : { ...sequence, proposals: [...sequence.proposals, ...added] },
    made,
  };
}

/**
 * Says whether a run of a model has still to end.
 *
 * @param tasks - The tasks of the background list.
 * @returns Whether one of the tasks is an inference task that has not ended.
 */
export function inferenceGoes(tasks: readonly BackgroundTask[]): boolean {
  return tasks.some((task) => task.kind === 'Inference' && !ENDED_STATES.has(task.state));
}

/** What the tasks say of a recompute that she asked for. */
export type RunProgress = 'running' | 'ended' | 'failed';

/**
 * Says how far the recompute is from the tasks that appeared since she asked for it.
 *
 * The core gives her no name for the run's task, so every inference task that the list did not
 * hold before her request counts.
 *
 * @param before - The tasks that the list held before her request.
 * @param tasks - The tasks that it holds now.
 * @returns «running» while a new task is still to end, «failed» when one ended badly, and
 *   «ended» otherwise, also when no new task shows.
 */
export function progressOf(
  before: ReadonlySet<string>,
  tasks: readonly BackgroundTask[],
): RunProgress {
  const fresh = tasks.filter((task) => task.kind === 'Inference' && !before.has(task.task));
  if (inferenceGoes(fresh)) {
    return 'running';
  }
  return fresh.some((task) => task.state !== 'Finished') ? 'failed' : 'ended';
}
