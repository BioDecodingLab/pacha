import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import tokens from '../../design/tokens.json';
import {
  initialWindowSize,
  MINIMUM_WINDOW_SIZE,
  PREFERRED_WINDOW_SIZE,
  windowOptions,
} from './window-options.ts';

describe('initialWindowSize', () => {
  it('opens at the Figma frame of 1440 by 960 on a large screen', () => {
    expect(initialWindowSize({ width: 2560, height: 1400 })).toEqual(PREFERRED_WINDOW_SIZE);
  });

  it('shrinks to the work area of a laptop', () => {
    expect(initialWindowSize({ width: 1366, height: 728 })).toEqual({ width: 1366, height: 728 });
  });

  it('never goes below 640 by 560, even on a smaller work area', () => {
    expect(initialWindowSize({ width: 600, height: 500 })).toEqual(MINIMUM_WINDOW_SIZE);
  });

  it('stays between the minimum and the preferred size, for any work area', () => {
    fc.assert(
      fc.property(fc.nat(10_000), fc.nat(10_000), (width, height) => {
        const size = initialWindowSize({ width, height });

        expect(size.width).toBeGreaterThanOrEqual(MINIMUM_WINDOW_SIZE.width);
        expect(size.width).toBeLessThanOrEqual(PREFERRED_WINDOW_SIZE.width);
        expect(size.height).toBeGreaterThanOrEqual(MINIMUM_WINDOW_SIZE.height);
        expect(size.height).toBeLessThanOrEqual(PREFERRED_WINDOW_SIZE.height);
      }),
    );
  });
});

describe('windowOptions', () => {
  const options = windowOptions('/app/out/preload/index.cjs', PREFERRED_WINDOW_SIZE, false);

  it('keeps the window at least 640 by 560', () => {
    expect([options.minWidth, options.minHeight]).toEqual([640, 560]);
  });

  it('isolates the pages: sandboxed, without Node, apart from the preload script', () => {
    expect(options.webPreferences).toMatchObject({
      preload: '/app/out/preload/index.cjs',
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      webSecurity: true,
    });
  });

  it('paints the frame in the background colour of the mode in force', () => {
    const [light, dark] = tokens.colors['Neutros/fondo'];
    const darkOptions = windowOptions('/p', PREFERRED_WINDOW_SIZE, true);

    expect(options.backgroundColor).toBe(light);
    expect(darkOptions.backgroundColor).toBe(dark);
  });

  it('waits for the page to draw before it shows the window', () => {
    expect(options.show).toBe(false);
  });
});
