/**
 * The window's request to restart and install a downloaded version (UC-10 V5).
 *
 * A page asks with the identifier of the person who signed in, and the main process decides. It
 * asks the core how many tasks run, and it asks the pages whether any holds work that is not
 * saved. The page's own screen never offers the restart in those cases (D-592), and this class
 * refuses it all the same, because any script that runs in a page can call the bridge (S9 of
 * D-1061).
 */

import {
  InstallUpdateOutcome,
  type InstallUpdateReply,
  type LocalApiReply,
  ReplyOutcome,
} from '../shared/bridge.ts';
import type { AppPages } from './app-pages.ts';
import type { UpdateInstall } from './update-install.ts';

/** Reads how many tasks the core runs now, or undefined when the core does not say. */
export type TasksRunning = (member: string) => Promise<number | undefined>;

/**
 * Reads how many tasks run from the core's answer to `get_update_offer`.
 *
 * @param reply - What the local API answered.
 * @returns The count of `background_work_running`, or undefined when the core did not answer with
 *   an offer, so the caller cannot tell and must not install.
 */
export function tasksRunningFrom(reply: LocalApiReply): number | undefined {
  if (reply.outcome !== ReplyOutcome.Answered || reply.status !== 200) {
    return undefined;
  }
  const { body } = reply;
  if (typeof body !== 'object' || body === null || !('background_work_running' in body)) {
    return undefined;
  }
  const running = body.background_work_running;
  return typeof running === 'number' && Number.isSafeInteger(running) && running >= 0
    ? running
    : undefined;
}

/** Answers the pages' requests to restart and install. */
export class UpdateRestart {
  readonly #appPages: AppPages;
  readonly #install: UpdateInstall;
  readonly #tasksRunning: TasksRunning;
  #unsavedWork = false;

  /**
   * Prepares the handler with no unsaved work.
   *
   * @param appPages - The window's own pages, the only senders it hears.
   * @param install - The install itself.
   * @param tasksRunning - Asks the core how many tasks run.
   */
  constructor(appPages: AppPages, install: UpdateInstall, tasksRunning: TasksRunning) {
    this.#appPages = appPages;
    this.#install = install;
    this.#tasksRunning = tasksRunning;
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
   * @returns A refusal for a foreign page, or what the install did. A core that does not say how
   *   many tasks run counts as work that runs, since a cut exchange costs more than a later restart.
   */
  async answer(senderUrl: string | undefined, member: unknown): Promise<InstallUpdateReply> {
    if (
      senderUrl === undefined ||
      !this.#appPages.contains(senderUrl) ||
      typeof member !== 'string'
    ) {
      return { outcome: InstallUpdateOutcome.Refused };
    }
    const running = await this.#tasksRunning(member);
    if (running === undefined) {
      return { outcome: InstallUpdateOutcome.CoreUnavailable };
    }
    const answer = await this.#install.restartNow({
      backgroundWorkRunning: running,
      unsavedWork: this.#unsavedWork,
    });
    return answer;
  }
}
