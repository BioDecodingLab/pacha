/**
 * The Spanish texts of the import of an external model, in sentence case (CODING_RULES §3):
 * the dialog of frame 61:6711, the registered model of frame 885:114890, the notices of frames
 * 237:60482, 237:60348, 237:60616 and 237:60750, the warnings of frame 881:114357 and the
 * failed download of frame 881:114704.
 *
 * The texts name no organisation: where a frame writes the name of one, the text says «la
 * organización» (D-1082).
 */

import {
  type DownloadOutcome,
  type HardwareNeed,
  ImportRefusal,
  type InvalidCause,
  type LicenceRestriction,
  Missing,
  type ModelSummary,
  type RankLabels,
  type ValidationFailure,
  type WeightsRoom,
} from './import-model.ts';
import type { ModelKind } from './model-view.ts';
import type { FailureTexts } from './calls.ts';

/** The texts of the dialog. */
export const IMPORT_TEXTS = {
  openHeader: 'Importar un modelo externo',
  openEmpty: 'Importar un modelo',
  title: 'Importar un modelo',
  subtitle: 'Un detector o clasificador público, o un archivo de pesos.',
  close: 'Cerrar',
  sourceLabel: 'Origen del modelo',
  sourcePublic: 'Público',
  sourceFile: 'Archivo',
  publicSource: 'Fuente pública',
  publicPlaceholder: 'Elige un modelo público',
  publicNote:
    'Si el modelo no tiene una fuente pública con nombre, no es público: impórtalo como archivo.',
  publicLoading: 'Leyendo los modelos públicos…',
  publicNone: 'Esta versión de PACHA no trae modelos públicos. Importa el modelo como archivo.',
  file: 'Archivo de pesos',
  filePlaceholder: 'D:\\modelos\\modelo-de-prueba.onnx',
  fileNote: 'PACHA lee el archivo en esta computadora. Un archivo nunca es un modelo público.',
  readFile: 'Leer categorías',
  name: 'Nombre',
  version: 'Versión',
  size: 'Tamaño',
  namePlaceholder: 'MegaDetector',
  versionPlaceholder: 'v6',
  sizePlaceholder: 'compacto',
  kind: 'Tipo de modelo',
  kindDetector: 'Detector',
  kindClassifier: 'Clasificador',
  classifierNote: 'Nombra especies sobre los recortes del detector que se indique.',
  detector: 'Detector cuyas cajas lee',
  detectorPlaceholder: 'Elige un detector',
  noDetector: 'Todavía no hay ningún detector registrado. Importa primero un detector.',
  job: 'Campo que llena el modelo',
  jobPlaceholder: 'Elige un campo',
  jobsLoading: 'Leyendo los campos…',
  noJobs: 'La organización no ofrece ningún campo que un modelo pueda llenar.',
  provenance: 'Procedencia',
  provenancePlaceholder: 'Quién publicó el modelo o dónde se entrenó',
  licence: 'Licencia',
  licencePlaceholder: 'MIT, Apache-2.0 o CC BY-NC 4.0',
  categories: 'Categorías',
  categoryColumn: 'Categoría del modelo',
  valueColumn: 'Valor de PACHA',
  categoriesNote: 'PACHA propone cada línea por el nombre. Conserva o corrige cada una.',
  needModel: 'Elige el modelo para ver sus categorías.',
  needFile: 'Escribe el archivo y pulsa «Leer categorías» para verlas.',
  needJob: 'Elige el campo que llena el modelo para ver sus valores.',
  reading: 'Leyendo las categorías…',
  noLines:
    'PACHA no encontró categorías: el archivo no es un modelo que PACHA pueda correr, o no nombra ninguna.',
  valuePlaceholder: 'Elige un valor',
  retry: 'Volver a intentarlo',
  learned: '¿Aprendió de las fotos de la organización?',
  learnedYes: 'Sí',
  learnedNo: 'No',
  learnedUnknown: 'no se sabe',
  learnedNote: 'Si respondes Sí, indica de qué versión del conjunto aprendió.',
  datasetVersion: 'Versión del conjunto',
  datasetVersionPlaceholder: 'Elige una versión',
  versionsLoading: 'Leyendo las versiones de los conjuntos…',
  noVersions: 'La organización todavía no tiene versiones de conjuntos. Responde No o no se sabe.',
  versionScope:
    'La declaración cubre todas las estaciones de la versión: PACHA aún no permite nombrar solo las de entrenamiento.',
  cancel: 'Cancelar',
  submit: 'Importar y validar',
  submitLocal: 'Registrar solo para uso local',
  submitConfirmed: 'Confirmar e importar',
  warningsLabel: 'Avisos antes de registrar',
  licenceWarning:
    'Este modelo no puede viajar con PACHA ni con ninguna exportación, ni correr en una computadora de alto rendimiento (HPC): el kit de trabajo lo rechaza. Todas las personas de la organización pueden abrir el archivo.',
  mappingLabel: (category: string): string => `Valor de PACHA para ${category}`,
} as const;

/** The words that name each thing the dialog may lack. */
const MISSING_TEXTS: Readonly<Record<Missing, string>> = {
  [Missing.PublicModel]: 'el modelo público',
  [Missing.File]: 'el archivo de pesos',
  [Missing.FileRead]: 'la lectura de las categorías del archivo',
  [Missing.Name]: 'el nombre',
  [Missing.Version]: 'la versión',
  [Missing.Size]: 'el tamaño',
  [Missing.Provenance]: 'la procedencia',
  [Missing.Licence]: 'la licencia',
  [Missing.Job]: 'el campo que llena el modelo',
  [Missing.Detector]: 'el detector cuyas cajas lee',
  [Missing.Categories]: 'las categorías del modelo',
  [Missing.Mapping]: 'el valor de cada categoría',
  [Missing.DatasetVersion]: 'la versión del conjunto',
};

/**
 * Words the things that the dialog lacks.
 *
 * @param missing - The missing items, in the order of the dialog.
 * @returns Text such as «Falta completar: el nombre y la licencia.».
 */
export function missingText(missing: readonly Missing[]): string {
  const words = missing.map((item) => MISSING_TEXTS[item]);
  const last = words.pop();
  const list = words.length === 0 ? (last ?? '') : `${words.join(', ')} y ${last ?? ''}`;
  return `Falta completar: ${list}.`;
}

/** The Spanish word of each rank of a species, which the select of values shows as text. */
export const RANK_LABELS: RankLabels = {
  species: 'especie',
  genus: 'género',
  family: 'familia',
  order: 'orden',
  class: 'clase',
};

/** The texts of the reads that the dialog makes before the import. */
export const READ_FAILURES: FailureTexts = {
  role: 'Tu rol no permite importar modelos: los importa quien practica el aprendizaje automático.',
  unknown: 'PACHA no reconoce a la persona o al campo.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede leer esto ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición, y nada cambió.',
  fault: 'PACHA encontró un error y no pudo leerlo.',
};

/**
 * The texts of the two reads that come before the import, when one fails. The import then stops,
 * because she cannot confirm a warning that PACHA could not read (UC-28 E3.1 and E4.1).
 */
export const WARNING_FAILURES: FailureTexts = {
  role: 'Tu rol no permite importar modelos: los importa quien practica el aprendizaje automático.',
  unknown: 'PACHA no reconoce a la persona o el modelo. Nada se registró.',
  notBuilt:
    'PACHA todavía no puede revisar la licencia ni el hardware del modelo. Nada se registró.',
  unavailable:
    'PACHA no puede revisar la licencia ni el hardware ahora. Nada se registró; vuelve a intentarlo.',
  noCore: 'PACHA todavía no responde. Nada se registró; vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición. Nada se registró.',
  fault: 'PACHA encontró un error y no registró el modelo.',
};

/**
 * The texts of an import that the core refused and that no dialog of its own words. Each says that
 * nothing was registered, because a refused import leaves nothing behind (UC-28 E7).
 */
export const IMPORT_FAILURES = {
  role: 'Tu rol no permite importar modelos: los importa quien practica el aprendizaje automático.',
  unknown:
    'PACHA no reconoce a la persona, el campo o el detector de este modelo. Nada se registró.',
  notBuilt: 'Esta parte de PACHA todavía no está construida. Nada se registró.',
  unavailable:
    'PACHA no pudo guardar el registro del modelo ahora. Nada se registró; vuelve a intentarlo.',
  noCore: 'PACHA todavía no responde. Nada se registró; vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición. Nada se registró.',
  fault: 'PACHA encontró un error y no registró el modelo.',
  refused: 'PACHA no importó el modelo y nada cambió.',
  input: 'PACHA no aceptó los datos del modelo. Nada se registró; revisa cada campo.',
  cloud:
    'La nube de la organización no está disponible, y PACHA la necesita para registrar el modelo. Nada se registró.',
  noCategories:
    'El modelo no nombra ninguna categoría, y PACHA no puede emparejarlo. Nada se registró.',
} as const;

/**
 * The texts of the check of a model that gives no category, when the check fails (UC-28 E1.1).
 * Nobody has judged the file then, so none of them says that it is no model.
 */
export const CHECK_FAILURES: FailureTexts = {
  ...IMPORT_FAILURES,
  notBuilt: 'PACHA todavía no puede revisar el modelo. Nada se registró.',
  unavailable: 'PACHA no puede revisar el modelo ahora. Nada se registró; vuelve a intentarlo.',
  fault: 'PACHA encontró un error y no pudo revisar el modelo. Nada se registró.',
};

/** What each prohibition of a licence forbids (D-849). */
const PROHIBITION_TEXTS: Readonly<Record<Exclude<LicenceRestriction, 'Unknown'>, string>> = {
  ForbidsRedistribution: 'prohíbe redistribuirlo',
  ForbidsCommercialUse: 'prohíbe el uso comercial',
};

/**
 * Words what the licence that she typed restricts.
 *
 * The core answers `Unknown` alone, for a licence that it does not know. The sentence of that
 * answer has PACHA as its subject, so it cannot follow «La licencia» (D-849).
 *
 * @param restrictions - What the core said, at least one.
 * @returns A sentence such as «La licencia prohíbe el uso comercial.».
 */
export function restrictionText(restrictions: readonly LicenceRestriction[]): string {
  const words = restrictions.flatMap((restriction) =>
    restriction === 'Unknown' ? [] : [PROHIBITION_TEXTS[restriction]],
  );
  return words.length === 0
    ? 'PACHA no conoce esta licencia.'
    : `La licencia ${words.join(' y ')}.`;
}

/** What the model needs, as the warning of the hardware names it. */
const HARDWARE_TEXTS: Readonly<Record<HardwareNeed['hardware'], string>> = {
  Gpu: 'una GPU, que esta computadora no tiene',
  Processor: 'un procesador más rápido que el de esta computadora',
  Hpc: 'una computadora de alto rendimiento (HPC)',
};

/**
 * Words what the model needs and how slowly it would run here (UC-28 E4).
 *
 * The slowdown counts against the compact size of MegaDetector v6, which the core takes as its
 * reference for a run of 1 000 files.
 *
 * @param label - The model's name, version and size.
 * @param need - What the core said, with a slowdown above 1.
 * @returns The two sentences of the warning.
 */
export function hardwareText(label: string, need: HardwareNeed): string {
  // Rounds up, so a slowdown just above 1 never reads as «1 veces», the time of the reference.
  const times = new Intl.NumberFormat('es', {
    maximumFractionDigits: 1,
    roundingMode: 'ceil',
  }).format(need.slowdown);
  return `${label} está pensado para ${HARDWARE_TEXTS[need.hardware]}. En esta computadora tardaría unas ${times} veces lo que tarda MegaDetector v6 compacto en 1 000 archivos.`;
}

/** The texts of the notices of UC-28 E1, E5, E6 and E7. */
export const REFUSAL_TEXTS = {
  back: 'Volver al paso 1',
  understood: 'Entendido',
  notRunnable: 'No es un modelo que PACHA pueda correr',
  oneUnmapped: 'Falta emparejar una categoría',
  severalUnmapped: 'Faltan categorías por emparejar',
  unmappedText: 'Elige un valor de la organización para cada una. Nada se registró.',
  missingSpecies: 'Nombra una especie que la organización no tiene',
  missingValue: 'Nombra un valor que la organización no tiene',
  addValue: 'Si el valor falta, lo añade después una experta o una coordinadora.',
  noRoom: 'No hay espacio para los pesos',
  noRoomUnknown: 'PACHA no registró nada.',
  unreadText:
    'PACHA no pudo saber cuáles son. Revisa el valor de cada categoría. Nada se registró.',
  cancel: 'Cancelar',
  again: 'Importar otra vez',
  downloadUnknown:
    'La descarga falló o el archivo llegó dañado. PACHA no registró nada. Puedes importarlo otra vez.',
  notRunnableText: (name: string): string =>
    `PACHA no puede abrir «${name}» como un modelo: un modelo trae sus pesos y la descripción de lo que lee y devuelve. Nada se registró.`,
  unmatchedText: (field: string): string =>
    `Elige para cada categoría un valor que ya exista en «${field}».`,
  downloadTitle: (label: string): string => `No se pudo descargar ${label}`,
} as const;

/**
 * Says which title and which sentences the notice of UC-28 E1 shows.
 *
 * The list of failures says what failed. When it is missing or names nothing, the cause of the
 * refusal says it, so a model refused for a category is never called unfit to run.
 *
 * @param failures - What `list_validation_failures` answered, or none when the read failed.
 * @param name - The file or the model that she imports.
 * @param cause - Why the core refused.
 * @returns The title, the sentence and the categories to map.
 */
export function invalidText(
  failures: readonly ValidationFailure[] | undefined,
  name: string,
  cause: InvalidCause,
): { readonly title: string; readonly text: string; readonly categories: readonly string[] } {
  const categories = (failures ?? []).flatMap((failure) =>
    failure.reason === 'CategoryUnmapped' && failure.model_category !== null
      ? [failure.model_category]
      : [],
  );
  const notRunnable = failures?.some((failure) => failure.reason === 'NotRunnableModel') === true;
  if (notRunnable || (categories.length === 0 && cause === ImportRefusal.NotRunnable)) {
    return {
      title: REFUSAL_TEXTS.notRunnable,
      text: REFUSAL_TEXTS.notRunnableText(name),
      categories,
    };
  }
  return {
    title: categories.length === 1 ? REFUSAL_TEXTS.oneUnmapped : REFUSAL_TEXTS.severalUnmapped,
    text: categories.length === 0 ? REFUSAL_TEXTS.unreadText : REFUSAL_TEXTS.unmappedText,
    categories,
  };
}

/**
 * Words the sizes of the notice of UC-28 E6.
 *
 * The size of the weights rounds up and the free room rounds down, so the sentence never shows two
 * equal figures for a model that does not fit.
 *
 * @param label - The model's name, version and size.
 * @param room - What `get_weights_room` answered, or none when the read failed.
 * @returns The sentence of the notice.
 */
export function noRoomText(label: string, room: WeightsRoom | undefined): string {
  if (room === undefined) {
    return `${label} no cabe en esta computadora. ${REFUSAL_TEXTS.noRoomUnknown}`;
  }
  // The core counts both figures in megabytes of 1,000,000 bytes (get_weights_room).
  const size = String(Math.ceil(room.weights_size));
  const free = String(Math.floor(room.free_room));
  return `Los pesos de ${label} ocupan ${size} MB y esta computadora tiene ${free} MB libres. PACHA no registró nada.`;
}

// `get_download_outcome` counts in bytes, and the screens write megabytes of 1,000,000 bytes.
const BYTES_PER_MEGABYTE = 1_000_000;

/**
 * Words how the download ended (UC-28 E7).
 *
 * A part that arrived never reads as the whole: it rounds down and the expected size rounds up.
 * A file that arrived whole rounds both up.
 *
 * @param outcome - What `get_download_outcome` answered, or none when the read failed.
 * @returns The sentence of frame 881:114704.
 */
export function downloadText(outcome: DownloadOutcome | undefined): string {
  if (outcome === undefined) {
    return REFUSAL_TEXTS.downloadUnknown;
  }
  const round = outcome.received < outcome.expected ? Math.floor : Math.ceil;
  const received = String(round(outcome.received / BYTES_PER_MEGABYTE));
  const expected = String(Math.ceil(outcome.expected / BYTES_PER_MEGABYTE));
  const what =
    outcome.download_fault === 'DownloadFailed'
      ? `La descarga se detuvo en ${received} MB de ${expected} MB.`
      : `El archivo llegó dañado: llegaron ${received} MB de ${expected} MB.`;
  return `${what} PACHA no registró nada. Puedes importarlo otra vez.`;
}

/** The texts of the registered model of frame 885:114890. */
export const REGISTERED_TEXTS = {
  subtitle: 'PACHA lo validó. Así queda en la lista de modelos.',
  loading: 'Leyendo el modelo registrado…',
  failed: 'El modelo quedó registrado, pero PACHA no pudo leer su resumen ahora.',
  retry: 'Volver a intentarlo',
  understood: 'Entendido',
  state: 'Estado',
  identifier: 'Identificador',
  size: 'Tamaño',
  categories: 'Categorías',
  provenance: 'Procedencia',
  licence: 'Licencia',
  photos: 'Fotos de la organización',
  training: 'Entrenamiento',
  threshold: 'Umbral de detección',
  partTaught: 'estaciones de entrenamiento',
  partWhole: 'todas las estaciones',
  noThreshold: 'Ninguno por ahora. Lo escribe una experta.',
  localOnly: 'solo para uso local',
  title: (label: string): string => `${label} está registrado`,
} as const;

/** The texts of the notice of frame 237:60482. */
export const ALREADY_TEXTS = {
  title: 'Ya está registrado',
  understood: 'Entendido',
  other: 'Otro tamaño de un modelo es un modelo aparte.',
} as const;

const MONTHS = [
  'ene',
  'feb',
  'mar',
  'abr',
  'may',
  'jun',
  'jul',
  'ago',
  'sep',
  'oct',
  'nov',
  'dic',
] as const;

/**
 * Writes a day as frame 237:60482 does: the day and three letters of the month.
 *
 * @param date - A date as the core sends it, such as «2026-09-28».
 * @returns Text such as «28 sep», or the date itself when it has no such form.
 */
export function shortDay(date: string): string {
  const parts = /^\d{4}-(\d{2})-(\d{2})/u.exec(date);
  const month = parts === null ? undefined : MONTHS[Number(parts[1]) - 1];
  if (parts === null || month === undefined) {
    return date;
  }
  return `${String(Number(parts[2]))} ${month}`;
}

/**
 * Writes the notice that the model is registered already.
 *
 * @param label - The model's name, version and size.
 * @param since - The day it was registered and its state, as `get_model_summary` gave them, or
 *     none when that read failed.
 * @returns The sentence of frame 237:60482; without the read it leaves out the day and the state.
 */
export function alreadyText(
  label: string,
  since: { readonly day: string; readonly state: string } | undefined,
): string {
  const when = since === undefined ? '' : ` desde el ${shortDay(since.day)} y está ${since.state}`;
  return `${label} ya está registrado${when}: no se importa nada. ${ALREADY_TEXTS.other}`;
}

/**
 * Writes the line «Categorías» of the registered model: each category with its value.
 *
 * @param mapping - The lines that the core keeps.
 * @param valueNames - The name of each value, by identifier.
 * @returns Text such as «animal → animal · persona → persona».
 */
export function categoriesText(
  mapping: ModelSummary['mapping'],
  valueNames: ReadonlyMap<string, string>,
): string {
  return mapping
    .map((line) => `${line.model_category} → ${valueNames.get(line.mapped_value) ?? '—'}`)
    .join(' · ');
}

/**
 * Writes what the model declared about the organisation's photos.
 *
 * @param training - The declaration that the core keeps.
 * @param versionName - The name of the dataset version it names, when the dialog knows it.
 * @returns The sentence of the line «Fotos de la organización».
 */
export function photosText(
  training: ModelSummary['declared_training'],
  versionName: string | undefined,
): string {
  switch (training.training_answer) {
    case 'DidNotLearn':
      return 'No aprendió de las fotos de la organización.';
    case 'NobodyKnows':
      return 'No se sabe si aprendió de las fotos de la organización.';
    case 'LearnedFromOrganisationPhotos': {
      const part =
        training.stations.length > 0 ? REGISTERED_TEXTS.partTaught : REGISTERED_TEXTS.partWhole;
      const version = versionName ?? 'una versión del conjunto';
      return `Aprendió de las fotos de la organización: ${version}, ${part}.`;
    }
  }
}

/**
 * Writes whether a training run can start from the model (UC-28 step 2).
 *
 * @param canStart - What the core says.
 * @param kind - What the model does; a detector is never the base of a training run (D-922).
 * @returns The sentence of the line «Entrenamiento».
 */
export function trainingText(canStart: boolean, kind: ModelKind): string {
  if (canStart) {
    return 'Un entrenamiento puede partir de él.';
  }
  return kind === 'Detector'
    ? 'Ningún entrenamiento parte de él: PACHA no entrena detectores en la versión 1.'
    : 'Ningún entrenamiento parte de él: PACHA no trae su arquitectura.';
}

/**
 * Writes a detector's threshold with the decimal comma of the Spanish screens.
 *
 * @param threshold - What the core keeps, or none.
 * @returns The sentence of the line «Umbral de detección».
 */
export function thresholdText(threshold: number | null): string {
  if (threshold === null) {
    return REGISTERED_TEXTS.noThreshold;
  }
  return `${String(threshold).replace('.', ',')}, el valor por defecto. Lo cambia una experta cuando elige el modelo actual.`;
}

/**
 * Writes the line «Licencia»: the licence, and «solo para uso local» when the model is.
 *
 * @param licence - The licence that the core keeps.
 * @param localOnly - Whether the model works on the organisation's computers only.
 * @returns The licence, with the mark when it applies.
 */
export function licenceText(licence: string, localOnly: boolean): string {
  return localOnly ? `${licence} · ${REGISTERED_TEXTS.localOnly}` : licence;
}
