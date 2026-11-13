import { inspect } from 'node:util';

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { LAUNCH_KEY_BYTES, LaunchKey } from './launch-key.ts';

// The core refuses a key shorter than this (MINIMUM_LENGTH in pacha.local_api.launch_key).
const CORE_MINIMUM_LENGTH = 32;

describe('LaunchKey', () => {
  it('draws 32 random bytes and writes them as 43 base64url characters', () => {
    const sizes: number[] = [];

    const key = LaunchKey.create((size) => {
      sizes.push(size);
      return Buffer.alloc(size, 0xff);
    });

    expect(sizes).toEqual([LAUNCH_KEY_BYTES]);
    // 256 bits fill 42 characters of six bits and four bits of the last one, «8» (111100).
    expect(key.handOver()).toBe('_'.repeat(42) + '8');
  });

  it('gives a text that the core accepts and that holds the same bytes, for any bytes', () => {
    fc.assert(
      fc.property(fc.uint8Array({ minLength: 32, maxLength: 32 }), (bytes) => {
        const key = LaunchKey.create(() => Buffer.from(bytes));

        expect(key.handOver()).toMatch(/^[A-Za-z0-9_-]{43}$/u);
        expect(key.handOver().length).toBeGreaterThanOrEqual(CORE_MINIMUM_LENGTH);
        expect(Buffer.from(key.handOver(), 'base64url')).toEqual(Buffer.from(bytes));
      }),
    );
  });

  it('makes a different key at each launch', () => {
    const first = LaunchKey.create();
    const second = LaunchKey.create();

    expect(first.handOver()).not.toBe(second.handOver());
  });

  it('sends the key under the bearer scheme', () => {
    const key = LaunchKey.create(() => Buffer.alloc(LAUNCH_KEY_BYTES, 1));

    expect(key.authorization()).toBe(`Bearer ${key.handOver()}`);
  });

  it('hides its text from every printed form, so no log holds it', () => {
    const key = LaunchKey.create();

    const printed = [String(key), JSON.stringify({ key }), inspect(key), inspect({ key })];

    for (const form of printed) {
      expect(form).not.toContain(key.handOver());
      expect(form).toContain('LaunchKey(hidden)');
    }
  });
});
