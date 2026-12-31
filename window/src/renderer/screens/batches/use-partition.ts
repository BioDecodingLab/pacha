/**
 * The life of one partition request (UC-06): the lock on the level she asks for, the proposal,
 * her adjustments, and the acceptance.
 *
 * The screen proposes by itself once the sentence is whole, as the Figma draws no button for
 * it. The calls run one after another, so that a lock of an older sentence is always released
 * before a newer one is taken.
 */

import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { newRecordId } from '../../api/record-id.ts';
import type { components } from '../../../shared/api/schema.ts';
import { failureText } from './calls.ts';
import {
  hasLapsed,
  type PartitionProposal,
  type PartitionRequest,
  type PartitionScope,
  type ProposalChange,
  proposalChange,
  sameBatches,
  withBlind,
} from './partition-view.ts';
import { NOTICES } from './texts.ts';

type Schemas = components['schemas'];

/** How the screen keeps her lock, which the stories and tests set. */
export interface LockTiming {
  /** How often her computer marks the lock alive and reads the others' locks (D-535). */
  readonly heartbeatMs: number;
  /** The present, in milliseconds. */
  readonly clock: () => number;
}

/** The timing that the application uses: every 5 seconds, by the computer's clock. */
export const LOCK_TIMING: LockTiming = { heartbeatMs: 5000, clock: () => Date.now() };

/** Where the request stands. */
export type PartitionState =
  | { readonly kind: 'idle' }
  | { readonly kind: 'proposing' }
  | { readonly kind: 'locked-out'; readonly conflict: Schemas['LockConflict'] | undefined }
  | { readonly kind: 'failed'; readonly message: string }
  | {
      readonly kind: 'proposed';
      /** The number of the sentence that this proposal answers. */
      readonly turn: number;
      readonly request: PartitionRequest;
      readonly proposal: PartitionProposal;
      /** The proposal as the core first cut it, which a new one after a lapse is compared with. */
      readonly original: PartitionProposal;
      /** Whether she has changed the proposal since the core cut it. */
      readonly edited: boolean;
      /** The reads of E2 and E5 that failed, so that the screen says which list is missing. */
      readonly heldUnread: boolean;
      readonly unverifiedUnread: boolean;
      /** The sequences that open batches hold, which the new batches leave out (UC-06 E2). */
      readonly held: Schemas['HeldSequences'] | undefined;
      /** The media that keep a sequence out until she repairs them (UC-06 E5). */
      readonly unverified: readonly Schemas['UnverifiedSequence'][];
    }
  | {
      readonly kind: 'created';
      readonly result: Schemas['BatchChangeResult'];
      readonly batches: readonly Schemas['BatchSummary'][];
    };

/** What cost her the proposal that PACHA then made again (UC-06 E6). */
export const Loss = {
  /** Her lock lapsed, and the screen saw no other coordinator on the level. */
  Lapsed: 'Lapsed',
  /** Her lock lapsed, and another coordinator held the level before PACHA got it back. */
  LapsedAndTaken: 'LapsedAndTaken',
  /** Another coordinator held the level while her lock was alive (UC-06 main.2). */
  Taken: 'Taken',
} as const;
export type Loss = (typeof Loss)[keyof typeof Loss];

/** What the screen says about the last act. */
export type PartitionNotice =
  /** An adjustment or an acceptance that the core refused, or a result it could not show. */
  | { readonly kind: 'refused'; readonly message: string }
  /** Her lock lapsed and no batch was created (UC-06 E6). */
  | {
      readonly kind: 'lapsed';
      /** When the core last marked the lock alive. */
      readonly since: number;
      /** When she pressed the acceptance, or undefined when a heartbeat found the lapse. */
      readonly acceptedAt: number | undefined;
    }
  /** PACHA made the proposal anew after she lost her lock (UC-06 E6.2). */
  | {
      readonly kind: 'proposed-again';
      readonly loss: Loss;
      /** The level of the new proposal, which the banner names. */
      readonly scope: PartitionScope;
      readonly change: ProposalChange;
      /** Whether her changes of the old proposal are gone. */
      readonly lostChanges: boolean;
      /** Whether PACHA holds the level again, which it does not when nothing can enter. */
      readonly reserved: boolean;
    };

/** What became of an adjustment: applied, waiting for her warning, or refused. */
export type AdjustOutcome = 'changed' | 'unchanged' | 'failed';

/** The request's state and the acts that the screen offers on it. */
export interface Partition {
  readonly state: PartitionState;
  /** What happened to the last act, such as a lock that lapsed, or none. */
  readonly notice: PartitionNotice | undefined;
  readonly accepting: boolean;
  /** When the core last marked her lock alive. */
  readonly markedAt: number;
  readonly adjust: (adjustment: Schemas['ProposalAdjustment']) => Promise<AdjustOutcome>;
  readonly setBlind: (key: string, blind: boolean) => void;
  readonly accept: () => Promise<void>;
  /** Asks again for the same sentence, after a failure or another's lock (UC-06 E3). */
  readonly retry: () => void;
}

interface HeldLock {
  readonly id: string;
  readonly scope: PartitionScope;
}

/**
 * Gives the name of the domain exception that a refusal carries, if it carries one.
 *
 * @param result - A call's result.
 * @returns Such as «PartitionLockLapsed», or undefined.
 */
export function exceptionOf(result: {
  readonly outcome: string;
  readonly refusal?: { readonly body?: unknown };
}): string | undefined {
  const body = result.refusal?.body;
  return typeof body === 'object' && body !== null && 'exception' in body
    ? String(body.exception)
    : undefined;
}

async function release(api: LocalApi, coordinator: PersonId, lock: HeldLock): Promise<void> {
  // A lock that cannot be removed now lapses by itself after 10 minutes (D-904).
  await api.call('/annotation/abandon_partition', { coordinator, lock: lock.id });
}

/**
 * Keeps one partition request from the sentence to the created batches.
 *
 * @param coordinator - The person who uses PACHA.
 * @param request - The request of the whole sentence, or undefined while it is not whole.
 * @param timing - How often the lock is marked, and the clock.
 * @returns The state and the acts.
 */
export function usePartition(
  coordinator: PersonId,
  request: PartitionRequest | undefined,
  timing: LockTiming,
): Partition {
  const api = useLocalApi();
  const [state, setState] = useState<PartitionState>({ kind: 'idle' });
  const [notice, setNotice] = useState<PartitionNotice>();
  const [accepting, setAccepting] = useState(false);
  const [markedAt, setMarkedAt] = useState(timing.clock);
  const lock = useRef<HeldLock | undefined>(undefined);
  const lastMark = useRef(markedAt);
  // The state as the queued tasks read it, which can be newer than that of the last render.
  const shown = useRef<PartitionState>(state);
  // How many adjustments the core has refused, so that an acceptance that she pressed after
  // one of them does not send the proposal without it.
  const refusals = useRef(0);
  // The proposal that her lost lock kept, until PACHA has made it again. Whichever request
  // brings the new one, hers or PACHA's own, then says what changed (UC-06 E6).
  const kept = useRef<{
    readonly original: PartitionProposal;
    readonly edited: boolean;
    readonly loss: Loss;
  }>(undefined);
  const queue = useRef<Promise<void>>(Promise.resolve());
  // Each new sentence raises the number, so that a queued request of an older one is skipped
  // and its proposal is never accepted.
  const latest = useRef(0);

  const enqueue = useCallback((task: () => Promise<void> | void): void => {
    queue.current = queue.current.then(task, task);
  }, []);

  const show = useCallback((next: PartitionState): void => {
    shown.current = next;
    setState(next);
  }, []);

  const mark = (): void => {
    lastMark.current = timing.clock();
    setMarkedAt(lastMark.current);
  };

  const keep = (lost: PartitionState, loss: Loss): void => {
    if (lost.kind === 'proposed') {
      kept.current = { original: lost.original, edited: lost.edited, loss };
    }
  };

  const dropLock = useCallback(async (): Promise<void> => {
    const held = lock.current;
    lock.current = undefined;
    if (held !== undefined) {
      await release(api, coordinator, held);
    }
  }, [api, coordinator]);

  const lockOut = async (scope: PartitionScope): Promise<void> => {
    lock.current = undefined;
    // The next proposal must not say that nobody touched the level (UC-06 E6.1).
    if (kept.current?.loss === Loss.Lapsed) {
      kept.current = { ...kept.current, loss: Loss.LapsedAndTaken };
    }
    // A notice about the proposal that she had would contradict the banner of the other's lock.
    setNotice((last) => (last?.kind === 'lapsed' ? last : undefined));
    const conflict = await api.call('/annotation/get_lock_conflict', { coordinator, scope });
    show({
      kind: 'locked-out',
      conflict: conflict.outcome === CallOutcome.Done ? conflict.answer : undefined,
    });
  };

  const propose = async (wanted: PartitionRequest, turn: number): Promise<void> => {
    if (turn !== latest.current) {
      return;
    }
    show({ kind: 'proposing' });
    const { scope } = wanted;
    // A lapsed lock is left behind, since its identifier would revive it (UC-06 E6).
    if (lock.current !== undefined && hasLapsed(lastMark.current, timing.clock())) {
      lock.current = undefined;
    }
    if (JSON.stringify(lock.current?.scope) !== JSON.stringify(scope)) {
      await dropLock();
    }
    // Locking again with the same identifier only marks the lock alive.
    const held = lock.current ?? { id: newRecordId(), scope };
    lock.current = held;
    const locked = await api.call('/annotation/lock_partition', {
      coordinator,
      lock: held.id,
      scope,
    });
    if (locked.outcome !== CallOutcome.Done) {
      if (exceptionOf(locked) === 'LevelLockedByAnotherCoordinator') {
        await lockOut(scope);
        return;
      }
      lock.current = undefined;
      show({ kind: 'failed', message: failureText(locked) });
      return;
    }
    mark();
    const [proposed, inBatches, unverified] = await Promise.all([
      api.call('/annotation/get_partition_proposal', {
        coordinator,
        lock: held.id,
        request: wanted,
      }),
      api.call('/annotation/get_held_sequences', { coordinator, request: wanted }),
      api.call('/media/list_unverified_sequences', { coordinator, request: wanted }),
    ]);
    if (proposed.outcome !== CallOutcome.Done) {
      await dropLock();
      show({ kind: 'failed', message: failureText(proposed) });
      return;
    }
    // A request that nothing can enter locks nothing (UC-06 E1).
    if (proposed.answer.sequences_entering === 0) {
      await dropLock();
    }
    show({
      kind: 'proposed',
      turn,
      request: wanted,
      proposal: proposed.answer,
      original: proposed.answer,
      edited: false,
      held: inBatches.outcome === CallOutcome.Done ? inBatches.answer : undefined,
      unverified: unverified.outcome === CallOutcome.Done ? unverified.answer : [],
      heldUnread: inBatches.outcome !== CallOutcome.Done,
      unverifiedUnread: unverified.outcome !== CallOutcome.Done,
    });
    if (kept.current !== undefined) {
      setNotice({
        kind: 'proposed-again',
        loss: kept.current.loss,
        scope,
        change: proposalChange(kept.current.original, proposed.answer),
        lostChanges: kept.current.edited,
        reserved: proposed.answer.sequences_entering > 0,
      });
      kept.current = undefined;
    }
  };

  // PACHA creates no batch, takes a new lock and proposes again, and says what changed
  // (UC-06 E6).
  const relapse = async (acceptedAt: number | undefined): Promise<void> => {
    const old = shown.current;
    lock.current = undefined;
    if (old.kind !== 'proposed' || old.turn !== latest.current) {
      return;
    }
    keep(old, Loss.Lapsed);
    setNotice({ kind: 'lapsed', since: lastMark.current, acceptedAt });
    await propose(old.request, ++latest.current);
  };

  const key = request === undefined ? '' : JSON.stringify(request);
  const start = useEffectEvent(() => {
    const turn = ++latest.current;
    enqueue(async () => {
      // A notice speaks of the sentence that she has just left, and so does a lost proposal.
      setNotice(undefined);
      kept.current = undefined;
      if (request === undefined) {
        await dropLock();
        if (turn === latest.current) {
          show({ kind: 'idle' });
        }
        return;
      }
      await propose(request, turn);
    });
  });
  useEffect(() => {
    start();
  }, [key]);

  // Leaving the screen, by «Abandonar» (UC-06 V4) or by another route, ends the request, so
  // the level is free at once for the others. The release waits its turn in the queue.
  useEffect(
    () => () => {
      latest.current += 1;
      enqueue(dropLock);
    },
    [dropLock, enqueue],
  );

  const beat = useEffectEvent(async () => {
    const held = lock.current;
    if (held === undefined || shown.current.kind !== 'proposed') {
      return;
    }
    if (hasLapsed(lastMark.current, timing.clock())) {
      await relapse(undefined);
      return;
    }
    const marked = await api.call('/annotation/lock_partition', {
      coordinator,
      lock: held.id,
      scope: held.scope,
    });
    if (marked.outcome === CallOutcome.Done) {
      mark();
    } else if (exceptionOf(marked) === 'LevelLockedByAnotherCoordinator') {
      // The core took her lock away, so the next proposal says what changed (UC-06 E6).
      keep(shown.current, Loss.Taken);
      await lockOut(held.scope);
    }
  });
  useEffect(() => {
    if (state.kind !== 'proposed') {
      return undefined;
    }
    const timer = setInterval(() => {
      // In the queue, so that no mark follows the release of its lock and takes it again.
      enqueue(beat);
    }, timing.heartbeatMs);
    return () => {
      clearInterval(timer);
    };
  }, [enqueue, state.kind, timing.heartbeatMs]);

  // The number of the sentence whose proposal she is looking at: an act of hers that waits in
  // the queue must not fall on the proposal of another sentence, which she has not seen.
  const seenTurn = (): number => (state.kind === 'proposed' ? state.turn : -1);

  const stillShown = (seen: number): Extract<PartitionState, { kind: 'proposed' }> | undefined => {
    const now = shown.current;
    return now.kind === 'proposed' && seen === latest.current ? now : undefined;
  };

  const adjustInTurn = async (
    seen: number,
    adjustment: Schemas['ProposalAdjustment'],
  ): Promise<AdjustOutcome> => {
    const now = stillShown(seen);
    if (now === undefined) {
      return 'failed';
    }
    const adjusted = await api.call('/annotation/get_adjusted_proposal', {
      coordinator,
      proposal: now.proposal,
      adjustment,
    });
    if (adjusted.outcome !== CallOutcome.Done) {
      refusals.current += 1;
      setNotice({ kind: 'refused', message: failureText(adjusted) });
      return 'failed';
    }
    // A new sentence may have replaced the proposal while the core answered.
    if (stillShown(seen) === undefined) {
      return 'failed';
    }
    setNotice(undefined);
    // The core returns the same batches for a move that waits for her warning (UC-06 V1.1).
    const changed = !sameBatches(now.proposal.batches, adjusted.answer.batches);
    show({ ...now, proposal: adjusted.answer, edited: now.edited || changed });
    return changed ? 'changed' : 'unchanged';
  };

  // In the queue, so that each change starts from the result of the one before it.
  const adjust = (adjustment: Schemas['ProposalAdjustment']): Promise<AdjustOutcome> => {
    const seen = seenTurn();
    return new Promise((resolve) => {
      enqueue(async () => {
        resolve(await adjustInTurn(seen, adjustment));
      });
    });
  };

  const setBlind = (batch: string, blind: boolean): void => {
    const seen = seenTurn();
    enqueue(() => {
      const now = stillShown(seen);
      if (now !== undefined) {
        show({ ...now, proposal: withBlind(now.proposal, batch, blind), edited: true });
      }
    });
  };

  const acceptInTurn = async (seen: number, refusedBefore: number): Promise<void> => {
    // A sentence that changed since she saw the proposal holds another level by now, so the
    // old batches must not be written under it.
    const now = stillShown(seen);
    const held = lock.current;
    if (now === undefined || held === undefined || refusals.current !== refusedBefore) {
      return;
    }
    const acceptedAt = timing.clock();
    if (hasLapsed(lastMark.current, acceptedAt)) {
      await relapse(acceptedAt);
      return;
    }
    const accepted = await api.call('/annotation/accept_partition', {
      coordinator,
      lock: held.id,
      batches: now.proposal.batches,
      batch_size: now.request.batch_size,
    });
    if (accepted.outcome !== CallOutcome.Done) {
      if (exceptionOf(accepted) === 'PartitionLockLapsed') {
        await relapse(acceptedAt);
      } else {
        setNotice({ kind: 'refused', message: failureText(accepted) });
      }
      return;
    }
    // The core ends her lock with the acceptance, and a sentence that waits is dropped.
    lock.current = undefined;
    latest.current += 1;
    // The core derives the batches as it keeps their records, so one read finds them all.
    const [result, listed] = await Promise.all([
      api.call('/annotation/get_partition_result', { coordinator, lock: held.id }),
      api.call('/annotation/list_created_batches', { coordinator, lock: held.id }),
    ]);
    if (result.outcome === CallOutcome.Done) {
      show({
        kind: 'created',
        result: result.answer,
        batches: listed.outcome === CallOutcome.Done ? listed.answer : result.answer.batches,
      });
    } else {
      show({ kind: 'failed', message: NOTICES.createdUnseen(failureText(result)) });
    }
  };

  const accept = (): Promise<void> => {
    setAccepting(true);
    setNotice(undefined);
    const seen = seenTurn();
    const refusedBefore = refusals.current;
    return new Promise((resolve) => {
      enqueue(() =>
        acceptInTurn(seen, refusedBefore).finally(() => {
          setAccepting(false);
          resolve();
        }),
      );
    });
  };

  const retry = (): void => {
    if (request !== undefined) {
      const turn = ++latest.current;
      enqueue(async () => {
        await propose(request, turn);
      });
    }
  };

  return { state, notice, accepting, markedAt, adjust, setBlind, accept, retry };
}

/**
 * Reads the locks that other coordinators hold on the survey, again every few seconds, so
 * that the sentence marks the levels she cannot ask for (UC-06 main.1, D-535).
 *
 * @param coordinator - The person who uses PACHA.
 * @param survey - The survey she picked, or undefined.
 * @param kind - The kind of her request, since the two kinds never block each other (D-516).
 * @param everyMs - How often to read.
 * @returns The others' locks of that kind that share sequences with the survey.
 */
export function useOtherLocks(
  coordinator: PersonId,
  survey: string | undefined,
  kind: Schemas['BatchKind'],
  everyMs: number,
): readonly Schemas['LockConflict'][] {
  const api = useLocalApi();
  // Each read is kept with its kind, so that the locks of the other kind never show.
  const [read, setRead] = useState<{
    readonly kind: Schemas['BatchKind'];
    readonly locks: readonly Schemas['LockConflict'][];
  }>({ kind, locks: [] });
  useEffect(() => {
    if (survey === undefined) {
      return undefined;
    }
    let current = true;
    const read = async (): Promise<void> => {
      const listed = await api.call('/annotation/list_scope_locks', {
        coordinator,
        scope: {
          kind,
          level: 'Survey',
          survey,
          stations: [],
          deployments: [],
          prioritised_set: null,
          batches: [],
        },
      });
      if (current && listed.outcome === CallOutcome.Done) {
        setRead({ kind, locks: listed.answer.filter((held) => held.holder !== coordinator) });
      }
    };
    void read();
    const timer = setInterval(() => void read(), everyMs);
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [api, coordinator, survey, kind, everyMs]);
  return survey === undefined || read.kind !== kind ? [] : read.locks;
}
