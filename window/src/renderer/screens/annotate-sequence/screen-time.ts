/**
 * The rules that measure how long a sequence was on her screen before she saved it (UC-02,
 * success postcondition). Her median time per sequence comes from this record, and it gives the
 * speed that QA-1 measures.
 *
 * A time that she spent with the window hidden or covered by a card adds nothing, since PACHA
 * cannot tell whether she looked at the sequence. The rules take the moment as a number, so a
 * test arranges them with plain data and never waits.
 */

/** The time that a sequence has been on her screen: what passed, and since when it runs. */
export interface ScreenTime {
  /** The milliseconds of the stretches that ended. */
  readonly elapsed: number;
  /** The moment the running stretch began, or undefined while the count is stopped. */
  readonly runningSince: number | undefined;
}

/**
 * Starts counting when a sequence shows.
 *
 * @param now - The moment, in milliseconds on a clock that never steps back.
 * @param visible - Whether the sequence is in front of her at that moment.
 * @param counted - The milliseconds that an earlier session kept for the sequence (UC-02 E2).
 * @returns The count, which runs only while the sequence is in front of her.
 */
export function startTime(now: number, visible: boolean, counted = 0): ScreenTime {
  return { elapsed: counted, runningSince: visible ? now : undefined };
}

/**
 * Reads how long the sequence has been on her screen.
 *
 * @param time - The count.
 * @param now - The moment of the reading.
 * @returns The milliseconds counted, never negative.
 */
export function timeAt(time: ScreenTime, now: number): number {
  return time.runningSince === undefined
    ? time.elapsed
    : time.elapsed + Math.max(0, now - time.runningSince);
}

/**
 * Stops the count when the window becomes hidden or a card covers it.
 *
 * @param time - The count.
 * @param now - The moment the sequence left her sight.
 * @returns The count without the running stretch; a count that is stopped stays as it is.
 */
export function pauseTime(time: ScreenTime, now: number): ScreenTime {
  return time.runningSince === undefined
    ? time
    : { elapsed: timeAt(time, now), runningSince: undefined };
}

/**
 * Resumes the count when the sequence is in front of her again.
 *
 * @param time - The count.
 * @param now - The moment the sequence came back.
 * @returns The count running from that moment; a count that already runs stays as it is.
 */
export function resumeTime(time: ScreenTime, now: number): ScreenTime {
  return time.runningSince === undefined ? { elapsed: time.elapsed, runningSince: now } : time;
}
