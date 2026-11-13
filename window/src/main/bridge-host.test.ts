import { describe, expect, it } from 'vitest';

import { AppPages } from './app-pages.ts';
import { BridgeHost } from './bridge-host.ts';
import { coreOrigin } from './core-origin.ts';
import { LaunchKey } from './launch-key.ts';
import { LocalApiClient } from './local-api-client.ts';

const entry = 'file:///opt/pacha/out/renderer/index.html';
const call = { method: 'GET', path: '/list_cards' };

function answeringClient(): LocalApiClient {
  return new LocalApiClient(coreOrigin(4000), LaunchKey.create(), () =>
    Promise.resolve(Response.json({ cards: [] })),
  );
}

describe('BridgeHost', () => {
  it('answers that no core is available until a core connects', async () => {
    const host = new BridgeHost(new AppPages(entry));

    expect(await host.answer(entry, call)).toEqual({ outcome: 'core-unavailable' });
  });

  it('passes a call from the window page to the connected core', async () => {
    const host = new BridgeHost(new AppPages(entry));
    host.connect(answeringClient());

    const reply = await host.answer(`${entry}#contenido`, call);

    expect(reply).toEqual({ outcome: 'answered', status: 200, body: { cards: [] } });
  });

  it.each([undefined, 'https://example.org/', 'file:///tmp/other.html'])(
    'refuses a call from %s, which the window did not load',
    async (sender) => {
      const host = new BridgeHost(new AppPages(entry));
      host.connect(answeringClient());

      expect(await host.answer(sender, call)).toEqual({
        outcome: 'refused',
        reason: 'unknown-page',
      });
    },
  );

  it('answers that no core is available again once the core disconnects', async () => {
    const host = new BridgeHost(new AppPages(entry));
    host.connect(answeringClient());

    host.connect(undefined);

    expect(await host.answer(entry, call)).toEqual({ outcome: 'core-unavailable' });
  });
});
