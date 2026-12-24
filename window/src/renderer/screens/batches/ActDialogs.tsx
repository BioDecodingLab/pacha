/**
 * The dialogs that delete, cancel, free and discard a batch (frames 61:6046, 61:6076, 573:93083
 * and 578:93289; UC-06 V2, V6, V8 and V10).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type SyntheticEvent, useId, useState } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { useLoaded } from '../../api/loaded.ts';
import type { components } from '../../../shared/api/schema.ts';
import { type LateAnswer, namesOf } from './follow-view.ts';
import { ACTS } from './follow-texts.ts';

type Schemas = components['schemas'];

/** Sends an act to the core: the words of its failure, or nothing once it arrived. */
export type SendAct = () => Promise<string | undefined>;

/** What every dialog of an act takes. */
export interface ActDialogProps {
  readonly batch: Schemas['BatchSummary'];
  readonly onClose: () => void;
  /** The control that opened the dialog, which takes the focus back (WCAG 2.2, 2.4.3). */
  readonly opener: HTMLElement | null;
}

interface ActShellProps extends Pick<ActDialogProps, 'onClose' | 'opener'> {
  /** The glyph of the act in the title's square. */
  readonly icon: GlyphName;
  /** The glyph of the button that confirms, when it differs from the title's. */
  readonly confirmIcon?: GlyphName | undefined;
  readonly title: string;
  readonly description: string;
  readonly confirmLabel: string;
  readonly confirmDisabled?: boolean | undefined;
  readonly send: SendAct;
  readonly children?: ReactNode;
}

// The frame draws the danger button first and «Volver» second, in amber, so that leaving stands
// out from the act that cannot be undone.
function ActShell(props: ActShellProps): ReactNode {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();
  const submit = (event: SyntheticEvent): void => {
    event.preventDefault();
    if (props.confirmDisabled === true) {
      return;
    }
    setBusy(true);
    setFailure(undefined);
    void props.send().then((problem) => {
      setBusy(false);
      setFailure(problem);
    });
  };
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !busy) {
          props.onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog dialog--danger"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              props.opener?.focus();
            }}
          >
            <form className="dialog__form" onSubmit={submit}>
              <div className="dialog__head">
                <span className="dialog__icon" aria-hidden="true">
                  <Glyph name={props.icon} />
                </span>
                <div className="dialog__texts">
                  <Dialog.Title className="dialog__title">{props.title}</Dialog.Title>
                  <Dialog.Description className="dialog__description">
                    {props.description}
                  </Dialog.Description>
                </div>
              </div>
              {props.children}
              {failure === undefined ? null : (
                <p className="follow-problem" role="alert">
                  <Glyph name="warning" />
                  {failure}
                </p>
              )}
              <div className="follow-actions">
                <Button
                  type="submit"
                  variant={ButtonVariant.Danger}
                  icon={<Glyph name={props.confirmIcon ?? props.icon} />}
                  busy={busy}
                  disabled={props.confirmDisabled === true}
                >
                  {props.confirmLabel}
                </Button>
                <Dialog.Close asChild>
                  <Button variant={ButtonVariant.Primary} icon={<Glyph name="arrow-left" />}>
                    {ACTS.back}
                  </Button>
                </Dialog.Close>
              </div>
            </form>
            <Dialog.Close className="dialog__close" aria-label={ACTS.back}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** One choice of a question of a dialog. */
interface Choice<T extends string> {
  readonly value: T;
  readonly name: string;
  readonly meaning: string;
}

function Question<T extends string>({
  legend,
  choices,
  chosen,
  onChoose,
}: {
  readonly legend: string;
  readonly choices: readonly Choice<T>[];
  readonly chosen: T;
  readonly onChoose: (value: T) => void;
}): ReactNode {
  const name = useId();
  return (
    <fieldset className="follow-question">
      <legend>{legend}</legend>
      {choices.map((choice) => (
        <label key={choice.value}>
          <input
            type="radio"
            name={name}
            checked={chosen === choice.value}
            onChange={() => {
              onChoose(choice.value);
            }}
          />
          <span>
            <strong>{choice.name}</strong> {choice.meaning}
          </span>
        </label>
      ))}
    </fieldset>
  );
}

function Reason({
  value,
  onChange,
  help,
  rows = 3,
}: {
  readonly value: string;
  readonly onChange: (value: string) => void;
  readonly help?: string | undefined;
  readonly rows?: number;
}): ReactNode {
  const id = useId();
  return (
    <div className="follow-reason">
      <label htmlFor={id}>{ACTS.reason}</label>
      <textarea
        id={id}
        rows={rows}
        required
        value={value}
        aria-describedby={help === undefined ? undefined : `${id}-help`}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
      {help === undefined ? null : <p id={`${id}-help`}>{help}</p>}
    </div>
  );
}

/**
 * Asks to confirm the deletion of a batch that nobody holds (UC-06 V2).
 *
 * @param props - The batch, the dismissal, the opener and the sending of the act.
 * @returns The open dialog.
 */
export function DeleteDialog({
  batch,
  onClose,
  opener,
  send,
}: ActDialogProps & { readonly send: SendAct }): ReactNode {
  return (
    <ActShell
      icon="trash"
      title={ACTS.deleteTitle(batch.code)}
      description={ACTS.deleteText(batch.sequences)}
      confirmLabel={ACTS.delete}
      send={send}
      onClose={onClose}
      opener={opener}
    >
      <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
        {ACTS.deleteNote}
      </Banner>
    </ActShell>
  );
}

/** What she frees: the whole batch, or only the sequences nobody answered (UC-06 V6, V8). */
export type FreeChoice = 'whole' | 'unanswered';

/** What the coordinator decided in the dialog of a cancellation. */
export interface Cancellation {
  readonly free: FreeChoice;
  readonly answers: Schemas['AnswerDisposition'];
  readonly reason: string;
  /** Whether she saw the warning of a late answer before she confirmed (UC-06 V8.1). */
  readonly warned: boolean;
}

/**
 * Asks what to free, what to do with the answers and why (UC-06 V6, V8).
 *
 * Only an annotation batch frees some of its sequences. Freeing leaves the answered sequences
 * and their answers as they are, so the question about the answers leaves with that choice. It
 * warns her first when somebody answered lately, and confirming under the warning accepts it
 * (UC-06 V8.1).
 *
 * @param props - The batch, the names, the reading of late answers, the dismissal, the opener and
 *   the sending of the act.
 * @returns The open dialog.
 */
export function CancelDialog({
  batch,
  people,
  readLate,
  onClose,
  opener,
  send,
}: ActDialogProps & {
  readonly people: ReadonlyMap<string, string>;
  readonly readLate: () => Promise<LateAnswer>;
  /** Sends the act, and calls `onRefused` when the core refuses its precondition. */
  readonly send: (cancellation: Cancellation, onRefused: () => void) => Promise<string | undefined>;
}): ReactNode {
  const [free, setFree] = useState<FreeChoice>('whole');
  const [answers, setAnswers] = useState<Schemas['AnswerDisposition']>('Keep');
  const [reason, setReason] = useState('');
  const [refused, setRefused] = useState(false);
  const late = useLoaded(
    async () => ({ kind: 'ready' as const, value: await readLate() }),
    batch.batch,
  );
  const unread = late.kind !== 'ready';
  // An answer of an assignment that is over has no notice to judge it, so the core's refusal
  // of an unconfirmed freeing is what asks for the warning then.
  const warned =
    free === 'unanswered' &&
    late.kind === 'ready' &&
    (late.value === 'recent' || (late.value === 'unsure' && refused));
  const names = namesOf(batch.holders, people);
  const told =
    batch.holders.length === 0
      ? ACTS.untold
      : batch.holders.length === 1
        ? ACTS.told(names)
        : ACTS.toldMany(names);
  return (
    <ActShell
      icon="prohibit"
      confirmIcon={free === 'whole' ? 'prohibit' : 'upload'}
      title={ACTS.cancelTitle(batch.code)}
      description={told}
      confirmLabel={free === 'whole' ? ACTS.cancel : ACTS.free}
      confirmDisabled={reason.trim() === '' || (free === 'unanswered' && unread)}
      send={() =>
        send({ free, answers, reason: reason.trim(), warned }, () => {
          setRefused(true);
        })
      }
      onClose={onClose}
      opener={opener}
    >
      {batch.kind === 'Annotation' ? (
        <Question
          legend={ACTS.whatToFree}
          chosen={free}
          onChoose={setFree}
          choices={[
            { value: 'whole', name: ACTS.wholeName, meaning: ACTS.whole(batch.sequences) },
            { value: 'unanswered', name: ACTS.someName, meaning: ACTS.some },
          ]}
        />
      ) : null}
      {free === 'whole' ? (
        <Question
          legend={ACTS.whatAnswers}
          chosen={answers}
          onChoose={setAnswers}
          choices={[
            { value: 'Keep', name: ACTS.keepName, meaning: ACTS.keep },
            { value: 'Discard', name: ACTS.discardName, meaning: ACTS.discardMeaning },
          ]}
        />
      ) : (
        <>
          <p className="follow-note">{ACTS.freeNote}</p>
          {warned ? (
            <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
              <span>
                <strong>{ACTS.lateTitle}</strong>
                {ACTS.lateText}
              </span>
            </Banner>
          ) : null}
        </>
      )}
      <Reason value={reason} onChange={setReason} />
    </ActShell>
  );
}

/**
 * Asks why the answers of a complete batch stop counting (UC-06 V10).
 *
 * @param props - The batch, the dismissal, the opener and the sending of the act.
 * @returns The open dialog.
 */
export function DiscardDialog({
  batch,
  onClose,
  opener,
  send,
}: ActDialogProps & {
  readonly send: (reason: string) => Promise<string | undefined>;
}): ReactNode {
  const [reason, setReason] = useState('');
  return (
    <ActShell
      icon="trash"
      title={ACTS.discardTitle(batch.code)}
      description={ACTS.discardText(batch.sequences)}
      confirmLabel={ACTS.discard}
      confirmDisabled={reason.trim() === ''}
      send={() => send(reason.trim())}
      onClose={onClose}
      opener={opener}
    >
      <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
        <ul className="follow-effects">
          {ACTS.discardEffects.map((effect) => (
            <li key={effect}>{effect}</li>
          ))}
        </ul>
      </Banner>
      <Reason value={reason} onChange={setReason} help={ACTS.discardReasonHelp} rows={1} />
    </ActShell>
  );
}
