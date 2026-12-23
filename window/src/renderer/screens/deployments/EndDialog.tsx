/**
 * The dialog that ends a deployment (frame 61:6494; UC-13 Update, V2 and V5).
 *
 * The team retrieved the card, lost the camera, or retrieved a camera whose card gives no media,
 * and each case sends a different act.
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { FailedCall } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { TextField } from '../../components/TextField.tsx';
import { exceptionOf } from '../cameras/calls.ts';
import { DialogActions, DialogFrame, FailureBanner, useAct } from '../cameras/CameraDialogs.tsx';
import {
  type ActDialogProps,
  Labelled,
  refusalText,
  submitted,
  WarningBanner,
} from './act-dialog.tsx';
import { ACT_TEXTS, END_TEXTS, MEDIA_BOUNDS, RESULT_TEXTS } from './act-texts.ts';
import { changeOf, localInput, mediaBoundsText, momentOf, nightsOf } from './act-view.ts';
import { type Names, readRefusal, type ShownWarnings } from './change-refusal.ts';
import {
  type DeploymentDetail,
  formatDayHere,
  formatMomentAt,
  parseOffsetMinutes,
} from './deployment-view.ts';
import { CAMERA_TEXTS } from './texts.ts';

/** How the deployment ended. */
export const EndMode = { Retrieved: 'retrieved', Lost: 'lost', Card: 'card' } as const;
export type EndMode = (typeof EndMode)[keyof typeof EndMode];

type Result = 'RetrievedWorking' | 'RetrievedFailed';
type Loss = 'lost' | 'stolen';

/** What the end dialog takes besides what every act does. */
export interface EndDialogProps extends ActDialogProps, Names {
  /** The case chosen when the dialog opens. */
  readonly mode: EndMode;
  /** The present moment, which proposes the end and dates the record of a loss. */
  readonly now: Date;
}

interface Errors {
  readonly end?: string | undefined;
  readonly reason?: string | undefined;
  readonly lastWorking?: string | undefined;
}

/**
 * Asks when and how the deployment ended, and records it.
 *
 * @param props - The deployment, the chosen case and the handlers.
 * @returns The dialog.
 */
export function EndDialog({
  member,
  detail,
  name,
  camera,
  stale,
  mode: firstMode,
  now,
  cameras,
  stations,
  onClose,
  onDone,
  onStale,
}: EndDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const offset = parseOffsetMinutes(detail.utc_offset);
  const [mode, setMode] = useState<EndMode>(firstMode);
  const [end, setEnd] = useState(() => localInput(now.toISOString(), offset));
  const [result, setResult] = useState<Result>('RetrievedWorking');
  const [reason, setReason] = useState('');
  const [loss, setLoss] = useState<Loss>('lost');
  const [lastWorking, setLastWorking] = useState('');
  const [errors, setErrors] = useState<Errors>({});
  const [warnings, setWarnings] = useState<ShownWarnings | undefined>();
  // The core recorded the end but not the reason, so a second try records the reason only.
  const [ended, setEnded] = useState(false);

  // UC-13 E6.1: a last date before the confirmed photos states their times.
  const refuseLoss = async (failed: FailedCall): Promise<void> => {
    let message = refusalText(failed);
    if (exceptionOf(failed) === 'LastVerifiedWorkingTooEarly') {
      const bounds = await api.call('/media/get_media_time_bounds', {
        coordinator: member,
        deployment: detail.deployment,
      });
      if (bounds.outcome === CallOutcome.Done) {
        message = `${message} ${mediaBoundsText(bounds.answer, offset, MEDIA_BOUNDS)}`.trim();
      }
    }
    act.setFailure(message);
  };

  // Reads the deployment and its camera again, and says what the end changed.
  const report = async (): Promise<void> => {
    const read = await api.call('/field_register/get_deployment', {
      deployment: detail.deployment,
      member,
    });
    if (read.outcome !== CallOutcome.Done) {
      onDone({ result: { title: RESULT_TEXTS.ended(name), lines: [] } });
      return;
    }
    const status = await api.call('/field_register/get_camera_status', {
      coordinator: member,
      camera: detail.camera,
    });
    const since = status.outcome === CallOutcome.Done ? status.answer.since : null;
    const lines = resultLines(detail, read.answer, {
      camera,
      since: since === null ? '' : formatDayHere(`${since}T12:00:00`),
      offset,
    });
    onDone({ result: { title: RESULT_TEXTS.ended(name), lines } });
  };

  const recordLoss = async (): Promise<void> => {
    if (lastWorking === '') {
      setErrors({ lastWorking: END_TEXTS.needsLastWorking });
      return;
    }
    setErrors({});
    await act.run(async () => {
      const recorded = await api.call('/field_register/record_camera_event', {
        coordinator: member,
        camera: detail.camera,
        event: {
          kind: loss,
          date: localInput(now.toISOString(), offset).slice(0, 10),
          last_verified_working: lastWorking,
          reason: null,
        },
      });
      if (recorded.outcome === CallOutcome.Done) {
        await report();
      } else {
        await refuseLoss(recorded);
      }
    });
  };

  const recordEnd = async (): Promise<void> => {
    const missing: Errors = {
      end: end === '' ? END_TEXTS.needsEnd : undefined,
      reason: mode === EndMode.Card && reason.trim() === '' ? END_TEXTS.needsReason : undefined,
    };
    setErrors(missing);
    if (missing.end !== undefined || missing.reason !== undefined) {
      return;
    }
    await act.run(async () => {
      if (!ended) {
        const change = changeOf({
          end: momentOf(end, offset),
          retrieval_result: result,
          acknowledged_warnings: warnings?.kinds ?? [],
        });
        const updated = await api.call('/field_register/update_deployment', {
          coordinator: member,
          deployment: detail.deployment,
          change,
        });
        if (updated.outcome !== CallOutcome.Done) {
          const refused = await readRefusal(updated, {
            api,
            member,
            detail,
            change,
            cameras,
            stations,
            surveys: [],
          });
          if (refused.kind === 'stale') {
            onStale();
          } else if (refused.kind === 'warnings') {
            setWarnings(refused.warnings);
          } else {
            act.setFailure(refused.message);
          }
          return;
        }
      }
      if (mode === EndMode.Card) {
        const noted = await api.call('/field_register/record_deployment_without_media', {
          coordinator: member,
          deployment: detail.deployment,
          reason: reason.trim(),
        });
        if (noted.outcome !== CallOutcome.Done) {
          setEnded(true);
          // The end that she confirmed is saved, so no warning about it stays to confirm.
          setWarnings(undefined);
          act.setFailure(END_TEXTS.reasonNotSaved(refusalText(noted)));
          return;
        }
      }
      await report();
    });
  };

  return (
    <DialogFrame
      // An end already recorded must show on the page, even when she gives up on the reason.
      onClose={
        ended
          ? () => {
              onDone({});
            }
          : onClose
      }
      title={END_TEXTS.title(name)}
      description={END_TEXTS[mode](camera)}
      icon={<Glyph name="check-circle" />}
    >
      <form
        className="deployments__dialog-form deployments__end"
        onSubmit={submitted(mode === EndMode.Lost ? recordLoss : recordEnd)}
        noValidate
      >
        {stale === undefined ? null : (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
            {stale}
          </Banner>
        )}
        {mode === EndMode.Lost ? null : (
          <TextField
            label={END_TEXTS.end}
            type="datetime-local"
            value={end}
            disabled={ended}
            check={errors.end === undefined ? undefined : { kind: 'error', message: errors.end }}
            onChange={(event) => {
              setEnd(event.target.value);
              setWarnings(undefined);
            }}
          />
        )}
        {/* A recorded end waits only for its reason: another way to end would send another act. */}
        {ended ? null : (
          <Labelled label={END_TEXTS.how}>
            <SegmentedControl
              label={END_TEXTS.how}
              value={mode}
              onValueChange={(chosen) => {
                setMode(chosen);
                setErrors({});
                setWarnings(undefined);
                act.setFailure(undefined);
              }}
              options={[
                { value: EndMode.Retrieved, label: END_TEXTS.modeRetrieved },
                { value: EndMode.Lost, label: END_TEXTS.modeLost },
                { value: EndMode.Card, label: END_TEXTS.modeCard },
              ]}
            />
          </Labelled>
        )}
        {mode === EndMode.Lost ? (
          <>
            <TextField
              label={END_TEXTS.lastWorking}
              type="date"
              value={lastWorking}
              check={
                errors.lastWorking === undefined
                  ? undefined
                  : { kind: 'error', message: errors.lastWorking }
              }
              onChange={(event) => {
                setLastWorking(event.target.value);
              }}
            />
            <Labelled label={END_TEXTS.what}>
              <SegmentedControl<Loss>
                label={END_TEXTS.what}
                value={loss}
                onValueChange={setLoss}
                options={[
                  { value: 'lost', label: END_TEXTS.wasLost },
                  { value: 'stolen', label: END_TEXTS.wasStolen },
                ]}
              />
            </Labelled>
          </>
        ) : null}
        {mode === EndMode.Lost || ended ? null : (
          <Labelled label={END_TEXTS.result}>
            <SegmentedControl<Result>
              label={END_TEXTS.result}
              value={result}
              onValueChange={setResult}
              options={[
                { value: 'RetrievedWorking', label: END_TEXTS.working },
                { value: 'RetrievedFailed', label: END_TEXTS.failed },
              ]}
            />
          </Labelled>
        )}
        {mode === EndMode.Card ? (
          <TextField
            label={END_TEXTS.reason}
            hint={END_TEXTS.reasonHint}
            value={reason}
            check={
              errors.reason === undefined ? undefined : { kind: 'error', message: errors.reason }
            }
            onChange={(event) => {
              setReason(event.target.value);
            }}
          />
        ) : null}
        {mode === EndMode.Retrieved ? null : (
          <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
            {mode === EndMode.Card ? END_TEXTS.cardNote : END_TEXTS.lostNote}
          </Banner>
        )}
        {warnings === undefined ? null : <WarningBanner warnings={warnings} />}
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={warnings === undefined ? END_TEXTS.confirm : ACT_TEXTS.confirmAnyway}
          confirmIcon={<Glyph name="check-circle" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

// The lines of the banner after an end (frame 786:105435): only what this end added, with its
// nights and the method that counted them.
function resultLines(
  before: DeploymentDetail,
  after: DeploymentDetail,
  {
    camera,
    since,
    offset,
  }: { readonly camera: string; readonly since: string; readonly offset: number },
): readonly string[] {
  const known = new Set(before.effort_exclusions.map((item) => JSON.stringify(item)));
  const added = after.effort_exclusions.filter((item) => !known.has(JSON.stringify(item)));
  const idle = added
    .filter((item) => item.kind === 'PeriodWithoutWork')
    .reduce((sum, item) => sum + nightsOf(item.period), 0);
  return [
    RESULT_TEXTS.cameraSince(
      camera,
      CAMERA_TEXTS.state[after.camera_state],
      since,
      after.end_cause === 'retrieved and failed',
    ),
    after.end === null
      ? undefined
      : RESULT_TEXTS.deploymentEnd(after.code, formatMomentAt(after.end, offset)),
    ...added.flatMap(exclusionLines),
    RESULT_TEXTS.nightsAtEnd(before.trap_nights, after.trap_nights, idle),
    RESULT_TEXTS.method,
  ].filter((line) => line !== undefined);
}

// One period that the effort leaves out. Noon keeps the day of a date without a time the same
// in every time zone.
function exclusionLines(exclusion: DeploymentDetail['effort_exclusions'][number]): string[] {
  const from = formatDayHere(`${exclusion.period.start}T12:00:00`);
  const to = formatDayHere(`${exclusion.period.end}T12:00:00`);
  const nights = nightsOf(exclusion.period);
  switch (exclusion.kind) {
    case 'PeriodWithoutWork':
      return [RESULT_TEXTS.idle(from, to, nights), RESULT_TEXTS.idleStart];
    case 'NightsWorkedWithoutData':
      return [RESULT_TEXTS.noData(from, to, nights)];
    case 'UnrecoverableTime':
      // An end adds no night marked «hora no recuperable»; the card import marks them.
      return [];
  }
}

/**
 * Records why an ended deployment has no media (UC-13 V5.1), when a retrieval visit ended it, or
 * when the reason was not saved with the end.
 *
 * @param props - The deployment and the handlers.
 * @returns The dialog.
 */
export function ReasonDialog({ member, detail, name, onClose, onDone }: ActDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [reason, setReason] = useState('');
  const [missing, setMissing] = useState(false);
  const send = async (): Promise<void> => {
    setMissing(reason.trim() === '');
    if (reason.trim() === '') {
      return;
    }
    await act.run(async () => {
      const noted = await api.call('/field_register/record_deployment_without_media', {
        coordinator: member,
        deployment: detail.deployment,
        reason: reason.trim(),
      });
      if (noted.outcome === CallOutcome.Done) {
        onDone({ notice: END_TEXTS.reasonSaved });
      } else {
        act.setFailure(refusalText(noted));
      }
    });
  };
  return (
    <DialogFrame
      onClose={onClose}
      title={END_TEXTS.reasonTitle(name)}
      description={END_TEXTS.reasonDescription}
      icon={<Glyph name="image" />}
    >
      <form className="deployments__dialog-form" onSubmit={submitted(send)} noValidate>
        <TextField
          label={END_TEXTS.reason}
          hint={END_TEXTS.reasonHint}
          value={reason}
          check={missing ? { kind: 'error', message: END_TEXTS.needsReason } : undefined}
          onChange={(event) => {
            setReason(event.target.value);
            setMissing(false);
          }}
        />
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {END_TEXTS.cardNote}
        </Banner>
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={END_TEXTS.reasonConfirm}
          confirmIcon={<Glyph name="check-circle" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}
