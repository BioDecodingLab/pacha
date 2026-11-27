/**
 * The dialog of the exceptions that stop a take and ask only to be read: an unfinished assignment
 * (UC-01 E1, Figma frame 51:2738) and a disk without room (E5, frame 51:2767).
 *
 * ConfirmDialog of the design system asks a question with two answers, while these frames offer
 * one action that closes the dialog, so this frame keeps ConfirmDialog's look and focus rules and
 * draws its own single action (D-1117).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useRef } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import '../../components/dialog.css';
import { EXCEPTIONS } from './texts.ts';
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

/** What the dialog shows. */
export interface TakeDialogProps {
  /** The colouring of the tile. */
  readonly tile: DialogTile;
  /** The glyph inside the tile; the title names the meaning. */
  readonly icon: ReactNode;
  /** The title, which names the exception. */
  readonly title: string;
  /** The explanation, which the dialog's description gives to a screen reader. */
  readonly description: string;
  /** Whatever the frame draws under the text, such as the bar of room. */
  readonly children?: ReactNode;
  /** Called when the dialog asks to close: the action, the close button, Escape or a click outside. */
  readonly onClose: () => void;
}

/**
 * Draws an open dialog over a veil; the screen removes it to close it.
 *
 * The dialog notes the control that held the focus when it opened and gives the focus back to it
 * when it closes, because Radix returns the focus only to its own trigger (WCAG 2.2, criterion
 * 2.4.3). The close button comes last in the keyboard order, after the action.
 *
 * @param props - The tile, the texts, the optional body and the handler.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function TakeDialog({
  tile,
  icon,
  title,
  description,
  children,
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
            className={`dialog dialog--plain take-dialog take-dialog--${tile}`}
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
                <span className="dialog__icon" aria-hidden="true">
                  {icon}
                </span>
                <div className="dialog__texts">
                  <Dialog.Title className="dialog__title">{title}</Dialog.Title>
                  <Dialog.Description className="dialog__description">
                    {description}
                  </Dialog.Description>
                </div>
              </div>
              {children}
              <ActionBar placement={ActionBarPlacement.Screen}>
                <Button
                  variant={ButtonVariant.Primary}
                  icon={<Glyph name="check" />}
                  onClick={onClose}
                >
                  {EXCEPTIONS.understood}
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
