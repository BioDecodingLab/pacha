import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { coreOrigin, coreSocketUrl } from './core-origin.ts';

describe('coreOrigin', () => {
  it('places the port on the loopback address', () => {
    expect(coreOrigin(52_817)).toBe('http://127.0.0.1:52817');
  });

  it.each([1, 65_535])('accepts the boundary port %d', (port) => {
    expect(coreOrigin(port)).toBe(`http://127.0.0.1:${String(port)}`);
  });

  it('leaves out port 80, as the URL standard writes the origin of http on its default port', () => {
    expect(coreOrigin(80)).toBe('http://127.0.0.1');
  });

  it.each([0, 65_536, 80.5, Number.NaN, -1])('refuses %d, which is no port', (port) => {
    expect(() => coreOrigin(port)).toThrow(RangeError);
  });

  it('gives an origin that the URL standard reads back unchanged, for every port', () => {
    fc.assert(
      fc.property(fc.integer({ min: 1, max: 65_535 }), (port) => {
        const origin = coreOrigin(port);

        expect(new URL(origin).origin).toBe(origin);
        expect(new URL(origin).hostname).toBe('127.0.0.1');
      }),
    );
  });
});

describe('coreSocketUrl', () => {
  it('keeps the host and the port under the ws scheme', () => {
    expect(coreSocketUrl(coreOrigin(4000), '/lists')).toBe('ws://127.0.0.1:4000/lists');
  });
});
