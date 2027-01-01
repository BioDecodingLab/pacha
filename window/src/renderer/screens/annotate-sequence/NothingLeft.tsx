/**
 * What the canvas shows once get_next_sequence gives no sequence: the question that ends the
 * batch, and after it «Lote terminado» (UC-02 V12).
 *
 * The question comes only now, so a sequence that she set aside has come back first (V11).
 * «Revisar mis respuestas» opens the view of her earlier answers (UC-02 V10), which replaces this
 * state, and the question comes again once she goes back. Escape closes the question, as does
 * the button where no answer of hers can be reviewed, and leaves the canvas with the button that
 * asks it again.
 * While a new question reads her counts, the button stays on the canvas, busy, and holds the
 * focus that the question gave up (WCAG 2.2 criterion 2.4.3, D-1106).
 */

import { type ReactNode, useCallback, useRef, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { EndedBatch } from './end-batch.ts';
import { EndedDialog, QuestionDialog } from './EndDialog.tsx';
import { END_TEXTS } from './end-texts.ts';
import { TEXTS } from './texts.ts';
import { useEndFacts } from './use-end-batch.ts';

// Where she stands in the end of her batch. The three states exclude each other, so the question
// and «Lote terminado» never show together, and the button that asks again shows only while she
// reviews or while the next question reads her counts.
type Phase =
  | { readonly kind: 'asking' }
  | { readonly kind: 'reviewing' }
  | { readonly kind: 'ended'; readonly batch: EndedBatch };

/** What the state needs. */
export interface NothingLeftProps {
  /** The person who annotates. */
  readonly annotator: string;
  /** Her assignment on the batch. */
  readonly assignment: string;
  /** Takes her to the choice of her next batch, once hers has ended. */
  readonly onTakeAnother?: (() => void) | undefined;
  /** Takes her to the home, once hers has ended. */
  readonly onHome?: (() => void) | undefined;
  /** Called once she ended her batch, so its completion brings no notice (UC-02 V19). */
  readonly onFinished?: (() => void) | undefined;
  /**
   * Opens the view of her earlier answers, given only when she answered a sequence through this
   * assignment.
   */
  readonly onReview?: (() => void) | undefined;
}

/**
 * Draws the state of a batch with nothing left to answer, and asks whether she ends it.
 *
 * @param props - Her, her assignment and the two ways forward after the end.
 * @returns The empty state, and over it the question or «Lote terminado».
 */
export function NothingLeft({
  annotator,
  assignment,
  onTakeAnother,
  onHome,
  onFinished,
  onReview,
}: NothingLeftProps): ReactNode {
  const [phase, setPhase] = useState<Phase>({ kind: 'asking' });
  const [attempt, setAttempt] = useState(0);
  const asker = useRef<HTMLDivElement>(null);
  const read = useEndFacts(annotator, assignment, attempt);
  // The first question opens by itself, so no control started that read. Every later read starts
  // from this button or from «Volver a intentarlo», and the dialog leaves while it runs.
  const rereading = attempt > 0 && read.kind === 'loading';
  const onEnded = useCallback(
    (batch: EndedBatch) => {
      onFinished?.();
      setPhase({ kind: 'ended', batch });
    },
    [onFinished],
  );
  return (
    <div className="annotate__state">
      <EmptyState
        icon={<Glyph name="check-circle" />}
        title={TEXTS.nothingLeft}
        headingLevel={2}
        action={
          phase.kind === 'reviewing' || rereading ? (
            <div ref={asker} className="end-ask">
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name="list-checks" />}
                busy={rereading}
                onClick={() => {
                  // The counts may have changed since she last looked, so each question reads them.
                  setAttempt((count) => count + 1);
                  setPhase({ kind: 'asking' });
                }}
              >
                {END_TEXTS.askAgain}
              </Button>
            </div>
          ) : undefined
        }
      >
        {null}
      </EmptyState>
      {phase.kind === 'ended' ? (
        <EndedDialog ended={phase.batch} onTakeAnother={onTakeAnother} onHome={onHome} />
      ) : null}
      {phase.kind === 'asking' && (read.kind === 'ready' || read.kind === 'failed') ? (
        <QuestionDialog
          annotator={annotator}
          assignment={assignment}
          read={read}
          onReview={() => {
            if (onReview !== undefined) {
              onReview();
              return;
            }
            setPhase({ kind: 'reviewing' });
          }}
          onDismiss={() => {
            setPhase({ kind: 'reviewing' });
          }}
          onRetry={() => {
            setAttempt((count) => count + 1);
          }}
          onEnded={onEnded}
          onClosed={() => {
            asker.current?.querySelector('button')?.focus();
          }}
        />
      ) : null}
    </div>
  );
}
