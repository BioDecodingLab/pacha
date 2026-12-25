/**
 * The states of UC-02 E3 and E11: the line that reminds her of the time offline, with its dialog
 * «Por enviar» (frames 395:703 and 545:92306), and the words of the sequences whose media are not
 * here (frames 183:16912 and 925:130196).
 *
 * The count of the answers that wait stands in the pill of the top bar, which the window draws on
 * every screen (UC-10 E1), so the canvas draws no second count.
 */

import { type ReactNode, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { OfflineReminder } from '../../components/Notice.tsx';
import { sizeLabel } from '../import-card/format.ts';
import type { components } from '../../../shared/api/schema.ts';
import { SyncGlyph } from '../synchronisation/glyphs.tsx';
import { OFFLINE_TEXTS } from './changes-texts.ts';
import { minutesLabel, minutesOf } from './duration-label.ts';

import './changes.css';

type Outbox = components['schemas']['OutboxSummary'];
type MediaWait = components['schemas']['MediaWait'];

/**
 * Says whether the media that wait need more room than her computer has for them.
 *
 * @param wait - What waits.
 * @returns True when she must free room before they arrive (UC-02 E11).
 */
export function lacksRoom(wait: MediaWait): boolean {
  return wait.room_needed > wait.free_above_floor;
}

/**
 * Words the room that the waiting media need and the room that her computer has.
 *
 * @param wait - What waits.
 * @param total - The bytes of every medium of the batch, when the canvas knows them.
 * @returns The explanation of frame 925:130196.
 */
export function roomText(wait: MediaWait, total: number | undefined): string {
  return OFFLINE_TEXTS.waitingRoom(
    sizeLabel(wait.room_needed),
    total === undefined ? undefined : sizeLabel(total),
    sizeLabel(Math.abs(wait.free_above_floor)),
    wait.free_above_floor < 0,
  );
}

/**
 * Words why sequences wait for their media while there is no connection (UC-02 E3 step 2). With
 * one, the core fetches each file as the canvas asks for it.
 *
 * @param other - The code of another batch of hers that she can continue, if any.
 * @returns The explanation of the empty stage of frame 183:16912.
 */
export function waitingText(other: string | undefined): string {
  return [
    OFFLINE_TEXTS.waitingOffline,
    other === undefined ? '' : OFFLINE_TEXTS.otherBatch(other),
    OFFLINE_TEXTS.needConnection,
  ]
    .filter((sentence) => sentence !== '')
    .join(' ');
}

/**
 * Draws the line that reminds her of an hour offline, which opens «Por enviar».
 *
 * @param props - The answers that wait, the time offline and the act that closes the line.
 * @returns The line, with the dialog while she reads it.
 */
export function WaitingReminder({
  outbox,
  onDismiss,
}: {
  readonly outbox: Outbox;
  readonly onDismiss: () => void;
}): ReactNode {
  const [open, setOpen] = useState(false);
  const minutes = minutesOf(outbox.offline_for);
  const waiting = outbox.answers_waiting;
  return (
    <div className="annotate__reminder">
      <OfflineReminder
        action={{
          label: OFFLINE_TEXTS.see(waiting),
          onAction: () => {
            setOpen(true);
          },
        }}
        onDismiss={onDismiss}
      >
        {OFFLINE_TEXTS.reminder(Math.floor(minutes / 60), waiting)}
      </OfflineReminder>
      {open ? (
        <FrameDialog
          title={OFFLINE_TEXTS.title}
          description={OFFLINE_TEXTS.explain(waiting, minutesLabel(minutes))}
          icon={<SyncGlyph name="cloud-slash" />}
          onClose={() => {
            setOpen(false);
          }}
        >
          <p className="change-note change-note--framed">
            <Glyph name="info" />
            {OFFLINE_TEXTS.order}
          </p>
          <div className="change-actions">
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="check" />}
              onClick={() => {
                setOpen(false);
              }}
            >
              {OFFLINE_TEXTS.understood}
            </Button>
          </div>
        </FrameDialog>
      ) : null}
    </div>
  );
}
