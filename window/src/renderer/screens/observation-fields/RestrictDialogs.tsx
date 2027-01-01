/**
 * The dialogs of a coordinator's restricted mark: marking a field, changing who reads it and
 * lifting the mark (UC-43 V5, V7, E8 and E12).
 */

import { type ReactNode, type SubmitEvent, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Switch } from '../../components/Switch.tsx';
import { TextField } from '../../components/TextField.tsx';
import { type Asked, explain, failureText, type Field } from './calls.ts';
import { DialogFooter, Failure, Radios } from './dialog-parts.tsx';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type Readers = Schemas['FieldReaders'];

// The screen offers one agreeing answer, which she may change before she confirms (V5, D-955).
const AGREEING = '1';
// The core takes from 1 to 10 agreeing answers for a restricted field.
const MOST_AGREEING = 10;

/**
 * Marks a field restricted, warning first of the answers that stay readable (V5, E8).
 *
 * @param props - The field, what the refusals need, and what to do when the field is marked or
 *     she leaves.
 * @returns The dialog.
 */
export function RestrictDialog({
  field,
  asked,
  onClose,
  onDone,
}: {
  readonly field: Field;
  readonly asked: Asked;
  readonly onClose: () => void;
  readonly onDone: (message: string) => void;
}): ReactNode {
  const [readers, setReaders] = useState<Readers>('coordinators only');
  const [agreeing, setAgreeing] = useState(AGREEING);
  const [blank, setBlank] = useState(false);
  const [failure, setFailure] = useState<string>();
  const [busy, setBusy] = useState(false);
  const input = { coordinator: asked.member, field: field.item.field };
  const impact = useLoaded<Schemas['RestrictionImpact']>(async () => {
    const result = await asked.api.call('/annotation/get_restriction_impact', input);
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, input.field);
  const answers = impact.kind === 'ready' ? impact.value.answers : 0;

  const send = async (event: SubmitEvent): Promise<void> => {
    event.preventDefault();
    const needed = Number(agreeing);
    if (!Number.isInteger(needed) || needed < 1 || needed > MOST_AGREEING) {
      setFailure(TEXTS.needsAgreeing);
      return;
    }
    setBusy(true);
    const result = await asked.api.call('/annotation/restrict_observation_field', {
      ...input,
      readers,
      agreeing_answers: needed,
      // The switch shows only for a field with answers, so nothing else can choose to blank.
      blank_answers: blank,
      // The button that sends the mark stands under the warning, so sending confirms it (E8).
      warning_confirmed: answers > 0,
    });
    if (result.outcome !== CallOutcome.Done) {
      setBusy(false);
      setFailure(await explain({ ...asked, field: input.field }, result));
      return;
    }
    let message = TEXTS.restrictedDone(field.item.name);
    if (answers > 0 && blank) {
      const pending = await asked.api.call('/media/list_backups_holding_field_answers', input);
      if (pending.outcome === CallOutcome.Done && pending.answer.length > 0) {
        message = `${message} ${TEXTS.backups(pending.answer.join(', '))}`;
      }
    }
    onDone(message);
  };

  const current = field.view.values.filter((each) => each.status === 'Current');
  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.restrictTitle(field.item.name)}
      description={
        current.length === 0
          ? TEXTS.restrictNumber
          : TEXTS.restrictValues(current.map((each) => each.name))
      }
      icon={<Glyph name="lock" />}
      width="form"
    >
      <form className="fields-form" onSubmit={(event) => void send(event)}>
        <Radios<Readers>
          legend={TEXTS.readers}
          value={readers}
          onValueChange={setReaders}
          options={[
            { value: 'coordinators only', label: TEXTS.coordinatorsOnly },
            { value: 'coordinators, experts and specialists', label: TEXTS.expertsToo },
          ]}
        />
        <div className="fields-short">
          <TextField
            required={false}
            label={TEXTS.agreeing}
            hint={TEXTS.agreeingHint}
            inputMode="numeric"
            value={agreeing}
            onChange={(event) => {
              setAgreeing(event.target.value);
            }}
          />
        </div>
        {impact.kind === 'ready' && impact.value.answers > 0 ? (
          <>
            <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
              {TEXTS.hasAnswers(impact.value.answers)}
              {impact.value.dataset_versions.length === 0
                ? null
                : ` ${TEXTS.datasetVersions(impact.value.dataset_versions.join(', '))}`}
              {impact.value.packages.length === 0
                ? null
                : ` ${TEXTS.packages(impact.value.packages.join(', '))}`}
            </Banner>
            <Switch label={TEXTS.blank} checked={blank} onCheckedChange={setBlank} />
          </>
        ) : null}
        <p className="fields-note">{TEXTS.onlyCoordinatorMarks}</p>
        <div className="fields-group">
          <h3 className="fields-label">{TEXTS.markingHeading}</h3>
          <p className="fields-note">{TEXTS.whenMarked}</p>
          <p className="fields-note">{TEXTS.markKeeps(TEXTS.folders[readers], current.length)}</p>
          <p className="fields-note">{TEXTS.signed}</p>
        </div>
        <Failure message={impact.kind === 'failed' ? impact.message : failure} />
        {/* The warning must show before she can confirm, so the button waits for the read. */}
        <DialogFooter
          onClose={onClose}
          confirm={TEXTS.mark}
          icon="lock"
          busy={busy}
          disabled={impact.kind !== 'ready'}
        />
      </form>
    </FrameDialog>
  );
}

/** How many answers a change of readers would move, and where. */
function useAnswersToMove(
  asked: Asked,
  field: string,
  readers: Readers | null,
): Loaded<Schemas['AnswersToMove']> {
  return useLoaded<Schemas['AnswersToMove']>(
    async () => {
      const result = await asked.api.call('/annotation/get_answers_to_move', {
        coordinator: asked.member,
        field,
        readers,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${field}/${String(readers)}`,
  );
}

/**
 * Changes who reads a restricted field, or lifts its mark, after it shows how many answers
 * would move (V7).
 *
 * @param props - The field, what the refusals need, and what to do when the change is made or
 *     she leaves.
 * @returns The dialog.
 */
export function ReadersDialog({
  field,
  asked,
  onClose,
  onDone,
}: {
  readonly field: Field;
  readonly asked: Asked;
  readonly onClose: () => void;
  readonly onDone: (message: string) => void;
}): ReactNode {
  const now = field.view.readers ?? 'coordinators only';
  const [readers, setReaders] = useState<Readers>(
    now === 'coordinators only' ? 'coordinators, experts and specialists' : 'coordinators only',
  );
  const [failure, setFailure] = useState<string>();
  const [busy, setBusy] = useState(false);
  const input = { coordinator: asked.member, field: field.item.field };
  const moving = useAnswersToMove(asked, input.field, readers);
  // The lift has its own count, so the warning stands on the screen before she presses it.
  const lifting = useAnswersToMove(asked, input.field, null);

  const send = async (lift: boolean): Promise<void> => {
    setBusy(true);
    const result = lift
      ? await asked.api.call('/annotation/lift_field_restriction', input)
      : await asked.api.call('/annotation/change_field_readers', { ...input, readers });
    if (result.outcome !== CallOutcome.Done) {
      setBusy(false);
      setFailure(await explain({ ...asked, field: input.field }, result));
      return;
    }
    onDone(TEXTS.readersDone(field.item.name));
  };

  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.readersTitle(field.item.name)}
      description={TEXTS.readersNow[now]}
      icon={<Glyph name="lock" />}
      width="form"
    >
      <form
        className="fields-form"
        onSubmit={(event) => {
          event.preventDefault();
          void send(false);
        }}
      >
        <Radios<Readers>
          legend={TEXTS.readers}
          value={readers}
          onValueChange={setReaders}
          options={[
            {
              value: 'coordinators only',
              label: TEXTS.coordinatorsOnly,
              disabled: now === 'coordinators only',
            },
            {
              value: 'coordinators, experts and specialists',
              label: TEXTS.expertsToo,
              disabled: now === 'coordinators, experts and specialists',
            },
          ]}
        />
        {moving.kind === 'ready' ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
            {TEXTS.moves(moving.value.answers, TEXTS.folders[now], TEXTS.folders[moving.value.to])}
          </Banner>
        ) : null}
        <div className="fields-group">
          <h3 className="fields-label">{TEXTS.confirmingHeading}</h3>
          {/* Only a change to the coordinators alone takes the field from anyone (V7.4). */}
          {readers === 'coordinators only' ? (
            <p className="fields-note">{TEXTS.losesAccess}</p>
          ) : null}
          <p className="fields-note">{TEXTS.changeSigned}</p>
        </div>
        <div className="fields-group">
          <h3 className="fields-label">{TEXTS.liftHeading}</h3>
          {lifting.kind === 'ready' ? (
            <p className="fields-note" role="status">
              {TEXTS.wouldBeRead(lifting.value.answers)}
            </p>
          ) : null}
          <Button
            variant={ButtonVariant.Text}
            disabled={lifting.kind !== 'ready' || busy}
            onClick={() => void send(true)}
          >
            {TEXTS.lift}
          </Button>
        </div>
        <Failure
          message={
            [moving, lifting].flatMap((each) =>
              each.kind === 'failed' ? [each.message] : [],
            )[0] ?? failure
          }
        />
        <DialogFooter
          onClose={onClose}
          confirm={TEXTS.confirm}
          busy={busy}
          disabled={moving.kind !== 'ready'}
        />
      </form>
    </FrameDialog>
  );
}
