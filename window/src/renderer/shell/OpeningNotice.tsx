/**
 * The warning that PACHA shows above the screen, or above the wait of the opening, as soon as it
 * knows of it: an unlocked disk (UC-44 V7, UC-50 V3.1, D-959) and a recovery of the background
 * work that the core refused.
 *
 * The warning follows the «aviso» of the Figma frames of V7 and V3, in pale amber, with a button
 * that closes its lines until PACHA opens again (D-1117).
 */

import type { ReactNode } from 'react';

import { Button, ButtonVariant } from '../components/Button.tsx';
import { Glyph } from '../components/icons.tsx';
import { Notice, NoticeKind } from '../components/Notice.tsx';
import { DISK_LOCK_NAMES } from '../screens/sign-up/texts.ts';
import { CONTENT_ID } from './AppShell.tsx';
import type { OpeningChecks } from './opening-checks.ts';
import { OPENING_TEXTS } from './opening-texts.ts';
import './opening-notice.css';

/** What the warning reads: the checks of the opening. */
export type OpeningNoticeProps = OpeningChecks;

/**
 * Writes what she must know of the opening.
 *
 * @param checks - What the checks learnt so far.
 * @returns One line per warning; none for a locked disk and a recovered list.
 */
function linesOf({ disk, opening }: OpeningChecks): readonly string[] {
  const lines: string[] = [];
  if (disk?.kind === 'unlocked') {
    lines.push(OPENING_TEXTS.unlocked(DISK_LOCK_NAMES[disk.lock]));
  }
  if (disk?.kind === 'unread') {
    lines.push(OPENING_TEXTS.unreadDisk);
  }
  if (opening.kind === 'done' && !opening.recovered) {
    lines.push(OPENING_TEXTS.notRecovered);
  }
  return lines;
}

/**
 * Draws the warnings of the opening.
 *
 * @param checks - What the checks learnt, the lines that she closed and the act that closes
 *   them.
 * @returns The warnings that she has not closed, or nothing when none is left.
 */
export function OpeningNotice(checks: OpeningNoticeProps): ReactNode {
  // A line that she closed stays closed, while one that arrives later still shows.
  const lines = linesOf(checks).filter((line) => !checks.closed.has(line));
  if (lines.length === 0) {
    return null;
  }
  const close = (): void => {
    checks.close(lines);
    // The button goes away with the warning, so without this the focus would fall to the top of
    // the window and a keyboard user would start again (D-1106).
    document.getElementById(CONTENT_ID)?.focus();
  };
  return (
    <div className="opening-notice">
      <Notice
        kind={NoticeKind.Warning}
        role="alert"
        icon={<Glyph name="info" />}
        action={
          <Button variant={ButtonVariant.Soft} onClick={close}>
            {OPENING_TEXTS.understood}
          </Button>
        }
      >
        {lines.map((line) => (
          <span className="opening-notice__line" key={line}>
            {line}
          </span>
        ))}
      </Notice>
    </div>
  );
}
