import type { AddressInfo } from 'node:net';

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { WebSocketServer } from 'ws';

import { coreOrigin, coreSocketUrl } from './core-origin.ts';
import { CoreSocket } from './core-socket.ts';
import { LaunchKey } from './launch-key.ts';

interface Relay {
  readonly messages: string[];
  readonly closed: Promise<number>;
  readonly listeners: { message: (text: string) => void; closed: (code: number) => void };
}

function relay(): Relay {
  const messages: string[] = [];
  let reportClose: (code: number) => void = () => undefined;
  const closed = new Promise<number>((resolve) => {
    reportClose = resolve;
  });
  return {
    messages,
    closed,
    listeners: {
      message: (text) => messages.push(text),
      closed: (code) => {
        reportClose(code);
      },
    },
  };
}

describe('CoreSocket against a WebSocket server on the loopback address', () => {
  const key = LaunchKey.create();
  let server: WebSocketServer;
  let url: string;

  beforeEach(async () => {
    // The server refuses an opening without the key, as the core's guard does before routing.
    server = new WebSocketServer({
      host: '127.0.0.1',
      port: 0,
      verifyClient: ({ req }, decide) => {
        decide(req.headers.authorization === key.authorization(), 403);
      },
    });
    await new Promise<void>((resolve) => server.once('listening', resolve));
    url = coreSocketUrl(coreOrigin((server.address() as AddressInfo).port), '/lists');
  });

  afterEach(async () => {
    await new Promise<void>((resolve) => {
      server.close(() => {
        resolve();
      });
    });
  });

  it('opens with the launch key and relays each text message', async () => {
    server.on('connection', (socket) => {
      socket.send('{"list":"background work","rows":1}');
      socket.send(Buffer.from([1, 2, 3]), { binary: true });
      socket.send('{"list":"notices","rows":0}', () => {
        socket.close(1000);
      });
    });
    const messages = relay();

    const socket = new CoreSocket(url, key, messages.listeners);
    const code = await messages.closed;
    socket.close();

    expect(code).toBe(1000);
    // The binary frame has no reader in the pages, so only the two text messages arrive.
    expect(messages.messages).toEqual([
      '{"list":"background work","rows":1}',
      '{"list":"notices","rows":0}',
    ]);
  });

  it('reports the end of a refused opening without throwing', async () => {
    const messages = relay();

    const socket = new CoreSocket(url, LaunchKey.create(), messages.listeners);
    const code = await messages.closed;
    socket.close();

    // RFC 6455 gives 1006 to a connection that ended without a close frame.
    expect(code).toBe(1006);
    expect(messages.messages).toEqual([]);
  });

  it('closes the socket at the end of a using block', async () => {
    const serverSaw = new Promise<number>((resolve) => {
      server.on('connection', (socket) => {
        socket.on('close', (code) => {
          resolve(code);
        });
        socket.send('{"list":"notices","rows":0}');
      });
    });
    let opened: () => void = () => undefined;
    const firstMessage = new Promise<void>((resolve) => {
      opened = resolve;
    });

    {
      using socket = new CoreSocket(url, key, {
        message: () => {
          opened();
        },
        closed: () => undefined,
      });
      // The relay of a first message proves the opening complete, so the close is a clean one.
      await firstMessage;
      expect(socket).toBeInstanceOf(CoreSocket);
    }

    // A close frame without a code reaches the server as 1005 under RFC 6455.
    expect(await serverSaw).toBe(1005);
  });
});
