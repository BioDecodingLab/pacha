/**
 * The failure of a read inside the import dialog: the words that say what failed, and the button
 * that reads again.
 */

import type { ReactNode } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { IMPORT_TEXTS } from './import-texts.ts';

/** What the failure shows and does. */
export interface ReadFailureProps {
  /** What failed and why, in words. */
  readonly message: string;
  /** Reads again. */
  readonly onRetry: () => void;
}

/**
 * Draws the failure as an alert with its retry button.
 *
 * @param props - The words of the failure and the retry.
 * @returns The alert and the button.
 */
export function ReadFailure({ message, onRetry }: ReadFailureProps): ReactNode {
  return (
    <div className="import-model__failure">
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
        {message}
      </Banner>
      <Button
        variant={ButtonVariant.Soft}
        icon={<Glyph name="arrows-clockwise" />}
        onClick={onRetry}
      >
        {IMPORT_TEXTS.retry}
      </Button>
    </div>
  );
}
