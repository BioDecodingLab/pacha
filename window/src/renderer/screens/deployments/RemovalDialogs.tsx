/**
 * The dialogs that delete a deployment, restore it and undo the restore (frames 61:6466,
 * 789:105484 and 789:105916; UC-13 Delete, E3, V10, V17 and E13).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl, SegmentLayout } from '../../components/SegmentedControl.tsx';
import { TextField } from '../../components/TextField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { exceptionOf } from '../cameras/calls.ts';
import { formatDay } from '../surveys/texts.ts';
import { DialogActions, DialogFrame, FailureBanner, useAct } from '../cameras/CameraDialogs.tsx';
import {
  type ActDialogProps,
  type ActDone,
  refusalText,
  submitted,
  Labelled,
} from './act-dialog.tsx';
import {
  ACT_TEXTS,
  cameraIs,
  DELETE_TEXTS,
  END_TEXTS,
  RESTORE_TEXTS,
  RESULT_TEXTS,
} from './act-texts.ts';
import {
  localInput,
  momentOf,
  replacedSameDay,
  type RestoreConflict,
  restorePlan,
  undoChange,
} from './act-view.ts';
import type { Names } from './change-refusal.ts';
import {
  type DeploymentSummary,
  formatDayHere,
  formatMomentAt,
  parseOffsetMinutes,
} from './deployment-view.ts';
import { failureText } from './failure.ts';
import { CAMERA_TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type Result = Schemas['RetrievalResult'];

function cameraOf(cameras: Names['cameras'], camera: string | null): string {
  return cameras.find((item) => item.camera === camera)?.identifier ?? '';
}

/**
 * Warns what stops counting and deletes the deployment (UC-13 Delete, E3.1, V17.1).
 *
 * @param props - The deployment, the cameras and the handlers.
 * @returns The dialog.
 */
export function DeleteDialog({
  member,
  detail,
  name,
  cameras,
  onClose,
  onDone,
}: ActDialogProps & Pick<Names, 'cameras'>): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [reads, setReads] = useState(0);
  const [reopen, setReopen] = useState(false);
  const found: Loaded<{
    readonly warning: Schemas['DeploymentDeletionWarning'];
    readonly offer: Schemas['ReopenOffer'];
  }> = useLoaded(
    async () => {
      const asked = { coordinator: member, deployment: detail.deployment };
      const warning = await api.call('/field_register/get_deployment_deletion_warning', asked);
      if (warning.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(warning) };
      }
      const offer = await api.call('/field_register/get_reopen_offer', asked);
      return offer.outcome === CallOutcome.Done
        ? { kind: 'ready', value: { warning: warning.answer, offer: offer.answer } }
        : { kind: 'failed', message: failureText(offer) };
    },
    `${detail.deployment}/${String(reads)}`,
  );
  const ready = found.kind === 'ready' ? found.value : undefined;
  const media = ready === undefined ? 0 : ready.warning.photo_count + ready.warning.video_count;

  const send = async (): Promise<void> => {
    if (ready === undefined) {
      return;
    }
    await act.run(async () => {
      const deleted = await api.call('/field_register/delete_deployment', {
        coordinator: member,
        deployment: detail.deployment,
        // Media that arrived after she ticked the box withdraws the offer and hides the box.
        reopen_replaced_deployment: reopen && ready.offer.offer_available,
        warning_confirmed: media > 0,
      });
      if (deleted.outcome === CallOutcome.Done) {
        onDone({ notice: DELETE_TEXTS.saved(name), select: null });
        return;
      }
      if (exceptionOf(deleted) === 'WarningNotConfirmed') {
        // Media arrived since the warning was read, so she reads it again before she confirms.
        setReads((count) => count + 1);
        return;
      }
      act.setFailure(refusalText(deleted));
    });
  };

  const offer = ready?.offer;
  const replaced = offer?.replaced_deployment ?? undefined;
  const status = offer?.replaced_camera_status ?? undefined;
  // UC-13 V17 speaks only of a deployment without media that took another camera's place that
  // day. The core also answers the station's previous deployment for every other case.
  const swapped = replaced !== undefined && media === 0 && replacedSameDay(detail, replaced);
  return (
    <DialogFrame
      onClose={onClose}
      title={media > 0 ? DELETE_TEXTS.withMedia(media) : DELETE_TEXTS.title(name)}
      description={
        media > 0 && ready !== undefined
          ? DELETE_TEXTS.answers(ready.warning.answer_count)
          : DELETE_TEXTS.empty
      }
      icon={<Glyph name="trash" />}
      danger
    >
      <form className="deployments__dialog-form" onSubmit={submitted(send)} noValidate>
        {found.kind === 'loading' ? <p>{ACT_TEXTS.loading}</p> : null}
        {ready !== undefined && ready.warning.open_batch_holds.length > 0 ? (
          <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
            {DELETE_TEXTS.batches(ready.warning.open_batch_holds)}
          </Banner>
        ) : null}
        {offer?.offer_available === true && replaced !== undefined ? (
          <label className="deployments__tick">
            <input
              type="checkbox"
              checked={reopen}
              onChange={(event) => {
                setReopen(event.target.checked);
              }}
            />
            {DELETE_TEXTS.reopen(replaced.code ?? '', cameraOf(cameras, replaced.camera))}
          </label>
        ) : null}
        {swapped && offer?.offer_available === false && status !== undefined ? (
          <p className="deployments__outside">
            {cameraIs(
              cameraOf(cameras, status.camera),
              CAMERA_TEXTS.state[status.state],
              status.station,
            )}{' '}
            {DELETE_TEXTS.noReopen}
          </p>
        ) : null}
        {media > 0 ? <p className="deployments__outside">{DELETE_TEXTS.move}</p> : null}
        <FailureBanner message={found.kind === 'failed' ? found.message : act.failure} />
        <DialogActions
          confirmLabel={media > 0 ? DELETE_TEXTS.confirmAnyway : DELETE_TEXTS.confirm}
          confirmIcon={<Glyph name="trash" />}
          busy={act.busy}
          danger
        />
      </form>
    </DialogFrame>
  );
}

/** What the restore dialog takes. */
export interface RestoreDialogProps extends Pick<Names, 'cameras'> {
  readonly member: PersonId;
  readonly deleted: DeploymentSummary;
  readonly needsFix: boolean;
  readonly name: string;
  readonly onClose: () => void;
  readonly onDone: (done: ActDone) => void;
}

// What the restore dialog reads before she decides.
interface RestoreBasis {
  readonly offset: number;
  readonly conflicts: readonly RestoreConflict[];
  /** The last photo or video with a confirmed time, which the new end cannot precede. */
  readonly kept: string | null;
}

/**
 * Restores a deleted deployment, after the fixes of its conflicts (UC-13 V10.1, E13).
 *
 * @param props - The deleted deployment, the cameras and the handlers.
 * @returns The dialog.
 */
export function RestoreDialog({
  member,
  deleted,
  needsFix,
  name,
  cameras,
  onClose,
  onDone,
}: RestoreDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [reads, setReads] = useState(0);
  const [end, setEnd] = useState<string | undefined>();
  const [code, setCode] = useState<string | undefined>();
  const [result, setResult] = useState<Result>('RetrievedWorking');
  const [problem, setProblem] = useState<string | undefined>();
  // A summary writes its moments in UTC, so the place's offset comes from the deployment's page.
  // A refusal for a conflict that appeared since the list was read raises `reads`, and the
  // conflicts are then read whatever the list said (UC-13 E13.1).
  const basis: Loaded<RestoreBasis> = useLoaded(
    async () => {
      const asked = { coordinator: member, deployment: deleted.deployment };
      const page = await api.call('/field_register/get_deployment', {
        deployment: deleted.deployment,
        member,
      });
      if (page.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(page) };
      }
      const offset = parseOffsetMinutes(page.answer.utc_offset);
      if (!needsFix && reads === 0) {
        return { kind: 'ready', value: { offset, conflicts: [], kept: null } };
      }
      const read = await api.call('/field_register/list_deployment_restore_conflicts', asked);
      if (read.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(read) };
      }
      const bounds = await api.call('/media/get_media_time_bounds', asked);
      return {
        kind: 'ready',
        value: {
          offset,
          conflicts: read.answer,
          kept:
            bounds.outcome === CallOutcome.Done ? bounds.answer.last_confirmed_medium_time : null,
        },
      };
    },
    `${deleted.deployment}/${String(reads)}`,
  );
  const ready = basis.kind === 'ready' ? basis.value : undefined;
  const offset = ready?.offset ?? 0;
  const found = ready?.conflicts ?? [];
  const plan = restorePlan(found);
  const endValue = end ?? (plan.end === undefined ? '' : localInput(plan.end, offset));
  const codeValue = code ?? plan.code ?? '';
  const needsEnd = plan.end !== undefined;
  const needsCode = plan.code !== undefined;
  const at = (moment: string): string => formatMomentAt(moment, offset);

  const describe = (conflict: RestoreConflict): string => {
    const other = conflict.conflicting_deployment;
    const camera = conflict.camera_status;
    switch (conflict.kind) {
      case 'CameraUnavailable':
        return RESTORE_TEXTS.cameraUnavailable(
          camera === null ? '' : CAMERA_TEXTS.state[camera.state],
          camera?.station ?? null,
          camera?.since === null || camera === null
            ? ''
            : formatDayHere(`${camera.since}T12:00:00`),
        );
      case 'PeriodOverlap':
        return RESTORE_TEXTS.overlap(other?.code ?? '', other === null ? '' : at(other.start));
      case 'IdentifierTaken':
        return RESTORE_TEXTS.identifierTaken;
      case 'NameTaken':
        return RESTORE_TEXTS.nameTaken;
    }
  };

  // UC-13 V10.2: the banner says what came back, and offers the undo while nothing depends on it.
  const report = async (): Promise<void> => {
    const outcome = await api.call('/field_register/get_restore_outcome', {
      coordinator: member,
      deployment: deleted.deployment,
    });
    if (outcome.outcome !== CallOutcome.Done) {
      onDone({
        result: { title: RESULT_TEXTS.restored(name), lines: [] },
        select: deleted.deployment,
      });
      return;
    }
    const detail = outcome.answer.deployment;
    const status = await api.call('/field_register/get_camera_status', {
      coordinator: member,
      camera: detail.camera,
    });
    const lines = [
      detail.end === null ? RESULT_TEXTS.open : RESULT_TEXTS.end(at(detail.end)),
      RESULT_TEXTS.media(detail.media_count),
      RESULT_TEXTS.nights(
        detail.trap_nights,
        detail.end === null ? '' : formatDay(localInput(detail.end, offset).slice(0, 10)),
      ),
      status.outcome === CallOutcome.Done
        ? RESULT_TEXTS.camera(
            cameraOf(cameras, detail.camera),
            CAMERA_TEXTS.state[status.answer.state],
            status.answer.station,
            status.answer.since === null ? '' : formatDay(status.answer.since),
          )
        : undefined,
    ].filter((line) => line !== undefined);
    onDone({
      result: {
        title: RESULT_TEXTS.restored(name),
        lines,
        undo: outcome.answer.undo_available ? { deployment: deleted.deployment, name } : undefined,
      },
      select: deleted.deployment,
    });
  };

  const send = async (): Promise<void> => {
    if (ready === undefined || plan.unresolved) {
      return;
    }
    const missing =
      needsEnd && endValue === ''
        ? RESTORE_TEXTS.needsEnd
        : needsCode && codeValue.trim() === ''
          ? RESTORE_TEXTS.needsCode
          : undefined;
    setProblem(missing);
    if (missing !== undefined) {
      return;
    }
    await act.run(async () => {
      const restored = await api.call('/field_register/restore_deployment', {
        coordinator: member,
        deployment: deleted.deployment,
        fixes:
          needsEnd || needsCode
            ? {
                ended_at: needsEnd ? momentOf(endValue, offset) : null,
                retrieval_result: needsEnd ? result : null,
                new_readable_code: needsCode ? codeValue.trim() : null,
              }
            : null,
      });
      if (restored.outcome === CallOutcome.Done) {
        await report();
      } else {
        if (exceptionOf(restored) === 'RestoreConflictUnresolved') {
          setReads((count) => count + 1);
        }
        act.setFailure(refusalText(restored));
      }
    });
  };

  return (
    <DialogFrame
      onClose={onClose}
      title={RESTORE_TEXTS.title(name)}
      description={needsFix || found.length > 0 ? RESTORE_TEXTS.conflicting : RESTORE_TEXTS.plain}
      icon={<Glyph name="arrow-counter-clockwise" />}
    >
      <form className="deployments__dialog-form" onSubmit={submitted(send)} noValidate>
        {basis.kind === 'loading' ? <p>{ACT_TEXTS.loading}</p> : null}
        {found.map((conflict, index) => (
          <Banner
            key={`${conflict.kind}-${String(index)}`}
            tone={BannerTone.Warning}
            icon={<Glyph name="warning" />}
          >
            {[
              describe(conflict),
              conflict.proposed_fix === null
                ? RESTORE_TEXTS.noFix
                : typeof conflict.proposed_fix.ended_at === 'string'
                  ? RESTORE_TEXTS.proposedEnd(at(conflict.proposed_fix.ended_at))
                  : RESTORE_TEXTS.proposedCode(conflict.proposed_fix.new_readable_code ?? ''),
            ].join(' ')}
          </Banner>
        ))}
        {plan.unresolved ? null : (
          <div className="deployments__fields">
            {plan.end === undefined ? null : (
              <>
                <p className="deployments__outside">
                  {RESTORE_TEXTS.endRange(at(ready?.kept ?? deleted.start), at(plan.end))}
                </p>
                <TextField
                  label={RESTORE_TEXTS.end(name)}
                  type="datetime-local"
                  value={endValue}
                  onChange={(event) => {
                    setEnd(event.target.value);
                    setProblem(undefined);
                  }}
                />
                <Labelled label={RESTORE_TEXTS.result} wide>
                  <SegmentedControl<Result>
                    label={RESTORE_TEXTS.result}
                    layout={SegmentLayout.Equal}
                    value={result}
                    onValueChange={setResult}
                    options={[
                      { value: 'RetrievedWorking', label: END_TEXTS.working },
                      { value: 'RetrievedFailed', label: END_TEXTS.failed },
                    ]}
                  />
                </Labelled>
              </>
            )}
            {needsCode ? (
              <TextField
                label={RESTORE_TEXTS.code}
                value={codeValue}
                onChange={(event) => {
                  setCode(event.target.value);
                  setProblem(undefined);
                }}
              />
            ) : null}
          </div>
        )}
        <FailureBanner
          message={basis.kind === 'failed' ? basis.message : (problem ?? act.failure)}
        />
        <DialogActions
          confirmLabel={
            plan.unresolved
              ? undefined
              : needsEnd
                ? RESTORE_TEXTS.confirmAndEnd
                : RESTORE_TEXTS.confirm
          }
          confirmIcon={<Glyph name="arrow-counter-clockwise" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

/** What the undo dialog takes. */
export interface UndoDialogProps {
  readonly member: PersonId;
  readonly deployment: string;
  readonly name: string;
  readonly onClose: () => void;
  readonly onDone: (done: ActDone) => void;
}

// The core writes the end that returns as a date; noon keeps its day in every time zone.
function dayOfValue(value: string): string {
  return formatDayHere(`${value.slice(0, 10)}T12:00:00`);
}

/**
 * Undoes a restore and its fixes, or says what blocks the undo (UC-13 V10.2, D-674, D-711).
 *
 * @param props - The restored deployment and the handlers.
 * @returns The dialog.
 */
export function UndoRestoreDialog({
  member,
  deployment,
  name,
  onClose,
  onDone,
}: UndoDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const outcome: Loaded<Schemas['RestoreOutcome']> = useLoaded(async () => {
    const read = await api.call('/field_register/get_restore_outcome', {
      coordinator: member,
      deployment,
    });
    return read.outcome === CallOutcome.Done
      ? { kind: 'ready', value: read.answer }
      : { kind: 'failed', message: failureText(read) };
  }, deployment);
  const ready = outcome.kind === 'ready' ? outcome.value : undefined;
  const blocked = ready !== undefined && ready.undo_blocked_by.length > 0;

  const send = async (): Promise<void> => {
    await act.run(async () => {
      const undone = await api.call('/field_register/undo_deployment_restore', {
        coordinator: member,
        deployment,
      });
      if (undone.outcome === CallOutcome.Done) {
        onDone({ notice: RESTORE_TEXTS.undone(name), select: null });
      } else {
        act.setFailure(refusalText(undone));
      }
    });
  };

  return (
    <DialogFrame
      onClose={onClose}
      title={RESTORE_TEXTS.undoTitle(name)}
      description={RESTORE_TEXTS.undoDescription}
      icon={<Glyph name="arrow-counter-clockwise" />}
    >
      <form className="deployments__dialog-form" onSubmit={submitted(send)} noValidate>
        {outcome.kind === 'loading' ? <p>{ACT_TEXTS.loading}</p> : null}
        {blocked ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
            {RESTORE_TEXTS.blocked}
          </Banner>
        ) : (
          <ul className="deployments__lines">
            {(ready?.undo_changes ?? []).map((raw) => {
              const { key, value } = undoChange(raw);
              const words = new Map<string, (value: string) => string>(
                Object.entries(RESTORE_TEXTS.changes),
              ).get(key);
              // A key that this version does not know is said in general, never shown raw (D-711).
              return (
                <li key={raw}>
                  {words === undefined
                    ? RESTORE_TEXTS.unknownChange
                    : words(key === 'end_returns' ? dayOfValue(value) : value)}
                </li>
              );
            })}
          </ul>
        )}
        <FailureBanner message={outcome.kind === 'failed' ? outcome.message : act.failure} />
        <DialogActions
          confirmLabel={ready === undefined || blocked ? undefined : ACT_TEXTS.undoRestore}
          confirmIcon={<Glyph name="arrow-counter-clockwise" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}
