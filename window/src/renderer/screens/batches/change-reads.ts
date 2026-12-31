/** The reads and the lock of the dialog that changes a batch (UC-06 V9). */

import { useEffect, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { newRecordId } from '../../api/record-id.ts';
import type { components } from '../../../shared/api/schema.ts';
import type { Loaded } from '../../api/loaded.ts';
import { failureText } from './calls.ts';
import { CHANGE } from './follow-texts.ts';
import { NO_FILTERS } from './partition-view.ts';

type Schemas = components['schemas'];

/** The sequences of a batch in the camera's order, and which of them are by night. */
export interface BatchSequences {
  readonly lines: readonly Schemas['SequenceLine'][];
  /** Undefined when the core cannot say, so that the screen never calls a night a day. */
  readonly night: ReadonlySet<string> | undefined;
}

/**
 * Reads the sequences of a batch, and apart those by night, which no line says.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param batch - The batch.
 * @returns The sequences, or the words of the read that failed.
 */
export async function readSequences(
  api: LocalApi,
  coordinator: PersonId,
  batch: Schemas['BatchSummary'],
): Promise<Loaded<BatchSequences>> {
  const read = (day_or_night: Schemas['DayOrNight'] | null) =>
    api.call('/annotation/get_sequence_listing', {
      coordinator,
      order: 'CameraOrder',
      scope: {
        surveys: [batch.survey],
        stations: [],
        deployments: [],
        prioritised_set: null,
        period_start: null,
        period_end: null,
      },
      filters: {
        batch: batch.batch,
        answered_by: null,
        card: null,
        code: null,
        where: null,
        partition_filters: { ...NO_FILTERS, day_or_night },
      },
    });
  const [all, night] = await Promise.all([read(null), read('Night')]);
  if (all.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(all) };
  }
  return {
    kind: 'ready',
    value: {
      lines: all.answer.lines,
      night:
        night.outcome === CallOutcome.Done
          ? new Set(night.answer.lines.map((line) => line.sequence))
          : undefined,
    },
  };
}

/** Whether the coordinator holds the batches she changes. */
export type ChangeLock =
  | { readonly kind: 'taking' }
  | { readonly kind: 'held'; readonly lock: string }
  | {
      readonly kind: 'refused';
      readonly message: string;
      /** Whose lock keeps her out, when the core says it (UC-06 E3.1). */
      readonly conflict?: Schemas['LockConflict'] | undefined;
    };

/**
 * Keeps the batches reserved for the coordinator while she changes them, and frees them when
 * she leaves (UC-06 V9, D-535, D-904).
 *
 * The calls run one after another, so the release of an older choice never overtakes the lock
 * of a newer one.
 *
 * @param coordinator - The person who uses PACHA.
 * @param batches - The batches to hold, the one she changes and, to merge or move, the other.
 * @param kind - Their kind.
 * @param heartbeatMs - How often the lock is marked alive.
 * @returns The state of the lock.
 */
export function useChangeLock(
  coordinator: PersonId,
  batches: readonly string[],
  kind: Schemas['BatchKind'],
  heartbeatMs: number,
): ChangeLock {
  const api = useLocalApi();
  const [state, setState] = useState<{ readonly held: string; readonly lock: ChangeLock }>({
    held: '',
    lock: { kind: 'taking' },
  });
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const key = [...batches].sort().join(' ');
  useEffect(() => {
    const lock = newRecordId();
    const scope: Schemas['PartitionScope'] = {
      kind,
      level: 'Batches',
      batches: key.split(' '),
      survey: null,
      stations: [],
      deployments: [],
      prioritised_set: null,
    };
    let live = true;
    const run = (step: () => Promise<unknown>): void => {
      queue.current = queue.current.then(step, step);
    };
    // Read through a call, since the dialog may close while the core answers.
    const alive = (): boolean => live;
    const mark = async (): Promise<void> => {
      const locked = await api.call('/annotation/lock_partition', { coordinator, lock, scope });
      if (!live) {
        return;
      }
      if (locked.outcome === CallOutcome.Done) {
        setState({ held: key, lock: { kind: 'held', lock } });
        return;
      }
      if (locked.outcome !== CallOutcome.Refused || locked.refusal.status !== 409) {
        const message = `${CHANGE.lockFailed} ${failureText(locked)}`;
        setState({ held: key, lock: { kind: 'refused', message } });
        return;
      }
      const read = await api.call('/annotation/get_lock_conflict', { coordinator, scope });
      if (alive()) {
        const conflict = read.outcome === CallOutcome.Done ? read.answer : undefined;
        setState({ held: key, lock: { kind: 'refused', message: CHANGE.locked, conflict } });
      }
    };
    run(mark);
    const timer = setInterval(() => {
      run(mark);
    }, heartbeatMs);
    return () => {
      live = false;
      clearInterval(timer);
      // The lock is released below, so a return to this choice must wait for a new one.
      setState({ held: '', lock: { kind: 'taking' } });
      run(() => api.call('/annotation/abandon_partition', { coordinator, lock }));
    };
  }, [api, coordinator, key, kind, heartbeatMs]);
  // A state of another choice of batches says nothing about this one.
  return state.held === key ? state.lock : { kind: 'taking' };
}
