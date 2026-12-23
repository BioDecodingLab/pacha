/**
 * How the window words the core's refusal of a change, which ending and correcting both send.
 *
 * A refusal says only which rule failed. The figures that UC-13 asks for, such as the media
 * times or the nights outside the surveys, come from the read operations here.
 */

import type { PersonId } from '../../api/current-person.tsx';
import type { LocalApi } from '../../api/local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import type { FailedCall } from '../../api/loaded.ts';
import type { components } from '../../../shared/api/schema.ts';
import { exceptionOf } from '../cameras/calls.ts';
import { formatDay, TEXTS as SURVEY_TEXTS } from '../surveys/texts.ts';
import { refusalText } from './act-dialog.tsx';
import { MEDIA_BOUNDS, REFUSALS, WARNING_TEXTS } from './act-texts.ts';
import { type DeploymentChange, localInput, mediaBoundsText, momentOf } from './act-view.ts';
import {
  type CameraSummary,
  type DeploymentDetail,
  formatDayHere,
  parseOffsetMinutes,
  type StationOption,
  type SurveyListItem,
} from './deployment-view.ts';
import { failureText } from './failure.ts';
import { conflictSentence } from './SaveDialogs.tsx';
import { CAMERA_TEXTS, CHECK_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** The lookups that name the cameras and the stations of an answer. */
export interface Names {
  readonly cameras: readonly CameraSummary[];
  readonly stations: readonly StationOption[];
}

/** The warnings that the person reads before a change saves, and what each one says. */
export interface ShownWarnings {
  readonly kinds: DeploymentChange['acknowledged_warnings'];
  readonly lines: readonly string[];
}

/** What a refused change calls for. */
export type Refused =
  | { readonly kind: 'stale' }
  | { readonly kind: 'warnings'; readonly warnings: ShownWarnings }
  | { readonly kind: 'failure'; readonly message: string };

/** The change that was refused, and what names its parts. */
export interface RefusedChange extends Names {
  readonly api: LocalApi;
  readonly member: PersonId;
  readonly detail: DeploymentDetail;
  readonly change: DeploymentChange;
  readonly surveys: readonly SurveyListItem[];
}

/**
 * Says that a camera cannot go out, with its state, where it is and since when (UC-13 E1.1).
 *
 * @param api - The core.
 * @param member - The coordinator.
 * @param camera - The chosen camera.
 * @param cameras - The cameras, to name the chosen one.
 * @returns The sentence, or the plain refusal when the status cannot be read.
 */
export async function unavailableCameraText(
  api: LocalApi,
  member: PersonId,
  camera: string,
  cameras: readonly CameraSummary[],
): Promise<string> {
  const status = await api.call('/field_register/get_camera_status', {
    coordinator: member,
    camera,
  });
  if (status.outcome !== CallOutcome.Done) {
    return REFUSALS.CameraNotAvailable;
  }
  const { state, station, since } = status.answer;
  // The status gives the station's code, not its identifier.
  return CAMERA_TEXTS.unavailable(
    cameras.find((item) => item.camera === camera)?.identifier ?? '',
    CAMERA_TEXTS.state[state],
    station,
    since === null ? null : formatDay(since),
  );
}

/**
 * Names each date that clashes, with the other deployment of an overlap (UC-13 E2.1).
 *
 * @param api - The core.
 * @param member - The coordinator.
 * @param dates - The dates that were refused.
 * @param cameras - The cameras, to name the other deployment.
 * @returns The sentences, or the plain refusal when the core names no clash.
 */
export async function dateConflictsText(
  api: LocalApi,
  member: PersonId,
  dates: Schemas['DatesToCheck'],
  cameras: readonly CameraSummary[],
): Promise<string> {
  const read = await api.call('/field_register/list_date_conflicts', {
    coordinator: member,
    dates,
  });
  if (read.outcome !== CallOutcome.Done || read.answer.length === 0) {
    return REFUSALS.DatesConflict;
  }
  const nameOf = (camera: string | null): string | undefined =>
    cameras.find((item) => item.camera === camera)?.identifier;
  return read.answer.map((conflict) => conflictSentence(conflict, nameOf)).join(' ');
}

/**
 * Reads what a refused change calls for: a new read of the page, a warning with its figures, or
 * the sentence of the refusal.
 *
 * @param failed - The refused or failed call.
 * @param refused - The change and what names its parts.
 * @returns What the dialog does next.
 */
export async function readRefusal(failed: FailedCall, refused: RefusedChange): Promise<Refused> {
  const { api, member, detail, change } = refused;
  const offset = parseOffsetMinutes(change.utc_offset ?? detail.utc_offset);
  const failure = (message: string): Refused => ({ kind: 'failure', message });
  switch (exceptionOf(failed)) {
    case 'DeploymentEditedMeanwhile':
      return { kind: 'stale' };
    case 'WarningNotConfirmed':
      return warningsOf(refused, offset);
    case 'CameraNotAvailable':
      return failure(
        change.camera === null
          ? refusalText(failed)
          : await unavailableCameraText(api, member, change.camera, refused.cameras),
      );
    case 'DatesConflict':
      return failure(
        await dateConflictsText(
          api,
          member,
          {
            camera: change.camera ?? detail.camera,
            deployment: detail.deployment,
            start: change.start ?? detail.start,
            end: change.end ?? detail.end,
            visit_moment: null,
          },
          refused.cameras,
        ),
      );
    case 'DatesExcludeImportedMedia': {
      // UC-13 E6.1: the refusal states the media times, so that she corrects the date.
      const bounds = await api.call('/media/get_media_time_bounds', {
        coordinator: member,
        deployment: detail.deployment,
      });
      const times =
        bounds.outcome === CallOutcome.Done
          ? mediaBoundsText(bounds.answer, offset, MEDIA_BOUNDS)
          : '';
      return failure(`${refusalText(failed)} ${times}`.trim());
    }
    default:
      return failure(refusalText(failed));
  }
}

// The window confirms only a warning that she read, so each kind comes with its own lines and a
// kind without lines is never confirmed (D-792).
async function warningsOf(refused: RefusedChange, offset: number): Promise<Refused> {
  const { api, member, detail, change, stations, surveys } = refused;
  const kinds: Schemas['DeploymentWarning'][] = [];
  const lines: string[] = [];
  // A change of a date or of a station never comes with a change of surveys, so both warnings
  // read the surveys that the deployment holds.
  const held = detail.survey_efforts.map((effort) => effort.survey);

  if (change.station !== null) {
    const problems = await api.call('/field_register/list_coordinate_problems', {
      coordinator: member,
      coordinates: stations.find((item) => item.station === change.station)?.position ?? null,
      surveys: held,
    });
    if (problems.outcome !== CallOutcome.Done) {
      return { kind: 'failure', message: failureText(problems) };
    }
    const far = problems.answer.find((item) => item.kind === 'FarFromOtherDeployments');
    if (far !== undefined) {
      kinds.push('FarCoordinates');
      const distance = far.distance === null ? '' : String(Math.round(far.distance));
      lines.push(
        `${CHECK_TEXTS.farLead} ${distance === '' ? '' : `${CHECK_TEXTS.coordinatesFar(distance)} `}${CHECK_TEXTS.farRest}`,
      );
    }
  }

  if (change.start !== null || change.end !== null) {
    // The core counts the nights in the place's days, so both dates go at the place's offset.
    const atPlace = (moment: string): string =>
      momentOf(localInput(moment, offset), offset) ?? moment;
    const end = change.end ?? detail.end;
    const check = await api.call('/field_register/get_survey_period_check', {
      coordinator: member,
      start: atPlace(change.start ?? detail.start),
      end: end === null ? null : atPlace(end),
      surveys: held,
    });
    if (check.outcome !== CallOutcome.Done) {
      return { kind: 'failure', message: failureText(check) };
    }
    const outside = check.answer.nights_outside_all_surveys;
    if (outside > 0) {
      kinds.push('DatesOutsideSurveyPeriods');
      // Noon keeps the day of a date without a time the same in every time zone.
      const day = (date: string): string => formatDayHere(`${date}T12:00:00`);
      lines.push(
        ...check.answer.survey_periods.map(
          (survey) =>
            `${CHECK_TEXTS.surveyPeriod(survey.survey_name, day(survey.period.start), day(survey.period.end))}.`,
        ),
        WARNING_TEXTS.outside(outside),
      );
    }
  }

  if (change.surveys !== null) {
    const before = new Set(detail.survey_efforts.map((effort) => effort.survey));
    const after = new Set(change.surveys);
    const moved = surveys.filter(
      (survey) => before.has(survey.survey) !== after.has(survey.survey),
    );
    const counted = lines.length;
    for (const survey of moved) {
      const added = after.has(survey.survey);
      const figures = await api.call('/field_register/get_trap_nights_change', {
        coordinator: member,
        survey: survey.survey,
        changes: {
          name: null,
          period: null,
          design: null,
          contributors: null,
          deployments_to_add: added ? [detail.deployment] : [],
          deployments_to_remove: added ? [] : [detail.deployment],
        },
      });
      if (figures.outcome !== CallOutcome.Done) {
        return { kind: 'failure', message: failureText(figures) };
      }
      if (figures.answer.before !== figures.answer.after) {
        lines.push(
          SURVEY_TEXTS.trapNightsChange(survey.name, figures.answer.before, figures.answer.after),
        );
      }
    }
    if (lines.length > counted) {
      kinds.push('SurveyTrapNightsChange');
      lines.push(SURVEY_TEXTS.reportsKeepFigures);
    }
  }

  return kinds.length === 0
    ? { kind: 'failure', message: REFUSALS.WarningNotConfirmed }
    : { kind: 'warnings', warnings: { kinds, lines } };
}
