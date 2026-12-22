/**
 * The sequences behind the effect's rows on screen: each one's code, fields and batches, read
 * once and again after she shows a field's answers (D-1114).
 */

import { useCallback, useEffect, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import type { Loaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { failureText } from './calls.ts';

/** One sequence as the core shows it to a coordinator. */
export type SequenceView = components['schemas']['SequenceView'];

/** The sequences read, and how to read one again. */
export interface Sequences {
  readonly views: ReadonlyMap<string, Loaded<SequenceView>>;
  readonly reread: (sequence: string) => void;
}

/**
 * Reads the views of the sequences on screen.
 *
 * @param coordinator - The person who reads.
 * @param shown - The identifiers of the sequences on screen.
 * @returns Each view as far as it is read, and a way to read one again.
 */
export function useSequences(coordinator: PersonId, shown: readonly string[]): Sequences {
  const api = useLocalApi();
  const [views, setViews] = useState<ReadonlyMap<string, Loaded<SequenceView>>>(new Map());
  const asked = useRef(new Set<string>());
  const read = useCallback(
    async (sequence: string): Promise<void> => {
      const result = await api.call('/annotation/get_sequence_view', { coordinator, sequence });
      const view: Loaded<SequenceView> =
        result.outcome === CallOutcome.Done
          ? { kind: 'ready', value: result.answer }
          : { kind: 'failed', message: failureText(result) };
      setViews((known) => new Map(known).set(sequence, view));
    },
    [api, coordinator],
  );
  const wanted = shown.join(' ');
  useEffect(() => {
    for (const sequence of wanted.split(' ')) {
      if (sequence !== '' && !asked.current.has(sequence)) {
        asked.current.add(sequence);
        void read(sequence);
      }
    }
  }, [wanted, read]);
  const reread = useCallback(
    (sequence: string): void => {
      void read(sequence);
    },
    [read],
  );
  return { views, reread };
}
