/**
 * A fake of the local API for the component tests and the stories (C12 of D-1066).
 *
 * The fake answers each operation with the result that the test set for it, keeps every call in
 * order, and announces a changed list when the test asks. An operation without a set result
 * answers that no core is available, as the window does before the core starts.
 */

import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from './local-api.ts';
import type { ShellList } from '../../shared/api/shell-lists.ts';

/** One call that a screen made, with its input as the screen sent it. */
export interface RecordedCall {
  /** The operation's address. */
  readonly path: OperationPath;
  /** The operation's input. */
  readonly input: unknown;
}

/** A local API that answers from a table that the test fills. */
export class FakeLocalApi implements LocalApi {
  readonly #results = new Map<OperationPath, unknown>();
  readonly #listeners = new Set<(list: ShellList) => void>();
  readonly #calls: RecordedCall[] = [];

  /** The calls received so far, oldest first. */
  get calls(): readonly RecordedCall[] {
    return this.#calls;
  }

  /** How many listeners follow the changed lists now. */
  get listenerCount(): number {
    return this.#listeners.size;
  }

  /**
   * Sets the result of every later call to one operation.
   *
   * @param path - The operation's address.
   * @param result - The result that each call receives.
   * @returns The fake, so a test sets several results in one expression.
   */
  answer<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#results.set(path, result);
    return this;
  }

  /**
   * Records the call and gives the result that the test set.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The set result, or the news that no core is available.
   */
  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    this.#calls.push({ path, input });
    const result = this.#results.get(path) as OperationResult<P> | undefined;
    return Promise.resolve(result ?? { outcome: CallOutcome.CoreUnavailable });
  }

  /**
   * Adds a listener of the changed lists.
   *
   * @param listener - Receives each list that the test announces.
   * @returns A function that removes the listener.
   */
  onListChanged(listener: (list: ShellList) => void): () => void {
    this.#listeners.add(listener);
    return () => {
      this.#listeners.delete(listener);
    };
  }

  /**
   * Announces that a list changed, as the core's socket does.
   *
   * @param list - The list that changed.
   */
  announce(list: ShellList): void {
    for (const listener of this.#listeners) {
      listener(list);
    }
  }
}
