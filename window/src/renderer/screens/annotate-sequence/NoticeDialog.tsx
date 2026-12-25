/**
 * The notice of a changed assignment (UC-02 V19, E4, E9, E10, E13 and E15; frames 305:39768,
 * 183:17392, 511:91753, 732:99938, 925:130703 and 925:131701), and the question of the media
 * that do not fit (UC-02 E11, frame 925:130196), which shares their shape.
 *
 * A notice that closes the assignment has no cross and ignores Escape and the veil, since the
 * canvas behind it takes no more answers.
 */

import { Dialog } from 'radix-ui';
import type { ReactNode } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { sizeLabel } from '../import-card/format.ts';
import { NOTICE_TEXTS } from './changes-texts.ts';
import type { AnswerCounts } from './end-batch.ts';
import { CountTiles } from './EndDialog.tsx';
import type { ChangeNotice } from './use-changes.ts';

import '../../components/dialog.css';
import './changes.css';
import './end-batch.css';

/**
 * Words a notice: its title and its explanation.
 *
 * @param change - The notice and what its words need.
 * @param batch - The batch's code, when the canvas knows it.
 * @param lost - Whether the sequence that she had open was freed, so her work on it is lost.
 * @returns The title and the text.
 */
export function noticeWords(
  change: ChangeNotice,
  batch: string | undefined,
  lost: boolean,
): { readonly title: string; readonly text: string } {
  const { reason, answers_counted: counted, sequences_left: left, kind } = change.notice;
  switch (kind) {
    case 'Completed':
      return {
        title: NOTICE_TEXTS.completedTitle,
        text: NOTICE_TEXTS.completed(
          change.counts?.answered,
          change.freed === undefined ? undefined : sizeLabel(change.freed),
        ),
      };
    case 'Replaced':
      return {
        title: NOTICE_TEXTS.replacedTitle,
        text: NOTICE_TEXTS.replaced(reason, counted, change.waiting),
      };
    case 'BatchCancelled':
      return {
        title: NOTICE_TEXTS.batchCancelledTitle,
        text: NOTICE_TEXTS.cancelled(reason, counted),
      };
    case 'AssignmentCancelled':
      return {
        title: NOTICE_TEXTS.assignmentCancelledTitle,
        text: NOTICE_TEXTS.cancelled(reason, counted),
      };
    case 'HandedBackElsewhere':
      return {
        title: NOTICE_TEXTS.handedBackTitle,
        text: NOTICE_TEXTS.handedBack(batch, change.waiting),
      };
    case 'SequencesFreed':
      return {
        title: NOTICE_TEXTS.freedTitle,
        text: NOTICE_TEXTS.freed(reason, left, change.closes, lost),
      };
    default:
      // A restriction opens its own dialog, and the canvas shows no other kind.
      return { title: NOTICE_TEXTS.restrictedTitle, text: NOTICE_TEXTS.restricted([], 0) };
  }
}

/** What a notice needs: its words and where its buttons lead. */
export interface NoticeDialogProps {
  readonly title: string;
  readonly text: string;
  /** The batch's code, which the label over the title names. */
  readonly batch?: string | undefined;
  /** Whether the notice says that her assignment became Complete, which frame 305:39768 seals. */
  readonly completed?: boolean | undefined;
  /** Her counts, which the notice of a completed assignment shows as tiles. */
  readonly counts?: AnswerCounts | undefined;
  /** Whether the assignment can no longer be worked. */
  readonly closes: boolean;
  /** The word of the one button of a notice that leaves no way out. */
  readonly acknowledge?: string | undefined;
  /** Takes the notice off the screen. */
  readonly onSeen: () => void;
  readonly onTakeAnother?: (() => void) | undefined;
  readonly onHome?: (() => void) | undefined;
  /** Where the focus goes once the dialog closes. */
  readonly returnTo: () => HTMLElement | null;
}

/**
 * Draws the notice over a veil.
 *
 * @returns The dialog.
 */
export function NoticeDialog({
  title,
  text,
  batch,
  completed = false,
  counts,
  closes,
  acknowledge = NOTICE_TEXTS.understood,
  onSeen,
  onTakeAnother,
  onHome,
  returnTo,
}: NoticeDialogProps): ReactNode {
  const leave = (next: (() => void) | undefined) => () => {
    onSeen();
    next?.();
  };
  const exits = closes && (onTakeAnother !== undefined || onHome !== undefined);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !closes) {
          onSeen();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog dialog--plain change-dialog"
            onInteractOutside={(event) => {
              event.preventDefault();
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              returnTo()?.focus();
            }}
          >
            {completed ? (
              <span className="change-dialog__seal" aria-hidden="true">
                <Glyph name="seal-check" />
              </span>
            ) : null}
            {completed || batch === undefined ? null : (
              <p className="change-dialog__chip">
                <Badge tone={BadgeTone.Warning}>{NOTICE_TEXTS.batch(batch)}</Badge>
              </p>
            )}
            <Dialog.Title className="dialog__title">{title}</Dialog.Title>
            {counts === undefined ? null : <CountTiles counts={counts} />}
            <Dialog.Description className="dialog__description">{text}</Dialog.Description>
            <div className="change-actions">
              {exits && onHome !== undefined ? (
                <Button
                  variant={ButtonVariant.Soft}
                  size={ButtonSize.Medium}
                  onClick={leave(onHome)}
                >
                  {NOTICE_TEXTS.home}
                </Button>
              ) : null}
              {exits && onTakeAnother !== undefined ? (
                <Button
                  variant={ButtonVariant.Primary}
                  size={ButtonSize.Medium}
                  icon={<Glyph name={completed ? 'stack' : 'hand'} />}
                  onClick={leave(onTakeAnother)}
                >
                  {completed ? NOTICE_TEXTS.takeAnother : NOTICE_TEXTS.takeBatch}
                </Button>
              ) : null}
              {exits ? null : (
                <Button variant={ButtonVariant.Primary} size={ButtonSize.Medium} onClick={onSeen}>
                  {acknowledge}
                </Button>
              )}
            </div>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
