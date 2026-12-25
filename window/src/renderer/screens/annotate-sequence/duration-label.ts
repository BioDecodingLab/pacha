/** How the screen words a duration that the core writes in ISO 8601, such as «PT1H5M». */

const ISO = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$/u;

/** A duration in whole minutes, with 0 for a text the window cannot read. */
export function minutesOf(duration: string): number {
  const found = ISO.exec(duration);
  if (found === null) {
    return 0;
  }
  const [, days = '0', hours = '0', minutes = '0', seconds = '0'] = found;
  return (
    Number(days) * 24 * 60 + Number(hours) * 60 + Number(minutes) + Math.floor(Number(seconds) / 60)
  );
}

/**
 * Words a number of minutes as frames 183:16912 and 545:92306 do, such as «1 h 05 min».
 *
 * @param minutes - The minutes.
 * @returns The words.
 */
export function minutesLabel(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) {
    return `${String(rest)} min`;
  }
  return rest === 0
    ? `${String(hours)} h`
    : `${String(hours)} h ${String(rest).padStart(2, '0')} min`;
}
