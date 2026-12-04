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
  /** Starts the installer, quits this process and starts the new version. */
  quitAndInstall(): void;
}

/**
 * Wraps electron-updater's `autoUpdater` as the `Updater` that PACHA uses.
 *
 * The package is a CommonJS module whose named exports an ES module cannot see at run time, so
 * it loads through `require`.
 *
 * @returns The updater, set to download and install only when PACHA asks, never to downgrade and
 *   never to follow a web installer.
 */
export function electronUpdater(): Updater {
  const load = createRequire(import.meta.url);
  const { autoUpdater } = load('electron-updater') as { autoUpdater: AppUpdater };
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
      autoUpdater.quitAndInstall(true, true);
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

  /** Serves the version on the loopback address, downloads it from there and installs it. */
  async install(update: ReadyUpdate): Promise<void> {
    const { updater, beforeQuit, startFeed = (version) => UpdateFeed.start(version) } = this.#parts;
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
    updater.quitAndInstall();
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
  /** Runs `hdiutil` and `ditto`. */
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

  /** Mounts the disk image, swaps the app for the one in it and starts the new app. */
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
      await rm(fresh, { recursive: true, force: true });
      // ditto keeps the app's signature, links and permissions, which a plain copy may not.
      await run('ditto', [join(mount, APP_IN_IMAGE), fresh], env);
      await rm(previous, { recursive: true, force: true });
      await rename(bundle, previous);
      try {
        await rename(fresh, bundle);
      } catch (error: unknown) {
        // The old app returns, so a failed install leaves PACHA as it was.
        await rename(previous, bundle);
        throw error;
      }
      await rm(previous, { recursive: true, force: true });
    } finally {
      await rm(fresh, { recursive: true, force: true });
      await run('hdiutil', ['detach', mount], env);
      await rm(mount, { recursive: true, force: true });
    }
    relaunch();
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
