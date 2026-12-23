/**
 * The dialogs of the surveys screen: create and change a survey, add and remove deployments,
 * delete a survey, restore it and undo the restore (UC-35).
 *
 * Each dialog reads what it must show when it opens, calls one act of the core when the person
 * confirms, and reports the outcome to the screen. The core decides every rule; a dialog only
 * shows the core's warning before the act, as UC-35 E2, E3 and V2 ask.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type SyntheticEvent, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl, SegmentLayout } from '../../components/SegmentedControl.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { failureText, type Loaded, useLoaded } from './loading.ts';
import { SurveyForm } from './SurveyForm.tsx';
import { needsTrapNightsWarning, sumNights, type TrapNightsChange } from './survey-view.ts';
import {
  DEPLOYMENT_STATE_LABELS,
  formatCount,
  formatPeriod,
  TEXTS,
  undoBlockerText,
  undoChangeText,
  type DeploymentState,
} from './texts.ts';

type Schemas = components['schemas'];

/** One survey as get_survey gives it. */
export type SurveyDetail = Schemas['SurveyDetail'];
/** One deployment of a survey, with the nights it counts there. */
export type SurveyDeployment = Schemas['SurveyDeployment'];
/** One deleted survey of list_deleted_surveys. */
export type DeletedSurveyItem = Schemas['DeletedSurveyItem'];
/** The changes of one save of update_survey. */
export type SurveyChanges = Schemas['SurveyChanges'];
/** A refusal of update_survey that its contract names (UC-35 E1, E3, E4, E5). */
export type UpdateSurveyRefusal = Schemas['UpdateSurveyRefusal'];

/** A survey just restored, whose restore the person may undo (UC-35 V2.4). */
export interface RestoredSurvey {
  /** The survey's identifier. */
  readonly survey: string;
  /** Its code, such as «PIL24». */
  readonly code: string;
  /** The name it has after the restore. */
  readonly name: string;
}

/** The dialog open on the screen, with what it acts on. */
export type SurveyDialogState =
  | { readonly kind: 'create' }
  | { readonly kind: 'edit'; readonly survey: SurveyDetail }
  | { readonly kind: 'design'; readonly survey: SurveyDetail }
  | { readonly kind: 'add'; readonly survey: SurveyDetail }
  | {
      readonly kind: 'remove';
      readonly survey: SurveyDetail;
      readonly deployment: SurveyDeployment;
    }
  | { readonly kind: 'delete'; readonly survey: SurveyDetail }
  | { readonly kind: 'restore'; readonly deleted: DeletedSurveyItem }
  | { readonly kind: 'undo'; readonly restored: RestoredSurvey };

/** What a dialog reports when its act succeeded. */
export interface DialogOutcome {
  /** The brief notice that confirms the act. */
  readonly notice: string;
  /** The survey that the screen opens next; null returns to the list; none stays where it is. */
  readonly open?: string | null | undefined;
  /** A survey just restored, whose notice offers to undo the restore. */
  readonly restored?: RestoredSurvey | undefined;
}

/** What every dialog needs from the screen. */
interface DialogContext {
  /** The person who acts. */
  readonly member: PersonId;
  /** Closes the dialog without any act (UC-35 V1). */
  readonly onClose: () => void;
  /** Closes the dialog after its act succeeded. */
  readonly onDone: (outcome: DialogOutcome) => void;
  /**
   * Tells the screen that someone else changed the survey meanwhile, so the page behind the
   * dialog reads it again and shows it as it is now (UC-35 E5).
   */
  readonly onSurveyChanged: () => void;
}

/** What the screen hands the dialogs. */
export interface SurveyDialogsProps extends DialogContext {
  /** The dialog to show, or none. */
  readonly dialog: SurveyDialogState | undefined;
}

/**
 * Draws the dialog that the state names.
 *
 * @param props - The dialog, the person and the two ways a dialog ends.
 * @returns The dialog, or nothing.
 */
export function SurveyDialogs({ dialog, ...context }: SurveyDialogsProps): ReactNode {
  switch (dialog?.kind) {
    case undefined:
      return null;
    case 'create':
    case 'edit':
    case 'design':
      return <SurveyForm dialog={dialog} {...context} />;
    case 'add':
      return <AddDeploymentsDialog survey={dialog.survey} {...context} />;
    case 'remove':
      return (
        <RemoveDeploymentDialog
          survey={dialog.survey}
          deployment={dialog.deployment}
          {...context}
        />
      );
    case 'delete':
      return <DeleteSurveyDialog survey={dialog.survey} {...context} />;
    case 'restore':
      return <RestoreSurveyDialog deleted={dialog.deleted} {...context} />;
    case 'undo':
      return <UndoRestoreDialog restored={dialog.restored} {...context} />;
  }
}

/**
 * Gives the changes of a save that changes nothing, which a dialog then fills.
 *
 * @returns Every field unchanged and no deployment added or removed.
 */
export function noChanges(): SurveyChanges {
  return {
    name: null,
    period: null,
    design: null,
    contributors: null,
    deployments_to_add: [],
    deployments_to_remove: [],
  };
}

/** What the actions at the foot of a dialog show. */
interface DialogActionsProps {
  /** The decision's label, a verb. */
  readonly confirmLabel: string;
  /** The decision's icon. */
  readonly confirmIcon: ReactNode;
  /** Whether the act destroys, which turns the decision red. */
  readonly danger?: boolean | undefined;
  /** Whether the act is under way. */
  readonly busy: boolean;
  /** Whether the decision is off, such as before anything is chosen. */
  readonly disabled?: boolean | undefined;
}

/**
 * Draws Cancel and the decision, which submits the dialog's form.
 *
 * @param props - The decision's label, icon, colour and state.
 * @returns The bar of actions.
 */
export function DialogActions({
  confirmLabel,
  confirmIcon,
  danger = false,
  busy,
  disabled = false,
}: DialogActionsProps): ReactNode {
  return (
    <ActionBar placement={ActionBarPlacement.Screen}>
      <Dialog.Close asChild>
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
          {TEXTS.cancel}
        </Button>
      </Dialog.Close>
      <Button
        type="submit"
        variant={danger ? ButtonVariant.Danger : ButtonVariant.Primary}
        icon={confirmIcon}
        busy={busy}
        disabled={disabled}
      >
        {confirmLabel}
      </Button>
    </ActionBar>
  );
}

/** What the amber box of a warning shows. */
interface WarningBoxProps {
  /** The first sentence, in bold, which states the consequence. */
  readonly title: string;
  /** The sentences that follow the first in the same paragraph, in regular weight. */
  readonly text?: string | undefined;
  /** The paragraphs and the list under it. */
  readonly children?: ReactNode;
}

/**
 * Draws the Figma's amber box that states a consequence before the person confirms.
 *
 * The box is a status region, so a screen reader reads it when it appears after a click.
 *
 * @param props - The consequence and what follows it.
 * @returns The box.
 */
export function WarningBox({ title, text, children }: WarningBoxProps): ReactNode {
  return (
    <div className="survey-warning" role="status">
      <span className="survey-warning__icon" aria-hidden="true">
        <Glyph name="warning" />
      </span>
      <div className="survey-warning__text">
        <p>
          <strong className="survey-warning__title">{title}</strong>
          {text === undefined ? null : ` ${text}`}
        </p>
        {children}
      </div>
    </div>
  );
}

/**
 * Draws the warning of UC-35 E3: the trap-nights before and after, and the reports that keep
 * their figures.
 *
 * @param props - The survey's name and the trap-nights before and after the save.
 * @returns The box.
 */
export function TrapNightsWarning({
  name,
  change,
}: {
  readonly name: string;
  readonly change: TrapNightsChange;
}): ReactNode {
  return (
    <WarningBox title={TEXTS.trapNightsChange(name, change.before, change.after)}>
      <p>{TEXTS.reportsKeepFigures}</p>
    </WarningBox>
  );
}

/**
 * Draws a failure under a dialog's fields, as an alert that a screen reader reads at once.
 *
 * @param props - The failure's text, or none.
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
 * Draws a failed read with a button that reads again.
 *
 * @param props - The failure's text and the handler of the button.
 * @returns The banner and the button.
 */
export function ReadFailure({
  message,
  onRetry,
}: {
  readonly message: string;
  readonly onRetry: () => void;
}): ReactNode {
  return (
    <div className="surveys__failure">
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
        {message}
      </Banner>
      <Button variant={ButtonVariant.Secondary} icon={<Glyph name="spinner" />} onClick={onRetry}>
        {TEXTS.retry}
      </Button>
    </div>
  );
}

/**
 * Draws the news that someone changed the survey after the dialog read it, so the act did not
 * happen and the dialog now shows what holds.
 *
 * @param props - The news, or none.
 * @returns The banner, or nothing.
 */
export function MeanwhileBanner({ message }: { readonly message: string | undefined }): ReactNode {
  return message === undefined ? null : (
    <Banner tone={BannerTone.Info} icon={<Glyph name="info" />} role="alert">
      {message}
    </Banner>
  );
}

/**
 * Gives the exception of a refusal of update_survey that its contract names, which each dialog
 * answers in its own words.
 *
 * @param result - The result of update_survey.
 * @returns The exception, or none when the call succeeded or failed for another reason.
 */
export function updateRefusal(
  result: OperationResult<'/field_register/update_survey'>,
): UpdateSurveyRefusal['exception'] | undefined {
  return result.outcome === CallOutcome.Refused && result.refusal.status === 409
    ? result.refusal.body.exception
    : undefined;
}

/** The two ways of UC-35 V3 to pick deployments. */
const AddMode = { ByDates: 'byDates', FromList: 'fromList' } as const;
type AddMode = (typeof AddMode)[keyof typeof AddMode];

// The select fields need a value for «any». Radix refuses an empty value, and no identifier or
// state of the core reads «any», so the word cannot collide with a real choice.
const ANY = 'any';

// The period filter's choice that shows two date fields, since the filter takes any period.
const BETWEEN = 'between';

/** One deployment that the coordinator may add, with the nights it would count. */
type DeploymentToAdd = Schemas['DeploymentToAdd'];

/**
 * The dialog of UC-35 V3: adds deployments to a survey by a date range or from the list.
 *
 * A date range opens on the survey's own period, and the list narrows by survey, state and
 * period (D-611). The core leaves deleted deployments out and counts each deployment's nights
 * inside the survey's period (D-228, D-609).
 *
 * @param props - The survey and the dialog's context.
 * @returns The dialog.
 */
function AddDeploymentsDialog({
  survey,
  member,
  onClose,
  onDone,
  onSurveyChanged,
}: DialogContext & { readonly survey: SurveyDetail }): ReactNode {
  const api = useLocalApi();
  const [shown, setShown] = useState(survey);
  const [revision, setRevision] = useState(0);
  const [mode, setMode] = useState<AddMode>(AddMode.ByDates);
  const [start, setStart] = useState(survey.period.start);
  const [end, setEnd] = useState(survey.period.end);
  const [fromSurvey, setFromSurvey] = useState(ANY);
  const [state, setState] = useState<DeploymentState | typeof ANY>(ANY);
  const [periodChoice, setPeriodChoice] = useState<typeof ANY | typeof BETWEEN>(ANY);
  const [listStart, setListStart] = useState(survey.period.start);
  const [listEnd, setListEnd] = useState(survey.period.end);
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const [warning, setWarning] = useState<TrapNightsChange | undefined>(undefined);
  const [meanwhile, setMeanwhile] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const datesValid = start !== '' && end !== '' && start <= end;
  const listPeriodValid =
    periodChoice === ANY || (listStart !== '' && listEnd !== '' && listStart <= listEnd);

  const surveys = useLoaded(async () => {
    const result = await api.call('/field_register/list_surveys', { member });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer.filter((item) => item.survey !== survey.survey) }
      : { kind: 'failed', message: failureText(result) };
  }, member);

  const filterKey =
    mode === AddMode.ByDates
      ? `${start}/${end}`
      : `${fromSurvey}/${state}/${periodChoice}/${listStart}/${listEnd}`;
  const candidates: Loaded<readonly DeploymentToAdd[]> = useLoaded(
    async () => {
      if (mode === AddMode.ByDates ? !datesValid : !listPeriodValid) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/field_register/list_deployments_to_add', {
        coordinator: member,
        survey: survey.survey,
        filter:
          mode === AddMode.ByDates
            ? { period: { start, end }, survey: null, camera: null, state: null, purposes: [] }
            : {
                period: periodChoice === ANY ? null : { start: listStart, end: listEnd },
                survey: fromSurvey === ANY ? null : fromSurvey,
                camera: null,
                state: state === ANY ? null : state,
                purposes: [],
              },
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${mode}/${filterKey}/${String(revision)}`,
  );

  const rows = candidates.kind === 'ready' ? candidates.value : [];
  const chosen = mode === AddMode.ByDates ? rows : rows.filter((row) => picked.has(row.deployment));
  const changes: SurveyChanges = {
    ...noChanges(),
    deployments_to_add: chosen.map((row) => row.deployment),
  };

  // Another computer changed the survey's deployments after the dialog read the trap-nights, so
  // the dialog reads them again and warns with the figures of now (UC-35 E3.1).
  const warnAgain = async (): Promise<void> => {
    const again = await api.call('/field_register/get_trap_nights_change', {
      coordinator: member,
      survey: survey.survey,
      changes,
    });
    if (again.outcome !== CallOutcome.Done) {
      setFailure(failureText(again));
      return;
    }
    setWarning(needsTrapNightsWarning(again.answer) ? again.answer : undefined);
    setMeanwhile(TEXTS.trapNightsMeanwhile);
  };

  // Someone else changed the survey, so the dialog shows it as it is now, reads the deployments
  // that it still lacks, and the person chooses again (UC-35 E5).
  const showCurrent = async (): Promise<void> => {
    const current = await api.call('/field_register/get_survey', {
      member,
      survey: survey.survey,
    });
    if (current.outcome !== CallOutcome.Done) {
      setFailure(failureText(current));
      return;
    }
    if (start === shown.period.start && end === shown.period.end) {
      setStart(current.answer.period.start);
      setEnd(current.answer.period.end);
    }
    setShown(current.answer);
    setPicked(new Set());
    setWarning(undefined);
    setRevision(revision + 1);
    setMeanwhile(TEXTS.editedMeanwhileDialog);
    onSurveyChanged();
  };

  const handleSubmit = async (event: SyntheticEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (busy || chosen.length === 0) {
      return;
    }
    setBusy(true);
    setFailure(undefined);
    setMeanwhile(undefined);
    let confirmed = warning !== undefined;
    if (!confirmed) {
      const change = await api.call('/field_register/get_trap_nights_change', {
        coordinator: member,
        survey: survey.survey,
        changes,
      });
      if (change.outcome !== CallOutcome.Done) {
        setFailure(failureText(change));
        setBusy(false);
        return;
      }
      if (needsTrapNightsWarning(change.answer)) {
        setWarning(change.answer);
        setBusy(false);
        return;
      }
      confirmed = false;
    }
    const saved = await api.call('/field_register/update_survey', {
      member,
      survey: survey.survey,
      changes,
      warning_confirmed: confirmed,
    });
    if (saved.outcome === CallOutcome.Done) {
      setBusy(false);
      onDone({ notice: TEXTS.added(chosen.length, shown.name) });
      return;
    }
    const refusal = updateRefusal(saved);
    if (refusal === 'WarningNotConfirmed') {
      await warnAgain();
    } else if (refusal === 'SurveyEditedMeanwhile') {
      await showCurrent();
    } else {
      setFailure(failureText(saved));
    }
    setBusy(false);
  };

  const period = formatPeriod(shown.period);
  let summary: ReactNode;
  if (candidates.kind === 'ready') {
    summary =
      mode === AddMode.ByDates ? (
        <>
          <strong>{TEXTS.overlappingLead(rows.length)}</strong>
          {TEXTS.overlappingRest(sumNights(rows))}
        </>
      ) : (
        TEXTS.notYetIn(rows.length, shown.name)
      );
  }
  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.addTitle(shown.name)}
      description={TEXTS.addDescription(period)}
      icon={<Glyph name="plus" />}
      width="table"
    >
      <form className="dialog__form" onSubmit={(event) => void handleSubmit(event)}>
        <MeanwhileBanner message={meanwhile} />
        <SegmentedControl
          label={TEXTS.howToAdd}
          options={[
            { value: AddMode.ByDates, label: TEXTS.byDates },
            { value: AddMode.FromList, label: TEXTS.fromList },
          ]}
          value={mode}
          onValueChange={(next) => {
            setMode(next);
            setWarning(undefined);
          }}
          layout={SegmentLayout.Equal}
        />
        {mode === AddMode.ByDates ? (
          <div className="survey-fields survey-fields--two">
            <TextField
              label={TEXTS.formStart}
              type="date"
              value={start}
              onChange={(event) => {
                setStart(event.target.value);
                setWarning(undefined);
              }}
            />
            <TextField
              label={TEXTS.formEnd}
              type="date"
              value={end}
              check={
                start !== '' && end !== '' && end < start
                  ? { kind: 'error', message: TEXTS.periodInvalid(start, end) }
                  : undefined
              }
              onChange={(event) => {
                setEnd(event.target.value);
                setWarning(undefined);
              }}
            />
          </div>
        ) : (
          <div className="survey-fields survey-fields--filters">
            <SelectField
              label={TEXTS.filterSurvey}
              optional
              options={[
                { value: ANY, label: TEXTS.anySurvey },
                ...(surveys.kind === 'ready'
                  ? surveys.value.map((item) => ({ value: item.survey, label: item.name }))
                  : []),
              ]}
              value={fromSurvey}
              onValueChange={(next) => {
                setFromSurvey(next);
                setPicked(new Set());
                setWarning(undefined);
              }}
            />
            <SelectField<DeploymentState | typeof ANY>
              label={TEXTS.filterState}
              optional
              options={[
                { value: ANY, label: TEXTS.anyState },
                ...Object.entries(DEPLOYMENT_STATE_LABELS).map(([value, label]) => ({
                  value: value as DeploymentState,
                  label,
                })),
              ]}
              value={state}
              onValueChange={(next) => {
                setState(next);
                setPicked(new Set());
                setWarning(undefined);
              }}
            />
            <SelectField<typeof ANY | typeof BETWEEN>
              label={TEXTS.filterPeriod}
              optional
              options={[
                { value: ANY, label: TEXTS.anyPeriod },
                { value: BETWEEN, label: TEXTS.betweenDates },
              ]}
              value={periodChoice}
              onValueChange={(next) => {
                setPeriodChoice(next);
                setPicked(new Set());
                setWarning(undefined);
              }}
            />
          </div>
        )}
        {mode === AddMode.FromList && periodChoice === BETWEEN ? (
          <div className="survey-fields survey-fields--two">
            <TextField
              label={TEXTS.formStart}
              type="date"
              value={listStart}
              onChange={(event) => {
                setListStart(event.target.value);
                setPicked(new Set());
                setWarning(undefined);
              }}
            />
            <TextField
              label={TEXTS.formEnd}
              type="date"
              value={listEnd}
              check={
                listStart !== '' && listEnd !== '' && listEnd < listStart
                  ? { kind: 'error', message: TEXTS.periodInvalid(listStart, listEnd) }
                  : undefined
              }
              onChange={(event) => {
                setListEnd(event.target.value);
                setPicked(new Set());
                setWarning(undefined);
              }}
            />
          </div>
        ) : null}
        {candidates.kind === 'failed' ? <FailureBanner message={candidates.message} /> : null}
        {summary === undefined ? null : <p className="survey-dialog__summary">{summary}</p>}
        {rows.length === 0 ? null : (
          <div className="survey-dialog__table">
            <table className="survey-table" aria-label={TEXTS.addDeployments}>
              <thead>
                <tr>
                  <th scope="col">{TEXTS.columnDeployment}</th>
                  <th scope="col">{TEXTS.nightsHere(period)}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.deployment}>
                    <th scope="row">
                      {mode === AddMode.ByDates ? (
                        row.code
                      ) : (
                        <label className="survey-pick">
                          <input
                            type="checkbox"
                            checked={picked.has(row.deployment)}
                            aria-label={TEXTS.pickNamed(row.code)}
                            onChange={(event) => {
                              const next = new Set(picked);
                              if (event.target.checked) {
                                next.add(row.deployment);
                              } else {
                                next.delete(row.deployment);
                              }
                              setPicked(next);
                              setWarning(undefined);
                            }}
                          />
                          {row.code}
                        </label>
                      )}
                    </th>
                    <td>{formatCount(row.nights_counted)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {candidates.kind === 'ready' && rows.length === 0 ? (
          <p className="survey-dialog__summary">{TEXTS.noneToAdd}</p>
        ) : null}
        {warning === undefined ? null : <TrapNightsWarning name={shown.name} change={warning} />}
        <FailureBanner message={failure} />
        <DialogActions
          confirmLabel={addLabel(mode, chosen.length, warning !== undefined)}
          confirmIcon={<Glyph name="plus" />}
          busy={busy}
          disabled={chosen.length === 0}
        />
      </form>
    </FrameDialog>
  );
}

function addLabel(mode: AddMode, count: number, warned: boolean): string {
  if (warned) {
    return TEXTS.addAnyway;
  }
  return mode === AddMode.ByDates ? TEXTS.addAll(count) : TEXTS.addPicked(count);
}

/**
 * The dialog that removes one deployment from a survey, with the warning of UC-35 E3 when the
 * survey's trap-nights change.
 *
 * The dialog confirms the warning only when it showed one, so update_survey refuses the
 * removal when the trap-nights changed after the dialog read them (UC-35 E3.1).
 *
 * @param props - The survey, the deployment and the dialog's context.
 * @returns The dialog.
 */
function RemoveDeploymentDialog({
  survey,
  deployment,
  member,
  onClose,
  onDone,
  onSurveyChanged,
}: DialogContext & {
  readonly survey: SurveyDetail;
  readonly deployment: SurveyDeployment;
}): ReactNode {
  const api = useLocalApi();
  const [shown, setShown] = useState(survey);
  const [revision, setRevision] = useState(0);
  const [meanwhile, setMeanwhile] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const changes: SurveyChanges = { ...noChanges(), deployments_to_remove: [deployment.deployment] };
  const change = useLoaded(
    async () => {
      const result = await api.call('/field_register/get_trap_nights_change', {
        coordinator: member,
        survey: survey.survey,
        changes,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${deployment.deployment}/${String(revision)}`,
  );
  const warned = change.kind === 'ready' && needsTrapNightsWarning(change.value);
  // After a read of the survey as it is now, its own entry gives the deployment's nights and
  // state, so the text never contradicts the warning beside it (UC-35 E5.1).
  const current = shown.deployments?.find((item) => item.deployment === deployment.deployment);
  const stillIn = shown.deployments === null || current !== undefined;
  const now = current ?? deployment;

  // Someone else changed the survey, so the dialog shows it as it is now and reads the
  // trap-nights again before the person confirms (UC-35 E5).
  const showCurrent = async (): Promise<void> => {
    const current = await api.call('/field_register/get_survey', {
      member,
      survey: survey.survey,
    });
    if (current.outcome !== CallOutcome.Done) {
      setFailure(failureText(current));
      return;
    }
    setShown(current.answer);
    setRevision(revision + 1);
    setMeanwhile(TEXTS.editedMeanwhileDialog);
    onSurveyChanged();
  };

  const handleSubmit = async (event: SyntheticEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (busy || change.kind !== 'ready' || !stillIn) {
      return;
    }
    setBusy(true);
    setFailure(undefined);
    setMeanwhile(undefined);
    const saved = await api.call('/field_register/update_survey', {
      member,
      survey: survey.survey,
      changes,
      warning_confirmed: warned,
    });
    if (saved.outcome === CallOutcome.Done) {
      setBusy(false);
      onDone({ notice: TEXTS.removed(deployment.code, shown.name) });
      return;
    }
    const refusal = updateRefusal(saved);
    if (refusal === 'WarningNotConfirmed') {
      // The trap-nights changed after the dialog read them, so it reads them again and warns
      // with the figures of now (UC-35 E3.1).
      setRevision(revision + 1);
      setMeanwhile(TEXTS.trapNightsMeanwhile);
    } else if (refusal === 'SurveyEditedMeanwhile') {
      await showCurrent();
    } else {
      setFailure(failureText(saved));
    }
    setBusy(false);
  };

  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.removeTitle(deployment.code, shown.name)}
      // The subtitle shows the deployment's state alone: frame 704:96643 puts the deployment's
      // station and period there, which SurveyDeployment does not carry, and the survey's
      // period in that place would read as the deployment's own (D-1117).
      description={DEPLOYMENT_STATE_LABELS[now.state]}
    >
      <form className="dialog__form" onSubmit={(event) => void handleSubmit(event)}>
        <MeanwhileBanner message={meanwhile} />
        <p className="survey-dialog__text">
          {stillIn
            ? TEXTS.removeText(shown.name, now.nights_counted)
            : TEXTS.notInSurvey(deployment.code, shown.name)}
        </p>
        {change.kind === 'failed' ? <FailureBanner message={change.message} /> : null}
        {warned && stillIn ? <TrapNightsWarning name={shown.name} change={change.value} /> : null}
        <FailureBanner message={failure} />
        <DialogActions
          confirmLabel={warned ? TEXTS.removeAnyway : TEXTS.removeDeployment}
          confirmIcon={<Glyph name="x-circle" />}
          danger
          busy={busy}
          disabled={change.kind !== 'ready' || !stillIn}
        />
      </form>
    </FrameDialog>
  );
}

/**
 * The dialog that deletes a survey, with the warning of UC-35 E2 when it groups deployments.
 *
 * The dialog confirms the warning only when it showed one, so delete_survey refuses the
 * deletion when another computer added a deployment meanwhile. The dialog then reads the warning
 * and the survey again and shows the new warning with the camera-nights of now (UC-35 E2.1).
 * After the deletion, the dialog reads the survey's state, as the sequence of Delete does, and
 * the screen shows the survey removed only once the core holds it deleted.
 *
 * @param props - The survey and the dialog's context.
 * @returns The dialog.
 */
function DeleteSurveyDialog({
  survey,
  member,
  onClose,
  onDone,
  onSurveyChanged,
}: DialogContext & { readonly survey: SurveyDetail }): ReactNode {
  const api = useLocalApi();
  const [shown, setShown] = useState(survey);
  const [revision, setRevision] = useState(0);
  const [meanwhile, setMeanwhile] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const warning = useLoaded(
    async () => {
      const result = await api.call('/field_register/get_survey_deletion_warning', {
        coordinator: member,
        survey: survey.survey,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${survey.survey}/${String(revision)}`,
  );
  const groups = warning.kind === 'ready' && warning.value.deployments > 0;

  const handleSubmit = async (event: SyntheticEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (busy || warning.kind !== 'ready') {
      return;
    }
    setBusy(true);
    setFailure(undefined);
    setMeanwhile(undefined);
    const deleted = await api.call('/field_register/delete_survey', {
      coordinator: member,
      survey: survey.survey,
      warning_confirmed: groups,
    });
    if (deleted.outcome === CallOutcome.Refused && deleted.refusal.status === 409) {
      // The survey gained deployments after the dialog read the warning (WarningNotConfirmed),
      // so the dialog reads the warning again and the person confirms it (UC-35 E2.1). The
      // warning names the survey's camera-nights, which the new deployments changed too, so the
      // dialog reads the survey again as well.
      const current = await api.call('/field_register/get_survey', {
        member,
        survey: survey.survey,
      });
      if (current.outcome === CallOutcome.Done) {
        setShown(current.answer);
      } else {
        setFailure(failureText(current));
      }
      setRevision(revision + 1);
      setMeanwhile(TEXTS.deletionMeanwhile);
      setBusy(false);
      onSurveyChanged();
      return;
    }
    const state =
      deleted.outcome === CallOutcome.Done
        ? await api.call('/field_register/get_survey_state', {
            coordinator: member,
            survey: survey.survey,
          })
        : deleted;
    setBusy(false);
    if (state.outcome !== CallOutcome.Done) {
      setFailure(failureText(state));
    } else if (state.answer === 'Deleted') {
      onDone({ notice: TEXTS.deleted(shown.name), open: null });
    } else {
      setFailure(TEXTS.notDeleted(shown.name));
    }
  };

  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.deleteTitle(shown.name)}
      description={`${formatPeriod(shown.period)} · ${TEXTS.deploymentsCount(
        warning.kind === 'ready' ? warning.value.deployments : (shown.deployments?.length ?? 0),
      )}`}
    >
      <form className="dialog__form" onSubmit={(event) => void handleSubmit(event)}>
        <MeanwhileBanner message={meanwhile} />
        {warning.kind === 'failed' ? <FailureBanner message={warning.message} /> : null}
        {warning.kind === 'ready' && groups ? (
          <WarningBox
            title={TEXTS.deleteGroups(warning.value.deployments)}
            // Frame 704:97303 writes the warning as one paragraph: the consequence, each
            // deployment that keeps counting in another survey, and the way back.
            text={[
              TEXTS.deleteGroupsText(shown.trap_nights),
              ...warning.value.counted_elsewhere.map((shared) =>
                TEXTS.countedElsewhere(shared.code, shared.other_survey, shared.nights),
              ),
              TEXTS.historyKept,
            ].join(' ')}
          />
        ) : null}
        {warning.kind === 'ready' && !groups ? (
          <p className="survey-dialog__text">{TEXTS.deleteEmpty}</p>
        ) : null}
        <FailureBanner message={failure} />
        <DialogActions
          confirmLabel={groups ? TEXTS.deleteAnyway : TEXTS.deleteSurvey}
          confirmIcon={<Glyph name="trash" />}
          danger
          busy={busy}
          disabled={warning.kind !== 'ready'}
        />
      </form>
    </FrameDialog>
  );
}

/**
 * The dialog of UC-35 V2: restores a deleted survey, with the fix that PACHA proposes for each
 * conflict (D-674).
 *
 * A survey meets one conflict, a new survey that took its name, and the fix is another name,
 * which the coordinator may change. A conflict that no fix resolves turns the restore off and
 * says why.
 *
 * @param props - The deleted survey and the dialog's context.
 * @returns The dialog.
 */
function RestoreSurveyDialog({
  deleted,
  member,
  onClose,
  onDone,
}: DialogContext & { readonly deleted: DeletedSurveyItem }): ReactNode {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const [typed, setTyped] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const conflicts = useLoaded(async () => {
    const result = await api.call('/field_register/list_survey_restore_conflicts', {
      coordinator: member,
      survey: deleted.survey,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, String(revision));
  const found = conflicts.kind === 'ready' ? conflicts.value : [];
  const refused = found.some((conflict) => !conflict.resolvable);
  const nameConflict = found.find((conflict) => conflict.kind === 'NameTaken');
  const name = typed ?? nameConflict?.proposed_name ?? deleted.name;

  const handleSubmit = async (event: SyntheticEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (busy || conflicts.kind !== 'ready' || refused) {
      return;
    }
    setBusy(true);
    const restored = await api.call('/field_register/restore_survey', {
      coordinator: member,
      survey: deleted.survey,
      fixes: found.map((conflict) => ({
        kind: conflict.kind,
        survey_name: conflict.kind === 'NameTaken' ? name : null,
      })),
    });
    setBusy(false);
    if (restored.outcome === CallOutcome.Done) {
      const back = nameConflict === undefined ? deleted.name : name;
      onDone({
        notice: TEXTS.restored(back),
        open: null,
        restored: { survey: deleted.survey, code: deleted.code, name: back },
      });
    } else if (restored.outcome === CallOutcome.Refused && restored.refusal.status === 409) {
      // A conflict appeared after the dialog read them, so the dialog reads them again.
      setRevision(revision + 1);
    } else {
      setFailure(failureText(restored));
    }
  };

  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.restoreTitle(deleted.name, deleted.code)}
      description={TEXTS.deletedOn(deleted.deleted_at)}
    >
      <form className="dialog__form" onSubmit={(event) => void handleSubmit(event)}>
        {conflicts.kind === 'failed' ? <FailureBanner message={conflicts.message} /> : null}
        {refused ? <FailureBanner message={TEXTS.restoreRefused} /> : null}
        {!refused && nameConflict !== undefined ? (
          <>
            <WarningBox title={TEXTS.nameTaken(deleted.name, deleted.code)} />
            <div className="survey-dialog__field">
              <TextField
                label={TEXTS.formName}
                value={name}
                onChange={(event) => {
                  setTyped(event.target.value);
                }}
              />
              <p className="survey-dialog__hint">{TEXTS.restoreHint}</p>
            </div>
          </>
        ) : null}
        {refused ? null : <p className="survey-dialog__text">{TEXTS.restoreBack}</p>}
        <FailureBanner message={failure} />
        <DialogActions
          confirmLabel={TEXTS.restore}
          confirmIcon={<Glyph name="arrow-left" />}
          busy={busy}
          disabled={conflicts.kind !== 'ready' || refused || name.trim() === ''}
        />
      </form>
    </FrameDialog>
  );
}

/**
 * The dialog that undoes a restore and its fixes in one act, after a warning of what changes
 * (UC-35 V2.4, D-674, D-711).
 *
 * When someone already changed the survey, added or removed a deployment, or exported a
 * package from it, the core names that act, and the dialog shows it in place of the decision.
 *
 * @param props - The restored survey and the dialog's context.
 * @returns The dialog.
 */
function UndoRestoreDialog({
  restored,
  member,
  onClose,
  onDone,
}: DialogContext & { readonly restored: RestoredSurvey }): ReactNode {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const preview = useLoaded(async () => {
    const result = await api.call('/field_register/get_survey_restore_undo_preview', {
      coordinator: member,
      survey: restored.survey,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, String(revision));
  const blocker = preview.kind === 'ready' ? preview.value.blocked_by : null;

  const handleSubmit = async (event: SyntheticEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (busy || preview.kind !== 'ready' || blocker !== null) {
      return;
    }
    setBusy(true);
    const undone = await api.call('/field_register/undo_survey_restore', {
      coordinator: member,
      survey: restored.survey,
    });
    setBusy(false);
    if (undone.outcome === CallOutcome.Done) {
      onDone({ notice: TEXTS.undone(restored.name), open: null });
    } else if (undone.outcome === CallOutcome.Refused && undone.refusal.status === 409) {
      // An act since the preview now blocks the undo, so the dialog reads which one.
      setRevision(revision + 1);
    } else {
      setFailure(failureText(undone));
    }
  };

  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.undoNamed(restored.code)}
      description={restored.name}
    >
      <form className="dialog__form" onSubmit={(event) => void handleSubmit(event)}>
        {preview.kind === 'failed' ? <FailureBanner message={preview.message} /> : null}
        {preview.kind === 'ready' && blocker === null ? (
          <WarningBox title={TEXTS.undoNamed(restored.code)}>
            <ul className="survey-warning__list">
              {preview.value.changes.map((change) => (
                <li key={change}>{undoChangeText(change, restored.code)}</li>
              ))}
            </ul>
          </WarningBox>
        ) : null}
        {blocker === null ? null : <FailureBanner message={undoBlockerText(blocker)} />}
        <FailureBanner message={failure} />
        <DialogActions
          confirmLabel={TEXTS.confirm}
          confirmIcon={<Glyph name="check-circle" />}
          busy={busy}
          disabled={preview.kind !== 'ready' || blocker !== null}
        />
      </form>
    </FrameDialog>
  );
}
