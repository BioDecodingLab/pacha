/**
 * The band that names what blocks her save, such as a field without an answer: Figma frame
 * 305:39864 draws it as the amber band at the foot of the photo (UC-02 E8).
 *
 * The answer area holds the check, and the canvas holds the place that the frame gives the band,
 * so the band is drawn into that place. Where the canvas gives none, as in a test of the panel
 * alone, the band stands where the area is. Below 1024 px the whole screen scrolls, and she
 * presses the act in the footer far below the photo, so the band scrolls into view when it comes.
 */

import { type ReactNode, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';

/** What the band needs. */
export interface CheckNoticeProps {
  /** The sentence that names what blocks the save. */
  readonly text: string;
  /** The place at the foot of the stage where the band belongs, or null where the canvas gives none. */
  readonly slot: HTMLElement | null;
}

/**
 * Draws the band, which a screen reader announces when it appears.
 *
 * @param props - The sentence and the place for the band.
 * @returns The band, in the canvas's place when there is one.
 */
export function CheckNotice({ text, slot }: CheckNoticeProps): ReactNode {
  const place = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    // jsdom draws no layout and has no scrollIntoView, which every browser has.
    // eslint-disable-next-line @typescript-eslint/no-unnecessary-condition -- jsdom lacks the method.
    place.current?.scrollIntoView?.({ block: 'nearest' });
  }, [text]);
  const band = (
    <div ref={place}>
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning-circle" />} role="alert">
        {text}
      </Banner>
    </div>
  );
  return slot === null ? band : createPortal(band, slot);
}
