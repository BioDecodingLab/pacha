/**
 * Watches the person's background work while no window is open, so that the computer stays awake
 * only while heavy work runs (S8 of D-1061).
 *
 * Closing the window keeps PACHA working in the tray (D-1060), and then no page reports heavy
 * work. The main process asks the core itself. It asks who uses PACHA and lists that person's
 * background work, every half minute, since a queued run starts by itself after the one before it
 * ends. An answer that fails changes nothing, so a busy core never lets the computer sleep in the
 * middle of a run. The watch asks no more once a window opens, because the window's pill then
 * reports again.
 */

import type { EventEmitter } from 'node:events';

import type { components } from '../shared/api/schema.ts';
import { HttpMethod, type LocalApiReply, ReplyOutcome } from '../shared/bridge.ts';
import { type BackgroundTask, heavyWorkRuns } from '../shared/heavy-work.ts';

/** How long the watch waits between two looks at the background work. */
export const CHECK_EVERY_MS = 30_000;

/** Sends one call to the core with the launch key, as `LocalApiClient` does. */
export interface CoreCalls {
  /**
   * Sends the call.
   *
   * @param call - The method, path and input.
   * @returns The core's answer, a refusal, or the news that no core answers.
   */
  send(call: unknown): Promise<LocalApiReply>;
}

/** The part of the keeper that the watch orders, so tests plug in a fake (C12 of D-1066). */
export interface Keeper {
  /**
   * Holds or releases the power-save blocker.
   *
   * @param on - Whether heavy work runs.
   */
  set(on: boolean): void;
}

type SignedIn = components['schemas']['SignedInPerson'] | null;

// The core checks each answer against its operation's declared type and answers 500 when the
// answer breaks it (CoreFault), so an answered 200 is read by the generated type.
async function answerOf(
  core: CoreCalls,
  path: string,
  input: object,
): Promise<{ readonly answer: unknown } | undefined> {
  const reply = await core.send({ method: HttpMethod.Post, path, body: input });
  return reply.outcome === ReplyOutcome.Answered && reply.status === 200
    ? { answer: reply.body }
    : undefined;
}

/**
 * Tells whether the core shows heavy work of the person who uses PACHA.
 *
 * @param core - The core of this launch, or none while no core runs.
 * @returns True or false, or undefined when the core does not say, so the caller keeps what it
 *   knew.
 */
export async function heavyWorkOf(core: CoreCalls | undefined): Promise<boolean | undefined> {
  if (core === undefined) {
    // No core runs, so no work of it runs either.
    return false;
  }
  const signedIn = await answerOf(core, '/synchronisation/get_signed_in_person', {});
  if (signedIn === undefined) {
    return undefined;
  }
  const person = signedIn.answer as SignedIn;
  if (person === null) {
    // A computer without a person holds no background work of anybody.
    return false;
  }
  const listed = await answerOf(core, '/desktop_shell/list_background_tasks', {
    member: person.person,
  });
  return listed === undefined ? undefined : heavyWorkRuns(listed.answer as BackgroundTask[]);
}

/** Looks at the background work from the moment the last window closes until one opens. */
export class ClosedWindowWatch {
  readonly #core: () => CoreCalls | undefined;
  readonly #keeper: Keeper;
  // Each start and stop takes a new turn, so a late answer of an earlier watch is dropped.
  #turn = 0;
  #next: ReturnType<typeof setTimeout> | undefined;

  /**
   * Prepares the watch without looking.
   *
   * @param core - Gives the core of this launch, or none while no core runs.
   * @param keeper - Holds the power-save blocker.
   */
  constructor(core: () => CoreCalls | undefined, keeper: Keeper) {
    this.#core = core;
    this.#keeper = keeper;
  }

  /** Looks now, and then every `CHECK_EVERY_MS` until `stop`. */
  start(): void {
    this.stop();
    void this.#look(this.#turn);
  }

  /** Looks no more, and drops the answer of a look that still runs. */
  stop(): void {
    this.#turn += 1;
    clearTimeout(this.#next);
  }

  async #look(turn: number): Promise<void> {
    const runs = await heavyWorkOf(this.#core());
    if (turn !== this.#turn) {
      return;
    }
    if (runs !== undefined) {
      this.#keeper.set(runs);
    }
    // The next look waits until this one ended, so two answers never arrive out of order.
    this.#next = setTimeout(() => {
      void this.#look(turn);
    }, CHECK_EVERY_MS);
  }
}

/**
 * Starts the watch when the last window closes and stops it when a window opens or PACHA quits.
 *
 * The listener on «window-all-closed» also keeps PACHA in the tray, because without a listener on
 * that event Electron would quit (D-1060).
 *
 * @param app - Electron's application, or a plain emitter in tests (C12 of D-1066).
 * @param watch - The watch of the person's heavy work.
 */
export function watchWhileNoWindow(
  app: Pick<EventEmitter, 'on'>,
  watch: Pick<ClosedWindowWatch, 'start' | 'stop'>,
): void {
  app.on('window-all-closed', () => {
    watch.start();
  });
  // A window that opens reports heavy work through its pill, so the watch hands over to it.
  app.on('browser-window-created', () => {
    watch.stop();
  });
  app.on('before-quit', () => {
    watch.stop();
  });
}
