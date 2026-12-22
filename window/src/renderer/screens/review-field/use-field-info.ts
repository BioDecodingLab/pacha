/**
 * How the review screen reads the field that she answers: its name and the values that name her
 * answers and the earlier ones (UC-16 step 2).
 *
 * The queries of the review give identifiers only, so the screen reads the observation field
 * once for each field it shows, and a retry reads it again.
 */

import { useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../surveys/loading.ts';
import { failure } from './review-failure.ts';
import { FAILURE_TEXTS } from './review-texts.ts';
import { type FieldInfo, fieldInfoOf, type Names, namesOf } from './review-view.ts';

/** What the screen knows of the field once the core answered. */
export interface FieldFacts {
  /** The field's name and the values that she may choose. */
  readonly info: FieldInfo;
  /** The names of every value of the field, retired ones included. */
  readonly names: Names;
}

/** The state of the read and the way to ask again. */
export interface FieldRead {
  /** The state of the latest read. */
  readonly read: Loaded<FieldFacts>;
  /** Reads the field again. */
  readonly retry: () => void;
}

/**
 * Reads one observation field.
 *
 * @param member - The person who reviews.
 * @param field - The observation field's identifier.
 * @returns The state of the read and a retry.
 */
export function useFieldInfo(member: string, field: string): FieldRead {
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  const read = useLoaded<FieldFacts>(
    async () => {
      const result = await api.call('/annotation/get_observation_field', { member, field });
      if (result.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: `${FAILURE_TEXTS.fieldReadFailed} ${failure(result)}` };
      }
      return {
        kind: 'ready',
        value: { info: fieldInfoOf(result.answer), names: namesOf(result.answer) },
      };
    },
    `${member}/${field}/${String(attempt)}`,
  );
  return {
    read,
    retry: () => {
      setAttempt((count) => count + 1);
    },
  };
}
