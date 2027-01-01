/**
 * The two reads that the kinds of answer add to the review screen: whether her answer is locked
 * (UC-16 V12.1) and the people and vehicles of the sequence (V8.2).
 */

import { useState } from 'react';

import type { components as ApiComponents } from '../../../shared/api/schema.ts';
import { type Loaded, useAnswerTo } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { failure } from './review-failure.ts';

type Schemas = ApiComponents['schemas'];

/** What get_answer_lock gives. */
export type AnswerLockView = Schemas['AnswerLock'];

/** What get_people_and_vehicles gives. */
export type PeopleAndVehicles = Schemas['PeopleAndVehicles'];

/** A read of one field, with the way to ask it again after a failure. */
export interface FieldRead<T> {
  readonly read: Loaded<T>;
  readonly retry: () => void;
}

/**
 * Reads whether her answer on the field is locked, once her answer shows.
 *
 * @param member - The person who reviews.
 * @param field - The field of the sequence.
 * @param revealed - Set once her answer is saved, before which there is nothing to lock.
 * @returns The lock, loading until her answer shows.
 */
export function useAnswerLock(
  member: string,
  field: string,
  revealed: boolean,
): FieldRead<AnswerLockView> {
  const api = useLocalApi();
  const [tries, setTries] = useState(0);
  const read = useAnswerTo<AnswerLockView>(
    `${member}/${field}/${String(revealed)}/${String(tries)}`,
    async () => {
      if (!revealed) {
        return { kind: 'loading' };
      }
      const result = await api.call('/annotation/get_answer_lock', {
        member,
        field_of_a_sequence: field,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failure(result) };
    },
  );
  return {
    read,
    retry: () => {
      setTries((before) => before + 1);
    },
  };
}

/**
 * Reads the people and vehicles that the tracks of the field's sequence show, once her answers
 * are saved. The count takes in the answers of others that name a person on a track, so a read
 * before hers would show her a hidden answer (UC-16 step 2, D-735, D-966).
 *
 * @param member - The person who reviews.
 * @param field - The field of the sequence.
 * @param due - Set once she answered this field and no doubt of the sequence waits for her.
 * @returns The counts, loading until the read is due.
 */
export function usePeopleAndVehicles(
  member: string,
  field: string,
  due: boolean,
): FieldRead<PeopleAndVehicles> {
  const api = useLocalApi();
  const [tries, setTries] = useState(0);
  const read = useAnswerTo<PeopleAndVehicles>(
    `${member}/${field}/${String(due)}/${String(tries)}`,
    async () => {
      if (!due) {
        return { kind: 'loading' };
      }
      const result = await api.call('/annotation/get_people_and_vehicles', {
        member,
        field_of_a_sequence: field,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failure(result) };
    },
  );
  return {
    read,
    retry: () => {
      setTries((before) => before + 1);
    },
  };
}
