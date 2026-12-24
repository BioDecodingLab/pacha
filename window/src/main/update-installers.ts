/**
 * The install of a checked version, one way for each system (D-592, D-1050).
 *
 * electron-updater installs on Linux, where it replaces the AppImage, and on Windows, where it
 * runs the NSIS installer silently for the person alone. It installs on macOS only from a zip
 * that a signed app takes, and PACHA's disk image carries an ad hoc signature (C47 of D-1075),
 * so macOS gets an installer of PACHA's own that copies the app out of the disk image, as a
 * person does. Each way takes only the version that the core named after its check, and each
 * checks the package's SHA-512 against the one that the core computed (C50 of D-1075).
 */

import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { mkdtemp, rename, rm, rmdir } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import type { AppUpdater } from 'electron-updater';

import type { ReadyUpdate, RunProgram } from './ready-update.ts';
import { semanticVersion, UpdateFeed } from './update-feed.ts';

/** Installs the version that the core named and starts it; the process ends after it. */
export interface PackageInstaller {
  /**
   * Installs one checked version.
   *
   * @param update - The version, with the installer that the core checked.
   * @returns When the install has started and this process may end. A new PACHA starts by itself.
   * @throws When the install fails; the old version stays as it was, or is restored.
   */
  install(update: ReadyUpdate): Promise<void>;
}

/** The install failed, and the version that runs is still the old one. */
export class InstallError extends Error {
  override readonly name = 'InstallError';
}

/** The part of electron-updater that PACHA uses, so tests plug in a fake (C12 of D-1066). */
export interface Updater {
  /**
   * Points the updater at a feed.
   *
   * @param url - The feed's base address.
   */
  configure(url: string): void;
  /**
   * Reads the feed's description of the version.
   *
   * @returns The version that the feed offers, or undefined when it is no newer than this one.
   */
  check(): Promise<string | undefined>;
  /** Downloads the offered installer and checks it against the feed's SHA-512. */
  download(): Promise<void>;
  /**
   * Starts the installer, quits this process and starts the new version.
   *
   * @throws InstallError When the install did not start. This process then runs on, as it was.
   */
  quitAndInstall(): void;
}

/** The part of electron-updater's event emitter that tells of a failed install. */
export interface ErrorEvents {
  /** Listens to the updater's «error» event. */
  on(event: 'error', listener: (error: Error) => void): unknown;
  /** Stops listening to it. */
  off(event: 'error', listener: (error: Error) => void): unknown;
}

/**
 * Runs the updater's install and throws when the updater reports that it failed.
 *
 * electron-updater's `quitAndInstall` never throws when its install fails: it catches the fault,
 * announces it as an «error» event, and returns without quitting. Without this listener, PACHA
 * would take the failed install for a started one and end with no window and no core (D-592).
 *
 * @param events - The updater's events.
 * @param quitAndInstall - Calls the updater's own `quitAndInstall`, which announces a failure
 *   synchronously, before it returns.
 * @throws InstallError When an «error» event came during the call, with the updater's reason.
 */
export function quitAndInstallOrThrow(events: ErrorEvents, quitAndInstall: () => void): void {
  const failures: Error[] = [];
  const remember = (error: Error): void => {
    failures.push(error);
  };
  events.on('error', remember);
  try {
    quitAndInstall();
  } finally {
    events.off('error', remember);
  }
  const [failure] = failures;
  if (failure !== undefined) {
    throw new InstallError(`The updater could not start the install: ${failure.message}`);
  }
}

/**
 * The members of electron-updater's `autoUpdater` that PACHA uses, so that a test plugs in a
 * stand-in for the real updater (C12 of D-1066).
 */
export interface ElectronAutoUpdater extends ErrorEvents {
  /** Whether the updater downloads an offered version by itself. */
  autoDownload: boolean;
  /** Whether the updater installs a downloaded version when the app quits. */
  autoInstallOnAppQuit: boolean;
  /** Whether the updater may install an older version. */
  allowDowngrade: boolean;
  /** Whether the updater may follow a web installer. */
  disableWebInstaller: boolean;
  /** Whether the updater downloads only whole files, never the differences. */
  disableDifferentialDownload: boolean;
  /** Points the updater at a feed. */
  setFeedURL(options: { readonly provider: 'generic'; readonly url: string }): void;
  /** Reads the feed; gives null when this build checks no feed. */
  checkForUpdates(): Promise<{
    readonly isUpdateAvailable: boolean;
    readonly updateInfo: { readonly version: string };
  } | null>;
  /** Downloads the offered installer. */
  downloadUpdate(): Promise<unknown>;
  /** Starts the installer; announces a failure as an «error» event and returns. */
  quitAndInstall(isSilent: boolean, isForceRunAfter: boolean): void;
}

// The package is a CommonJS module whose named exports an ES module cannot see at run time, so it
// loads through `require`.
function loadAutoUpdater(): ElectronAutoUpdater {
  const load = createRequire(import.meta.url);
  const { autoUpdater } = load('electron-updater') as { autoUpdater: AppUpdater };
  return autoUpdater;
}

/**
 * Wraps electron-updater's `autoUpdater` as the `Updater` that PACHA uses.
 *
 * @param autoUpdater - The updater to wrap; electron-updater's own by default.
 * @returns The updater, set to download and install only when PACHA asks, never to downgrade and
 *   never to follow a web installer.
 */
export function electronUpdater(autoUpdater: ElectronAutoUpdater = loadAutoUpdater()): Updater {
  autoUpdater.autoDownload = false;
  autoUpdater.autoInstallOnAppQuit = false;
  autoUpdater.allowDowngrade = false;
  autoUpdater.disableWebInstaller = true;
  // The feed holds no block map, and the core has the whole file already.
  autoUpdater.disableDifferentialDownload = true;
  return {
    configure: (url) => {
      autoUpdater.setFeedURL({ provider: 'generic', url });
    },
    check: async () => {
      const result = await autoUpdater.checkForUpdates();
      return result?.isUpdateAvailable === true ? result.updateInfo.version : undefined;
    },
    download: async () => {
      await autoUpdater.downloadUpdate();
    },
    // Silent: the person sees no installer. Run after: the new version starts by itself.
    quitAndInstall: () => {
      quitAndInstallOrThrow(autoUpdater, () => {
        autoUpdater.quitAndInstall(true, true);
      });
    },
  };
}

/** What the installers on Linux and Windows need from the main process. */
export interface UpdaterInstallerParts {
  /** The updater that installs. */
  readonly updater: Updater;
  /** Starts the feed that serves the version; the real feed by default. */
  readonly startFeed?: (update: ReadyUpdate) => Promise<UpdateFeed>;
  /**
   * Lets the new version start while this process still quits, which it could not if this
   * process held the single-instance lock.
   */
  readonly beforeQuit: () => void;
  /**
   * Takes the single-instance lock again after an install that did not start, since this process
   * then runs on and the next launch must find it.
   */
  readonly afterFailedInstall: () => void;
}

/** Installs through electron-updater, behind PACHA's own feed. */
export class UpdaterInstaller implements PackageInstaller {
  readonly #parts: UpdaterInstallerParts;

  /**
   * Prepares the installer.
   *
   * @param parts - The updater and what the install needs from the main process.
   */
  constructor(parts: UpdaterInstallerParts) {
    this.#parts = parts;
  }

  /**
   * Serves the version on the loopback address, downloads it from there and installs it.
   *
   * @param update - The version that the core named, with its installer.
   * @throws InstallError When the updater finds another version, or the install does not start.
   */
  async install(update: ReadyUpdate): Promise<void> {
    const {
      updater,
      beforeQuit,
      afterFailedInstall,
      startFeed = (version) => UpdateFeed.start(version),
    } = this.#parts;
    const feed = await startFeed(update);
    try {
      updater.configure(feed.url);
      const offered = await updater.check();
      if (offered !== semanticVersion(update.version)) {
        throw new InstallError(
          `The updater found version ${offered ?? 'none'}, and the core named ${update.version}.`,
        );
      }
      // The updater checks the file against the SHA-512 that the feed names.
      await updater.download();
    } finally {
      await feed.close();
    }
    beforeQuit();
    try {
      updater.quitAndInstall();
    } catch (error: unknown) {
      afterFailedInstall();
      throw error;
    }
  }
}

/**
 * Computes the SHA-512 of a file.
 *
 * @param file - The installer.
 * @returns The digest in base64, as the core writes it.
 */
export function sha512Of(file: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const hash = createHash('sha512');
    createReadStream(file)
      .on('error', reject)
      .on('data', (chunk) => hash.update(chunk))
      .on('end', () => {
        resolve(hash.digest('base64'));
      });
  });
}

/** What the macOS installer needs from the main process. */
export interface DiskImageInstallerParts {
  /** Runs `hdiutil`, `ditto` and `rm`. */
  readonly run: RunProgram;
  /** The installed app, the folder `PACHA.app` that holds this process's program. */
  readonly bundle: string;
  /** Starts the new app and ends this process. */
  readonly relaunch: () => void;
  /** The temporary folder in which the disk image mounts; the system's by default. */
  readonly temporary?: string;
}

const APP_IN_IMAGE = 'PACHA.app';

/** Installs on macOS the way a person does: it copies the app out of the disk image. */
export class DiskImageInstaller implements PackageInstaller {
  readonly #parts: DiskImageInstallerParts;

  /**
   * Prepares the installer.
   *
   * @param parts - The programs to run and the app to replace.
   */
  constructor(parts: DiskImageInstallerParts) {
    this.#parts = parts;
  }

  /**
   * Mounts the disk image, swaps the app for the one in it and starts the new app.
   *
   * The remove of the old app after the swap, the remove of a half-made copy and the detach of the
   * disk image are cleanup. After the swap the new app is in place, so a cleanup that fails changes
   * nothing about the result, and after a failed copy it never hides the copy's error.
   *
   * @param update - The disk image that the core checked.
   */
  async install(update: ReadyUpdate): Promise<void> {
    const { run, bundle, relaunch, temporary = tmpdir() } = this.#parts;
    if ((await sha512Of(update.packagePath)) !== update.sha512) {
      throw new InstallError('The disk image changed after the core checked it.');
    }
    const mount = await mkdtemp(join(temporary, 'pacha-update-'));
    const env = process.env;
    try {
      await run(
        'hdiutil',
        ['attach', '-nobrowse', '-readonly', '-mountpoint', mount, update.packagePath],
        env,
      );
    } catch (error: unknown) {
      // Nothing is attached, so only the empty folder that was made for the mount remains. rmdir
      // refuses a folder with content, so it never reaches into an image that did attach.
      await rmdir(mount).catch(() => undefined);
      throw error;
    }
    const fresh = `${bundle}.new`;
    const previous = `${bundle}.previous`;
    try {
      // A copy that an earlier attempt left and rm refuses fails this install, since ditto would
      // write the new app into it.
      await this.#removeApp(fresh, env);
      // ditto keeps the app's signature, links and permissions, which a plain copy may not.
      await run('ditto', [join(mount, APP_IN_IMAGE), fresh], env);
      await this.#removeApp(previous, env);
      await rename(bundle, previous);
      try {
        await rename(fresh, bundle);
      } catch (error: unknown) {
        // The old app returns, so a failed install leaves PACHA as it was.
        await rename(previous, bundle);
        throw error;
      }
      await this.#discardApp(previous, env);
    } finally {
      await this.#discardApp(fresh, env);
      await this.#cleanUp(mount, env);
    }
    relaunch();
  }

  /**
   * Removes an app and everything in it; a path that does not exist is no error.
   *
   * The system's rm does the work, as ditto does the copy. Electron's fs reads the archive
   * app.asar inside an app as a folder, so its recursive remove fails with ENOTEMPTY on every
   * installed PACHA (D-592).
   *
   * @param app - The app's folder, such as `PACHA.app`.
   * @param env - The environment of the programs.
   */
  async #removeApp(app: string, env: NodeJS.ProcessEnv): Promise<void> {
    await this.#parts.run('rm', ['-rf', app], env);
  }

  /**
   * Removes an app as cleanup, and never throws.
   *
   * A thrown error here would report a failed install although the new app is in place, or would
   * hide the copy's own error and skip the detach of the disk image (C10 of D-1066, D-592).
   *
   * @param app - The old app after the swap, or a half-made copy.
   * @param env - The environment of the programs.
   */
  async #discardApp(app: string, env: NodeJS.ProcessEnv): Promise<void> {
    try {
      await this.#removeApp(app, env);
    } catch (error: unknown) {
      process.stderr.write(`PACHA could not remove ${app}: ${String(error)}\n`);
    }
  }

  /**
   * Detaches the disk image and removes its mount folder, and never throws.
   *
   * A thrown error here would replace the install's result: the new app is already in place after
   * a good swap, and the copy's own error is the one to report after a bad one (C10 of D-1066,
   * D-592).
   *
   * @param mount - The folder where the disk image is attached.
   * @param env - The environment of the programs.
   */
  async #cleanUp(mount: string, env: NodeJS.ProcessEnv): Promise<void> {
    const { run } = this.#parts;
    try {
      try {
        await run('hdiutil', ['detach', mount], env);
      } catch {
        // macOS refuses a plain detach with «Resource busy» while Spotlight or another program
        // holds the volume; -force ends that hold, as electron-builder's own disk image code does.
        await run('hdiutil', ['detach', '-force', mount], env);
      }
      await rm(mount, { recursive: true, force: true });
    } catch (error: unknown) {
      // A detach that fails twice skips the remove, so an image that is still attached keeps its
      // mount folder, and a recursive remove never reaches into it.
      process.stderr.write(
        `PACHA could not detach the disk image or remove its folder: ${String(error)}\n`,
      );
    }
  }
}

/** The installers, one for each system that PACHA builds an installer for (D-1104). */
export type InstallerTable = Readonly<Partial<Record<NodeJS.Platform, () => PackageInstaller>>>;

/**
 * Chooses the installer of a system.
 *
 * A new system is one more row of the table, and no working code changes (C13 of D-1066).
 *
 * @param table - How to make the installer of each system.
 * @param platform - The system that runs.
 * @returns The installer, or undefined on a system that has none.
 */
export function installerFor(
  table: InstallerTable,
  platform: NodeJS.Platform,
): PackageInstaller | undefined {
  return table[platform]?.();
}
