/**
 * The rules of the import of an external model (UC-28 main step 1, V2, V3, E1 and E3 to E5): what
 * the dialog holds while she types, which lines of the mapping she keeps or corrects, what is still
 * missing, the declaration that `import_external_model` receives, what she must confirm first and
 * which dialog a refusal opens.
 *
 * The dialog draws and the core judges. These rules only decide what the window may send, so a
 * declaration that leaves the window is complete; the contract's own checks (P2 to P5, X1 to X4)
 * stay in the core.
 */

import type { components } from '../../../shared/api/schema.ts';
import type { ModelId, ModelKind, ModelRow } from './model-view.ts';

type Schemas = components['schemas'];

/** The public model or the file that she imports, as the core takes it. */
export type ModelToImport = Schemas['ModelToImport'];

/** One field that a model may fill, as `list_target_fields` gives it. */
export type TargetField = Schemas['TargetFieldOffer'];

/** One value of a field, as `list_job_values` gives it. */
export type JobValue = Schemas['JobValue'];

/** One line of the mapping: a category of the model and the value that stands for it. */
export type CategoryMapping = Schemas['CategoryMapping'];

/** What the core keeps of an imported model, as `get_model_summary` gives it. */
export type ModelSummary = Schemas['ModelSummary'];

/** The declaration that `import_external_model` receives. */
export type ModelImportDeclaration = Schemas['ModelImportDeclaration'];

/** What she says about the organisation's photos: learned from them, did not, or nobody knows. */
export type TrainingAnswer = Schemas['TrainingAnswer'];

/** One dataset version, as `get_dataset_version_listing` reports it. */
export type DatasetVersion = Schemas['DatasetVersionReport'];

/** One restriction that a licence carries (D-849). */
export type LicenceRestriction = Schemas['LicenceRestriction'];

/** What a model needs of the hardware, as `get_hardware_need` gives it. */
export type HardwareNeed = Schemas['HardwareNeed'];

/** One check that the declared model fails, as `list_validation_failures` gives it. */
export type ValidationFailure = Schemas['ValidationFailure'];

/**
 * The size of the weights and the free room, as `get_weights_room` gives them, in megabytes of
 * 1,000,000 bytes.
 */
export type WeightsRoom = Schemas['WeightsRoom'];

/** How the download of the weights ended, as `get_download_outcome` gives it, in bytes. */
export type DownloadOutcome = Schemas['DownloadOutcome'];

/** Where the model comes from: a named public source, or a weights file that she gives (D-920). */
export const ImportSource = {
  /** A model of the table that ships with PACHA; PACHA downloads its weights. */
  Public: 'public',
  /** A weights file on this computer; a file is never a public model (D-920). */
  File: 'file',
} as const;

/** One of the two sources. */
export type ImportSource = (typeof ImportSource)[keyof typeof ImportSource];

/** What she has typed and chosen in the dialog so far. */
export interface ImportDraft {
  /** The source: a public model or a file. */
  readonly source: ImportSource;
  /** The row of the table of public models that she chose, or none. */
  readonly publicChoice: ModelToImport | undefined;
  /** The path of the weights file, as she typed it. */
  readonly file: string;
  /** The path whose categories the core read, or none; the lines of the mapping belong to it. */
  readonly fileRead: string | undefined;
  /** The name of a file's model; a public model takes the table's name. */
  readonly name: string;
  /** The version of a file's model. */
  readonly version: string;
  /** The size of a file's model; each size is a model of its own (D-818). */
  readonly size: string;
  /** What she typed as provenance, or none while the source gives the default. */
  readonly provenance: string | undefined;
  /** The licence, as she typed it. */
  readonly licence: string;
  /** The identifier of the field that the model fills, or none while she has chosen none. */
  readonly job: string | undefined;
  /** What the model does: a detector draws boxes, and a classifier names the values of a field. */
  readonly kind: ModelKind;
  /** The detector whose boxes a classifier reads (UC-28 V2). */
  readonly detector: ModelId | undefined;
  /** Her answer about the organisation's photos. */
  readonly training: TrainingAnswer;
  /** The identifier of the dataset version that the model learned from (UC-28 V3). */
  readonly datasetVersion: string | undefined;
  /** The values that she chose for a category, whatever PACHA proposed. */
  readonly choices: Readonly<Record<string, string>>;
}

/** The dialog before she types anything, with «No» chosen as frame 61:6711 draws it. */
export const EMPTY_DRAFT: ImportDraft = {
  source: ImportSource.Public,
  publicChoice: undefined,
  file: '',
  fileRead: undefined,
  name: '',
  version: '',
  size: '',
  provenance: undefined,
  licence: '',
  job: undefined,
  kind: 'Detector',
  detector: undefined,
  training: 'DidNotLearn',
  datasetVersion: undefined,
  choices: {},
};

/**
 * Writes the model's name for a list or a sentence: name, version and, when the model has one, its
 * size, since each size is a model of its own (D-818).
 *
 * @param name - The model's name.
 * @param version - The model's version.
 * @param size - The model's size, or none.
 * @returns Text such as «MegaDetector v6 · compacto».
 */
export function modelLabel(name: string, version: string, size: string | null): string {
  const base = `${name} ${version}`;
  return size === null || size === '' ? base : `${base} · ${size}`;
}

/**
 * Tells the option of the select of public models that stands for a row of the table.
 *
 * @param row - A row of `list_public_models`.
 * @returns A text that differs for every row, since a row differs in its source, name, version
 *     or size.
 */
export function publicKey(row: ModelToImport): string {
  return [row.public_source ?? '', row.model_name, row.model_version, row.model_size].join('|');
}

/**
 * Gives the provenance that the dialog holds: what she typed, or else the public source.
 *
 * @param draft - The dialog.
 * @returns The provenance; empty for a file whose provenance she has not typed.
 */
export function provenanceOf(draft: ImportDraft): string {
  if (draft.provenance !== undefined) {
    return draft.provenance;
  }
  return draft.source === ImportSource.Public ? (draft.publicChoice?.public_source ?? '') : '';
}

/**
 * Gives the model to import that the declaration names.
 *
 * @param draft - The dialog.
 * @returns The chosen row of the table for a public model, the typed file and names for a file,
 *     or none while she has chosen no row or typed no path.
 */
export function modelToImport(draft: ImportDraft): ModelToImport | undefined {
  if (draft.source === ImportSource.Public) {
    return draft.publicChoice;
  }
  const file = draft.file.trim();
  if (file === '') {
    return undefined;
  }
  return {
    public_source: null,
    weights_file: file,
    model_name: draft.name.trim(),
    model_version: draft.version.trim(),
    model_size: draft.size.trim(),
  };
}

/**
 * Gives the model whose categories PACHA reads for the lines of the mapping.
 *
 * A file's categories come from the path that she asked the core to read, so a path that she
 * edits afterwards gives no categories until she asks again.
 *
 * @param draft - The dialog.
 * @returns The model, or none while no row is chosen or no path was read.
 */
export function modelToRead(draft: ImportDraft): ModelToImport | undefined {
  if (draft.source === ImportSource.Public) {
    return draft.publicChoice;
  }
  if (draft.fileRead === undefined) {
    return undefined;
  }
  return {
    public_source: null,
    weights_file: draft.fileRead,
    model_name: draft.name.trim(),
    model_version: draft.version.trim(),
    model_size: draft.size.trim(),
  };
}

/**
 * Names the read of the proposals, so that a change of model or field reads them again and a
 * change of a typed name does not.
 *
 * @param draft - The dialog.
 * @param job - The field that the model fills.
 * @returns The key, or none while no model can be read or no field is chosen.
 */
export function proposalsKey(draft: ImportDraft, job: string | undefined): string | undefined {
  const model = modelToRead(draft);
  if (model === undefined || job === undefined) {
    return undefined;
  }
  const which =
    model.weights_file === null ? `public|${publicKey(model)}` : `file|${model.weights_file}`;
  return `${which}|${job}`;
}

/** Tells the values that a person may map to: the current ones, never a retired value. */
export function currentValues(values: readonly JobValue[]): readonly JobValue[] {
  return values.filter((value) => value.status === 'Current');
}

/** One line of the table «Categorías»: a category and the value that stands for it, if any. */
export interface MappingLine {
  /** The category as the model writes it. */
  readonly category: string;
  /** The identifier of the value that stands for it, or none while the line has no value. */
  readonly value: string | undefined;
}

/**
 * Gives the lines of the mapping: PACHA's proposals, then the categories that match no value,
 * each corrected by what she chose.
 *
 * A category that matches no value gives a line with no value, so she maps it to one that the
 * organisation has (UC-28 E5). A proposal that names a value the field no longer offers, a
 * retired one, gives such a line too (UC-28 V4.1).
 *
 * @param categories - The proposals and the unmatched categories of the model.
 * @param choices - The values that she chose, by category.
 * @param values - The values that the field offers now.
 * @returns One line for each category, the proposed ones first.
 */
export function mappingLines(
  categories: ModelCategories,
  choices: Readonly<Record<string, string>>,
  values: readonly JobValue[],
): readonly MappingLine[] {
  const offered = new Set(currentValues(values).map((value) => value.value));
  const line = (category: string, proposed: string | undefined): MappingLine => {
    const candidate = choices[category] ?? proposed;
    return {
      category,
      value: candidate !== undefined && offered.has(candidate) ? candidate : undefined,
    };
  };
  return [
    ...categories.proposed.map((mapping) => line(mapping.model_category, mapping.mapped_value)),
    ...categories.unmatched.map((category) => line(category, undefined)),
  ];
}

/** The categories that a model declares, as the two queries of the mapping split them. */
export interface ModelCategories {
  /** The categories that PACHA proposes a value for, with the value. */
  readonly proposed: readonly CategoryMapping[];
  /** The categories that match no value of the field (UC-28 E5). */
  readonly unmatched: readonly string[];
}

/** A model that gives no category: none is read yet, or the file is no model (UC-28 E1). */
export const NO_CATEGORIES: ModelCategories = { proposed: [], unmatched: [] };

/**
 * Lists the categories that the organisation has no value for and that she has not mapped yet.
 *
 * @param lines - The lines of the mapping.
 * @param unmatched - The categories that match no value of the field.
 * @returns The unmatched categories whose line has no value, in the lines' order (UC-28 E5).
 */
export function categoriesLeftUnmapped(
  lines: readonly MappingLine[],
  unmatched: readonly string[],
): readonly string[] {
  return lines
    .filter((line) => line.value === undefined && unmatched.includes(line.category))
    .map((line) => line.category);
}

/** The words of the rank of a species, as the Spanish screen writes them. */
export type RankLabels = Readonly<Record<NonNullable<JobValue['rank']>, string>>;

/**
 * Writes a value for the select «Valor de PACHA»: a species appears as text with its common name,
 * its scientific name and its rank (CODING_RULES §3).
 *
 * @param value - A value of the field.
 * @param ranks - The Spanish word of each rank.
 * @returns Text such as «Danta de montaña · Tapirus pinchaque · especie», or the name alone for a
 *     value that is no species.
 */
export function valueLabel(value: JobValue, ranks: RankLabels): string {
  if (value.scientific_name === null || value.rank === null) {
    return value.name;
  }
  return `${value.name} · ${value.scientific_name} · ${ranks[value.rank]}`;
}

/**
 * Lists the detectors that a classifier may read.
 *
 * @param models - Every model of the organisation.
 * @returns The detectors, in the list's order; a classifier needs a detector that is registered
 *     (P2 and P3 of the contract).
 */
export function detectorsOf(models: readonly ModelRow[]): readonly ModelRow[] {
  return models.filter((model) => model.model_kind === 'Detector');
}

/** What the dialog still lacks before it may send the declaration. */
export const Missing = {
  /** No row of the table of public models is chosen. */
  PublicModel: 'public-model',
  /** No path of a weights file is typed. */
  File: 'file',
  /** The path was typed or edited and the core did not read its categories. */
  FileRead: 'file-read',
  /** A file's model has no name. */
  Name: 'name',
  /** A file's model has no version. */
  Version: 'version',
  /** A file's model has no size. */
  Size: 'size',
  /** The provenance is empty. */
  Provenance: 'provenance',
  /** The licence is empty. */
  Licence: 'licence',
  /** No field is chosen. */
  Job: 'job',
  /** A classifier names no detector. */
  Detector: 'detector',
  /** The model gives no category, so there is nothing to map. */
  Categories: 'categories',
  /** A line of the mapping has no value. */
  Mapping: 'mapping',
  /** She answered «Sí» and named no dataset version. */
  DatasetVersion: 'dataset-version',
} as const;

/** One of the things that the dialog may lack. */
export type Missing = (typeof Missing)[keyof typeof Missing];

/**
 * Tells what the dialog still lacks, in the order of the dialog.
 *
 * @param draft - The dialog.
 * @param job - The field that the model fills, which the dialog may take by itself when the
 *     organisation offers exactly one.
 * @param lines - The lines of the mapping.
 * @param versions - The dataset versions of the listing, which hold the version that she names.
 * @returns Every missing item; empty when the declaration may go.
 */
export function missingItems(
  draft: ImportDraft,
  job: string | undefined,
  lines: readonly MappingLine[],
  versions: readonly DatasetVersion[],
): readonly Missing[] {
  const missing: Missing[] = [];
  if (draft.source === ImportSource.Public) {
    if (draft.publicChoice === undefined) {
      missing.push(Missing.PublicModel);
    }
  } else {
    const file = draft.file.trim();
    if (file === '') {
      missing.push(Missing.File);
    } else if (draft.fileRead !== file) {
      missing.push(Missing.FileRead);
    }
    if (draft.name.trim() === '') {
      missing.push(Missing.Name);
    }
    if (draft.version.trim() === '') {
      missing.push(Missing.Version);
    }
    if (draft.size.trim() === '') {
      missing.push(Missing.Size);
    }
  }
  if (provenanceOf(draft).trim() === '') {
    missing.push(Missing.Provenance);
  }
  if (draft.licence.trim() === '') {
    missing.push(Missing.Licence);
  }
  if (job === undefined) {
    missing.push(Missing.Job);
  }
  if (draft.kind === 'Classifier' && draft.detector === undefined) {
    missing.push(Missing.Detector);
  }
  if (lines.length === 0) {
    missing.push(Missing.Categories);
  } else if (lines.some((line) => line.value === undefined)) {
    missing.push(Missing.Mapping);
  }
  if (
    draft.training === 'LearnedFromOrganisationPhotos' &&
    !versions.some((version) => version.version === draft.datasetVersion)
  ) {
    missing.push(Missing.DatasetVersion);
  }
  return missing;
}

/**
 * Builds the declaration that the dialog holds, whether or not its mapping is complete.
 *
 * Only «Sí» carries a dataset version: the other two answers keep none, so a version she chose and
 * then abandoned never travels (UC-28 V3.1). The declaration names no station, which the core reads
 * as every station of the version (D-922). Naming the training stations needs their identifiers,
 * which no operation gives the window: `StationPart.station` of the version listing is typed
 * `str`, and `DeclaredTraining.stations` takes `StationId` values. The gap is an open point of
 * `docs/screens/models.md`. A line with no value stays out of the mapping, which is how the core
 * learns that a category is unmapped (UC-28 E1).
 *
 * @param draft - The dialog.
 * @param job - The field that the model fills.
 * @param lines - The lines of the mapping.
 * @returns The declaration with no accepted warning, or none while the dialog names no model or
 *     no field.
 */
export function draftDeclaration(
  draft: ImportDraft,
  job: string | undefined,
  lines: readonly MappingLine[],
): ModelImportDeclaration | undefined {
  const model = modelToImport(draft);
  if (model === undefined || job === undefined) {
    return undefined;
  }
  const mapping = lines.flatMap((line) =>
    line.value === undefined ? [] : [{ model_category: line.category, mapped_value: line.value }],
  );
  const learned = draft.training === 'LearnedFromOrganisationPhotos';
  return {
    model_to_import: model,
    provenance: provenanceOf(draft).trim(),
    licence: draft.licence.trim(),
    job,
    model_kind: draft.kind,
    detector: draft.kind === 'Classifier' ? (draft.detector ?? null) : null,
    mapping,
    declared_training: {
      training_answer: draft.training,
      dataset_version: learned ? (draft.datasetVersion ?? null) : null,
      stations: [],
    },
    accepted_warnings: [],
  };
}

/**
 * Builds the declaration that `import_external_model` receives.
 *
 * @param draft - The dialog, with nothing missing.
 * @param job - The field that the model fills.
 * @param lines - The lines of the mapping, each with a value.
 * @param versions - The dataset versions of the listing.
 * @returns The declaration, or none when something is missing.
 */
export function declarationOf(
  draft: ImportDraft,
  job: string | undefined,
  lines: readonly MappingLine[],
  versions: readonly DatasetVersion[],
): ModelImportDeclaration | undefined {
  return missingItems(draft, job, lines, versions).length > 0
    ? undefined
    : draftDeclaration(draft, job, lines);
}

/** What she must confirm before the import: the warnings of UC-28 E3 and E4. */
export interface ImportWarnings {
  /** What the licence forbids, or that nobody knows the licence; empty when it restricts nothing. */
  readonly restrictions: readonly LicenceRestriction[];
  /** What the model needs and this computer lacks, or none. */
  readonly lacking: HardwareNeed | undefined;
}

/**
 * Tells what she must confirm.
 *
 * The core counts a slowdown of 1 when this computer has the hardware that the model needs, so a
 * slowdown above 1 is the sign that it lacks it (UC-28 E4).
 *
 * @param restrictions - What `get_licence_restriction` answered.
 * @param need - What `get_hardware_need` answered.
 * @returns The warnings, or none when the import asks for no confirmation.
 */
export function warningsOf(
  restrictions: readonly LicenceRestriction[],
  need: HardwareNeed,
): ImportWarnings | undefined {
  const lacking = need.slowdown > 1 ? need : undefined;
  return restrictions.length === 0 && lacking === undefined ? undefined : { restrictions, lacking };
}

/**
 * Names the inputs that the warnings depend on, so that a change of the licence or of the model
 * asks for a new confirmation and a change of the mapping does not.
 *
 * @param licence - The licence, trimmed as the declaration carries it.
 * @param model - The model to import.
 * @returns A text that differs for every licence and every model.
 */
export function warningsKey(licence: string, model: ModelToImport | undefined): string {
  return JSON.stringify([licence, model ?? null]);
}

/**
 * Puts what she confirmed into the declaration (P4 and P5 of `import_external_model`).
 *
 * @param declaration - The declaration.
 * @param warnings - The warnings that she saw and confirmed, or none.
 * @returns The arguments of the import that the confirmation decides.
 */
export function confirmedImport(
  declaration: ModelImportDeclaration,
  warnings: ImportWarnings | undefined,
): { readonly declaration: ModelImportDeclaration; readonly warning_confirmed: boolean } {
  const accepted: ModelImportDeclaration['accepted_warnings'] = [];
  if (warnings !== undefined && warnings.restrictions.length > 0) {
    accepted.push('LicenceRestricted');
  }
  if (warnings?.lacking !== undefined) {
    accepted.push('HardwareLacking');
  }
  return {
    declaration: { ...declaration, accepted_warnings: accepted },
    warning_confirmed: accepted.length > 0,
  };
}

/** The refusals of the import that have a dialog of their own (UC-28 E1, E2, E6 and E7). */
export const ImportRefusal = {
  NotRunnable: 'not-runnable',
  Unmapped: 'unmapped',
  Registered: 'registered',
  NoRoom: 'no-room',
  Download: 'download',
} as const;

/** One of the refusals with a dialog of its own. */
export type ImportRefusal = (typeof ImportRefusal)[keyof typeof ImportRefusal];

/** Why the core refused a model that is not valid, which words the notice of UC-28 E1. */
export type InvalidCause = typeof ImportRefusal.NotRunnable | typeof ImportRefusal.Unmapped;

// The status and the name of the exception that each refusal carries in the local API: 409 for a
// refusal of the contract, 503 for a download that failed (B1 of import_external_model).
const REFUSALS: ReadonlyMap<string, ImportRefusal> = new Map([
  ['409 ModelNotRunnable', ImportRefusal.NotRunnable],
  ['409 CategoryUnmapped', ImportRefusal.Unmapped],
  ['409 ModelAlreadyRegistered', ImportRefusal.Registered],
  ['409 NoRoomForModelWeights', ImportRefusal.NoRoom],
  ['503 ModelSourceUnavailable', ImportRefusal.Download],
]);

/**
 * Tells which dialog a refusal of the import opens.
 *
 * @param status - The refusal's HTTP status.
 * @param exception - The exception that the body names, if any.
 * @returns The refusal, or none for a failure that the form words itself.
 */
export function refusalOf(
  status: number,
  exception: string | undefined,
): ImportRefusal | undefined {
  return REFUSALS.get(`${String(status)} ${exception ?? ''}`);
}

/** What the registered model needs from the form to name values and versions. */
export interface ImportedContext {
  /** What the model does; a detector shows a threshold and is never the base of a training run. */
  readonly kind: ModelKind;
  /** The name of each value of the field, by identifier. */
  readonly valueNames: ReadonlyMap<string, string>;
  /** The name of each dataset version, by identifier. */
  readonly versionNames: ReadonlyMap<string, string>;
}

/** The model that the stages after the form name: its name, version and size. */
export interface ImportedModel {
  readonly name: string;
  readonly version: string;
  readonly size: string;
}
