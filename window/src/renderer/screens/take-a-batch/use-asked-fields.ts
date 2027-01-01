/**
 * How «Lote tomado» reads the fields that its new assignment asks (frame 48:2109, node
 * 521:92287).
 */

import { useEffect, useEffectEvent, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';

type Schemas = components['schemas'];

/**
 * Reads the fields that the person answers on an assignment, once for each assignment.
 *
 * `list_fields_to_answer` gives the fields that her roles may answer
 * ([D-955](../../../../../docs/decisions.md#privacy-and-storage)), so
 * the page never names a field that she cannot see.
 *
 * @param person - The person who holds the assignment.
 * @param assignment - The assignment that the take issued, or undefined when the core could not
 *   read it.
 * @returns The fields with their identifiers and names, or none while the read runs or after it
 *   fails.
 */
export function useAskedFields(
  person: PersonId,
  assignment: Schemas['AssignmentSummary'] | undefined,
): readonly Schemas['FieldToAnswer'][] {
  const api = useLocalApi();
  const [held, setHeld] = useState<{
    readonly assignment: string;
    readonly fields: readonly Schemas['FieldToAnswer'][];
  }>();
  const latest = useRef(0);
  const id = assignment?.assignment;

  async function read(): Promise<void> {
    if (id === undefined) {
      return;
    }
    latest.current += 1;
    const mine = latest.current;
    const result = await api.call('/annotation/list_fields_to_answer', {
      annotator: person,
      assignment: id,
    });
    // A read for an earlier assignment that ends late must not replace a newer one.
    if (mine === latest.current && result.outcome === CallOutcome.Done) {
      setHeld({ assignment: id, fields: result.answer });
    }
  }

  // The read runs when the assignment shows; an effect event gives it the latest client and
  // person without making each new client a new read.
  const first = useEffectEvent(read);
  useEffect(() => {
    void first();
  }, [id]);

  // Until the read for this assignment ends, the fields of an earlier one stay out.
  return held !== undefined && held.assignment === id ? held.fields : [];
}
