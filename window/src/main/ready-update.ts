/**
 * The question that the main process asks at each start: which downloaded version may install?
 *
 * The core downloads a new version, checks its signature against PACHA's release key and keeps
 * the signed record beside the package (D-592). Before the window starts the core for work, it
 * starts the packed core once with `--ready-update`, and that run checks the record and the
 * package again and prints one line of JSON: the version that may install, or `{}`. The release
 * key's rule therefore lives in the core alone, and the window installs nothing that the core
 * did not name (C50 of D-1075).
 */

import { execFile } from 'node:child_process';
import { readdir } from 'node:fs/promises';

import type { Command } from './core-process.ts';

/** The argument that makes the packed core answer the question and stop. */
export const READY_UPDATE_ARGUMENT = '--ready-update';

/**
 * The folder of the core's data folder that holds one folder for each downloaded version, as
 * `UPDATES_FOLDER` names it in `pacha.local_api.shell_releases`.
 */
export const UPDATES_FOLDER = 'updates';

/**
 * Tells whether the core downloaded any version.
 *
 * The question starts the packed core, which takes seconds, so a start that has downloaded
 * nothing, as almost every start, asks nothing.
 *
 * @param updates - The core's folder of downloads.
 * @returns True when the folder holds any entry; false when it holds none or does not exist.
 */
export async function hasDownloads(updates: string): Promise<boolean> {
  try {
    return (await readdir(updates)).length > 0;
  } catch (error: unknown) {
    if (error instanceof Error && 'code' in error && error.code === 'ENOENT') {
      return false;
    }
    throw error;
  }
}

/** A downloaded version that the release key accepted, as the core names it. */
export interface ReadyUpdate {
  /** The version's numbers, such as `1.1` or `1.1.2`. */
  readonly version: string;
  /** The absolute path of the installer, inside the core's folder of downloads. */
  readonly packagePath: string;
  /** The installer's size in bytes. */
  readonly size: number;
  /** The installer's SHA-512 in base64, which the installer's own check compares. */
  readonly sha512: string;
}

// One to three whole numbers, as `Version.parse` of the core reads them.
const VERSION_TEXT = /^\d+(?:\.\d+){0,2}$/u;
const BASE64_TEXT = /^[A-Za-z0-9+/]+={0,2}$/u;

function isRecord(value: unknown): value is Readonly<Record<string, unknown>> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/**
 * Reads the core's answer to the question.
 *
 * @param output - What the core wrote on its standard output; the answer is its last line.
 * @returns The version that may install, or undefined when the core named none or the answer is
 *   not the form that the core writes. A window that cannot read the answer installs nothing.
 */
export function readReadyUpdate(output: string): ReadyUpdate | undefined {
  const line = output.trim().split('\n').at(-1);
  if (line === undefined || line === '') {
    return undefined;
  }
  let answer: unknown;
  try {
    answer = JSON.parse(line);
  } catch {
    return undefined;
  }
  if (!isRecord(answer)) {
    return undefined;
  }
  const { version, package: packagePath, size, sha512 } = answer;
  if (
    typeof version !== 'string' ||
    !VERSION_TEXT.test(version) ||
    typeof packagePath !== 'string' ||
    packagePath === '' ||
    typeof size !== 'number' ||
    !Number.isSafeInteger(size) ||
    size <= 0 ||
    typeof sha512 !== 'string' ||
    !BASE64_TEXT.test(sha512)
  ) {
    return undefined;
  }
  return { version, packagePath, size, sha512 };
}

/** Runs a program to its end and gives what it wrote on its standard output; tests hand in a fake. */
export type RunProgram = (
  program: string,
  args: readonly string[],
  env: NodeJS.ProcessEnv,
) => Promise<string>;

// The check reads one installer of a few hundred megabytes twice over, and a busy laptop of the
// reference configuration reads it slowly (TC-4), so the wait is generous.
const QUESTION_TIMEOUT_MS = 120_000;

/** Runs a program with a limit of time and no console window, and gives its standard output. */
export const runProgram: RunProgram = (program, args, env) =>
  new Promise((resolve, reject) => {
    execFile(
      program,
      [...args],
      { env, timeout: QUESTION_TIMEOUT_MS, windowsHide: true, maxBuffer: 1 << 20 },
      (error, stdout) => {
        if (error === null) {
          resolve(stdout);
        } else {
          reject(new Error(error.message, { cause: error }));
        }
      },
    );
  });

/**
 * Asks the packed core which downloaded version may install now.
 *
 * @param core - The packed core's program and arguments.
 * @param env - The core's environment: its data folder, its version and the public half.
 * @param run - Starts the program; the real one by default.
 * @returns The version that may install, or undefined when none may. A core that fails to answer
 *   leaves the question unanswered: PACHA then starts as it is, and the next start asks again.
 */
export async function askReadyUpdate(
  core: Command,
  env: NodeJS.ProcessEnv,
  run: RunProgram = runProgram,
): Promise<ReadyUpdate | undefined> {
  try {
    return readReadyUpdate(await run(core.program, [...core.args, READY_UPDATE_ARGUMENT], env));
  } catch (error: unknown) {
    // The reason holds no key: the core never prints one, and the arguments hold none.
    process.stderr.write(`The core could not say which version may install: ${String(error)}\n`);
    return undefined;
  }
}
