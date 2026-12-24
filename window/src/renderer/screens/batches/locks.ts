/**
 * The words of another coordinator's lock, and what she may still ask beside it (UC-06 main.1
 * and E3).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { SurveyPlaces } from './calls.ts';
import type { PartitionScope } from './partition-view.ts';
import { LEVELS, listWords, PHRASE } from './texts.ts';

type Schemas = components['schemas'];

/**
 * Words a time of day, such as «10:00».
 *
 * @param at - A moment, as a timestamp or in milliseconds.
 * @returns Its hour and minute on this computer's clock.
 */
export function hourOf(at: string | number): string {
  return new Intl.DateTimeFormat('es', { hour: '2-digit', minute: '2-digit' }).format(new Date(at));
}

function named(
  words: { readonly one: string; readonly many: string },
  codes: readonly string[],
): readonly string[] {
  if (codes.length === 0) {
    return [];
  }
  return [`${codes.length === 1 ? words.one : words.many} ${listWords(codes)}`];
}

/**
 * Names the levels of one or more scopes, such as «la estación RIV04».
 *
 * @param levels - The scopes, such as the levels that two requests share.
 * @param places - The survey's stations and deployments, which give their codes.
 * @returns The names, «la campaña» for a whole survey.
 */
export function levelWords(levels: readonly PartitionScope[], places: SurveyPlaces): string {
  if (levels.some((level) => level.level === 'PrioritisedSet')) {
    return PHRASE.prioritisedShort;
  }
  const codes = new Map([
    ...places.stations.map((station) => [station.station, station.code] as const),
    ...places.deployments.map((item) => [item.deployment, item.code] as const),
  ]);
  const code = (id: string): string => codes.get(id) ?? id.slice(0, 8);
  const stations = [...new Set(levels.flatMap((level) => level.stations))].map(code);
  const deployments = [...new Set(levels.flatMap((level) => level.deployments))].map(code);
  const parts = [...named(LEVELS.station, stations), ...named(LEVELS.deployment, deployments)];
  return parts.length === 0 ? LEVELS.survey : listWords(parts);
}

/**
 * Says in one line that another coordinator's lock keeps a level away from her.
 *
 * @param lock - The other's lock.
 * @param places - The survey's stations and deployments.
 * @param people - The names of the people.
 * @returns Who holds what, since when and what that coordinator asked for.
 */
export function lockedSentence(
  lock: Schemas['LockConflict'],
  places: SurveyPlaces,
  people: ReadonlyMap<string, string>,
): string {
  return PHRASE.locked(
    people.get(lock.holder) ?? PHRASE.someone,
    levelWords(lock.shared_levels, places),
    levelWords([lock.asked_for], places),
    hourOf(lock.since),
  );
}

/**
 * Finds the lock that covers a station or a deployment, so that the menus mark it.
 *
 * @param locks - The locks of the other coordinators.
 * @param places - The survey's deployments, which tie each one to its station.
 * @param level - The station or the deployment.
 * @returns The first lock that shares sequences with the level, or undefined.
 */
export function lockOver(
  locks: readonly Schemas['LockConflict'][],
  places: SurveyPlaces,
  level: { readonly station: string; readonly deployment?: string },
): Schemas['LockConflict'] | undefined {
  const within = places.deployments
    .filter((item) => item.station === level.station)
    .map((item) => item.deployment);
  const own = level.deployment === undefined ? within : [level.deployment];
  return locks.find((lock) =>
    lock.shared_levels.some(
      (shared) =>
        shared.level === 'Survey' ||
        shared.stations.includes(level.station) ||
        own.some((deployment) => shared.deployments.includes(deployment)),
    ),
  );
}

/**
 * Lists the deployments of her scope that no lock covers, which she may ask instead
 * (UC-06 E3.2).
 *
 * @param scope - The level she asked for.
 * @param locks - The locks of the other coordinators.
 * @param places - The survey's deployments.
 * @returns The free deployments, or undefined when none or all of them are free, and for a
 *   prioritised set, which has no narrower level.
 */
export function freeDeployments(
  scope: PartitionScope,
  locks: readonly Schemas['LockConflict'][],
  places: SurveyPlaces,
): SurveyPlaces['deployments'] | undefined {
  const hers = places.deployments.filter(
    (item) =>
      scope.level === 'Survey' ||
      scope.stations.includes(item.station) ||
      scope.deployments.includes(item.deployment),
  );
  const free = hers.filter((item) => lockOver(locks, places, item) === undefined);
  return free.length === 0 || free.length === hers.length ? undefined : free;
}
