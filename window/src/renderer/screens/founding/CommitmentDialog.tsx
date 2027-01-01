/**
 * The dialog in which the founder writes the organisation's confidentiality commitment, which
 * the first step of the founding checklist opens on the founding's last card and on the home
 * (UC-46 main.4, D-959, D-992).
 *
 * No Figma frame draws where the founder writes the text, so the dialog is a refinement that
 * keeps the design system: ConfirmDialog's look and focus rules, the form's field and the amber
 * button for the one decision (D-1117). The founder accepts the commitment by saving it, so the
 * dialog has no separate acceptance.
 *
 * The dialog is a Radix Primitives dialog, so the focus stays inside it while it is open, and
 * Escape closes it (D-1106).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type SyntheticEvent, useId, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { FieldFrame } from '../../components/TextField.tsx';
import '../../components/dialog.css';
import { commitmentFailure, isBlank } from './commitment.ts';
import { COMMITMENT_TEXTS } from './texts.ts';
import './founding.css';

/** What the dialog needs of the screen around it. */
export interface CommitmentDialogProps {
  /**
   * The person who writes the commitment, whom the window knows through `get_signed_in_person`;
   * none while the core has not named her, and the dialog then says so on saving.
   */
  readonly person: PersonId | undefined;
  /** Whether a commitment is already saved, so that the dialog says a new text replaces it. */
  readonly saved: boolean;
  /** Called once the core saved the text; the screen closes the dialog and marks the step. */
  readonly onSaved: () => void;
  /** Called when the dialog asks to close: Cancel, the close button, Escape or a click outside. */
  readonly onClose: () => void;
}

/**
 * Draws an open dialog over a veil; the screen removes it to close it.
 *
 * The dialog stays open while the core saves, so that a refusal reaches the founder: Escape, a
 * click outside and both close buttons wait for the answer. A refusal shows its reason above the
 * buttons and keeps her text. The dialog notes the control that held the focus when it opened
 * and gives the focus back to it when it closes, because Radix returns the focus only to its own
 * trigger (WCAG 2.2, criterion 2.4.3).
 *
 * @param props - The person, whether a text is saved already, and the two handlers.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function CommitmentDialog({
  person,
  saved,
  onSaved,
  onClose,
}: CommitmentDialogProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !busy) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog dialog--plain"
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            {/* The form lives in the content, which Radix removes on every close, so each
                opening starts with an empty field. */}
            <CommitmentForm
              person={person}
              saved={saved}
              busy={busy}
              onBusyChange={setBusy}
              onSaved={onSaved}
            />
            <Dialog.Close
              className="dialog__close"
              aria-label={COMMITMENT_TEXTS.close}
              disabled={busy}
            >
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

interface CommitmentFormProps {
  readonly person: PersonId | undefined;
  readonly saved: boolean;
  readonly busy: boolean;
  readonly onBusyChange: (busy: boolean) => void;
  readonly onSaved: () => void;
}

function CommitmentForm({
  person,
  saved,
  busy,
  onBusyChange,
  onSaved,
}: CommitmentFormProps): ReactNode {
  const api = useLocalApi();
  const fieldId = useId();
  const messageId = useId();
  const [text, setText] = useState('');
  const [failure, setFailure] = useState<string>();

  const save = async (): Promise<void> => {
    // The action stays off for a blank text and ignores clicks while a save runs, so a save
    // starts only with a text and never twice.
    if (person === undefined) {
      setFailure(COMMITMENT_TEXTS.failure.noPerson);
      return;
    }
    onBusyChange(true);
    setFailure(undefined);
    const result = await api.call('/synchronisation/write_confidentiality_commitment', {
      coordinator: person,
      text: text.trim(),
    });
    if (result.outcome === CallOutcome.Done) {
      onSaved();
      return;
    }
    onBusyChange(false);
    setFailure(commitmentFailure(result));
  };

  const handleSubmit = (event: SyntheticEvent<HTMLFormElement, SubmitEvent>): void => {
    event.preventDefault();
    void save();
  };

  return (
    <form className="dialog__form" onSubmit={handleSubmit}>
      <div className="dialog__head">
        <span className="dialog__icon" aria-hidden="true">
          <Glyph name="seal-check" />
        </span>
        <div className="dialog__texts">
          <Dialog.Title className="dialog__title">{COMMITMENT_TEXTS.title}</Dialog.Title>
          <Dialog.Description className="dialog__description">
            {saved ? COMMITMENT_TEXTS.rewriteDescription : COMMITMENT_TEXTS.description}
          </Dialog.Description>
        </div>
      </div>
      <FieldFrame label={COMMITMENT_TEXTS.field} controlId={fieldId} messageId={messageId}>
        <div className="field__box commitment__box">
          <textarea
            id={fieldId}
            className="field__input commitment__input"
            rows={6}
            required
            value={text}
            onChange={(event) => {
              setText(event.target.value);
            }}
          />
        </div>
      </FieldFrame>
      {failure === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {failure}
        </Banner>
      )}
      <ActionBar placement={ActionBarPlacement.Screen}>
        <Dialog.Close asChild>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} disabled={busy}>
            {COMMITMENT_TEXTS.cancel}
          </Button>
        </Dialog.Close>
        <Button
          type="submit"
          variant={ButtonVariant.Primary}
          icon={<Glyph name="check" />}
          busy={busy}
          disabled={isBlank(text)}
        >
          {COMMITMENT_TEXTS.save}
        </Button>
      </ActionBar>
    </form>
  );
}
