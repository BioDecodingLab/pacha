/**
 * The fake core of the hand-back, with invented people, batches and counts (D-1082).
 */
import type { components } from '../../../shared/api/schema.ts';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome, type LocalApi, type OperationPath } from '../../api/local-api.ts';
import type { ClosingView, HandBackPreview } from './hand-back-view.ts';
import type { HandBackResult } from './use-hand-back.ts';

export const HOLDER = '7b1f6a52-0d1c-4c34-9c4e-2a2f6b1f9a11';
export const ASSIGNMENT = '1d9e5c3a-6f52-4f40-8d0a-90b7c7c0e452';
export const CODE = 'KUY26-0518-3c9e';
/** The sequence open on the canvas, and its place in the batch. */
export const OPEN_SEQUENCE = 'c0000000-0000-4000-8000-000000000021';
export const OPEN_NUMBER = 21;

export const PREVIEW: HandBackPreview = {
  answered: 31,
  open_sequence: null,
  set_aside: ['c0000000-0000-4000-8000-000000000007', 'c0000000-0000-4000-8000-000000000012'],
  open_field: null,
  set_aside_fields: [],
  outbox_warning: false,
  reasons: [
    'no time',
    'too hard',
    'a problem with the media',
    'PACHA too slow on her computer',
    'leaving the project',
    'another reason',
  ],
};

export const RESULT: HandBackResult = {
  assignment: ASSIGNMENT,
  state: 'Handed back',
  // Every counted answer, one for each field of a sequence: more than the sequences answered.
  answers_kept: 62,
  batch_on_offer: true,
  space_freed: 644_245_094,
};

export const CLOSING: ClosingView = {
  assignment: ASSIGNMENT,
  state: 'Reassigned',
  closed_at: '2026-10-05T15:00:00Z',
  reason: 'Nora sale a un trabajo de campo',
};

/** What the fake core answers; each field stands for one call, and each may be replaced. */
export interface CoreScript {
  readonly preview?: HandBackPreview;
  /** The exception that get_hand_back_preview raises instead of answering. */
  readonly previewRefused?: 'AssignmentAlreadyComplete' | 'AssignmentNoLongerOpen';
  readonly closing?: ClosingView;
  readonly exchange?: components['schemas']['ExchangeOutcome'];
  readonly result?: HandBackResult;
}

const done = <A>(answer: A) => ({ outcome: CallOutcome.Done, answer });

/** Builds the fake core that the stories and the tests call. */
export function handBackCore(script: CoreScript = {}): FakeLocalApi {
  const api = new FakeLocalApi()
    .answer(
      '/annotation/get_hand_back_preview',
      script.previewRefused === undefined
        ? done(script.preview ?? PREVIEW)
        : {
            outcome: CallOutcome.Refused,
            refusal: { status: 409, body: { exception: script.previewRefused } },
          },
    )
    .answer('/synchronisation/synchronise', done(undefined))
    .answer(
      '/synchronisation/get_exchange_status',
      done({
        outcome: script.exchange ?? 'Succeeded',
        records_waiting: 0,
        last_exchange_succeeded_at: null,
      }),
    )
    .answer('/annotation/hand_back_assignment', done(undefined))
    .answer('/annotation/get_hand_back_result', done(script.result ?? RESULT))
    .answer('/annotation/get_assignment_closing', done(script.closing ?? CLOSING));
  return api;
}

const HAND_BACK_OPERATIONS: ReadonlySet<OperationPath> = new Set<OperationPath>([
  '/annotation/get_hand_back_preview',
  '/annotation/hand_back_assignment',
  '/annotation/get_hand_back_result',
  '/annotation/get_assignment_closing',
  '/synchronisation/synchronise',
  '/synchronisation/get_exchange_status',
]);

/**
 * Answers the operations of the hand-back from its fake, and every other one from the fake of
 * the screen that opens the dialog.
 */
export function answeringHandBack(screen: LocalApi, handBack: FakeLocalApi): LocalApi {
  return {
    call: (path, input) => (HAND_BACK_OPERATIONS.has(path) ? handBack : screen).call(path, input),
    onListChanged: (listener) => screen.onListChanged(listener),
  };
}
