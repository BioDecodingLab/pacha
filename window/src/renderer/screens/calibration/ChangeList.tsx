/**
 * The fields that a calibration moves into or out of Final, each in the words that its place
 * takes and with how often an earlier calibration already changed its state (D-935).
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { tail } from './calibration-view.ts';
import { TEXTS } from './texts.ts';

/**
 * Draws one list of changes.
 *
 * @param props - The changes and how to word each one.
 * @returns The list.
 */
export function ChangeList({
  changes,
  words,
}: {
  readonly changes: readonly components['schemas']['FieldChange'][];
  readonly words: (change: components['schemas']['FieldChange']) => string;
}): ReactNode {
  return (
    <ul className="calibration-list">
      {changes.map((change) => (
        <li key={change.field}>
          <span className="calibration-list__title">{TEXTS.change.field(tail(change.field))}</span>
          <span className="calibration-list__sub">
            {words(change)}
            {change.earlier_changes === 0 ? '' : TEXTS.change.earlier(change.earlier_changes)}
          </span>
        </li>
      ))}
    </ul>
  );
}
