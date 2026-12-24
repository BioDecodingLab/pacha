/**
 * The dialog of the screen «Personas» for a form or a list, on the dialog styles of the design
 * system. `ConfirmDialog` takes one sentence only, and these dialogs hold fields and lists.
 */

import * as Dialog from '@radix-ui/react-dialog';
import { type ReactNode, useRef } from 'react';

import { Glyph } from '../../components/icons.tsx';
import '../../components/dialog.css';

/** What a dialog of the screen takes. */
export interface PeopleDialogProps {
  readonly title: string;
  /** What the dialog says under its title. */
  readonly description: ReactNode;
  readonly icon: ReactNode;
  readonly danger?: boolean | undefined;
  /** Draws the icon on the amber tile of frame 61:6227, for a warning that takes nothing away. */
  readonly warning?: boolean | undefined;
  /** Runs when the person leaves the dialog, which changes nothing by itself (V1). */
  readonly onClose: () => void;
  readonly children: ReactNode;
}

/**
 * Draws an open dialog and gives the focus back to the control that opened it.
 *
 * @param props - The texts, the icon, the content and what closing does.
 * @returns The dialog.
 */
export function PeopleDialog({
  title,
  description,
  icon,
  danger = false,
  warning = false,
  onClose,
  children,
}: PeopleDialogProps): ReactNode {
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
            className={`dialog dialog--${danger ? 'danger' : 'plain'} people-dialog${
              warning ? ' people-dialog--warning' : ''
            }`}
            // Radix returns the focus only to its own trigger, and any control opens this
            // dialog, so the dialog returns it itself (WCAG 2.2, criterion 2.4.3).
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <div className="people-dialog__head">
              <span className="dialog__icon people-dialog__icon" aria-hidden="true">
                {icon}
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">{title}</Dialog.Title>
                <Dialog.Description asChild>
                  <div className="dialog__description">{description}</div>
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
