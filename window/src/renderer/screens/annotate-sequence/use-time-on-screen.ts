/**
 * Counts how long the sequence on the canvas has been on her screen, for the time that her
 * answer records (UC-02, success postcondition). The count stops while the window is hidden or
 * a card covers it, and the rules of `screen-time.ts` hold the arithmetic.
 */

import { useCallback, useContext, useEffect, useRef } from 'react';

import { ScreenCovered } from '../../shell/screen-cover.ts';
import { pauseTime, resumeTime, type ScreenTime, startTime, timeAt } from './screen-time.ts';

/**
 * Starts the count when the component mounts and follows what keeps the sequence from her.
 *
 * The component that calls it stands for one sequence, so a new sequence starts a new count.
 *
 * @param kept - The milliseconds that PACHA kept with her work on the sequence, so her answer
 *   counts every stretch that the sequence was on her screen (UC-02 E2).
 * @returns A function that reads the milliseconds counted so far.
 */
export function useTimeOnScreen(kept = 0): () => number {
  const covered = useContext(ScreenCovered);
  const time = useRef<ScreenTime | undefined>(undefined);
  useEffect(() => {
    // The count keeps what it holds while a card or another window is in front of the sequence.
    const follow = (): void => {
      const now = performance.now();
      const shown = !covered && document.visibilityState === 'visible';
      const counted = time.current ?? startTime(now, shown, kept);
      time.current = shown ? resumeTime(counted, now) : pauseTime(counted, now);
    };
    follow();
    document.addEventListener('visibilitychange', follow);
    return () => {
      document.removeEventListener('visibilitychange', follow);
    };
  }, [covered, kept]);
  return useCallback(
    () => (time.current === undefined ? kept : timeAt(time.current, performance.now())),
    [kept],
  );
}
