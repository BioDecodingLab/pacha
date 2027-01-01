/** The reading and the role rule that the two pages of UC-43 share. */

import { useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { LocalApi } from '../../api/local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { type Field, readFields } from './calls.ts';

/** What either page needs of the organisation's fields. */
export interface FieldsState {
  readonly api: LocalApi;
  /** The expert or coordinator who uses the page, or undefined for anyone else. */
  readonly member: PersonId | undefined;
  readonly coordinator: boolean;
  readonly fields: Loaded<readonly Field[]>;
  /** Reads the fields again after an act. */
  readonly reload: () => void;
}

/**
 * Reads the fields for the person who uses PACHA.
 *
 * @param person - The signed-in person, or none before she enters.
 * @returns The fields, and who may change them: an expert or a coordinator (UC-43 pre).
 */
export function useFields(person: SignedInPerson | undefined): FieldsState {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const coordinator = person?.roles.includes('coordinator') === true;
  const member =
    coordinator || person?.roles.includes('expert') === true ? person.person : undefined;
  const fields = useLoaded<readonly Field[]>(
    async () => (member === undefined ? { kind: 'loading' } : readFields(api, member)),
    `${member ?? ''}/${String(revision)}`,
  );
  return {
    api,
    member,
    coordinator,
    fields,
    reload: () => {
      setRevision((next) => next + 1);
    },
  };
}
