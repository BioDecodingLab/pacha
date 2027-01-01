/**
 * The pages' typed client of the local API, through the bridge of the preload script.
 *
 * Every operation of the catalog has one address, which the page calls with POST and a JSON
 * input (S1 of D-1061). The types of each input, answer and refusal come from the TypeScript
 * types that openapi-typescript generates from the local API's OpenAPI document, so a screen
 * compiles only against addresses and inputs that the core serves (D-1050). The main process
 * adds the launch key to every call, so no page ever holds it (S9 of D-1061).
 */

import {
  HttpMethod,
  type PachaBridge,
  type RefusalReason,
  ReplyOutcome,
} from '../../shared/bridge.ts';
import type { paths } from '../../shared/api/schema.ts';
import { readListChanged, type ShellList } from '../../shared/api/shell-lists.ts';

/** The address of one operation of the catalog, such as `/desktop_shell/list_notices`. */
export type OperationPath = Extract<keyof paths, string>;

type Operation<P extends OperationPath> = paths[P]['post'];

type Responses<P extends OperationPath> = Operation<P>['responses'];

type JsonBody<R> = R extends { readonly content: { readonly 'application/json': infer B } }
  ? B
  : undefined;

/** The input of an operation, as its address takes it. */
export type OperationInput<P extends OperationPath> =
  Operation<P>['requestBody']['content']['application/json'];

/** The answer of an operation that succeeded; an operation that answers 204 gives none. */
export type OperationAnswer<P extends OperationPath> =
  Responses<P> extends { readonly 200: infer R } ? JsonBody<R> : undefined;

type RefusalStatus<P extends OperationPath> = Exclude<keyof Responses<P>, 200 | 204> & number;

/** A refusal of an operation: its HTTP status and the body that the contract gives it. */
export type OperationRefusal<P extends OperationPath> = {
  readonly [S in RefusalStatus<P>]: {
    readonly status: S;
    readonly body: JsonBody<Responses<P>[S]>;
  };
}[RefusalStatus<P>];

/** How one call ended. */
export const CallOutcome = {
  /** The operation succeeded and gave its answer. */
  Done: 'done',
  /** The core refused the operation, such as an act outside the person's role. */
  Refused: 'refused',
  /** No core answers yet, or the core stopped answering. */
  CoreUnavailable: 'core-unavailable',
  /** The main process refused to send the call, such as a call from a foreign page. */
  NotSent: 'not-sent',
} as const;

/** The result of one call, which a screen reads by its outcome. */
export type OperationResult<P extends OperationPath> =
  | { readonly outcome: typeof CallOutcome.Done; readonly answer: OperationAnswer<P> }
  | { readonly outcome: typeof CallOutcome.Refused; readonly refusal: OperationRefusal<P> }
  | { readonly outcome: typeof CallOutcome.CoreUnavailable }
  | { readonly outcome: typeof CallOutcome.NotSent; readonly reason: RefusalReason };

/** What a screen needs of the core: the operations and the news of what changed. */
export interface LocalApi {
  /**
   * Calls one operation of the catalog.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns How the call ended; the promise never rejects.
   */
  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>>;
  /**
   * Listens to what the core announces as changed: the lists of the Desktop shell and the
   * exchange.
   *
   * @param listener - Receives each name.
   * @returns A function that stops the listening.
   */
  onListChanged(listener: (list: ShellList) => void): () => void;
}

// HTTP's success statuses that the contract gives an operation: 200 with an answer, or 204.
const SUCCESS_STATUSES: ReadonlySet<number> = new Set([200, 204]);

/**
 * Makes the client that reaches the core through the preload script's bridge.
 *
 * The core checks each answer against its operation's declared type and answers 500 when the
 * answer breaks it (CoreFault), so the client reads an answer by the generated type without
 * checking it again.
 *
 * @param bridge - The bridge of the preload script; tests hand in a fake.
 * @returns The client.
 */
export function bridgeLocalApi(bridge: PachaBridge): LocalApi {
  return {
    call: async <P extends OperationPath>(
      path: P,
      input: OperationInput<P>,
    ): Promise<OperationResult<P>> => {
      const reply = await bridge.request({ method: HttpMethod.Post, path, body: input });
      switch (reply.outcome) {
        case ReplyOutcome.CoreUnavailable:
          return { outcome: CallOutcome.CoreUnavailable };
        case ReplyOutcome.Refused:
          return { outcome: CallOutcome.NotSent, reason: reply.reason };
        case ReplyOutcome.Answered:
          return SUCCESS_STATUSES.has(reply.status)
            ? { outcome: CallOutcome.Done, answer: reply.body as OperationAnswer<P> }
            : {
                outcome: CallOutcome.Refused,
                refusal: { status: reply.status, body: reply.body } as OperationRefusal<P>,
              };
      }
    },
    onListChanged: (listener) =>
      bridge.onCoreMessage((text) => {
        const list = readListChanged(text);
        if (list !== undefined) {
          listener(list);
        }
      }),
  };
}
