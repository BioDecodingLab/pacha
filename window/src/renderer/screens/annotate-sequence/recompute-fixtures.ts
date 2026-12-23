/**
 * The fake core of the recompute of UC-02 V16, for the tests, the stories and the journeys: a
 * night sequence whose usual run proposed nothing, and a recompute that finds one animal. Every
 * model, station and medium is invented (D-1082, C23 of D-1066).
 */

import { CallOutcome, type LocalApi, type OperationPath } from '../../api/local-api.ts';
import type { OperationInput, OperationResult } from '../../api/local-api.ts';
import type { AnnotationCore } from './fixtures.ts';
import { FIELD_IDS, required, SEQUENCE, SPECIES_CHOICES, TRACKS } from './fixtures.ts';
import { CONTENTS, MODEL, proposalsCore } from './proposal-fixtures.ts';
import type { BackgroundTask, RecomputedProposal } from './recompute.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

/** A sequence at night for which the usual run proposed nothing (UC-02 V16). */
export const NIGHT: SequenceToAnswer = { ...SEQUENCE, tracks: [], proposals: [] };

/** The animal that the recompute finds. */
export const FOUND_TRACK = required(TRACKS[0]);

// The detector's own field, «Tipo de observación», which the batch does not ask, and its value
// «animal».
const OBSERVATION_TYPE = {
  field: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600701',
  animal: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600702',
} as const;

/** What the detector proposes on a brighter copy at 0,10: an animal (recompute_proposals Q3). */
export const RECOMPUTED: RecomputedProposal = {
  proposal: {
    track: FOUND_TRACK.track,
    field: OBSERVATION_TYPE.field,
    value: OBSERVATION_TYPE.animal,
    probability: 0.61,
    models: [MODEL.first],
  },
  detection_threshold: 0.1,
  input: 'BrighterCopy',
};

/** A recomputed value on a field that the batch asks, which a row of the card offers. */
export const RECOMPUTED_SPECIES: RecomputedProposal = {
  ...RECOMPUTED,
  proposal: {
    ...RECOMPUTED.proposal,
    field: FIELD_IDS.species,
    value: required(SPECIES_CHOICES[2]).value,
  },
};

/**
 * Makes one inference task of the list of background work.
 *
 * @param state - The task's state.
 * @returns The task.
 */
export function inferenceTask(state: BackgroundTask['state']): BackgroundTask {
  return {
    task: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600601',
    kind: 'Inference',
    organisation: null,
    state,
    units_done: null,
    units_total: null,
    time_left: null,
    speed: null,
    days_left_at_limit: null,
    room_on_this_computer: null,
    result: null,
    failure: null,
    kept: null,
    listed_until: null,
    daily_reminder: false,
    waits_for_other_person: false,
    restart_reason: null,
    offered: [],
  };
}

/** How the recompute of the fake core goes. */
export interface RecomputeScript {
  /** How many reads of the tasks still say Running after the request. */
  readonly runningReads?: number;
  /** How the run ends. */
  readonly end?: BackgroundTask['state'];
  /** What the run proposes once it ends. */
  readonly found?: readonly RecomputedProposal[];
  /** The file of each medium, for a story that draws them. */
  readonly contents?: Readonly<Record<string, string>>;
}

/**
 * The fake core of NIGHT: it accepts a recompute, shows its task as Running for the scripted
 * reads and then as ended, with the proposals and the new animal.
 */
export class RecomputeCore implements LocalApi {
  readonly core: AnnotationCore;
  readonly #script: Required<RecomputeScript>;
  #reads = 0;
  #asked = false;

  /**
   * @param script - How the recompute goes.
   */
  constructor(script: RecomputeScript = {}) {
    this.#script = {
      runningReads: 1,
      end: 'Finished',
      found: [RECOMPUTED],
      contents: CONTENTS,
      ...script,
    };
    this.core = proposalsCore(this.#script.contents, NIGHT);
    const done = CallOutcome.Done;
    this.core
      .answer('/desktop_shell/list_background_tasks', { outcome: done, answer: [] })
      .answer('/models/list_recomputed_proposals', { outcome: done, answer: [] })
      .answer('/models/recompute_proposals', { outcome: done, answer: undefined });
  }

  /**
   * Records the call and moves the scripted run forward.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The set result.
   */
  async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/desktop_shell/list_background_tasks' && this.#asked) {
      this.#moveOn();
    }
    const result = await this.core.call(path, input);
    if (path === '/models/recompute_proposals' && result.outcome === CallOutcome.Done) {
      this.#asked = true;
    }
    return result;
  }

  /**
   * Adds a listener of the changed lists.
   *
   * @param listener - Receives each announced list.
   * @returns A function that removes the listener.
   */
  onListChanged(listener: Parameters<LocalApi['onListChanged']>[0]): () => void {
    return this.core.onListChanged(listener);
  }

  // The run ends once its scripted Running reads are spent.
  #moveOn(): void {
    const running = this.#reads < this.#script.runningReads;
    this.#reads += 1;
    const done = CallOutcome.Done;
    this.core.answer('/desktop_shell/list_background_tasks', {
      outcome: done,
      answer: [inferenceTask(running ? 'Running' : this.#script.end)],
    });
    if (running) {
      return;
    }
    const found = this.#script.end === 'Finished' ? this.#script.found : [];
    this.core
      .answer('/models/list_recomputed_proposals', { outcome: done, answer: [...found] })
      .answer('/annotation/list_tracks', {
        outcome: done,
        answer: found.length > 0 ? [FOUND_TRACK] : [],
      });
  }
}
