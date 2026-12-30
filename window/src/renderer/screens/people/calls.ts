/**
 * What the screen «Personas» asks of the core besides its first reads: how an act ended, in the
 * words the person reads, and the acts that run one operation and say so.
 */

import {
  CallOutcome,
  type LocalApi,
  type OperationAnswer,
  type OperationInput,
  type OperationPath,
} from '../../api/local-api.ts';
import type { Loaded } from '../../api/loaded.ts';
import type { Named, PersonListItem } from './people-view.ts';
import { REFUSALS, TEXTS } from './texts.ts';

/** How one act ended. */
export interface ActEnd {
  /** The words for the person when the act failed, and null when it succeeded. */
  readonly failure: string | null;
  /** The contract's name of the refusal, which tells a screen what to show besides the words. */
  readonly refusal: string | null;
  /** The HTTP status of a refusal, and null for any other end. */
  readonly status: number | null;
}

/**
 * Runs one act of the catalog and says how it ended.
 *
 * @param api - The client of the local API.
 * @param path - The operation's address.
 * @param input - The operation's input.
 * @returns The failure in the screen's words, with the refusal's name and status; all null on
 *     success.
 */
export async function act<P extends OperationPath>(
  api: LocalApi,
  path: P,
  input: OperationInput<P>,
): Promise<ActEnd> {
  const result = await api.call(path, input);
  if (result.outcome === CallOutcome.Done) {
    return { failure: null, refusal: null, status: null };
  }
  if (result.outcome === CallOutcome.CoreUnavailable) {
    return { failure: TEXTS.coreUnavailable, refusal: null, status: null };
  }
  if (result.outcome === CallOutcome.NotSent) {
    return { failure: TEXTS.actFailed, refusal: null, status: null };
  }
  // Every 409 and 403 of these operations carries the name of the contract's exception.
  const { status, body } = result.refusal as { status: number; body?: { exception?: string } };
  // A full cloud refuses every act but the security acts, which go into the reserve (E12).
  if (status === 507) {
    return { failure: TEXTS.cloudFull, refusal: null, status };
  }
  const name = body?.exception ?? null;
  const words = (REFUSALS as Readonly<Record<string, string>>)[name ?? ''];
  return { failure: words ?? TEXTS.actFailed, refusal: name, status };
}

/**
 * Reads one answer of the core for `useLoaded`.
 *
 * @param api - The client of the local API.
 * @param path - The operation's address.
 * @param input - The operation's input.
 * @returns The answer, or the words that say why there is none.
 */
export async function read<P extends OperationPath>(
  api: LocalApi,
  path: P,
  input: OperationInput<P>,
): Promise<Loaded<OperationAnswer<P>>> {
  const result = await api.call(path, input);
  if (result.outcome === CallOutcome.Done) {
    return { kind: 'ready', value: result.answer };
  }
  return {
    kind: 'failed',
    message:
      result.outcome === CallOutcome.CoreUnavailable ? TEXTS.coreUnavailable : TEXTS.readFailed,
  };
}

/**
 * Adds the display name to each person whom a list gives no full name.
 *
 * No record carries a full name (D-770). A list of the core therefore gives none for a person
 * whom another computer recorded until an exchange reads her person file. Until then, only her
 * own record gives the name that she chose.
 *
 * @param api - The client of the local API.
 * @param coordinator - Who reads each record.
 * @param people - The people as a list of the core gives them.
 * @returns The same people, unchanged where the full name is there or her record cannot be read.
 */
export async function withDisplayNames(
  api: LocalApi,
  coordinator: string,
  people: readonly PersonListItem[],
): Promise<readonly (PersonListItem & Named)[]> {
  return Promise.all(
    people.map(async (one) => {
      if (one.full_name !== '') {
        return one;
      }
      const input = { coordinator, person: one.person };
      const found = await read(api, '/synchronisation/get_person', input);
      return found.kind === 'ready' ? { ...one, display_name: found.value.display_name } : one;
    }),
  );
}

/**
 * Reads the active coordinators, each with a name that tells her apart.
 *
 * @param api - The client of the local API.
 * @param coordinator - Who asks.
 * @returns The coordinators, or the words that say why there are none.
 */
export async function readActiveCoordinators(
  api: LocalApi,
  coordinator: string,
): Promise<Loaded<readonly (PersonListItem & Named)[]>> {
  const input = { coordinator };
  const found = await read(api, '/synchronisation/list_active_coordinators', input);
  return found.kind === 'ready'
    ? { kind: 'ready', value: await withDisplayNames(api, coordinator, found.value) }
    : found;
}
