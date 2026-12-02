/**
 * The form that registers a camera or corrects its details (UC-12 Create, Update, V2, E1, E5,
 * E6; frames 61:6538 and 693:94412).
 *
 * The make, the model and the owner are lists: the form offers the names the cameras already
 * carry, and «Añadir…» types a new one, which PACHA compares with the recorded names before it
 * enters the list, so one spelling stays (D-615, D-616, D-623).
 */

import { type SyntheticEvent, type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import {
  type CameraDialog,
  type DialogBaseProps,
  DialogActions,
  DialogFrame,
  FailureBanner,
  useAct,
} from './CameraDialogs.tsx';
import type { CameraListKind, CameraProfile, CameraSummary, RecordedNames } from './camera-view.ts';
import { exceptionOf, failureText } from './calls.ts';
import { LIST_TEXTS, makeAndModel, STATE_LABELS, TEXTS } from './texts.ts';

/**
 * One name of a list as the coordinator chose it: none, a recorded one, or a new one that PACHA
 * checks against the recorded names first (E6).
 */
export type NameChoice =
  | { readonly kind: 'none' }
  | { readonly kind: 'recorded'; readonly name: string }
  | {
      readonly kind: 'new';
      readonly typed: string;
      /** The recorded name it resembles; undefined until checked, null when none does. */
      readonly close: string | null | undefined;
      /** Whether she kept her spelling after PACHA named the recorded one. */
      readonly kept: boolean;
    };

const NONE: NameChoice = { kind: 'none' };

/**
 * Gives the name that a choice sends to the core.
 *
 * @param choice - The choice.
 * @returns The name, or null for none.
 */
export function chosenName(choice: NameChoice): string | null {
  switch (choice.kind) {
    case 'none':
      return null;
    case 'recorded':
      return choice.name;
    case 'new':
      return choice.typed.trim() === '' ? null : choice.typed.trim();
  }
}

function startOf(name: string | null, recorded: readonly string[]): NameChoice {
  if (name === null) {
    return NONE;
  }
  return recorded.includes(name)
    ? { kind: 'recorded', name }
    : { kind: 'new', typed: name, close: null, kept: true };
}

/** What the form registers or corrects. */
export interface CameraFormProps extends DialogBaseProps {
  /** The makes, models and owners that the cameras carry. */
  readonly names: RecordedNames;
  /** Opens another dialog, such as the restore of a deleted camera (E1). */
  readonly onDialog: (dialog: CameraDialog) => void;
  /** The camera to correct; the form registers a new one when absent. */
  readonly editing?: { readonly camera: CameraSummary; readonly profile: CameraProfile };
  /** Tells the screen that someone else changed the camera meanwhile (E5). */
  readonly onCameraChanged?: () => void;
}

// What the form holds while the coordinator types.
interface Draft {
  readonly identifier: string;
  readonly make: NameChoice;
  readonly model: NameChoice;
  readonly owner: NameChoice;
  readonly serial: string;
  readonly comment: string;
}

function draftOf(profile: CameraProfile | undefined, names: RecordedNames): Draft {
  return {
    identifier: profile?.identifier ?? '',
    make: startOf(profile?.camera_make ?? null, names.makes),
    model: startOf(profile?.camera_model ?? null, [...names.modelsOf.values()].flat()),
    owner: startOf(profile?.owner ?? null, names.owners),
    serial: profile?.serial_number ?? '',
    comment: profile?.comment ?? '',
  };
}

// The holder of the typed identifier, when it stops the save (E1).
type Holder =
  | { readonly kind: 'live'; readonly camera: CameraSummary }
  | { readonly kind: 'deleted'; readonly camera: CameraSummary; readonly sameOwner: boolean };

/**
 * Draws the form of a new camera, or of a camera's corrected details.
 *
 * @param props - The recorded names, the camera to correct if any, and the handlers.
 * @returns The dialog.
 */
export function CameraForm({
  member,
  names,
  editing,
  onClose,
  onDone,
  onDialog,
  onCameraChanged,
}: CameraFormProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [draft, setDraft] = useState(() => draftOf(editing?.profile, names));
  const [missing, setMissing] = useState(false);
  const [holder, setHolder] = useState<Holder | undefined>();
  // The identifier of a deleted camera that she chose to keep for the new one (E1).
  const [kept, setKept] = useState<string | undefined>();
  const [changedMeanwhile, setChangedMeanwhile] = useState(false);
  const update = (change: Partial<Draft>): void => {
    setDraft((current) => ({ ...current, ...change }));
  };
  const makeName = chosenName(draft.make);
  const models = makeName === null ? [] : (names.modelsOf.get(makeName) ?? []);

  // Checks a new name against the recorded ones once; a check that fails leaves it unchecked.
  const checkName = async (kind: CameraListKind, choice: NameChoice): Promise<NameChoice> => {
    if (choice.kind !== 'new' || choice.close !== undefined || choice.typed.trim() === '') {
      return choice;
    }
    const result = await api.call('/field_register/get_close_recorded_name', {
      coordinator: member,
      kind,
      name: choice.typed.trim(),
    });
    if (result.outcome !== CallOutcome.Done) {
      act.setFailure(failureText(result));
      return choice;
    }
    const close = result.answer === choice.typed.trim() ? null : result.answer;
    return { ...choice, close };
  };

  const findHolder = async (identifier: string): Promise<Holder | undefined | 'failed'> => {
    if (identifier === editing?.profile.identifier || identifier === kept) {
      return undefined;
    }
    const result = await api.call('/field_register/get_camera_holding_identifier', {
      coordinator: member,
      identifier,
    });
    if (result.outcome !== CallOutcome.Done) {
      act.setFailure(failureText(result));
      return 'failed';
    }
    const found = result.answer;
    if (found === null || found.camera === editing?.camera.camera) {
      return undefined;
    }
    return found.deleted
      ? { kind: 'deleted', camera: found, sameOwner: found.owner === chosenName(draft.owner) }
      : { kind: 'live', camera: found };
  };

  // After E5, the form shows the camera as it is now, so she makes her change again on it.
  const reread = async (): Promise<void> => {
    if (editing === undefined) {
      return;
    }
    onCameraChanged?.();
    const result = await api.call('/field_register/get_camera', {
      member,
      camera: editing.camera.camera,
    });
    if (result.outcome === CallOutcome.Done) {
      setDraft(draftOf(result.answer, names));
    }
    setChangedMeanwhile(true);
  };

  const send = async (): Promise<void> => {
    const identifier = draft.identifier.trim();
    if (identifier === '') {
      setMissing(true);
      return;
    }
    const [make, model, owner] = await act.run(() =>
      Promise.all([
        checkName('Make', draft.make),
        checkName('Model', draft.model),
        checkName('Owner', draft.owner),
      ]),
    );
    update({ make, model, owner });
    const undecided = [make, model, owner].some(
      (choice) =>
        choice.kind === 'new' &&
        (choice.close === undefined || (choice.close !== null && !choice.kept)),
    );
    if (undecided) {
      return;
    }
    const found = await act.run(() => findHolder(identifier));
    if (found === 'failed') {
      return;
    }
    setHolder(found);
    if (found !== undefined) {
      return;
    }
    const details = {
      identifier,
      camera_make: chosenName(make),
      camera_model: chosenName(model),
      owner: chosenName(owner),
      serial_number: draft.serial.trim() === '' ? null : draft.serial.trim(),
      comment: draft.comment.trim() === '' ? null : draft.comment.trim(),
    };
    const result = await act.run(() =>
      editing === undefined
        ? api.call('/field_register/create_camera', { coordinator: member, details })
        : api.call('/field_register/update_camera', {
            coordinator: member,
            camera: editing.camera.camera,
            details,
          }),
    );
    if (result.outcome === CallOutcome.Done) {
      onDone({
        notice: editing === undefined ? TEXTS.registered(identifier) : TEXTS.corrected(identifier),
      });
      return;
    }
    const exception = exceptionOf(result);
    if (exception === 'CameraEditedMeanwhile') {
      await reread();
    } else if (exception === 'CameraIdentifierInUse') {
      await act.run(async () => {
        setHolder((await findHolder(identifier)) as Holder | undefined);
      });
    } else {
      act.setFailure(failureText(result));
    }
  };

  const identifierCheck = (): { kind: 'error'; message: string } | undefined => {
    if (missing) {
      return { kind: 'error', message: TEXTS.identifierMissing };
    }
    if (holder?.kind === 'live') {
      const { camera } = holder;
      return {
        kind: 'error',
        message: TEXTS.holderTaken(
          camera.identifier,
          `la ${makeAndModel(camera.camera_make, camera.camera_model)}, ${STATE_LABELS[camera.state]}`,
        ),
      };
    }
    return holder?.kind === 'deleted'
      ? { kind: 'error', message: TEXTS.holderDeleted(holder.camera.identifier) }
      : undefined;
  };
  const check = identifierCheck();
  return (
    <DialogFrame
      onClose={onClose}
      title={
        editing === undefined ? TEXTS.registerTitle : TEXTS.correctTitle(editing.profile.identifier)
      }
      description={editing === undefined ? TEXTS.registerDescription : TEXTS.correctDescription}
      icon={<Glyph name={editing === undefined ? 'plus' : 'pencil'} />}
      wide
    >
      <form
        className="dialog__form camera-dialog__form"
        noValidate
        onSubmit={(event: SyntheticEvent) => {
          event.preventDefault();
          void send();
        }}
      >
        {changedMeanwhile && editing !== undefined ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
            {TEXTS.editedMeanwhile(editing.profile.identifier)}
          </Banner>
        ) : null}
        <div className="camera-fields">
          <div className="camera-dialog__field">
            <TextField
              label={TEXTS.identifier}
              value={draft.identifier}
              check={check}
              aria-describedby={check === undefined ? IDENTIFIER_HINT : undefined}
              onChange={(event) => {
                update({ identifier: event.target.value });
                setMissing(false);
                setHolder(undefined);
              }}
            />
            {check === undefined ? (
              <p id={IDENTIFIER_HINT} className="camera-dialog__hint">
                {TEXTS.identifierHint}
              </p>
            ) : null}
          </div>
          <NamePicker
            kind="Owner"
            recorded={names.owners}
            choice={draft.owner}
            onChoice={(owner) => {
              update({ owner });
            }}
            onCheck={async () => {
              update({ owner: await checkName('Owner', draft.owner) });
            }}
          />
          <NamePicker
            kind="Make"
            recorded={names.makes}
            choice={draft.make}
            onChoice={(make) => {
              // A new make has no recorded models, so the model starts again.
              update({ make, model: NONE });
            }}
            onCheck={async () => {
              update({ make: await checkName('Make', draft.make) });
            }}
          />
          <NamePicker
            kind="Model"
            recorded={models}
            choice={draft.model}
            disabled={makeName === null}
            hint={makeName === null ? TEXTS.chooseMakeFirst : undefined}
            onChoice={(model) => {
              update({ model });
            }}
            onCheck={async () => {
              update({ model: await checkName('Model', draft.model) });
            }}
          />
        </div>
        {holder?.kind === 'deleted' && editing === undefined ? (
          <div className="camera-dialog__panel">
            <p className="camera-dialog__text">
              {holder.sameOwner ? TEXTS.restoreHolder(holder.camera.identifier) : null}
            </p>
            <div className="camera-dialog__buttons">
              {holder.sameOwner ? (
                <Button
                  variant={ButtonVariant.Secondary}
                  icon={<Glyph name="arrows-clockwise" />}
                  onClick={() => {
                    onDialog({ kind: 'restore', camera: holder.camera });
                  }}
                >
                  {TEXTS.restoreOf(holder.camera.identifier)}
                </Button>
              ) : null}
              <Button
                variant={ButtonVariant.Soft}
                onClick={() => {
                  setKept(holder.camera.identifier);
                  setHolder(undefined);
                }}
              >
                {TEXTS.keepIdentifier(holder.camera.identifier)}
              </Button>
            </div>
          </div>
        ) : null}
        {kept !== undefined && kept === draft.identifier.trim() ? (
          <p className="camera-dialog__hint">{TEXTS.keptIdentifier(kept)}</p>
        ) : null}
        <div className="camera-fields">
          <TextField
            label={TEXTS.serialNumber}
            optional
            value={draft.serial}
            onChange={(event) => {
              update({ serial: event.target.value });
            }}
          />
        </div>
        <TextField
          label={TEXTS.comment}
          optional
          placeholder={TEXTS.commentPlaceholder}
          value={draft.comment}
          onChange={(event) => {
            update({ comment: event.target.value });
          }}
        />
        <p className="camera-dialog__hint">{TEXTS.listsNote}</p>
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={editing === undefined ? TEXTS.register : TEXTS.saveChanges}
          confirmIcon={<Glyph name="check" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

// The identifier's hint keeps one fixed element identifier, since one form shows at a time.
const IDENTIFIER_HINT = 'camera-identifier-hint';

const ADD = 'add';
const NONE_VALUE = 'none';

interface NamePickerProps {
  readonly kind: CameraListKind;
  readonly recorded: readonly string[];
  readonly choice: NameChoice;
  readonly onChoice: (choice: NameChoice) => void;
  readonly onCheck: () => Promise<void>;
  readonly disabled?: boolean | undefined;
  readonly hint?: string | undefined;
}

/**
 * Draws one list of frame 693:94412: the recorded names, «Añadir…», and the panel of a new name
 * with PACHA's question when the name resembles a recorded one (E6).
 */
function NamePicker({
  kind,
  recorded,
  choice,
  onChoice,
  onCheck,
  disabled = false,
  hint,
}: NamePickerProps): ReactNode {
  const texts = LIST_TEXTS[kind];
  const value =
    choice.kind === 'none' ? NONE_VALUE : choice.kind === 'new' ? ADD : `name:${choice.name}`;
  return (
    <div className="camera-dialog__field camera-dialog__field--list">
      <SelectField
        label={texts.field}
        optional
        disabled={disabled}
        options={[
          { value: NONE_VALUE, label: texts.none },
          ...recorded.map((name) => ({ value: `name:${name}`, label: name })),
          { value: ADD, label: TEXTS.add },
        ]}
        value={value}
        onValueChange={(next) => {
          if (next === ADD) {
            onChoice({ kind: 'new', typed: '', close: undefined, kept: false });
          } else if (next === NONE_VALUE) {
            onChoice(NONE);
          } else {
            onChoice({ kind: 'recorded', name: next.slice('name:'.length) });
          }
        }}
      />
      {hint === undefined ? null : <p className="camera-dialog__hint">{hint}</p>}
      {choice.kind === 'new' ? (
        <div className="camera-dialog__panel camera-dialog__panel--new">
          <TextField
            label={texts.fresh}
            value={choice.typed}
            onChange={(event) => {
              onChoice({ kind: 'new', typed: event.target.value, close: undefined, kept: false });
            }}
            onBlur={() => {
              void onCheck();
            }}
          />
          {choice.close === null && choice.typed.trim() !== '' ? (
            <p className="camera-dialog__hint">{TEXTS.newNameChecked(choice.typed.trim())}</p>
          ) : null}
          {typeof choice.close === 'string' && !choice.kept ? (
            <CloseNameQuestion
              typed={choice.typed.trim()}
              recorded={choice.close}
              onRecorded={() => {
                onChoice({ kind: 'recorded', name: choice.close ?? '' });
              }}
              onKeep={() => {
                onChoice({ ...choice, kept: true });
              }}
              onDrop={() => {
                onChoice(NONE);
              }}
            />
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/**
 * Asks which name she means when a new name resembles a recorded one (E6, D-623).
 *
 * @param props - The typed name, the recorded one and the three answers.
 * @returns The question with its buttons.
 */
export function CloseNameQuestion({
  typed,
  recorded,
  onRecorded,
  onKeep,
  onDrop,
}: {
  readonly typed: string;
  readonly recorded: string;
  readonly onRecorded: () => void;
  readonly onKeep: () => void;
  readonly onDrop?: (() => void) | undefined;
}): ReactNode {
  return (
    <div
      className="camera-dialog__question"
      role="group"
      aria-label={TEXTS.closeName(typed, recorded)}
    >
      <p className="camera-dialog__text">
        <Glyph name="warning" /> {TEXTS.closeName(typed, recorded)}
      </p>
      <div className="camera-dialog__buttons">
        <Button variant={ButtonVariant.Secondary} onClick={onRecorded}>
          {TEXTS.useRecorded(recorded)}
        </Button>
        <Button variant={ButtonVariant.Soft} onClick={onKeep}>
          {TEXTS.addAnyway(typed)}
        </Button>
        {onDrop === undefined ? null : (
          <Button variant={ButtonVariant.Soft} onClick={onDrop}>
            {TEXTS.dontAdd}
          </Button>
        )}
      </div>
    </div>
  );
}
