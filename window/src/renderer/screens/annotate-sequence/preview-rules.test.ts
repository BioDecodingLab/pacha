/**
 * The durations of the local API: the instant of a frame and the usual time of a stage (UC-02 V5
 * and E7).
 */

import { describe, expect, it } from 'vitest';

import { usualText } from './Preparing.tsx';
import { durationSeconds } from './preview-rules.ts';

describe('the instant of a frame', () => {
  it.each([
    ['PT1.5S', 1.5],
    ['PT2M3S', 123],
    ['PT1H', 3600],
    [null, 0],
    ['soon', 0],
  ])('reads %s as %d seconds', (instant, seconds) => {
    expect(durationSeconds(instant)).toBe(seconds);
  });
});

describe('the usual time of a stage', () => {
  it.each([
    ['PT15S', 'unos 15\u00a0s'],
    ['PT1M29S', 'unos 89\u00a0s'],
    ['PT1M30S', 'unos 2\u00a0min'],
    ['PT0S', ''],
  ])('writes %s as «%s»', (duration, text) => {
    expect(usualText(duration)).toBe(text);
  });
});
