/**
 * The rules of the acts on a deployment: which acts a state offers, what each dialog reads from
 * its fields, and how a card's label names a card.
 *
 * The rules are plain functions of values, so that a test can check them without a screen
 * (C15 of D-1066). The core judges every date and state. These rules only decide what the screen
 * can offer and what it sends.
 */

import type { components } from '../../../shared/api/schema.ts';
import type { DeploymentDetail, DeploymentSummary } from './deployment-view.ts';
import {
  formatMomentAt,
  momentAtOffset,
  parseNumber,
  parseOffsetMinutes,
} from './deployment-view.ts';

type Schemas = components['schemas'];

/** The change that `update_deployment` takes. */
export type DeploymentChange = Schemas['DeploymentChange'];
/** A period of days whose last day comes after its first, such as the 7 nights of 6 to 13 July. */
export type Period = Schemas['Period'];
/** What a period without work would cover. */
export type PeriodCheck = Schemas['PeriodCheck'];
/** One conflict that stops a restore, with its proposed fix. */
export type RestoreConflict = Schemas['DeploymentRestoreConflict'];
/** The fixes that a restore applies. */
export type RestoreFixes = Schemas['RestoreFixes'];
/** A visit that the coordinator records by hand. */
export type NewVisit = Schemas['NewVisit'];
/** The action of a visit that can be recorded by hand: every action but the placement. */
export type HandAction = Exclude<Schemas['VisitAction'], 'placement'>;

/** One act that the page of a deployment offers. */
export const Act = {
  End: 'end',
  Reason: 'reason',
  Lost: 'lost',
  Visit: 'visit',
  Correct: 'correct',
  Surveys: 'surveys',
  Period: 'period',
  Card: 'card',
  Delete: 'delete',
} as const;

export type Act = (typeof Act)[keyof typeof Act];

/** A card that a visit took out of the camera, which may be lost or unreadable (UC-13 V12). */
export interface CardTakenOut {
  readonly card: string;
  readonly moment: string;
  readonly action: Schemas['VisitAction'];
}

/**
 * Lists the cards that the deployment's visits took out, oldest visit first.
 *
 * @param detail - The deployment's page.
 * @returns One entry per card, with the visit that took it out.
 */
export function cardsTakenOut(detail: DeploymentDetail): readonly CardTakenOut[] {
  return [...detail.visits]
    .sort((left, right) => Date.parse(left.moment) - Date.parse(right.moment))
    .flatMap((visit) =>
      visit.cards_out.map((card) => ({ card, moment: visit.moment, action: visit.action })),
    );
}

/**
 * Says which acts the page of a deployment offers, in the order of the Figma's buttons.
 *
 * Only an Active deployment can end or lose its camera (UC-13 Update, V2). An Ended one with no
 * media can still take the reason why (V5.1). Every deployment takes a visit by hand, because a
 * missed revision may surface after the retrieval (V11). A card can be lost only once a visit
 * took one out (V12).
 *
 * @param detail - The deployment's page.
 * @returns The acts.
 */
export function actsFor(detail: DeploymentDetail): readonly Act[] {
  const active = detail.state === 'Active';
  const unexplained =
    detail.state === 'Ended' && detail.media_count === 0 && detail.no_media_reason === null;
  return [
    ...(active ? [Act.End] : []),
    ...(unexplained ? [Act.Reason] : []),
    Act.Visit,
    Act.Correct,
    Act.Period,
    ...(active ? [Act.Lost] : []),
    ...(cardsTakenOut(detail).length > 0 ? [Act.Card] : []),
    Act.Surveys,
    Act.Delete,
  ];
}

/**
 * Builds a change that leaves every field as it is, except the ones given.
 *
 * @param fields - The fields that change.
 * @returns The change that `update_deployment` takes.
 */
export function changeOf(fields: Partial<DeploymentChange>): DeploymentChange {
  return {
    acknowledged_warnings: [],
    camera: null,
    camera_settings: null,
    detection_geometry: null,
    end: null,
    retrieval_result: null,
    set_up_by: null,
    start: null,
    station: null,
    surveys: null,
    utc_offset: null,
    ...fields,
  };
}

/**
 * Writes a moment as a date and time field holds it, on the clock of the deployment's place.
 *
 * @param moment - The moment, with any offset.
 * @param offsetMinutes - The place's offset from UTC.
 * @returns The text `YYYY-MM-DDTHH:mm`.
 */
export function localInput(moment: string, offsetMinutes: number): string {
  return new Date(Date.parse(moment) + offsetMinutes * 60_000).toISOString().slice(0, 16);
}

/**
 * Reads a date and time field as a moment at the place's offset, or nothing when it is empty.
 *
 * @param local - The field's text.
 * @param offsetMinutes - The place's offset from UTC.
 * @returns The moment with its offset, or `null`.
 */
export function momentOf(local: string, offsetMinutes: number): string | null {
  return local === '' ? null : momentAtOffset(local, offsetMinutes);
}

/**
 * Reads the result of the retrieval that ended a deployment, which a correction may change.
 *
 * @param cause - How the deployment ended, or `null` while it is open.
 * @returns The result, or nothing when no retrieval ended it (D-621).
 */
export function retrievalResultOf(
  cause: DeploymentDetail['end_cause'],
): Schemas['RetrievalResult'] | undefined {
  if (cause === 'retrieved and working') {
    return 'RetrievedWorking';
  }
  return cause === 'retrieved and failed' ? 'RetrievedFailed' : undefined;
}

// The measures of the detection geometry, by field. The angle of view and the marked area are
// optional, because only an organisation that calibrates its cameras records them (V7.1).
const GEOMETRY_MEASURES = {
  distance: 'distance',
  height: 'height',
  tilt: 'tilt',
  heading: 'heading',
  angle: 'angle_of_view_degrees',
  area: 'marked_area_square_metres',
} as const;

/** The name of one field of the detection geometry. */
export type GeometryField = keyof typeof GEOMETRY_MEASURES;

/** The fields of the detection geometry, in the order the dialog draws them. */
export const GEOMETRY_FIELDS = Object.keys(GEOMETRY_MEASURES) as readonly GeometryField[];

/** The text of each field of the detection geometry. */
export type GeometryValues = Readonly<Record<GeometryField, string>>;

/**
 * Writes a detection geometry as its fields hold it, empty when it was not measured.
 *
 * @param geometry - The deployment's geometry, or `null`.
 * @returns The text of each field.
 */
export function geometryValues(geometry: DeploymentDetail['detection_geometry']): GeometryValues {
  const written = (field: GeometryField): string => {
    const value = geometry?.[GEOMETRY_MEASURES[field]] ?? null;
    return value === null ? '' : String(value).replace('.', ',');
  };
  return {
    distance: written('distance'),
    height: written('height'),
    tilt: written('tilt'),
    heading: written('heading'),
    angle: written('angle'),
    area: written('area'),
  };
}

/**
 * Reads the fields of a detection geometry.
 *
 * @param values - The text of each field.
 * @returns The geometry, or nothing when a measure is missing or is no number.
 */
export function geometryOf(values: GeometryValues): Schemas['DetectionGeometry'] | undefined {
  const [distance, height, tilt, heading] = [
    values.distance,
    values.height,
    values.tilt,
    values.heading,
  ].map(parseNumber);
  const optional = (text: string): number | null | undefined =>
    text.trim() === '' ? null : parseNumber(text);
  const angle = optional(values.angle);
  const area = optional(values.area);
  return distance === undefined ||
    height === undefined ||
    tilt === undefined ||
    heading === undefined ||
    angle === undefined ||
    area === undefined
    ? undefined
    : {
        distance,
        height,
        tilt,
        heading,
        angle_of_view_degrees: angle,
        marked_area_square_metres: area,
      };
}

/**
 * Counts the nights of a period, as the core does: «6 to 13 July» covers 7 nights (D-609).
 *
 * @param period - The first and the last day.
 * @returns The nights.
 */
export function nightsOf(period: Period): number {
  return Math.round((Date.parse(period.end) - Date.parse(period.start)) / 86_400_000);
}

/**
 * Says whether the deployment took over another camera's station that same day (UC-13 V17).
 *
 * @param detail - The deployment to delete.
 * @param replaced - The station's previous deployment.
 * @returns Whether another camera's deployment ended there on the day this one was placed.
 */
export function replacedSameDay(detail: DeploymentDetail, replaced: DeploymentSummary): boolean {
  const offset = parseOffsetMinutes(detail.utc_offset);
  const day = (moment: string): string => localInput(moment, offset).slice(0, 10);
  return (
    replaced.camera !== detail.camera &&
    replaced.station === detail.station &&
    replaced.end !== null &&
    day(replaced.end) === day(detail.start)
  );
}

/** One change that undoing a restore makes, as the core keys it, such as `end_returns:…`. */
export interface UndoChange {
  readonly key: string;
  readonly value: string;
}

/**
 * Splits a change of an undo into its key and its value (D-674, D-711).
 *
 * @param change - The core's text, a key alone or a key and a value joined by a colon.
 * @returns The key and the value, empty for a key without one.
 */
export function undoChange(change: string): UndoChange {
  const at = change.indexOf(':');
  return at === -1
    ? { key: change, value: '' }
    : { key: change.slice(0, at), value: change.slice(at + 1) };
}

/**
 * Words the media times that refused a date (UC-13 E6.1).
 *
 * @param bounds - The first and the last confirmed media times of the deployment.
 * @param offsetMinutes - The place's offset from UTC.
 * @param words - The sentences, one per bound.
 * @returns The sentences of the bounds that the deployment has.
 */
export function mediaBoundsText(
  bounds: Schemas['MediaTimeBounds'],
  offsetMinutes: number,
  words: {
    readonly first: (moment: string) => string;
    readonly last: (moment: string, card: string | null) => string;
  },
): string {
  const at = (moment: string): string => formatMomentAt(moment, offsetMinutes);
  return [
    bounds.first_medium_time === null ? undefined : words.first(at(bounds.first_medium_time)),
    bounds.last_confirmed_medium_time === null
      ? undefined
      : words.last(at(bounds.last_confirmed_medium_time), bounds.card),
  ]
    .filter((sentence) => sentence !== undefined)
    .join(' ');
}

/** Why a period without work cannot be recorded, or nothing when it fits (UC-13 E12). */
export function periodProblem(check: PeriodCheck): 'outside' | 'overlap' | undefined {
  if (check.outside_deployment) {
    return 'outside';
  }
  return check.overlapping_deployment === null ? undefined : 'overlap';
}

/** The fields that a restore with conflicts asks for, and whether any conflict has no fix. */
export interface RestorePlan {
  readonly unresolved: boolean;
  readonly end: string | undefined;
  readonly code: string | undefined;
}

/**
 * Gathers the proposed fixes of every conflict into the fields of the restore.
 *
 * Two conflicts may each propose an end, and the earlier end lies before both, so it wins.
 *
 * @param conflicts - What stops the deployment from coming back.
 * @returns The proposed end and code, and whether a conflict has no fix at all.
 */
export function restorePlan(conflicts: readonly RestoreConflict[]): RestorePlan {
  const fixes = conflicts.map((conflict) => conflict.proposed_fix);
  const ends = fixes
    .map((fix) => fix?.ended_at ?? undefined)
    .filter((end) => end !== undefined)
    .sort((left, right) => Date.parse(left) - Date.parse(right));
  return {
    unresolved: fixes.includes(null),
    end: ends[0],
    code:
      fixes.find((fix) => typeof fix?.new_readable_code === 'string')?.new_readable_code ??
      undefined,
  };
}

// The namespace of `shared_kernel.records.card_named`. The window repeats this one rule because
// `add_visit_by_hand` takes a card's identifier, and no operation derives it from the label that
// the coordinator types. A test pins the value that the core derives.
const CARD_NAMESPACE = '5d0c3f0e-6a41-4b1f-9b7e-2c58e0a7d6a1';

/**
 * Names the card that carries a label, as the import of a card folder with that name does.
 *
 * @param label - The card's label, such as `ST04_R4`.
 * @returns The card's identifier, a UUID of version 5.
 */
export async function cardIdOf(label: string): Promise<string> {
  const namespace = Uint8Array.from(CARD_NAMESPACE.replaceAll('-', '').match(/../g) ?? [], (pair) =>
    Number.parseInt(pair, 16),
  );
  const name = new TextEncoder().encode(label);
  const data = new Uint8Array(namespace.length + name.length);
  data.set(namespace);
  data.set(name, namespace.length);
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-1', data)).slice(0, 16);
  // RFC 4122: the version sits in the seventh byte and the variant in the ninth.
  hash[6] = ((hash[6] ?? 0) & 0x0f) | 0x50;
  hash[8] = ((hash[8] ?? 0) & 0x3f) | 0x80;
  const hex = [...hash].map((byte) => byte.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
