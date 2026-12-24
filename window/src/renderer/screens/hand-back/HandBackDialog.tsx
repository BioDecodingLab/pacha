/**
 * The dialog «Devolver» of a batch (UC-05): what the hand-back keeps and loses, the reason, and
 * what follows. The screen under it, the canvas, stays as she left it until she hands back.
 *
 * Frames «Devolver el lote (UC-05)» [51:2697], «Lote devuelto (UC-05 paso 4)» [545:92357], «Tu
 * asignación ya está cerrada» [737:100828] and the cards of V1, E1 and E3 [398:88234].
 */
import { RadioGroup } from 'radix-ui';
import { type ReactNode, useEffect, useId, useRef, useState } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import '../../components/choice-chips.css';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import {
  type BatchKindShown,
  closingSentence,
  type ClosingView,
  freedWords,
  type HandBackPreview,
  lossOf,
  type OpenWork,
} from './hand-back-view.ts';
import { type HandBackReason, REASON_TEXTS, STATE_TEXTS, TEXTS, TIME_RAN_OUT } from './texts.ts';
import { type HandBackFlow, type HandBackResult, type Step, useHandBack } from './use-hand-back.ts';
import './hand-back.css';

/** What the dialog needs from the screen that opens it. */
export interface HandBackDialogProps {
  /** The person who holds the assignment. */
  readonly holder: string;
  /** Her assignment. */
  readonly assignment: string;
  /** The batch's code, or undefined when the screen does not know it. */
  readonly code: string | undefined;
  /** Whether the batch is of sequences to annotate or of doubtful fields to review. */
  readonly kind: BatchKindShown;
  /** What the screen under the dialog holds open. */
  readonly open: OpenWork;
  /**
   * Closes the dialog and leaves the canvas as it was: she goes on with the batch (UC-05 V3, V1,
   * E1), or her hand-back has not arrived yet.
   */
  readonly onWithdraw: () => void;
  /** Leaves the batch once the assignment has closed. */
  readonly onLeave: () => void;
  /**
   * Whether she may choose another batch next. A specialist named on a review batch takes none,
   * so her dialog ends with «Entendido» (D-413).
   */
  readonly mayChoose?: boolean | undefined;
}

interface StepViewProps {
  readonly step: Step;
  readonly flow: HandBackFlow;
  readonly props: HandBackDialogProps;
}

/**
 * Draws the hand-back of one assignment over the screen that opened it.
 *
 * @param props - Whose assignment, what she holds open and the ways out.
 * @returns The dialog.
 */
export function HandBackDialog(props: HandBackDialogProps): ReactNode {
  const flow = useHandBack(props.holder, props.assignment);
  const { step } = flow;
  const { title, description } = headOf(step, props);
  const close = (): void => {
    if (step.kind === 'form' && step.sending) {
      return;
    }
    // A closed assignment, by her own hand-back or another way, leaves nothing under the dialog to
    // work on, and PACHA would refuse her next answer (UC-05 E2).
    if (step.kind === 'done' || step.kind === 'closed') {
      props.onLeave();
      return;
    }
    props.onWithdraw();
  };
  // Frame 737:100828 draws the closed assignment with no tile.
  return (
    <FrameDialog
      onClose={close}
      title={title}
      description={description}
      icon={step.kind === 'closed' ? undefined : <Glyph name="arrow-u-up-left" />}
    >
      <div className={`hand-back${LOOKS[step.kind] ?? ''}`}>
        <StepView step={step} flow={flow} props={props} />
      </div>
    </FrameDialog>
  );
}

// The result of frame 545:92357 and the closed assignment of frame 737:100828 have their own
// width and gap (D-1117).
const LOOKS: Partial<Record<Step['kind'], string>> = {
  done: ' hand-back--done',
  closed: ' hand-back--closed',
};

function headOf(step: Step, props: HandBackDialogProps) {
  const review = props.kind === 'review';
  switch (step.kind) {
    case 'reading':
    case 'read-failed':
    case 'form':
      return {
        title: TEXTS.title(props.code),
        description: review ? TEXTS.reviewOffer : TEXTS.annotationOffer,
      };
    case 'offline':
      return { title: TEXTS.offlineTitle, description: TEXTS.offlineText };
    case 'waiting':
      return { title: TEXTS.waitingTitle, description: TEXTS.waitingText };
    case 'complete':
      return { title: TEXTS.completeTitle, description: TEXTS.completeText };
    // Frames 737:100828 and 545:92357 write their sentences in the body, under no line of the
    // head, so these two steps give the head a title alone.
    case 'closed':
      return { title: TEXTS.closedTitle, description: '' };
    case 'done':
      return { title: TEXTS.doneTitle(props.code), description: '' };
  }
}

function doneText(result: HandBackResult, kind: BatchKindShown): string {
  const on = result.batch_on_offer;
  let offer: string;
  if (kind === 'review') {
    offer = on ? TEXTS.reviewOn : TEXTS.reviewOff;
  } else {
    offer = on ? TEXTS.annotationOn : TEXTS.annotationOff;
  }
  return `${offer} ${TEXTS.mediaGone(freedWords(result.space_freed))}`;
}

function StepView({ step, flow, props }: StepViewProps): ReactNode {
  // The button that she pressed leaves with the step, so the next step's main button takes the
  // focus (WCAG 2.2, criterion 2.4.3).
  const main = useRef<HTMLButtonElement>(null);
  const ends = ['offline', 'waiting', 'complete', 'closed', 'done'].includes(step.kind);
  useEffect(() => {
    if (ends) {
      main.current?.focus();
    }
  }, [ends]);
  switch (step.kind) {
    case 'reading':
      return (
        <>
          <p role="status" className="hand-back__text">
            {TEXTS.reading}
          </p>
          <Actions>
            <Button variant={ButtonVariant.Primary} onClick={props.onWithdraw}>
              {TEXTS.keep}
            </Button>
          </Actions>
        </>
      );
    case 'read-failed':
      return (
        <>
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
            {TEXTS.readFailed}
          </Banner>
          <Actions>
            <Button variant={ButtonVariant.Soft} onClick={flow.retry}>
              {TEXTS.retry}
            </Button>
            <Button variant={ButtonVariant.Primary} onClick={props.onWithdraw}>
              {TEXTS.keep}
            </Button>
          </Actions>
        </>
      );
    case 'form':
      return <Form step={step} send={flow.send} props={props} />;
    case 'offline':
    case 'waiting':
    case 'complete':
      return (
        <Actions>
          <Button ref={main} variant={ButtonVariant.Primary} onClick={props.onWithdraw}>
            {TEXTS.understood}
          </Button>
        </Actions>
      );
    case 'closed':
      return (
        <>
          <ClosedNotice code={props.code} closing={step.closing} />
          {props.mayChoose === false ? null : <p className="hand-back__text">{TEXTS.closedText}</p>}
          <Actions>
            <Button
              ref={props.mayChoose === false ? main : undefined}
              variant={props.mayChoose === false ? ButtonVariant.Primary : ButtonVariant.Soft}
              onClick={props.onLeave}
            >
              {TEXTS.understood}
            </Button>
            {props.mayChoose === false ? null : (
              <Button ref={main} variant={ButtonVariant.Primary} onClick={props.onLeave}>
                {TEXTS.seeBatches}
              </Button>
            )}
          </Actions>
        </>
      );
    case 'done':
      return (
        <Done step={step} kind={props.kind}>
          <Button
            ref={main}
            variant={ButtonVariant.Primary}
            icon={props.mayChoose === false ? undefined : <Glyph name="hand-grabbing" />}
            onClick={props.onLeave}
          >
            {props.mayChoose === false ? TEXTS.understood : TEXTS.chooseAnother}
          </Button>
        </Done>
      );
  }
}

function Actions({ children }: { readonly children: ReactNode }): ReactNode {
  return <div className="hand-back__actions">{children}</div>;
}

// Frame 737:100828 draws its own box: regular text with the batch code and the state in bold.
function ClosedNotice({
  code,
  closing,
}: {
  readonly code: string | undefined;
  readonly closing: ClosingView | undefined;
}): ReactNode {
  return (
    <div className="hand-back__closed" role="status">
      <Glyph name="info" />
      <p>
        {closing === undefined
          ? TEXTS.closedUnknown
          : closingSentence(code, closing).map((piece) =>
              piece.bold ? <strong key={piece.text}>{piece.text}</strong> : piece.text,
            )}
      </p>
    </div>
  );
}

function Done({
  step,
  kind,
  children,
}: {
  readonly step: Extract<Step, { kind: 'done' }>;
  readonly kind: BatchKindShown;
  readonly children: ReactNode;
}): ReactNode {
  const annotation = kind === 'annotation';
  return (
    <>
      <dl className="hand-back__figures">
        <div className="hand-back__figure">
          <dt>{TEXTS.keptFigure}</dt>
          <dd>{String(step.answered)}</dd>
        </div>
        <div className="hand-back__figure">
          <dt>{TEXTS.closedFigure}</dt>
          <dd>{STATE_TEXTS['Handed back']}</dd>
        </div>
      </dl>
      <p role="status" className="hand-back__text">
        {doneText(step.result, kind)}
      </p>
      {annotation && step.reason === 'a problem with the media' ? (
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
          {TEXTS.mediaProblem}
        </Notice>
      ) : null}
      {annotation && step.reason === 'too hard' ? (
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
          {TEXTS.tooHard}
        </Notice>
      ) : null}
      <Actions>{children}</Actions>
    </>
  );
}

function KeptAndLost({
  kind,
  preview,
  open,
  onWithdraw,
}: {
  readonly kind: BatchKindShown;
  readonly preview: HandBackPreview;
  readonly open: OpenWork;
  readonly onWithdraw: () => void;
}): ReactNode {
  const loss = lossOf(kind, preview, open);
  return (
    <div className="hand-back__boxes">
      <section className="hand-back__box hand-back__box--kept">
        <h3 className="hand-back__label">
          <Glyph name="check-circle" />
          {TEXTS.kept}
        </h3>
        <p className="hand-back__count">{TEXTS.keptCount(preview.answered)}</p>
        <p className="hand-back__small">
          {kind === 'review' ? TEXTS.keptReview : TEXTS.keptAnnotation}
        </p>
      </section>
      <section className="hand-back__box hand-back__box--lost">
        <h3 className="hand-back__label">
          <Glyph name="x-circle" />
          {TEXTS.lost}
        </h3>
        <p className="hand-back__strong">{loss.summary}</p>
        {loss.detail === null ? null : <p className="hand-back__small">{loss.detail}</p>}
        {loss.finishFirst === null ? null : (
          <span className="hand-back__finish">
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="arrow-right" />}
              onClick={onWithdraw}
            >
              {loss.finishFirst}
            </Button>
          </span>
        )}
      </section>
    </div>
  );
}

function Form({
  step,
  send,
  props,
}: {
  readonly step: Extract<Step, { kind: 'form' }>;
  readonly send: HandBackFlow['send'];
  readonly props: HandBackDialogProps;
}): ReactNode {
  const [reason, setReason] = useState<HandBackReason | undefined>(undefined);
  const [note, setNote] = useState('');
  const id = useId();
  // Only PACHA gives «her time ran out», when it hands a specialist's assignment back (D-511).
  const reasons = step.preview.reasons.filter((each) => each !== TIME_RAN_OUT);
  return (
    <>
      <KeptAndLost
        kind={props.kind}
        preview={step.preview}
        open={props.open}
        onWithdraw={props.onWithdraw}
      />
      <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
        {step.preview.outbox_warning ? `${TEXTS.outboxWaiting} ` : null}
        {TEXTS.outboxWarning}
      </Notice>
      <div className="hand-back__reason">
        <p className="hand-back__question" id={`${id}-question`}>
          {TEXTS.question}
        </p>
        <RadioGroup.Root
          className="choice-chips"
          aria-labelledby={`${id}-question`}
          value={reason ?? ''}
          onValueChange={(value) => {
            setReason(reasons.find((each) => each === value));
          }}
        >
          {reasons.map((each) => (
            <RadioGroup.Item key={each} value={each} className="choice-chip">
              {REASON_TEXTS[each]}
            </RadioGroup.Item>
          ))}
        </RadioGroup.Root>
        <div className="hand-back__field">
          <label className="hand-back__question" htmlFor={`${id}-note`}>
            {TEXTS.note}
          </label>
          <textarea
            id={`${id}-note`}
            className="hand-back__note"
            rows={3}
            value={note}
            onChange={(event) => {
              setNote(event.target.value);
            }}
          />
        </div>
      </div>
      {step.problem === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {step.problem}
        </Banner>
      )}
      <p role="status" className="hand-back__text">
        {step.sending ? TEXTS.sending : null}
      </p>
      <Actions>
        <span className="hand-back__quit">
          <Button
            variant={ButtonVariant.Soft}
            busy={step.sending}
            onClick={() => {
              send(reason, note);
            }}
          >
            {TEXTS.handBack}
          </Button>
        </span>
        <Button variant={ButtonVariant.Primary} onClick={props.onWithdraw} disabled={step.sending}>
          {TEXTS.keep}
        </Button>
      </Actions>
    </>
  );
}
