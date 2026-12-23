/**
 * The dialog «Atajos de teclado» of Figma frame 51:2644, which the button «Atajos» in the top bar
 * opens: each key of the screen with what it does (UC-02).
 *
 * The frame also holds the choice of the letters' language and of the keyboard, the guide's
 * button and the keys of the tools that come later. The screen lists the keys that work now, and
 * every row has a control that the pointer reaches.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useRef } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SHORTCUT_ROWS, type ShortcutRow } from './shortcuts.ts';
import { GUIDE_TEXTS } from './proposal-texts.ts';
import { SHORTCUT_TEXTS } from './texts.ts';

import '../../components/dialog.css';
import './shortcuts-dialog.css';

/** What the dialog needs. */
export interface ShortcutsDialogProps {
  /** Whether the dialog is open. */
  readonly open: boolean;
  /** Called when the dialog asks to close: «Entendido», the cross or the Escape key. */
  readonly onOpenChange: (open: boolean) => void;
  /** The keys to list; the annotation screen's own keys unless a screen gives its own. */
  readonly rows?: readonly ShortcutRow[] | undefined;
  /** Opens the guide of a first sequence again, where the screen has one (UC-02 V18). */
  readonly onReplayGuide?: (() => void) | undefined;
}

/**
 * Draws the dialog over a veil. When it closes, the focus goes back to the control that opened
 * it, as the design system's dialogs do (WCAG 2.2 criterion 2.4.3).
 *
 * @param props - Whether it is open and how it closes.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function ShortcutsDialog({
  open,
  onOpenChange,
  rows = SHORTCUT_ROWS,
  onReplayGuide,
}: ShortcutsDialogProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog shortcuts-dialog"
            // The button that opens the dialog lives in the top bar, outside Radix's own trigger,
            // so the dialog notes the control that held the focus and returns it there.
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <div className="dialog__head">
              <span className="dialog__icon" aria-hidden="true">
                <Glyph name="keyboard" />
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">{SHORTCUT_TEXTS.title}</Dialog.Title>
                <Dialog.Description className="dialog__description">
                  {SHORTCUT_TEXTS.subtitle}
                </Dialog.Description>
              </div>
            </div>
            <dl className="shortcuts-dialog__list">
              {rows.map((row) => (
                <div key={row.keys} className="shortcuts-dialog__row">
                  <dt className="shortcuts-dialog__keys">{row.keys}</dt>
                  <dd className="shortcuts-dialog__text">{row.text}</dd>
                </div>
              ))}
            </dl>
            <ActionBar
              placement={ActionBarPlacement.Screen}
              leading={
                onReplayGuide === undefined ? undefined : (
                  <Button
                    variant={ButtonVariant.Text}
                    icon={<Glyph name="info" />}
                    onClick={() => {
                      // The guide takes the focus, so the dialog must not give it back.
                      opener.current = null;
                      onOpenChange(false);
                      onReplayGuide();
                    }}
                  >
                    {GUIDE_TEXTS.replay}
                  </Button>
                )
              }
            >
              <Dialog.Close asChild>
                <Button variant={ButtonVariant.Primary} icon={<Glyph name="check" />}>
                  {SHORTCUT_TEXTS.understood}
                </Button>
              </Dialog.Close>
            </ActionBar>
            <Dialog.Close className="dialog__close" aria-label={SHORTCUT_TEXTS.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
