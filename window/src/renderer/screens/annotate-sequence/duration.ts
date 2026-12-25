/**
 * The ISO 8601 durations of the local API, written and read, such as the instant of a frame of a
 * clip, a stretch of behaviour and the time a sequence was on her screen.
 */

const MILLISECONDS_IN_SECOND = 1000;
const SECONDS_IN_MINUTE = 60;
const SECONDS_IN_HOUR = 3600;

/**
 * Writes a length of time as the ISO 8601 duration that the local API reads.
 *
 * The text rounds to the millisecond and never goes below zero, so a clock that steps back adds
 * nothing to the time that her answer records.
 *
 * @param milliseconds - A length of time.
 * @returns Text such as «PT0S», «PT7.5S» or «PT1M15.25S».
 */
export function durationText(milliseconds: number): string {
  const total = Number.isFinite(milliseconds) ? Math.max(0, Math.round(milliseconds)) : 0;
  const wholeSeconds = Math.floor(total / MILLISECONDS_IN_SECOND);
  const hours = Math.floor(wholeSeconds / SECONDS_IN_HOUR);
  const minutes = Math.floor((wholeSeconds % SECONDS_IN_HOUR) / SECONDS_IN_MINUTE);
  const seconds = (wholeSeconds % SECONDS_IN_MINUTE) + (total % MILLISECONDS_IN_SECOND) / 1000;
  const parts = [
    hours === 0 ? '' : `${String(hours)}H`,
    minutes === 0 ? '' : `${String(minutes)}M`,
    seconds === 0 ? '' : `${String(seconds)}S`,
  ].join('');
  return parts === '' ? 'PT0S' : `PT${parts}`;
}

// The parts of an ISO 8601 duration that the local API writes, days included.
const DURATION = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$/;

/**
 * Reads a duration of the local API.
 *
 * @param text - Text such as «PT1M15.25S».
 * @returns The milliseconds, or 0 for text that is no duration.
 */
export function durationMs(text: string): number {
  const found = DURATION.exec(text);
  if (found === null) {
    return 0;
  }
  const [, days, hours, minutes, seconds] = found.map((part) => Number(part || 0));
  return Math.round(
    ((((days ?? 0) * 24 + (hours ?? 0)) * 60 + (minutes ?? 0)) * 60 + (seconds ?? 0)) * 1000,
  );
}
