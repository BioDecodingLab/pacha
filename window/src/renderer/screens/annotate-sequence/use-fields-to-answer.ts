/**
 * How the answer panel reads the fields of her batch: once when the canvas opens on an
 * assignment, and again when get_next_sequence names a field or a value that the last answer
 * of list_fields_to_answer lacked (UC-02 step 3).
 */

import { useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../surveys/loading.ts';
import { type FieldStatus, type FieldToAnswer, lacksFieldsOrValues } from './answer-draft.ts';
import { failure } from './failure.ts';

/** What the panel knows of the batch's fields. */
export type FieldsRead = Loaded<readonly FieldToAnswer[]>;

/** The fields of the batch, and the way to read them again after a failure. */
export interface FieldsToAnswer {
  /** The state of the latest read that ended. */
  readonly read: FieldsRead;
  /** Reads the list again, as the button «Volver a intentarlo» does. */
  readonly retry: () => void;
}

/**
 * Reads the fields that she answers in the assignment, and reads them again when the sequence
 * on the canvas names a field or a value that the list lacked.
 *
 * A sequence that still lacks something after the second read does not start a third, since
 * the core would answer the same, and the loop would never end.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param sequence - The identifier of the sequence on the canvas, or undefined while none shows.
 * @param statuses - The fields of that sequence with her progress and the values each one offers.
 * @returns The state of the read and the way to retry it.
 */
export function useFieldsToAnswer(
  annotator: string,
  assignment: string,
  sequence: string | undefined,
  statuses: readonly FieldStatus[],
): FieldsToAnswer {
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  const [rereadFor, setRereadFor] = useState<string | undefined>(undefined);
  const read = useLoaded<readonly FieldToAnswer[]>(
    async () => {
      const result = await api.call('/annotation/list_fields_to_answer', { annotator, assignment });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failure(result) };
    },
    `${annotator}/${assignment}/${String(attempt)}/${rereadFor ?? ''}`,
  );
  // React lets a component set its own state while it renders, so the second read starts at
  // once and the next render already holds the key that runs it.
  if (
    sequence !== undefined &&
    read.kind === 'ready' &&
    rereadFor !== sequence &&
    lacksFieldsOrValues(statuses, read.value)
  ) {
    setRereadFor(sequence);
  }
  return {
    read,
    retry: () => {
      setAttempt((count) => count + 1);
    },
  };
}
