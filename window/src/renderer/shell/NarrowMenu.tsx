/**
 * The menu button of the narrow layout, which opens the full sidebar over the content.
 *
 * Radix's dialog keeps the focus inside the open menu, closes it with Escape and returns the
 * focus to the button, so the menu works with the keyboard alone (D-1106).
 */

import type { ReactNode } from 'react';
import { Dialog, VisuallyHidden } from 'radix-ui';

import { SHELL_TEXTS } from './shell-texts.ts';

/** The menu's content and its open state, which the shell keeps. */
export interface NarrowMenuProps {
  /** Whether the menu is open. */
  readonly open: boolean;
  /** Opens or closes the menu. */
  readonly onOpenChange: (open: boolean) => void;
  /** The full sidebar. */
  readonly children: ReactNode;
}

function ListIcon(): ReactNode {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" focusable="false">
      <path
        d="M3 4.5h12M3 9h12M3 13.5h12"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

// The frame draws Phosphor's bold «x» at 16 px, whose strokes span 10.5 px and are 1.5 px wide.
function CloseIcon(): ReactNode {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path
        d="M3.5 3.5l9 9M12.5 3.5l-9 9"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

/**
 * Draws the menu button and, while the menu is open, the sidebar over a veil.
 *
 * @param props - The menu's content and its open state.
 * @returns The button and the dialog.
 */
export function NarrowMenu({ open, onOpenChange, children }: NarrowMenuProps): ReactNode {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Trigger className="narrow-menu__open" aria-label={SHELL_TEXTS.openMenu}>
        <ListIcon />
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="narrow-menu__veil" />
        <Dialog.Content className="narrow-menu" aria-describedby={undefined}>
          <VisuallyHidden.Root asChild>
            <Dialog.Title>{SHELL_TEXTS.menu}</Dialog.Title>
          </VisuallyHidden.Root>
          {children}
          <Dialog.Close className="narrow-menu__close" aria-label={SHELL_TEXTS.closeMenu}>
            <CloseIcon />
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
