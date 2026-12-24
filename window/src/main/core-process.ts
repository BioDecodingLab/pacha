/**
 * The core's process, which the main process starts at each launch and stops when PACHA quits.
 *
 * The main process hands the core its data folder in PACHA_DATA_DIR, its own version in
 * PACHA_VERSION and the launch key as the first line of the core's standard input, where no other
 * program can read it. The core answers
 * with `{"port": <port>}` on its first line of output, and it stops once its input ends (S9 of
 * D-1061). An installed PACHA carries the packed core, rclone and DuckDB's sqlite extension among
 * its resources.
 */

import { type ChildProcess, spawn } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { createInterface } from 'node:readline';

import { type CoreOrigin, coreOrigin } from './core-origin.ts';
import type { LaunchKey } from './launch-key.ts';

/** A program and its arguments. */
export interface Command {
  readonly program: string;
  readonly args: readonly string[];
}

/** What the core needs from an installed PACHA: its program, rclone, an extension and the key. */
export interface InstalledParts {
  /** The packed core. */
  readonly core: Command;
  /** rclone's program, PACHA's one connection to the cloud store (D-263). */
  readonly rclone: string;
  /** The folder of DuckDB's sqlite extension, with which the export reads the files (D-1050). */
  readonly duckdbExtensions: string;
  /** The file that holds the release key's public half, which the installer carries. */
  readonly releaseKey: string;
}

/**
 * Finds the packed core and what it needs among an installed PACHA's resources.
 *
 * @param resourcesPath - Electron's `process.resourcesPath` of the installed PACHA.
 * @param platform - The system, since Windows names its programs with `.exe`.
 * @returns The parts that electron-builder placed in the folders `core`, `rclone`,
 *   `duckdb-extensions` and `release`.
 */
export function installedParts(resourcesPath: string, platform: NodeJS.Platform): InstalledParts {
  const suffix = platform === 'win32' ? '.exe' : '';
  return {
    core: { program: join(resourcesPath, 'core', `pacha-core${suffix}`), args: [] },
    rclone: join(resourcesPath, 'rclone', `rclone${suffix}`),
    duckdbExtensions: join(resourcesPath, 'duckdb-extensions'),
    releaseKey: join(resourcesPath, 'release', 'public-half.txt'),
  };
}

/**
 * Reads the release key's public half that an installer carries.
 *
 * @param file - The file `release/public-half.txt` of the installed resources.
 * @returns The base64 text of the half, or an empty text when the installer carries none. The core
 *   then checks signatures against the half that the repository names, `PUBLIC_HALF`, and refuses
 *   every version record while that half is empty (C50 of D-1075). Any other fault is thrown.
 */
export async function readPublicHalf(file: string): Promise<string> {
  try {
    return (await readFile(file, 'utf8')).trim();
  } catch (error: unknown) {
    if (error instanceof Error && 'code' in error && error.code === 'ENOENT') {
      return '';
    }
    throw error;
  }
}

/** The environment variable that names the core's data folder. */
export const DATA_FOLDER_VARIABLE = 'PACHA_DATA_DIR';
/**
 * The environment variable in which the window names the bundled rclone for the core. The core
 * starts that program as its daemon at each launch; a core that runs from the source takes rclone
 * from the PATH instead.
 */
export const RCLONE_VARIABLE = 'PACHA_RCLONE';

/**
 * The environment variable in which the window names the installer's folder of DuckDB's sqlite
 * extension. The core loads the extension only from the folder that it is given and never
 * downloads it (C17 of D-1066). A core that runs from the source looks in its data folder.
 */
export const DUCKDB_EXTENSIONS_VARIABLE = 'PACHA_DUCKDB_EXTENSIONS';

/**
 * The environment variable in which the window hands the core the version of PACHA that runs. The
 * installer's version comes from a version tag and reaches only the window's package, so the core
 * learns it here, at each launch, as it learns its key (S9 of D-1061).
 */
export const VERSION_VARIABLE = 'PACHA_VERSION';

/**
 * The environment variable in which the window hands the core the release key's public half. The
 * installer carries the half as a file, so a build chooses its half without a second build of the
 * core, and the window sets the variable at every launch, empty when the installer carries none,
 * so no value from a person's own shell reaches the installed core (C50 of D-1075).
 */
export const RELEASE_PUBLIC_HALF_VARIABLE = 'PACHA_RELEASE_PUBLIC_HALF';

/** What the main process hands the core besides the launch key. */
export interface CoreSettings {
  /** The folder in which the core keeps its files. */
  readonly dataFolder: string;
  /** The version of PACHA that runs, as Electron reports the version of the window's package. */
  readonly version: string;
  /** The bundled rclone's program. */
  readonly rclone: string;
  /** The folder of DuckDB's sqlite extension. */
  readonly duckdbExtensions: string;
  /** The base64 text of the release key's public half, or empty when the installer carries none. */
  readonly releasePublicHalf: string;
}

/**
 * Builds the core's environment from the window's own and the settings of this launch.
 *
 * @param inherited - The window's environment, which the core keeps.
 * @param settings - What the window hands the core.
 * @returns The inherited variables with the settings' five, which replace any inherited value.
 */
export function coreEnvironment(
  inherited: NodeJS.ProcessEnv,
  settings: CoreSettings,
): NodeJS.ProcessEnv {
  return {
    ...inherited,
    [DATA_FOLDER_VARIABLE]: settings.dataFolder,
    [VERSION_VARIABLE]: settings.version,
    [RCLONE_VARIABLE]: settings.rclone,
    [DUCKDB_EXTENSIONS_VARIABLE]: settings.duckdbExtensions,
    [RELEASE_PUBLIC_HALF_VARIABLE]: settings.releasePublicHalf,
  };
}

/** Starts a program with piped input and output; tests hand in a fake. */
export type Spawner = (
  program: string,
  args: readonly string[],
  env: NodeJS.ProcessEnv,
) => ChildProcess;

const spawnHidden: Spawner = (program, args, env) =>
  // The core's errors go to the main process's own output; Windows shows no console window.
  spawn(program, args, { env, stdio: ['pipe', 'pipe', 'inherit'], windowsHide: true });

/** How long the core may take to report its port, and then to stop, in milliseconds. */
export interface CoreTimeouts {
  readonly start: number;
  readonly stop: number;
}

// The core opens the seven modules' files before it reports its port, and a busy laptop of the
// reference configuration starts it slower than a developer's computer (TC-4). The stop waits
// for the core to close those files, so no write is cut short (D-577).
const TIMEOUTS: CoreTimeouts = { start: 60_000, stop: 10_000 };

/** The core did not report its port. */
export class CoreStartError extends Error {
  override readonly name = 'CoreStartError';
}

function readPort(line: string): number {
  const reply: unknown = JSON.parse(line);
  if (typeof reply === 'object' && reply !== null && 'port' in reply) {
    const { port } = reply;
    if (typeof port === 'number') {
      return port;
    }
  }
  throw new CoreStartError('The core reported no port on its first line.');
}

function firstLine(child: ChildProcess, timeout: number): Promise<string> {
  const output = child.stdout;
  if (output === null) {
    return Promise.reject(new CoreStartError('The core has no output to report its port on.'));
  }
  return new Promise((resolve, reject) => {
    const lines = createInterface({ input: output });
    const timer = setTimeout(() => {
      finish(new CoreStartError(`The core reported no port within ${String(timeout)} ms.`));
    }, timeout);
    const ended = (code: number | null): void => {
      finish(new CoreStartError(`The core ended with code ${String(code)} before its port.`));
    };
    // A program that cannot start, such as a missing one, emits an error and may never exit.
    const failed = (error: Error): void => {
      finish(new CoreStartError(`The core could not start: ${error.message}`));
    };
    function finish(outcome: string | Error): void {
      clearTimeout(timer);
      child.off('exit', ended);
      child.off('error', failed);
      lines.close();
      if (typeof outcome === 'string') {
        resolve(outcome);
      } else {
        reject(outcome);
      }
    }
    lines.once('line', finish);
    child.once('exit', ended);
    child.once('error', failed);
  });
}

/** One started core, which `stop` ends by closing its input. */
export class CoreProcess {
  readonly #child: ChildProcess;
  readonly #stopTimeout: number;
  readonly #exited: Promise<void>;
  /** The origin of the core's local API on the loopback address. */
  readonly origin: CoreOrigin;

  private constructor(child: ChildProcess, origin: CoreOrigin, stopTimeout: number) {
    this.#child = child;
    this.origin = origin;
    this.#stopTimeout = stopTimeout;
    this.#exited = new Promise((resolve) => {
      if (child.exitCode !== null || child.signalCode !== null) {
        resolve();
      } else {
        child.once('exit', () => {
          resolve();
        });
      }
    });
  }

  /**
   * Starts the core and waits until it reports its port.
   *
   * @param command - The core's program and arguments.
   * @param key - The key of this launch, which only the core's input receives.
   * @param env - The core's environment, with its data folder in PACHA_DATA_DIR.
   * @param spawner - Starts the program; tests hand in a fake.
   * @param timeouts - How long the start and the stop may take.
   * @returns The started core.
   * @throws CoreStartError when the core ends or stays silent before it reports its port.
   */
  static async start(
    command: Command,
    key: LaunchKey,
    env: NodeJS.ProcessEnv,
    spawner: Spawner = spawnHidden,
    timeouts: CoreTimeouts = TIMEOUTS,
  ): Promise<CoreProcess> {
    const child = spawner(command.program, command.args, env);
    // Node ends the main process on an error event that no listener takes, such as a failed
    // kill; the wait for the port reports any error of the start itself.
    child.on('error', () => undefined);
    const reported = firstLine(child, timeouts.start);
    child.stdin?.write(`${key.handOver()}\n`);
    try {
      return new CoreProcess(child, coreOrigin(readPort(await reported)), timeouts.stop);
    } catch (error) {
      // A core that started but never reported would go on writing the modules' files behind a
      // window that shows no core, and only one core may write them (D-1057).
      child.kill();
      throw error;
    }
  }

  /**
   * Calls a function once the core's process ends, whatever ended it.
   *
   * @param listener - Learns that the core no longer answers.
   */
  onExit(listener: () => void): void {
    void this.#exited.then(listener);
  }

  /**
   * Stops the core: its input ends, and a core that has not ended in time is killed.
   *
   * @returns A promise that settles once the core's process has ended.
   */
  async stop(): Promise<void> {
    this.#child.stdin?.end();
    const timer = setTimeout(() => {
      this.#child.kill();
    }, this.#stopTimeout);
    await this.#exited;
    clearTimeout(timer);
  }
}
