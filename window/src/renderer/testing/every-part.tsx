/**
 * A table of later parts that hides nothing, for the tests of the controls that a later version
 * brings, which the window draws again once their rows leave the table (D-1114).
 */

import type { ReactNode } from 'react';

import { LaterPartsContext } from '../shell/later-parts.ts';

/**
 * Draws its children as a window with every part built, for the `wrapper` of `render`.
 *
 * @param props - The tree under test.
 * @returns The tree with no part of it held back.
 */
export function EveryPart({ children }: { readonly children: ReactNode }): ReactNode {
  return <LaterPartsContext.Provider value={[]}>{children}</LaterPartsContext.Provider>;
}
