/**
 * Counts how long the sequence on the canvas has been on her screen, for the time that her
 * answer records (UC-02, success postcondition). The count stops while the window is hidden,
 * and the rules of `screen-time.ts` hold the arithmetic.
 */

import { useCallback, useEffect, useRef } from 'react';

import { pauseTime, resumeTime, type ScreenTime, startTime, timeAt } from './screen-time.ts';

function windowIsVisible(): boolean {
  return document.visibilityState === 'visible';
}

/**
 * Starts the count when the component mounts and follows the window's visibility.
 *
 * The component that calls it stands for one sequence, so a new sequence starts a new count.
 *
 * @returns A function that reads the milliseconds counted so far.
 */
export function useTimeOnScreen(): () => number {
  const time = useRef<ScreenTime | undefined>(undefined);
  useEffect(() => {
    time.current = startTime(performance.now(), windowIsVisible());
    const onVisibilityChange = (): void => {
      const now = performance.now();
      const counted = time.current ?? startTime(now, false);
      time.current = windowIsVisible() ? resumeTime(counted, now) : pauseTime(counted, now);
    };
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, []);
  return useCallback(
    () => (time.current === undefined ? 0 : timeAt(time.current, performance.now())),
    [],
  );
}
