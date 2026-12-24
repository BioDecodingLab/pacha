/** The pure rules of the conversation screen: moments, media names and dates (UC-45). */

import type { components } from '../../../shared/api/schema.ts';
import { MONTHS, spanishList, TEXTS } from './texts.ts';

/** The shapes of the local API that the screen reads. */
export type Schemas = components['schemas'];

const DURATION = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?)?$/u;
const CLOCK = /^(\d{1,3}):([0-5]\d)$/u;
const MINUTE = 60_000;
const DAY = 86_400_000;

/**
 * Reads an ISO 8601 duration, as the core writes a moment of a clip.
 *
 * @param duration - Such as `PT1M5S`.
 * @returns The whole seconds, rounded down, or 0 for a text that is no duration.
 */
export function secondsOfDuration(duration: string): number {
  const [, days = '0', hours = '0', minutes = '0', seconds = '0'] = DURATION.exec(duration) ?? [];
  return Math.floor(
    Number(days) * 86_400 + Number(hours) * 3600 + Number(minutes) * 60 + Number(seconds),
  );
}

/**
 * Writes seconds as the clock of a clip.
 *
 * @param seconds - Whole seconds from the clip's start.
 * @returns Such as `0:07`.
 */
export function clockOf(seconds: number): string {
  return `${String(Math.floor(seconds / 60))}:${String(seconds % 60).padStart(2, '0')}`;
}

/**
 * Reads the moment that a person typed.
 *
 * @param text - Minutes and seconds, such as `0:07`.
 * @returns The duration that the core takes, or undefined when the text is no clock.
 */
export function durationOfClock(text: string): string | undefined {
  const parts = CLOCK.exec(text.trim());
  return parts === null ? undefined : `PT${String(Number(parts[1]) * 60 + Number(parts[2]))}S`;
}

/** One medium of the sequence, with the name that a person calls it. */
export interface NamedMedium {
  readonly medium: string;
  /** Such as «foto 2», «video» or «video 2». */
  readonly name: string;
  readonly clip: boolean;
  /** The length of a clip; 0 for a photo, or where the screen cannot list the media. */
  readonly seconds: number;
}

/**
 * Names each medium by its kind and its place among the media of that kind.
 *
 * @param media - The sequence's media, in the order the core gives them.
 * @returns The media with their names; a lone clip is «video», without a number.
 */
export function namedMedia(media: readonly Schemas['MediaSummary'][]): readonly NamedMedium[] {
  const clips = media.filter((each) => each.kind === 'clip').length;
  let photos = 0;
  let videos = 0;
  return media.map((each) => {
    const clip = each.kind === 'clip';
    const place = clip ? ++videos : ++photos;
    return {
      medium: each.medium,
      name: clip ? (clips === 1 ? TEXTS.video : TEXTS.numberedVideo(place)) : TEXTS.photo(place),
      clip,
      seconds: each.duration === null ? 0 : secondsOfDuration(each.duration),
    };
  });
}

/**
 * Names the media that the messages cite, for an annotator.
 *
 * The core lets her open a medium and not list the sequence's media (D-190), so a citation is all
 * that the screen knows of one: a moment shows that it is a clip.
 *
 * @param messages - The messages that she reads.
 * @returns Each cited medium once, numbered when there are several.
 */
export function citedMedia(messages: readonly Schemas['MessageView'][]): readonly NamedMedium[] {
  const clips = new Map<string, boolean>();
  for (const { reference } of messages) {
    if (reference !== null) {
      const clip = clips.get(reference.medium) === true || reference.instant !== null;
      clips.set(reference.medium, clip);
    }
  }
  return [...clips].map(([medium, clip], index) => {
    const name = clip ? TEXTS.citedVideo : TEXTS.citedMedium;
    return {
      medium,
      name: clips.size === 1 ? name : `${name} ${String(index + 1)}`,
      clip,
      seconds: 0,
    };
  });
}

/**
 * Names what a message points to.
 *
 * @param reference - The medium and, for a clip, the moment.
 * @param media - The sequence's media with their names.
 * @returns Such as «foto 2» or «video en 0:07».
 */
export function referenceName(
  reference: Schemas['MediaReference'],
  media: readonly NamedMedium[],
): string {
  const name = media.find((each) => each.medium === reference.medium)?.name ?? TEXTS.someMedium;
  return reference.instant === null
    ? name
    : TEXTS.atMoment(name, clockOf(secondsOfDuration(reference.instant)));
}

/**
 * Says which media the sequence holds, after a moment outside a clip was refused (UC-45 E4).
 *
 * @param media - The sequence's media.
 * @param cited - The medium that she tried to cite, whose length bounds the moment.
 * @returns One or two sentences.
 */
export function heldMedia(media: readonly NamedMedium[], cited: string): string {
  const photos = media.filter((each) => !each.clip).length;
  const parts = [
    ...(photos === 0 ? [] : [TEXTS.photos(photos)]),
    ...media.filter((each) => each.clip).map((each) => TEXTS.videoLasting(each.seconds)),
  ];
  const held = TEXTS.held(spanishList(parts));
  const clip = media.find((each) => each.medium === cited && each.clip);
  return clip === undefined ? held : `${held} ${TEXTS.momentRange(clockOf(clip.seconds))}`;
}

/**
 * Writes a calendar date as the Figma does.
 *
 * @param date - An ISO date, such as `2026-03-14`.
 * @returns Such as «14 mar 2026».
 */
export function dayOf(date: string): string {
  const [year = '', month = '', day = ''] = date.split('-');
  return `${String(Number(day))} ${MONTHS[Number(month) - 1] ?? ''} ${year}`;
}

/**
 * Says how long ago a message was written, as frame 51:2216 does.
 *
 * Days are calendar days of the computer, so a message of last night reads «ayer».
 *
 * @param writtenAt - The moment the message was written.
 * @param now - The present.
 * @returns «ahora», «hace 5 min», «hace 1 h», «hoy», «ayer», «hace 3 días» or the date.
 */
export function whenWritten(writtenAt: string, now: Date): string {
  const at = new Date(writtenAt);
  const midnight = (moment: Date): number => new Date(moment).setHours(0, 0, 0, 0);
  const days = Math.round((midnight(now) - midnight(at)) / DAY);
  if (days <= 0) {
    const minutes = Math.floor((now.getTime() - at.getTime()) / MINUTE);
    if (minutes < 1) {
      return TEXTS.justNow;
    }
    if (minutes < 60) {
      return TEXTS.minutesAgo(minutes);
    }
    return minutes < 120 ? TEXTS.anHourAgo : TEXTS.today;
  }
  if (days === 1) {
    return TEXTS.yesterday;
  }
  if (days < 7) {
    return TEXTS.daysAgo(days);
  }
  const month = String(at.getMonth() + 1);
  return dayOf(`${String(at.getFullYear())}-${month}-${String(at.getDate())}`);
}

/**
 * Writes a field's name inside a sentence.
 *
 * @param field - The field's name, such as «Especie».
 * @returns The name with a lower-case first letter.
 */
export function inSentence(field: string): string {
  return `${field.charAt(0).toLocaleLowerCase('es')}${field.slice(1)}`;
}
