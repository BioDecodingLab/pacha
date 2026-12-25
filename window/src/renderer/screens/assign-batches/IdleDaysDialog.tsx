/**
 * The dialog that sets the days an assignment may go without an answer (frame 563:92883,
 * UC-07 V7 and E9).
 *
 * The catalog has no read of the value in force, so the field starts empty and the hint gives
 * the default.
 */

import { type ReactNode, type SyntheticEvent, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import { actFailureText } from './reads.ts';
import { ACT_REFUSALS, IDLE } from './texts.ts';
import { wholeDays } from './view.ts';
import './assign.css';

/**
 * Draws the dialog.
 *
 * @param props - The coordinator, the dismissal and the news of a saved value.
 * @returns The open dialog.
 */
export function IdleDaysDialog({
  coordinator,
  onClose,
  onSaved,
}: {
  readonly coordinator: PersonId;
  readonly onClose: () => void;
  readonly onSaved: () => void;
}): ReactNode {
  const api = useLocalApi();
  const [text, setText] = useState('');
  const [failure, setFailure] = useState<string>();
  const [busy, setBusy] = useState(false);
  const days = wholeDays(text);
  const step = (by: number): void => {
    setText(String(Math.max(1, (days ?? 14) + by)));
    setFailure(undefined);
  };
  const save = (event: SyntheticEvent): void => {
    event.preventDefault();
    // A value that is not a whole number of at least 1 never reaches the core (UC-07 E9).
    if (days === undefined) {
      setFailure(ACT_REFUSALS['IdleDaysBelowOne']);
      return;
    }
    setBusy(true);
    void api
      .call('/annotation/set_assignment_idle_days', {
        coordinator,
        assignment_idle_days: days,
      })
      .then((done) => {
        setBusy(false);
        if (done.outcome !== CallOutcome.Done) {
          setFailure(actFailureText(done));
          return;
        }
        onSaved();
      });
  };
  return (
    <FrameDialog
      onClose={onClose}
      title={IDLE.title}
      description={IDLE.description}
      icon={<Glyph name="clock" />}
      width="compact"
    >
      <div className="assign-body">
        <form onSubmit={save} noValidate>
          <div className="assign-stepper">
            <Button
              variant={ButtonVariant.Soft}
              aria-label={IDLE.less}
              onClick={() => {
                step(-1);
              }}
            >
              −
            </Button>
            <TextField
              label={IDLE.label}
              inputMode="numeric"
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                setFailure(undefined);
              }}
            />
            <Button
              variant={ButtonVariant.Soft}
              aria-label={IDLE.more}
              onClick={() => {
                step(1);
              }}
            >
              +
            </Button>
            <span>{IDLE.unit}</span>
          </div>
          <p>{IDLE.hint}</p>
          {failure === undefined ? null : (
            <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
              {failure}
            </Banner>
          )}
          <div className="assign-actions">
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-left" />}
              onClick={onClose}
            >
              {IDLE.back}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              type="submit"
              icon={<Glyph name="check-circle" />}
              disabled={busy}
            >
              {IDLE.save}
            </Button>
          </div>
        </form>
      </div>
    </FrameDialog>
  );
}
