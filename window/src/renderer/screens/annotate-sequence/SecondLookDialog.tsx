/**
 * The dialog «Mira otra vez la cuenta» of Figma frame 51:2537: a warning of the checks that asks
 * her to look at her answer once more before it saves (UC-02 E5).
 *
 * Her answer is not saved yet. «Guardar con 7» saves it as it is, and «Revisar la cuenta», the
 * Escape key and the cross go back to the answer. The focus starts on «Revisar la cuenta», so the
 * Enter key never saves, as the dialog's text says (D-1117).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useRef } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { SecondLookTexts } from './answer-checks.ts';
import { CHECK_TEXTS } from './texts.ts';

import '../../components/dialog.css';
import './second-look-dialog.css';

/** What the dialog needs. */
export interface SecondLookDialogProps {
  /** The words of the title, the description and the two buttons. */
  readonly texts: SecondLookTexts;
  /** Saves the answer as it is, with the second look confirmed. */
  readonly onKeep: () => void;
  /** Goes back to the answer; the Escape key and the cross do the same. */
  readonly onReview: () => void;
  /**
   * Gives the control that takes the focus when the dialog closes, such as the box of the raised
   * count, or none, which leaves the focus on the control that held it before.
   */
  readonly returnTo: () => HTMLElement | null;
}

/**
 * Draws the dialog over a veil, with the focus on the button that goes back to the answer.
 *
 * @param props - The texts and the three acts of the dialog.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function SecondLookDialog({
  texts,
  onKeep,
  onReview,
  returnTo,
}: SecondLookDialogProps): ReactNode {
  const content = useRef<HTMLDivElement | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onReview();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            ref={content}
            className="dialog second-look-dialog"
            // A click on the veil is no way to leave: a stray click would answer the question for her.
            onInteractOutside={(event) => {
              event.preventDefault();
            }}
            onOpenAutoFocus={(event) => {
              event.preventDefault();
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
              content.current?.querySelector<HTMLElement>('[data-first-focus]')?.focus();
            }}
            // After a save the dialog «Guardada» takes the focus, and after a return the focus
            // goes to the count to fix, or else to the button that asked to save.
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              (returnTo() ?? opener.current)?.focus();
            }}
          >
            <div className="dialog__head">
              <span className="dialog__icon" aria-hidden="true">
                <Glyph name="warning" />
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">{texts.title}</Dialog.Title>
                <Dialog.Description className="dialog__description">
                  {texts.description}
                </Dialog.Description>
              </div>
            </div>
            <ActionBar placement={ActionBarPlacement.Screen}>
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="check-circle" />}
                onClick={onKeep}
              >
                {texts.keep}
              </Button>
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name="arrow-counter-clockwise" />}
                data-first-focus
                onClick={onReview}
              >
                {texts.review}
              </Button>
            </ActionBar>
            <Dialog.Close className="dialog__close" aria-label={CHECK_TEXTS.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
