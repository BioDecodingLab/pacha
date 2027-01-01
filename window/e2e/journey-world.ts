/**
 * The computers of a journey that a Python program runs, such as the main journey's
 * `tests/support/journey_world.py` (D-1071).
 *
 * The program answers with one line of JSON: first the computers that the window works on, then
 * one line for each step that the journey writes on its standard input.
 */

import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

// Founding, four sign-ups and each step write through rclone and two notaries, so on the loaded
// node one answer may take minutes (D-1119). A step ends the moment its answer arrives.
const ANSWER_LIMIT_MS = 300_000;

const REPOSITORY = fileURLToPath(new URL('../..', import.meta.url));

export interface JourneyComputer {
  /** The core's address, such as «http://127.0.0.1:50123». */
  readonly origin: string;
  /** The launch key that each call to the core carries (S9 of D-1061). */
  readonly key: string;
}

/** A computer of the main journey that the window works on. */
type MainComputer = 'office' | 'annotator' | 'expert';

/** A step of the main journey that the window does not take. */
export type Step =
  | 'cut-annotation-batch'
  | 'place-boxes'
  | 'send-the-annotator-records'
  | 'answer-for-the-others'
  | 'send-the-expert-records'
  | 'cut-review-batch'
  | 'check-export';

export interface JourneyWorld<Computer extends string = MainComputer, Taken extends string = Step> {
  readonly computers: Readonly<Record<Computer, JourneyComputer>>;
  /** The folder of the camera's card, which the coordinator types on the import screen. */
  readonly card: string;
  /** The folder that receives the exported package, which the coordinator types. */
  readonly export: string;
  /** Takes one step and resolves once it is done. */
  run(step: Taken): Promise<void>;
  /** Closes the program's input, which stops every core, and waits for its end. */
  stop(): Promise<void>;
}

/**
 * Starts the computers of one journey in a folder of its own.
 *
 * @typeParam Computer - The names of the computers that the window works on.
 * @typeParam Taken - The names of the steps that the program takes.
 * @param folder - The journey's own folder.
 * @param program - The Python module that runs the computers; by default the main journey's.
 * @returns The computers, ready to answer the window.
 */
export async function startWorld<
  Computer extends string = MainComputer,
  Taken extends string = Step,
>(folder: string, program = 'tests.support.journey_world'): Promise<JourneyWorld<Computer, Taken>> {
  const child = spawn('uv', ['run', '--no-sync', 'python', '-m', program, folder], {
    cwd: REPOSITORY,
    stdio: ['pipe', 'pipe', 'inherit'],
  });
  const exited = new Promise<number | null>((resolve) => {
    child.once('exit', resolve);
  });
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();

  async function answer(): Promise<string> {
    let timer: NodeJS.Timeout | undefined;
    const late = new Promise<never>((_resolve, reject) => {
      timer = setTimeout(() => {
        reject(new Error(`The journey's program gave no answer in ${String(ANSWER_LIMIT_MS)} ms.`));
      }, ANSWER_LIMIT_MS);
    });
    try {
      const line = await Promise.race([lines.next(), late]);
      if (line.done === true) {
        throw new Error(`The journey's program ended with code ${String(await exited)}.`);
      }
      return line.value;
    } finally {
      clearTimeout(timer);
    }
  }

  async function stop(): Promise<void> {
    child.stdin.end();
    await exited;
  }

  let first: string;
  try {
    first = await answer();
  } catch (error) {
    // The program and its cores must not outlive a start that failed (C18 of D-1066).
    await stop();
    throw error;
  }
  const described = JSON.parse(first) as Pick<
    JourneyWorld<Computer, Taken>,
    'computers' | 'card' | 'export'
  >;
  return {
    ...described,
    run: async (step) => {
      child.stdin.write(`${step}\n`);
      await answer();
    },
    stop,
  };
}
