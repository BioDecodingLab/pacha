/**
 * Invented answers of `get_signed_in_person` and a client that holds them back, for the tests
 * and the stories of the sign-in (C12 of D-1066).
 *
 * Every name is invented (D-1082). The fixtures live beside the code that they serve, outside
 * the files that Vitest and Storybook run, so a test and a story build the same person.
 */

import type { components } from '../../shared/api/schema.ts';
import { FakeLocalApi } from './fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from './local-api.ts';
import type { ShellList } from '../../shared/api/shell-lists.ts';

/** The address of the query that the window asks at each start. */
export const SIGNED_IN_PATH = '/synchronisation/get_signed_in_person';

/** The answer of the query, which carries a person or none. */
export type SignedInAnswer = components['schemas']['SignedInPerson'];

/** An invented coordinator who is also an expert, as the core answers for her. */
export const NORA: SignedInAnswer = {
  person: '0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90',
  organisation: '7d2e41c8-5b3a-4f19-a6c0-91e8d4b25f37',
  organisation_name: 'Grupo Bosque Nublado',
  display_name: 'Nora Salcedo',
  roles: ['coordinator', 'expert'],
  this_computer: 'b3c1f0a7d94e2685',
};

/** An invented annotator, whose roles hold neither coordination nor expertise. */
export const MARIO: SignedInAnswer = {
  person: '3a9e6d12-84fb-4c70-b5d1-0e7c2a96f843',
  organisation: '7d2e41c8-5b3a-4f19-a6c0-91e8d4b25f37',
  organisation_name: 'Grupo Bosque Nublado',
  display_name: 'Mario Cevallos',
  roles: ['annotator'],
  this_computer: 'e84a07d1c3b95f26',
};

/**
 * Makes the result of a call that succeeded.
 *
 * @param answer - The person, or null before a founding or a sign-up.
 * @returns The result that a fake gives for the query.
 */
export function done(answer: SignedInAnswer | null): OperationResult<typeof SIGNED_IN_PATH> {
  return { outcome: CallOutcome.Done, answer };
}

/**
 * Answers the two calls that the window makes once it knows the person: the disk is locked, so
 * no warning shows, and the recovery of the background work ran (UC-50 V3.1).
 *
 * @param api - The fake that receives the answers; a new one by default.
 * @returns The same fake, so a test sets further answers in one expression.
 */
export function openedCore(api: FakeLocalApi = new FakeLocalApi()): FakeLocalApi {
  return api
    .answer('/synchronisation/get_disk_lock_advice', { outcome: CallOutcome.Done, answer: null })
    .answer('/desktop_shell/recover_background_work', {
      outcome: CallOutcome.Done,
      answer: undefined,
    });
}

/**
 * A client whose answers to the sign-in query come when a test gives them.
 *
 * Every call to the query waits, in the order it came, until `answer` gives its result; the
 * other operations go to the fake that the client wraps. A story that never calls `answer`
 * shows the window while the first reading is still under way.
 */
export class DeferredSignIn implements LocalApi {
  readonly #waiting: ((result: OperationResult<typeof SIGNED_IN_PATH>) => void)[] = [];
  readonly #asked: unknown[] = [];
  /** Answers every operation except the sign-in query. */
  readonly others: FakeLocalApi;

  /**
   * @param others - Answers every operation except the sign-in query.
   */
  constructor(others: FakeLocalApi = new FakeLocalApi()) {
    this.others = others;
  }

  /** The inputs of the sign-in calls so far, oldest first. */
  get asked(): readonly unknown[] {
    return this.#asked;
  }

  /** How many calls of the sign-in query still wait for an answer. */
  get waiting(): number {
    return this.#waiting.length;
  }

  /**
   * Answers one call of the sign-in query that still waits.
   *
   * @param result - What the call receives.
   * @param which - The call's place among those that wait, the oldest first; 0 by default.
   * @throws Error when no such call waits, a fault of the test.
   */
  answer(result: OperationResult<typeof SIGNED_IN_PATH>, which = 0): void {
    const [next] = this.#waiting.splice(which, 1);
    if (next === undefined) {
      throw new Error(`No call of the sign-in query waits at place ${String(which)}.`);
    }
    next(result);
  }

  /**
   * Holds a call of the sign-in query, or gives the call to the wrapped fake.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The result, which a held call receives once the test answers it.
   */
  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    if (path !== SIGNED_IN_PATH) {
      return this.others.call(path, input);
    }
    this.#asked.push(input);
    return new Promise((resolve) => {
      // The path was compared above, so the held result is the sign-in query's own.
      this.#waiting.push(resolve as (result: OperationResult<typeof SIGNED_IN_PATH>) => void);
    });
  }

  /**
   * Adds a listener of the changed lists, which the wrapped fake keeps.
   *
   * @param listener - Receives each list that the fake announces.
   * @returns A function that removes the listener.
   */
  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.others.onListChanged(listener);
  }
}
