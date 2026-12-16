/**
 * The counts that she raised above the tracks of a species, for a group too large to box one by
 * one (UC-02 step 3, E5).
 *
 * PACHA counts the tracks of each species, and she never types that count. She may raise it for a
 * group that she cannot mark animal by animal, never below the tracks. A raised count belongs to
 * a species value, so it stays while she changes the species of other animals, and it leaves once
 * the tracks of its species reach it. Each rule returns a new value and reads no screen.
 */

import {
  type AnswerDraft,
  type FieldToAnswer,
  isAnimal,
  isCountField,
  speciesFieldOf,
  speciesGroups,
  type SpeciesGroup,
  type TrackView,
} from './answer-draft.ts';

/** The counts she raised, by the identifier of the species value. */
export type RaisedCounts = Readonly<Record<string, number>>;

/** The raised counts of a sequence on which she raised none. */
export const NO_RAISED: RaisedCounts = {};

/** One raised count, as record_sequence_answers takes it. */
export interface RaisedCount {
  /** The identifier of the species value. */
  readonly species: string;
  /** The count that she gave, above the tracks of the species. */
  readonly count: number;
}

/**
 * Sets the count of one species, or takes the raise away when the count does not pass the tracks.
 *
 * @param raised - The counts she raised.
 * @param species - The species value.
 * @param tracks - How many animals she answered with that species.
 * @param count - The count she gives; a fraction is cut to its whole part.
 * @returns The new counts, with no entry for a species whose count does not pass its tracks.
 */
export function raiseCount(
  raised: RaisedCounts,
  species: string,
  tracks: number,
  count: number,
): RaisedCounts {
  const others = Object.fromEntries(Object.entries(raised).filter(([key]) => key !== species));
  const whole = Math.trunc(count);
  return Number.isFinite(whole) && whole > tracks ? { ...others, [species]: whole } : others;
}

/**
 * Gives the count of a species: the one she raised while it passes the tracks, else the tracks.
 *
 * @param raised - The counts she raised.
 * @param species - The species value.
 * @param tracks - How many animals she answered with that species.
 * @returns The count that the answer holds for each animal of the species.
 */
export function countOfSpecies(raised: RaisedCounts, species: string, tracks: number): number {
  const count = raised[species];
  return count !== undefined && count > tracks ? count : tracks;
}

/**
 * Keeps the raised counts that still pass the tracks of their species, so a count that the tracks
 * caught up with, or whose species no animal holds, never comes back.
 *
 * @param raised - The counts she raised.
 * @param groups - The animals grouped by their species answer.
 * @returns The raised counts that still hold.
 */
export function keepRaised(raised: RaisedCounts, groups: readonly SpeciesGroup[]): RaisedCounts {
  const kept: Record<string, number> = {};
  for (const [species, count] of Object.entries(raised)) {
    const group = groups.find((candidate) => candidate.species === species);
    if (group !== undefined && count > group.tracks.length) {
      kept[species] = count;
    }
  }
  return kept;
}

/**
 * Lists the raised counts that the answer carries, ordered by species as the core orders them.
 *
 * @param raised - The counts she raised.
 * @param groups - The animals grouped by their species answer.
 * @returns One entry for each species whose count passes its tracks.
 */
export function raisedCountsOf(
  raised: RaisedCounts,
  groups: readonly SpeciesGroup[],
): readonly RaisedCount[] {
  return Object.entries(keepRaised(raised, groups))
    .map(([species, count]) => ({ species, count }))
    .toSorted((first, second) => (first.species < second.species ? -1 : 1));
}

/**
 * Reads the counts that she raised in an answer that she saved earlier, so a sequence that she
 * opens again shows her count and a second save keeps it.
 *
 * A species keeps the highest count that its animals hold, as the core reads it back, and a count
 * that does not pass the tracks of its species is no raise.
 *
 * @param draft - Her saved answers, as the draft holds them.
 * @param tracks - The tracks of the sequence.
 * @param fields - The fields that she answers.
 * @returns The counts above the tracks of their species.
 */
export function raisedOfSavedAnswers(
  draft: AnswerDraft,
  tracks: readonly TrackView[],
  fields: readonly FieldToAnswer[],
): RaisedCounts {
  const species = speciesFieldOf(fields);
  const count = fields.find((field) => isCountField(field, fields));
  if (species === undefined || count === undefined) {
    return NO_RAISED;
  }
  let raised: RaisedCounts = NO_RAISED;
  for (const group of speciesGroups(draft, tracks.filter(isAnimal), species)) {
    const given = group.tracks.map((track) => draft[track.track]?.[count.field]);
    const highest = Math.max(
      0,
      ...given.map((entry) => (entry?.kind === 'number' ? entry.value : 0)),
    );
    if (group.species !== undefined) {
      raised = raiseCount(raised, group.species, group.tracks.length, highest);
    }
  }
  return raised;
}
