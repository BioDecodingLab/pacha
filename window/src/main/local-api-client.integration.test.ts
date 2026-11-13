import { createServer, type IncomingMessage, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';

import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { coreOrigin } from './core-origin.ts';
import { LaunchKey } from './launch-key.ts';
import { LocalApiClient } from './local-api-client.ts';

// A stand-in for the core over a real loopback socket: it answers as the launch-key guard of
// pacha.local_api does, 401 without the key and the echoed input with it. Two paths act out
// what a real core may do: /moved?to=<address> redirects with 307 to that address, and /broken
// drops the connection halfway through its answer.
function guardedServer(key: LaunchKey): Server {
  return createServer((request: IncomingMessage, response) => {
    if (request.url?.startsWith('/moved?') === true) {
      const target = new URL(request.url, 'http://127.0.0.1').searchParams.get('to') ?? '';
      response.writeHead(307, { Location: target });
      response.end('moved');
      return;
    }
    if (request.url === '/broken') {
      response.writeHead(200, { 'Content-Type': 'application/json', 'Content-Length': '100' });
      response.write('{"cards": [', () => request.socket.destroy());
      return;
    }
    if (request.headers.authorization !== key.authorization()) {
      response.writeHead(401, { 'Content-Type': 'application/json', 'WWW-Authenticate': 'Bearer' });
      response.end(JSON.stringify({ detail: 'The request lacks the key of this launch.' }));
      return;
    }
    const chunks: Buffer[] = [];
    request.on('data', (chunk: Buffer) => chunks.push(chunk));
    request.on('end', () => {
      response.writeHead(200, { 'Content-Type': 'application/json' });
      const body = Buffer.concat(chunks).toString('utf8');
      response.end(
        JSON.stringify({
          path: request.url,
          received: body === '' ? null : (JSON.parse(body) as unknown),
        }),
      );
    });
  });
}

describe('LocalApiClient against a server on the loopback address', () => {
  const key = LaunchKey.create();
  let server: Server;
  let port: number;

  beforeEach(async () => {
    server = guardedServer(key);
    // Port 0 lets the system choose a free port, so parallel tests never collide (D-1119).
    await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
    port = (server.address() as AddressInfo).port;
  });

  afterEach(async () => {
    await new Promise<void>((resolve, reject) => {
      server.close((error) => {
        if (error === undefined) {
          resolve();
        } else {
          reject(error);
        }
      });
    });
  });

  it('passes the guard with the launch key and gets the answer', async () => {
    const api = new LocalApiClient(coreOrigin(port), key);

    const reply = await api.send({ method: 'POST', path: '/take_batch', body: { batch: 7 } });

    expect(reply).toEqual({
      outcome: 'answered',
      status: 200,
      body: { path: '/take_batch', received: { batch: 7 } },
    });
  });

  it('is refused with 401 when it carries another launch key', async () => {
    const api = new LocalApiClient(coreOrigin(port), LaunchKey.create());

    const reply = await api.send({ method: 'GET', path: '/take_batch' });

    expect(reply).toMatchObject({ outcome: 'answered', status: 401 });
  });

  it('reports that no core answers when the core drops the connection in mid-answer', async () => {
    const api = new LocalApiClient(coreOrigin(port), key);

    const reply = await api.send({ method: 'GET', path: '/broken' });

    expect(reply).toEqual({ outcome: 'core-unavailable' });
  });

  it('hands the page a 307 as an answer and never sends its input to the other host', async () => {
    const reached: string[] = [];
    const otherHost = createServer((request: IncomingMessage, response) => {
      reached.push(request.url ?? '');
      response.end();
    });
    await new Promise<void>((resolve) => otherHost.listen(0, '127.0.0.1', resolve));
    const elsewhere = `http://127.0.0.1:${String((otherHost.address() as AddressInfo).port)}/x`;
    const api = new LocalApiClient(coreOrigin(port), key);

    try {
      const reply = await api.send({
        method: 'POST',
        path: `/moved?to=${encodeURIComponent(elsewhere)}`,
        body: { batch: 7 },
      });

      expect(reply).toEqual({ outcome: 'answered', status: 307, body: 'moved' });
      expect(reached).toEqual([]);
    } finally {
      await new Promise<void>((resolve) =>
        otherHost.close(() => {
          resolve();
        }),
      );
    }
  });

  it('reports that no core answers once the core stopped', async () => {
    const api = new LocalApiClient(coreOrigin(port), key);
    await new Promise<void>((resolve) =>
      server.close(() => {
        resolve();
      }),
    );
    server = guardedServer(key);
    await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));

    const reply = await api.send({ method: 'GET', path: '/take_batch' });

    expect(reply).toEqual({ outcome: 'core-unavailable' });
  });
});
