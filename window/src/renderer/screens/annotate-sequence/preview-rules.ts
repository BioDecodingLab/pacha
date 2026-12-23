/**
 * The one reader of the local API's durations, which the preview of one animal and the card of
 * the preparation share (UC-02 V5 and E7).
 */

const DURATION = /^PT(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?$/;

/**
 * Reads a duration that the local API writes in ISO 8601, such as «PT1.5S»: the instant of a
 * frame from the start of its clip, or the usual time of a stage.
 *
 * @param duration - The duration, or null for a frame of a photo.
 * @returns The seconds, 0 for a photo or a text that is no duration.
 */
export function durationSeconds(duration: string | null): number {
  const parts = duration === null ? null : DURATION.exec(duration);
  if (parts === null) {
    return 0;
  }
  // A group that matched nothing is undefined, whatever its declared type says.
  const [hours = 0, minutes = 0, seconds = 0] = parts.slice(1).map((part) => Number(part || '0'));
  return hours * 3600 + minutes * 60 + seconds;
}
