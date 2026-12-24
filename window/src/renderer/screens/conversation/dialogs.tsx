/** The dialogs of the conversation: erase a text (V7), show a field (V8) and cite (V5). */

import { type ReactNode, type SyntheticEvent, useId, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { INPUT_REFUSAL, OUTSIDE_ROLE } from './calls.ts';
import { ROLE_NAMES, TEXTS } from './texts.ts';
import { durationOfClock, heldMedia, inSentence, type NamedMedium, type Schemas } from './view.ts';

function Actions({
  onCancel,
  children,
}: {
  readonly onCancel: () => void;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <div className="conversation-dialog__actions">
      <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onCancel}>
        {TEXTS.cancel}
      </Button>
      {children}
    </div>
  );
}

// The text of a doubt also leaves the expert's review screen (UC-45 V7, UC-16). An escalation's
// doubt is an expert's message that opens the conversation.
function reviewScreenWarning(role: Schemas['Role'] | null, first: boolean): string | undefined {
  if (role === 'annotator') {
    return first ? TEXTS.eraseFirst : TEXTS.eraseLaterDoubt;
  }
  return first && role === 'expert' ? TEXTS.eraseMaybeEscalation : undefined;
}

/** What the erasure's dialog takes. */
export interface EraseDialogProps {
  readonly coordinator: PersonId;
  readonly message: Schemas['MessageView'] & { readonly message: string };
  /** Whether the message is the conversation's first. */
  readonly first: boolean;
  readonly onClose: () => void;
  /** Called once the text is erased. */
  readonly onErased: () => void;
}

/**
 * Asks for the reason and erases a message's text (UC-45 V7, frame 961:183451).
 *
 * @param props - The coordinator, the message and what follows.
 * @returns The dialog.
 */
export function EraseDialog({
  coordinator,
  message,
  first,
  onClose,
  onErased,
}: EraseDialogProps): ReactNode {
  const api = useLocalApi();
  const id = useId();
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const field = inSentence(message.field ?? '');
  const role = message.author_role === null ? '' : ROLE_NAMES[message.author_role];
  const erase = async (event: SyntheticEvent): Promise<void> => {
    event.preventDefault();
    if (reason.trim() === '') {
      setError(TEXTS.eraseReasonMissing);
      return;
    }
    setBusy(true);
    const result = await api.call('/annotation/erase_message_text', {
      coordinator,
      message: message.message,
      reason: reason.trim(),
    });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      onErased();
      return;
    }
    const outside =
      result.outcome === CallOutcome.Refused && result.refusal.status === OUTSIDE_ROLE;
    setError(outside ? TEXTS.outsideRole : TEXTS.notErased);
  };
  // An annotator writes only the doubts of her flags, so each of her messages is one (D-275).
  const doubt = message.author_role === 'annotator';
  const leaves = reviewScreenWarning(message.author_role, first);
  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.eraseTitle}
      description={
        doubt
          ? TEXTS.eraseDoubt(message.author, field)
          : TEXTS.eraseMessage(message.author, role, field)
      }
      icon={<Glyph name="trash" />}
      iconTone="red"
      width="compact"
    >
      <form
        noValidate
        onSubmit={(event) => {
          void erase(event);
        }}
      >
        <p className="conversation-dialog__text">
          {leaves === undefined ? TEXTS.eraseKept : `${leaves} ${TEXTS.eraseKept}`}
        </p>
        <label className="conversation-dialog__label" htmlFor={id}>
          {TEXTS.eraseReason}
        </label>
        <textarea
          id={id}
          className="conversation-dialog__area"
          rows={3}
          required
          placeholder={TEXTS.eraseReasonPlaceholder}
          value={reason}
          aria-invalid={error !== undefined || undefined}
          aria-describedby={error === undefined ? undefined : `${id}-error`}
          onChange={(event) => {
            setReason(event.target.value);
            setError(undefined);
          }}
        />
        {error === undefined ? null : (
          <p id={`${id}-error`} className="conversation-error" role="alert">
            {error}
          </p>
        )}
        <Actions onCancel={onClose}>
          <Button
            variant={ButtonVariant.Primary}
            type="submit"
            busy={busy}
            icon={<Glyph name="trash" />}
          >
            {TEXTS.erase}
          </Button>
        </Actions>
      </form>
    </FrameDialog>
  );
}

/** What the dialog that shows a field takes. */
export interface ShowDialogProps {
  /** The field's name. */
  readonly field: string;
  readonly onClose: () => void;
  readonly onShow: () => void;
}

/**
 * Warns before a coordinator shows the messages of an open field (UC-45 V8, frame 961:183766).
 *
 * @param props - The field and what follows.
 * @returns The dialog.
 */
export function ShowDialog({ field, onClose, onShow }: ShowDialogProps): ReactNode {
  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.showTitle(inSentence(field))}
      description={TEXTS.showDescription}
      icon={<Glyph name="warning" />}
      width="compact"
    >
      <p className="conversation-dialog__text">{TEXTS.showBody}</p>
      <Actions onCancel={onClose}>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="arrow-right" />}
          onClick={onShow}
        >
          {TEXTS.show}
        </Button>
      </Actions>
    </FrameDialog>
  );
}

/** What the citation's dialog takes. */
export interface CiteDialogProps {
  readonly member: PersonId;
  readonly sequence: string;
  readonly media: readonly NamedMedium[];
  readonly onClose: () => void;
  /** Called with the reference that the core accepted. */
  readonly onCite: (reference: Schemas['MediaReference']) => void;
}

/**
 * Lets her point to a photo or to a moment of a clip (UC-45 V5 and E4).
 *
 * The core judges the moment, and the dialog then says which media the sequence holds.
 *
 * @param props - The sequence, its media and what follows.
 * @returns The dialog.
 */
export function CiteDialog({
  member,
  sequence,
  media,
  onClose,
  onCite,
}: CiteDialogProps): ReactNode {
  const api = useLocalApi();
  const [medium, setMedium] = useState(media[0]?.medium ?? '');
  const [clock, setClock] = useState('');
  const [error, setError] = useState<string>();
  const clip = media.find((each) => each.medium === medium)?.clip === true;
  const cite = async (event: SyntheticEvent): Promise<void> => {
    event.preventDefault();
    const instant = clip ? durationOfClock(clock) : null;
    if (instant === undefined) {
      setError(TEXTS.citeBadClock);
      return;
    }
    const result = await api.call('/media/get_media_reference', {
      member,
      sequence,
      medium,
      instant,
    });
    if (result.outcome === CallOutcome.Done) {
      onCite(result.answer);
      return;
    }
    const refused =
      result.outcome === CallOutcome.Refused && result.refusal.status === INPUT_REFUSAL;
    setError(refused ? heldMedia(media, medium) : TEXTS.citeFailed);
  };
  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.citeTitle}
      description={TEXTS.citeDescription}
      icon={<Glyph name="image" />}
      iconTone="blue"
      width="compact"
    >
      <form
        noValidate
        onSubmit={(event) => {
          void cite(event);
        }}
      >
        <SelectField
          label={TEXTS.citeMedium}
          options={media.map((each) => ({ value: each.medium, label: each.name }))}
          value={medium}
          onValueChange={(value) => {
            setMedium(value);
            setError(undefined);
          }}
        />
        {clip ? (
          <TextField
            label={TEXTS.citeInstant}
            hint={TEXTS.citeInstantHint}
            value={clock}
            onChange={(event) => {
              setClock(event.target.value);
              setError(undefined);
            }}
          />
        ) : null}
        {error === undefined ? null : (
          <p className="conversation-error" role="alert">
            {error}
          </p>
        )}
        <Actions onCancel={onClose}>
          <Button variant={ButtonVariant.Primary} type="submit" icon={<Glyph name="check" />}>
            {TEXTS.citeConfirm}
          </Button>
        </Actions>
      </form>
    </FrameDialog>
  );
}
