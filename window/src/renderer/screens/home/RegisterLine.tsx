/**
 * The yearly line on the field register's typed notes and recorded audio, and the dialog that
 * shows what a «no» takes away before the coordinator signs it (UC-51 V6, frames 961:187504 and
 * 961:187814; D-1010).
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { HomeGlyph } from './glyphs.tsx';
import { dateText } from './home-view.ts';
import { REGISTER, ROLE_LABEL } from './texts.ts';

type Preview = components['schemas']['RegisterErasurePreview'];
type Answer = components['schemas']['RegisterNotesAnswer'];

// What the line shows: its question, the preview of a «no», or what the answer did.
type Step =
  | { readonly kind: 'asking' }
  | { readonly kind: 'previewing'; readonly preview: Preview }
  | { readonly kind: 'kept' }
  | { readonly kind: 'erased'; readonly preview: Preview };

/**
 * Asks the yearly line and records the signed answer.
 *
 * The line stays mounted after the answer, so it can say what the answer did although the next
 * read of the pending work no longer lists the question.
 *
 * @param props - The coordinator and the name they sign with, the present moment, whether the
 *     line is still open, and what runs after an answer.
 * @returns The question, the result of the answer, or nothing.
 */
export function RegisterLine({
  coordinator,
  signer,
  now,
  asked,
  onAnswered,
}: {
  readonly coordinator: PersonId;
  readonly signer: string;
  readonly now: Date;
  readonly asked: boolean;
  readonly onAnswered: () => void;
}): ReactNode {
  const api = useLocalApi();
  const [step, setStep] = useState<Step>({ kind: 'asking' });
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const result = useRef<HTMLParagraphElement>(null);
  const done = step.kind === 'kept' || step.kind === 'erased';
  // The buttons that held the focus leave with the question, so the focus moves to the result,
  // which keeps a keyboard user's place and reads the result out (WCAG 2.2 criterion 2.4.3).
  useEffect(() => {
    if (done) {
      result.current?.focus();
    }
  }, [done]);

  const answer = async (chosen: Answer, preview?: Preview): Promise<void> => {
    setBusy(true);
    const call = await api.call('/field_register/answer_register_notes_line', {
      coordinator,
      answer: chosen,
    });
    setBusy(false);
    if (call.outcome === CallOutcome.Done) {
      setFailure(undefined);
      setStep(preview === undefined ? { kind: 'kept' } : { kind: 'erased', preview });
      onAnswered();
      return;
    }
    const needsCloud =
      call.outcome === CallOutcome.Refused &&
      'exception' in call.refusal.body &&
      call.refusal.body.exception === 'CloudNeeded';
    setFailure(needsCloud ? REGISTER.cloudNeeded : REGISTER.failed);
    setStep({ kind: 'asking' });
  };

  const showWhatGoes = async (): Promise<void> => {
    setBusy(true);
    const call = await api.call('/field_register/get_register_erasure_preview', { coordinator });
    setBusy(false);
    if (call.outcome === CallOutcome.Done) {
      setFailure(undefined);
      setStep({ kind: 'previewing', preview: call.answer });
    } else {
      setFailure(REGISTER.previewFailed);
    }
  };

  if (step.kind === 'kept') {
    return (
      <p className="home-result" role="status" tabIndex={-1} ref={result}>
        <Glyph name="check" />
        {REGISTER.kept}
      </p>
    );
  }
  if (step.kind === 'erased') {
    // PACHA asks again a year after the answer (UC-51 V6.3).
    const next = new Date(now.getFullYear() + 1, now.getMonth(), now.getDate());
    return (
      <div className="home-answered" role="status">
        <p className="home-result" tabIndex={-1} ref={result}>
          <Glyph name="check" />
          {REGISTER.erased(step.preview.recordings)}
        </p>
        <p className="home-note">{REGISTER.asksAgain(dateText(next.toISOString()))}</p>
      </div>
    );
  }
  if (!asked) {
    return null;
  }
  return (
    <>
      {failure === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {failure}
        </Banner>
      )}
      <div className="home-line" role="group" aria-label={REGISTER.question}>
        <p>{REGISTER.question}</p>
        <Button variant={ButtonVariant.Soft} busy={busy} onClick={() => void answer('StillNeeded')}>
          {REGISTER.yes}
        </Button>
        <Button variant={ButtonVariant.Soft} busy={busy} onClick={() => void showWhatGoes()}>
          {REGISTER.no}
        </Button>
      </div>
      {step.kind === 'previewing' ? (
        <PreviewDialog
          preview={step.preview}
          signature={REGISTER.footnote(signer, ROLE_LABEL.coordinator.toLocaleLowerCase('es'))}
          busy={busy}
          onCancel={() => {
            setStep({ kind: 'asking' });
          }}
          onConfirm={() => void answer('Erase', step.preview)}
        />
      ) : null}
    </>
  );
}

// The preview before the signature: nothing goes until the person confirms (UC-51 V6; D-900).
function PreviewDialog({
  preview,
  signature,
  busy,
  onCancel,
  onConfirm,
}: {
  readonly preview: Preview;
  readonly signature: string;
  readonly busy: boolean;
  readonly onCancel: () => void;
  readonly onConfirm: () => void;
}): ReactNode {
  return (
    <FrameDialog
      onClose={onCancel}
      title={REGISTER.dialogTitle}
      description={REGISTER.dialogQuestion}
      icon={<Glyph name="trash" />}
    >
      <ul className="home-goes">
        <li>
          <Glyph name="folder-open" />
          {REGISTER.notes(preview.typed_notes)}
        </li>
        <li>
          <HomeGlyph name="speaker" />
          {REGISTER.audios(preview.recordings)}
        </li>
      </ul>
      <p className="home-note">{REGISTER.visits(preview.visits)}</p>
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
        {REGISTER.backups}
      </Banner>
      <p className="home-note">{signature}</p>
      <ActionBar placement={ActionBarPlacement.Dialog}>
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onCancel}>
          {REGISTER.cancel}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="check" />}
          busy={busy}
          onClick={onConfirm}
        >
          {REGISTER.confirm}
        </Button>
      </ActionBar>
    </FrameDialog>
  );
}
