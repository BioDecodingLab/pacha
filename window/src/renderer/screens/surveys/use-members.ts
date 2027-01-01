/**
 * The members of the organisation, whom the editor of a survey's contributors offers.
 *
 * The read stays apart from the field that draws the suggestions, so reading, retrying and
 * drawing change apart (C15 of D-1066).
 */

import { useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { failureText, type Loaded, useLoaded } from './loading.ts';

/** One member of the organisation, as get_people_listing gives her. */
export type PersonListItem = components['schemas']['PersonListItem'];

/** The read of the members and the way to run it again. */
export interface Members {
  readonly listing: Loaded<readonly PersonListItem[]>;
  /** Reads the members again, after a read that failed. */
  readonly retry: () => void;
}

/**
 * Reads the members of the organisation once, and again when she asks after a failure.
 *
 * The listing asks for no role and no status, because a contributor only has to be a member of
 * the organisation (UC-35 main-create, step 1).
 *
 * @param coordinator - The coordinator who changes the contributors.
 * @returns The state of the read and its retry.
 */
export function useMembers(coordinator: PersonId): Members {
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  const listing = useLoaded(
    async (): Promise<Loaded<readonly PersonListItem[]>> => {
      const read = await api.call('/synchronisation/get_people_listing', {
        coordinator,
        role: null,
        status: null,
      });
      return read.outcome === CallOutcome.Done
        ? { kind: 'ready', value: read.answer.people }
        : { kind: 'failed', message: failureText(read) };
    },
    `${coordinator}/${String(attempt)}`,
  );
  return {
    listing,
    retry: () => {
      setAttempt((last) => last + 1);
    },
  };
}
