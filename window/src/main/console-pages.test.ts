import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { CONSOLE_HOSTS, isConsolePage } from './console-pages.ts';

describe('isConsolePage', () => {
  it('admits the pages of the founding guide on both consoles', () => {
    expect(isConsolePage('https://console.cloud.google.com/apis/credentials/consent')).toBe(true);
    expect(isConsolePage('https://console.developers.google.com/auth/clients')).toBe(true);
    expect(
      isConsolePage(
        'https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade',
      ),
    ).toBe(true);
  });

  it.each([
    ['plain HTTP', 'http://console.cloud.google.com/projectcreate'],
    ['another host', 'https://example.org/'],
    ['a host that only ends like a console', 'https://evilconsole.cloud.google.com.example.org/'],
    ['a user name before the host', 'https://user@portal.azure.com/'],
    ['another port', 'https://portal.azure.com:8443/'],
    ['a file', 'file:///etc/passwd'],
    ['no address at all', 'not an address'],
  ])('refuses %s', (_case, address) => {
    expect(isConsolePage(address)).toBe(false);
  });

  // fast-check builds a hundred web addresses, which takes about a second alone. Under the
  // parallel checks with coverage, at a load near 156, the run took 6 s, past vitest's 5 s, so
  // the property gets 20 s; a property that hangs still fails.
  it('admits no host outside the two consoles, whatever the path', { timeout: 20_000 }, () => {
    fc.assert(
      fc.property(fc.webUrl({ validSchemes: ['https'] }), (address) => {
        const host = new URL(address).hostname;
        expect(isConsolePage(address)).toBe(
          CONSOLE_HOSTS.has(host) && !address.includes('@') && new URL(address).port === '',
        );
      }),
    );
  });
});
