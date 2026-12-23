/**
 * The save of a new deployment as a sequence of checks and one act (UC-13 Create).
 *
 * The core judges every rule, and the form wants to say which rule failed, with the figures,
 * before it saves. So the hook asks the three queries that UC-13 names for the exceptions, in
 * the order of the use case: the clashes of dates (E2), the problems of the coordinates (E4)
 * and the nights outside the surveys (E5). It then calls `create_deployment`, which checks the
 * same rules again, since another computer can change what the queries read in between
 * (docs/design/field-register.md, FR1-10). After the save it asks for the deployment that the
 * camera now has (main.create.2) and, for a station that already holds deployments, for the
 * one that the new deployment continues (V1). Before the answers of the three queries, it
 * judges `get_existing_registration`, which says that PACHA holds the placement already or
 * that an entry of Epicollect waits with it (E15).
 */

import { useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { type PersonId } from '../../api/current-person.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationAnswer,
  type OperationInput,
} from '../../api/local-api.ts';
import { failureText } from './failure.ts';
import {
  type DeploymentSummary,
  type DeploymentWarning,
  type FormProblems,
  type FormValues,
  type ReadyForm,
  readForm,
} from './deployment-view.ts';
import { checkRegistration } from './registration.ts';
import { CHECK_TEXTS, FAILURE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type DateConflicts = OperationAnswer<'/field_register/list_date_conflicts'>;
type CreateInput = OperationInput<'/field_register/create_deployment'>;

/** One warning that waits for the person's confirmation, with the figure that explains it. */
export interface PendingWarning {
  /** The warning that `create_deployment` takes as acknowledged. */
  readonly warning: DeploymentWarning;
  /** The distance in kilometres, for a coordinate far from the others. */
  readonly distance?: number | undefined;
  /** The nights outside every survey, and the surveys' periods, for the dates (UC-13 E5). */
  readonly nights?: number | undefined;
  /** The surveys' names and periods, for the dates. */
  readonly surveyPeriods?: readonly {
    readonly name: string;
    readonly start: string;
    readonly end: string;
  }[];
}

/** What the save has reached, which the form draws. */
export type SaveState =
  /** Nothing is under way. */
  | { readonly kind: 'idle' }
  /** The checks or the act are on their way. */
  | { readonly kind: 'busy' }
  /** Dates clash, so the dialog of UC-13 E2 shows them. */
  | { readonly kind: 'conflicts'; readonly conflicts: DateConflicts }
  /** Warnings wait for the person to confirm or correct (UC-13 E4 and E5). */
  | { readonly kind: 'warnings'; readonly warnings: readonly PendingWarning[] }
  /** The deployment saved and the station holds others, so the person names the previous one. */
  | {
      readonly kind: 'previous';
      /** What the screen needs to open the deployment once the person named the previous one. */
      readonly saved: SavedDeployment;
      /** The new deployment's identifier, which `join_deployment_group` takes. */
      readonly deployment: string;
      /** The deployment of the station that ended last, which the dialog proposes as the previous one. */
      readonly proposed: DeploymentSummary;
      /** Every other deployment of the station, from which the person may name another previous one. */
      readonly stationDeployments: readonly DeploymentSummary[];
    }
  /** An entry of Epicollect that waits holds this placement, so the form offers it (E15). */
  | {
      readonly kind: 'entry';
      /** The camera's identifier. */
      readonly camera: string;
      /** The station's identifier. */
      readonly station: string;
      /** The day of the placement, whose entry the register's import reads. */
      readonly day: string;
    }
  /** A call failed for a reason that the person reads. */
  | { readonly kind: 'failed'; readonly message: string };

/** What a save leaves on the form's own fields. */
export interface SaveChecks {
  /** The fields that failed their own check, before any call. */
  readonly problems: FormProblems;
  /** The text under the longitude: the coordinates the core refused (UC-13 E4). */
  readonly coordinates?: string | undefined;
  /** The text under the camera: the camera is not Registered (UC-13 E1). */
  readonly camera?: string | undefined;
}

/** What the hook gives the form. */
export interface DeploymentSave {
  /** Where the save stands. */
  readonly state: SaveState;
  /** The checks that the last save left on the fields. */
  readonly checks: SaveChecks;
  /** Saves the form; `confirmed` holds the warnings that the person already confirmed. */
  readonly save: (values: FormValues, confirmed: readonly DeploymentWarning[]) => Promise<void>;
  /** Forgets the state and the checks, so the form shows plain fields again. */
  readonly reset: () => void;
  /** Sets the checks that come from outside the save, such as the camera's state (UC-13 E1). */
  readonly setCamera: (text: string | undefined) => void;
}

/** What a save that ended well tells the screen. */
export interface SavedDeployment {
  /** The identifier of the deployment, or none when the core named none. */
  readonly deployment: string | undefined;
  /** The deployment's code, when the core gave it. */
  readonly code: string | undefined;
  /** Whether Epicollect could not be asked about an entry of this placement. */
  readonly unlooked?: boolean | undefined;
}

// What the look for a registration of the placement found, for a save that goes on or stops.
type Lookup = 'clear' | 'unlooked' | 'stop';

const NO_CHECKS: SaveChecks = { problems: {} };

/**
 * Keeps the save of one form.
 *
 * @param api - The client of the local API.
 * @param member - The coordinator who saves.
 * @param onSaved - Called once the deployment saved and its previous one, if any, was named.
 * @returns The state, the checks and the functions the form calls.
 */
export function useSaveDeployment(
  api: LocalApi,
  member: PersonId,
  onSaved: (saved: SavedDeployment) => void,
): DeploymentSave {
  const [state, setState] = useState<SaveState>({ kind: 'idle' });
  const [checks, setChecks] = useState<SaveChecks>(NO_CHECKS);
  const finish = async (ready: ReadyForm, unlooked: boolean): Promise<void> => {
    const active = await api.call('/field_register/get_active_deployment', {
      camera: ready.deployment.camera,
      coordinator: member,
    });
    const detail = active.outcome === CallOutcome.Done ? active.answer : null;
    // A new station holds no other deployment, so only a listed station can have a previous one
    // (UC-13 V1).
    if (detail !== null && ready.deployment.station !== null) {
      const proposal = await api.call('/field_register/get_proposed_previous_deployment', {
        coordinator: member,
        camera: ready.deployment.camera,
        station: ready.deployment.station,
        start: ready.deployment.start,
      });
      // The query answers 404 when it finds no deployment that starts then, and proposes none
      // when no deployment of the station ended before the new one; the new deployment stays
      // alone then, and nothing asks the person for a previous one (UC-13 V1.2).
      if (proposal.outcome === CallOutcome.Done && proposal.answer.proposed !== null) {
        setState({
          kind: 'previous',
          saved: { deployment: detail.deployment, code: detail.code, unlooked },
          deployment: proposal.answer.new_deployment,
          proposed: proposal.answer.proposed,
          stationDeployments: proposal.answer.station_deployments,
        });
        return;
      }
    }
    setState({ kind: 'idle' });
    onSaved({ deployment: detail?.deployment, code: detail?.code, unlooked });
  };

  // UC-13 E15: a placement that is registered already, or that waits in Epicollect, is not
  // saved (D-654, D-678). A new station holds none.
  const lookUp = async (ready: ReadyForm, offset: number): Promise<Lookup> => {
    const { camera, station, start } = ready.deployment;
    if (station === null) {
      return 'clear';
    }
    const day = start.slice(0, 10);
    const found = await checkRegistration(
      api,
      member,
      { camera, station, day, action: 'placement' },
      offset,
    );
    switch (found.kind) {
      case 'waiting':
        setState({ kind: 'entry', camera, station, day });
        return 'stop';
      case 'stopped':
        setState({ kind: 'failed', message: found.message });
        return 'stop';
      default:
        return found.kind;
    }
  };

  // One pass of the checks and the act. `retry` allows one more pass after a refusal of the act
  // that the queries did not foresee, so a refusal that the queries cannot explain ends in a
  // message and never in a loop.
  const run = async (
    values: FormValues,
    confirmed: readonly DeploymentWarning[],
    retry: boolean,
  ): Promise<void> => {
    const reading = readForm(values);
    if (reading.kind === 'problems') {
      setChecks({ problems: reading.problems });
      setState({ kind: 'idle' });
      return;
    }
    setChecks(NO_CHECKS);
    setState({ kind: 'busy' });
    const fail = (message: string): void => {
      setState({ kind: 'failed', message });
    };

    // UC-13 E2: the dates, against the camera's other deployments and today. The call leaves
    // at once, beside the check of E15, whose answer is judged first: a placement already
    // registered would otherwise only show as a clash of dates.
    const asked = api.call('/field_register/list_date_conflicts', {
      coordinator: member,
      dates: {
        camera: reading.deployment.camera,
        deployment: null,
        start: reading.deployment.start,
        end: null,
        visit_moment: null,
      },
    });
    const lookup = await lookUp(reading, Number(values.utcOffset));
    if (lookup === 'stop') {
      return;
    }
    const conflicts = await asked;
    if (conflicts.outcome !== CallOutcome.Done) {
      fail(failureText(conflicts));
      return;
    }
    if (conflicts.answer.length > 0) {
      setState({ kind: 'conflicts', conflicts: conflicts.answer });
      return;
    }

    // UC-13 E4: the coordinates of a new station, against the areas of the surveys.
    const warnings: PendingWarning[] = [];
    if (reading.deployment.new_station !== null) {
      const problems = await api.call('/field_register/list_coordinate_problems', {
        coordinator: member,
        coordinates: reading.coordinates ?? null,
        surveys: reading.deployment.surveys,
      });
      if (problems.outcome !== CallOutcome.Done) {
        fail(failureText(problems));
        return;
      }
      // `readForm` stops an empty coordinate before any call, so the core always gets a position
      // here, and any problem but a far value means coordinates that do not exist (UC-13 E4).
      if (problems.answer.some((problem) => problem.kind !== 'FarFromOtherDeployments')) {
        setChecks({ problems: {}, coordinates: CHECK_TEXTS.coordinatesInvalid });
        setState({ kind: 'idle' });
        return;
      }
      const far = problems.answer.find((problem) => problem.kind === 'FarFromOtherDeployments');
      if (far !== undefined) {
        warnings.push({ warning: 'FarCoordinates', distance: far.distance ?? undefined });
      }
    }

    // UC-13 E5: the nights that fall outside every survey.
    const period = await api.call('/field_register/get_survey_period_check', {
      coordinator: member,
      start: reading.deployment.start,
      end: null,
      surveys: reading.deployment.surveys,
    });
    if (period.outcome !== CallOutcome.Done) {
      fail(failureText(period));
      return;
    }
    if (period.answer.nights_outside_all_surveys > 0) {
      warnings.push({
        warning: 'DatesOutsideSurveyPeriods',
        nights: period.answer.nights_outside_all_surveys,
        surveyPeriods: period.answer.survey_periods.map((survey) => ({
          name: survey.survey_name,
          start: survey.period.start,
          end: survey.period.end,
        })),
      });
    }

    const waiting = warnings.filter(({ warning }) => !confirmed.includes(warning));
    if (waiting.length > 0) {
      setState({ kind: 'warnings', warnings: waiting });
      return;
    }

    const input: CreateInput = {
      coordinator: member,
      new_deployment: {
        ...reading.deployment,
        acknowledged_warnings: warnings.map(({ warning }) => warning),
      },
    };
    const created = await api.call('/field_register/create_deployment', input);
    switch (created.outcome) {
      case CallOutcome.Done:
        await finish(reading, lookup === 'unlooked');
        return;
      case CallOutcome.Refused:
        if (created.refusal.status !== 409) {
          fail(failureText(created));
          return;
        }
        // The core refused an act that the queries let pass, because another computer changed
        // what they read. One more pass shows the warning or the clash of now; a refusal that
        // stays after it ends in the message of its kind.
        switch (created.refusal.body.exception) {
          case 'CameraNotAvailable':
            setChecks({ problems: {}, camera: FAILURE_TEXTS.cameraNotAvailable });
            setState({ kind: 'idle' });
            return;
          case 'DeploymentAlreadyRegistered':
            fail(FAILURE_TEXTS.alreadyRegistered);
            return;
          default:
            if (retry) {
              await run(values, [], false);
            } else {
              fail(REFUSAL_TEXTS[created.refusal.body.exception]);
            }
            return;
        }
      default:
        fail(failureText(created));
    }
  };

  return {
    state,
    checks,
    save: (values, confirmed) => run(values, confirmed, true),
    reset: () => {
      setState({ kind: 'idle' });
      setChecks(NO_CHECKS);
    },
    setCamera: (text) => {
      setChecks((current) => ({ ...current, camera: text }));
    },
  };
}

const REFUSAL_TEXTS: Readonly<Record<Schemas['CreateDeploymentRefusal']['exception'], string>> = {
  CameraNotAvailable: FAILURE_TEXTS.cameraNotAvailable,
  DatesConflict: FAILURE_TEXTS.datesConflict,
  CoordinatesInvalid: FAILURE_TEXTS.coordinatesInvalid,
  WarningNotConfirmed: FAILURE_TEXTS.warningNotConfirmed,
  DeploymentAlreadyRegistered: FAILURE_TEXTS.alreadyRegistered,
};
