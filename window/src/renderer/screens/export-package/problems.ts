/**
 * Sorts the problems of an export into the field that holds each one and the band of the rest
 * (UC-11 E3 and E4).
 *
 * `list_export_problems` joins two things: the check of the metadata, which a request can fail
 * before any file is built, and what the last run of the same request met on this computer. Only
 * the first stops a new request, because the second stays listed until a run ends, so a coordinator
 * who retries after a full disk would meet the old problem for ever.
 */

import type { components } from '../../../shared/api/schema.ts';
import { FieldKey, missingInput, type ExportChoices } from './export-form.ts';
import { PROBLEM_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** One problem of an export, as the core words it. */
export type ExportProblem = Schemas['ExportProblem'];

/** What the form shows: a message under each field that holds an error, and the other problems. */
export interface Errors {
  /** The message of each field that holds an error. */
  readonly fields: Readonly<Partial<Record<FieldKey, string>>>;
  /** The problems that no field of the form holds, for the band. */
  readonly others: readonly ExportProblem[];
}

/** A form with nothing to correct. */
export const NO_ERRORS: Errors = { fields: {}, others: [] };

// The kinds that the core finds before it builds a file.
const BLOCKING_KINDS: ReadonlySet<ExportProblem['kind']> = new Set([
  'MetadataIncomplete',
  'LicenceNotAccepted',
]);

// The field of the form that each name of the core's `field` stands for. The core writes these
// names in English (`docs/design/publication-and-analysis.md`), and a name that is not here
// goes to the band with the core's own message.
const FIELD_OF: Readonly<Record<string, FieldKey>> = {
  title: FieldKey.Title,
  'data licence': FieldKey.DataLicence,
  'media licence': FieldKey.MediaLicence,
  password: FieldKey.Password,
  'people files': FieldKey.PeopleFiles,
  'sampling design': FieldKey.Design,
  contributors: FieldKey.Authors,
};

/**
 * Tells whether a problem stops a new request before the export starts.
 *
 * @param problem - One problem that `list_export_problems` gave.
 * @returns True for a problem of the metadata, false for what the last run met.
 */
export function isBlocking(problem: ExportProblem): boolean {
  return BLOCKING_KINDS.has(problem.kind);
}

function messageOf(problem: ExportProblem, key: FieldKey): string {
  return problem.kind === 'LicenceNotAccepted' && key === FieldKey.DataLicence
    ? PROBLEM_TEXTS.licenceNotAccepted
    : PROBLEM_TEXTS.fields[key];
}

/**
 * Sorts the problems of the core under the fields that hold them.
 *
 * Only a problem of the metadata goes under a field. The scan and the validation also name a
 * field, such as the path «title» of a coordinate in the descriptor, so their problems stay among
 * the others with the core's own message (UC-11 E8). A field keeps the first problem that names
 * it, and a problem that names no field of the form stays among the others too.
 *
 * @param problems - The problems that the core gave.
 * @returns The messages by field, and the problems left for the band.
 */
export function sortProblems(problems: readonly ExportProblem[]): Errors {
  const fields: Partial<Record<FieldKey, string>> = {};
  const others: ExportProblem[] = [];
  for (const problem of problems) {
    const key = isBlocking(problem) && problem.field !== null ? FIELD_OF[problem.field] : undefined;
    if (key === undefined) {
      others.push(problem);
    } else {
      fields[key] ??= messageOf(problem, key);
    }
  }
  return { fields, others };
}

/**
 * Gathers what stops a request at step 1: what the form lacks and what the metadata lack.
 *
 * @param choices - What she chose.
 * @param problems - Every problem that `list_export_problems` gave for the request.
 * @returns The errors to show; empty when step 2 may start.
 */
export function stopsAtStepOne(choices: ExportChoices, problems: readonly ExportProblem[]): Errors {
  const fromCore = sortProblems(problems.filter(isBlocking));
  const fields: Partial<Record<FieldKey, string>> = {};
  for (const key of missingInput(choices)) {
    fields[key] = PROBLEM_TEXTS.fields[key];
  }
  return { fields: { ...fromCore.fields, ...fields }, others: fromCore.others };
}

/**
 * Tells whether the form holds any error.
 *
 * @param errors - What the form shows.
 * @returns True when a field or the band holds a problem.
 */
export function hasErrors(errors: Errors): boolean {
  return Object.keys(errors.fields).length > 0 || errors.others.length > 0;
}

/**
 * Says where a problem sits: the file of the package, the field, or both.
 *
 * @param problem - One problem that the core gave.
 * @returns Text such as «archivo deployments.csv, campo deploymentID», or empty when the core
 * names neither.
 */
export function whereOf(problem: ExportProblem): string {
  return [
    problem.file === null ? undefined : PROBLEM_TEXTS.file(problem.file),
    problem.field === null ? undefined : PROBLEM_TEXTS.field(problem.field),
  ]
    .filter((part) => part !== undefined)
    .join(', ');
}
