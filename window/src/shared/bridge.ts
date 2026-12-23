/**
 * The bridge between the window's pages and its main process (S9 of D-1061).
 *
 * A page never holds the launch key and never opens a connection to the core. A page asks the
 * main process for each call, and the main process sends it to the local API with the key. The
 * reason is a browser's limits: a page's WebSocket sets no custom header, and a cross-origin
 * request first sends a preflight that carries no Authorization header, so a page could not
 * present the key itself.
 */

/** The channels between the pages and the main process. */
export const BridgeChannel = {
  /** A page asks the main process to send one call to the local API. */
  Request: 'pacha:local-api-request',
  /** The main process hands a page one message that the core pushed over its WebSocket. */
  CoreMessage: 'pacha:core-message',
  /** A page tells the main process whether heavy work runs, to keep the computer awake. */
  KeepAwake: 'pacha:keep-awake',
  /** A page asks the main process to restart and install the version that waits (UC-10 V5). */
  InstallUpdate: 'pacha:install-update',
  /** A page tells the main process whether it holds work that is not saved (D-592). */
  UnsavedWork: 'pacha:unsaved-work',
} as const;

/** One of the bridge's channels. */
export type BridgeChannel = (typeof BridgeChannel)[keyof typeof BridgeChannel];

/** The HTTP methods that a page may ask for. */
export const HttpMethod = {
  Get: 'GET',
  Post: 'POST',
  Put: 'PUT',
  Patch: 'PATCH',
  Delete: 'DELETE',
} as const;

/** One of the HTTP methods that a page may ask for. */
export type HttpMethod = (typeof HttpMethod)[keyof typeof HttpMethod];

/** A call that reads with GET, which HTTP sends without an input. */
interface ReadingCall {
  /** The HTTP method GET. */
  readonly method: typeof HttpMethod.Get;
  /** The address's path on the local API, such as `/list_cards`; it starts with one slash. */
  readonly path: string;
  /** Always absent, so the compiler refuses a GET with an input. */
  readonly body?: undefined;
}

/** A call with any other method, which may carry an input. */
interface SendingCall {
  /** The HTTP method of the address. */
  readonly method: Exclude<HttpMethod, typeof HttpMethod.Get>;
  /** The address's path on the local API, such as `/import_card`; it starts with one slash. */
  readonly path: string;
  /** The input, sent as JSON; a call without input sends no body. */
  readonly body?: unknown;
}

/** One call of a page to the local API. */
export type LocalApiCall = ReadingCall | SendingCall;

/** How the main process ended a page's call. */
export const ReplyOutcome = {
  /** The local API answered, with any status. */
  Answered: 'answered',
  /** The main process refused to send the call. */
  Refused: 'refused',
  /** No core answers yet, or the core stopped answering. */
  CoreUnavailable: 'core-unavailable',
} as const;

/** Why the main process refused to send a page's call. */
export const RefusalReason = {
  /** The call lacks a known method or a path, its body cannot travel as JSON, or a GET has one. */
  InvalidCall: 'invalid-call',
  /** The path names no address of the local API, such as an address on another host. */
  OutsideLocalApi: 'outside-local-api',
  /** The call came from a page that the window did not load. */
  UnknownPage: 'unknown-page',
} as const;

/** One of the reasons for a refusal. */
export type RefusalReason = (typeof RefusalReason)[keyof typeof RefusalReason];

/** The main process's reply to one call. */
export type LocalApiReply =
  | {
      readonly outcome: typeof ReplyOutcome.Answered;
      readonly status: number;
      readonly body: unknown;
    }
  | { readonly outcome: typeof ReplyOutcome.Refused; readonly reason: RefusalReason }
  | { readonly outcome: typeof ReplyOutcome.CoreUnavailable };

/** Why a restart to install a version waits (D-592). */
export const UpdateWait = {
  /** The core runs an exchange of records. */
  ExchangeRunning: 'exchange-running',
  /** A page holds work that is not saved. */
  UnsavedWork: 'unsaved-work',
} as const;

/** One of the reasons why a restart waits. */
export type UpdateWait = (typeof UpdateWait)[keyof typeof UpdateWait];

/** How a request to restart and install ended. */
export const InstallUpdateOutcome = {
  /** The install started, and PACHA is quitting to start the new version. */
  Started: 'started',
  /** The restart waits for work, which `reason` names, and nothing changed. */
  Waiting: 'waiting',
  /** No downloaded version passes the core's check. */
  NothingReady: 'nothing-ready',
  /** The install failed, and the old version runs on. */
  Failed: 'failed',
  /** The call came from a page that the window did not load, or held no person. */
  Refused: 'refused',
  /** No core answers, so the main process cannot tell whether an exchange runs. */
  CoreUnavailable: 'core-unavailable',
} as const;

/** The main process's answer to a request to restart and install. */
export type InstallUpdateReply =
  | { readonly outcome: typeof InstallUpdateOutcome.Waiting; readonly reason: UpdateWait }
  | {
      readonly outcome: Exclude<
        (typeof InstallUpdateOutcome)[keyof typeof InstallUpdateOutcome],
        typeof InstallUpdateOutcome.Waiting
      >;
    };

/** What the preload script hands every page as `window.pacha`. */
export interface PachaBridge {
  /**
   * Sends one call to the local API through the main process.
   *
   * @param call - The method, path and input of the call.
   * @returns The core's answer, a refusal, or the news that no core answers.
   */
  request(call: LocalApiCall): Promise<LocalApiReply>;
  /**
   * Listens to the messages that the core pushes over its WebSocket.
   *
   * @param listener - Receives each message's text.
   * @returns A function that stops the listening.
   */
  onCoreMessage(listener: (message: string) => void): () => void;
  /**
   * Tells the main process whether heavy work runs, so that it keeps the computer awake while
   * the work lasts (S8 of D-1061).
   *
   * @param on - True while a training, an evaluation or an inference runs.
   */
  keepAwake(on: boolean): void;
  /**
   * Asks the main process to restart PACHA and install the version that waits. The main process
   * installs only when no exchange runs and no page holds work that is not saved. The page warns
   * about other running work before it asks, and the person decides (UC-10 V5.2).
   *
   * @param member - The person who asks.
   * @returns What happened; a restart that waits changes nothing.
   */
  installUpdate(member: string): Promise<InstallUpdateReply>;
  /**
   * Tells the main process whether this page holds work that is not saved, so that a restart
   * waits for it (D-592).
   *
   * @param on - True while the page holds such work.
   */
  reportUnsavedWork(on: boolean): void;
  /**
   * Gives the path on this computer of a file that the person chose in a file field, since the
   * page cannot read it and the core takes a brought photo by its path (UC-49 main.create.1).
   *
   * @param file - The chosen file.
   * @returns The path, or an empty text for a file made in the page.
   */
  pathOfFile(file: File): string;
}
