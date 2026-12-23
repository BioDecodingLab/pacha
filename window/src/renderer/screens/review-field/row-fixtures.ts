/**
 * A fake core for the stories and tests of the row «Revisar»: it answers the sign-in, the
 * operations of «Elige tu próximo lote de revisión» as `BatchesCore` does and the operations of
 * the review canvas as `ReviewCore` does, so an expert can take a batch and review it.
 *
 * Every person, batch and field comes from the fixtures of those two screens and is invented
 * (D-1082).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { RecordedCall } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import {
  ASSIGNMENT_ID,
  BatchesCore,
  type CoreSetup,
  mainFlowSetup,
} from '../take-a-batch/fixtures.ts';
import { EXPERT, type ReviewCore, reviewCore, under } from './fixtures.ts';
import type { SequenceUnderReview } from './review-view.ts';

type Schemas = components['schemas'];

/** The operations of the offers, which `BatchesCore` answers. */
const TAKE_OPERATIONS: ReadonlySet<OperationPath> = new Set<OperationPath>([
  '/annotation/list_offered_review_batches',
  '/annotation/get_open_assignment',
  '/annotation/take_batch',
  '/annotation/get_take_result',
  '/annotation/get_room_check',
  '/field_register/get_survey',
  '/field_register/get_camera',
]);

/**
 * A field that an expert escalated to her by name: it names the escalation as its assignment and
 * no batch.
 */
export const ESCALATED: SequenceUnderReview = {
  ...under(3, 1),
  assignment: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0099',
  batch: null,
  position: { position: 1, total: 1 },
  sequences_left: [],
};

/** What the fake core of the row does; a test changes the parts that its case needs. */
export interface ReviewRowSetup {
  /** Whether the computer knows no person, as before a founding or a sign-up. */
  readonly nobody?: boolean;
  /** The roles that the sign-in gives her. */
  readonly roles?: readonly Schemas['Role'][];
  /** The sequences of her review work, which a read without an assignment gives. */
  readonly waiting?: readonly SequenceUnderReview[];
  /** The sequences of the batch that she takes; its new assignment holds them. */
  readonly taken?: readonly SequenceUnderReview[];
  /** How many first reads of the next doubtful field fail, as a core that does not answer does. */
  readonly failingReads?: number;
  /** The file of each medium, in URL-safe base64. */
  readonly contents?: Readonly<Record<string, string>>;
  /** Changes the setup of the offers before the core starts. */
  readonly offers?: (setup: CoreSetup) => void;
}

/**
 * A core that sends each call to the fake that holds its operation and keeps every call in order,
 * so a test reads what the screen asked of each.
 */
export class ReviewRowCore implements LocalApi {
  /** The fake of the offers; a fresh one replaces it once the batch has ended. */
  batches: BatchesCore;
  /** The fake of the canvas, which a take replaces with the one of the new assignment. */
  review: ReviewCore;
  readonly #setup: ReviewRowSetup;
  readonly #calls: RecordedCall[] = [];
  #failures: number;
  // The code of the assignment that the offers' fake last gave as hers.
  #heldCode: string | null = null;

  /**
   * Builds the fakes.
   *
   * @param setup - What the case needs; the default is an expert with no field waiting.
   */
  constructor(setup: ReviewRowSetup = {}) {
    this.#setup = setup;
    this.#failures = setup.failingReads ?? 0;
    this.batches = this.#freshBatches(setup.offers);
    this.review = reviewCore(setup.contents, setup.waiting ?? []);
  }

  /** The calls received so far, oldest first. */
  get calls(): readonly RecordedCall[] {
    return this.#calls;
  }

  /**
   * Gives the inputs that one operation received, oldest first.
   *
   * @param path - The operation's address.
   * @returns The inputs.
   */
  inputsOf(path: OperationPath): readonly unknown[] {
    return this.#calls.filter((call) => call.path === path).map((call) => call.input);
  }

  /**
   * Records the call and answers it from the fake that holds its operation.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The answer or the refusal.
   */
  async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    this.#calls.push({ path, input });
    if (path === SIGNED_IN_PATH) {
      return this.#signedIn() as OperationResult<P>;
    }
    if (TAKE_OPERATIONS.has(path)) {
      const result = await this.batches.call(path, input);
      if (path === '/annotation/take_batch' && result.outcome === CallOutcome.Done) {
        // The canvas then reads the fields of the new assignment.
        this.review = reviewCore(
          this.#setup.contents,
          (this.#setup.taken ?? []).map((one) => ({ ...one, assignment: ASSIGNMENT_ID })),
        );
      }
      if (path === '/annotation/get_open_assignment' && result.outcome === CallOutcome.Done) {
        const held = result.answer as unknown as Schemas['AssignmentSummary'] | null;
        this.#heldCode = held?.code ?? null;
      }
      return result;
    }
    if (path === '/annotation/get_next_doubtful_field' && this.#failures > 0) {
      this.#failures -= 1;
      return { outcome: CallOutcome.CoreUnavailable };
    }
    const result = await this.review.call(path, input);
    if (path === '/annotation/end_batch' && result.outcome === CallOutcome.Done) {
      // She holds no assignment any more, so the offers list her next batches again. The canvas
      // keeps its fake, which answers that the assignment is Complete.
      this.batches = this.#freshBatches(undefined);
    }
    if (path === '/annotation/get_assignment' && result.outcome === CallOutcome.Done) {
      // The canvas's fake knows only a batch of its own, so its answer takes the code of the
      // batch that the offers gave her: the trail then names one batch from the offers on.
      const summary = result.answer as unknown as Schemas['AssignmentSummary'];
      return {
        outcome: CallOutcome.Done,
        answer: { ...summary, code: this.#heldCode ?? summary.code },
      } as unknown as OperationResult<P>;
    }
    return result;
  }

  /**
   * Adds a listener of the changed lists, which no screen of the row follows.
   *
   * @param listener - Receives each list that a test announces.
   * @returns A function that removes the listener.
   */
  onListChanged(listener: Parameters<LocalApi['onListChanged']>[0]): () => void {
    return this.batches.onListChanged(listener);
  }

  #freshBatches(change: ReviewRowSetup['offers']): BatchesCore {
    const setup = mainFlowSetup();
    change?.(setup);
    return new BatchesCore(setup);
  }

  #signedIn(): OperationResult<typeof SIGNED_IN_PATH> {
    if (this.#setup.nobody === true) {
      return { outcome: CallOutcome.Done, answer: null };
    }
    return {
      outcome: CallOutcome.Done,
      answer: {
        person: EXPERT,
        organisation: '7d2e41c8-5b3a-4f19-a6c0-91e8d4b25f37',
        organisation_name: 'Grupo Bosque Nublado',
        display_name: 'Greta Ibarra',
        roles: [...(this.#setup.roles ?? ['expert'])],
        this_computer: 'b3c1f0a7d94e2685',
      },
    };
  }
}
