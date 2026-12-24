/**
 * The recompute of the sequence on the canvas: it reads the proposals that the detector made
 * again for her, asks for a new run and waits until the run ends (UC-02 V16).
 *
 * The request gives no name for the run, so the hook notes the background tasks and her earlier
 * proposals before it asks, reads the list again while the run goes and then reads the
 * proposals. The proposals are hers alone, and the core keeps them, so a sequence that she
 * opens again shows them.
 *
 * A run also goes on after she leaves the sequence, and no operation links a task to a
 * sequence. So the hook reads the tasks and her proposals whenever a sequence opens and at each
 * change of the tasks, also with no request of its own to follow.
 */

import { useCallback, useEffect, useRef, useState } from 'react';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { failure } from './failure.ts';
import { RECOMPUTE_TEXTS } from './proposal-texts.ts';
import {
  inferenceGoes,
  lineKey,
  progressOf,
  type RecomputedProposal,
  type RecomputeSettings,
} from './recompute.ts';

/** How long the hook waits before it looks at the run again, in milliseconds. */
export const RECOMPUTE_POLL_MS = 2000;

/** Where the recompute that she asked for stands; «idle» while she has asked for none. */
export type RecomputeOutcome = 'idle' | 'running' | 'found' | 'nothing' | 'failed';

/** The run that she asked for and that still goes. */
interface Run {
  /** The background tasks that the list held before her request. */
  readonly before: ReadonlySet<string>;
  /** What the card could list of her earlier recomputes before her request, by lineKey. */
  readonly known: ReadonlySet<string>;
}

/** What the hook keeps of one sequence. */
interface Kept {
  readonly id: string | undefined;
  /** Undefined until the core has listed the recomputed proposals. */
  readonly listed?: readonly RecomputedProposal[] | undefined;
  /** Whether an inference task had still to end when the hook last listed the tasks. */
  readonly going?: boolean | undefined;
  readonly run?: Run | undefined;
  readonly outcome: RecomputeOutcome;
  /** Why the core refused her last request; undefined while it has refused none. */
  readonly refusal?: string | undefined;
}

// What the hook keeps of a sequence of which it has read nothing yet.
function fresh(id: string | undefined): Kept {
  return { id, outcome: 'idle' };
}

const NOTHING_LISTED: readonly RecomputedProposal[] = [];

/** What the hook gives. */
export interface Recompute {
  /** The recomputed proposals of the sequence, the earlier first. */
  readonly listed: readonly RecomputedProposal[];
  /** Where her request stands. */
  readonly outcome: RecomputeOutcome;
  /** Why the core refused her last request; undefined while it has refused none. */
  readonly refusal: string | undefined;
  /**
   * Whether the core holds recomputed proposals of the sequence, or may hold some that the
   * screen has not read.
   */
  readonly behind: boolean;
  /**
   * Asks the core to recompute the sequence.
   *
   * @returns Why the core refused, or undefined once the run goes.
   */
  readonly ask: (settings: RecomputeSettings) => Promise<string | undefined>;
}

/**
 * Follows the recompute of one sequence.
 *
 * @param annotator - The person who annotates.
 * @param sequence - The sequence on the canvas, or undefined while none shows and in a blind
 *   batch, which offers no recompute (UC-02 V17).
 * @param tracks - The tracks that the screen holds of the sequence.
 * @param readTracks - Reads the tracks again, since a recompute can find new animals; gives
 *   false when the core refused.
 * @returns The proposals, where her request stands, whether the core may hold more of them than
 *   the screen shows, and the request.
 */
export function useRecompute(
  annotator: string,
  sequence: string | undefined,
  tracks: readonly { readonly track: string }[],
  readTracks: () => Promise<boolean>,
): Recompute {
  const api = useLocalApi();
  const [state, setState] = useState<Kept>(() => fresh(undefined));
  const [tick, setTick] = useState(0);
  const look = useCallback(() => {
    setTick((earlier) => earlier + 1);
  }, []);
  useListChanges(ShellList.BackgroundTasks, look);
  const kept: Kept = state.id === sequence ? state : fresh(sequence);
  // The sequence on the canvas, for an answer that arrives after she moved on.
  const onCanvas = useRef(sequence);
  useEffect(() => {
    onCanvas.current = sequence;
  }, [sequence]);
  // Held in a ref, or each read of the tracks would start the next look at once.
  const held = useRef<ReadonlySet<string>>(new Set());
  useEffect(() => {
    held.current = new Set(tracks.map((one) => one.track));
  }, [tracks]);

  // An answer about a sequence that she left changes nothing, or it would wipe what the hook
  // keeps of the next one.
  const keep = useCallback((id: string, change: (mine: Kept) => Kept) => {
    if (onCanvas.current === id) {
      setState((earlier) => change(earlier.id === id ? earlier : fresh(id)));
    }
  }, []);

  const read = useCallback(
    (id: string) => api.call('/models/list_recomputed_proposals', { annotator, sequence: id }),
    [api, annotator],
  );

  const run = kept.run;
  // One look serves her own run and a run that the screen no longer knows of (UC-02 V16): the
  // core keeps both, and only the line of the panel needs her request.
  useEffect(() => {
    if (sequence === undefined) {
      return undefined;
    }
    let current = true;
    // Each answer asks again, since the effect may have ended while the core was answering.
    const stillShown = (): boolean => current;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const later = (): void => {
      if (stillShown()) {
        timer = setTimeout(look, RECOMPUTE_POLL_MS);
      }
    };
    void (async () => {
      // The tasks come first, so an ended run has its proposals in the list that is read next.
      const tasks = await api.call('/desktop_shell/list_background_tasks', { member: annotator });
      const result = tasks.outcome === CallOutcome.Done ? await read(sequence) : undefined;
      if (tasks.outcome !== CallOutcome.Done || result?.outcome !== CallOutcome.Done) {
        later();
        return;
      }
      const listed = result.answer;
      // The card names a result only on a track that the screen holds, so a new animal needs
      // its track first.
      const unheld = listed.some((one) => !held.current.has(one.proposal.track));
      if (unheld && !(await readTracks())) {
        later();
        return;
      }
      if (!stillShown()) {
        return;
      }
      const going = inferenceGoes(tasks.answer);
      if (run === undefined) {
        setState((earlier) => ({
          ...(earlier.id === sequence ? earlier : fresh(sequence)),
          listed,
          going,
        }));
        if (going) {
          later();
        }
        return;
      }
      // New means new on the card: a result that reads like an earlier one adds no line.
      const found = listed.some((one) => !run.known.has(lineKey(one)));
      const progress = progressOf(run.before, tasks.answer);
      if (!found && progress === 'running') {
        later();
        return;
      }
      let outcome: RecomputeOutcome = 'found';
      if (!found) {
        outcome = progress === 'failed' ? 'failed' : 'nothing';
      }
      setState({ id: sequence, listed, going, outcome });
    })();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [api, annotator, sequence, run, tick, look, read, readTracks]);

  const ask = async (settings: RecomputeSettings): Promise<string | undefined> => {
    if (sequence === undefined) {
      return undefined;
    }
    // The dialog shows the reason, and so does the panel if she closed the dialog meanwhile.
    const refuse = (reason: string): string => {
      const refusal = `${RECOMPUTE_TEXTS.refused} ${reason}`;
      keep(sequence, (mine) => ({ ...mine, refusal }));
      return refusal;
    };
    // The reason of an earlier refusal must not stand while this request travels.
    keep(sequence, (mine) => ({ ...mine, refusal: undefined }));
    const tasks = await api.call('/desktop_shell/list_background_tasks', { member: annotator });
    if (tasks.outcome !== CallOutcome.Done) {
      return refuse(failure(tasks));
    }
    // Her earlier recomputes of this sequence must not count as results of this one, so the
    // request waits for a read of them.
    const earlier = await read(sequence);
    if (earlier.outcome !== CallOutcome.Done) {
      return refuse(failure(earlier));
    }
    const result = await api.call('/models/recompute_proposals', {
      annotator,
      sequence,
      settings,
    });
    if (result.outcome !== CallOutcome.Done) {
      // The core answers 404 without a detector, its files or the photos, which the words of the
      // canvas for 404, about a batch, would not say.
      return refuse(
        result.outcome === CallOutcome.Refused && result.refusal.status === 404
          ? RECOMPUTE_TEXTS.missing
          : failure(result),
      );
    }
    keep(sequence, (mine) => ({
      ...mine,
      listed: earlier.answer,
      run: {
        before: new Set(tasks.answer.map((task) => task.task)),
        known: new Set(earlier.answer.map(lineKey)),
      },
      outcome: 'running',
    }));
    return undefined;
  };

  return {
    listed: kept.listed ?? NOTHING_LISTED,
    outcome: kept.outcome,
    refusal: kept.refusal,
    // The core writes the proposals when the run ends, and the screen reads them at its next
    // look. So her run, an inference run that may be hers and an unread list count too.
    behind:
      sequence !== undefined &&
      (kept.run !== undefined ||
        kept.listed === undefined ||
        kept.going === true ||
        kept.listed.length > 0),
    ask,
  };
}
