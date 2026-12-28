/**
 * The dialog «Escalar a otra experta» (frame 50:2908, UC-19): the person, the doubt, and what
 * the core said of the escalation.
 */
import { type ReactNode, useEffect, useId, useRef } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { Switch } from '../../components/Switch.tsx';
import { EscalationBand } from './EscalationBand.tsx';
import { holderOptions, NOBODY, refusalLines } from './escalation-view.ts';
import { ESCALATE_TEXTS } from './texts.ts';
import {
  type Escalation,
  type EscalationArgs,
  type EscalationStep,
  type ReturningField,
  useEscalation,
} from './use-escalation.ts';

import './escalation.css';

export interface EscalateDialogProps extends EscalationArgs {
  /** She closed the dialog with nothing recorded (UC-19 V3). */
  readonly onWithdraw: () => void;
  /** The field left her work, by her escalation or before it (UC-19 E4). */
  readonly onLeft: () => void;
}

/**
 * Draws the dialog of an escalation.
 *
 * @param props - The expert, the field, the sequence's other doubtful fields and the two ways
 *   out.
 * @returns The dialog.
 */
export function EscalateDialog({ onWithdraw, onLeft, ...args }: EscalateDialogProps): ReactNode {
  const escalation = useEscalation(args);
  const { step } = escalation;
  const gone = step.kind === 'done' || step.kind === 'lost';
  const titles = {
    form: ESCALATE_TEXTS.title,
    sender: ESCALATE_TEXTS.senderTitle,
    done: ESCALATE_TEXTS.doneTitle,
    lost: ESCALATE_TEXTS.lostTitle,
  };
  return (
    <FrameDialog
      title={titles[step.kind]}
      description={descriptionOf(step)}
      icon={<Glyph name="arrow-right" />}
      iconTone="blue"
      // While the core works, closing would hide an escalation that may still be recorded.
      onClose={gone ? onLeft : escalation.busy ? () => undefined : onWithdraw}
    >
      {step.kind === 'form' ? (
        <Form
          escalation={escalation}
          others={args.others.length}
          answered={args.answered}
          onCancel={onWithdraw}
        />
      ) : null}
      {step.kind === 'sender' ? (
        <Step
          actions={
            <>
              <Button variant={ButtonVariant.Soft} onClick={escalation.back}>
                {ESCALATE_TEXTS.chooseAnother}
              </Button>
              <Button
                variant={ButtonVariant.Primary}
                disabled={escalation.busy}
                onClick={escalation.sendAnyway}
              >
                {ESCALATE_TEXTS.sendAnyway}
              </Button>
            </>
          }
        >
          {step.returning.map((one) => (
            <History key={one.field} returning={one} />
          ))}
        </Step>
      ) : null}
      {step.kind === 'done' || step.kind === 'lost' ? (
        <Step
          actions={
            <Button variant={ButtonVariant.Primary} onClick={onLeft}>
              {ESCALATE_TEXTS.done}
            </Button>
          }
        >
          <div role="status">
            <ul className="escalation__lines">
              {/* Two animals have fields of the same name, so two lines can read alike. */}
              {step.lines.map((line, index) => (
                <li key={index}>{line}</li>
              ))}
            </ul>
          </div>
        </Step>
      ) : null}
    </FrameDialog>
  );
}

function descriptionOf(step: EscalationStep): string {
  switch (step.kind) {
    case 'form':
      return ESCALATE_TEXTS.description;
    case 'sender':
      return ESCALATE_TEXTS.senderText(
        step.name,
        step.returning.map((one) => one.label),
      );
    case 'done':
      return ESCALATE_TEXTS.doneText;
    case 'lost':
      return ESCALATE_TEXTS.lostText;
  }
}

function History({ returning }: { readonly returning: ReturningField }): ReactNode {
  return (
    <>
      <h3 className="escalation__subtitle">{ESCALATE_TEXTS.historyOf(returning.label)}</h3>
      <ul className="escalation__lines">
        {returning.history.map((one) => (
          <li key={`${one.escalated_at}/${one.holder}`}>
            <p>
              {ESCALATE_TEXTS.historyLine(
                one.assigned_by,
                one.holder,
                new Date(one.escalated_at).toLocaleDateString('es-EC', { dateStyle: 'medium' }),
              )}
            </p>
            {one.doubt.text === null ? null : <q>{one.doubt.text}</q>}
          </li>
        ))}
      </ul>
    </>
  );
}

// A step that replaces the form gives the focus to its first button, because the button that had
// it is gone. In the warning of E3 that button is the one that sends nothing.
function Step({
  children,
  actions,
}: {
  readonly children: ReactNode;
  readonly actions: ReactNode;
}): ReactNode {
  const step = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    step.current?.querySelector('button')?.focus();
  }, []);
  return (
    <div ref={step} className="escalation">
      {children}
      <div className="escalation__actions">{actions}</div>
    </div>
  );
}

function Form({
  escalation,
  others,
  answered,
  onCancel,
}: {
  readonly escalation: Escalation;
  readonly others: number;
  readonly answered: boolean;
  readonly onCancel: () => void;
}): ReactNode {
  const { candidates, holder, refused, fields } = escalation;
  const wordsId = useId();
  const hintId = useId();
  const found = candidates.kind === 'ready' ? holderOptions(candidates.value) : [];
  // A person who can no longer receive the field leaves the candidates; her row stays, so the
  // select still shows whom the refusal below it names (UC-19 E1).
  const kept =
    holder === undefined || holder.value === NOBODY || found.some((o) => o.value === holder.value)
      ? []
      : [{ value: holder.value, label: holder.name }];
  const lines =
    holder === undefined
      ? []
      : refusalLines(
          refused,
          fields.length,
          holder.name,
          found.filter((o) => o.value !== holder.value).map((o) => o.label),
          escalation.fieldName,
        );
  const blocked = refused.length >= fields.length;
  return (
    <div className="escalation">
      {candidates.kind === 'loading' ? (
        <p className="escalation__note" role="status">
          {ESCALATE_TEXTS.reading}
        </p>
      ) : null}
      {candidates.kind === 'failed' ? (
        <div className="escalation__failed">
          <p role="alert">{candidates.message}</p>
          <Button variant={ButtonVariant.Secondary} onClick={escalation.retry}>
            {ESCALATE_TEXTS.retry}
          </Button>
        </div>
      ) : null}
      <SelectField
        label={ESCALATE_TEXTS.holder}
        placeholder={ESCALATE_TEXTS.holderPlaceholder}
        options={[...found, ...kept, { value: NOBODY, label: ESCALATE_TEXTS.nobody }]}
        value={holder?.value}
        onValueChange={escalation.choose}
        disabled={candidates.kind !== 'ready'}
      />
      {/* The frame puts a refusal right under the box, and the hint under it, where
          SelectField's own hint sits beside the label. */}
      {candidates.kind === 'ready' && found.length === 0 ? (
        <EscalationBand glyph="warning" role="status">
          <p>{ESCALATE_TEXTS.noCandidate(fields.length, answered)}</p>
        </EscalationBand>
      ) : null}
      {lines.length === 0 ? null : (
        <EscalationBand glyph="warning" role="alert">
          {lines.map((line, index) => (
            <p key={index}>{line}</p>
          ))}
        </EscalationBand>
      )}
      {escalation.refusalsProblem === undefined ? null : (
        <EscalationBand glyph="warning" role="alert">
          <p>{escalation.refusalsProblem}</p>
        </EscalationBand>
      )}
      <p className="escalation__note">{ESCALATE_TEXTS.nobodyHint}</p>
      <div className="escalation__message">
        <label className="field__label" htmlFor={wordsId}>
          {ESCALATE_TEXTS.message}
        </label>
        <textarea
          id={wordsId}
          className="field__box"
          rows={4}
          aria-describedby={hintId}
          value={escalation.words}
          onChange={(event) => {
            escalation.write(event.target.value);
          }}
        />
        <p id={hintId} className="escalation__note">
          {ESCALATE_TEXTS.messageHint}
        </p>
      </div>
      {others === 0 ? null : (
        <Switch
          label={ESCALATE_TEXTS.others(others)}
          checked={escalation.all}
          onCheckedChange={escalation.chooseAll}
        />
      )}
      {escalation.problem === undefined ? null : (
        <EscalationBand
          glyph={escalation.problem === ESCALATE_TEXTS.offline ? 'wifi-slash' : 'warning'}
          role="alert"
        >
          <p>{escalation.problem}</p>
        </EscalationBand>
      )}
      <div className="escalation__actions">
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="close" />}
          disabled={escalation.busy}
          onClick={onCancel}
        >
          {ESCALATE_TEXTS.cancel}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="arrow-right" />}
          disabled={
            holder === undefined || escalation.words.trim() === '' || blocked || escalation.busy
          }
          onClick={escalation.send}
        >
          {escalation.busy ? ESCALATE_TEXTS.sending : ESCALATE_TEXTS.send}
        </Button>
      </div>
    </div>
  );
}
