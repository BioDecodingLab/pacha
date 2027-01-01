/**
 * Hands every screen the client of the local API, so no screen builds its own.
 *
 * The application gives the bridge's client once, at its root, and a test or a story gives a
 * fake in its place, through the same protocol (C12 of D-1066).
 */

import { createContext, type ReactNode, useContext, useEffect, useEffectEvent } from 'react';

import type { LocalApi } from './local-api.ts';
import type { ShellList } from '../../shared/api/shell-lists.ts';

const LocalApiContext = createContext<LocalApi | undefined>(undefined);

/** What the provider hands down. */
export interface LocalApiProviderProps {
  /** The client of the local API, or a fake of it. */
  readonly api: LocalApi;
  /** The part of the window that uses the client. */
  readonly children: ReactNode;
}

/**
 * Gives the client to every component inside it.
 *
 * @param props - The client and the components that use it.
 * @returns The components, with the client in reach.
 */
export function LocalApiProvider({ api, children }: LocalApiProviderProps): ReactNode {
  return <LocalApiContext value={api}>{children}</LocalApiContext>;
}

/**
 * Gives the client of the local API.
 *
 * @returns The client that the nearest provider holds.
 * @throws Error when no provider surrounds the component, a fault of the code around it.
 */
export function useLocalApi(): LocalApi {
  const api = useContext(LocalApiContext);
  if (api === undefined) {
    throw new Error('useLocalApi needs a LocalApiProvider around the component.');
  }
  return api;
}

/**
 * Calls back each time the core announces that one list of the Desktop shell, or the exchange,
 * changed.
 *
 * The listening starts when the component mounts and stops when it unmounts. A new callback on
 * each render keeps the same subscription, because the effect reads the latest callback only
 * when a message arrives.
 *
 * @param list - The name to follow, such as the notices.
 * @param onChange - Reads that list, or the exchange's standing, again through its address.
 */
export function useListChanges(list: ShellList, onChange: () => void): void {
  const api = useLocalApi();
  const changed = useEffectEvent(onChange);
  useEffect(
    () =>
      api.onListChanged((announced) => {
        if (announced === list) {
          changed();
        }
      }),
    [api, list],
  );
}
