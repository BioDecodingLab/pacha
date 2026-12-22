/**
 * The rules of the export form of UC-11 main step 1: what the coordinator chooses, the request
 * that the choices make, and which of them are still missing.
 *
 * The window keeps the choices and builds the request. Every rule of the package, such as which
 * licence GBIF accepts or whether the organisation allowed the files of people, belongs to the
 * core, which answers it through `list_export_problems` (D-1057).
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** What an export requires of its observations: «Final fields», and three weaker levels. */
export type EvidenceLevel = Schemas['EvidenceLevel'];

/** The request of an export, as the three operations of the screen receive it. */
export type ExportRequest = Schemas['ExportRequest'];

/** One survey of the organisation, as `list_surveys` gives it. */
export type SurveyItem = Schemas['SurveyListItem'];

/** The identifier of a survey, as the core's SurveyId writes it; no other text passes as one. */
export type SurveyId = string & { readonly brand: 'SurveyId' };

/**
 * Marks a text that the core gave as a survey's identifier.
 *
 * @param text - The `survey` field of a survey that the core listed.
 * @returns The same text, typed as a survey's identifier.
 */
export function surveyId(text: string): SurveyId {
  return text as SurveyId;
}

/** The four evidence levels, from the strictest to the loosest, as the segmented control lists them. */
export const EVIDENCE_LEVELS: readonly EvidenceLevel[] = [
  'Final fields',
  'Final fields and expert answers',
  'every human answer',
  'models only',
];

/** What the coordinator chose in step 1; the form holds one value of this type. */
export interface ExportChoices {
  /** The surveys whose deployments go in; none means that she has not chosen the scope. */
  readonly surveys: readonly SurveyId[];
  /** What the observations must reach to go in. */
  readonly evidence: EvidenceLevel;
  /** Whether the files of the photos and videos go in, or only a reference to each. */
  readonly files: boolean;
  /** Whether the files of the media that show people go in, which locks the package. */
  readonly peopleFiles: boolean;
  /** Whether the stations keep their exact coordinates, which locks the package. */
  readonly exactPlaces: boolean;
  /** The password that locks the package, as typed; empty while she has typed none. */
  readonly password: string;
  /** The title that the package's metadata carries. */
  readonly title: string;
  /** The licence of the data; empty while none is chosen. */
  readonly dataLicence: string;
  /** The licence of the photos and videos; empty while none is chosen. */
  readonly mediaLicence: string;
  /** The folder or drive that receives the package, as typed. */
  readonly destination: string;
}

/**
 * The choices of a form that nobody has touched.
 *
 * The files of the media go in by default, as frame 58:5368 draws its first switch; every other
 * switch is off, so nothing leaves PACHA that she did not choose (D-951, D-961).
 */
export const FIRST_CHOICES: ExportChoices = {
  surveys: [],
  evidence: 'Final fields',
  files: true,
  peopleFiles: false,
  exactPlaces: false,
  password: '',
  title: '',
  dataLicence: '',
  mediaLicence: '',
  destination: '',
};

/**
 * Tells whether the package needs a password.
 *
 * A package with the exact places or the files of people leaves PACHA only locked (D-951, D-1005).
 *
 * @param choices - What she chose.
 * @returns True when the package is locked, so the form asks for the password.
 */
export function locksThePackage(choices: ExportChoices): boolean {
  return choices.peopleFiles || choices.exactPlaces;
}

/**
 * Makes the request of an internal package from the choices.
 *
 * The password travels only while a switch asks for the lock, so a password typed before she
 * turned the switch off never reaches the core. An empty password travels as none, which the
 * core names as missing (UC-11 E4). The destination travels without the spaces around it, since
 * a space before a path makes it a relative path, which the core would create elsewhere.
 *
 * @param choices - What she chose.
 * @returns The request for `get_export_preview`, `list_export_problems` and `export_package`.
 */
export function requestOf(choices: ExportChoices): ExportRequest {
  const password = locksThePackage(choices) && choices.password !== '' ? choices.password : null;
  return {
    scope: { surveys: [...choices.surveys], deployments: [], period: null },
    evidence_level: choices.evidence,
    media_content: choices.files ? 'Files' : 'ReferencesOnly',
    people_files: choices.peopleFiles,
    exact_places: choices.exactPlaces,
    password,
    title: choices.title,
    data_licence: choices.dataLicence,
    media_licence: choices.mediaLicence,
    destination: choices.destination.trim(),
    purpose: 'Internal',
    earlier_package: null,
    version: null,
  };
}

/** The fields of the form that can carry an error. */
export const FieldKey = {
  Scope: 'scope',
  Title: 'title',
  Authors: 'authors',
  Design: 'design',
  DataLicence: 'dataLicence',
  MediaLicence: 'mediaLicence',
  Password: 'password',
  PeopleFiles: 'peopleFiles',
  Destination: 'destination',
} as const;

/** One of the fields of the form. */
export type FieldKey = (typeof FieldKey)[keyof typeof FieldKey];

/**
 * Lists what the core cannot judge because the form holds nothing of it: the scope and the
 * destination.
 *
 * The core names a missing title, licence or password itself, and a scope that names nothing
 * reaches no file (UC-11 E1), so the window asks for these two before it calls.
 *
 * @param choices - What she chose.
 * @returns The fields she left empty, in the order of the form.
 */
export function missingInput(choices: ExportChoices): readonly FieldKey[] {
  const missing: FieldKey[] = [];
  if (choices.surveys.length === 0) {
    missing.push(FieldKey.Scope);
  }
  if (choices.destination.trim() === '') {
    missing.push(FieldKey.Destination);
  }
  return missing;
}
