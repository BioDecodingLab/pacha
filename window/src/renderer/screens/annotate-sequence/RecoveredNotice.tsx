/**
 * The line that says that PACHA recovered her unsaved work, at the foot of the stage, as frame
 * 183:16443 draws it (UC-02 E2).
 */

import type { ReactNode } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TEXTS } from './texts.ts';

/**
 * Draws the line, which a screen reader reads out without taking the focus.
 *
 * @returns The line.
 */
export function RecoveredNotice(): ReactNode {
  return (
    <Banner tone={BannerTone.Warning} icon={<Glyph name="warning-circle" />} role="status">
      {TEXTS.recovered}
    </Banner>
  );
}
