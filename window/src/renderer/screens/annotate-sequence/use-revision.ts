/**
 * The state of the view that changes an earlier answer: which sequence is on view, whether she
 * only looks, answers again or has saved, and what the core says of it (UC-02 V10).
 */

import { useCallback, useState } from 'react';

import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useAnswerTo, useLoaded } from '../../api/loaded.ts';
import { type EarlierSequence, earlierSequence } from './earlier-sequence.ts';
import { failure } from './failure.ts';

/** What she does with the earlier sequence on view. */
export type RevisionStage = 'viewing' | 'answering' | 'saved';

/**
 * Why the view has no sequence to show: an address named one that she did not answer through
 * this assignment, or the sequence on view holds no answer of hers any more.
 */
export type NothingToRevise = 'not-in-batch' | 'answer-gone';

/** What the view draws: a sequence, or why it has none. */
export type EarlierRead = Loaded<EarlierSequence | NothingToRevise>;

/** Where she is among the sequences she answered through her assignment, the latest first. */
export interface Place {
  /** The position of the sequence on view, from 1. */
  readonly number: number;
  readonly count: number;
}

/** The view that changes an earlier answer, and the acts on it. */
export interface Revision {
  /** Undefined while the view is closed. */
  readonly stage: RevisionStage | undefined;
  /** Whether she has answered a sequence through this assignment, which the entry asks. */
  readonly hasAnswers: boolean;
  readonly earlier: EarlierRead;
  readonly place: Place | undefined;
  /** Opens the view on her latest answer. */
  readonly open: () => void;
  /** Moves to the sequence answered just before (1) or just after (-1) the one on view. */
  readonly step: (delta: 1 | -1) => void;
  readonly answerAgain: () => void;
  /** Leaves the new answer unsaved and shows her current one again. */
  readonly cancel: () => void;
  /** Called once her new answer is saved. */
  readonly saved: () => void;
  readonly close: () => void;
  /** Reads the sequence and the list again. */
  readonly retry: () => void;
}

// What the view holds while it is open. No `target` means her latest answer. Only an address
// can name a sequence that she never answered here.
interface Opened {
  readonly target: string | undefined;
  readonly stage: RevisionStage;
  readonly byAddress?: true;
}

async function readEarlier(
  api: LocalApi,
  annotator: string,
  assignment: string,
  sequence: string,
): Promise<Loaded<EarlierSequence>> {
  const input = { annotator, sequence };
  const [tracks, media, answer, needs, fields] = await Promise.all([
    api.call('/annotation/list_tracks', input),
    api.call('/media/list_sequence_media', { member: annotator, sequence }),
    api.call('/annotation/get_current_answer', input),
    api.call('/annotation/list_field_needs', input),
    api.call('/annotation/list_fields_to_answer', { annotator, assignment }),
  ]);
  if (tracks.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failure(tracks) };
  }
  if (media.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failure(media) };
  }
  if (answer.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failure(answer) };
  }
  if (needs.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failure(needs) };
  }
  if (fields.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failure(fields) };
  }
  return {
    kind: 'ready',
    value: earlierSequence({
      sequence,
      tracks: tracks.answer,
      media: media.answer,
      answer: answer.answer,
      needs: needs.answer,
      fields: fields.answer,
    }),
  };
}

/**
 * Follows the view that changes an earlier answer.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param version - Changes whenever the list of her answered sequences may have changed, such as
 *     after a save of the next sequence.
 * @param addressed - The sequence that an address named, which opens the view (UC-51 V3).
 * @returns The view's state and its acts.
 */
export function useRevision(
  annotator: string,
  assignment: string,
  version: string,
  addressed: string | undefined,
): Revision {
  const api = useLocalApi();
  const [opened, setOpened] = useState<Opened | undefined>(
    addressed === undefined ? undefined : { target: addressed, stage: 'viewing', byAddress: true },
  );
  const [reads, setReads] = useState(0);
  // The list stays while the view is open, so a notice that arrives never unmounts the answer
  // she is changing. While the view is closed it follows `version`, and it keeps its last state
  // meanwhile, so the entry does not blink.
  const listed = useLoaded<readonly string[]>(
    async () => {
      const result = await api.call('/annotation/list_sequences_answered_in_assignment', {
        annotator,
        assignment,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failure(result) };
    },
    `${annotator}/${assignment}/${opened === undefined ? version : 'open'}/${String(reads)}`,
  );
  const answered = listed.kind === 'ready' ? listed.value : [];
  const target = opened === undefined ? undefined : (opened.target ?? answered[0]);
  const index = target === undefined ? -1 : answered.indexOf(target);
  // Only a sequence of her list is read, so an address never shows another person's work.
  const shown = index === -1 ? undefined : target;
  const read = useAnswerTo<EarlierSequence | undefined>(
    `${annotator}/${assignment}/${shown ?? ''}/${String(reads)}`,
    async () =>
      shown === undefined
        ? { kind: 'ready', value: undefined }
        : readEarlier(api, annotator, assignment, shown),
  );
  const earlier = earlierRead(listed, read, opened?.byAddress === true, shown);
  // The top bar holds the button that opens the view, so the act stays the same between draws.
  const open = useCallback(() => {
    setOpened({ target: undefined, stage: 'viewing' });
  }, []);
  return {
    stage: opened?.stage,
    hasAnswers: answered.length > 0,
    earlier,
    place: index === -1 ? undefined : { number: index + 1, count: answered.length },
    open,
    step: (delta) => {
      const next = answered[index + delta];
      if (next !== undefined) {
        setOpened({ target: next, stage: 'viewing' });
      }
    },
    // The target stays fixed from here on, so a save that moves it to the head of the list
    // keeps it on view.
    answerAgain: () => {
      setOpened({ target: shown, stage: 'answering' });
    },
    cancel: () => {
      setOpened({ target: shown, stage: 'viewing' });
      setReads((count) => count + 1);
    },
    saved: () => {
      setOpened({ target: shown, stage: 'saved' });
    },
    close: () => {
      setOpened(undefined);
    },
    retry: () => {
      setReads((count) => count + 1);
    },
  };
}

// The list decides first: until it answers, and when it holds no such sequence, there is nothing
// of hers to read.
function earlierRead(
  listed: Loaded<readonly string[]>,
  read: Loaded<EarlierSequence | undefined>,
  byAddress: boolean,
  shown: string | undefined,
): EarlierRead {
  if (listed.kind !== 'ready') {
    return listed;
  }
  if (shown === undefined) {
    return { kind: 'ready', value: byAddress ? 'not-in-batch' : 'answer-gone' };
  }
  if (read.kind !== 'ready') {
    return read;
  }
  return read.value === undefined ? { kind: 'loading' } : { kind: 'ready', value: read.value };
}
