/**
 * The dialog of the exceptions that stop a take: an unfinished assignment (UC-01 E1, Figma frame
 * 51:2738) and a disk without room (E5, frames 51:2767 and 907:120709).
 *
 * ConfirmDialog of the design system asks a question with two answers, while these frames offer
 * one action or a way on beside a way out, so this dialog keeps ConfirmDialog's look and focus
 * rules and draws its own actions (D-1117). «Entendido» only closes the dialog, while
 * «Ir a mi lote» (E1) and «Ver lotes más pequeños» (E5) also lead on. The close button and
 * Escape always close it.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useRef } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import '../../components/dialog.css';
import './take-a-batch.css';

/** The colouring of the dialog's tile: amber for a rule that holds, red for a lack. */
export const DialogTile = {
  /** Pale amber, as the frame of the open assignment draws it. */
  Amber: 'amber',
  /** Pale red, as the frame of the missing room draws it. */
  Red: 'red',
} as const;

/** One of the colourings of the tile. */
export type DialogTile = (typeof DialogTile)[keyof typeof DialogTile];

/** The tile beside the title: its colouring and its glyph, which the title names. */
export interface DialogMark {
  readonly tile: DialogTile;
  readonly icon: ReactNode;
}

/** A soft button beside the action, which steps back without leading on. */
export interface DialogExit {
  readonly label: string;
  readonly onPress: () => void;
}

/** What the dialog shows. */
export interface TakeDialogProps {
  /** The tile; a frame without one, such as 907:120709, gives none. */
  readonly mark?: DialogMark;
  /** The title, which names the exception. */
  readonly title: string;
  /** The explanation, which the dialog's description gives to a screen reader. */
  readonly description: ReactNode;
  /** Whatever the frame draws under the text, such as the bar of room. */
  readonly children?: ReactNode;
  /** A soft button before the action, as frame 907:120709 draws two. */
  readonly exit?: DialogExit;
  /** What the action says; the glyph beside it is `actionGlyph`. */
  readonly actionLabel: string;
  /** The glyph of the action, decorative because the label carries the meaning. */
  readonly actionGlyph?: 'check' | 'arrow-right';
  /** Called when the person presses the action. */
  readonly onAction: () => void;
  /** Called when the dialog asks to close: the close button, Escape or a click outside. */
  readonly onClose: () => void;
}

// A dialog without a tile takes the width and the layout of frame 907:120709; any other takes the
// colouring of its tile.
function classOf(mark: DialogMark | undefined): string {
  const shape = mark === undefined ? 'take-dialog--unmarked' : `take-dialog--${mark.tile}`;
  return `dialog dialog--plain take-dialog ${shape}`;
}

/**
 * Draws an open dialog over a veil; the screen removes it to close it.
 *
 * The dialog notes the control that held the focus when it opened and gives the focus back to it
 * when it closes, because Radix returns the focus only to its own trigger (WCAG 2.2, criterion
 * 2.4.3). The close button comes last in the keyboard order, after the actions.
 *
 * @param props - The tile, the texts, the optional body, the actions and the handlers.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function TakeDialog({
  mark,
  title,
  description,
  children,
  exit,
  actionLabel,
  actionGlyph,
  onAction,
  onClose,
}: TakeDialogProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className={classOf(mark)}
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <div className="dialog__form">
              <div className="dialog__head">
                {mark === undefined ? null : (
                  <span className="dialog__icon" aria-hidden="true">
                    {mark.icon}
                  </span>
                )}
                <div className="dialog__texts">
                  <Dialog.Title className="dialog__title">{title}</Dialog.Title>
                  <Dialog.Description className="dialog__description">
                    {description}
                  </Dialog.Description>
                </div>
              </div>
              {children}
              <ActionBar placement={ActionBarPlacement.Screen}>
                {exit === undefined ? null : (
                  <Button variant={ButtonVariant.Soft} onClick={exit.onPress}>
                    {exit.label}
                  </Button>
                )}
                <Button
                  variant={ButtonVariant.Primary}
                  icon={actionGlyph === undefined ? undefined : <Glyph name={actionGlyph} />}
                  onClick={onAction}
                >
                  {actionLabel}
                </Button>
              </ActionBar>
            </div>
            <Dialog.Close className="dialog__close" aria-label="Cerrar">
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
