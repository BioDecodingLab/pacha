/**
 * What the journeys that drive the window on a real core share (D-1119).
 *
 * Electron starts no core outside an installation, so a journey stands in for the main process's
 * relay: it replaces the handler of the bridge's channel with one that sends each call to a core
 * with its launch key, the part of `LocalApiClient` that the installed journey checks. The relay
 * keeps each answer of 500 or more, and every journey ends with a check that the window met no
 * such answer beyond the parts that version 0.1.0 still builds (D-1114).
 */

import { existsSync } from 'node:fs';
import { delimiter, join } from 'node:path';

import { type ElectronApplication, expect, type Page } from '@playwright/test';

import { BridgeChannel } from '../src/shared/bridge.ts';
import { scanAccessibility } from './axe-scan.ts';

function onPath(program: string): boolean {
  const suffixes = process.platform === 'win32' ? ['', '.exe'] : [''];
  return (process.env['PATH'] ?? '')
    .split(delimiter)
    .some((folder) => suffixes.some((suffix) => existsSync(join(folder, `${program}${suffix}`))));
}

// Tells whether the computer has every program that running a core from the source needs.
export const CORE_CAN_RUN = ['uv', 'rclone', 'openssl'].every(onPath);

/** One answer of 500 or more that the relay gave the window. */
export interface FailedAnswer {
  /** The address of the operation, such as `/media/get_preparation_progress`. */
  readonly path: string;
  /** The status of the answer. */
  readonly status: number;
}

// What the relay keeps in the main process, which the journey reads through Playwright.
interface RelayRecord {
  /** The calls that wait for the core's answer. */
  waiting: number;
  readonly failed: FailedAnswer[];
}

type MainProcess = typeof globalThis & { pachaRelay?: RelayRecord };

/**
 * The addresses that may answer 501, each with the issues of the repository that build them. An
 * entry goes once its issues merge, so that a later 501 of the same address fails the journey.
 */
export const KNOWN_UNBUILT: ReadonlyMap<string, readonly number[]> = new Map([
  // The annotation screen asks it without showing its failure until the run of a model can wait.
  ['/media/get_preparation_progress', [1015]],
  // The screen «Partir en lotes» asks it for the sequences with media without a verified copy.
  ['/media/list_unverified_sequences', [1009]],
  ['/annotation/record_sequence_answers', [1029, 487, 1116]],
  ['/annotation/get_current_answer', [1029, 487]],
  ['/annotation/get_answer_counts', [1029]],
  ['/models/delete_model_weights', [433]],
  ['/models/delete_retired_weight_files', [433]],
  ['/models/delete_model', [433]],
  ['/annotation/list_target_fields', [664]],
  ['/models/list_proposed_category_mappings', [664]],
  ['/models/list_unmatched_categories', [664]],
  ['/models/get_hardware_need', [667]],
  ['/models/time_models', [667]],
  ['/annotation/record_individual_answer', [1116, 308]],
  ['/annotation/merge_individuals', [310]],
  ['/annotation/undo_merge', [310]],
]);

/**
 * Leaves the answers that no known unbuilt part explains.
 *
 * @param failed - The answers that the relay kept.
 * @returns Every answer but the 501 of a known address; a 500 is a fault at any address.
 */
export function unknownFailures(failed: readonly FailedAnswer[]): readonly FailedAnswer[] {
  return failed.filter(({ path, status }) => status !== 501 || !KNOWN_UNBUILT.has(path));
}

/**
 * Reads the answers of 500 or more that the relay gave the window.
 *
 * @param application - The window, whose bridge relayToCore replaced.
 * @returns The answers, oldest first.
 */
export async function failedAnswers(
  application: ElectronApplication,
): Promise<readonly FailedAnswer[]> {
  return application.evaluate(() => (globalThis as MainProcess).pachaRelay?.failed ?? []);
}

/**
 * Waits until no call of the window waits for its answer and the page drew the answers it got.
 * A screen asks again once an answer arrives, so the wait holds twice in a row.
 *
 * @param application - The window, whose bridge relayToCore replaced.
 * @param page - The page that draws.
 */
export async function windowSettled(application: ElectronApplication, page: Page): Promise<void> {
  for (let round = 0; round < 2; round += 1) {
    await page.evaluate(
      () =>
        new Promise<void>((resolve) => {
          requestAnimationFrame(() => {
            requestAnimationFrame(() => {
              resolve();
            });
          });
        }),
    );
    await expect
      .poll(
        () => application.evaluate(() => (globalThis as MainProcess).pachaRelay?.waiting ?? 0),
        { timeout: 120_000 },
      )
      .toBe(0);
  }
}

/**
 * Checks that the window met no answer of 500 or more beyond the known unbuilt parts.
 *
 * @param application - The window, whose bridge relayToCore replaced.
 */
export async function expectNoUnknownFailure(application: ElectronApplication): Promise<void> {
  expect(unknownFailures(await failedAnswers(application))).toEqual([]);
}

// Replaces the main process's handler of the bridge's requests with a relay to the running core,
// which sends the launch key on every call, as LocalApiClient does. A page that already asked
// meets «no core» until the next try of the window, which is the state of a core that starts
// after the window.
export async function relayToCore(
  application: ElectronApplication,
  origin: string,
  key: string,
): Promise<void> {
  await application.evaluate(
    ({ ipcMain }, relay) => {
      const record: RelayRecord = { waiting: 0, failed: [] };
      (globalThis as MainProcess).pachaRelay = record;
      ipcMain.removeHandler(relay.channel);
      ipcMain.handle(
        relay.channel,
        async (_event, call: { method: string; path: string; body?: unknown }) => {
          record.waiting += 1;
          try {
            const response = await fetch(`${relay.origin}${call.path}`, {
              method: call.method,
              headers: { Authorization: `Bearer ${relay.key}`, 'Content-Type': 'application/json' },
              body: call.body === undefined ? null : JSON.stringify(call.body),
            });
            if (response.status >= 500) {
              record.failed.push({ path: call.path, status: response.status });
            }
            const text = await response.text();
            return {
              outcome: 'answered',
              status: response.status,
              body: text === '' ? undefined : (JSON.parse(text) as unknown),
            };
          } catch {
            return { outcome: 'core-unavailable' };
          } finally {
            record.waiting -= 1;
          }
        },
      );
    },
    { channel: BridgeChannel.Request, origin, key },
  );
  // The installed window also hands each page the core's changes of its lists, so the screens of
  // a journey read their lists again as they do there (D-1059). The socket opens before the
  // journey goes on, so no change of an act goes unheard.
  await application.evaluate(
    async ({ BrowserWindow }, relay) => {
      // Node's WebSocket takes the headers in its second argument, which its type leaves out.
      const options = { headers: { Authorization: `Bearer ${relay.key}` } };
      const socket = new WebSocket(
        `${relay.origin.replace(/^http/u, 'ws')}/changes`,
        options as never,
      );
      socket.addEventListener('message', (event) => {
        for (const window of BrowserWindow.getAllWindows()) {
          window.webContents.send(relay.channel, String(event.data));
        }
      });
      await new Promise<void>((resolve, reject) => {
        socket.addEventListener('open', () => {
          resolve();
        });
        socket.addEventListener('error', () => {
          reject(new Error('The core refused the socket of its changes.'));
        });
      });
    },
    { channel: BridgeChannel.CoreMessage, origin, key },
  );
}

export async function expectNoViolation(page: Page): Promise<void> {
  const results = await scanAccessibility(page);
  expect(results.violations).toEqual([]);
}
