/**
 * The bands of the Figma frame «Sistema de diseño · Diálogos y avisos» [78:9970]: a line across
 * the screen that states a fact which holds while the screen is open, such as «62 dudas esperan
 * fuera de un lote de revisión» (D-1117).
 */

import type { ReactNode } from 'react';

import type { NoticeRole } from './Notice.tsx';
import './banner.css';

/** The four colourings of a band, named by what they tell. */
export const BannerTone = {
  /** Pale amber: something waits for the person. */
  Warning: 'warning',
  /** Pale blue: information that asks nothing. */
  Info: 'info',
  /** Pale red: something is missing or failed. */
  Error: 'error',
  /** Pale green: something ended well. */
  Success: 'success',
} as const;

/** One of the four colourings of a band. */
export type BannerTone = (typeof BannerTone)[keyof typeof BannerTone];

/** What a band shows. */
export interface BannerProps {
  /** The colouring, which the icon and the text repeat. */
  readonly tone: BannerTone;
  /** The icon at the start; the text names the meaning. */
  readonly icon: ReactNode;
  /** Whether a screen reader announces the band when it appears. */
  readonly role?: NoticeRole | undefined;
  /** The text of the band, in one sentence. */
  readonly children: ReactNode;
}

/**
 * Draws a band 44 px high with its icon and text.
 *
 * @param props - The colouring, the icon, the role and the text.
 * @returns A block across its container.
 */
export function Banner({ tone, icon, role, children }: BannerProps): ReactNode {
  return (
    <div className={`banner banner--${tone}`} role={role}>
      <span className="banner__icon" aria-hidden="true">
        {icon}
      </span>
      {/* A div, since a screen may pass a title, paragraphs and a list. */}
      <div className="banner__text">{children}</div>
    </div>
  );
}
