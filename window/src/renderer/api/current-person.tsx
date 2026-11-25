/**
 * Hands every screen the identifier of the person who uses PACHA on this computer.
 *
 * Every operation of the catalog names the person who acts, such as the coordinator of an
 * import, and the core's one enforcement point judges the act by that person's roles (D-190).
 * No operation of the local API names this computer's person yet, so the window holds none
 * until the task of signing in gives it; a screen then says that it cannot act.
 */

import { createContext, type ReactNode, useContext } from 'react';

/** The identifier of a person, as the core's PersonId writes it: a UUID. */
export type PersonId = string & { readonly brand: 'PersonId' };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/**
 * Checks a person's identifier.
 *
 * @param text - A canonical lower-case UUID.
 * @returns The identifier.
 * @throws Error when the text is no canonical UUID, a fault of the code that gave it.
 */
export function personId(text: string): PersonId {
  if (!UUID.test(text)) {
    throw new Error(`«${text}» is no person's identifier; a canonical lower-case UUID is needed.`);
  }
  return text as PersonId;
}

const CurrentPersonContext = createContext<PersonId | undefined>(undefined);

/** What the provider hands down. */
export interface CurrentPersonProviderProps {
  /** The person who uses PACHA, or none while nobody has signed in. */
  readonly person: PersonId | undefined;
  /** The part of the window that acts for the person. */
  readonly children: ReactNode;
}

/**
 * Gives the person's identifier to every component inside it.
 *
 * @param props - The person and the components that act for the person.
 * @returns The components, with the person in reach.
 */
export function CurrentPersonProvider({ person, children }: CurrentPersonProviderProps): ReactNode {
  return <CurrentPersonContext value={person}>{children}</CurrentPersonContext>;
}

/**
 * Gives the identifier of the person who uses PACHA.
 *
 * @returns The person, or undefined while nobody has signed in.
 */
export function useCurrentPerson(): PersonId | undefined {
  return useContext(CurrentPersonContext);
}
