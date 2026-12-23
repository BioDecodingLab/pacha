/**
 * The line of the answer panel that says where the recompute she asked for stands (UC-02 V16).
 *
 * The Figma draws no state between the dialog and the new proposals, so the line is a refinement
 * of frame 51:2565 (D-1117). It also gives the reason of a refused request whose dialog she
 * closed before the core answered.
 */

import type { ReactNode } from 'react';

import { RECOMPUTE_TEXTS } from './proposal-texts.ts';
import type { RecomputeOutcome } from './use-recompute.ts';

import './answer-panel.css';
import './recompute.css';

const LINES: Readonly<Record<RecomputeOutcome, string>> = {
  idle: '',
  running: RECOMPUTE_TEXTS.running,
  found: RECOMPUTE_TEXTS.found,
  nothing: RECOMPUTE_TEXTS.nothing,
  failed: RECOMPUTE_TEXTS.failed,
};

/**
 * Draws the line.
 *
 * @param outcome - Where the recompute stands.
 * @param refusal - Why the core refused her last request, which then stands on the line.
 * @returns A live region, empty while she has asked for no recompute.
 */
export function RecomputeStatus({
  outcome,
  refusal,
}: {
  readonly outcome: RecomputeOutcome;
  readonly refusal: string | undefined;
}): ReactNode {
  return (
    <p className="answer-note recompute__status" role="status">
      {refusal ?? LINES[outcome]}
    </p>
  );
}
