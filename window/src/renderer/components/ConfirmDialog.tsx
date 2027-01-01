/**
 * The dialog of the design system, as the Figma frame «Sistema de diseño · Diálogos y avisos»
 * [78:9970] draws it: an icon, a title that names the action, the consequence in words, a line
 * and the actions at the end. An action that cannot be undone asks the person to type the name
 * of what it destroys (D-1117).
 *
 * The dialog is a Radix Primitives dialog, so the focus stays inside it while it is open, Escape
 * closes it, and the focus goes back to the control that opened it (D-1106).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type SyntheticEvent, useRef, useState } from 'react';

import { ActionBar, ActionBarPlacement } from './ActionBar.tsx';
import { Button, ButtonVariant } from './Button.tsx';
import { COMPONENT_TEXTS } from './component-texts.ts';
import { Glyph } from './icons.tsx';
import { TextField } from './TextField.tsx';
import './dialog.css';

/** The two kinds of dialog. */
export const DialogTone = {
  /** An action that can be undone, decided with the amber button. */
  Plain: 'plain',
  /** An action that destroys, decided with the red button. */
  Danger: 'danger',
} as const;

/** One of the two kinds of dialog. */
export type DialogTone = (typeof DialogTone)[keyof typeof DialogTone];

/** What a dialog shows and does. */
export interface ConfirmDialogProps {
  /** Whether the dialog is open. */
  readonly open: boolean;
  /** Called when the dialog asks to close: Cancel, the close button, Escape or a click outside. */
  readonly onOpenChange: (open: boolean) => void;
  /** The kind of dialog, which sets the colours of its icon and its decision. */
  readonly tone: DialogTone;
  /** The icon in the tile; the title carries the meaning. */
  readonly icon: ReactNode;
  /** The title, which names the action: «Unir Animal 1 y Animal 2». */
  readonly title: string;
  /** What happens, in one or two sentences. */
  readonly description: string;
  /** The label of the decision, a verb: «Unir las pistas». */
  readonly confirmLabel: string;
  /** The icon of the decision. */
  readonly confirmIcon: ReactNode;
  /** Runs the action; the screen closes the dialog when the action ends. */
  readonly onConfirm: () => void;
  /**
   * The name that the person must type before the decision takes effect, for an action that
   * cannot be undone, such as «PACHA-Andes v2».
   */
  readonly confirmName?: string | undefined;
  /** Whether the action is under way; the decision then shows a spinner and ignores clicks. */
  readonly busy?: boolean | undefined;
}

/**
 * Draws the dialog over a veil.
 *
 * The focus starts on the first control: the typed name when the dialog asks for it, and Cancel
 * otherwise, so Enter never runs a destructive action by accident. The close button comes last in
 * the keyboard order, after the actions, although it sits at the top corner. When the dialog
 * closes, the focus goes back to the control that held it before.
 *
 * @param props - The state, the texts, the icons, the name to type and the handlers.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function ConfirmDialog({ open, onOpenChange, ...form }: ConfirmDialogProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className={`dialog dialog--${form.tone}`}
            // Radix gives the focus back only to its own trigger, and a screen opens this dialog
            // from any control, so the dialog notes the control that held the focus and returns
            // the focus to it when it closes (WCAG 2.2, criterion 2.4.3).
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            {/* Radix removes the content whenever the dialog closes, whether the person cancels
                or the screen sets `open` to false after the action. The form keeps the typed
                name, so each opening starts with an empty field and the red decision off, and a
                name typed for one opening never confirms the next (D-1117). */}
            <ConfirmForm {...form} />
            <Dialog.Close className="dialog__close" aria-label={COMPONENT_TEXTS.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** The texts and the decision of one opening of the dialog. */
type ConfirmFormProps = Omit<ConfirmDialogProps, 'open' | 'onOpenChange'>;

/**
 * Draws the title, the consequence, the field of the name to type and the two actions.
 *
 * @param props - The kind, the texts, the icons, the name to type, the busy state and the action.
 * @returns The form inside the dialog.
 */
function ConfirmForm({
  tone,
  icon,
  title,
  description,
  confirmLabel,
  confirmIcon,
  onConfirm,
  confirmName,
  busy = false,
}: ConfirmFormProps): ReactNode {
  const [typed, setTyped] = useState('');
  const confirmed = confirmName === undefined || typed === confirmName;
  const handleSubmit = (event: SyntheticEvent<HTMLFormElement, SubmitEvent>): void => {
    event.preventDefault();
    if (confirmed && !busy) {
      onConfirm();
    }
  };
  return (
    <form className="dialog__form" onSubmit={handleSubmit}>
      <div className="dialog__head">
        <span className="dialog__icon" aria-hidden="true">
          {icon}
        </span>
        <div className="dialog__texts">
          <Dialog.Title className="dialog__title">{title}</Dialog.Title>
          <Dialog.Description className="dialog__description">{description}</Dialog.Description>
        </div>
      </div>
      {confirmName === undefined ? null : (
        <TextField
          label={COMPONENT_TEXTS.toConfirm(confirmName)}
          placeholder={confirmName}
          value={typed}
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => {
            setTyped(event.target.value);
          }}
        />
      )}
      {/* The dialogs frame draws 18 px above the buttons, the space of a screen's bar. */}
      <ActionBar placement={ActionBarPlacement.Screen}>
        <Dialog.Close asChild>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
            {COMPONENT_TEXTS.cancel}
          </Button>
        </Dialog.Close>
        <Button
          type="submit"
          variant={tone === DialogTone.Danger ? ButtonVariant.Danger : ButtonVariant.Primary}
          icon={confirmIcon}
          busy={busy}
          disabled={!confirmed}
        >
          {confirmLabel}
        </Button>
      </ActionBar>
    </form>
  );
}
