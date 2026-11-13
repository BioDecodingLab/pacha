import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { layoutForWidth, WindowLayout } from './layout.ts';

describe('layoutForWidth', () => {
  it.each([
    [640, WindowLayout.Narrow],
    [1023, WindowLayout.Narrow],
    [1024, WindowLayout.Medium],
    [1439, WindowLayout.Medium],
    [1440, WindowLayout.Wide],
    [2560, WindowLayout.Wide],
  ])('gives a window %d px wide the %s layout', (width, layout) => {
    expect(layoutForWidth(width)).toBe(layout);
  });

  it('never gives a wider window a narrower layout', () => {
    const order = [WindowLayout.Narrow, WindowLayout.Medium, WindowLayout.Wide];
    fc.assert(
      fc.property(
        fc.integer({ min: 640, max: 4000 }),
        fc.integer({ min: 0, max: 2000 }),
        (width, extra) => {
          expect(order.indexOf(layoutForWidth(width + extra))).toBeGreaterThanOrEqual(
            order.indexOf(layoutForWidth(width)),
          );
        },
      ),
    );
  });
});
