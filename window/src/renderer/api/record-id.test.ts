/** The layout of the record identifiers that the window makes (D-580). */

import { afterEach, describe, expect, it, vi } from 'vitest';

import { newRecordId } from './record-id.ts';

/** The instant of the tests, and its 48 bits of milliseconds since 1970 as a UUID writes them. */
const MADE_AT = Date.parse('2030-01-07T09:30:00.123Z');
const TIME_PREFIX = '01b8fbb5-b63b';

/** Makes every byte that the window draws at random equal to one value. */
function drawOnly(byte: number): void {
  vi.spyOn(crypto, 'getRandomValues').mockImplementation((array) => {
    new Uint8Array(array.buffer).fill(byte);
    return array;
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe('newRecordId', () => {
  it.each([
    [0x00, `${TIME_PREFIX}-7000-8000-000000000000`],
    [0xff, `${TIME_PREFIX}-7fff-bfff-ffffffffffff`],
  ])('keeps the time, the version and the variant when every random byte is %i', (byte, made) => {
    vi.useFakeTimers({ now: MADE_AT });
    drawOnly(byte);

    expect(newRecordId()).toBe(made);
  });

  it('differs between two identifiers of one millisecond', () => {
    vi.useFakeTimers({ now: MADE_AT });

    expect(newRecordId()).not.toBe(newRecordId());
  });
});
