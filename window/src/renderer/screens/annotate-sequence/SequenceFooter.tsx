/**
 * The fixed footer of the answer panel: which fields she answered and which are missing, and the
 * acts that end her work on a sequence (Figma frame 379:78662).
 *
 * The acts belong to other flows of UC-02 and to UC-05: saving and moving on (step 3), a doubt
 * (V2 and V4), a blank (V6), setting the sequence aside (V11) and handing the batch back. The
 * footer therefore shows each act only when its handler is given, so no button waits for a task
 * that has not come yet. While a save runs, its button shows a spinner and the other act waits; a save
 * that fails says why above the line of fields, and her answer stays as she left it.
 */

import type { ReactNode } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TEXTS } from './texts.ts';
import type { SaveAct } from './use-save-answer.ts';

/** The acts of the footer, each with its key where the frame gives one. */
export interface SequenceActions {
  /** Saves her answer and shows the next sequence (UC-02 step 3); key A. */
  readonly onDone?: (() => void) | undefined;
  /** Flags the species of the selected animals, which she cannot name (UC-02 V2); key D. */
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
  /** Why the last save failed, in one or two sentences; none while no save has failed. */
  readonly problem?: string | undefined;
  /** The act that is saving now, whose button shows a spinner while the other act waits. */
  readonly saving?: SaveAct | undefined;
  /** Whether «Duda» has nothing to flag now, so its button waits instead of doing nothing. */
  readonly doubtDisabled?: boolean | undefined;
  /** Whether no answer can save yet, while this computer still prepares the sequence. */
  readonly saveDisabled?: boolean | undefined;
  /** Whether «Luego» waits for an act of the card, so a press is never lost. */
  readonly laterDisabled?: boolean | undefined;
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
  problem,
  saving,
  doubtDisabled,
  saveDisabled,
  laterDisabled,
  onDone,
  onDoubt,
  onBlank,
  onLater,
  onHandBack,
}: SequenceFooterProps): ReactNode {
  const pairs = [onDoubt, onBlank].some((act) => act !== undefined);
  const links = [onLater, onHandBack].some((act) => act !== undefined);
  if (fields === undefined && onDone === undefined && !pairs && !links && problem === undefined) {
    return null;
  }
  return (
    <footer className="annotate-footer" aria-label={TEXTS.footerLabel} data-guide="answer">
      {problem === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {problem}
        </Banner>
      )}
      {fields === undefined ? null : <FieldStatus fields={fields} />}
      {onDone === undefined ? null : (
        <Button
          variant={ButtonVariant.Primary}
          size={ButtonSize.Large}
          icon={<Glyph name="check-circle" />}
          shortcut={FOOTER_KEYS.done}
          busy={saving === 'done'}
          disabled={saving === 'blank' || saveDisabled === true}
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
              disabled={doubtDisabled === true || saveDisabled === true}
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
              busy={saving === 'blank'}
              disabled={saving === 'done' || saveDisabled === true}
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
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="clock" />}
              disabled={laterDisabled}
              onClick={onLater}
            >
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
