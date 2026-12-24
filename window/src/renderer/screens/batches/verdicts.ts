/**
 * The verdict on each act that a coordinator sent on a batch (UC-06 V2.2, V6.2, V8.2, V9.4,
 * V10.2).
 *
 * An act changes nothing until its record file has its time stamp (D-370), and another
 * coordinator's act may arrive first. The query of the core takes a coordinator and a batch, so
 * its answer never says which act it judges. The screen therefore compares each answer with the
 * one it read before the act, and reads on while the banner of the act is open, so that a later
 * answer can replace an earlier verdict.
 */

import { useCallback, useEffect, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi, type OperationResult } from '../../api/local-api.ts';
import type { FailedCall } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { failureText } from './calls.ts';
import { ACT_FAILURES, ACTS, DONE, EARLIER_ACTS } from './follow-texts.ts';
import { hasKnownAnswers, isWorking } from './follow-view.ts';

type Schemas = components['schemas'];
type Result = Schemas['BatchChangeResult'];

/** An act that reached the core, with what the screen needs to judge it. */
export interface SentAct {
  readonly batch: Schemas['BatchSummary'];
  /** The act, and for a change its kind, since each kind shows its own effect. */
  readonly act: 'delete' | 'cancel' | 'free' | 'discard' | Schemas['ChangeKind'];
  /** The code of the other batch of a merge or a move, which the act also names. */
  readonly partner?: string | undefined;
  /** What the core answered of the batch before the act was sent. */
  readonly before: Result;
  /** What the screen says once the act counts. */
  readonly words: (result: Result, before: Result) => string;
}

/** Where an act stands: it counts, another came first, or the core has not judged it. */
export interface Verdict {
  readonly kind: 'done' | 'refused' | 'waiting';
  readonly text: string;
  /** Set on a refusal that the screen infers, since the core names no earlier act for it. */
  readonly inferred?: true;
}

/** An act that the page still speaks of. */
export interface Followed {
  readonly sent: SentAct;
  readonly verdict: Verdict;
}

/**
 * Reads what the core says of a batch now.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param batch - The batch.
 * @returns The answer of the core, or why it gave none.
 */
export function readResult(
  api: LocalApi,
  coordinator: PersonId,
  batch: Schemas['BatchSummary']['batch'],
): Promise<OperationResult<'/annotation/get_batch_change_result'>> {
  return api.call('/annotation/get_batch_change_result', { coordinator, batch });
}

// The batch of the act, unless a split or a merge put new batches in its place.
function ownRow(sent: SentAct, result: Result): Schemas['BatchSummary'] | undefined {
  return result.batches.find((item) => item.batch === sent.batch.batch);
}

// Whether the batch is over: cancelled, deleted, or replaced by the batches of a split or a
// merge. No later cancellation, freeing, deletion or change of a batch that is over can count. A
// complete batch is not over, since no act of a coordinator ended it, and it still takes a
// discard of its answers (UC-06 V10).
function isOver(sent: SentAct, result: Result): boolean {
  const state = ownRow(sent, result)?.state;
  return state === undefined || state === 'Cancelled' || state === 'Deleted';
}

// Whether the answer shows what her kind of act does, and the reading before the act did not.
function showsItsEffect(sent: SentAct, result: Result): boolean {
  const { act, before } = sent;
  const state = ownRow(sent, result)?.state;
  switch (act) {
    // Another coordinator's split also takes the batch away, so a deletion shows its own state.
    case 'delete':
      return state === 'Deleted' && !isOver(sent, before);
    case 'cancel':
      return state === 'Cancelled' && !isOver(sent, before);
    // A split puts two batches in the place of hers, and a merge puts one.
    case 'Split':
      return state === undefined && ownRow(sent, before) !== undefined && result.batches.length > 1;
    case 'Merge':
      return (
        state === undefined && ownRow(sent, before) !== undefined && result.batches.length === 1
      );
    case 'free':
    case 'Move':
    case 'TakeOut':
      return result.sequences_freed > before.sequences_freed;
    case 'discard':
      return result.answers_discarded > before.answers_discarded;
  }
}

// Whether an annotator took or answered the batch, or the other batch of a merge or a move,
// before a deletion or a change. An assignment is no act, so the core names none for it. Only her
// own batch is read: after her deletion, another coordinator may cut its sequences again and
// assign that new batch (UC-06 V2.2, V9.4).
function isTaken(
  sent: SentAct,
  result: Result,
  assignments: readonly Schemas['AssignmentRow'][],
): boolean {
  if (sent.act === 'cancel' || sent.act === 'free' || sent.act === 'discard') {
    return false;
  }
  const theirs = assignments.filter(
    (assignment) => assignment.batch === sent.batch.code || assignment.batch === sent.partner,
  );
  const own = ownRow(sent, result);
  return (
    theirs.some(isWorking) ||
    (own !== undefined && (own.holders.length > 0 || hasKnownAnswers(own, theirs)))
  );
}

/**
 * Judges an act from what the core says of its batch now.
 *
 * The rules apply in this order:
 *
 * 1. The act is done when the core counts it and the answer shows what that kind of act does.
 * 2. It is refused when the core names an earlier act that it did not name before the act.
 * 3. It is refused when the batch is over and does not show the effect. The core keeps the
 *    verdict of a split, a merge or a move without its author, so it may count another
 *    coordinator's change as hers and never name it.
 * 4. A deletion and a change are refused when somebody holds or answered the batch.
 * 5. Otherwise the act waits for its record.
 *
 * @param sent - The act.
 * @param result - What became of the batch.
 * @param assignments - The assignments of every batch.
 * @returns The verdict with its words.
 */
export function verdictOf(
  sent: SentAct,
  result: Result,
  assignments: readonly Schemas['AssignmentRow'][],
): Verdict {
  const { code } = sent.batch;
  if (result.counted && showsItsEffect(sent, result)) {
    return { kind: 'done', text: sent.words(result, sent.before) };
  }
  if (result.earlier_act !== null && result.earlier_act !== sent.before.earlier_act) {
    return { kind: 'refused', text: DONE.refused(code, EARLIER_ACTS[result.earlier_act]) };
  }
  if (isOver(sent, result) && !isOver(sent, sent.before)) {
    return { kind: 'refused', text: DONE.over(code), inferred: true };
  }
  return isTaken(sent, result, assignments)
    ? { kind: 'refused', text: DONE.refused(code, undefined), inferred: true }
    : { kind: 'waiting', text: DONE.waiting(code) };
}

/**
 * Reads the assignments of every batch, which name their batch by its code.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @returns The assignments, or none when the core does not give them.
 */
export async function readAssignments(
  api: LocalApi,
  coordinator: PersonId,
): Promise<readonly Schemas['AssignmentRow'][]> {
  const listed = await api.call('/annotation/list_assignments', {
    coordinator,
    filter: { batch: null, person: null, state: null, period: null, read_by: 'Batch' },
  });
  return listed.outcome === CallOutcome.Done ? listed.answer : [];
}

/**
 * Words why an act on a batch did not go, in the terms of the act (UC-06 V2, V6, V9, V10).
 *
 * @param failed - The call that failed.
 * @returns The words.
 */
export function actFailure(failed: FailedCall): string {
  if (failed.outcome !== CallOutcome.Refused) {
    return failureText(failed);
  }
  switch (failed.refusal.status) {
    case 403:
      return ACT_FAILURES.role;
    case 404:
      return ACT_FAILURES.unknown;
    case 501:
      return ACT_FAILURES.notBuilt;
    case 503:
      return failureText(failed);
    // Any other refusal may come from the act's precondition: somebody took or answered the
    // batch before her (UC-06 V2.2, V9.4).
    default:
      return `${ACTS.failed} ${failureText(failed)}`;
  }
}

// The status that the local API gives when an act breaks a precondition that no exception of the
// contract names, such as a freeing without the warning of a late answer.
const UNMET_PRECONDITION = 500;

/**
 * Tells whether the core refused the act itself, rather than the person or the moment.
 *
 * @param failed - The call that failed.
 * @returns True when the act broke a precondition.
 */
export function isUnmetPrecondition(failed: FailedCall): boolean {
  return failed.outcome === CallOutcome.Refused && failed.refusal.status === UNMET_PRECONDITION;
}

// Whether the verdict of a later answer takes the place of the one shown. A waiting answer says
// nothing. A done act gives way only to a refusal that the core names: after her deletion counted,
// another coordinator may cut its sequences again, which reads like a batch that was over before
// her act. A named refusal also replaces an inferred one, which names no earlier act (UC-06 V6.2).
function replaces(later: Verdict, shown: Verdict): boolean {
  if (later.kind === 'waiting') {
    return false;
  }
  if (later.kind !== shown.kind) {
    return shown.kind !== 'done' || later.inferred !== true;
  }
  return shown.inferred === true && later.inferred !== true;
}

// Asks the core once for the verdict; undefined when it cannot say.
async function judge(
  api: LocalApi,
  coordinator: PersonId,
  sent: SentAct,
): Promise<Verdict | undefined> {
  const [read, assignments] = await Promise.all([
    readResult(api, coordinator, sent.batch.batch),
    readAssignments(api, coordinator),
  ]);
  return read.outcome === CallOutcome.Done ? verdictOf(sent, read.answer, assignments) : undefined;
}

/** The acts that the page speaks of, and the ways to add and dismiss one. */
export interface Verdicts {
  readonly followed: readonly Followed[];
  /** Grows with each act sent or judged anew, so that the list is read again. */
  readonly version: number;
  /** Judges an act that reached the core, and keeps judging it while its banner is open. */
  readonly follow: (sent: SentAct) => Promise<undefined>;
  readonly dismiss: (batch: string) => void;
}

/**
 * Follows each act until she closes its banner.
 *
 * A verdict is read on, since an answer can speak of another act than hers: a later refusal
 * takes the place of an act shown as done, and a later count the place of a refusal (UC-06 V6.2).
 *
 * @param coordinator - The person who uses PACHA, or none before she enters.
 * @param retryMs - How often to ask again.
 * @returns The acts and the ways to add and dismiss one.
 */
export function useVerdicts(coordinator: PersonId | undefined, retryMs: number): Verdicts {
  const api = useLocalApi();
  const [followed, setFollowed] = useState<readonly Followed[]>([]);
  const [version, setVersion] = useState(0);
  const follow = useCallback(
    async (sent: SentAct): Promise<undefined> => {
      if (coordinator === undefined) {
        return;
      }
      const verdict = (await judge(api, coordinator, sent)) ?? {
        kind: 'waiting' as const,
        text: DONE.unread(sent.batch.code),
      };
      setFollowed((before) => [
        ...before.filter((item) => item.sent.batch.batch !== sent.batch.batch),
        { sent, verdict },
      ]);
      setVersion((before) => before + 1);
    },
    [api, coordinator],
  );
  const dismiss = useCallback((batch: string): void => {
    setFollowed((before) => before.filter((item) => item.sent.batch.batch !== batch));
  }, []);
  useEffect(() => {
    if (coordinator === undefined || followed.length === 0) {
      return undefined;
    }
    const timer = setInterval(() => {
      for (const { sent, verdict: shown } of followed) {
        void judge(api, coordinator, sent).then((verdict) => {
          // A read that fails or cannot tell says nothing, and a verdict keeps its words.
          if (verdict === undefined || !replaces(verdict, shown)) {
            return;
          }
          // Only the act still followed takes its verdict, since she may have closed it.
          setFollowed((before) =>
            before.map((item) => (item.sent === sent ? { sent, verdict } : item)),
          );
          setVersion((before) => before + 1);
        });
      }
    }, retryMs);
    return () => {
      clearInterval(timer);
    };
  }, [api, coordinator, followed, retryMs]);
  return { followed, version, follow, dismiss };
}
