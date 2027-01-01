/**
 * The frame of a dialog that draws its own body: a title, a line under it and a body that holds
 * its own form and actions.
 *
 * ConfirmDialog of the design system takes one sentence of text, while the Figma's dialogs of the
 * surveys, of the field register and of the catalogue of individuals hold warnings, fields and
 * tables, so this frame keeps ConfirmDialog's look and focus rules and lets each dialog draw its
 * body (D-1117).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useRef } from 'react';

import './dialog.css';
import './frame-dialog.css';
import { COMPONENT_TEXTS } from './component-texts.ts';
import { Glyph } from './icons.tsx';

/**
 * The widths that the frames draw: 560 px for a dialog of a conversation, 600 px for most, 680 px
 * for a form, 760 px for a dialog of choices and 880 px for a table.
 */
export type FrameWidth = 'compact' | 'narrow' | 'form' | 'wide' | 'table';

/**
 * The colour of the icon's tile: amber for an addition or a warning, blue for information,
 * pale green for the questions of an import, which only reads, and red for the erasure of a
 * message's text.
 */
export type FrameIconTone = 'amber' | 'blue' | 'green' | 'red';

/** What the frame shows. */
export interface FrameDialogProps {
  /** Called when the dialog asks to close: Cancel, the close button, Escape or a click outside. */
  readonly onClose: () => void;
  /** The title, which names the act: «Borrar Monitoreo 2025». */
  readonly title: string;
  /** The line under the title, such as the survey's period. */
  readonly description: string;
  /** The icon of the tile; a dialog without one has no tile. */
  readonly icon?: ReactNode;
  /** The colour of the tile; amber unless the frame draws it blue, pale green or red. */
  readonly iconTone?: FrameIconTone | undefined;
  /** How wide the dialog is. */
  readonly width?: FrameWidth | undefined;
  /**
   * The control that gets the focus back when the dialog closes. A caller names it when a menu
   * opened the dialog, since the item that held the focus then leaves the page.
   */
  readonly opener?: HTMLElement | null | undefined;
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
export function FrameDialog({
  onClose,
  title,
  description,
  icon,
  iconTone = 'amber',
  width = 'narrow',
  opener,
  children,
}: FrameDialogProps): ReactNode {
  const focused = useRef<HTMLElement | null>(null);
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
            className={`dialog dialog--plain frame-dialog frame-dialog--${width}`}
            onOpenAutoFocus={() => {
              focused.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              (opener ?? focused.current)?.focus();
            }}
          >
            <div className="frame-dialog__head">
              {icon === undefined ? null : (
                <span
                  className={`dialog__icon frame-dialog__icon frame-dialog__icon--${iconTone}`}
                  aria-hidden="true"
                >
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
            <Dialog.Close className="dialog__close" aria-label={COMPONENT_TEXTS.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
