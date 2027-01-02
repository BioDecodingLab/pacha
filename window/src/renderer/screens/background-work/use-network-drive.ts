/**
 * Whether the organisation keeps its folders on a network drive, which changes the words of the
 * access check: a drive has permissions in place of links, and no cloud (D-812).
 */

import { useEffect, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';

/**
 * Asks the core for the storage's client, which an organisation on a network drive lacks.
 *
 * @param coordinator - The coordinator who reads, or undefined, when the window asks nothing.
 * @param wanted - Whether a notice on the screen needs the answer.
 * @returns True once the core told that the organisation has no client; false until then, and
 *   also when the core could not tell.
 */
export function useNetworkDrive(coordinator: string | undefined, wanted: boolean): boolean {
  const api = useLocalApi();
  const [onDrive, setOnDrive] = useState(false);

  useEffect(() => {
    if (coordinator === undefined || !wanted) {
      return;
    }
    void api.call('/synchronisation/get_storage_client', { coordinator }).then((result) => {
      setOnDrive(result.outcome === CallOutcome.Done && result.answer === null);
    });
  }, [api, coordinator, wanted]);

  return onDrive;
}
