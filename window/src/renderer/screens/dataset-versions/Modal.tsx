/**
 * The dialog of the screen: a title, what is at stake, a form and its actions, on the classes of
 * the design system's dialog [78:9970] (D-1117).
 *
 * The dialog is a Radix Primitives dialog, so the focus stays inside it, Escape closes it and the
 * focus goes back to the control that opened it (D-1106).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type SyntheticEvent, useRef } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import '../../components/dialog.css';
import { TEXTS } from './texts.ts';

/** What a dialog of the screen shows and does. */
export interface ModalProps {
  readonly title: string;
  readonly description: string;
  /** The frame's warning tile beside the title, when the dialog warns. */
  readonly icon?: ReactNode;
  /** What happens after the decision, in small print above the actions. */
  readonly note?: string | undefined;
  /** The label of the decision, a verb; a dialog that only explains has none. */
  readonly action?: string | undefined;
  readonly onAction?: (() => void) | undefined;
  readonly onClose: () => void;
  /** Whether the decision is under way, so that a second click does nothing. */
  readonly busy?: boolean | undefined;
  readonly children: ReactNode;
}

/**
 * Draws an open dialog with a form.
 *
 * @param props - The texts, the form's fields and the handlers.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function Modal({
  title,
  description,
  icon,
  note,
  action,
  onAction,
  onClose,
  busy = false,
  children,
}: ModalProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  const submit = (event: SyntheticEvent): void => {
    event.preventDefault();
    onAction?.();
  };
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
            className="dialog dialog--plain versions-dialog"
            // Radix gives the focus back only to its own trigger, and the screen opens this
            // dialog from a button, so the dialog notes that button and returns to it (WCAG 2.2,
            // criterion 2.4.3).
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <form className="dialog__form" onSubmit={submit} noValidate>
              <div className="versions-dialog__head">
                {icon === undefined ? null : (
                  <span className="dialog__icon" aria-hidden="true">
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
              <div className="versions-dialog__body">{children}</div>
              {note === undefined ? null : <p className="versions-note">{note}</p>}
              <div className="versions-dialog__actions">
                <Button
                  variant={ButtonVariant.Soft}
                  icon={<Glyph name="arrow-left" />}
                  onClick={onClose}
                >
                  {TEXTS.back}
                </Button>
                {action === undefined ? null : (
                  <Button
                    variant={ButtonVariant.Primary}
                    type="submit"
                    icon={<Glyph name="check-circle" />}
                    busy={busy}
                  >
                    {action}
                  </Button>
                )}
              </div>
            </form>
            <Dialog.Close className="dialog__close" aria-label={TEXTS.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
