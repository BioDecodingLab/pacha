/**
 * The Spanish texts of the import of an external model, in sentence case (CODING_RULES §3):
 * the dialog of frame 61:6711, the registered model of frame 885:114890 and the notice of
 * frame 237:60482.
 *
 * The texts name no organisation: where a frame writes the name of one, the text says «la
 * organización» (D-1082).
 */

import { Missing, type ModelSummary, type RankLabels } from './import-model.ts';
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
  noLines: 'PACHA no propone ningún valor para las categorías de este modelo.',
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
 * The texts of an import that the core refused. Each text says that nothing was registered,
 * because a refused import leaves nothing behind (UC-28 E7). The refusals E1 and E3 to E7 have
 * texts of their own in the task WS35-CHECKS; until then every refusal of the contract says the
 * same.
 */
export const IMPORT_FAILURES = {
  role: 'Tu rol no permite importar modelos: los importa quien practica el aprendizaje automático.',
  unknown:
    'PACHA no reconoce a la persona, el campo o el detector de este modelo. Nada se registró.',
  notBuilt: 'Esta parte de PACHA todavía no está construida. Nada se registró.',
  unavailable:
    'PACHA no pudo descargar el modelo ni guardar su registro ahora. Nada se registró; vuelve a intentarlo.',
  noCore: 'PACHA todavía no responde. Nada se registró; vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición. Nada se registró.',
  fault: 'PACHA encontró un error y no registró el modelo.',
  refused:
    'PACHA no importó el modelo y nada cambió. Revisa el archivo, las categorías y el espacio libre.',
  input: 'PACHA no aceptó los datos del modelo. Nada se registró; revisa cada campo.',
  cloud:
    'La nube de la organización no está disponible, y PACHA la necesita para registrar el modelo. Nada se registró.',
} as const;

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
