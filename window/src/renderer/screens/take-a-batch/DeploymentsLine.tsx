/**
 * The line of a batch's deployments, which stands under its origin in a row and in the detail
 * pane: UC-01 main.2 shows each batch's deployments and frame 48:1817 draws none (D-1117).
 */

import { Fragment, type ReactNode } from 'react';

import { deploymentsLabel, separatorBefore } from './texts.ts';
import './take-a-batch.css';

/**
 * Draws the codes of a batch's deployments as one sentence, such as «Despliegues: A y B».
 *
 * Each code is one box, so a narrow column moves a whole code to the next line, and its date
 * never splits at a hyphen while the code fits the column.
 *
 * @param props - The codes, in the alphabetical order that the core gives them.
 * @returns The sentence, which the caller puts in an element of its own.
 */
export function DeploymentsLine({ codes }: { readonly codes: readonly string[] }): ReactNode {
  return (
    <>
      {deploymentsLabel(codes.length)}{' '}
      {codes.map((code, index) => (
        // Two deployments may share a code (UC-13 E3), so the position is the key.
        <Fragment key={index}>
          {separatorBefore(index, codes.length)}
          <span className="take-code">{code}</span>
        </Fragment>
      ))}
    </>
  );
}
