import { act, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { WindowLayout } from './layout.ts';
import { useWindowLayout } from './use-window-layout.ts';

// jsdom lays nothing out and keeps the window 1024 px wide, so each test sets the width itself
// and sends the resize event that a browser sends.
function resizeWindow(width: number): void {
  vi.stubGlobal('innerWidth', width);
  window.dispatchEvent(new Event('resize'));
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('useWindowLayout', () => {
  it.each([
    [1600, WindowLayout.Wide],
    [1280, WindowLayout.Medium],
    [800, WindowLayout.Narrow],
  ])('gives a window %d px wide the %s layout at the first render', (width, layout) => {
    vi.stubGlobal('innerWidth', width);

    const { result } = renderHook(() => useWindowLayout());

    expect(result.current).toBe(layout);
  });

  it('follows the window down across both thresholds and back up to the wide layout', () => {
    vi.stubGlobal('innerWidth', 1600);
    const { result } = renderHook(() => useWindowLayout());
    const layouts = [result.current];

    for (const width of [1100, 700, 1500]) {
      act(() => {
        resizeWindow(width);
      });
      layouts.push(result.current);
    }

    expect(layouts).toEqual([
      WindowLayout.Wide,
      WindowLayout.Medium,
      WindowLayout.Narrow,
      WindowLayout.Wide,
    ]);
  });

  it('stops listening once the component unmounts', () => {
    const addListener = vi.spyOn(window, 'addEventListener');
    const removeListener = vi.spyOn(window, 'removeEventListener');
    const { unmount } = renderHook(() => useWindowLayout());
    const listener = addListener.mock.calls.find(([type]) => type === 'resize')?.[1];
    expect(listener).toBeTypeOf('function');

    unmount();

    expect(removeListener).toHaveBeenCalledWith('resize', listener);
  });
});
