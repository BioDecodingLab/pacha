/**
 * The classes, orders and families from which an expert or a specialist takes a specialty, as the
 * invitation, a person's page and «Tu registro» read them (UC-36, D-768).
 */

import { useState } from 'react';

import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { read } from './calls.ts';
import type { components } from '../../../shared/api/schema.ts';

/** One group of the organisation's species list. */
export type TaxonomicGroup = components['schemas']['TaxonomicGroupListItem'];

/** The read of the groups, and the way to run it again after a failure. */
export interface TaxonomicGroups {
  readonly groups: Loaded<readonly TaxonomicGroup[]>;
  readonly readAgain: () => void;
}

/**
 * Reads the groups for the person who asks.
 *
 * @param member - The coordinator, expert or specialist who asks; the core refuses anyone else.
 * @returns The groups in the core's order, classes first, or why there are none.
 */
export function useTaxonomicGroups(member: string): TaxonomicGroups {
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  const groups = useLoaded(
    () => read(api, '/annotation/list_taxonomic_groups', { member }),
    `groups ${member} ${String(attempt)}`,
  );
  return {
    groups,
    readAgain: () => {
      setAttempt((before) => before + 1);
    },
  };
}
