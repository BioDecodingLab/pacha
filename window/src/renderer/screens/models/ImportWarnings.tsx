/**
 * The warnings of UC-28 E3 and E4 above the buttons of the form, as frame 881:114357 draws them: a
 * licence that keeps the model local, and hardware that this computer lacks.
 *
 * The block takes the focus when it appears, so a screen reader reads it and a second press of
 * Enter does not confirm a warning that she has not read (WCAG 2.2, 3.3.4).
 */

import { type ReactNode, useEffect, useRef } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { ImportWarnings } from './import-model.ts';
import { hardwareText, IMPORT_TEXTS } from './import-texts.ts';

/** What the block shows. */
export interface ImportWarningsBlockProps {
  /** What she must confirm. */
  readonly warnings: ImportWarnings;
  /** The model's name, version and size, which the hardware warning names. */
  readonly label: string;
}

/**
 * Draws one band for each warning.
 *
 * @param props - The warnings and the model's name.
 * @returns The block.
 */
export function ImportWarningsBlock({ warnings, label }: ImportWarningsBlockProps): ReactNode {
  const block = useRef<HTMLDivElement>(null);
  useEffect(() => {
    block.current?.focus();
  }, []);
  return (
    <div
      ref={block}
      className="import-model__warnings"
      tabIndex={-1}
      role="group"
      aria-label={IMPORT_TEXTS.warningsLabel}
    >
      {warnings.restrictions.length === 0 ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
          {IMPORT_TEXTS.licenceWarning}
        </Banner>
      )}
      {warnings.lacking === undefined ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
          {hardwareText(label, warnings.lacking)}
        </Banner>
      )}
    </div>
  );
}
