/**
 * Another batch of hers whose photos and videos are on her computer, which the canvas offers when
 * nothing is left in this one but sequences that wait for their media (UC-02 E3 step 2).
 */

import { useEffect, useEffectEvent, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { components } from '../../../shared/api/schema.ts';

/** Another assignment of hers, which names its batch by a code. */
export type OtherBatch = components['schemas']['AssignmentSummary'] & { readonly code: string };

/**
 * Finds the first other annotation assignment of hers with sequences left and no media to wait
 * for.
 *
 * @param annotator - The person who annotates.
 * @param assignment - The assignment on the canvas.
 * @param wanted - Whether the canvas has nothing to show but sequences that wait.
 * @returns The other assignment, or undefined while there is none to offer.
 */
export function useOtherBatch(
  annotator: string,
  assignment: string,
  wanted: boolean,
): OtherBatch | undefined {
  const api = useLocalApi();
  const [found, setFound] = useState<OtherBatch>();
  const find = useEffectEvent(async (): Promise<OtherBatch | undefined> => {
    const held = await api.call('/annotation/list_open_assignments', {
      member: annotator,
      holder: annotator,
    });
    for (const one of held.outcome === CallOutcome.Done ? held.answer : []) {
      const { code } = one;
      if (
        one.assignment === assignment ||
        one.kind !== 'annotation' ||
        code === null ||
        (one.sequences_left ?? 0) === 0
      ) {
        continue;
      }
      const wait = await api.call('/media/get_media_wait', {
        annotator,
        assignment: one.assignment,
      });
      if (wait.outcome === CallOutcome.Done && wait.answer.sequences_waiting === 0) {
        return { ...one, code };
      }
    }
    return undefined;
  });
  useEffect(() => {
    let current = true;
    if (wanted) {
      void find().then((other) => {
        if (current) {
          setFound(other);
        }
      });
    }
    return () => {
      current = false;
    };
  }, [wanted]);
  return wanted ? found : undefined;
}
