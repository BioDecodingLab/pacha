/**
 * The entries that a waiting sign-up may be: the people whom a coordinator recorded on a network
 * drive before they signed up there (UC-44 E2, UC-36 V11).
 */

import { type Loaded, useAnswerTo } from '../../api/loaded.ts';
import type { LocalApi } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { read } from './calls.ts';
import { awaitsConfirmation, isEntry, type PersonDetail } from './people-view.ts';

/** The answer where the page has nothing to ask. */
const NO_ENTRIES: Loaded<readonly PersonDetail[]> = { kind: 'ready', value: [] };

async function readEntries(
  api: LocalApi,
  coordinator: string,
  signUp: string,
): Promise<Loaded<readonly PersonDetail[]>> {
  const code = await read(api, '/synchronisation/get_join_code', { coordinator });
  if (code.kind !== 'ready') {
    return code;
  }
  // An organisation with a join code keeps its folders on a web storage, whose account already
  // ties each sign-up to her entry. Only a network drive answers with no code (D-812).
  if (code.value !== '') {
    return NO_ENTRIES;
  }
  const all = { coordinator, role: null, status: null };
  const listing = await read(api, '/synchronisation/get_people_listing', all);
  if (listing.kind !== 'ready') {
    return listing;
  }
  // The core notes the version of each person that it gives. A second reading of the sign-up would
  // note a change that the page does not show, and a save would then overwrite it unseen (E8).
  const others = listing.value.people.filter((one) => one.person !== signUp);
  const found = await Promise.all(
    others.map((one) =>
      read(api, '/synchronisation/get_person', { coordinator, person: one.person }),
    ),
  );
  const entries: PersonDetail[] = [];
  for (const one of found) {
    // One unread person fails the whole read, since she may be the entry that the sign-up is.
    if (one.kind !== 'ready') {
      return one;
    }
    if (isEntry(one.value)) {
      entries.push(one.value);
    }
  }
  return { kind: 'ready', value: entries };
}

/**
 * Reads the entries that one person's sign-up may be.
 *
 * @param coordinator - Who asks.
 * @param person - The person whose page is open.
 * @param revision - The number of the page's reading; a new number reads the entries again.
 * @returns The entries, in the core's order. The list is empty for anyone who is no waiting
 *     sign-up, and in an organisation on a web storage. It reads as loading from the moment the
 *     person starts to wait, so no save confirms her before the page can ask.
 */
export function useRecordedEntries(
  coordinator: string,
  person: PersonDetail,
  revision: number,
): Loaded<readonly PersonDetail[]> {
  const api = useLocalApi();
  const waits = awaitsConfirmation(person);
  return useAnswerTo(
    `${person.person} ${String(waits)}`,
    async () => (waits ? readEntries(api, coordinator, person.person) : NO_ENTRIES),
    revision,
  );
}
