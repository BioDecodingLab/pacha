/**
 * The fixed footer of the answer panel: which fields she answered and which are missing, and the
 * acts that end her work on a sequence (Figma frame 379:78662).
 *
 * The acts belong to other flows of UC-02 and to UC-05: saving and moving on (step 3), a doubt
 * (V4), a blank (V6), setting the sequence aside (V11) and handing the batch back. The footer
 * therefore shows each act only when the screen gives its handler, so no button waits for a
 * task that has not come yet.
 */

import type { ReactNode } from 'react';

import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TEXTS } from './texts.ts';

/** The acts of the footer, each with its key where the frame gives one. */
export interface SequenceActions {
  /** Saves her answer and shows the next sequence (UC-02 step 3); key A. */
  readonly onDone?: (() => void) | undefined;
  /** Flags the fields she cannot answer (UC-02 V4); key D. */
  readonly onDoubt?: (() => void) | undefined;
  /** Answers blank, a sequence with no animal (UC-02 V6); key B. */
  readonly onBlank?: (() => void) | undefined;
  /** Sets the sequence aside for the end of the batch (UC-02 V11). */
  readonly onLater?: (() => void) | undefined;
  /** Hands the batch back (UC-05). */
  readonly onHandBack?: (() => void) | undefined;
}

/** The fields of the batch by what she has done, named as the batch names them. */
export interface FieldLine {
  /** The fields she answered, such as «Especie». */
  readonly answered: readonly string[];
  /** The fields still missing, such as «Qué hace». */
  readonly missing: readonly string[];
}

/** What the footer needs. */
export interface SequenceFooterProps extends SequenceActions {
  /** Her fields, once a screen reads their names. */
  readonly fields?: FieldLine | undefined;
}

/** The keys of the footer's acts, as frame 379:78662 writes them. */
export const FOOTER_KEYS = { done: 'A', doubt: 'D', blank: 'B' } as const;

/**
 * Draws the footer with the acts that the screen gives.
 *
 * @returns The footer, or nothing when the screen gives no act and no fields.
 */
export function SequenceFooter({
  fields,
  onDone,
  onDoubt,
  onBlank,
  onLater,
  onHandBack,
}: SequenceFooterProps): ReactNode {
  const pairs = [onDoubt, onBlank].some((act) => act !== undefined);
  const links = [onLater, onHandBack].some((act) => act !== undefined);
  if (fields === undefined && onDone === undefined && !pairs && !links) {
    return null;
  }
  return (
    <footer className="annotate-footer" aria-label={TEXTS.footerLabel}>
      {fields === undefined ? null : <FieldStatus fields={fields} />}
      {onDone === undefined ? null : (
        <Button
          variant={ButtonVariant.Primary}
          size={ButtonSize.Large}
          icon={<Glyph name="check-circle" />}
          shortcut={FOOTER_KEYS.done}
          onClick={onDone}
        >
          {TEXTS.done}
        </Button>
      )}
      {pairs ? (
        <div className="annotate-footer__pair">
          {onDoubt === undefined ? null : (
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="question" />}
              shortcut={FOOTER_KEYS.doubt}
              onClick={onDoubt}
            >
              {TEXTS.doubt}
            </Button>
          )}
          {onBlank === undefined ? null : (
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="prohibit" />}
              shortcut={FOOTER_KEYS.blank}
              onClick={onBlank}
            >
              {TEXTS.blank}
            </Button>
          )}
        </div>
      ) : null}
      {links ? (
        <div className="annotate-footer__links">
          {onLater === undefined ? null : (
            <Button variant={ButtonVariant.Text} icon={<Glyph name="clock" />} onClick={onLater}>
              {TEXTS.later}
            </Button>
          )}
          {onHandBack === undefined ? null : (
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="arrow-u-up-left" />}
              onClick={onHandBack}
            >
              {TEXTS.handBack}
            </Button>
          )}
        </div>
      ) : null}
    </footer>
  );
}

function FieldStatus({ fields }: { readonly fields: FieldLine }): ReactNode {
  return (
    <p className="annotate-footer__fields">
      {fields.answered.length === 0 ? null : (
        <span className="annotate-footer__answered">
          <Glyph name="check-circle" />
          <span className="visually-hidden">{TEXTS.answered}: </span>
          {fields.answered.join(', ')}
        </span>
      )}
      {fields.answered.length > 0 && fields.missing.length > 0 ? (
        <span className="annotate-footer__dot" aria-hidden="true">
          ·
        </span>
      ) : null}
      {fields.missing.length === 0 ? null : (
        <span className="annotate-footer__missing">
          <Glyph name="circle-dashed" />
          {TEXTS.missing(fields.missing.join(', '))}
        </span>
      )}
    </p>
  );
}
