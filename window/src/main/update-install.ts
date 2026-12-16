/**
 * The install of a downloaded version at the next start (D-592).
 *
 * The core downloads a version and checks its signature (task U1, REL-KEY). This class installs
 * only the version that the core still names at the next start, after it checks the signed record
 * and the package once more (`ready-update.ts`). Installation and self-update stay in Electron
 * (D-1059), and a failed install leaves PACHA as it was, so a person never loses the version
 * that works.
 */

import { InstallUpdateOutcome, type InstallUpdateReply } from '../shared/bridge.ts';
import type { ReadyUpdate } from './ready-update.ts';
import { decideInstall, type WorkState } from './update-gate.ts';
import type { PackageInstaller } from './update-installers.ts';

/** What the install needs from the main process. */
export interface UpdateInstallParts {
  /** Asks the core which downloaded version may install now. */
  readonly ask: () => Promise<ReadyUpdate | undefined>;
  /** Installs the version that the core named. */
  readonly installer: PackageInstaller;
  /** Stops the core and closes its files, so no second core opens them (D-1057). */
  readonly stopCore: () => Promise<void>;
  /** Starts the core again after an install that failed. */
  readonly startCore: () => Promise<void>;
}

/** The answer to a request to restart and install, as the main process holds it. */
export type RestartAnswer = InstallUpdateReply;

/** Installs the version that waits, at the next start or when the person asks to restart. */
export class UpdateInstall {
  readonly #parts: UpdateInstallParts;

  /**
   * Prepares the install.
   *
   * @param parts - The check, the installer and the core's stop and start.
   */
  constructor(parts: UpdateInstallParts) {
    this.#parts = parts;
  }

  /**
   * Installs the downloaded version at the start of PACHA, before any core runs.
   *
   * Nothing runs yet at a start, so no exchange and no work that is not saved can be cut short.
   *
   * @returns True when the install started, which means that this process ends and a new PACHA
   *   starts. False when no version waits, or when the question to the core or the install failed;
   *   PACHA then starts as it is, and the next start tries again.
   */
  async atStart(): Promise<boolean> {
    try {
      // The question sits inside the try block: it reads the public half and the folder of
      // downloads, and a fault there must not keep the window and the tray icon from opening.
      const update = await this.#parts.ask();
      if (update === undefined) {
        return false;
      }
      await this.#parts.installer.install(update);
      return true;
    } catch (error: unknown) {
      this.#report(error);
      return false;
    }
  }

  /**
   * Installs the downloaded version now, when the person asked to restart and nothing is in the way.
   *
   * @param state - Whether the core runs an exchange, and whether a page holds work that is not saved.
   * @returns What happened. An install that waits changes nothing, and the person asks again when
   *   the work has ended. A question to the core that fails ends as `Failed` and leaves the core
   *   running.
   */
  async restartNow(state: WorkState): Promise<RestartAnswer> {
    const decision = decideInstall(state);
    if (!decision.install) {
      return { outcome: InstallUpdateOutcome.Waiting, reason: decision.waitingFor };
    }
    let update: ReadyUpdate | undefined;
    try {
      update = await this.#parts.ask();
    } catch (error: unknown) {
      // The core still runs, so nothing needs to start again; the page gets an outcome to show.
      this.#report(error);
      return { outcome: InstallUpdateOutcome.Failed };
    }
    if (update === undefined) {
      return { outcome: InstallUpdateOutcome.NothingReady };
    }
    await this.#parts.stopCore();
    try {
      await this.#parts.installer.install(update);
      return { outcome: InstallUpdateOutcome.Started };
    } catch (error: unknown) {
      this.#report(error);
      await this.#parts.startCore();
      return { outcome: InstallUpdateOutcome.Failed };
    }
  }

  #report(error: unknown): void {
    // The reason holds no key: the installer names files and versions only.
    process.stderr.write(`PACHA could not install the new version: ${String(error)}\n`);
  }
}
