import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { pauseTime, resumeTime, startTime, timeAt } from './screen-time.ts';

describe('the time that a sequence has been on her screen (UC-02, success postcondition)', () => {
  it('counts from the moment the sequence shows while the window is visible', () => {
    expect(timeAt(startTime(1000, true), 8500)).toBe(7500);
  });

  it('counts nothing while the window is hidden', () => {
    const hidden = startTime(1000, false);

    expect(timeAt(hidden, 1_000_000)).toBe(0);
  });

  it('adds nothing for the time that the window stays hidden', () => {
    const shown = startTime(0, true);
    const hidden = pauseTime(shown, 5000);
    const again = resumeTime(hidden, 65_000);

    expect(timeAt(hidden, 60_000)).toBe(5000);
    expect(timeAt(again, 67_000)).toBe(7000);
  });

  it('keeps a count that is already stopped when it is stopped again', () => {
    const stopped = pauseTime(startTime(0, true), 3000);

    expect(pauseTime(stopped, 9000)).toBe(stopped);
  });

  it('keeps a count that already runs when it is resumed again', () => {
    const running = startTime(2000, true);

    expect(resumeTime(running, 9000)).toBe(running);
  });

  it('never reads below zero when the clock reads an earlier moment', () => {
    expect(timeAt(startTime(5000, true), 4000)).toBe(0);
  });

  it('equals the sum of the visible stretches, whatever the number of changes', () => {
    // Each stretch is a visible time and a hidden time; the hidden times never count.
    const stretch = fc.record({
      visible: fc.integer({ min: 0, max: 100_000 }),
      hidden: fc.integer({ min: 0, max: 100_000 }),
    });
    fc.assert(
      fc.property(fc.array(stretch, { maxLength: 20 }), (stretches) => {
        let clock = 0;
        let time = startTime(clock, true);
        for (const { visible, hidden } of stretches) {
          clock += visible;
          time = pauseTime(time, clock);
          clock += hidden;
          time = resumeTime(time, clock);
        }

        const expected = stretches.reduce((sum, { visible }) => sum + visible, 0);
        expect(timeAt(time, clock)).toBe(expected);
      }),
    );
  });
});
