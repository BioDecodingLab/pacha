/**
 * Reads the file of one medium with get_medium and gives its blob: address while the caller
 * shows it (UC-02 step 2, E1.1).
 */

import { useEffect, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { bytesOfBase64, type CanvasMedium } from './sequence-view.ts';

/** What the caller shows of its medium. */
export type Shown =
  | { readonly kind: 'opening' }
  /** The file does not open and PACHA fetches it once more (UC-02 E1 step 1). */
  | { readonly kind: 'again' }
  /**
   * The file did not open twice (UC-02 E1 step 2). `held` is false when the core gave no file at
   * all, which this computer may only be waiting for (E3).
   */
  | { readonly kind: 'broken'; readonly held: boolean }
  /** The caller has no file, for instance because it is not on this computer. */
  | { readonly kind: 'failed' }
  | { readonly kind: 'ready'; readonly url: string };

/**
 * Asks get_medium for the file and keeps its blob: address while the medium shows.
 *
 * A file that the core says does not open is fetched a second time before it counts as broken.
 *
 * @param annotator - The person who looks at the medium.
 * @param medium - The medium.
 * @param attempt - Raised by the caller to read the file again after the page failed to decode it.
 * @returns The address once the file opens, or why the caller has none.
 */
export function useMediumFile(
  annotator: string,
  medium: Pick<CanvasMedium, 'medium'>,
  attempt = 0,
): Shown {
  const api = useLocalApi();
  const id = `${medium.medium}/${String(attempt)}`;
  const [shown, setShown] = useState<{ readonly id: string; readonly value: Shown }>({
    id,
    value: { kind: 'opening' },
  });
  useEffect(() => {
    let current = true;
    let url: string | undefined;
    const read = () => api.call('/media/get_medium', { member: annotator, medium: medium.medium });
    const load = async (): Promise<void> => {
      let result = await read();
      if (current && result.outcome === CallOutcome.Done && !result.answer.opens) {
        setShown({ id, value: { kind: 'again' } });
        result = await read();
      }
      if (!current) {
        return;
      }
      const file = result.outcome === CallOutcome.Done ? result.answer : undefined;
      if (file !== undefined && !file.opens) {
        setShown({ id, value: { kind: 'broken', held: file.content !== null } });
        return;
      }
      if (file?.content === null || file?.content === undefined) {
        setShown({ id, value: { kind: 'failed' } });
        return;
      }
      url = URL.createObjectURL(new Blob([bytesOfBase64(file.content)]));
      setShown({ id, value: { kind: 'ready', url } });
    };
    void load();
    return () => {
      current = false;
      // The address holds the file's bytes in memory until the page lets it go.
      if (url !== undefined) {
        URL.revokeObjectURL(url);
      }
    };
  }, [api, annotator, medium.medium, id]);
  return shown.id === id ? shown.value : { kind: 'opening' };
}
