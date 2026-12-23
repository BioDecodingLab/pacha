/**
 * The dialogs that change what a deployment records: a correction, its surveys, and the habitat
 * with the periods without work (UC-13 Update, V7, E1, E2, E4, E5, E6, E7 and E12).
 */

import { type ReactNode, useId, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { FailedCall } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { DialogActions, DialogFrame, FailureBanner, useAct } from '../cameras/CameraDialogs.tsx';
import {
  type ActDialogProps,
  Labelled,
  refusalText,
  submitted,
  WarningBanner,
} from './act-dialog.tsx';
import { ACT_TEXTS, CHANGE_TEXTS, END_TEXTS, PERIOD_TEXTS, RESULT_TEXTS } from './act-texts.ts';
import {
  changeOf,
  type DeploymentChange,
  GEOMETRY_FIELDS,
  geometryOf,
  geometryValues,
  localInput,
  momentOf,
  type PeriodCheck,
  periodProblem,
  retrievalResultOf,
} from './act-view.ts';
import { type Names, readRefusal, type ShownWarnings } from './change-refusal.ts';
import {
  durationSeconds,
  formatDayHere,
  namesOf,
  OFFSET_CHOICES,
  offsetDuration,
  offsetLabel,
  parseOffsetMinutes,
  secondsDuration,
  type SurveyListItem,
} from './deployment-view.ts';
import { CARD_TEXTS } from './texts.ts';

type Result = 'RetrievedWorking' | 'RetrievedFailed';

/** What the correction and the survey dialogs take besides what every act does. */
export interface ChangeDialogProps extends ActDialogProps, Names {
  /** `correct` edits the dates and settings, and `surveys` the surveys. */
  readonly part: 'correct' | 'surveys';
  readonly surveys: readonly SurveyListItem[];
  /** Why the stations could not be read, which leaves the station field without its choices. */
  readonly stationsFailure?: string | undefined;
}

/**
 * Corrects a deployment, or changes the surveys it belongs to (UC-13 Update, step 1; D-792).
 *
 * Only what she changed is sent, so that a correction never rewrites a field that another person
 * changed meanwhile. A new time zone is the exception: the start and the end go with it, because
 * the core keeps the instant and the fields would otherwise show another time than the saved one.
 *
 * @param props - The deployment, the part to edit, the lookups and the handlers.
 * @returns The dialog.
 */
export function ChangeDialog({
  member,
  detail,
  name,
  stale,
  part,
  surveys,
  cameras,
  stations,
  stationsFailure,
  onClose,
  onDone,
  onStale,
}: ChangeDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const groupId = useId();
  const offset = parseOffsetMinutes(detail.utc_offset);
  const settings = detail.camera_settings;
  const retrieval = retrievalResultOf(detail.end_cause);
  const before = {
    start: localInput(detail.start, offset),
    end: detail.end === null ? '' : localInput(detail.end, offset),
    offset: String(offset),
    delay: String(durationSeconds(settings.camera_delay)),
    capture: settings.capture_setting,
    setUpBy: [...(detail.set_up_by ?? [])].join(', '),
    surveys: detail.survey_efforts.map((effort) => effort.survey).sort(),
    camera: detail.camera,
    station: detail.station,
    result: retrieval,
    ...geometryValues(detail.detection_geometry),
  };
  const [values, setValues] = useState(before);
  const [problem, setProblem] = useState<string | undefined>();
  const [warnings, setWarnings] = useState<ShownWarnings | undefined>();
  const set = (patch: Partial<typeof before>): void => {
    setValues((current) => ({ ...current, ...patch }));
    setWarnings(undefined);
    setProblem(undefined);
  };

  // The fields that differ from what she opened; `null` in the others keeps them as they are.
  const changes = (): DeploymentChange | string => {
    if (values.start === '') {
      return CHANGE_TEXTS.needsStart;
    }
    // A null end tells the core to keep the one that it holds, so an emptied field would be lost.
    if (detail.end !== null && values.end === '') {
      return END_TEXTS.needsEnd;
    }
    if (!/^\d+$/.test(values.delay.trim())) {
      return CHANGE_TEXTS.badDelay;
    }
    const geometryChanged = GEOMETRY_FIELDS.some((field) => values[field] !== before[field]);
    const geometry = geometryChanged ? geometryOf(values) : null;
    if (geometry === undefined) {
      return CHANGE_TEXTS.badGeometry;
    }
    const moved = Number(values.offset);
    const rezoned = values.offset !== before.offset;
    const settingsChanged =
      values.delay.trim() !== before.delay || values.capture.trim() !== before.capture;
    const surveysChanged = values.surveys.join() !== before.surveys.join();
    const change = changeOf({
      start: rezoned || values.start !== before.start ? momentOf(values.start, moved) : null,
      end: rezoned || values.end !== before.end ? momentOf(values.end, moved) : null,
      utc_offset: rezoned ? offsetDuration(moved) : null,
      camera: values.camera === before.camera ? null : values.camera,
      station: values.station === before.station ? null : values.station,
      retrieval_result: values.result === before.result ? null : (values.result ?? null),
      detection_geometry: geometry,
      camera_settings: settingsChanged
        ? {
            ...settings,
            camera_delay: secondsDuration(Number(values.delay.trim())),
            capture_setting: values.capture.trim(),
          }
        : null,
      set_up_by: values.setUpBy === before.setUpBy ? null : [...namesOf(values.setUpBy)],
      surveys: surveysChanged ? values.surveys : null,
      acknowledged_warnings: warnings?.kinds ?? [],
    });
    const changed = Object.entries(change).some(
      ([field, value]) => field !== 'acknowledged_warnings' && value !== null,
    );
    return changed ? change : CHANGE_TEXTS.nothing;
  };

  const refuse = async (failed: FailedCall, change: DeploymentChange): Promise<void> => {
    const refused = await readRefusal(failed, {
      api,
      member,
      detail,
      change,
      cameras,
      stations,
      surveys,
    });
    if (refused.kind === 'stale') {
      onStale();
    } else if (refused.kind === 'warnings') {
      setWarnings(refused.warnings);
    } else {
      act.setFailure(refused.message);
    }
  };

  // D-784: a corrected result moves nights out of the effort or back, and PACHA says how many.
  const reportNights = async (): Promise<void> => {
    const read = await api.call('/field_register/get_deployment', {
      deployment: detail.deployment,
      member,
    });
    onDone({
      result: {
        title: RESULT_TEXTS.corrected(name),
        lines:
          read.outcome === CallOutcome.Done
            ? [
                RESULT_TEXTS.effort(detail.trap_nights, read.answer.trap_nights),
                RESULT_TEXTS.method,
              ]
            : [],
      },
    });
  };

  const send = async (): Promise<void> => {
    const change = changes();
    if (typeof change === 'string') {
      setProblem(change);
      return;
    }
    await act.run(async () => {
      const updated = await api.call('/field_register/update_deployment', {
        coordinator: member,
        deployment: detail.deployment,
        change,
      });
      if (updated.outcome !== CallOutcome.Done) {
        await refuse(updated, change);
      } else if (change.retrieval_result === null) {
        onDone({});
      } else {
        await reportNights();
      }
    });
  };

  const offsets = OFFSET_CHOICES.includes(offset) ? OFFSET_CHOICES : [...OFFSET_CHOICES, offset];
  return (
    <DialogFrame
      onClose={onClose}
      title={(part === 'correct' ? CHANGE_TEXTS.correctTitle : CHANGE_TEXTS.surveysTitle)(name)}
      description={
        part === 'correct' ? CHANGE_TEXTS.correctDescription : CHANGE_TEXTS.surveysDescription
      }
      icon={<Glyph name={part === 'correct' ? 'pencil' : 'flag'} />}
      wide={part === 'correct'}
    >
      <form className="deployments__dialog-form" onSubmit={submitted(send)} noValidate>
        {stale === undefined ? null : (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
            {stale}
          </Banner>
        )}
        {part === 'correct' ? (
          <div className="deployments__fields">
            <div className="deployments__pair">
              <SelectField
                label={CHANGE_TEXTS.camera}
                value={values.camera}
                options={cameras.map((item) => ({ value: item.camera, label: item.identifier }))}
                onValueChange={(chosen) => {
                  set({ camera: chosen });
                }}
              />
              <SelectField
                label={CHANGE_TEXTS.station}
                value={values.station}
                options={stations.map((item) => ({ value: item.station, label: item.code }))}
                onValueChange={(chosen) => {
                  set({ station: chosen });
                }}
              />
            </div>
            <div className="deployments__pair">
              <TextField
                label={CHANGE_TEXTS.start}
                type="datetime-local"
                value={values.start}
                onChange={(event) => {
                  set({ start: event.target.value });
                }}
              />
              {detail.end === null ? null : (
                <TextField
                  label={CHANGE_TEXTS.end}
                  type="datetime-local"
                  value={values.end}
                  onChange={(event) => {
                    set({ end: event.target.value });
                  }}
                />
              )}
            </div>
            <SelectField
              label={CHANGE_TEXTS.offset}
              hint={CHANGE_TEXTS.offsetHint}
              value={values.offset}
              options={offsets.map((minutes) => ({
                value: String(minutes),
                label: CARD_TEXTS.utc(offsetLabel(minutes)),
              }))}
              onValueChange={(chosen) => {
                set({ offset: chosen });
              }}
            />
            <div className="deployments__pair">
              <TextField
                label={CHANGE_TEXTS.delay}
                inputMode="numeric"
                value={values.delay}
                onChange={(event) => {
                  set({ delay: event.target.value });
                }}
              />
              <TextField
                label={CHANGE_TEXTS.capture}
                value={values.capture}
                onChange={(event) => {
                  set({ capture: event.target.value });
                }}
              />
            </div>
            <TextField
              label={CHANGE_TEXTS.setUpBy}
              hint={CHANGE_TEXTS.setUpByHint}
              value={values.setUpBy}
              onChange={(event) => {
                set({ setUpBy: event.target.value });
              }}
            />
            {values.result === undefined ? null : (
              <Labelled label={CHANGE_TEXTS.result}>
                <SegmentedControl<Result>
                  label={CHANGE_TEXTS.result}
                  value={values.result}
                  onValueChange={(chosen) => {
                    set({ result: chosen });
                  }}
                  options={[
                    { value: 'RetrievedWorking', label: END_TEXTS.working },
                    { value: 'RetrievedFailed', label: END_TEXTS.failed },
                  ]}
                />
              </Labelled>
            )}
            <fieldset className="deployments__ticks">
              <legend>{CHANGE_TEXTS.geometryLegend}</legend>
              <p className="deployments__outside">{CHANGE_TEXTS.geometryHint}</p>
              <div className="deployments__quad">
                {GEOMETRY_FIELDS.map((field) => (
                  <TextField
                    key={field}
                    label={CHANGE_TEXTS.geometry[field]}
                    inputMode="decimal"
                    value={values[field]}
                    onChange={(event) => {
                      set({ [field]: event.target.value });
                    }}
                  />
                ))}
              </div>
            </fieldset>
          </div>
        ) : (
          <fieldset className="deployments__ticks" aria-describedby={groupId}>
            <legend id={groupId}>{CHANGE_TEXTS.surveys}</legend>
            {surveys.map((survey) => (
              <label key={survey.survey} className="deployments__tick">
                <input
                  type="checkbox"
                  checked={values.surveys.includes(survey.survey)}
                  onChange={(event) => {
                    set({
                      surveys: (event.target.checked
                        ? [...values.surveys, survey.survey]
                        : values.surveys.filter((chosen) => chosen !== survey.survey)
                      ).sort(),
                    });
                  }}
                />
                {survey.name}
              </label>
            ))}
          </fieldset>
        )}
        {warnings === undefined ? null : <WarningBanner warnings={warnings} />}
        <FailureBanner message={problem ?? act.failure ?? stationsFailure} />
        <DialogActions
          confirmLabel={warnings === undefined ? CHANGE_TEXTS.confirm : ACT_TEXTS.confirmAnyway}
          confirmIcon={<Glyph name="check-circle" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

/**
 * Records the habitat of the station and a period without work (frame 788:105279; UC-13 V7, E12).
 *
 * A period that covers imported media is warned of first, and is then kept with its reason
 * (D-667). The period is recorded before the habitat, because the core can still refuse it, and
 * a refused period then saves nothing. The habitat stays in the coordinators' folder (QA-0).
 *
 * @param props - The deployment and the handlers.
 * @returns The dialog.
 */
export function PeriodDialog({ member, detail, name, onClose, onDone }: ActDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const habitatBefore = detail.place.habitat ?? '';
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [reason, setReason] = useState('');
  const [habitat, setHabitat] = useState(habitatBefore);
  const [problem, setProblem] = useState<string | undefined>();
  const [covered, setCovered] = useState<PeriodCheck | undefined>();
  // The core recorded the period but not the habitat, so a second try records the habitat only.
  const [periodSaved, setPeriodSaved] = useState(false);
  const warned = periodSaved ? undefined : covered;
  const coveredMedia = warned === undefined ? 0 : warned.photo_count + warned.video_count;
  const habitatChanged = habitat.trim() !== '' && habitat.trim() !== habitatBefore;
  const withPeriod = !periodSaved && (from !== '' || to !== '');

  const invalid = (): string | undefined => {
    if (!withPeriod && !habitatChanged) {
      return PERIOD_TEXTS.nothing;
    }
    if (withPeriod && (from === '' || to === '')) {
      return PERIOD_TEXTS.needsBoth;
    }
    // «6 to 13 July» covers 7 nights, so a period of one day covers none and the core refuses it.
    if (withPeriod && to <= from) {
      return PERIOD_TEXTS.reversed;
    }
    return coveredMedia > 0 && reason.trim() === '' ? PERIOD_TEXTS.needsReason : undefined;
  };

  // Records the period, or says why not; `false` stops the save.
  const recordPeriod = async (): Promise<boolean> => {
    const period = { start: from, end: to };
    if (covered === undefined) {
      const check = await api.call('/field_register/get_period_without_work_check', {
        coordinator: member,
        deployment: detail.deployment,
        period,
      });
      if (check.outcome !== CallOutcome.Done) {
        act.setFailure(refusalText(check));
        return false;
      }
      const found = periodProblem(check.answer);
      if (found !== undefined) {
        setProblem(
          found === 'outside'
            ? PERIOD_TEXTS.outside
            : PERIOD_TEXTS.overlap(check.answer.overlapping_deployment?.code ?? ''),
        );
        return false;
      }
      if (check.answer.photo_count + check.answer.video_count > 0) {
        setCovered(check.answer);
        return false;
      }
    }
    const recorded = await api.call('/field_register/record_period_without_work', {
      coordinator: member,
      deployment: detail.deployment,
      period,
      reason: reason.trim() === '' ? null : reason.trim(),
      warning_confirmed: covered !== undefined,
    });
    if (recorded.outcome !== CallOutcome.Done) {
      // Media imported since the check makes the core ask for the warning: check again.
      setCovered(undefined);
      act.setFailure(refusalText(recorded));
      return false;
    }
    return true;
  };

  const send = async (): Promise<void> => {
    const found = invalid();
    setProblem(found);
    if (found !== undefined) {
      return;
    }
    await act.run(async () => {
      if (withPeriod && !(await recordPeriod())) {
        return;
      }
      if (habitatChanged) {
        const recorded = await api.call('/field_register/record_habitat', {
          coordinator: member,
          station: detail.station,
          habitat: habitat.trim(),
        });
        if (recorded.outcome !== CallOutcome.Done) {
          const saved = withPeriod || periodSaved;
          setPeriodSaved(saved);
          const failure = refusalText(recorded);
          act.setFailure(saved ? PERIOD_TEXTS.habitatNotSaved(failure) : failure);
          return;
        }
      }
      onDone({ notice: PERIOD_TEXTS.saved });
    });
  };

  const changeDates = (set: (value: string) => void) => (value: string) => {
    set(value);
    setCovered(undefined);
    setProblem(undefined);
  };
  return (
    <DialogFrame
      // A period already recorded must show on the page, even when she gives up on the habitat.
      onClose={
        periodSaved
          ? () => {
              onDone({});
            }
          : onClose
      }
      title={PERIOD_TEXTS.title}
      description={`${name} · ${formatDayHere(detail.start)} – ${detail.end === null ? CARD_TEXTS.open : formatDayHere(detail.end)}`}
      icon={<Glyph name="player-pause" />}
      wide
    >
      <form className="deployments__dialog-form" onSubmit={submitted(send)} noValidate>
        <div className="deployments__fields">
          <div className="deployments__pair">
            <TextField
              label={PERIOD_TEXTS.from}
              type="date"
              optional
              disabled={periodSaved}
              value={from}
              onChange={(event) => {
                changeDates(setFrom)(event.target.value);
              }}
            />
            <TextField
              label={PERIOD_TEXTS.to}
              type="date"
              optional
              disabled={periodSaved}
              value={to}
              onChange={(event) => {
                changeDates(setTo)(event.target.value);
              }}
            />
          </div>
          <div className="deployments__pair">
            <TextField
              label={PERIOD_TEXTS.reason}
              optional
              disabled={periodSaved}
              value={reason}
              onChange={(event) => {
                setReason(event.target.value);
                setProblem(undefined);
              }}
            />
            <TextField
              label={PERIOD_TEXTS.habitat}
              optional
              value={habitat}
              onChange={(event) => {
                setHabitat(event.target.value);
                setProblem(undefined);
              }}
            />
          </div>
        </div>
        {warned === undefined ? null : (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
            {PERIOD_TEXTS.covers(
              coveredMedia,
              warned.nights_left_out,
              formatDayHere(`${from}T12:00:00`),
              formatDayHere(`${to}T12:00:00`),
              reason.trim(),
            )}
          </Banner>
        )}
        <FailureBanner message={problem ?? act.failure} />
        <DialogActions
          confirmLabel={warned === undefined ? PERIOD_TEXTS.confirm : PERIOD_TEXTS.confirmAnyway}
          confirmIcon={<Glyph name="check-circle" />}
          busy={act.busy}
          extra={
            warned === undefined ? null : (
              <Button
                variant={ButtonVariant.Soft}
                onClick={() => {
                  setCovered(undefined);
                  setFrom('');
                  setTo('');
                }}
              >
                {PERIOD_TEXTS.changePeriod}
              </Button>
            )
          }
        />
      </form>
    </DialogFrame>
  );
}
