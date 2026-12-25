/**
 * How the answer panel reads the fields of her batch: once when the canvas opens on an
 * assignment, and again when get_next_sequence names a field or a value that the last answer
 * of list_fields_to_answer lacked (UC-02 step 3).
 */

import { useEffect, useEffectEvent, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../surveys/loading.ts';
import {
  fieldName,
  type FieldStatus,
  type FieldToAnswer,
  lacksFieldsOrValues,
} from './answer-draft.ts';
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
 * @param version - Raised at each change of the notices list, which reads the fields again.
 * @param onRemoved - Receives the names of the fields that a new read no longer holds.
 * @returns The state of the read and the way to retry it.
 */
export function useFieldsToAnswer(
  annotator: string,
  assignment: string,
  sequence: string | undefined,
  statuses: readonly FieldStatus[],
  version = 0,
  onRemoved?: (names: readonly string[]) => void,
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
    `${annotator}/${assignment}/${String(attempt)}/${String(version)}/${rereadFor ?? ''}`,
  );
  // A field that a coordinator restricted leaves the list of the next read (UC-02 E15).
  const held = useRef<readonly FieldToAnswer[]>([]);
  const tell = useEffectEvent((names: readonly string[]) => onRemoved?.(names));
  useEffect(() => {
    if (read.kind !== 'ready') {
      return;
    }
    const gone = held.current.filter(
      (field) => !read.value.some((one) => one.field === field.field),
    );
    held.current = read.value;
    if (gone.length > 0) {
      tell(gone.map(fieldName));
    }
  }, [read]);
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
