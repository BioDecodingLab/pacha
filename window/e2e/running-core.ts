/**
 * What the journeys that drive the window on a real core share (D-1119).
 *
 * Electron starts no core outside an installation, so a journey stands in for the main process's
 * relay: it replaces the handler of the bridge's channel with one that sends each call to a core
 * with its launch key, the part of `LocalApiClient` that the installed journey checks.
 */

import { existsSync } from 'node:fs';
import { delimiter, join } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { type ElectronApplication, expect, type Page } from '@playwright/test';

import { BridgeChannel } from '../src/shared/bridge.ts';

// WCAG 2.2 at level AA, and every level below it (D-1106).
const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa'];

function onPath(program: string): boolean {
  const suffixes = process.platform === 'win32' ? ['', '.exe'] : [''];
  return (process.env['PATH'] ?? '')
    .split(delimiter)
    .some((folder) => suffixes.some((suffix) => existsSync(join(folder, `${program}${suffix}`))));
}

// Tells whether the computer has every program that running a core from the source needs.
export const CORE_CAN_RUN = ['uv', 'rclone', 'openssl'].every(onPath);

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
      ipcMain.removeHandler(relay.channel);
      ipcMain.handle(
        relay.channel,
        async (_event, call: { method: string; path: string; body?: unknown }) => {
          try {
            const response = await fetch(`${relay.origin}${call.path}`, {
              method: call.method,
              headers: { Authorization: `Bearer ${relay.key}`, 'Content-Type': 'application/json' },
              body: call.body === undefined ? null : JSON.stringify(call.body),
            });
            const text = await response.text();
            return {
              outcome: 'answered',
              status: response.status,
              body: text === '' ? undefined : (JSON.parse(text) as unknown),
            };
          } catch {
            return { outcome: 'core-unavailable' };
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
  // Electron opens no extra page for axe's last step, so axe runs in its legacy mode, inside the
  // window's page itself, as smoke.spec.ts does.
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).setLegacyMode(true).analyze();
  expect(results.violations).toEqual([]);
}
