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
  | { readonly kind: 'failed' }
  | { readonly kind: 'ready'; readonly url: string };

/**
 * Asks get_medium for the file and keeps its blob: address while the medium shows.
 *
 * @param annotator - The person who looks at the medium.
 * @param medium - The medium.
 * @returns The address once the file opens, or why the caller has none.
 */
export function useMediumFile(annotator: string, medium: Pick<CanvasMedium, 'medium'>): Shown {
  const api = useLocalApi();
  const [shown, setShown] = useState<{ readonly id: string; readonly value: Shown }>({
    id: medium.medium,
    value: { kind: 'opening' },
  });
  useEffect(() => {
    let current = true;
    let url: string | undefined;
    void api
      .call('/media/get_medium', { member: annotator, medium: medium.medium })
      .then((result) => {
        if (!current) {
          return;
        }
        const file = result.outcome === CallOutcome.Done ? result.answer : undefined;
        if (file?.content === null || file?.content === undefined || !file.opens) {
          setShown({ id: medium.medium, value: { kind: 'failed' } });
          return;
        }
        url = URL.createObjectURL(new Blob([bytesOfBase64(file.content)]));
        setShown({ id: medium.medium, value: { kind: 'ready', url } });
      });
    return () => {
      current = false;
      // The address holds the file's bytes in memory until the page lets it go.
      if (url !== undefined) {
        URL.revokeObjectURL(url);
      }
    };
  }, [api, annotator, medium.medium]);
  return shown.id === medium.medium ? shown.value : { kind: 'opening' };
}
