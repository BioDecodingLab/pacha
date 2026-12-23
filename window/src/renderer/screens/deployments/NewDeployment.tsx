/**
 * The form of a new deployment (UC-13 Create, frames 54:3587 and 718:98682): two cards, «Cámara y
 * lugar» and «Ajustes de la cámara», and the save that checks what UC-13 E1, E2, E4 and E5 name
 * before it asks the core to record the deployment.
 *
 * The form keeps what the person typed as text and sends nothing until she saves. «Cancelar»
 * discards it and sends nothing (UC-13 V3).
 */

import { type ChangeEvent, type ReactNode, useEffect, useState } from 'react';

import { type PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { SelectField, type SelectOption } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { makeAndModel } from '../cameras/texts.ts';
import { formatCount, formatDay, formatPeriod } from '../surveys/texts.ts';
import {
  type CameraSummary,
  type FormValues,
  formatPosition,
  NEW_STATION,
  OFFSET_CHOICES,
  offsetLabel,
  type StationOption,
  type SurveyListItem,
} from './deployment-view.ts';
import { ConflictDialog, EntryOfferDialog, PreviousDialog } from './SaveDialogs.tsx';
import {
  type DeploymentSave,
  type PendingWarning,
  type SavedDeployment,
  useSaveDeployment,
} from './use-save-deployment.ts';
import { CAMERA_TEXTS, CHECK_TEXTS, FIELD_TEXTS, FORM_TEXTS } from './texts.ts';
import './deployments.css';

const FORM_ID = 'new-deployment-form';

/** What the form needs from the screen. */
export interface NewDeploymentProps {
  /** The coordinator who records the deployment. */
  readonly member: PersonId;
  /** The cameras of the organisation, which the camera field offers. */
  readonly cameras: readonly CameraSummary[];
  /** The surveys of the organisation, which the person ticks. */
  readonly surveys: readonly SurveyListItem[];
  /** The stations that hold deployments, which the station field offers. */
  readonly stations: readonly StationOption[];
  /** What the form holds at the start. */
  readonly initial: FormValues;
  /** Discards the form and goes back to the list. */
  readonly onCancel: () => void;
  /** Opens the screen «Cámaras», where an unregistered camera is registered (UC-13 V4). */
  readonly onGoToCameras: () => void;
  /** Opens the register's import for the entry of the placement's day (UC-13 E15). */
  readonly onRegisterEntry: (day: string) => void;
  /** Opens the dialog that registers a camera without leaving the form (UC-13 V4). */
  readonly onRegisterCamera: () => void;
  /** Called when the deployment saved and its previous deployment, if any, was named. */
  readonly onSaved: (saved: SavedDeployment, notice: string | undefined) => void;
}

function savedText(saved: SavedDeployment): string {
  const text = saved.code === undefined ? FORM_TEXTS.savedPlain : FORM_TEXTS.saved(saved.code);
  return saved.unlooked === true ? `${text} ${FORM_TEXTS.unlooked}` : text;
}

/**
 * Draws the form and runs its save.
 *
 * @param props - The lists the fields offer, the start state and the handlers.
 * @returns The page of the new deployment.
 */
export function NewDeployment(props: NewDeploymentProps): ReactNode {
  const { member, cameras, surveys, stations, initial, onCancel, onSaved } = props;
  const api = useLocalApi();
  const [values, setValues] = useState(initial);
  const save = useSaveDeployment(api, member, (saved) => {
    onSaved(saved, savedText(saved));
  });
  useScreenBar({ crumbs: [{ label: FORM_TEXTS.crumb }] });

  const { problems } = save.checks;
  const change = (patch: Partial<FormValues>): void => {
    setValues((current) => ({ ...current, ...patch }));
    // A change makes what the checks said about the old values stale, so the page asks again.
    if (save.state.kind !== 'idle' && save.state.kind !== 'busy') {
      save.reset();
    }
  };
  const text =
    (field: keyof FormValues) =>
    (event: ChangeEvent<HTMLInputElement>): void => {
      change({ [field]: event.target.value });
    };

  const cameraOptions: readonly SelectOption<string>[] = cameras
    .filter((camera) => !camera.deleted)
    .map((camera) => ({
      value: camera.camera,
      label: CAMERA_TEXTS.option(
        camera.identifier,
        makeAndModel(camera.camera_make, camera.camera_model),
        CAMERA_TEXTS.state[camera.state],
      ),
    }));
  const stationOptions: readonly SelectOption<string>[] = [
    ...stations.map((station) => ({
      value: station.station,
      label: [station.code, station.locationName].filter((part) => part !== null).join(' · '),
    })),
    { value: NEW_STATION, label: FORM_TEXTS.newStation },
  ];
  const station = stations.find((candidate) => candidate.station === values.station);
  const newStation = values.station === NEW_STATION;
  const warnings = save.state.kind === 'warnings' ? save.state.warnings : undefined;
  const busy = save.state.kind === 'busy';

  const cameraName = (camera: string | null): string | undefined =>
    cameras.find((candidate) => candidate.camera === camera)?.identifier;

  return (
    <div className="deployments__form-page">
      <PageHeader
        title={FORM_TEXTS.title}
        description={FORM_TEXTS.description}
        actions={
          <>
            <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onCancel}>
              {FORM_TEXTS.cancel}
            </Button>
            {warnings === undefined ? (
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name="check-circle" />}
                type="submit"
                form={FORM_ID}
                busy={busy}
              >
                {FORM_TEXTS.save}
              </Button>
            ) : null}
          </>
        }
      />
      {save.state.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {save.state.message}
        </Banner>
      ) : null}
      {warnings === undefined ? null : (
        <WarningBlock
          warnings={warnings}
          start={values.start}
          onConfirm={() => {
            const all = warnings.map(({ warning }) => warning);
            void save.save(values, all);
          }}
          onFix={save.reset}
        />
      )}
      <form
        id={FORM_ID}
        className="deployments__form"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          // A camera that is not Registered cannot take the deployment, so the form waits for
          // another camera instead of sending what the core must refuse (UC-13 E1). A save under
          // way ends first, so Enter pressed twice in a field sends one act.
          if (save.checks.camera === undefined && !busy) {
            void save.save(values, []);
          }
        }}
      >
        <section className="deployments__card" aria-labelledby="deployments-place-title">
          <div id="deployments-place-title">
            <CardHeader
              title={FORM_TEXTS.cameraAndPlace}
              icon={<Glyph name="camera" />}
              iconTone={TileTone.Success}
            />
          </div>
          <div className="deployments__fields">
            <ChoiceField
              label={FORM_TEXTS.camera}
              options={cameraOptions}
              value={values.camera === '' ? undefined : values.camera}
              placeholder={FORM_TEXTS.cameraPlaceholder}
              onChange={(camera) => {
                change({ camera });
              }}
              message={
                save.checks.camera ??
                (problems.camera === undefined ? undefined : FIELD_TEXTS.camera)
              }
            />
            <CameraStatusNote
              camera={values.camera}
              member={member}
              cameras={cameras}
              onUnavailable={save.setCamera}
            />
            <div className="deployments__missing-camera">
              <span>{FORM_TEXTS.cameraMissing}</span>
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="upload" />}
                onClick={props.onGoToCameras}
              >
                {FORM_TEXTS.goToCameras}
              </Button>
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="plus" />}
                onClick={props.onRegisterCamera}
              >
                {FORM_TEXTS.registerHere}
              </Button>
            </div>
            <ChoiceField
              label={FORM_TEXTS.station}
              options={stationOptions}
              value={values.station === '' ? undefined : values.station}
              placeholder={FORM_TEXTS.stationPlaceholder}
              onChange={(chosen) => {
                change({ station: chosen });
              }}
              message={problems.station === undefined ? undefined : FIELD_TEXTS.station}
            />
            {newStation ? (
              <div className="deployments__pair">
                <TextField
                  label={FORM_TEXTS.stationCode}
                  value={values.stationCode}
                  onChange={text('stationCode')}
                  check={
                    problems.stationCode === undefined
                      ? undefined
                      : { kind: 'error', message: FIELD_TEXTS.stationCode }
                  }
                />
                <TextField
                  label={FORM_TEXTS.locationName}
                  value={values.locationName}
                  onChange={text('locationName')}
                  check={
                    problems.locationName === undefined
                      ? undefined
                      : { kind: 'error', message: FIELD_TEXTS.locationName }
                  }
                />
              </div>
            ) : station === undefined ? null : (
              <p className="deployments__hint">{FORM_TEXTS.stationGroup}</p>
            )}
            {newStation || station !== undefined ? (
              <div className="deployments__pair">
                <TextField
                  label={FORM_TEXTS.latitude}
                  inputMode="decimal"
                  value={newStation ? values.latitude : String(station?.position?.latitude ?? '')}
                  disabled={!newStation}
                  onChange={text('latitude')}
                  check={coordinateCheck('latitude', problems, save.checks.coordinates)}
                />
                <TextField
                  label={FORM_TEXTS.longitude}
                  inputMode="decimal"
                  value={newStation ? values.longitude : String(station?.position?.longitude ?? '')}
                  disabled={!newStation}
                  onChange={text('longitude')}
                  check={coordinateCheck('longitude', problems, save.checks.coordinates)}
                />
              </div>
            ) : null}
            {station?.position === null || station === undefined ? null : (
              <p className="visually-hidden">{formatPosition(station.position)}</p>
            )}
            <div className="deployments__pair">
              <TextField
                label={FORM_TEXTS.start}
                type="datetime-local"
                icon={<Glyph name="calendar" />}
                value={values.start}
                onChange={text('start')}
                check={
                  problems.start === undefined
                    ? undefined
                    : { kind: 'error', message: FIELD_TEXTS.start }
                }
              />
              <OffsetField
                value={values.utcOffset}
                onChange={(utcOffset) => {
                  change({ utcOffset });
                }}
              />
            </div>
            <p className="deployments__hint">{FORM_TEXTS.utcOffsetNote}</p>
            <SurveysField
              surveys={surveys}
              ticked={values.surveys}
              missing={problems.surveys !== undefined}
              onChange={(ticked) => {
                change({ surveys: ticked });
              }}
            />
          </div>
        </section>
        <section className="deployments__card" aria-labelledby="deployments-settings-title">
          <div id="deployments-settings-title">
            <CardHeader
              title={FORM_TEXTS.cameraSettings}
              subtitle={FORM_TEXTS.cameraSettingsHint}
              icon={<Glyph name="funnel" />}
              iconTone={TileTone.Warning}
            />
          </div>
          <div className="deployments__fields">
            <TextField
              label={FORM_TEXTS.setUpBy}
              optional
              icon={<Glyph name="user" />}
              value={values.setUpBy}
              onChange={text('setUpBy')}
              aria-describedby="deployments-set-up-by-hint"
            />
            <p className="deployments__hint" id="deployments-set-up-by-hint">
              {FORM_TEXTS.setUpByHint}
            </p>
            <div className="deployments__pair">
              <TextField
                label={FORM_TEXTS.delay}
                inputMode="decimal"
                value={values.delay}
                onChange={text('delay')}
                check={
                  problems.delay === undefined
                    ? undefined
                    : { kind: 'error', message: FIELD_TEXTS.delay }
                }
              />
              <TextField
                label={FORM_TEXTS.capture}
                value={values.capture}
                onChange={text('capture')}
                check={
                  problems.capture === undefined
                    ? undefined
                    : { kind: 'error', message: FIELD_TEXTS.capture }
                }
              />
            </div>
            <div className="deployments__quad">
              <TextField
                label={FORM_TEXTS.height}
                optional
                inputMode="decimal"
                value={values.height}
                onChange={text('height')}
              />
              <TextField
                label={FORM_TEXTS.tilt}
                optional
                inputMode="decimal"
                value={values.tilt}
                onChange={text('tilt')}
              />
              <TextField
                label={FORM_TEXTS.heading}
                optional
                inputMode="decimal"
                value={values.heading}
                onChange={text('heading')}
              />
              <TextField
                label={FORM_TEXTS.distance}
                optional
                inputMode="decimal"
                value={values.distance}
                onChange={text('distance')}
              />
            </div>
            <p
              className={
                problems.geometry === undefined
                  ? 'deployments__hint'
                  : 'deployments__hint deployments__hint--error'
              }
              role={problems.geometry === undefined ? undefined : 'alert'}
            >
              {problems.geometry === undefined
                ? FORM_TEXTS.geometryNote
                : FIELD_TEXTS.geometryIncomplete}
            </p>
          </div>
        </section>
      </form>
      <SaveDialogsOf
        save={save}
        member={member}
        cameraName={cameraName}
        stations={stations}
        onRegisterEntry={props.onRegisterEntry}
        onSaved={onSaved}
      />
    </div>
  );
}

function coordinateCheck(
  field: 'latitude' | 'longitude',
  problems: ReturnType<typeof useSaveDeployment>['checks']['problems'],
  refused: string | undefined,
): { readonly kind: 'error'; readonly message: string } | undefined {
  const own = problems[field];
  if (own !== undefined) {
    return {
      kind: 'error',
      message:
        own === 'missing'
          ? field === 'latitude'
            ? FIELD_TEXTS.latitudeMissing
            : FIELD_TEXTS.longitudeMissing
          : FIELD_TEXTS.notANumber,
    };
  }
  if (refused === undefined) {
    return undefined;
  }
  // The core names no value, so the longitude carries the sentence, as frame 54:3587 draws it,
  // and the latitude only says that it needs a second look.
  return { kind: 'error', message: field === 'longitude' ? refused : CHECK_TEXTS.checkThisToo };
}

interface ChoiceFieldProps {
  readonly label: string;
  readonly options: readonly SelectOption<string>[];
  readonly value: string | undefined;
  readonly placeholder: string;
  readonly onChange: (value: string) => void;
  readonly message: string | undefined;
}

// A select takes no check, so the message sits under it, as an alert that a screen reader reads.
function ChoiceField({
  label,
  options,
  value,
  placeholder,
  onChange,
  message,
}: ChoiceFieldProps): ReactNode {
  return (
    <div className="deployments__choice">
      <SelectField
        label={label}
        options={options}
        value={value}
        placeholder={placeholder}
        onValueChange={onChange}
      />
      {message === undefined ? null : (
        <p className="deployments__error" role="alert">
          {message}
        </p>
      )}
    </div>
  );
}

function OffsetField({
  value,
  onChange,
}: {
  readonly value: string;
  readonly onChange: (value: string) => void;
}): ReactNode {
  const options = OFFSET_CHOICES.map((minutes) => ({
    value: String(minutes),
    label: `UTC${offsetLabel(minutes)}`,
  }));
  return (
    <SelectField
      label={FORM_TEXTS.utcOffset}
      options={options}
      value={value}
      onValueChange={onChange}
    />
  );
}

interface SurveysFieldProps {
  readonly surveys: readonly SurveyListItem[];
  readonly ticked: readonly string[];
  readonly missing: boolean;
  readonly onChange: (ticked: readonly string[]) => void;
}

// The surveys as ticked rows, each with its own period beside the box, so the person sees which
// nights each survey counts (D-609, frame 718:98682).
function SurveysField({ surveys, ticked, missing, onChange }: SurveysFieldProps): ReactNode {
  return (
    <fieldset className="deployments__surveys">
      <legend>{FORM_TEXTS.surveys}</legend>
      {surveys.length === 0 ? <p className="deployments__hint">{FORM_TEXTS.noSurveys}</p> : null}
      {surveys.map((survey) => {
        const on = ticked.includes(survey.survey);
        return (
          <label
            key={survey.survey}
            className={`deployments__survey${on ? ' deployments__survey--on' : ''}`}
          >
            <input
              type="checkbox"
              checked={on}
              onChange={() => {
                onChange(
                  on ? ticked.filter((id) => id !== survey.survey) : [...ticked, survey.survey],
                );
              }}
            />
            <span className="deployments__survey-name">{survey.name}</span>
            <span className="deployments__survey-period">{formatPeriod(survey.period)}</span>
          </label>
        );
      })}
      <p className="deployments__hint">{FORM_TEXTS.surveysNote}</p>
      {missing ? (
        <p className="deployments__error" role="alert">
          {FIELD_TEXTS.surveys}
        </p>
      ) : null}
    </fieldset>
  );
}

interface CameraStatusNoteProps {
  readonly camera: string;
  readonly member: PersonId;
  readonly cameras: readonly CameraSummary[];
  readonly onUnavailable: (text: string | undefined) => void;
}

// UC-13 E1: once a camera is chosen, the core says its state and where it stands; a camera that
// is not Registered cannot take a deployment, so the note names the state and the station.
function CameraStatusNote({
  camera,
  member,
  cameras,
  onUnavailable,
}: CameraStatusNoteProps): ReactNode {
  const api = useLocalApi();
  useEffect(() => {
    if (camera === '') {
      onUnavailable(undefined);
      return undefined;
    }
    let current = true;
    void api
      .call('/field_register/get_camera_status', { camera, coordinator: member })
      .then((result) => {
        if (!current) {
          return;
        }
        if (result.outcome !== CallOutcome.Done || result.answer.state === 'Registered') {
          onUnavailable(undefined);
          return;
        }
        const identifier =
          cameras.find((candidate) => candidate.camera === camera)?.identifier ?? '';
        onUnavailable(
          CAMERA_TEXTS.unavailable(
            identifier,
            CAMERA_TEXTS.state[result.answer.state],
            result.answer.station,
            result.answer.since === null ? null : formatDay(result.answer.since),
          ),
        );
      });
    return () => {
      current = false;
    };
    // The note reads again when the person picks another camera and never when the lists reload.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- cameras and the handler change on every render
  }, [camera, member, api]);
  return null;
}

interface WarningBlockProps {
  readonly warnings: readonly PendingWarning[];
  readonly start: string;
  readonly onConfirm: () => void;
  readonly onFix: () => void;
}

// The warnings of UC-13 E4 and E5, with the figures that the core gave, and the two ways out:
// keep the values as they are, or go back and correct them (frame 718:99199).
function WarningBlock({ warnings, start, onConfirm, onFix }: WarningBlockProps): ReactNode {
  return (
    <div className="deployments__warning" role="alert">
      <span className="deployments__warning-icon" aria-hidden="true">
        <Glyph name="warning" />
      </span>
      <div className="deployments__warning-body">
        {warnings.map((warning) => (
          <p key={warning.warning}>
            <WarningText warning={warning} start={start} />
          </p>
        ))}
        <div className="deployments__warning-actions">
          <Button variant={ButtonVariant.Primary} onClick={onConfirm}>
            {CHECK_TEXTS.saveAsIs}
          </Button>
          <Button variant={ButtonVariant.Soft} onClick={onFix}>
            {CHECK_TEXTS.fix}
          </Button>
        </div>
      </div>
    </div>
  );
}

function WarningText({
  warning,
  start,
}: {
  readonly warning: PendingWarning;
  readonly start: string;
}): ReactNode {
  if (warning.warning === 'FarCoordinates') {
    const distance =
      warning.distance === undefined ? '' : formatCount(Math.round(warning.distance));
    return (
      <>
        <strong>{CHECK_TEXTS.farLead}</strong>{' '}
        {distance === ''
          ? CHECK_TEXTS.farRest
          : `${CHECK_TEXTS.coordinatesFar(distance)} ${CHECK_TEXTS.farRest}`}
      </>
    );
  }
  const periods = (warning.surveyPeriods ?? [])
    .map((survey) =>
      CHECK_TEXTS.surveyPeriod(survey.name, formatDay(survey.start), formatDay(survey.end)),
    )
    .join('; ');
  return (
    <>
      <strong>{CHECK_TEXTS.outsideSurveysLead}</strong>{' '}
      {CHECK_TEXTS.outsideSurveysRest(periods, formatDay(start.slice(0, 10)), warning.nights ?? 0)}
    </>
  );
}

interface SaveDialogsOfProps {
  readonly save: DeploymentSave;
  readonly member: PersonId;
  readonly cameraName: (camera: string | null) => string | undefined;
  readonly stations: readonly StationOption[];
  readonly onRegisterEntry: (day: string) => void;
  readonly onSaved: (saved: SavedDeployment, notice: string | undefined) => void;
}

// The dialog that the save has reached, if any: the offer of an entry, the clash of dates, or
// the previous deployment.
function SaveDialogsOf({
  save,
  member,
  cameraName,
  stations,
  onRegisterEntry,
  onSaved,
}: SaveDialogsOfProps): ReactNode {
  const { state } = save;
  if (state.kind === 'entry') {
    // UC-13 E15: the entry is offered before the save, and the form keeps what she typed.
    const station = stations.find((candidate) => candidate.station === state.station);
    return (
      <EntryOfferDialog
        action="placement"
        camera={cameraName(state.camera) ?? ''}
        place={station?.locationName ?? station?.code ?? ''}
        day={state.day}
        onCorrect={save.reset}
        onRegister={() => {
          onRegisterEntry(state.day);
        }}
      />
    );
  }
  if (state.kind === 'conflicts') {
    return (
      <ConflictDialog conflicts={state.conflicts} cameraName={cameraName} onClose={save.reset} />
    );
  }
  if (state.kind === 'previous') {
    return (
      <PreviousDialog
        member={member}
        deployment={state.deployment}
        proposed={state.proposed}
        stationDeployments={state.stationDeployments}
        cameraName={cameraName}
        onDone={(notice) => {
          onSaved(state.saved, `${savedText(state.saved)} ${notice}`);
        }}
      />
    );
  }
  return null;
}
