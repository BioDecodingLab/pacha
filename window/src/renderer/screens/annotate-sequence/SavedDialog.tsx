/**
 * The confirmation «Guardada» of Figma frame 51:2451: the answer that PACHA saved, what she
 * answered and how many sequences she has left (UC-02 step 4).
 *
 * The dialog shows only what the core holds, never how others answered. Every way to leave it,
 * the button, the cross and Escape, shows the next sequence, since her answer is saved and
 * nothing is left to do on this sequence. The frame sets «Con tecla» of its button to false, so
 * the dialog has no letter key (D-1117). The frame's chip «Si era la última del lote» stays out:
 * for her last sequence the dialog says «No te falta ninguna.», and its button then leads to the
 * end question of UC-02 V12, which the canvas asks once no sequence is left.
 */

import { Dialog } from 'radix-ui';
import type { ReactNode } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { countLabel } from '../import-card/format.ts';
import type { FieldToAnswer, TrackView } from './answer-draft.ts';
import { savedGroups } from './save-answer.ts';
import { DOUBT_TEXTS } from './changes-texts.ts';
import { SAVE_TEXTS } from './texts.ts';
import type { SavedSequence } from './use-save-answer.ts';

import '../../components/dialog.css';
import './changes.css';
import './saved-dialog.css';

/** What the dialog needs. */
export interface SavedDialogProps {
  /** What the core says of the sequence she saved. */
  readonly saved: SavedSequence;
  /** The fields that she answers, which name each saved value. */
  readonly fields: readonly FieldToAnswer[];
  /** The tracks of the sequence, which name each animal. */
  readonly tracks: readonly TrackView[];
  /** Shows the next sequence. */
  readonly onNext: () => void;
  /**
   * The words of the button that moves on, where an earlier answer was saved again and what comes
   * next is what its fields still need (UC-02 V10 step 4).
   */
  readonly nextLabel?: string | undefined;
  /** Whether the blank overrode proposals of a program (UC-02 V6). */
  readonly overrodeProposals?: boolean | undefined;
}

function summaryOf(saved: SavedSequence): string {
  if (saved.act === 'blank') {
    return SAVE_TEXTS.summaryBlank;
  }
  return saved.answer === undefined ? SAVE_TEXTS.summaryUnread : SAVE_TEXTS.summary;
}

/**
 * Draws the dialog over a veil, with the focus on the button that shows the next sequence.
 *
 * @param props - What the core says of the saved sequence, the fields, the tracks and the act
 *   that moves on.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function SavedDialog({
  saved,
  fields,
  tracks,
  overrodeProposals = false,
  onNext,
  nextLabel = SAVE_TEXTS.next,
}: SavedDialogProps): ReactNode {
  const doubted = saved.answer?.track_answers.some((track) =>
    track.field_answers.some((one) => one.kind === 'unknown'),
  );
  // A blank names no animal, so its one row says the answer itself (frame 513:91694).
  const blankGroups = [
    { tracks: [], lines: [{ field: SAVE_TEXTS.blankField, values: [SAVE_TEXTS.blankValue] }] },
  ];
  const answered = saved.answer === undefined ? [] : savedGroups(saved.answer, fields, tracks);
  const groups = saved.act === 'blank' ? blankGroups : answered;
  const left =
    saved.left === undefined ? '' : ` ${SAVE_TEXTS.left(saved.left, countLabel(saved.left))}`;
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onNext();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog saved-dialog"
            // A click on the veil is no way to leave: it could skip a sequence by accident.
            onInteractOutside={(event) => {
              event.preventDefault();
            }}
          >
            <div className="dialog__head">
              <span className="dialog__icon" aria-hidden="true">
                <Glyph name="check-circle" />
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">{SAVE_TEXTS.saved}</Dialog.Title>
                <Dialog.Description className="dialog__description">
                  {`${summaryOf(saved)}${left}`}
                </Dialog.Description>
              </div>
            </div>
            {groups.length === 0 ? null : (
              <div className="saved-dialog__answers" role="group" aria-label={SAVE_TEXTS.rowsLabel}>
                {groups.map((group) => (
                  <SavedGroupView
                    key={group.tracks.join()}
                    names={groups.length > 1 ? group.tracks.join(', ') : undefined}
                    lines={group.lines}
                  />
                ))}
              </div>
            )}
            {doubted === true ? <p className="change-note">{DOUBT_TEXTS.saved}</p> : null}
            {saved.act === 'blank' && overrodeProposals ? (
              <p className="change-note">{SAVE_TEXTS.overrode}</p>
            ) : null}
            <ActionBar placement={ActionBarPlacement.Screen}>
              <Button
                variant={ButtonVariant.Primary}
                size={ButtonSize.Medium}
                icon={<Glyph name="arrow-right" />}
                onClick={onNext}
              >
                {nextLabel}
              </Button>
            </ActionBar>
            <Dialog.Close className="dialog__close" aria-label={SAVE_TEXTS.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function SavedGroupView({
  names,
  lines,
}: {
  readonly names: string | undefined;
  readonly lines: ReturnType<typeof savedGroups>[number]['lines'];
}): ReactNode {
  return (
    <div className="saved-dialog__group">
      {names === undefined ? null : <p className="saved-dialog__names">{names}</p>}
      <dl className="saved-dialog__rows">
        {lines.map((line) => (
          <div key={line.field} className="saved-dialog__row">
            <dt className="saved-dialog__field">{line.field}</dt>
            <dd className="saved-dialog__values">
              {line.values.map((value) => (
                <Badge key={value} tone={BadgeTone.Neutral}>
                  {value}
                </Badge>
              ))}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
