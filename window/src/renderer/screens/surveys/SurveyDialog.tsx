/**
 * The frame of every dialog of the surveys screen: a title, a line under it and a body that
 * holds its own form and actions.
 *
 * ConfirmDialog of the design system takes one sentence of text, while the Figma's survey
 * dialogs hold warnings, fields and tables, so this frame keeps ConfirmDialog's look and focus
 * rules and lets each dialog draw its body (D-1117).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useRef } from 'react';

import { Glyph } from '../../components/icons.tsx';
import '../../components/dialog.css';
import './surveys.css';

/** What the frame shows. */
export interface SurveyDialogProps {
  /** Called when the dialog asks to close: Cancel, the close button, Escape or a click outside. */
  readonly onClose: () => void;
  /** The title, which names the act: «Borrar Monitoreo 2025». */
  readonly title: string;
  /** The line under the title, such as the survey's period. */
  readonly description: string;
  /** The icon of the amber tile that the Figma's dialogs of an addition draw; others have none. */
  readonly icon?: ReactNode;
  /** Whether the dialog holds a table, which the Figma draws 880 px wide instead of 600. */
  readonly wide?: boolean | undefined;
  /** The body: the dialog's warnings, fields and actions. */
  readonly children: ReactNode;
}

/**
 * Draws an open dialog over a veil; the screen removes it to close it.
 *
 * The dialog notes the control that held the focus when it opened and gives the focus back to
 * it when it closes, because Radix returns the focus only to its own trigger (WCAG 2.2,
 * criterion 2.4.3). The close button comes last in the keyboard order, after the actions.
 *
 * @param props - The texts, the tile, the width and the body.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function SurveyDialog({
  onClose,
  title,
  description,
  icon,
  wide = false,
  children,
}: SurveyDialogProps): ReactNode {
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
            className={`dialog dialog--plain survey-dialog${wide ? ' survey-dialog--wide' : ''}`}
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <div className="survey-dialog__head">
              {icon === undefined ? null : (
                <span className="dialog__icon survey-dialog__icon" aria-hidden="true">
                  {icon}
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
            <Dialog.Close className="dialog__close" aria-label="Cerrar">
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
