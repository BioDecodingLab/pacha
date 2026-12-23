/**
 * The end of a review batch: the question «¿Quieres terminar el lote de revisión?» with her two counts and the
 * card «Tu asignación de revisión quedó Completada» (UC-16 V6; Figma frame 927:139341).
 *
 * The question comes once get_next_doubtful_field gives no field for her assignment. It ends the
 * batch only by her choice (D-448), so the focus starts on «Revisar mis respuestas» and Enter never
 * ends it. «Revisar mis respuestas» takes her back to the last answered field that she saw in this
 * visit, with the pager (V6.2); without such a field it leaves her with the batch and the button
 * that asks again, as the annotation screen does. The card of the ended batch has a button that
 * closes it, so no dialog traps her (WCAG 2.2, criterion 2.1.2). Closing it starts the row
 * «Revisar» again when the screen asks for that, and leaves the plain state otherwise.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useCallback, useRef, useState } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Shell } from '../annotate-sequence/EndDialog.tsx';
import { END_REVIEW_TEXTS, REVIEW_TEXTS } from './review-texts.ts';
import { type EndedReview, type EndFacts, useEndAct, useEndFacts } from './use-review-end.ts';

import '../annotate-sequence/end-batch.css';

// The control that takes the focus when a dialog opens; the shell finds it by this mark.
const FIRST_FOCUS = { 'data-first-focus': '' } as const;

function Counts({ facts }: { readonly facts: EndFacts }): ReactNode {
  return (
    <ul className="end-counts" aria-label={END_REVIEW_TEXTS.countsLabel}>
      <li className="end-count">
        <span className="end-count__number">{facts.answered}</span>
        <span className="end-count__label">{END_REVIEW_TEXTS.answered(facts.answered)}</span>
      </li>
      <li className="end-count">
        <span className="end-count__number">{facts.escalated}</span>
        <span className="end-count__label">{END_REVIEW_TEXTS.escalated(facts.escalated)}</span>
      </li>
    </ul>
  );
}

/** What the screen of an empty review needs. */
export interface ReviewEndProps {
  /** The person who reviews. */
  readonly member: string;
  /**
   * Her assignment, or undefined when she saw no field of a batch and the screen was given none,
   * so nothing can end.
   */
  readonly assignment: string | undefined;
  /** Takes her to the home once she ended her batch; the button shows only when this is given. */
  readonly onHome?: (() => void) | undefined;
  /**
   * Takes her back to the last answered field that she saw in this visit, or undefined when she
   * saw none. A field that she answered earlier counts once she reaches it with the arrows, since
   * it then opens with its reveal.
   */
  readonly onLook?: (() => void) | undefined;
  /** Called when she closes the card of the ended batch, so the screen can start again. */
  readonly onCardClosed?: (() => void) | undefined;
}

/**
 * Draws what stands in place of the canvas when no doubtful field is left: the question at once,
 * then the plain state with the button that asks it again.
 *
 * @param props - Her, her assignment, the way home, the way back to her answers and what
 *   closing the ended card does.
 * @returns The state and its dialog.
 */
export function ReviewEnd({
  member,
  assignment,
  onHome,
  onLook,
  onCardClosed,
}: ReviewEndProps): ReactNode {
  if (assignment === undefined) {
    return (
      <div className="annotate__state" role="status">
        <p>{REVIEW_TEXTS.nothingLeft}</p>
      </div>
    );
  }
  return (
    <ReviewEndOf
      member={member}
      assignment={assignment}
      onHome={onHome}
      onLook={onLook}
      onCardClosed={onCardClosed}
    />
  );
}

// Where she stands in the end of her batch. The states exclude each other, so the question and the
// ended card never show together, and the button that asks again shows only while she reviews or
// while the next question reads her counts. `finished` is the plain state after she closed the
// ended card: nothing is left to ask.
type Phase =
  | { readonly kind: 'asking' }
  | { readonly kind: 'reviewing' }
  | { readonly kind: 'ended'; readonly ended: EndedReview }
  | { readonly kind: 'finished'; readonly ended: EndedReview };

function ReviewEndOf({
  member,
  assignment,
  onHome,
  onLook,
  onCardClosed,
}: {
  readonly member: string;
  readonly assignment: string;
  readonly onHome: (() => void) | undefined;
  readonly onLook: (() => void) | undefined;
  readonly onCardClosed: (() => void) | undefined;
}): ReactNode {
  const [phase, setPhase] = useState<Phase>({ kind: 'asking' });
  const [attempt, setAttempt] = useState(0);
  const asker = useRef<HTMLDivElement>(null);
  const settled = useRef<HTMLDivElement>(null);
  const read = useEndFacts(member, assignment, attempt);
  // The first question opens by itself, so no control started that read. Every later read starts
  // from this button or from «Volver a intentarlo», and the dialog leaves while it runs.
  const rereading = attempt > 0 && read.kind === 'loading';
  const onEnded = useCallback((ended: EndedReview) => {
    setPhase({ kind: 'ended', ended });
  }, []);
  const { state, end } = useEndAct(
    member,
    assignment,
    read.kind === 'ready' ? read.facts : undefined,
    onEnded,
  );
  const ending = state.kind === 'ending';
  // «Revisar mis respuestas» and Escape both leave the question without ending: she goes back to
  // the last answered field that she saw in this visit, or to the plain state when she saw none.
  const review = (): void => {
    if (onLook === undefined) {
      setPhase({ kind: 'reviewing' });
    } else {
      onLook();
    }
  };
  let title: string = REVIEW_TEXTS.nothingLeft;
  if (phase.kind === 'finished') {
    title = END_REVIEW_TEXTS.finished(phase.ended.facts.code);
  } else if (read.kind === 'closed') {
    title = END_REVIEW_TEXTS.closedAssignment;
  }
  return (
    <div ref={settled} className="annotate__state" tabIndex={-1}>
      <EmptyState
        icon={<Glyph name="check-circle" />}
        title={title}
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
                {END_REVIEW_TEXTS.end}
              </Button>
            </div>
          ) : undefined
        }
      >
        {null}
      </EmptyState>
      {phase.kind === 'ended' ? (
        <EndedDialog
          ended={phase.ended}
          onHome={onHome}
          onClose={() => {
            setPhase({ kind: 'finished', ended: phase.ended });
            onCardClosed?.();
          }}
          onClosed={() => {
            settled.current?.focus();
          }}
        />
      ) : null}
      {phase.kind === 'asking' && (read.kind === 'ready' || read.kind === 'failed') ? (
        <Shell
          icon="list-checks"
          title={END_REVIEW_TEXTS.question}
          onOpenChange={(open) => {
            if (!open && !ending) {
              review();
            }
          }}
          onClosed={() => {
            asker.current?.querySelector('button')?.focus();
          }}
        >
          {read.kind === 'ready' ? (
            <>
              <Dialog.Description className="end-dialog__text">
                {END_REVIEW_TEXTS.hint}
              </Dialog.Description>
              <Counts facts={read.facts} />
              <p className="end-dialog__text">
                {END_REVIEW_TEXTS.summary(
                  read.facts.answered + read.facts.escalated,
                  read.facts.code,
                )}{' '}
                {END_REVIEW_TEXTS.consequence}
              </p>
            </>
          ) : (
            <Dialog.Description className="end-dialog__text">{read.message}</Dialog.Description>
          )}
          {state.kind === 'failed' ? (
            <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
              {state.message}
            </Banner>
          ) : null}
          <ActionBar placement={ActionBarPlacement.Bare}>
            {read.kind === 'ready' ? (
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="check-circle" />}
                busy={ending}
                onClick={end}
              >
                {END_REVIEW_TEXTS.end}
              </Button>
            ) : (
              <Button
                variant={ButtonVariant.Soft}
                onClick={() => {
                  setAttempt((count) => count + 1);
                }}
              >
                {END_REVIEW_TEXTS.retry}
              </Button>
            )}
            <Button
              {...FIRST_FOCUS}
              variant={ButtonVariant.Primary}
              icon={<Glyph name="arrow-counter-clockwise" />}
              disabled={ending}
              onClick={review}
            >
              {END_REVIEW_TEXTS.review}
            </Button>
          </ActionBar>
        </Shell>
      ) : null}
    </div>
  );
}

function EndedDialog({
  ended,
  onHome,
  onClose,
  onClosed,
}: {
  readonly ended: EndedReview;
  readonly onHome: (() => void) | undefined;
  readonly onClose: () => void;
  readonly onClosed: () => void;
}): ReactNode {
  // The first control takes the focus: «Volver al inicio» when it exists, and «Cerrar» otherwise.
  const homeFirst = onHome !== undefined;
  return (
    <Shell
      icon="seal-check"
      title={ended.completed ? END_REVIEW_TEXTS.completedTitle : END_REVIEW_TEXTS.endedTitle}
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
      onClosed={onClosed}
    >
      <Counts facts={ended.facts} />
      <Dialog.Description className="end-dialog__text">
        {END_REVIEW_TEXTS.finished(ended.facts.code)} {END_REVIEW_TEXTS.freed}
      </Dialog.Description>
      <ActionBar placement={ActionBarPlacement.Bare}>
        {onHome === undefined ? null : (
          <Button {...FIRST_FOCUS} variant={ButtonVariant.Primary} onClick={onHome}>
            {END_REVIEW_TEXTS.home}
          </Button>
        )}
        <Button
          {...(homeFirst ? {} : FIRST_FOCUS)}
          variant={homeFirst ? ButtonVariant.Soft : ButtonVariant.Primary}
          onClick={onClose}
        >
          {END_REVIEW_TEXTS.close}
        </Button>
      </ActionBar>
    </Shell>
  );
}
