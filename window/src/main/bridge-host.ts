/**
 * The main process's side of the bridge: it answers each page's call to the local API.
 *
 * The host refuses a call from any page that the window did not load, and it answers that no
 * core is available until the core's start connects a client (S9 of D-1061).
 */

import { type LocalApiReply, RefusalReason, ReplyOutcome } from '../shared/bridge.ts';
import type { AppPages } from './app-pages.ts';
import type { LocalApiClient } from './local-api-client.ts';

/** Answers the bridge's calls for one launch of the window. */
export class BridgeHost {
  readonly #appPages: AppPages;
  #localApi: LocalApiClient | undefined;

  /**
   * Starts the host with no core connected.
   *
   * @param appPages - The window's own pages, the only senders the host answers.
   */
  constructor(appPages: AppPages) {
    this.#appPages = appPages;
  }

  /**
   * Connects the client of a started core, or disconnects it when the core stops.
   *
   * @param localApi - The client of the core's local API, or undefined once the core stopped.
   */
  connect(localApi: LocalApiClient | undefined): void {
    this.#localApi = localApi;
  }

  /**
   * Answers one call of a page.
   *
   * @param senderUrl - The address of the page that sent the call, as Electron reports it.
   * @param call - What the page sent.
   * @returns A refusal for a foreign page, the news that no core answers, or the core's answer.
   */
  async answer(senderUrl: string | undefined, call: unknown): Promise<LocalApiReply> {
    if (senderUrl === undefined || !this.#appPages.contains(senderUrl)) {
      return { outcome: ReplyOutcome.Refused, reason: RefusalReason.UnknownPage };
    }
    if (this.#localApi === undefined) {
      return { outcome: ReplyOutcome.CoreUnavailable };
    }
    return this.#localApi.send(call);
  }
}
