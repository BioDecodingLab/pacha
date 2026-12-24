/**
 * The pure rules of the search: what it offers each role, where a match opens and how the keys
 * move through the groups (UC-51 V3; frame 136:13303).
 *
 * The core decides what a person may find, so the window filters no match by role (D-866).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { GlyphName } from '../../components/icons.tsx';
import { type ScreenId, screenId } from '../../shell/navigation.ts';
import { HOME, MATCH_LABEL, SEARCH } from './texts.ts';

type Role = components['schemas']['Role'];
type MatchKind = components['schemas']['MatchKind'];

/** One match by name, as the core sends it. */
export type SearchMatch = components['schemas']['SearchMatch'];

/** One row of the search. */
export interface SearchOption {
  /** Unique among the rows, so the input can name the active one. */
  readonly key: string;
  readonly label: string;
  /** The line under the label. */
  readonly detail: string;
  readonly icon: GlyphName;
  /** The screen that the row opens, or null while the window has none for it. */
  readonly target: ScreenId | null;
}

/** A labelled group of rows. */
export interface SearchGroup {
  readonly label: string;
  readonly options: readonly SearchOption[];
}

const ICON_OF: Readonly<Record<MatchKind, GlyphName>> = {
  Sequence: 'image',
  Batch: 'stack',
  Camera: 'camera',
  Deployment: 'map-pin',
  Survey: 'map-pin',
  Person: 'user',
};

/**
 * Gives the screen where a match opens (UC-51 V3).
 *
 * A coordinator consults a sequence in Consult sequences (UC-52, D-506), which has no screen
 * yet. A person opens in Manage people (UC-36), and only a coordinator finds one (D-866).
 *
 * @param kind - The kind of the match.
 * @param roles - The roles of the person who searches.
 * @returns The screen, or null while none shows the kind to the person.
 */
export function targetOfMatch(kind: MatchKind, roles: readonly Role[]): ScreenId | null {
  const coordinator = roles.includes('coordinator');
  const workplace = roles.includes('annotator') ? screenId('anotar') : screenId('revisar');
  switch (kind) {
    case 'Sequence':
      return coordinator ? null : workplace;
    case 'Batch':
      return coordinator ? screenId('lotes') : workplace;
    case 'Camera':
      return screenId('camaras');
    case 'Deployment':
      return screenId('campanas');
    case 'Survey':
      return coordinator ? screenId('campanas') : null;
    case 'Person':
      return screenId('personas');
  }
}

function actionsOf(roles: readonly Role[]): readonly SearchOption[] {
  const actions: SearchOption[] = [];
  if (roles.includes('coordinator')) {
    actions.push(
      {
        key: 'split',
        label: HOME.splitBatches,
        detail: SEARCH.coordinate,
        icon: 'plus',
        target: screenId('lotes'),
      },
      {
        key: 'import',
        label: HOME.importCard,
        detail: SEARCH.cards,
        icon: 'upload',
        target: screenId('tarjetas'),
      },
    );
  }
  if (roles.includes('annotator')) {
    actions.push({
      key: 'take',
      label: HOME.takeBatch,
      detail: SEARCH.annotate,
      icon: 'stack',
      target: screenId('anotar'),
    });
  }
  return actions;
}

/** The index of the active row while no row is active, so Intro opens nothing. */
export const NO_ROW = -1;

/**
 * Gives the row that is active before the person moves (UC-51 V3).
 *
 * Intro after a name must open what the person typed, so a name makes its first match active and
 * makes no row active while nothing matches. The first action would otherwise open.
 *
 * @param roles - The roles of the person who searches.
 * @param query - The typed part of a name.
 * @param found - How many matches the search shows.
 * @returns The index of the row among all rows, or NO_ROW.
 */
export function startingRow(roles: readonly Role[], query: string, found: number): number {
  if (query === '') {
    return 0;
  }
  return found === 0 ? NO_ROW : actionsOf(roles).length;
}

/**
 * Makes the groups of the search: what the person may do, what matches and where they may go.
 *
 * @param roles - The roles of the person who searches.
 * @param query - The typed part of a name.
 * @param matches - The matches of the query, empty without one.
 * @returns The groups that hold a row.
 */
export function groupsOf(
  roles: readonly Role[],
  query: string,
  matches: readonly SearchMatch[],
): readonly SearchGroup[] {
  const found = matches.map((match) => {
    const target = targetOfMatch(match.kind, roles);
    return {
      key: `${match.kind}:${match.item}`,
      label: match.name,
      detail:
        target === null
          ? `${MATCH_LABEL[match.kind]} · ${SEARCH.noScreen}`
          : MATCH_LABEL[match.kind],
      icon: ICON_OF[match.kind],
      target,
    };
  });
  const places: readonly SearchOption[] = roles.includes('coordinator')
    ? [
        {
          key: 'settings',
          label: SEARCH.settings,
          detail: SEARCH.organisation,
          icon: 'gear',
          target: screenId('regla'),
        },
      ]
    : [];
  return [
    { label: SEARCH.actions, options: actionsOf(roles) },
    { label: SEARCH.results(query), options: found },
    { label: SEARCH.goTo, options: places },
  ].filter((group) => group.options.length > 0);
}

/**
 * Moves the active row with the arrows, around the ends of the list.
 *
 * @param active - The index of the active row among all rows, or NO_ROW.
 * @param step - 1 for the next row, -1 for the one before.
 * @param count - How many rows the list holds.
 * @returns The new index, 0 in an empty list.
 */
export function stepped(active: number, step: 1 | -1, count: number): number {
  if (count === 0) {
    return 0;
  }
  // From no row, the down arrow enters the list at its top and the up arrow at its bottom.
  const from = active === NO_ROW && step === -1 ? 0 : active;
  return (from + step + count) % count;
}

/**
 * Moves the active row to the first row of the next group, as Tab does (frame 136:13303).
 *
 * @param groups - The groups on view.
 * @param active - The index of the active row among all rows, or NO_ROW.
 * @param step - 1 for the next group, -1 for the one before.
 * @returns The index of the first row of that group, 0 in an empty list.
 */
export function groupStepped(groups: readonly SearchGroup[], active: number, step: 1 | -1): number {
  const starts: number[] = [];
  let count = 0;
  for (const group of groups) {
    starts.push(count);
    count += group.options.length;
  }
  if (starts.length === 0) {
    return 0;
  }
  const current = starts.findLastIndex((start) => start <= active);
  // From no row, Shift Tab enters at the last group, as the up arrow enters at the last row.
  const from = active === NO_ROW && step === -1 ? 0 : current;
  return starts.at((from + step) % starts.length) ?? 0;
}
