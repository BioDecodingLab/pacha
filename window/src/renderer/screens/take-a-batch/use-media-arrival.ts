/**
 * How «Lote tomado» follows the media of the new assignment as they arrive on this computer.
 *
 * Reading, and rereading when the core announces a change, stay apart from the page that draws
 * the figures, so the page only says what it shows (C15 of D-1066).
 */

import { useEffect, useEffectEvent, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { readMediaWait } from './reading.ts';
import { arrivalOf, type MediaArrival } from './take-flow.ts';

type Schemas = components['schemas'];

/** What the last successful read said, and the assignment that it was about. */
interface Held {
  readonly assignment: string;
  readonly wait: Schemas['MediaWait'];
}

/**
 * Follows how much of an assignment's media has arrived.
 *
 * The hook reads `get_media_wait` when the assignment first shows, and again at each change of the
 * background work that the core announces: the copy of the media is a background task, so each of
 * its steps is such a change (D-1059). It sets no timer. A read that ends after a newer one began
 * is dropped, so a slow answer never replaces a newer one, and a failed read leaves no figure,
 * since it says nothing of the media.
 *
 * @param person - The person who holds the assignment.
 * @param assignment - The assignment that the take issued, or undefined when the core could not
 *   read it.
 * @returns How much has arrived, or undefined while the first read runs, when a read fails, or
 *   when the assignment or its media size is unknown.
 */
export function useMediaArrival(
  person: PersonId,
  assignment: Schemas['AssignmentSummary'] | undefined,
): MediaArrival | undefined {
  const api = useLocalApi();
  const [held, setHeld] = useState<Held | undefined>(undefined);
  const latest = useRef(0);
  const id = assignment?.assignment;

  async function read(): Promise<void> {
    if (id === undefined) {
      return;
    }
    latest.current += 1;
    const mine = latest.current;
    const wait = await readMediaWait(api, person, id);
    if (mine === latest.current) {
      setHeld(wait === undefined ? undefined : { assignment: id, wait });
    }
  }

  // The first read starts when the assignment shows; an effect event gives it the latest client
  // and person without making each new client a new read.
  const first = useEffectEvent(read);
  useEffect(() => {
    void first();
  }, [id]);
  useListChanges(ShellList.BackgroundTasks, () => {
    void read();
  });

  const size = assignment?.media_size;
  if (held === undefined || held.assignment !== id || size === null || size === undefined) {
    return undefined;
  }
  return arrivalOf(size, held.wait);
}
