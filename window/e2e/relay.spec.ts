/**
 * The journeys' relay keeps each answer of 500 or more, the check of a journey fails on one that
 * no known unbuilt part explains, and a journey waits for the answers on their way (D-1114). A
 * small server stands in for the core.
 */

import { createHash, randomUUID } from 'node:crypto';
import { createServer, type ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  _electron as electron,
  type ElectronApplication,
  expect,
  type Page,
  test,
} from '@playwright/test';

import type { PachaBridge } from '../src/shared/bridge.ts';
import {
  expectNoUnknownFailure,
  failedAnswers,
  relayToCore,
  windowSettled,
} from './running-core.ts';

const WINDOW = fileURLToPath(new URL('..', import.meta.url));
// The number that RFC 6455 has a server join to the socket's key before it answers the upgrade.
const SOCKET_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11';

const STATUS_OF_PATH: ReadonlyMap<string, number> = new Map([
  ['/media/get_preparation_progress', 501],
  ['/media/invented_part', 501],
  ['/media/invented_fault', 500],
  ['/media/invented_input', 422],
]);

/** A window whose bridge relays to the stand-in server. */
interface Relayed {
  readonly page: Page;
  readonly application: ElectronApplication;
  /** Calls one address through the window's bridge. */
  readonly call: (path: string) => Promise<unknown>;
  /** Answers the calls of «/media/held», which the server keeps until then. */
  readonly release: () => void;
}

// Runs a test on a window whose bridge relays to a server of its own, and cleans both up.
async function withRelay(run: (relayed: Relayed) => Promise<void>): Promise<void> {
  const held: ServerResponse[] = [];
  const server = createServer((request, response) => {
    if (request.url === '/media/held') {
      held.push(response);
      return;
    }
    response.statusCode = STATUS_OF_PATH.get(request.url ?? '') ?? 200;
    response.end('{}');
  });
  server.on('upgrade', (request, socket) => {
    const accept = createHash('sha1')
      .update(`${String(request.headers['sec-websocket-key'])}${SOCKET_GUID}`)
      .digest('base64');
    socket.write(
      'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n' +
        `Sec-WebSocket-Accept: ${accept}\r\n\r\n`,
    );
  });
  await new Promise<void>((resolve) => {
    server.listen(0, '127.0.0.1', resolve);
  });
  const folder = await mkdtemp(join(tmpdir(), 'pacha-relay-'));
  const application = await electron.launch({
    args: ['.'],
    cwd: WINDOW,
    env: { ...process.env, PACHA_DATA_DIR: join(folder, `window-${randomUUID()}`) },
  });
  try {
    const page = await application.firstWindow();
    const { port } = server.address() as AddressInfo;
    await relayToCore(application, `http://127.0.0.1:${String(port)}`, 'an invented key');
    const call = (path: string): Promise<unknown> =>
      page.evaluate(
        (asked) =>
          (window as unknown as { pacha: PachaBridge }).pacha.request({
            method: 'POST',
            path: asked,
          }),
        path,
      );
    await run({
      page,
      application,
      call,
      release: () => {
        for (const response of held.splice(0)) {
          response.end('{}');
        }
      },
    });
  } finally {
    await application.close();
    server.closeAllConnections();
    server.close();
    await rm(folder, { recursive: true, force: true });
  }
}

test('the relay keeps each answer of 500 or more, and a journey fails on an unknown one', async () => {
  await withRelay(async ({ application, call }) => {
    for (const path of STATUS_OF_PATH.keys()) {
      await call(path);
    }

    // The window may ask for other addresses of its own, which the server answers with 200.
    const kept = await failedAnswers(application);

    expect(kept.filter(({ path }) => STATUS_OF_PATH.has(path))).toEqual([
      { path: '/media/get_preparation_progress', status: 501 },
      { path: '/media/invented_part', status: 501 },
      { path: '/media/invented_fault', status: 500 },
    ]);
    await expect(expectNoUnknownFailure(application)).rejects.toThrow('invented_part');
  });
});

test('the window is not settled while a call waits for its answer', async () => {
  await withRelay(async ({ application, page, call, release }) => {
    const answer = call('/media/held');
    let settled = false;
    const wait = windowSettled(application, page).then(() => {
      settled = true;
    });
    // Far more frames than windowSettled draws, so a wait that ignores the call has ended.
    await page.evaluate(
      () =>
        new Promise<void>((resolve) => {
          let frames = 0;
          const draw = (): void => {
            frames += 1;
            if (frames === 30) {
              resolve();
            } else {
              requestAnimationFrame(draw);
            }
          };
          requestAnimationFrame(draw);
        }),
    );
    expect(settled).toBe(false);

    release();

    await wait;
    await answer;
  });
});
