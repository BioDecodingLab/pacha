/**
 * Turns the core's numbers, durations and times into the forms that the screen shows.
 *
 * The Figma frames group thousands with a space («2 412») and write times as the camera wrote
 * them («2 sep 2025 08:14»). A time keeps the clock of the string the core sent, with no change
 * of time zone, because a camera's time is the station's local time and a coordinator compares
 * it with the field form of that station (UC-14 E4).
 */

// The Figma writes the month as three lower-case letters; Intl's Spanish «sept» differs.
const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

const ISO_DURATION =
  /^P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$/;

const ISO_MOMENT = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/;

/**
 * Reads an ISO 8601 duration, the form in which the core sends a grouping interval.
 *
 * @param text - A duration such as `PT30S` or `PT1M30S`.
 * @returns The duration in seconds, or undefined when the text is no such duration.
 */
export function durationSeconds(text: string): number | undefined {
  const parts = ISO_DURATION.exec(text);
  if (parts === null || text === 'P' || text.endsWith('T')) {
    return undefined;
  }
  const [days, hours, minutes, seconds] = parts
    .slice(1)
    .map((part: string | undefined) => Number(part ?? '0'));
  return (days ?? 0) * 86_400 + (hours ?? 0) * 3_600 + (minutes ?? 0) * 60 + (seconds ?? 0);
}

/**
 * Writes seconds as the ISO 8601 duration that the core reads.
 *
 * @param seconds - A number of seconds, which the core refuses when it is 0 or less.
 * @returns The duration, such as `PT30S`, with the sign before the whole duration.
 */
export function isoDuration(seconds: number): string {
  return `${seconds < 0 ? '-' : ''}PT${String(Math.abs(seconds))}S`;
}

/**
 * Groups the thousands of a whole number with a no-break space, as the Figma writes them.
 *
 * @param count - A whole number.
 * @returns The number as text, such as «2 412».
 */
export function countLabel(count: number): string {
  const digits = String(Math.abs(Math.trunc(count))).replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0');
  return count < 0 ? `-${digits}` : digits;
}

/**
 * Counts files in Spanish, with the singular for one file.
 *
 * @param count - A number of files.
 * @returns Text such as \u00ab1 archivo\u00bb or \u00ab2 412 archivos\u00bb.
 */
export function filesLabel(count: number): string {
  return count === 1 ? '1 archivo' : `${countLabel(count)} archivos`;
}

/**
 * Writes a number of seconds as the screen names an interval.
 *
 * @param seconds - The interval.
 * @returns Text such as «30 s» or «1,5 s».
 */
export function secondsLabel(seconds: number): string {
  const whole = Number.isInteger(seconds)
    ? countLabel(seconds)
    : seconds.toLocaleString('es-ES', { maximumFractionDigits: 1 });
  return `${whole}\u00a0s`;
}

/**
 * Writes a size in bytes in decimal units, as the Figma writes «14,2 GB».
 *
 * @param bytes - The size.
 * @returns The size with one decimal and its unit.
 */
export function sizeLabel(bytes: number): string {
  const units: readonly [number, string][] = [
    [1e9, 'GB'],
    [1e6, 'MB'],
    [1e3, 'kB'],
  ];
  const [scale, unit] = units.find(([size]) => bytes >= size) ?? [1, 'B'];
  const value = (bytes / scale).toLocaleString('es-ES', { maximumFractionDigits: 1 });
  return `${value}\u00a0${unit}`;
}

/**
 * Writes a share as a whole percentage.
 *
 * @param share - A share from 0 to 1.
 * @returns Text such as «38 %».
 */
export function shareLabel(share: number): string {
  return `${String(Math.round(share * 100))}\u00a0%`;
}

/**
 * Writes the day of a time that the core sent.
 *
 * @param moment - An ISO 8601 date and time.
 * @returns Text such as «31 oct 2025», or the text itself when it holds no date.
 */
export function dayLabel(moment: string): string {
  const parts = ISO_MOMENT.exec(moment);
  if (parts === null) {
    return moment;
  }
  const [, year, month, day] = parts;
  return `${String(Number(day))} ${MONTHS[Number(month) - 1] ?? ''} ${year ?? ''}`;
}

/**
 * Writes the day and the time of a time that the core sent, on the clock that the text carries.
 *
 * @param moment - An ISO 8601 date and time.
 * @returns Text such as «2 sep 2025 08:14».
 */
export function momentLabel(moment: string): string {
  const parts = ISO_MOMENT.exec(moment);
  if (parts === null) {
    return moment;
  }
  const [, , , , hour, minute] = parts;
  return `${dayLabel(moment)} ${hour ?? ''}:${minute ?? ''}`;
}

/**
 * Writes the time of day of a time that the core sent, on the clock that the text carries.
 *
 * @param moment - An ISO 8601 date and time.
 * @returns Text such as «10:02», or the text itself when it holds no time.
 */
export function hourLabel(moment: string): string {
  const parts = ISO_MOMENT.exec(moment);
  if (parts === null) {
    return moment;
  }
  const [, , , , hour, minute] = parts;
  return `${hour ?? ''}:${minute ?? ''}`;
}
