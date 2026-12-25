/**
 * The pure rules of the media of a card: the days that group them, the dates that the card view
 * writes, and whether the camera's dates fit the deployment (Figma frame 137:13475).
 *
 * Every date and time keeps the camera's clock as the core sent it, with the deployment's UTC
 * offset (QA-7), so the computer's time zone never moves a photo to another day.
 */

import type { components } from '../../../shared/api/schema.ts';
import { dayLabel } from '../import-card/format.ts';
import { CARD_TEXTS, DONE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** One medium of a sequence, as list_sequence_media gives it. */
export type Medium = Schemas['MediaSummary'];
/** One sequence of a card, as list_card_sequences gives it. */
export type CardSequence = Schemas['SequenceSummary'];
/** One deployment, as list_deployments gives it. */
export type Deployment = Schemas['DeploymentSummary'];

/** The media of one sequence that the view shows. */
export interface SequenceMedia {
  readonly sequence: string;
  readonly media: readonly Medium[];
}

/** A medium with the sequence that holds it. */
export interface CardMedium {
  readonly medium: Medium;
  readonly sequence: SequenceMedia;
}

/** The media that the camera dated on one day, or the media without a time. */
export interface DayGroup {
  /** The day as `YYYY-MM-DD`, or the empty text for media without a time. */
  readonly day: string;
  readonly media: readonly CardMedium[];
}

const DAY_LENGTH = 'YYYY-MM-DD'.length;

function dayOf(moment: string | null): string {
  return moment === null ? '' : moment.slice(0, DAY_LENGTH);
}

// The camera's times share one offset, so their texts sort in time order; a medium without a time
// comes last.
function byCameraTime(one: string | null, other: string | null): number {
  if (one === null || other === null) {
    return Number(one === null) - Number(other === null);
  }
  return one < other ? -1 : Number(one > other);
}

/**
 * Writes the time of day of a moment with its seconds, as a burst of photos needs them.
 *
 * @param moment - An ISO 8601 date and time, or null.
 * @returns Text such as «14:12:18», or «Sin hora legible».
 */
export function timeOfDay(moment: string | null): string {
  return /T(\d{2}:\d{2}:\d{2})/.exec(moment ?? '')?.[1] ?? CARD_TEXTS.noTime;
}

/**
 * Writes a day with its weekday, such as «Domingo 20 sep 2026».
 *
 * @param day - A day as `YYYY-MM-DD`, or the empty text.
 * @returns The day in words.
 */
export function weekdayLabel(day: string): string {
  if (day === '') {
    return CARD_TEXTS.noTime;
  }
  const weekday = new Intl.DateTimeFormat('es-ES', { weekday: 'long', timeZone: 'UTC' }).format(
    new Date(`${day}T00:00:00Z`),
  );
  return `${weekday.charAt(0).toUpperCase()}${weekday.slice(1)} ${dayLabel(`${day}T00:00:00`)}`;
}

/**
 * Groups the media of the shown sequences by the day that the camera gave them.
 *
 * @param sequences - The sequences with their media.
 * @returns One group per day in the order of the days, the media without a time last.
 */
export function dayGroups(sequences: readonly SequenceMedia[]): readonly DayGroup[] {
  const media = sequences
    .flatMap((sequence) => sequence.media.map((medium) => ({ medium, sequence })))
    .sort((one, other) => byCameraTime(one.medium.taken_at, other.medium.taken_at));
  const groups = new Map<string, CardMedium[]>();
  for (const each of media) {
    const day = dayOf(each.medium.taken_at);
    groups.set(day, [...(groups.get(day) ?? []), each]);
  }
  return [...groups].map(([day, grouped]) => ({ day, media: grouped }));
}

/**
 * Says whether the camera dated any sequence before the deployment began or after it ended. A
 * deployment that has not ended holds every later date.
 *
 * @param sequences - The card's sequences.
 * @param deployment - The deployment that holds the card.
 * @returns True when a date falls outside the period, by day.
 */
export function datesOutsidePeriod(
  sequences: readonly CardSequence[],
  deployment: Pick<Deployment, 'start' | 'end'>,
): boolean {
  const start = dayOf(deployment.start);
  const end = deployment.end === null ? undefined : dayOf(deployment.end);
  return sequences.some(
    (each) => dayOf(each.start) < start || (end !== undefined && dayOf(each.end) > end),
  );
}

/**
 * Writes the period of a deployment.
 *
 * @param deployment - The deployment.
 * @returns Text such as «13 may 2025 – 4 oct 2025», or «desde el 13 may 2025» while it runs.
 */
export function periodLabel(deployment: Pick<Deployment, 'start' | 'end'>): string {
  return deployment.end === null
    ? DONE_TEXTS.since(dayLabel(deployment.start))
    : DONE_TEXTS.periodLabel(dayLabel(deployment.start), dayLabel(deployment.end));
}

/**
 * Names the station of a deployment by its code.
 *
 * @param deployment - The deployment, or undefined when no list gave it.
 * @returns The code, or «estación sin código».
 */
export function stationName(deployment: Deployment | undefined): string {
  return deployment?.place?.code ?? DONE_TEXTS.unknownStation;
}

/**
 * Names a deployment by its station and period.
 *
 * @param deployment - The deployment, or undefined when no list gave it.
 * @returns Text such as «ST03 · 13 may 2025 – 4 oct 2025».
 */
export function deploymentName(deployment: Deployment | undefined): string {
  return deployment === undefined
    ? DONE_TEXTS.unknownStation
    : DONE_TEXTS.deploymentLabel(stationName(deployment), periodLabel(deployment));
}

/**
 * Writes a moment on this computer's clock, for the time of an act, which the core sends in UTC.
 *
 * @param moment - The moment.
 * @returns Text such as «2025-09-20T14:12», which the format helpers read.
 */
export function localMoment(moment: Date): string {
  const two = (value: number): string => String(value).padStart(2, '0');
  const day = `${String(moment.getFullYear())}-${two(moment.getMonth() + 1)}-${two(moment.getDate())}`;
  return `${day}T${two(moment.getHours())}:${two(moment.getMinutes())}`;
}
