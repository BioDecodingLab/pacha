/**
 * How the screen learns what the cloud store said about a deletion it asked for (UC-28 V1.2
 * and E10, D-853).
 *
 * The deletion counts only once its record arrives, and no operation tells the window when that
 * happens, so the screen asks again until the core says one of two things. Asking again stays
 * apart from the rules of the screen (C15 of D-1066).
 */

import { useEffect, useEffectEvent } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { ModelRemoval, ModelUse } from './model-acts.ts';
import type { ModelId } from './model-view.ts';

/** How long the screen waits before it asks again; the store answers in a second or two. */
export const REMOVAL_CHECK_MS = 2000;

/** What the watch asks about, and whom it tells. */
export interface RemovalWatch {
  /** The practitioner who deleted the model. */
  readonly member: PersonId;
  /** The identifier of the model. */
  readonly model: ModelId;
  /** Whether a deletion of the model waits for the cloud store. */
  readonly waiting: boolean;
  /** Called once the removal counts, with what left. */
  readonly onRemoved: (removal: ModelRemoval) => void;
  /** Called once the deletion is refused, with what uses the model. */
  readonly onRefused: (uses: readonly ModelUse[]) => void;
}

/**
 * Asks the core about a deletion until it counts or is refused.
 *
 * `get_model_removal` answers once the removal counts and 404 until then. A deletion that the
 * cloud store refuses leaves no removal, and the act that refused it shows as a use of the model
 * in `list_model_uses`. Any other answer is a passing failure, so the screen asks again.
 *
 * @param watch - The model, whether it waits, and the two handlers.
 */
export function useRemovalWatch({
  member,
  model,
  waiting,
  onRemoved,
  onRefused,
}: RemovalWatch): void {
  const api = useLocalApi();
  // Resolves to true once the deletion has its answer, and the screen then asks no more.
  const check = useEffectEvent(async (isCurrent: () => boolean): Promise<boolean> => {
    const input = { ml_practitioner: member, model };
    const removal = await api.call('/models/get_model_removal', input);
    if (!isCurrent()) {
      return true;
    }
    if (removal.outcome === CallOutcome.Done) {
      onRemoved(removal.answer);
      return true;
    }
    if (removal.outcome !== CallOutcome.Refused || removal.refusal.status !== 404) {
      return false;
    }
    const uses = await api.call('/models/list_model_uses', input);
    if (!isCurrent() || uses.outcome !== CallOutcome.Done || uses.answer.length === 0) {
      return false;
    }
    onRefused(uses.answer);
    return true;
  });
  useEffect(() => {
    if (!waiting) {
      return undefined;
    }
    let current = true;
    let timer: number | undefined;
    const ask = async (): Promise<void> => {
      const answered = await check(() => current);
      if (current && !answered) {
        timer = window.setTimeout(() => {
          void ask();
        }, REMOVAL_CHECK_MS);
      }
    };
    void ask();
    return () => {
      current = false;
      window.clearTimeout(timer);
    };
  }, [waiting, member, model]);
}
