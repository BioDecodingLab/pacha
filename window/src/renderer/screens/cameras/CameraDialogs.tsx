/**
 * The dialogs of the cameras screen: which one shows, the frame they share, and the dialogs of
 * deleting, restoring and regrouping a camera (UC-12 Delete, E3, V4, V9).
 *
 * Each dialog reads what it needs when it opens, sends one act, and hands the screen a notice;
 * the screen then reads the list and the history again.
 */

import { Dialog } from 'radix-ui';
import { type SyntheticEvent, type ReactNode, useRef, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { formatMomentDay } from '../surveys/texts.ts';
import { CameraForm } from './CameraForm.tsx';
import type {
  CameraEventView,
  CameraProfile,
  CameraSummary,
  RecordedNames,
} from './camera-view.ts';
import { exceptionOf, failureText, type Loaded, useLoaded } from './calls.ts';
import { ChangeResultDialog, EventDialog, UndoDialog } from './EventDialogs.tsx';
import { ManyCamerasDialog } from './ManyCameras.tsx';
import { CONFLICT_TEXTS, TEXTS } from './texts.ts';
import '../../components/dialog.css';

type Schemas = components['schemas'];

/** The dialog on show, with the camera it acts on. */
export type CameraDialog =
  | { readonly kind: 'register' }
  | { readonly kind: 'correct'; readonly camera: CameraSummary; readonly profile: CameraProfile }
  | { readonly kind: 'event'; readonly camera: CameraSummary }
  | {
      readonly kind: 'undo';
      readonly camera: CameraSummary;
      readonly events: readonly CameraEventView[];
    }
  | { readonly kind: 'change-result'; readonly camera: CameraSummary }
  | { readonly kind: 'delete'; readonly camera: CameraSummary }
  | { readonly kind: 'restore'; readonly camera: CameraSummary }
  | { readonly kind: 'undo-restore'; readonly camera: CameraSummary }
  | { readonly kind: 'many' }
  | { readonly kind: 'grouping'; readonly camera: CameraSummary };

/** What a saved act tells the screen. */
export interface DialogOutcome {
  /** The brief notice that says what changed. */
  readonly notice: string;
  /** The camera whose history shows next, when the act chose one. */
  readonly select?: string | undefined;
  /** The camera that a restore brought back, which the notice's «Deshacer» names (V4). */
  readonly restored?: CameraSummary | undefined;
}

/** What every dialog of the screen receives. */
export interface DialogBaseProps {
  /** The coordinator who acts. */
  readonly member: PersonId;
  /** Closes the dialog without a change. */
  readonly onClose: () => void;
  /** Takes the saved act. */
  readonly onDone: (outcome: DialogOutcome) => void;
}

/** What the screen hands its dialogs. */
export interface CameraDialogsProps {
  /** The dialog on show, if any. */
  readonly dialog: CameraDialog | undefined;
  /** The coordinator who acts. */
  readonly member: PersonId;
  /** Today's day, such as «2026-10-19». */
  readonly today: string;
  /** The makes, models and owners that the cameras carry. */
  readonly names: RecordedNames;
  /** Closes the dialog. */
  readonly onClose: () => void;
  /** Opens another dialog in place of this one. */
  readonly onDialog: (dialog: CameraDialog) => void;
  /** Takes a saved act. */
  readonly onDone: (outcome: DialogOutcome) => void;
  /** Tells the screen that the camera changed while a dialog stays open (E5). */
  readonly onCameraChanged: () => void;
}

/**
 * Draws the dialog on show.
 *
 * @param props - The dialog and its handlers.
 * @returns The dialog, or nothing.
 */
export function CameraDialogs({
  dialog,
  member,
  today,
  names,
  onClose,
  onDialog,
  onDone,
  onCameraChanged,
}: CameraDialogsProps): ReactNode {
  if (dialog === undefined) {
    return null;
  }
  const base = { member, onClose, onDone };
  switch (dialog.kind) {
    case 'register':
      return <CameraForm {...base} names={names} onDialog={onDialog} />;
    case 'correct':
      return (
        <CameraForm
          {...base}
          names={names}
          onDialog={onDialog}
          editing={dialog}
          onCameraChanged={onCameraChanged}
        />
      );
    case 'event':
      return <EventDialog {...base} camera={dialog.camera} today={today} />;
    case 'undo':
      return (
        <UndoDialog
          {...base}
          camera={dialog.camera}
          events={dialog.events}
          onDialog={onDialog}
          onCameraChanged={onCameraChanged}
        />
      );
    case 'change-result':
      return (
        <ChangeResultDialog {...base} camera={dialog.camera} onCameraChanged={onCameraChanged} />
      );
    case 'delete':
      return <DeleteDialog {...base} camera={dialog.camera} />;
    case 'restore':
      return <RestoreDialog {...base} camera={dialog.camera} />;
    case 'undo-restore':
      return <UndoRestoreDialog {...base} camera={dialog.camera} />;
    case 'many':
      return <ManyCamerasDialog {...base} names={names} />;
    case 'grouping':
      return <GroupingDialog {...base} camera={dialog.camera} />;
  }
}

/** The frame that every dialog of the screen shares. */
export interface DialogFrameProps {
  /** Closes the dialog. */
  readonly onClose: () => void;
  /** The dialog's title, a question or an act. */
  readonly title: string;
  /** The line under the title. */
  readonly description: string;
  /** The tile's icon. */
  readonly icon: ReactNode;
  /** Whether the dialog takes the wide size of the forms of frame 693:94412. */
  readonly wide?: boolean | undefined;
  /** Whether the act destroys, which colours the tile red. */
  readonly danger?: boolean | undefined;
  /** The dialog's content. */
  readonly children: ReactNode;
}

/**
 * Draws a dialog of the screen on Radix's dialog, which keeps the focus inside and gives it back
 * to the control that opened it (D-1106).
 *
 * @param props - The title, the description, the icon and the content.
 * @returns The dialog.
 */
export function DialogFrame({
  onClose,
  title,
  description,
  icon,
  wide = false,
  danger = false,
  children,
}: DialogFrameProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className={`dialog dialog--${danger ? 'danger' : 'plain'} camera-dialog${wide ? ' camera-dialog--wide' : ''}`}
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <div className="camera-dialog__head">
              <span className="dialog__icon camera-dialog__icon" aria-hidden="true">
                {icon}
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">{title}</Dialog.Title>
                <Dialog.Description className="dialog__description">
                  {description}
                </Dialog.Description>
              </div>
            </div>
            {children}
            <Dialog.Close className="dialog__close" aria-label="Cerrar">
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** The buttons at the foot of a dialog: cancel, and the one decision. */
export interface DialogActionsProps {
  /** The decision's label. */
  readonly confirmLabel?: string | undefined;
  /** The decision's icon. */
  readonly confirmIcon?: ReactNode;
  /** Whether the decision destroys, which paints it red. */
  readonly danger?: boolean | undefined;
  /** Whether the act is on its way. */
  readonly busy?: boolean | undefined;
  /** The label of the button that closes, «Cancelar» unless the dialog only informs. */
  readonly closeLabel?: string | undefined;
  /** Buttons before the decision, such as the offer to change a retrieval's result. */
  readonly extra?: ReactNode;
}

/**
 * Draws the foot of a dialog; the decision submits the dialog's form.
 *
 * @param props - The labels and the state of the decision.
 * @returns The foot.
 */
export function DialogActions({
  confirmLabel,
  confirmIcon,
  danger = false,
  busy = false,
  closeLabel = TEXTS.cancel,
  extra,
}: DialogActionsProps): ReactNode {
  return (
    <ActionBar placement={ActionBarPlacement.Screen}>
      <Dialog.Close asChild>
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
          {closeLabel}
        </Button>
      </Dialog.Close>
      {extra}
      {confirmLabel === undefined ? null : (
        <Button
          type="submit"
          variant={danger ? ButtonVariant.Danger : ButtonVariant.Primary}
          icon={confirmIcon}
          busy={busy}
        >
          {confirmLabel}
        </Button>
      )}
    </ActionBar>
  );
}

/**
 * Draws a failure inside a dialog, as an alert that a screen reader reads at once.
 *
 * @param props - The failure's text, if any.
 * @returns The banner, or nothing.
 */
export function FailureBanner({ message }: { readonly message: string | undefined }): ReactNode {
  return message === undefined ? null : (
    <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
      {message}
    </Banner>
  );
}

/**
 * Sends one act and keeps its state: busy while it travels, and the failure's text after.
 *
 * @returns The state and the function that sends.
 */
export function useAct(): {
  readonly busy: boolean;
  readonly failure: string | undefined;
  readonly setFailure: (failure: string | undefined) => void;
  readonly run: <T>(send: () => Promise<T>) => Promise<T>;
} {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>();
  const run = async <T,>(send: () => Promise<T>): Promise<T> => {
    setBusy(true);
    setFailure(undefined);
    try {
      return await send();
    } finally {
      setBusy(false);
    }
  };
  return { busy, failure, setFailure, run };
}

/**
 * Writes a deployment as the history writes it: «RIV07 · Pajonal alto».
 *
 * @param deployment - The deployment.
 * @returns Its station's code and place.
 */
export function placeOf(deployment: Schemas['DeploymentSummary']): string {
  return [deployment.place?.code ?? deployment.code, deployment.place?.location_name]
    .filter((part) => part !== null && part !== undefined && part !== '')
    .join(' · ');
}

// Submits a dialog's form without leaving the page.
function submitted(send: () => Promise<void>): (event: SyntheticEvent) => void {
  return (event) => {
    event.preventDefault();
    void send();
  };
}

/**
 * The dialog of UC-12 Delete and E3: it names the deployments that keep their link, and which
 * of them stays open, before the coordinator confirms (D-228, D-617).
 */
function DeleteDialog({
  member,
  camera,
  onClose,
  onDone,
}: DialogBaseProps & { readonly camera: CameraSummary }): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const naming: Loaded<readonly Schemas['DeploymentSummary'][]> = useLoaded(async () => {
    const result = await api.call('/field_register/list_deployments_naming_camera', {
      coordinator: member,
      camera: camera.camera,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, camera.camera);
  const send = async (): Promise<void> => {
    const result = await act.run(() =>
      api.call('/field_register/delete_camera', {
        coordinator: member,
        camera: camera.camera,
        warning_confirmed: true,
      }),
    );
    if (result.outcome === CallOutcome.Done) {
      onDone({ notice: TEXTS.deletedNotice(camera.identifier) });
    } else {
      act.setFailure(failureText(result));
    }
  };
  return (
    <DialogFrame
      onClose={onClose}
      title={TEXTS.deleteTitle(camera.identifier)}
      description={TEXTS.deleteDescription}
      icon={<Glyph name="trash" />}
      danger
    >
      <form className="dialog__form camera-dialog__form" onSubmit={submitted(send)}>
        {naming.kind === 'loading' ? <p className="cameras__loading">{TEXTS.loading}</p> : null}
        {naming.kind === 'failed' ? <FailureBanner message={naming.message} /> : null}
        {naming.kind === 'ready' ? <NamingDeployments deployments={naming.value} /> : null}
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={naming.kind === 'ready' ? TEXTS.deleteConfirm : undefined}
          confirmIcon={<Glyph name="trash" />}
          danger
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

function NamingDeployments({
  deployments,
}: {
  readonly deployments: readonly Schemas['DeploymentSummary'][];
}): ReactNode {
  if (deployments.length === 0) {
    return <p className="camera-dialog__text">{TEXTS.deleteNoDeployments}</p>;
  }
  const open = deployments.some((deployment) => deployment.end === null);
  return (
    <>
      <p className="camera-dialog__text">{TEXTS.deleteNamed(deployments.length)}</p>
      <ul className="camera-dialog__list">
        {deployments.map((deployment) => (
          <li key={deployment.deployment}>
            {placeOf(deployment)}, {formatMomentDay(deployment.start)} –{' '}
            {deployment.end === null ? TEXTS.open : formatMomentDay(deployment.end)}
          </li>
        ))}
      </ul>
      <p className="camera-dialog__text">{open ? TEXTS.deleteOpen : TEXTS.deleteNoneOpen}</p>
    </>
  );
}

/**
 * The dialog of UC-12 V4: it names each conflict with the fix PACHA proposes, lets the
 * coordinator change the proposed identifier, and refuses a conflict that no fix resolves
 * (D-674).
 */
function RestoreDialog({
  member,
  camera,
  onClose,
  onDone,
}: DialogBaseProps & { readonly camera: CameraSummary }): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [identifiers, setIdentifiers] = useState<ReadonlyMap<number, string>>(new Map());
  const conflicts: Loaded<readonly Schemas['RestoreConflict'][]> = useLoaded(async () => {
    const result = await api.call('/field_register/list_camera_restore_conflicts', {
      coordinator: member,
      camera: camera.camera,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, camera.camera);
  const unresolved =
    conflicts.kind === 'ready' && conflicts.value.some((item) => item.proposed_fix === null);
  const send = async (): Promise<void> => {
    if (conflicts.kind !== 'ready' || unresolved) {
      return;
    }
    const fixes = conflicts.value.flatMap((item, index) =>
      item.proposed_fix === null
        ? []
        : [
            {
              kind: item.proposed_fix.kind,
              new_identifier: identifiers.get(index) ?? item.proposed_fix.new_identifier,
            },
          ],
    );
    const result = await act.run(() =>
      api.call('/field_register/restore_camera', {
        coordinator: member,
        camera: camera.camera,
        fixes,
      }),
    );
    if (result.outcome === CallOutcome.Done) {
      const identifier = fixes.find((fix) => fix.new_identifier !== null)?.new_identifier;
      onDone({
        notice: TEXTS.restoredNotice(identifier ?? camera.identifier),
        select: camera.camera,
        restored: { ...camera, identifier: identifier ?? camera.identifier, deleted: false },
      });
    } else {
      act.setFailure(
        exceptionOf(result) === 'RestoreConflictUnresolved'
          ? TEXTS.restoreRefused
          : failureText(result),
      );
    }
  };
  return (
    <DialogFrame
      onClose={onClose}
      title={TEXTS.restoreTitle(camera.identifier)}
      description={TEXTS.restoreDescription}
      icon={<Glyph name="arrows-clockwise" />}
    >
      <form className="dialog__form camera-dialog__form" onSubmit={submitted(send)}>
        {conflicts.kind === 'loading' ? <p className="cameras__loading">{TEXTS.loading}</p> : null}
        {conflicts.kind === 'failed' ? <FailureBanner message={conflicts.message} /> : null}
        {conflicts.kind === 'ready' && conflicts.value.length === 0 ? (
          <p className="camera-dialog__text">{TEXTS.noConflicts}</p>
        ) : null}
        {conflicts.kind === 'ready'
          ? conflicts.value.map((item, index) =>
              item.proposed_fix === null ? (
                <Banner
                  key={item.conflict}
                  tone={BannerTone.Error}
                  icon={<Glyph name="warning-circle" />}
                >
                  {TEXTS.conflictUnresolved(CONFLICT_TEXTS[item.conflict])}
                </Banner>
              ) : (
                <div key={item.conflict} className="camera-dialog__field">
                  <p className="camera-dialog__text">{TEXTS.conflictIdentifier}</p>
                  <TextField
                    label={TEXTS.newIdentifier}
                    value={identifiers.get(index) ?? item.proposed_fix.new_identifier ?? ''}
                    required
                    onChange={(event) => {
                      setIdentifiers(new Map(identifiers).set(index, event.target.value));
                    }}
                  />
                </div>
              ),
            )
          : null}
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={
            conflicts.kind === 'ready' && !unresolved ? TEXTS.restoreConfirm : undefined
          }
          confirmIcon={<Glyph name="arrows-clockwise" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

// The words of one change of a restore's undo, from the key that the core gives (D-711).
function undoChangeWords(change: string, camera: CameraSummary): string {
  const [key = '', value = ''] = change.split(':');
  return key === 'identifier_returns'
    ? TEXTS.identifierReturns(value)
    : TEXTS.deletedAgain(camera.identifier);
}

/**
 * The dialog that undoes a restore and its fixes in one act, after warning what changes, or
 * that says what blocks the undo (V4, D-674, D-711).
 */
function UndoRestoreDialog({
  member,
  camera,
  onClose,
  onDone,
}: DialogBaseProps & { readonly camera: CameraSummary }): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const preview: Loaded<Schemas['RestoreUndoPreview']> = useLoaded(async () => {
    const result = await api.call('/field_register/get_restore_undo_preview', {
      coordinator: member,
      camera: camera.camera,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, camera.camera);
  const blocked = preview.kind === 'ready' && preview.value.blocked_by !== null;
  const send = async (): Promise<void> => {
    if (preview.kind !== 'ready' || blocked) {
      return;
    }
    const result = await act.run(() =>
      api.call('/field_register/undo_camera_restore', {
        coordinator: member,
        camera: camera.camera,
      }),
    );
    if (result.outcome === CallOutcome.Done) {
      onDone({ notice: TEXTS.restoreUndone(camera.identifier) });
    } else {
      act.setFailure(failureText(result));
    }
  };
  return (
    <DialogFrame
      onClose={onClose}
      title={TEXTS.undoRestoreTitle(camera.identifier)}
      description={TEXTS.undoRestoreDescription}
      icon={<Glyph name="arrow-u-up-left" />}
    >
      <form className="dialog__form camera-dialog__form" onSubmit={submitted(send)}>
        {preview.kind === 'loading' ? <p className="cameras__loading">{TEXTS.loading}</p> : null}
        {preview.kind === 'failed' ? <FailureBanner message={preview.message} /> : null}
        {preview.kind === 'ready' && preview.value.blocked_by !== null ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
            {TEXTS.undoRestoreBlocked(preview.value.blocked_by)}
          </Banner>
        ) : null}
        {preview.kind === 'ready' && preview.value.blocked_by === null ? (
          <ul className="camera-dialog__list">
            {preview.value.changes.map((change) => (
              <li key={change}>{undoChangeWords(change, camera)}</li>
            ))}
          </ul>
        ) : null}
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={preview.kind === 'ready' && !blocked ? TEXTS.undoRestoreConfirm : undefined}
          confirmIcon={<Glyph name="arrow-u-up-left" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

/**
 * The dialog of UC-12 V9 step 2: it moves a spelling of the field register to this camera, so
 * all the visits that wrote it so change at once (D-647).
 */
function GroupingDialog({
  member,
  camera,
  onClose,
  onDone,
}: DialogBaseProps & { readonly camera: CameraSummary }): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [spelling, setSpelling] = useState('');
  const [missing, setMissing] = useState(false);
  const send = async (): Promise<void> => {
    const typed = spelling.trim();
    if (typed === '') {
      setMissing(true);
      return;
    }
    const result = await act.run(() =>
      api.call('/field_register/correct_register_camera_grouping', {
        coordinator: member,
        camera: camera.camera,
        spelling: typed,
      }),
    );
    if (result.outcome === CallOutcome.Done) {
      onDone({ notice: TEXTS.groupingSaved(typed, camera.identifier) });
    } else {
      act.setFailure(failureText(result));
    }
  };
  return (
    <DialogFrame
      onClose={onClose}
      title={TEXTS.groupingTitle(camera.identifier)}
      description={TEXTS.groupingDescription}
      icon={<Glyph name="merge" />}
    >
      <form className="dialog__form camera-dialog__form" onSubmit={submitted(send)} noValidate>
        <TextField
          label={TEXTS.spelling}
          value={spelling}
          check={missing ? { kind: 'error', message: TEXTS.spellingMissing } : undefined}
          onChange={(event) => {
            setSpelling(event.target.value);
            setMissing(false);
          }}
        />
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={TEXTS.groupingConfirm}
          confirmIcon={<Glyph name="merge" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}
