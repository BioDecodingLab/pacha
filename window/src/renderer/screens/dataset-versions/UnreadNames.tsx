/**
 * The warning that a read of names failed, so that no page blames her role for it (D-955).
 */

import type { ReactNode } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TEXTS } from './texts.ts';
import type { Names } from './version-view.ts';

/**
 * Says that some names could not be read, and why.
 *
 * @param props - The names that a page read.
 * @returns The warning, or nothing when every read answered.
 */
export function UnreadNames({ names }: { readonly names: Names }): ReactNode {
  return names.problem === undefined ? null : (
    <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
      {TEXTS.unreadNames} {names.problem}
    </Banner>
  );
}
