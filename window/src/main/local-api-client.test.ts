import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { coreOrigin } from './core-origin.ts';
import { LaunchKey } from './launch-key.ts';
import { addressOnLocalApi, type HttpFetch, LocalApiClient } from './local-api-client.ts';

const origin = coreOrigin(4567);

// The non-calls are drawn kind by kind from the bridge's contract, so the property never asks
// the function under test which values to try.
const METHODS: readonly unknown[] = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'];
const knownMethod = fc.constantFrom(...METHODS);
const unknownMethod = fc.anything().filter((method) => !METHODS.includes(method));
const notText = fc.anything().filter((value) => typeof value !== 'string');
const notAnObject = fc.oneof(
  fc.constant(null),
  fc.constant(undefined),
  fc.boolean(),
  fc.double(),
  fc.bigInt(),
  fc.string(),
  fc.array(fc.anything()),
);

interface SentRequest {
  readonly url: string;
  readonly init: RequestInit;
}

function recordingFetch(answer: () => Response): { fetch: HttpFetch; sent: SentRequest[] } {
  const sent: SentRequest[] = [];
  const fetch: HttpFetch = (url, init) => {
    sent.push({ url, init });
    return Promise.resolve(answer());
  };
  return { fetch, sent };
}

function client(fetch: HttpFetch, key = LaunchKey.create()): LocalApiClient {
  return new LocalApiClient(origin, key, fetch);
}

describe('LocalApiClient.send', () => {
  it('adds the launch key and sends the input as JSON', async () => {
    const key = LaunchKey.create();
    const { fetch, sent } = recordingFetch(() =>
      Response.json({ accepted: true }, { status: 201 }),
    );

    const reply = await client(fetch, key).send({
      method: 'POST',
      path: '/import_card',
      body: { cardLabel: 'CARD_A' },
    });

    expect(reply).toEqual({ outcome: 'answered', status: 201, body: { accepted: true } });
    expect(sent).toHaveLength(1);
    expect(sent[0]?.url).toBe('http://127.0.0.1:4567/import_card');
    expect(sent[0]?.init).toMatchObject({
      method: 'POST',
      redirect: 'manual',
      body: '{"cardLabel":"CARD_A"}',
      headers: { Authorization: key.authorization(), 'Content-Type': 'application/json' },
    });
  });

  it('sends no body and no content type for a call without input', async () => {
    const { fetch, sent } = recordingFetch(() => new Response(null, { status: 204 }));

    const reply = await client(fetch).send({ method: 'GET', path: '/list_cards?page=2' });

    expect(reply).toEqual({ outcome: 'answered', status: 204, body: null });
    expect(sent[0]?.url).toBe('http://127.0.0.1:4567/list_cards?page=2');
    expect(sent[0]?.init.body).toBeUndefined();
    expect(sent[0]?.init.headers).not.toHaveProperty('Content-Type');
  });

  it('hands the page an answer that is not JSON as its text', async () => {
    const { fetch } = recordingFetch(() => new Response('Internal Server Error', { status: 500 }));

    const reply = await client(fetch).send({ method: 'GET', path: '/x' });

    expect(reply).toEqual({ outcome: 'answered', status: 500, body: 'Internal Server Error' });
  });

  it('reports that no core answers when the connection fails', async () => {
    const fetch: HttpFetch = () => Promise.reject(new TypeError('fetch failed'));

    const reply = await client(fetch).send({ method: 'GET', path: '/x' });

    expect(reply).toEqual({ outcome: 'core-unavailable' });
  });

  it('reports that no core answers when the answer breaks off while it is read', async () => {
    const broken = new Response(
      new ReadableStream({
        pull(controller): void {
          controller.error(new TypeError('terminated'));
        },
      }),
      { status: 200 },
    );
    const fetch: HttpFetch = () => Promise.resolve(broken);

    const reply = await client(fetch).send({ method: 'GET', path: '/x' });

    expect(reply).toEqual({ outcome: 'core-unavailable' });
  });

  it.each([
    '//example.org/steal',
    'http://example.org/steal',
    '/\\example.org/steal',
    '/\t/example.org/steal',
    '/\n/example.org/steal',
    '/\r/example.org/steal',
    '/\t/',
    '/\t/user:secret@127.0.0.1:4567/x',
    'import_card',
    '',
  ])(
    'refuses the path %j, which names no address of the local API, and sends nothing',
    async (path) => {
      const { fetch, sent } = recordingFetch(() => Response.json({}));

      const reply = await client(fetch).send({ method: 'GET', path });

      expect(reply).toEqual({ outcome: 'refused', reason: 'outside-local-api' });
      expect(sent).toEqual([]);
    },
  );

  it('refuses an input that cannot travel as JSON', async () => {
    const { fetch, sent } = recordingFetch(() => Response.json({}));

    const reply = await client(fetch).send({ method: 'POST', path: '/x', body: { size: 1n } });

    expect(reply).toEqual({ outcome: 'refused', reason: 'invalid-call' });
    expect(sent).toEqual([]);
  });

  it.each([
    ['a GET with an input', { method: 'GET', path: '/list_cards', body: { page: 2 } }],
    ['a GET with a null input', { method: 'GET', path: '/list_cards', body: null }],
    ['a path that is not text', { method: 'GET', path: 42 }],
    ['a call without a path', { method: 'POST', body: {} }],
    ['a method in lower case', { method: 'get', path: '/x' }],
    ['a list in place of a call', ['GET', '/x']],
    ['no value', null],
  ])('refuses %s as an invalid call, and sends nothing', async (_case, value) => {
    const { fetch, sent } = recordingFetch(() => Response.json({}));

    const reply = await client(fetch).send(value);

    expect(reply).toEqual({ outcome: 'refused', reason: 'invalid-call' });
    expect(sent).toEqual([]);
  });

  it('refuses whatever is not a call, and sends nothing', async () => {
    await fc.assert(
      fc.asyncProperty(
        fc.oneof(
          notAnObject,
          fc.record({ method: unknownMethod, path: fc.constant('/x') }),
          fc.record({ method: knownMethod, body: fc.anything() }, { requiredKeys: ['method'] }),
          fc.record({ method: knownMethod, path: notText }),
          fc.record({
            method: fc.constant('GET'),
            path: fc.constant('/x'),
            body: fc.anything().filter((body) => body !== undefined),
          }),
        ),
        async (value) => {
          const { fetch, sent } = recordingFetch(() => Response.json({}));

          const reply = await client(fetch).send(value);

          expect(reply).toEqual({ outcome: 'refused', reason: 'invalid-call' });
          expect(sent).toEqual([]);
        },
      ),
    );
  });
});

describe('addressOnLocalApi', () => {
  // The URL parser deletes these three characters before it reads a path, so «/\t/host/x»
  // reaches it as «//host/x»: an address on another host, or no address at all.
  const deletedByTheParser = fc.array(fc.constantFrom('\t', '\n', '\r'), {
    minLength: 1,
    maxLength: 3,
  });

  // fast-check builds its web-address arbitraries the first time a test asks for one, which takes
  // about 1 s once per worker, and this property is the first in the file to ask. Under the node's
  // parallel checks that cost has exceeded vitest's default limit of 5 s. A limit of 30 s keeps
  // all 100 runs, and a run that takes longer still fails once it returns (D-1119).
  const heavyProperty = { timeout: 30_000 };

  it(
    'keeps every accepted path on the local API and free of credentials, for any text',
    heavyProperty,
    () => {
      fc.assert(
        fc.property(
          fc.oneof(fc.string(), fc.string({ unit: 'binary-ascii' }), fc.webPath(), fc.webUrl()),
          (path) => {
            const address = addressOnLocalApi(origin, path);

            if (address !== undefined) {
              expect(address.origin).toBe(origin);
              expect(address.username).toBe('');
              expect(address.password).toBe('');
            }
          },
        ),
      );
    },
  );

  it('refuses a path that hides a user name, a password or both before the local host', () => {
    // Fetch throws on an address with credentials before it connects, so such a path must end
    // as a refusal, never as the news that no core answers.
    const word = fc.stringMatching(/^[a-z0-9]{1,8}$/u);
    const credentials = fc.oneof(
      word,
      word.map((password) => `:${password}`),
      fc.tuple(word, word).map(([user, password]) => `${user}:${password}`),
    );
    const localHost = new URL(origin).host;

    fc.assert(
      fc.property(deletedByTheParser, credentials, (deleted, userInfo) => {
        const path = `/${deleted.join('')}/${userInfo}@${localHost}/list_cards`;

        expect(addressOnLocalApi(origin, path)).toBeUndefined();
      }),
    );
  });

  it('refuses a path that hides another host behind a tab, a line feed or a carriage return', () => {
    const afterTheSlashes = fc.oneof(
      fc.webUrl().map((url) => url.slice(url.indexOf('//') + 2)),
      fc.string(),
    );

    fc.assert(
      fc.property(deletedByTheParser, afterTheSlashes, (deleted, rest) => {
        expect(addressOnLocalApi(origin, `/${deleted.join('')}/${rest}`)).toBeUndefined();
      }),
    );
  });

  it('accepts every path that starts with one slash and a letter', () => {
    fc.assert(
      fc.property(fc.stringMatching(/^\/[a-z_]{1,30}$/u), (path) => {
        expect(addressOnLocalApi(origin, path)?.pathname).toBe(path);
      }),
    );
  });

  it('accepts a path on a core at port 80, whose origin leaves the port out', () => {
    expect(addressOnLocalApi(coreOrigin(80), '/list_cards')?.href).toBe(
      'http://127.0.0.1/list_cards',
    );
  });
});
