/**
 * The fake core of the states of UC-02 that reach the annotation screen from outside her answer,
 * for the tests, the stories and the journeys. Every name, code and reason is invented (D-1082).
 */

import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import {
  AnnotationCore,
  ASSIGNMENT,
  fileOf,
  NEXT_SEQUENCE,
  SEQUENCE,
  sequenceCore,
} from './fixtures.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

type Notice = components['schemas']['AssignmentNotice'];

/** A notice that no field of the call contradicts, to be changed by the test. */
export function notice(change: Partial<Notice> = {}): Notice {
  return {
    assignment: ASSIGNMENT,
    kind: 'Replaced',
    reason: 'Reparto lo que falta',
    answers_counted: true,
    sequences_left: 57,
    ...change,
  };
}

const done = <T>(answer: T): { readonly outcome: 'done'; readonly answer: T } => ({
  outcome: CallOutcome.Done,
  answer,
});

/** An assignment as get_assignment gives it, in one of its states. */
export function assignmentIn(
  state: components['schemas']['AssignmentState'],
): OperationResult<'/annotation/get_assignment'> {
  return done({
    assignment: ASSIGNMENT,
    batch: ASSIGNMENT,
    code: 'KUY26-0516-5b02',
    holder: ASSIGNMENT,
    kind: 'annotation',
    media_size: 0,
    sequence_count: 120,
    sequences_left: 0,
    state,
  });
}

/**
 * The read of the outbox: the answers that wait, the time since the last exchange and whether the
 * line that reminds her is due.
 */
export function outboxOf(
  waiting: number,
  offlineFor: string,
  reminderDue = false,
): OperationResult<'/synchronisation/get_outbox_summary'> {
  return done({ answers_waiting: waiting, offline_for: offlineFor, reminder_due: reminderDue });
}

/** How the computer's last exchange with the cloud store ended. */
export function exchangeOf(
  outcome: components['schemas']['ExchangeOutcome'],
): OperationResult<'/synchronisation/get_exchange_status'> {
  return done({ outcome, last_exchange_succeeded_at: null, records_waiting: 0 });
}

/** Another batch of hers, as list_open_assignments gives it. */
export const OTHER_BATCH: components['schemas']['AssignmentSummary'] & { readonly code: string } = {
  assignment: '7b1c2d9e-4f60-4a81-9c3d-5e2f8a6b1c04',
  batch: '7b1c2d9e-4f60-4a81-9c3d-5e2f8a6b1c05',
  code: 'KUY26-0625-a71f',
  holder: ASSIGNMENT,
  kind: 'annotation',
  media_size: 0,
  sequence_count: 24,
  sequences_left: 24,
  state: 'Being worked',
};

/** The read of the media that wait; unless a test says otherwise, they do not fit. */
export function waitOf(
  sequences: number,
  freeAboveFloor = 100_000_000,
): OperationResult<'/media/get_media_wait'> {
  return done({
    sequences_waiting: sequences,
    room_needed: 800_000_000,
    free_above_floor: freeAboveFloor,
  });
}

/**
 * Adds to a fake core the answers of the reads of this file: no notice, nothing in the outbox and
 * no media that wait.
 *
 * @param core - The fake core of a sequence.
 * @returns The same core.
 */
export function withChanges<Core extends AnnotationCore>(core: Core): Core {
  core
    .answer('/synchronisation/get_outbox_summary', outboxOf(0, 'PT0S'))
    .answer('/synchronisation/get_exchange_status', exchangeOf('Succeeded'))
    .answer('/annotation/list_open_assignments', done([]))
    .answer('/media/get_media_wait', waitOf(0))
    .answer('/annotation/get_people_in_sequence', done({ media_not_public: [], people_count: 0 }))
    .answer('/annotation/clear_proposals', done(undefined))
    .answer('/annotation/keep_partial_answer', done(undefined))
    .answer('/media/send_sequence_to_repair', done(undefined))
    .answer(
      '/annotation/get_comment_preview',
      done({ text: 'La cola se ve larga.', readers: ['coordinator', 'expert', 'specialist'] }),
    )
    .answer('/annotation/get_answer_counts', done({ answered: 78, blank: 2, flagged: 4 }))
    .answer('/annotation/get_space_freed', done(1_800_000_000));
  return core;
}

/**
 * Makes the fake core of a sequence whose media all open, with the answers of {@link withChanges}.
 *
 * @param contents - The file of each medium, in URL-safe base64.
 * @param sequence - The sequence that get_next_sequence returns.
 * @returns The fake core.
 */
export function changesCore(
  contents: Readonly<Record<string, string>>,
  sequence?: SequenceToAnswer | null,
): AnnotationCore {
  return withChanges(sequenceCore(contents, sequence));
}

/**
 * Takes away the connection and the files of a sequence, as the running core answers then:
 * get_next_sequence still gives the sequence, get_medium gives no file of it and the media wait
 * counts the sequences without their files (UC-02 E3).
 *
 * @param core - The fake core of the sequence.
 * @returns The same core.
 */
export function stalled<Core extends AnnotationCore>(core: Core): Core {
  for (const view of SEQUENCE.media) {
    core.file(view.medium, done(fileOf(view, null, false)));
  }
  core
    .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
    .answer('/media/get_media_wait', waitOf(12));
  return core;
}

/**
 * A fake core that gives the following sequence once one was sent to repair, as the running core
 * does, since a sequence in repair never comes back before the rest of the batch (UC-02 E1).
 */
export class RepairingCore extends AnnotationCore {
  /**
   * Records the call and moves on to the next sequence after a repair.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The set result.
   */
  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/media/send_sequence_to_repair') {
      // The following sequence holds no medium that fails to open.
      const following = { ...NEXT_SEQUENCE, media: NEXT_SEQUENCE.media.slice(1) };
      this.answer('/annotation/get_next_sequence', done(following));
    }
    return super.call(path, input);
  }
}

/**
 * A fake core in which the media of one assignment are here while those of the canvas wait, once
 * the canvas has asked for her other assignments (UC-02 E3 step 2). The base fake keys no answer
 * by assignment, so this one sets the answer by the assignment that each read names.
 */
export class OtherBatchCore extends AnnotationCore {
  /** The assignment whose media are on her computer. */
  here: string = OTHER_BATCH.assignment;

  /**
   * Records the call and answers the media wait of the assignment that it names.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The set result.
   */
  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const listed = this.calls.some((one) => one.path === '/annotation/list_open_assignments');
    if (path === '/media/get_media_wait' && listed) {
      const asked = (input as OperationInput<'/media/get_media_wait'>).assignment;
      this.answer('/media/get_media_wait', waitOf(asked === this.here ? 0 : 12));
    }
    return super.call(path, input);
  }
}

/**
 * A fake core whose second read of a medium never answers, so the stage keeps saying that it
 * fetches the file again (UC-02 E1 step 1).
 */
export class RefetchingCore extends AnnotationCore {
  private reads = 0;

  /**
   * Records the call and holds every read of a medium after the first one.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The set result, or a promise that never settles.
   */
  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const result = super.call(path, input);
    if (path !== '/media/get_medium') {
      return result;
    }
    this.reads += 1;
    return this.reads === 1 ? result : new Promise<never>(() => undefined);
  }
}
