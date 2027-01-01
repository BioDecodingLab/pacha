/**
 * The form that creates a survey or changes one (UC-35 Create and Update).
 *
 * A coordinator gives the name, the period, the design and, on creation, the contributors; an
 * expert changes only the design (D-606). Cancel discards what was typed (UC-35 V1).
 */

import { type ReactNode, type SyntheticEvent, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { type FieldCheck, TextField } from '../../components/TextField.tsx';
import { failureText } from './loading.ts';
import { ContributorsEditor } from './ContributorsEditor.tsx';
import {
  DialogActions,
  type DialogOutcome,
  FailureBanner,
  MeanwhileBanner,
  noChanges,
  type SurveyChanges,
  type SurveyDetail,
  TrapNightsWarning,
} from './SurveyDialogs.tsx';
import {
  type ChosenContributor,
  needsTrapNightsWarning,
  periodsDiffer,
  type TrapNightsChange,
} from './survey-view.ts';
import { DESIGN_LABELS, formatPeriod, type SamplingDesign, TEXTS } from './texts.ts';

/** Which form opens: a new survey, a change by a coordinator or a change of the design alone. */
export type SurveyFormDialog =
  | { readonly kind: 'create' }
  | { readonly kind: 'edit'; readonly survey: SurveyDetail }
  | { readonly kind: 'design'; readonly survey: SurveyDetail };

/** What the form needs from the screen. */
export interface SurveyFormProps {
  /** The form to open. */
  readonly dialog: SurveyFormDialog;
  /** The person who acts. */
  readonly member: PersonId;
  /** Closes the form and discards what was typed (UC-35 V1). */
  readonly onClose: () => void;
  /** Closes the form after the save. */
  readonly onDone: (outcome: DialogOutcome) => void;
  /** Tells the screen that someone else changed the survey, so the page reads it again. */
  readonly onSurveyChanged: () => void;
}

/** The checks that the core's refusals put on the form's fields. */
interface FormChecks {
  readonly name?: FieldCheck | undefined;
  readonly end?: FieldCheck | undefined;
}

/**
 * Draws the form in a dialog and saves it through the core.
 *
 * The core checks the name and the period (UC-35 E1, E4), so the form shows its refusals next
 * to the fields they concern. A change of the period first asks the core for the trap-nights
 * before and after, and warns once when they change (UC-35 E3). When someone else changed the
 * survey meanwhile, the form shows it as it is now (UC-35 E5).
 *
 * @param props - The form, the person and the two ways it ends.
 * @returns The dialog.
 */
export function SurveyForm({
  dialog,
  member,
  onClose,
  onDone,
  onSurveyChanged,
}: SurveyFormProps): ReactNode {
  const api = useLocalApi();
  const [shown, setShown] = useState(dialog.kind === 'create' ? undefined : dialog.survey);
  const [name, setName] = useState(shown?.name ?? '');
  const [start, setStart] = useState(shown?.period.start ?? '');
  const [end, setEnd] = useState(shown?.period.end ?? '');
  const [design, setDesign] = useState<SamplingDesign | undefined>(shown?.design);
  const [contributors, setContributors] = useState<readonly ChosenContributor[]>([]);
  const [checks, setChecks] = useState<FormChecks>({});
  const [warning, setWarning] = useState<TrapNightsChange | undefined>(undefined);
  const [meanwhile, setMeanwhile] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const designOnly = dialog.kind === 'design';
  const complete = name.trim() !== '' && start !== '' && end !== '' && design !== undefined;

  const refuseName = async (): Promise<void> => {
    const holder = await api.call('/field_register/get_survey_by_name', {
      coordinator: member,
      name,
    });
    setChecks({
      name: {
        kind: 'error',
        message:
          holder.outcome === CallOutcome.Done
            ? TEXTS.nameInUse(holder.answer.code, holder.answer.name)
            : TEXTS.nameInUseUnknown(name),
      },
    });
  };

  const create = async (chosen: SamplingDesign): Promise<void> => {
    const created = await api.call('/field_register/create_survey', {
      coordinator: member,
      survey: {
        name,
        period: { start, end },
        design: chosen,
        contributors: contributors.map((chosenContributor) => chosenContributor.entry),
      },
    });
    if (created.outcome === CallOutcome.Refused && created.refusal.status === 409) {
      if (created.refusal.body.exception === 'SurveyNameInUse') {
        await refuseName();
      } else {
        setChecks({ end: { kind: 'error', message: TEXTS.periodInvalid(start, end) } });
      }
      return;
    }
    if (created.outcome !== CallOutcome.Done) {
      setFailure(failureText(created));
      return;
    }
    // The core gives the new survey's identifier and code through its name, which is unique
    // among the surveys that are not deleted (UC-35 main-create.2).
    const made = await api.call('/field_register/get_survey_by_name', {
      coordinator: member,
      name,
    });
    if (made.outcome === CallOutcome.Done) {
      onDone({
        notice: TEXTS.created(made.answer.name, made.answer.code),
        open: made.answer.survey,
      });
    } else {
      setFailure(failureText(made));
    }
  };

  const update = async (survey: SurveyDetail, chosen: SamplingDesign): Promise<void> => {
    const period = { start, end };
    const changes: SurveyChanges = {
      ...noChanges(),
      name: !designOnly && name !== survey.name ? name : null,
      period: !designOnly && periodsDiffer(period, survey.period) ? period : null,
      design: chosen === survey.design ? null : chosen,
    };
    let confirmed = warning !== undefined;
    if (!confirmed && changes.period !== null) {
      const change = await api.call('/field_register/get_trap_nights_change', {
        coordinator: member,
        survey: survey.survey,
        changes,
      });
      if (change.outcome !== CallOutcome.Done) {
        setFailure(failureText(change));
        return;
      }
      if (needsTrapNightsWarning(change.answer)) {
        setWarning(change.answer);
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
      onDone({ notice: TEXTS.saved(name) });
      return;
    }
    if (saved.outcome !== CallOutcome.Refused || saved.refusal.status !== 409) {
      setFailure(failureText(saved));
      return;
    }
    switch (saved.refusal.body.exception) {
      case 'SurveyNameInUse':
        await refuseName();
        return;
      case 'PeriodEndsBeforeStart':
        setChecks({ end: { kind: 'error', message: TEXTS.periodInvalid(start, end) } });
        return;
      case 'WarningNotConfirmed':
        // The trap-nights changed after the form read them, so it reads them again and warns
        // with the figures of now (UC-35 E3.1).
        await warnAgain(survey, changes);
        return;
      case 'SurveyEditedMeanwhile':
        await showCurrent(survey);
        return;
    }
  };

  const warnAgain = async (survey: SurveyDetail, changes: SurveyChanges): Promise<void> => {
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

  const showCurrent = async (survey: SurveyDetail): Promise<void> => {
    const current = await api.call('/field_register/get_survey', {
      member,
      survey: survey.survey,
    });
    if (current.outcome !== CallOutcome.Done) {
      setFailure(failureText(current));
      return;
    }
    setShown(current.answer);
    setName(current.answer.name);
    setStart(current.answer.period.start);
    setEnd(current.answer.period.end);
    setDesign(current.answer.design);
    setWarning(undefined);
    setMeanwhile(TEXTS.editedMeanwhile);
    onSurveyChanged();
  };

  const handleSubmit = async (event: SyntheticEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (busy || !complete) {
      return;
    }
    setBusy(true);
    setFailure(undefined);
    setChecks({});
    setMeanwhile(undefined);
    await (shown === undefined ? create(design) : update(shown, design));
    setBusy(false);
  };

  // Any change of a field after a warning or a refusal makes the form ask the core again.
  const edited = (): void => {
    setWarning(undefined);
    setChecks({});
  };

  let title: string = TEXTS.newSurvey;
  if (shown !== undefined) {
    title = designOnly ? TEXTS.editDesignTitle(shown.name) : TEXTS.editTitle(shown.name);
  }
  let confirmLabel: string = shown === undefined ? TEXTS.create : TEXTS.save;
  if (warning !== undefined) {
    confirmLabel = TEXTS.saveAnyway;
  }
  return (
    <FrameDialog
      onClose={onClose}
      title={title}
      description={shown === undefined ? TEXTS.listDescription : formatPeriod(shown.period)}
      icon={shown === undefined ? <Glyph name="plus" /> : <Glyph name="pencil" />}
    >
      <form className="dialog__form" onSubmit={(event) => void handleSubmit(event)}>
        <MeanwhileBanner message={meanwhile} />
        <TextField
          label={TEXTS.formName}
          value={name}
          disabled={designOnly}
          check={checks.name}
          onChange={(event) => {
            setName(event.target.value);
            edited();
          }}
        />
        <div className="survey-fields survey-fields--two">
          <TextField
            label={TEXTS.formStart}
            type="date"
            value={start}
            disabled={designOnly}
            onChange={(event) => {
              setStart(event.target.value);
              edited();
            }}
          />
          <TextField
            label={TEXTS.formEnd}
            type="date"
            value={end}
            disabled={designOnly}
            check={checks.end}
            onChange={(event) => {
              setEnd(event.target.value);
              edited();
            }}
          />
        </div>
        <SelectField<SamplingDesign>
          label={TEXTS.formDesign}
          placeholder={TEXTS.formDesignPlaceholder}
          options={Object.entries(DESIGN_LABELS).map(([value, label]) => ({
            value: value as SamplingDesign,
            label,
          }))}
          value={design}
          onValueChange={(next) => {
            setDesign(next);
            edited();
          }}
        />
        {shown === undefined ? (
          <ContributorsEditor
            member={member}
            contributors={contributors}
            nameOptional
            onAdd={(added, accept) => {
              setContributors([...contributors, added]);
              accept();
            }}
            onRemove={(removed, accept) => {
              setContributors(contributors.filter((chosen) => chosen !== removed));
              accept();
            }}
          />
        ) : null}
        {warning === undefined || shown === undefined ? null : (
          <TrapNightsWarning name={shown.name} change={warning} />
        )}
        <FailureBanner message={failure} />
        <DialogActions
          confirmLabel={confirmLabel}
          confirmIcon={<Glyph name="check" />}
          busy={busy}
          disabled={!complete}
        />
      </form>
    </FrameDialog>
  );
}
