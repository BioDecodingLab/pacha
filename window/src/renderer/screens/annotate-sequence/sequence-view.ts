/**
 * The rules of the annotation canvas that need no screen: the line above the media, the batch's
 * paws, the zoom steps, the bytes of a medium and the view filters (UC-02 step 2).
 *
 * Each rule changes only what the annotator sees. The stored media stay as the camera took
 * them, as step 2 of UC-02 asks of every tool of the image analysis kit.
 */

import type { components } from '../../../shared/api/schema.ts';
import { countLabel, dayLabel } from '../import-card/format.ts';
import { TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** The sequence that get_next_sequence returns. */
export type SequenceToAnswer = Schemas['SequenceToAnswer'];

/** One medium of the sequence, a photo or a clip. */
export type MediaView = Schemas['MediaView'];

/**
 * One medium on the canvas. A medium under review can lack its time of taking, so the type says
 * so with null, and the line above the stage then leaves the time out.
 */
export type CanvasMedium = Omit<MediaView, 'taken_at'> & { readonly taken_at: string | null };

/**
 * What the canvas draws of a sequence: its media and the place of its deployment. The annotation
 * screen gives it a sequence to answer and the review screen a sequence under review, which both
 * hold these two parts.
 */
export type CanvasSequence = Pick<SequenceToAnswer, 'deployment'> & {
  readonly media: readonly CanvasMedium[];
};

/** The place and the moment of the sequence's deployment. */
export type SequencePlace = Schemas['SequencePlace'];

/** What get_medium returns: the kind, the content in base64 and whether a reader decodes it. */
export type MediaFile = Schemas['MediaFile'];

/** The states of a medium's file, as Media keeps them. */
export type FileState = Schemas['FileState'];

/**
 * The file states in which the canvas shows a mark in place of the medium and never asks for
 * its file, since a file in the recycle bin waits to be erased and an erased file never returns
 * (UC-02 E14, D-956, D-968).
 */
export const HIDDEN_STATES: ReadonlySet<FileState> = new Set<FileState>([
  'in the recycle bin',
  'erased',
]);

/**
 * Says whether the canvas asks get_medium for a medium's file.
 *
 * @param medium - A medium of the sequence.
 * @returns False for a file in the recycle bin or erased, true otherwise.
 */
export function asksForFile(medium: CanvasMedium): boolean {
  return medium.state === null || !HIDDEN_STATES.has(medium.state);
}

const MOMENT = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})/;

/**
 * Writes the moment a camera took a medium, on the camera's own clock.
 *
 * The text keeps the clock of the string that the core sent, with no change of time zone,
 * because a camera's time is the station's local time.
 *
 * @param takenAt - An ISO 8601 date and time, such as `2025-05-16T14:11:12`.
 * @returns Text such as «16 may 2025, 14:11:12», or the text itself when it holds no time.
 */
export function takenAtLabel(takenAt: string): string {
  const parts = MOMENT.exec(takenAt);
  if (parts === null) {
    return takenAt;
  }
  const [, , , , hour, minute, second] = parts;
  return `${dayLabel(takenAt)}, ${hour ?? ''}:${minute ?? ''}:${second ?? ''}`;
}

/**
 * Writes the height band of a station, which the canvas shows in place of its exact height,
 * since step 2 of UC-02 shows the height in a band of 500 m.
 *
 * @param place - The sequence's place.
 * @returns Text such as «3 000 a 3 500 m», or undefined when the station has no height.
 */
export function heightBandLabel(place: SequencePlace): string | undefined {
  const band = place.height_band;
  if (band === null) {
    return undefined;
  }
  return TEXTS.heightBand(countLabel(band.from_metres), countLabel(band.to_metres));
}

/**
 * Gives the position of a medium among the media of its kind, as the header counts them.
 *
 * @param media - The media of the sequence, in the order the core gave.
 * @param index - The position of the shown medium in that list.
 * @returns The medium's number among its kind, from 1, and how many media share its kind.
 */
export function positionOfKind(
  media: readonly CanvasMedium[],
  index: number,
): { readonly number: number; readonly count: number } {
  const shown = media[index];
  if (shown === undefined) {
    return { number: 0, count: 0 };
  }
  const sameKind = media.filter((medium) => medium.kind === shown.kind);
  return { number: sameKind.indexOf(shown) + 1, count: sameKind.length };
}

/**
 * Writes the line above the media: which medium shows, when the camera took it, the station
 * and the height band (UC-02 step 2, Figma frame 395:698).
 *
 * @param sequence - The media and the place of the sequence on the canvas.
 * @param index - The position of the shown medium.
 * @returns Text such as «Foto 1 de 3 · 16 may 2025, 14:11:12 · KUY03 · 3 000 a 3 500 m».
 */
export function headerLine(sequence: CanvasSequence, index: number): string {
  const shown = sequence.media[index];
  if (shown === undefined) {
    return sequence.deployment.station_code;
  }
  const { number, count } = positionOfKind(sequence.media, index);
  // A medium without a time of its camera and an earlier sequence without a station leave those
  // parts out (UC-02 V10, D-1114).
  const parts = [
    TEXTS.mediumOf(shown.kind, number, count),
    ...(shown.taken_at === null || shown.taken_at === '' ? [] : [takenAtLabel(shown.taken_at)]),
    ...(sequence.deployment.station_code === '' ? [] : [sequence.deployment.station_code]),
  ];
  const band = heightBandLabel(sequence.deployment);
  if (band !== undefined) {
    parts.push(band);
  }
  return parts.join(' · ');
}

/** The number of paws in the batch's progress, as frame 368:43576 draws them. */
export const PAWS = 20;

/** What one paw of the batch's progress shows. */
export const PawState = {
  /** Every sequence of the paw's share is answered. */
  Done: 'done',
  /** The paw holds the sequence on the canvas. */
  Current: 'current',
  /** The paw's share waits. */
  Waiting: 'waiting',
} as const;

/** What one paw of the batch's progress shows. */
export type PawState = (typeof PawState)[keyof typeof PawState];

/** One paw of the batch's progress: its number in the row, from 1, and what it shows. */
export interface Paw {
  readonly number: number;
  readonly state: PawState;
}

/**
 * Splits the batch into 20 paws: the paws of the sequences already behind her show done, the
 * paw that holds the sequence on the canvas shows current, and the rest wait. Sequence 15 of
 * 120 gives two paws done and the third current, as frame 46:841 draws it.
 *
 * @param size - The number of sequences in the batch.
 * @param left - The sequences of the batch that she has not answered, the one on the canvas
 *   included.
 * @returns Twenty paws, from the first share of the batch to the last.
 */
export function pawStates(size: number, left: number): readonly Paw[] {
  const position = sequencePosition(size, left);
  const done = size <= 0 ? 0 : Math.floor(((position - 1) * PAWS) / size);
  return Array.from({ length: PAWS }, (_, index) => {
    const number = index + 1;
    if (index < done) {
      return { number, state: PawState.Done };
    }
    const current = index === done && position > 0;
    return { number, state: current ? PawState.Current : PawState.Waiting };
  });
}

/**
 * Gives the number of the sequence on the canvas within its batch.
 *
 * count_sequences_left counts the sequences that she has not answered, and the one on the
 * canvas is among them until she saves it (contracts_BC1a.json). A batch of 120 with 106 left
 * therefore has 14 sequences behind her and shows the 15th.
 *
 * @param size - The number of sequences in the batch.
 * @param left - The sequences of the batch that she has not answered, the one on the canvas
 *   included.
 * @returns A number from 1 to the batch's size, or 0 for an empty batch.
 */
export function sequencePosition(size: number, left: number): number {
  if (size <= 0) {
    return 0;
  }
  return Math.min(size, Math.max(1, size - left + 1));
}

/**
 * The zoom steps, in per cent of the fitted view. At 100 % the medium fits the stage whole, so
 * «Ajustar» returns to it and «−» stops there.
 */
export const ZOOM_STEPS = [100, 125, 150, 200, 300, 400] as const;

/** One zoom step. */
export type Zoom = (typeof ZOOM_STEPS)[number];

/**
 * Gives the next zoom step in a direction.
 *
 * @param zoom - The zoom now.
 * @param direction - 1 to zoom in, -1 to zoom out.
 * @returns The next step, or the same zoom at either end.
 */
export function nextZoom(zoom: Zoom, direction: 1 | -1): Zoom {
  const index = ZOOM_STEPS.indexOf(zoom) + direction;
  return ZOOM_STEPS[Math.min(ZOOM_STEPS.length - 1, Math.max(0, index))] ?? zoom;
}

/**
 * Reads the URL-safe base64 in which the local API writes a medium's content (RFC 4648,
 * section 5); the standard alphabet and missing padding are read too.
 *
 * @param text - The content as the core wrote it.
 * @returns The bytes of the file.
 */
export function bytesOfBase64(text: string): Uint8Array<ArrayBuffer> {
  const standard = text.replaceAll('-', '+').replaceAll('_', '/');
  const padded = standard.padEnd(Math.ceil(standard.length / 4) * 4, '=');
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return bytes;
}

/** How the annotator set the view of the media: brightness, contrast and the night levels. */
export interface ViewSettings {
  /** From -50 to 50; 0 leaves the brightness as the camera took it. */
  readonly brightness: number;
  /** From -50 to 50; 0 leaves the contrast as the camera took it. */
  readonly contrast: number;
  /** Whether the levels of each medium stretch to its whole range (see `levelsOfLuminance`). */
  readonly evenOut: boolean;
}

/** The view as the camera took the media. */
export const PLAIN_VIEW: ViewSettings = { brightness: 0, contrast: 0, evenOut: false };

/** The darkest and the lightest levels of a medium, each from 0 to 1. */
export interface Levels {
  /** The level below which 2 % of the medium's points lie. */
  readonly low: number;
  /** The level above which 2 % of the medium's points lie. */
  readonly high: number;
}

/**
 * Finds the levels that «Igualar las fotos de noche» stretches: the 2nd and the 98th
 * percentiles of the luminance of a medium's points. A night photo whose points lie between
 * 0.10 and 0.40 gives { low: 0.10, high: 0.40 }, and the stretch spreads them from 0 to 1.
 *
 * @param luminances - The luminance of each sampled point, from 0 to 1.
 * @returns The two levels, or undefined when the points are too few or all alike.
 */
export function levelsOfLuminance(luminances: readonly number[]): Levels | undefined {
  if (luminances.length < 2) {
    return undefined;
  }
  const sorted = luminances.toSorted((a, b) => a - b);
  const at = (share: number): number =>
    sorted[Math.min(sorted.length - 1, Math.floor(share * sorted.length))] ?? 0;
  const low = at(0.02);
  const high = at(0.98);
  return high - low < 0.02 ? undefined : { low, high };
}

/**
 * Writes the CSS filter that shows a medium with the annotator's settings.
 *
 * The stretch of the levels maps `low` to black and `high` to white. A brightness of
 * `0.5 / middle` first moves the middle level to 0.5, and a contrast of
 * `1 / ((high - low) * brightness)` then spreads the range around it. Her own brightness and
 * contrast apply after the stretch, each point adding or taking 1 % of the value: +24 gives
 * `brightness(1.24)`, and −50 gives `brightness(0.5)`.
 *
 * @param view - Her settings.
 * @param levels - The levels of the shown medium, when the stretch is on and they are known.
 * @returns A filter such as `brightness(1.24) contrast(1.1)`, or `none`.
 */
export function viewFilter(view: ViewSettings, levels: Levels | undefined): string {
  const filters: string[] = [];
  if (view.evenOut && levels !== undefined) {
    const middle = (levels.low + levels.high) / 2;
    const lift = 0.5 / middle;
    filters.push(
      `brightness(${round(lift)})`,
      `contrast(${round(1 / ((levels.high - levels.low) * lift))})`,
    );
  }
  if (view.brightness !== 0) {
    filters.push(`brightness(${round(1 + view.brightness / 100)})`);
  }
  if (view.contrast !== 0) {
    filters.push(`contrast(${round(1 + view.contrast / 100)})`);
  }
  return filters.length === 0 ? 'none' : filters.join(' ');
}

function round(value: number): string {
  return String(Math.round(value * 1000) / 1000);
}

/**
 * Writes a setting of the view as the popover shows it, with its sign.
 *
 * @param value - A setting from -50 to 50.
 * @returns Text such as «+24», «0» or «−10».
 */
export function signedLabel(value: number): string {
  if (value > 0) {
    return `+${String(value)}`;
  }
  return value < 0 ? `−${String(-value)}` : '0';
}

/**
 * Writes the left sequences as the progress line writes them.
 *
 * @param left - The sequences left.
 * @returns Text such as «106 por responder».
 */
export function leftLabel(left: number): string {
  return TEXTS.left(countLabel(left));
}
