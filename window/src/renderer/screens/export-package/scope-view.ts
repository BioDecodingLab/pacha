/**
 * How the form words its scope and the metadata that the surveys give (UC-11 main step 1).
 *
 * The authors and the sampling design come from the surveys, never from the form: a coordinator
 * sets them in the survey, and the package carries what the survey holds (UC-11 E4, UC-35).
 */

import type { components } from '../../../shared/api/schema.ts';
import { type SurveyId, surveyId, type SurveyItem } from './export-form.ts';
import { LICENCES, TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** What a survey holds that the export screen shows, as `get_survey` gives it. */
export type SurveyFacts = Schemas['SurveyDetail'];

const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

// A date arrives as «2025-02-03». Reading its parts from the text keeps the day that the core
// wrote, whatever the time zone of the computer.
function monthAndYear(date: string): { readonly month: string; readonly year: string } {
  const [year = '', month = '1'] = date.split('-');
  return { month: MONTHS[Number(month) - 1] ?? '', year };
}

/**
 * Writes a survey's period as frame 58:5368 does: «feb–jun 2025».
 *
 * @param period - The first and last day of the survey.
 * @returns The months with the year once, or each year when the period crosses one.
 */
export function periodLabel(period: Schemas['Period']): string {
  const start = monthAndYear(period.start);
  const end = monthAndYear(period.end);
  if (start.year !== end.year) {
    return `${start.month} ${start.year}–${end.month} ${end.year}`;
  }
  return start.month === end.month
    ? `${start.month} ${start.year}`
    : `${start.month}–${end.month} ${start.year}`;
}

/**
 * Writes a survey as the scope's list offers it: «Monitoreo 2025 · feb–jun 2025».
 *
 * @param survey - One survey of the organisation.
 * @returns Its name and period.
 */
export function surveyLabel(survey: SurveyItem): string {
  return `${survey.name} · ${periodLabel(survey.period)}`;
}

/**
 * Writes what the scope's field shows while it is closed.
 *
 * @param chosen - The surveys she chose.
 * @param all - Every survey of the organisation.
 * @param describe - Writes the one survey of a scope of one; the field gives the name and the
 * period, and the dialog the name alone.
 * @returns The survey for one, «Todas las campañas» when she chose them all, a count for
 * several, and none while she has chosen nothing, so the field shows its example text.
 */
export function scopeValue(
  chosen: readonly SurveyId[],
  all: readonly SurveyItem[],
  describe: (survey: SurveyItem) => string = surveyLabel,
): string | undefined {
  const picked = all.filter((survey) => chosen.includes(surveyId(survey.survey)));
  const [only] = picked;
  if (only === undefined) {
    return undefined;
  }
  if (picked.length === 1) {
    return describe(only);
  }
  return picked.length === all.length ? TEXTS.scopeAll : TEXTS.scopeMany(picked.length);
}

/**
 * Writes the authors of the chosen surveys, each with her role and without an e-mail (D-762).
 *
 * @param surveys - The surveys that the scope holds.
 * @returns The distinct contributors joined by «; », in the order of the surveys; empty for none.
 */
export function authorsText(surveys: readonly SurveyFacts[]): string {
  const seen = new Set<string>();
  const written: string[] = [];
  for (const survey of surveys) {
    for (const contributor of survey.contributors) {
      const text = `${contributor.name} (${contributor.role})`;
      if (!seen.has(text)) {
        seen.add(text);
        written.push(text);
      }
    }
  }
  return written.join('; ');
}

/**
 * Writes the sampling design of the scope as frame 58:5368 does: «El de Monitoreo 2025».
 *
 * @param surveys - The surveys that the scope holds.
 * @returns The survey that sets the design for one, a sentence for several, and empty for none.
 */
export function designText(surveys: readonly SurveyFacts[]): string {
  const [only] = surveys;
  if (only === undefined) {
    return '';
  }
  return surveys.length === 1 ? TEXTS.designOfSurvey(only.name) : TEXTS.designOfEach;
}

/**
 * Ticks or unticks one survey of the scope.
 *
 * @param all - Every survey of the organisation, in the order that the menu lists them.
 * @param chosen - The surveys now chosen.
 * @param survey - The survey that the person ticked or unticked.
 * @param ticked - Whether the survey is now ticked.
 * @returns The chosen surveys in the order of the list, whatever order she ticked them in.
 */
export function tickSurvey(
  all: readonly SurveyItem[],
  chosen: readonly SurveyId[],
  survey: SurveyId,
  ticked: boolean,
): readonly SurveyId[] {
  return all
    .map((item) => surveyId(item.survey))
    .filter((candidate) => (candidate === survey ? ticked : chosen.includes(candidate)));
}

/**
 * Ticks or unticks every survey at once.
 *
 * @param all - Every survey of the organisation.
 * @param ticked - Whether «Todas las campañas» is now ticked.
 * @returns Every survey, or none.
 */
export function tickAll(all: readonly SurveyItem[], ticked: boolean): readonly SurveyId[] {
  return ticked ? all.map((item) => surveyId(item.survey)) : [];
}

/**
 * Lists the licences that a licence field offers.
 *
 * The three licences that GBIF accepts come first. A licence that the organisation set or that
 * the person chose and that is none of them joins the list, so the field never shows a value that
 * its list lacks. The option that equals the organisation's default says so, as frame 58:5368
 * writes «CC BY 4.0 · por defecto de la organización».
 *
 * @param current - The licence now chosen, or empty.
 * @param organisationDefault - The licence that the organisation set, or empty.
 * @returns The options, each with its licence as value.
 */
export function licenceOptions(
  current: string,
  organisationDefault: string,
): readonly { readonly value: string; readonly label: string }[] {
  const licences = [...LICENCES];
  for (const extra of [organisationDefault, current]) {
    if (extra !== '' && !licences.includes(extra)) {
      licences.push(extra);
    }
  }
  return licences.map((licence) => ({
    value: licence,
    label: licence === organisationDefault ? `${licence} · ${TEXTS.byDefault}` : licence,
  }));
}

/**
 * Tells whether the two chosen licences can become the organisation's defaults (UC-11 V4).
 *
 * @param dataLicence - The data licence now chosen, or empty.
 * @param mediaLicence - The media licence now chosen, or empty.
 * @param defaults - The licences that the organisation set now.
 * @returns True when both are chosen and at least one differs from the default in force.
 */
export function canSaveDefaults(
  dataLicence: string,
  mediaLicence: string,
  defaults: { readonly data_licence: string; readonly media_licence: string },
): boolean {
  return (
    dataLicence !== '' &&
    mediaLicence !== '' &&
    (dataLicence !== defaults.data_licence || mediaLicence !== defaults.media_licence)
  );
}
