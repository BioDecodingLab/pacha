/**
 * The window's request to restart and install a downloaded version (UC-10 V5).
 *
 * A page asks with the identifier of the person who signed in, and the main process decides. It
 * asks the core whether an exchange runs, and it asks the pages whether any holds work that is not
 * saved. D-592 sets those two limits and no other. The page warns about other running work and
 * offers the restart, and the person decides (UC-10 V5.2). The page's own screen never offers the
 * restart in the two cases, and this class refuses it all the same, because any script that runs
 * in a page can call the bridge (S9 of D-1061).
 */

import {
  InstallUpdateOutcome,
  type InstallUpdateReply,
  type LocalApiReply,
  ReplyOutcome,
} from '../shared/bridge.ts';
import type { components } from '../shared/api/schema.ts';
import type { AppPages } from './app-pages.ts';
import type { UpdateInstall } from './update-install.ts';

type TaskKind = components['schemas']['TaskKind'];
type TaskState = components['schemas']['TaskState'];

/** The kind of task that an exchange of records is, as `list_background_tasks` names it. */
const EXCHANGE: TaskKind = 'Synchronisation';

/**
 * The states in which a task still holds its work. A task that is stopping has not reached a safe
 * point yet, so a restart would cut it as it cuts a running one.
 */
const HOLDING: readonly TaskState[] = ['Running', 'Stopping'];

/** Tells whether an exchange runs, or undefined when the core cannot say. */
export type ExchangeRunning = (member: string) => Promise<boolean | undefined>;

/**
 * Reads from the core's list of tasks whether an exchange runs.
 *
 * @param reply - What the local API answered to `list_background_tasks`.
 * @returns True when a task of kind Synchronisation is running or stopping, false when the list
 *   holds none, and undefined when the core did not answer with a list of tasks, so the caller
 *   cannot tell and must not install.
 */
export function exchangeRunningFrom(reply: LocalApiReply): boolean | undefined {
  if (reply.outcome !== ReplyOutcome.Answered || reply.status !== 200) {
    return undefined;
  }
  const { body } = reply;
  if (!Array.isArray(body)) {
    return undefined;
  }
  let running = false;
  for (const task of body as unknown[]) {
    if (typeof task !== 'object' || task === null || !('kind' in task) || !('state' in task)) {
      return undefined;
    }
    if (task.kind === EXCHANGE && HOLDING.includes(task.state as TaskState)) {
      running = true;
    }
  }
  return running;
}

/** Answers the pages' requests to restart and install. */
export class UpdateRestart {
  readonly #appPages: AppPages;
  readonly #install: UpdateInstall;
  readonly #exchangeRunning: ExchangeRunning;
  #unsavedWork = false;

  /**
   * Prepares the handler with no unsaved work.
   *
   * @param appPages - The window's own pages, the only senders it hears.
   * @param install - The install itself.
   * @param exchangeRunning - Asks the core whether an exchange runs.
   */
  constructor(appPages: AppPages, install: UpdateInstall, exchangeRunning: ExchangeRunning) {
    this.#appPages = appPages;
    this.#install = install;
    this.#exchangeRunning = exchangeRunning;
  }

  /** Whether a page holds work that is not saved. */
  get unsavedWork(): boolean {
    return this.#unsavedWork;
  }

  /**
   * Records what a page reports about its unsaved work.
   *
   * A report from a foreign page, or one that is no boolean, changes nothing.
   *
   * @param senderUrl - The address of the page that reports.
   * @param on - Whether the page holds work that is not saved.
   */
  reportUnsavedWork(senderUrl: string | undefined, on: unknown): void {
    if (senderUrl !== undefined && this.#appPages.contains(senderUrl) && typeof on === 'boolean') {
      this.#unsavedWork = on;
    }
  }

  /**
   * Installs the downloaded version now, unless work is in the way.
   *
   * @param senderUrl - The address of the page that asks.
   * @param member - The person who asks, as the page sent it.
   * @returns A refusal for a foreign page, or what the install did. A core that does not say
   *   whether an exchange runs counts as one that runs, since a cut exchange costs more than a
   *   later restart.
   */
  async answer(senderUrl: string | undefined, member: unknown): Promise<InstallUpdateReply> {
    if (
      senderUrl === undefined ||
      !this.#appPages.contains(senderUrl) ||
      typeof member !== 'string'
    ) {
      return { outcome: InstallUpdateOutcome.Refused };
    }
    const exchangeRunning = await this.#exchangeRunning(member);
    if (exchangeRunning === undefined) {
      return { outcome: InstallUpdateOutcome.CoreUnavailable };
    }
    return this.#install.restartNow({ exchangeRunning, unsavedWork: this.#unsavedWork });
  }
}
