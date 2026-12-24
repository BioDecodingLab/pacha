/** How the conversation screen reads the core: one outcome per read, with its words (UC-45). */

import type { Loaded } from '../../api/loaded.ts';
import { CallOutcome, type OperationResult, type OperationPath } from '../../api/local-api.ts';
import { TEXTS } from './texts.ts';

/** The status of an act outside the person's roles. */
export const OUTSIDE_ROLE = 403;
/** The status of a refusal that the contract names, such as a conversation that she may not read. */
export const CONTRACT_REFUSAL = 409;
/** The status of an identifier that names nothing, such as a field that the sequence lacks. */
export const UNKNOWN_IDENTIFIER = 404;
/** The status of an input that breaks a precondition, such as a moment outside its clip. */
export const INPUT_REFUSAL = 422;
const NOT_BUILT = 501;

/**
 * Turns the result of a read into the state that the screen draws.
 *
 * @param result - The result of the call.
 * @returns The answer, or the sentence that says why none came.
 */
export function loadedOf<P extends OperationPath, T>(
  result: OperationResult<P>,
  answer: (value: Extract<OperationResult<P>, { outcome: 'done' }>['answer']) => T,
): Loaded<T> {
  if (result.outcome === CallOutcome.Done) {
    return { kind: 'ready', value: answer(result.answer) };
  }
  const notBuilt = result.outcome === CallOutcome.Refused && result.refusal.status === NOT_BUILT;
  return { kind: 'failed', message: notBuilt ? TEXTS.notBuilt : TEXTS.unreachable };
}
