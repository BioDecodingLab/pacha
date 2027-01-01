/**
 * The parts of PACHA that a version after 0.1.0 brings, whose controls the window hides.
 *
 * Each version keeps its date, and a part that is not ready moves to the next version. The core
 * does not serve such a part yet, so a control that led there would show the person a failure.
 * The Figma draws these controls because it draws the whole of PACHA, and hiding one is a
 * refinement for a state that the Figma lacks (D-1117), which the planner may reopen (D-1114).
 * The task that builds a part deletes its row here, and its control returns.
 */

import { createContext, useContext } from 'react';

/** A part of PACHA that a later version brings. */
export const LaterPart = {
  /** The search «Buscar en PACHA», with Ctrl K (UC-51 V3). */
  Search: 'search',
  /** The screen «Conjuntos de datos». */
  DatasetVersions: 'dataset-versions',
  /** A card read with the models' proposals alone (UC-14 V13). */
  ModelsOnlyCard: 'models-only-card',
  /** A second organisation on one computer (UC-44 V5 and V6). */
  SecondOrganisation: 'second-organisation',
  /** The acts that restrict a field, change its readers and lift its mark (UC-43 V5 and V7). */
  FieldRestriction: 'field-restriction',
} as const;

/** One of the parts that a later version brings. */
export type LaterPart = (typeof LaterPart)[keyof typeof LaterPart];

/** One row of the table: a later part, the version that brings it and who builds it. */
export interface LaterPartRow {
  /** The part whose controls the window hides. */
  readonly part: LaterPart;
  /**
   * The version that brings the part. A test fails once the window reaches it, so no version
   * ships while it still hides what that version promised.
   */
  readonly version: string;
  /** The issues of the repository that build the part. */
  readonly issues: readonly number[];
}

/** The table that the window asks before it draws a control of a later part. */
export const LATER_PARTS: readonly LaterPartRow[] = [
  { part: LaterPart.Search, version: '0.5.0', issues: [437] },
  { part: LaterPart.DatasetVersions, version: '0.2.0', issues: [282, 1166, 1167, 1016] },
  { part: LaterPart.ModelsOnlyCard, version: '0.2.0', issues: [1166] },
  { part: LaterPart.SecondOrganisation, version: '1.0.0', issues: [545, 546] },
  { part: LaterPart.FieldRestriction, version: '0.4.0', issues: [986, 982, 985, 1203] },
];

/**
 * The table that the parts of the window read. A story gives an empty one, so that it draws
 * every control of the Figma.
 */
export const LaterPartsContext = createContext<readonly LaterPartRow[]>(LATER_PARTS);

/**
 * Tells whether a later version brings a part, so its control is not drawn.
 *
 * @param part - The part that the control leads to.
 * @returns True while the table holds a row for the part.
 */
export function useIsLater(part: LaterPart): boolean {
  return useContext(LaterPartsContext).some((row) => row.part === part);
}
