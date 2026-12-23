/**
 * The buttons of the design system: the five types and two sizes of the Figma component
 * «Botón» [36:126], and the small chip button of the action bars.
 *
 * The Figma's rules hold for every screen: one amber button for the one decision of a screen or
 * dialog, a verb as the label, the keyboard shortcut inside the button when one exists, and red
 * only for what destroys (D-1117).
 */

import type { ComponentPropsWithoutRef, MouseEvent, ReactNode, Ref } from 'react';

import './button.css';
import { Glyph } from './icons.tsx';

/** The five types of the Figma component, named by what they are for. */
export const ButtonVariant = {
  /** Amber, for the one decision of a screen or dialog. */
  Primary: 'primary',
  /** Dark, for a second action that matters. */
  Secondary: 'secondary',
  /** Soft grey, for every other action. */
  Soft: 'soft',
  /** Green text with no fill, for minor actions. */
  Text: 'text',
  /** Red, only for what destroys. */
  Danger: 'danger',
} as const;

/** One of the five types of button. */
export type ButtonVariant = (typeof ButtonVariant)[keyof typeof ButtonVariant];

/** The two sizes of the Figma component: 54 px and 40 px high. */
export const ButtonSize = {
  Large: 'large',
  Medium: 'medium',
} as const;

/** One of the two sizes of button. */
export type ButtonSize = (typeof ButtonSize)[keyof typeof ButtonSize];

/** What a button shows and does; every other attribute of a button passes through. */
export interface ButtonProps extends Omit<
  ComponentPropsWithoutRef<'button'>,
  'className' | 'style' | 'children' | 'type'
> {
  /** The type of button, which sets its colours. */
  readonly variant: ButtonVariant;
  /** The size of the button; Medium unless the screen gives it more weight. */
  readonly size?: ButtonSize | undefined;
  /** The icon before the label; a screen reader skips it, so the label must carry the meaning. */
  readonly icon?: ReactNode;
  /** The key that triggers the same action, shown inside the button and told to assistive tools. */
  readonly shortcut?: string | undefined;
  /** Whether the action is under way; the button then ignores clicks and shows a spinner. */
  readonly busy?: boolean | undefined;
  /** The button's behaviour in a form; a plain button unless the screen says otherwise. */
  readonly type?: 'button' | 'submit' | 'reset' | undefined;
  /** The label: a verb that says what happens, such as «Tomar este lote», never «Aceptar». */
  readonly children: ReactNode;
  /** The element, for a screen that moves the focus back to the button. */
  readonly ref?: Ref<HTMLButtonElement> | undefined;
}

/**
 * Draws a button of the design system.
 *
 * A busy button stays in the keyboard order and keeps its place, so a person who tabbed to it
 * does not lose the focus when the action starts, but it ignores clicks and the Enter key,
 * even as the submit button of a form, so a slow action never runs twice. A disabled button
 * leaves the keyboard order, as the browser does for a native control.
 *
 * @param props - What the button shows and does.
 * @returns A native button element.
 */
export function Button({
  variant,
  size = ButtonSize.Medium,
  icon,
  shortcut,
  busy = false,
  type = 'button',
  onClick,
  children,
  ...rest
}: ButtonProps): ReactNode {
  const handleClick = (event: MouseEvent<HTMLButtonElement>): void => {
    if (busy) {
      // A native submit button would still submit its form, so the click is cancelled.
      event.preventDefault();
      return;
    }
    onClick?.(event);
  };
  const leading = busy ? <Glyph name="spinner" /> : icon;
  return (
    <button
      {...rest}
      type={type}
      className={`button button--${variant} button--${size}`}
      aria-busy={busy || undefined}
      aria-disabled={busy || undefined}
      aria-keyshortcuts={shortcut}
      onClick={handleClick}
    >
      {leading === undefined ? null : (
        <span
          className={busy ? 'button__icon button__icon--spin' : 'button__icon'}
          aria-hidden="true"
        >
          {leading}
        </span>
      )}
      <span className="button__label">{children}</span>
      {shortcut === undefined ? null : (
        <kbd className="button__key" aria-hidden="true">
          {shortcut}
        </kbd>
      )}
    </button>
  );
}

/** The two colourings of the chip button. */
export const ChipTone = {
  /** Soft green, for a link-like action such as «Ver en la pantalla». */
  Success: 'success',
  /** White with an amber line, for an action inside a warning. */
  Warning: 'warning',
} as const;

/** One of the two colourings of the chip button. */
export type ChipTone = (typeof ChipTone)[keyof typeof ChipTone];

/** The two sides of the label where a chip button can draw its glyph. */
export const ChipIconSide = {
  /** Before the label, as in «ver en la pantalla», whose arrow leads the eye to the screen. */
  Start: 'start',
  /** After the label, as in «Ver las 2», whose chevron says that more follows. */
  End: 'end',
} as const;

/** One of the two sides of the label. */
export type ChipIconSide = (typeof ChipIconSide)[keyof typeof ChipIconSide];

/** What a chip button shows and does. */
export interface ChipButtonProps extends Omit<
  ComponentPropsWithoutRef<'button'>,
  'className' | 'style' | 'children' | 'type'
> {
  /** The colouring of the chip. */
  readonly tone: ChipTone;
  /** The glyph beside the label, such as an arrow or a chevron. */
  readonly icon?: ReactNode;
  /** The side of the label where the glyph stands; after the label unless the frame says otherwise. */
  readonly iconSide?: ChipIconSide | undefined;
  /** The label of the chip. */
  readonly children: ReactNode;
}

/**
 * Draws the small button of the Figma frames «ver en la pantalla» and «Ver las 2 por enviar».
 *
 * It stands 24 px high, the smallest target that WCAG 2.2 accepts (D-1106). The Figma puts the
 * arrow of «ver en la pantalla» before its label and the chevron of «Ver las 2» after it, so the
 * chip takes the side of its glyph from the screen (D-1117).
 *
 * @param props - What the chip shows and does.
 * @returns A native button element.
 */
export function ChipButton({
  tone,
  icon,
  iconSide = ChipIconSide.End,
  children,
  ...rest
}: ChipButtonProps): ReactNode {
  const glyph =
    icon === undefined ? null : (
      <span className="chip-button__icon" aria-hidden="true">
        {icon}
      </span>
    );
  return (
    <button {...rest} type="button" className={`chip-button chip-button--${tone}`}>
      {iconSide === ChipIconSide.Start ? glyph : null}
      <span className="chip-button__label">{children}</span>
      {iconSide === ChipIconSide.End ? glyph : null}
    </button>
  );
}
