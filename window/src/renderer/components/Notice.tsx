/**
 * The notices of the design system: the brief toast and the hint, the inline notice, the
 * notification row and the offline reminder, as the Figma component «Contenido/Aviso» [395:703]
 * draws them (D-1117).
 *
 * These components only draw a notice. The screen decides when a toast appears and when it
 * leaves, and the brief notices of the forms task add their timing.
 */

import type { ReactNode } from 'react';

import { ChipButton, ChipTone } from './Button.tsx';
import { COMPONENT_TEXTS } from './component-texts.ts';
import { Glyph } from './icons.tsx';
import { IconTile, TileSize, type TileTone } from './IconTile.tsx';
import './notice.css';

/**
 * How a notice reaches a screen reader: `status` waits for a pause in the speech, and `alert`
 * interrupts it, so only a notice about a failure that needs action should use it.
 */
export type NoticeRole = 'status' | 'alert';

/** The three looks of an inline notice. */
export const NoticeKind = {
  /** A warning: pale amber, no line. «No se puede deshacer…». */
  Warning: 'warning',
  /** Work in progress or a thing to fix: cream with an amber line. */
  Working: 'working',
  /** A quiet remark: white with a grey line. «Suele tardar unos segundos…». */
  Quiet: 'quiet',
} as const;

/** One of the three looks of an inline notice. */
export type NoticeKind = (typeof NoticeKind)[keyof typeof NoticeKind];

/** What an inline notice shows. */
export interface NoticeProps {
  /** The look of the notice. */
  readonly kind: NoticeKind;
  /** The icon at the start; the text names the meaning. */
  readonly icon: ReactNode;
  /** A button at the end, such as «Corregir la hora». */
  readonly action?: ReactNode;
  /** Whether a screen reader announces the notice when it appears. */
  readonly role?: NoticeRole;
  /** The text of the notice. */
  readonly children: ReactNode;
}

/**
 * Draws an inline notice: the warnings, the progress lines and the quiet remarks of the Figma.
 *
 * @param props - The notice's look, icon, text and optional action.
 * @returns A block with its icon and text, and the action at the end.
 */
export function Notice({ kind, icon, action, role, children }: NoticeProps): ReactNode {
  const withAction = action !== undefined;
  return (
    <div
      className={`notice notice--${kind}${withAction ? ' notice--with-action' : ''}`}
      role={role}
    >
      <span className="notice__icon" aria-hidden="true">
        {icon}
      </span>
      <p className="notice__text">{children}</p>
      {withAction ? <div className="notice__action">{action}</div> : null}
    </div>
  );
}

/** What a toast shows. */
export interface ToastProps {
  /** The icon at the start; the text names the meaning. */
  readonly icon: ReactNode;
  /**
   * The action at the end, such as «Deshacer». Keep a toast with an action on screen until the
   * person acts or leaves, because a timed toast would take the action away from someone who
   * reads or types slowly (WCAG 2.2, criterion 2.2.1).
   */
  readonly action?: { readonly label: string; readonly onAction: () => void };
  /** The text of the toast: what happened, in one or two short sentences. */
  readonly children: ReactNode;
}

/**
 * Draws the dark pill of a brief notice or of a hint on the canvas.
 *
 * A toast is a polite live region, so a screen reader reads it after the sentence it is on.
 *
 * @param props - The toast's icon, text and optional action.
 * @returns A status region.
 */
export function Toast({ icon, action, children }: ToastProps): ReactNode {
  return (
    <div className="toast" role="status">
      <span className="toast__icon" aria-hidden="true">
        {icon}
      </span>
      <p className="toast__text">{children}</p>
      {action === undefined ? null : (
        <button type="button" className="toast__action" onClick={action.onAction}>
          {action.label}
        </button>
      )}
    </div>
  );
}

/** What a notification row shows. */
export interface NotificationRowProps {
  /** The icon in the tile. */
  readonly icon: ReactNode;
  /** The colouring of the tile. */
  readonly tone: TileTone;
  /** What happened, in a few words: «Laura te escaló una secuencia». */
  readonly title: string;
  /** The detail under the title. */
  readonly description: string;
  /** Whether the person has not seen the notification yet. */
  readonly unread: boolean;
  /** The button at the end, such as «Revisar». */
  readonly action?: ReactNode;
}

/**
 * Draws one row of the list of notifications.
 *
 * The amber dot marks an unread row for the eye, and a hidden «No leído» tells a screen reader
 * the same, so the state never rests on colour alone (D-1106).
 *
 * @param props - The row's icon, texts, state and optional action.
 * @returns A row with a line above it.
 */
export function NotificationRow({
  icon,
  tone,
  title,
  description,
  unread,
  action,
}: NotificationRowProps): ReactNode {
  return (
    <div className="notification">
      <IconTile tone={tone} size={TileSize.Large}>
        {icon}
      </IconTile>
      <div className="notification__text">
        <p className="notification__title">
          {title}
          {unread ? <span className="visually-hidden">{COMPONENT_TEXTS.unread}</span> : null}
        </p>
        <p className="notification__description">{description}</p>
      </div>
      {action === undefined ? null : <div className="notification__action">{action}</div>}
      {unread ? <span className="notification__dot" aria-hidden="true" /> : null}
    </div>
  );
}

/** What the offline reminder shows. */
export interface OfflineReminderProps {
  /** The text: how long the computer has been offline and what happens to the answers. */
  readonly children: ReactNode;
  /** The chip at the end, such as «Ver las 2», with its handler. */
  readonly action?: { readonly label: string; readonly onAction: () => void };
  /** Closes the reminder. */
  readonly onDismiss: () => void;
}

/**
 * Draws the reminder that the computer has no connection.
 *
 * The close button measures 24 px, where the Figma draws 22 px, because WCAG 2.2 asks for
 * targets of at least 24 by 24 px (D-1106, D-1117).
 *
 * @param props - The reminder's text, optional action and close handler.
 * @returns A status region.
 */
export function OfflineReminder({ children, action, onDismiss }: OfflineReminderProps): ReactNode {
  return (
    <div className="offline-reminder" role="status">
      <span className="offline-reminder__icon" aria-hidden="true">
        <Glyph name="clock" />
      </span>
      <p className="offline-reminder__text">{children}</p>
      {action === undefined ? null : (
        <ChipButton
          tone={ChipTone.Warning}
          icon={<Glyph name="chevron-right" />}
          onClick={action.onAction}
        >
          {action.label}
        </ChipButton>
      )}
      <button
        type="button"
        className="offline-reminder__close"
        aria-label={COMPONENT_TEXTS.closeNotice}
        onClick={onDismiss}
      >
        <Glyph name="close" />
      </button>
    </div>
  );
}
