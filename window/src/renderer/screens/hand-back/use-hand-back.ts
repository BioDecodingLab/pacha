/**
 * The calls and the steps of the hand-back dialog (UC-05).
 *
 * The screen calls get_hand_back_preview, hand_back_assignment, get_hand_back_result and
 * get_assignment_closing. It calls synchronise and get_exchange_status so that no hand-back is
 * made while the cloud store does not answer, and synchronise again to receive what others closed
 * meanwhile. The core runs hand_back_overdue_assignments itself at a specialist's time limit, so
 * no screen calls it (V4, D-511).
 */
import { useEffect, useEffectEvent, useState } from 'react';

import { CallOutcome, type LocalApi, type OperationResult } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { mayHandBack } from './hand-back-view.ts';
import type { ClosingView, HandBackPreview } from './hand-back-view.ts';
import { type HandBackReason, TEXTS } from './texts.ts';

export type HandBackResult = components['schemas']['HandBackResult'];

/** The step that the dialog shows. */
export type Step =
  | { readonly kind: 'reading' }
  | { readonly kind: 'read-failed' }
  | {
      readonly kind: 'form';
      readonly preview: HandBackPreview;
      readonly sending: boolean;
      /** Why the last attempt handed nothing back, or undefined before an attempt. */
      readonly problem: string | undefined;
    }
  /** V1: the cloud store did not answer. */
  | { readonly kind: 'offline' }
  /** E1: the assignment is Complete. */
  | { readonly kind: 'complete' }
  /** E2: the assignment closed another way; no closing when PACHA could not read it. */
  | { readonly kind: 'closed'; readonly closing: ClosingView | undefined }
  /** The hand-back is saved, and PACHA has not seen it close the assignment (B1 of UC-05). */
  | { readonly kind: 'waiting' }
  | {
      readonly kind: 'done';
      readonly reason: HandBackReason;
      /** The sequences she answered, as the form counted them (main.4). */
      readonly answered: number;
      readonly result: HandBackResult;
    };

/** What the hook gives the dialog. */
export interface HandBackFlow {
  readonly step: Step;
  /** Reads the preview again after it failed. */
  readonly retry: () => void;
  /** Hands the batch back with the reason and note, or says why it cannot (E3). */
  readonly send: (reason: HandBackReason | undefined, note: string) => void;
}

// The state that the closing gives tells a Complete assignment (E1) from one that closed another
// way (E2).
async function closedStep(api: LocalApi, holder: string, assignment: string): Promise<Step> {
  const result = await api.call('/annotation/get_assignment_closing', { holder, assignment });
  if (result.outcome !== CallOutcome.Done) {
    return { kind: 'closed', closing: undefined };
  }
  return result.answer.state === 'Complete'
    ? { kind: 'complete' }
    : { kind: 'closed', closing: result.answer };
}

async function previewStep(api: LocalApi, holder: string, assignment: string): Promise<Step> {
  const result = await api.call('/annotation/get_hand_back_preview', { holder, assignment });
  if (result.outcome === CallOutcome.Done) {
    return { kind: 'form', preview: result.answer, sending: false, problem: undefined };
  }
  // The preview refuses only for an assignment that is Complete (E1) or closed (E2).
  if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
    return result.refusal.body.exception === 'AssignmentAlreadyComplete'
      ? { kind: 'complete' }
      : closedStep(api, holder, assignment);
  }
  return { kind: 'read-failed' };
}

// What stands between her and a hand-back, as the calls that she waits for found it.
type Obstacle = 'offline' | 'refuses' | 'unread' | 'fault' | 'noTime' | 'noKey';
type Store = 'reached' | Obstacle;

// A 503 names why the core cannot act, and only a store that does not answer is the offline
// case (UC-05 V1).
const UNAVAILABLE: Readonly<Record<components['schemas']['UnavailableReason'], Obstacle>> = {
  CloudStoreUnavailable: 'offline',
  CoreNotStarted: 'unread',
  TrustedTimeUnknown: 'noTime',
  SecureStoreUnavailable: 'noKey',
  // Only a sign-in to the storage refuses a client, and a hand-back signs nobody in.
  ClientNotRecognised: 'fault',
  ProgramInterfaceNotSwitchedOn: 'fault',
  // The registers, the model sources and the plan of a run never answer a hand-back.
  EpicollectUnavailable: 'fault',
  ModelSourceUnavailable: 'fault',
  ModelSpeedUnknown: 'fault',
};

// Sends what waits in the outbox and receives what the cloud store holds.
const exchange = (
  api: LocalApi,
  holder: string,
): Promise<OperationResult<'/synchronisation/synchronise'>> =>
  api.call('/synchronisation/synchronise', {
    member: holder,
    trigger: 'Request',
    scope: 'RecordsOnly',
  });

// A hand-back needs the cloud store (UC-05 V1), and this exchange tells whether the store answers
// now. The exchange also sends the answers that wait, which then arrive before the hand-back and
// count (D-903).
async function exchangeFirst(api: LocalApi, holder: string): Promise<Store> {
  const exchanged = await exchange(api, holder);
  if (exchanged.outcome === CallOutcome.Refused && exchanged.refusal.status === 503) {
    return UNAVAILABLE[exchanged.refusal.body.exception];
  }
  // A failed exchange leaves the status of an earlier one, which says nothing about now.
  if (exchanged.outcome !== CallOutcome.Done) {
    return exchanged.outcome === CallOutcome.Refused ? 'fault' : 'unread';
  }
  const status = await api.call('/synchronisation/get_exchange_status', { member: holder });
  if (status.outcome !== CallOutcome.Done) {
    return 'unread';
  }
  switch (status.answer.outcome) {
    case 'Succeeded':
      return 'reached';
    case 'NotConnected':
    case 'StoppedHalfway':
      return 'offline';
    case 'StoreRefused':
    case 'StoreFull':
      return 'refuses';
    case 'NewKeyNeeded':
      return 'fault';
  }
}

const STORE_PROBLEMS: Readonly<Record<Exclude<Obstacle, 'offline'>, string>> = {
  refuses: TEXTS.cloudRefuses,
  unread: TEXTS.notSent,
  fault: TEXTS.fault,
  noTime: TEXTS.noTrustedTime,
  noKey: TEXTS.keyUnavailable,
};

// Why the core did not take the hand-back, apart from a closed assignment.
function storeOfRefusal(
  result: Exclude<
    OperationResult<'/annotation/hand_back_assignment'>,
    { readonly outcome: typeof CallOutcome.Done }
  >,
): Obstacle {
  if (result.outcome !== CallOutcome.Refused) {
    return 'unread';
  }
  if (result.refusal.status === 503) {
    return UNAVAILABLE[result.refusal.body.exception];
  }
  return result.refusal.status === 507 ? 'refuses' : 'fault';
}

// The step that follows a saved hand-back: the result says whether it has closed the assignment.
async function savedStep(
  api: LocalApi,
  holder: string,
  assignment: string,
  reason: HandBackReason,
  answered: number,
): Promise<Step> {
  const summary = await api.call('/annotation/get_hand_back_result', { holder, assignment });
  if (summary.outcome !== CallOutcome.Done) {
    return { kind: 'waiting' };
  }
  switch (summary.answer.state) {
    case 'Handed back':
      return { kind: 'done', reason, answered, result: summary.answer };
    case 'Issued':
    case 'Being worked':
      return { kind: 'waiting' };
    // A cancellation or a replacement reached the cloud store first, so the hand-back stays in
    // the history, not counted (UC-05 E2, D-370).
    case 'Complete':
    case 'Reassigned':
    case 'Cancelled':
      return closedStep(api, holder, assignment);
  }
}

/**
 * Runs the hand-back of one assignment.
 *
 * @param holder - The person who holds it.
 * @param assignment - The assignment.
 * @returns The step on screen and the acts of the person.
 */
export function useHandBack(holder: string, assignment: string): HandBackFlow {
  const api = useLocalApi();
  const [step, setStep] = useState<Step>({ kind: 'reading' });
  const [readings, setReadings] = useState(0);
  const read = useEffectEvent(() => previewStep(api, holder, assignment));
  useEffect(() => {
    let current = true;
    void read().then((next) => {
      if (current) {
        setStep(next);
      }
    });
    return () => {
      current = false;
    };
  }, [holder, assignment, readings]);

  const handBack = async (
    preview: HandBackPreview,
    reason: HandBackReason,
    note: string | null,
  ): Promise<void> => {
    const form = (problem: string | undefined, sending = false): Step => ({
      kind: 'form',
      preview,
      sending,
      problem,
    });
    const stop = (store: Obstacle): void => {
      setStep(store === 'offline' ? { kind: 'offline' } : form(STORE_PROBLEMS[store]));
    };
    setStep(form(undefined, true));
    const store = await exchangeFirst(api, holder);
    if (store !== 'reached') {
      stop(store);
      return;
    }
    const sent = await api.call('/annotation/hand_back_assignment', {
      holder,
      assignment,
      reason,
      note,
    });
    if (sent.outcome !== CallOutcome.Done) {
      // The operation refuses with 409 only when the assignment is no longer open (E2).
      if (sent.outcome === CallOutcome.Refused && sent.refusal.status === 409) {
        setStep(await closedStep(api, holder, assignment));
        return;
      }
      stop(storeOfRefusal(sent));
      return;
    }
    // The core sent the hand-back before it answered. This exchange receives a cancellation or a
    // replacement that reached the cloud store meanwhile (UC-05 E2). Its outcome is not read,
    // because the result says whether the hand-back arrived.
    await exchange(api, holder);
    setStep(await savedStep(api, holder, assignment, reason, preview.answered));
  };

  return {
    step,
    retry: () => {
      setStep({ kind: 'reading' });
      setReadings((count) => count + 1);
    },
    send: (reason, note) => {
      if (step.kind !== 'form') {
        return;
      }
      if (reason === undefined || !mayHandBack(reason, note)) {
        setStep({ ...step, problem: TEXTS.needsReason });
        return;
      }
      void handBack(step.preview, reason, note.trim() === '' ? null : note.trim());
    },
  };
}
