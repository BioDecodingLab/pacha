/**
 * The sequence that the canvas and the panel show: the one that get_next_sequence gave, filled
 * stage by stage while this computer still prepares it, and without the animals she removed
 * (UC-02 E7 and V5). The recompute reads the tracks again through it (UC-02 V16).
 *
 * The preparation is read with get_preparation_progress. A stage that ends brings new tracks and
 * proposals, so the hook reads the sequence again, and it counts the stage as ended only once
 * that read succeeds. She therefore cannot save before the results of the last stage show
 * (UC-02 E7.2, E7.3). The hook also reports the stages as unread, so no save passes while the
 * core refuses to say how far they are, or before it has said so of a sequence with no track.
 * A core whose version has no read of the stages holds no save, or nobody could annotate.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { failure } from './failure.ts';
import { PROPOSAL_TEXTS } from './proposal-texts.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import type { TrackView } from './track-shapes.ts';

/** How far this computer has got in preparing the media of a sequence. */
export type PreparationProgress = components['schemas']['PreparationProgress'];

/** How long the hook waits before it asks again while stages are left, in milliseconds. */
export const PREPARATION_POLL_MS = 2000;

// HTTP's «Not Implemented», which the core answers for an operation that its version lacks.
const NOT_BUILT_STATUS = 501;

// One array for «nothing removed», since a new one on each render would give a new sequence on
// each render, and the answer area, which hands its marks up, would then render without end.
const NONE_REMOVED: readonly string[] = [];

/** What the hook knows beyond the sequence that get_next_sequence gave. */
interface Kept {
  readonly id: string | undefined;
  readonly updated?: SequenceToAnswer | undefined;
  readonly removed: readonly string[];
  readonly progress?: PreparationProgress | undefined;
  /**
   * Why a read of the stages failed: the core refused it, and the hook asks again, or this
   * version of PACHA lacks the read, and asking again would change nothing.
   */
  readonly failure?: 'refused' | 'unbuilt';
  /** Whether a read of the sequence gave its tracks alone, without its proposals. */
  readonly tracksOnly?: boolean;
}

/**
 * Why the stages are unread while they hold the save: the first read of a sequence with no track
 * is on its way, or the core refused it and the hook asks again.
 */
export type StagesUnread = 'asking' | 'refused';

/** What the hook gives. */
export interface ShownSequence {
  /** The sequence as the screen shows it, or null while none shows. */
  readonly shown: SequenceToAnswer | null;
  /** The stages of the preparation, once the core answers. */
  readonly progress: PreparationProgress | undefined;
  /** Whether this computer still prepares the sequence, so she cannot save it yet. */
  readonly preparing: boolean;
  /** Set while the unread stages hold the save. */
  readonly unread: StagesUnread | undefined;
  /** Whether the core may hold proposals of this sequence that the screen has not read. */
  readonly behind: boolean;
  /**
   * Removes an animal with its track and every box of it (UC-02 V5).
   *
   * @returns Why the core refused, or undefined once the animal is gone.
   */
  readonly removeAnimal: (track: string) => Promise<string | undefined>;
  /** Shows again an animal that she removed, once her undo brings it back (UC-02 V14.3). */
  readonly restoreAnimal: (track: string) => void;
  /**
   * Reads the sequence's tracks again, since a recompute can find new animals (UC-02 V16).
   *
   * @returns Whether the core gave the tracks.
   */
  readonly readTracks: () => Promise<boolean>;
  /** Shows the tracks that an act on the boxes left, and drops the proposals of the gone. */
  readonly keepTracks: (tracks: readonly TrackView[]) => void;
}

/**
 * Follows the preparation of the sequence on the canvas and her removals from it.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param sequence - The sequence that get_next_sequence gave, or null while none shows.
 * @returns The sequence to show and the act that removes an animal.
 */
export function useShownSequence(
  annotator: string,
  assignment: string,
  sequence: SequenceToAnswer | null,
): ShownSequence {
  const api = useLocalApi();
  const id = sequence?.sequence;
  const [state, setState] = useState<Kept>({ id: undefined, removed: NONE_REMOVED });
  const [tick, setTick] = useState(0);
  const askAgain = useCallback(() => {
    setTick((earlier) => earlier + 1);
  }, []);
  useListChanges(ShellList.BackgroundTasks, askAgain);
  // What the reads of the preparation have said of one sequence: the stages that had ended and
  // those left, both undefined while every read of it was refused.
  const done = useRef<{ readonly id: string; readonly stages?: number; readonly left?: number }>(
    undefined,
  );
  const kept: Kept = state.id === id ? state : { id, removed: NONE_REMOVED };
  // The sequence on the canvas, for an answer that arrives after she moved on.
  const onCanvas = useRef(id);
  useEffect(() => {
    onCanvas.current = id;
  }, [id]);

  useEffect(() => {
    if (id === undefined || sequence === null) {
      return undefined;
    }
    let current = true;
    // Each answer asks again, since the effect may have ended while the core was answering.
    const stillShown = (): boolean => current;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const keep = (change: Partial<Kept>): void => {
      setState((earlier) => ({
        ...(earlier.id === id ? earlier : { id, removed: NONE_REMOVED }),
        ...change,
      }));
    };
    // Gives false when the core refused a read, so the caller asks again.
    const refresh = async (): Promise<boolean> => {
      const next = await api.call('/annotation/get_next_sequence', { annotator, assignment });
      if (next.outcome !== CallOutcome.Done) {
        return false;
      }
      // Once she accepted a value, the core counts the sequence as answered and gives the next
      // one, so the hook then reads only the tracks of this one.
      if (next.answer?.sequence === id) {
        if (stillShown()) {
          keep({ updated: next.answer });
        }
        return true;
      }
      const tracks = await api.call('/annotation/list_tracks', { annotator, sequence: id });
      if (tracks.outcome !== CallOutcome.Done) {
        return false;
      }
      if (stillShown()) {
        setState((earlier) => ({
          ...earlier,
          updated: { ...(earlier.updated ?? sequence), tracks: tracks.answer },
          tracksOnly: true,
        }));
      }
      return true;
    };
    void (async () => {
      const result = await api.call('/media/get_preparation_progress', {
        annotator,
        sequence: id,
      });
      if (!stillShown()) {
        return;
      }
      const before = done.current?.id === id ? done.current : undefined;
      if (result.outcome === CallOutcome.Refused && result.refusal.status === NOT_BUILT_STATUS) {
        keep({ failure: 'unbuilt' });
        return;
      }
      if (result.outcome !== CallOutcome.Done) {
        // She cannot save while stages are left or unknown, so only a refused read of a prepared
        // sequence is asked no more.
        if (before?.left !== 0) {
          timer = setTimeout(askAgain, PREPARATION_POLL_MS);
        }
        if (before === undefined) {
          done.current = { id };
          keep({ failure: 'refused' });
        }
        return;
      }
      const stages = result.answer.stages.filter((stage) => stage.done).length;
      // A stage that ended brings tracks and proposals. The first answer may also be newer than
      // the sequence on screen: after a refused read, and where the sequence has no track yet.
      const newer =
        before === undefined
          ? sequence.tracks.length === 0
          : before.stages === undefined || stages > before.stages;
      if (newer && !(await refresh())) {
        if (stillShown()) {
          // While no stage count is kept, the save is held, so the footer says why.
          keep({ failure: 'refused' });
          timer = setTimeout(askAgain, PREPARATION_POLL_MS);
        }
        return;
      }
      if (!stillShown()) {
        return;
      }
      done.current = { id, stages, left: result.answer.stages_left };
      keep({ progress: result.answer });
      if (result.answer.stages_left > 0) {
        timer = setTimeout(askAgain, PREPARATION_POLL_MS);
      }
    })();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [api, annotator, assignment, id, sequence, tick, askAgain]);

  const shown = useMemo((): SequenceToAnswer | null => {
    if (sequence === null) {
      return null;
    }
    const base = kept.updated ?? sequence;
    const tracks = base.tracks.filter((track) => !kept.removed.includes(track.track));
    const present = new Set(tracks.map((track) => track.track));
    return {
      ...base,
      tracks,
      proposals: base.proposals.filter((proposal) => present.has(proposal.track)),
    };
  }, [sequence, kept.updated, kept.removed]);

  const readTracks = useCallback(async (): Promise<boolean> => {
    if (id === undefined || sequence === null) {
      return false;
    }
    const tracks = await api.call('/annotation/list_tracks', { annotator, sequence: id });
    if (tracks.outcome !== CallOutcome.Done) {
      return false;
    }
    // A late answer about a sequence that she left would replace what the hook keeps of the
    // next one, its preparation included.
    if (onCanvas.current === id) {
      setState((earlier) => {
        const mine: Kept = earlier.id === id ? earlier : { id, removed: NONE_REMOVED };
        return { ...mine, updated: { ...(mine.updated ?? sequence), tracks: tracks.answer } };
      });
    }
    return true;
  }, [api, annotator, id, sequence]);

  const keepTracks = useCallback(
    (tracks: readonly TrackView[]): void => {
      if (id === undefined || sequence === null || onCanvas.current !== id) {
        return;
      }
      setState((earlier) => {
        const mine: Kept = earlier.id === id ? earlier : { id, removed: NONE_REMOVED };
        return { ...mine, updated: { ...(mine.updated ?? sequence), tracks: [...tracks] } };
      });
    },
    [id, sequence],
  );

  const removeAnimal = async (track: string): Promise<string | undefined> => {
    if (id === undefined) {
      return undefined;
    }
    const result = await api.call('/annotation/delete_boxes', {
      annotator,
      sequence: id,
      deletion: { reach: 'WholeAnimal', track, from_frame: null, stretch: null },
    });
    if (result.outcome !== CallOutcome.Done) {
      return `${PROPOSAL_TEXTS.removeFailed} ${failure(result)}`;
    }
    const tracks = await api.call('/annotation/list_tracks', { annotator, sequence: id });
    // As above, an answer about a sequence that she left changes nothing of the next one.
    if (onCanvas.current !== id) {
      return undefined;
    }
    setState((earlier) => {
      const mine: Kept = earlier.id === id ? earlier : { id, removed: NONE_REMOVED };
      const base = mine.updated ?? sequence;
      return {
        ...mine,
        removed: [...mine.removed, track],
        ...(tracks.outcome === CallOutcome.Done && base !== null
          ? { updated: { ...base, tracks: tracks.answer } }
          : {}),
      };
    });
    return undefined;
  };

  const restoreAnimal = useCallback((track: string): void => {
    setState((earlier) => ({
      ...earlier,
      removed: earlier.removed.filter((one) => one !== track),
    }));
  }, []);

  const preparing = (kept.progress?.stages_left ?? 0) > 0;
  // The first answer takes a moment, and a sequence with tracks can be answered without waiting
  // for it. With no track, «No hay animal» would pass for a sequence where one may still come.
  let unread: StagesUnread | undefined;
  if (kept.progress === undefined && kept.failure === 'refused') {
    unread = 'refused';
  } else if (
    kept.progress === undefined &&
    kept.failure === undefined &&
    sequence?.tracks.length === 0
  ) {
    unread = 'asking';
  }

  return {
    shown,
    progress: kept.progress,
    preparing,
    unread,
    // Until the core has said how far the stages are, it may hold proposals that nobody read.
    behind: preparing || kept.progress === undefined || kept.tracksOnly === true,
    removeAnimal,
    restoreAnimal,
    readTracks,
    keepTracks,
  };
}
