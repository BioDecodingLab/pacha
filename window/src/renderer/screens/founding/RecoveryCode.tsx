/**
 * The founder's recovery code on the ready card, and the page that «Imprimir el código» gives
 * her to keep on paper (UC-46 main.4, D-1004).
 *
 * The window draws the page from the card itself and writes the code to no file and no log. A
 * print style in `founding.css` leaves this block alone on the paper.
 */

import { type ReactNode, useId } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FOUNDING_TEXTS } from './texts.ts';

/** What the code and its page carry. */
export interface RecoveryCodeProps {
  /** The spare key in the form that she writes down. The core gives it once (D-1004). */
  readonly code: string;
  /** The page names the organisation and the founder, so that she can tell it from others. */
  readonly organisationName: string;
  readonly founderName: string;
}

/**
 * Draws the code beside the button that prints it.
 *
 * @param props - The code and the two names of its page.
 * @returns The block.
 */
export function RecoveryCode({
  code,
  organisationName,
  founderName,
}: RecoveryCodeProps): ReactNode {
  const texts = FOUNDING_TEXTS.ready;
  const labelId = useId();
  return (
    <div className="founding__code">
      <div className="founding__code-text founding__print-page">
        <p className="founding__print-only">{organisationName}</p>
        <p className="founding__print-only">{founderName}</p>
        <p id={labelId} className="founding__subheading">
          {texts.recoveryCode}
        </p>
        <code className="founding__code-value" aria-labelledby={labelId}>
          {code}
        </code>
        <p className="founding__hint founding__screen-only">{texts.recoveryCodeNote}</p>
        <p className="founding__print-only">{texts.recoveryUse}</p>
      </div>
      <Button
        variant={ButtonVariant.Soft}
        onClick={() => {
          window.print();
        }}
      >
        {texts.printCode}
      </Button>
    </div>
  );
}
