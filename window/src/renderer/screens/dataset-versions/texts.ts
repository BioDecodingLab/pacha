/**
 * The Spanish texts of the screen «Conjuntos de datos» (UC-08 and UC-38), as the Figma frames
 * 58:4244, 58:4518, 58:4906, 605:93485, 713:97639, 921:128763, 963:184019 and 963:184099 write
 * them (D-1117). The refinements of those texts are listed in docs/screens/dataset-versions.md.
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/**
 * Words a count with its noun.
 *
 * @param count - The count, written with the thousands separated by a space.
 * @param one - The noun for one.
 * @param many - The noun for any other count.
 * @returns Such as «2 estaciones».
 */
export function counted(count: number, one: string, many: string): string {
  return `${figure(count)} ${count === 1 ? one : many}`;
}

/**
 * Writes a whole number as the frames do, with a space between the thousands.
 *
 * @param value - The number.
 * @returns Such as «30 000».
 */
export function figure(value: number): string {
  return Math.round(value)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/gu, '\u202F');
}

/**
 * Writes a share as a whole percentage.
 *
 * @param share - A share between 0 and 1.
 * @returns Such as «18 %».
 */
export function percent(share: number): string {
  // The space does not break, so the sign never stands alone on a line.
  return `${String(Math.round(share * 100))}\u00A0%`;
}

// Spanish writes «e» before a word that starts with the sound «i», but «y» before «hie» and «io».
const SOUNDS_I = /^h?[ií](?![aeoáéó])/iu;

/**
 * Joins names into one Spanish list.
 *
 * @param names - The names.
 * @returns Such as «RIV01, RIV02 y RIV03», or «Sexo e Individuo».
 */
export function listed(names: readonly string[]): string {
  if (names.length < 2) {
    return names.join('');
  }
  const last = names[names.length - 1] ?? '';
  return `${names.slice(0, -1).join(', ')} ${SOUNDS_I.test(last) ? 'e' : 'y'} ${last}`;
}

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
 * Writes a calendar date as the frames do.
 *
 * @param date - The date as `YYYY-MM-DD`.
 * @returns Such as «21 oct 2026».
 */
export function day(date: string): string {
  const [year = '', month = '', number = ''] = date.split('-');
  return `${String(Number(number))} ${MONTHS[Number(month) - 1] ?? ''} ${year}`;
}

/** The roles as the screen words them. */
export const ROLE_TEXTS: Readonly<Record<Schemas['Role'], string>> = {
  annotator: 'anotadora o anotador',
  expert: 'experta o experto',
  specialist: 'especialista',
  coordinator: 'coordinación',
  'ML practitioner': 'practicante de ML',
};

/** The evidence levels that the sentence offers; no level takes a label from a model alone. */
export const EVIDENCE_TEXTS: Readonly<Record<Schemas['EvidenceLevel'], string>> = {
  'Final fields': 'solo campos Final',
  'Final fields and expert answers': 'campos Final y los que respondió una experta',
  'every human answer': 'toda respuesta humana',
  'models only': 'solo modelos',
};

/** A species group's or species' rank, in words. */
export const RANK_TEXTS: Readonly<Record<Schemas['TaxonRank'], string>> = {
  species: 'especie',
  genus: 'género',
  family: 'familia',
  order: 'orden',
  class: 'clase',
};

/** The words of each warning of a category, shortest first in the table's «Aviso» column. */
export const WARNING_TEXTS: Readonly<Record<Schemas['CategoryWarning'], string>> = {
  FewFrames: 'pocos ejemplos',
  FewTracks: 'pocos ejemplos',
  FewStations: 'pocos ejemplos',
  FewTrainingCrops: 'menos de 150 recortes',
  NotTestedAtNewPlace: 'sin lugar de prueba',
  TooFewTestTracksToScore: 'pocas pistas para puntuar',
  BelowF1TestMinimum: 'muy pocos datos para F1',
};

/** The words of the model states in the list of training runs. */
export const MODEL_STATE_TEXTS: Readonly<Record<Schemas['ModelState'], string>> = {
  Registered: 'registrado',
  Accepted: 'aceptado',
  Current: 'actual',
  Superseded: 'reemplazado',
  Rejected: 'rechazado',
};

/** What keeps a version from being deleted, in words. */
export const BLOCKER_TEXTS: Readonly<Record<Schemas['DeletionBlocker'], string>> = {
  TrainingRunNamesVersion: 'la usaron entrenamientos',
  EvaluationRestsOnVersion: 'una evaluación se apoya en ella',
  ModelDeclaresVersion: 'un modelo la declara como su entrenamiento',
  AnotherVersionExtendsIt: 'otra versión la extiende',
};

/** The parts of an export, in words. */
export const PART_TEXTS: Readonly<Record<Schemas['ExportPart'], string>> = {
  CocoAnnotations: 'anotaciones COCO Camera Traps',
  YoloDetectorView: 'vista YOLO para el detector',
  ClassifierCrops: 'recortes por clase',
  MegaDetectorResults: 'resultados del detector',
  CroissantMetadata: 'metadatos Croissant',
  Datasheet: 'ficha de datos',
  Statistics: 'estadísticas',
  Checksums: 'sumas de control',
  Manifest: 'manifiesto',
  SplitOrderAndChecks: 'orden del sorteo y comprobaciones',
};

/** The other texts of the screen. */
export const TEXTS = {
  title: 'Conjuntos de datos',
  subtitle:
    'Versiones para entrenar modelos con las respuestas de las personas. Nunca con las de un modelo.',
  listNote: 'La lista se queda en pantalla y no se guarda como archivo.',
  generate: 'Generar un conjunto',
  loading: 'Cargando…',
  retry: 'Reintentar',
  noMember: 'Identifícate para ver los conjuntos de datos.',
  role: 'Solo la coordinación y los practicantes de ML ven los conjuntos de datos.',
  newTitle: 'Nuevo conjunto',
  newNote: 'Arma la frase',
  sentenceStart: 'Quiero un conjunto de',
  sentenceFrom: 'del',
  sentenceTo: 'al',
  sentenceLearn: 'para aprender',
  sentenceNoPeople: 'sin fotos de personas',
  sentenceAnd: 'y',
  surveys: 'Campañas',
  periodFrom: 'Desde',
  periodTo: 'Hasta',
  chooseField: 'elige los campos',
  evidence: 'Nivel de evidencia',
  sentenceHelp:
    'Cada campo entra por su cuenta donde alcanza el nivel elegido: solo campos Final, por ' +
    'defecto; también los que respondió una experta; o toda respuesta humana. Ninguna etiqueta ' +
    'sale solo de un modelo. Las fotos con personas quedan fuera. PACHA sortea los lugares de ' +
    'prueba; nadie los mueve.',
  noScope: 'Elige campañas, despliegues o un periodo.',
  noField: 'Elige al menos un campo que aprenda el modelo.',
  halfPeriod: 'Escribe las dos fechas del periodo o ninguna.',
  backwardPeriod: 'La fecha final va después de la inicial.',
  versions: 'Versiones',
  versionsNote: 'Cada una con su alcance, categorías y lugares de prueba',
  search: 'Buscar versión',
  filterSurvey: 'Campaña',
  filterField: 'Campo objetivo',
  everySurvey: 'Todas las campañas',
  everyField: 'Todos los campos',
  version: 'Versión',
  scope: 'Alcance',
  categories: 'Categorías',
  testPlaces: 'Lugares de prueba',
  use: 'Uso',
  noUse: 'sin uso todavía',
  noLongerInUse: 'ya no se usa',
  noTestPlaces: 'ninguno: sin prueba en un lugar nuevo',
  emptyTitle: 'Sin versiones',
  noneMatch: 'Ninguna versión coincide. Tampoco coincide ninguna de las que ya no se usan.',
  noneInUse: 'Ninguna versión en uso coincide.',
  showReport: 'Ver informe de',
  reportEmpty: 'Elige una versión de la lista para ver su informe.',
  changeCategories: 'Categorías',
  changeTracks: 'Pistas en total',
  changeStations: 'Lugares de prueba',
  changeAnswers: 'Respuestas usadas',
  previewCrumb: 'Vista previa',
  abandon: 'Abandonar',
  abandoned: 'No se guardó ninguna versión.',
  confirm: 'Confirmar y guardar la versión',
  review: 'Revisar la propuesta',
  adjust: 'Unir, quitar o limitar',
  categoriesNote:
    'Las categorías del campo que aprende el modelo. PACHA comprueba el reparto para ellas.',
  category: 'Categoría',
  photos: 'Fotos',
  crops: 'Recortes (total · prueba)',
  places: 'Lugares',
  localities: 'Localidades',
  sequences: 'Secuencias',
  deployments: 'Despliegues',
  night: 'Noche',
  warning: 'Aviso',
  fine: 'bien',
  detectorOnly: 'Solo para el detector, no para el clasificador',
  carried: 'Campos que lleva',
  split: 'Reparto por lugares',
  splitNote: 'PACHA sorteó los lugares de prueba. Nadie los mueve.',
  localitiesNote:
    'Fuera de la coordinación, las localidades se ven por número, como «localidad 1».',
  howDrawn: 'Ver cómo sorteó',
  howTitle: 'Cómo sorteó PACHA la prueba',
  howText:
    'PACHA ordena los lugares al azar y aparta lugares enteros, en ese orden, hasta llegar a la ' +
    'parte de prueba de las pistas. Luego comprueba. Si algo falla, prueba el orden siguiente, ' +
    'hasta un máximo de sorteos que fija la organización.',
  order: 'El orden al azar; «prueba» marca lo que aparta',
  held: 'prueba',
  trains: 'entrena',
  validates: 'valida',
  stationsByPlace: 'Estaciones por localidad',
  agreement: 'Acuerdo entre personas',
  agreementNote: 'Se mide sobre el mismo alcance',
  noTargetAgreement: 'Sin cifra de acuerdo',
  noAgreement:
    'Sin cifra de acuerdo: ninguna secuencia la respondieron dos personas en lotes de anotación.',
  nearIdentical: 'Fotos casi iguales',
  nearIdenticalNote:
    'Las estaciones de cada grupo comparten fotos casi iguales, quedan del mismo lado del ' +
    'reparto y cuentan como una sola.',
  unfairTitle: 'Sin reparto justo',
  unfairConsequence:
    'Si confirmas, ningún lugar se aparta, todos entrenan y la versión dirá que no tiene prueba ' +
    'en un lugar nuevo. Un modelo entrenado con ella nunca se acepta para usarlo.',
  unfairOneStation: 'Una sola estación tiene todas las secuencias.',
  nothingTitle: 'No hay nada con qué entrenar',
  onlyModels: 'En este alcance solo los modelos analizaron las secuencias.',
  noneMeets: 'Ningún campo alcanza el nivel de evidencia elegido en este alcance.',
  lineTitle: 'Guardar la versión',
  lineText: 'PACHA rechaza un nombre que ya tiene otra línea. El número lo fija PACHA al guardar.',
  lineLabel: 'Nombre de la línea',
  lineRequired: 'Escribe el nombre de la línea.',
  lineTaken: 'Ya hay una línea con ese nombre. Escribe otro.',
  save: 'Guardar la versión',
  back: 'Volver',
  apply: 'Aplicar',
  close: 'Cerrar',
  thinTitle: 'Categorías con pocos ejemplos',
  thinText:
    'Con menos de 150 recortes para entrenar, el modelo casi no aprende a reconocerlas. ' +
    'Confirma la propuesta de PACHA o elige otra.',
  proposalMark: 'Propuesta de PACHA',
  whatToDo: 'Qué hacer con',
  merge: 'Unirla a su rango superior',
  drop: 'Quitarla del conjunto',
  cap: 'Limitar las categorías grandes',
  keep: 'Conservarla sin prueba en un lugar nuevo',
  mergeText: 'Entra con las demás categorías de su rango, para que ninguna contenga a otra.',
  dropText:
    'Sus pistas pierden solo esta etiqueta y los campos que dependen de ella; siguen para los ' +
    'demás campos de la versión.',
  capText:
    'Tú pones el tope de recortes de entrenamiento. PACHA se queda con pistas enteras, en el ' +
    'orden al azar de la versión, hasta llegar al tope.',
  keepText:
    'No tendrá cifra de las estaciones de prueba. La evaluación dirá «no se probó en un lugar ' +
    'nuevo» y mostrará su resultado de los cinco grupos. Sin los cinco grupos, su línea dirá ' +
    'que no tiene cifra.',
  keepOneStationText:
    'No tendrá cifra de las estaciones de prueba. Como está en una sola estación, tampoco ' +
    'tendrá la de los cinco grupos, y su línea dirá que no tiene cifra.',
  capLabel: 'Recortes de entrenamiento como máximo',
  capRequired: 'Escribe un número entero mayor que cero.',
  adjustText:
    'Cambia solo las categorías que quieras. PACHA sortea de nuevo desde los mismos órdenes al ' +
    'azar.',
  leave: 'Dejarla como está',
  leaveText: 'La versión la aprende con lo que hoy cuenta.',
  noDrawText: 'Ningún sorteo colocó todas las categorías en un lugar de prueba.',
  noPlaceText:
    'Ningún reparto que pase las comprobaciones aparta un lugar de estas categorías. Nadie mueve ' +
    'una estación de prueba.',
  noPlaceTitle: 'Categorías sin lugar de prueba',
  unnamedValue: 'categoría sin nombre a tu vista',
  unnamedField: 'campo sin nombre a tu vista',
  unreadName: 'nombre sin leer',
  unreadDeployments: 'PACHA no pudo leer los despliegues, así que la frase no los ofrece.',
  unreadNames: 'PACHA no pudo leer algunos nombres, que salen como «nombre sin leer».',
  trainTracks: 'Pistas (entrena · valida · prueba)',
  testPlacesOfCategory: 'Lugares (con prueba)',
  checkedField: 'comprobado por el reparto',
  uncheckedField: 'sin comprobar',
  unnamedDeployment: 'despliegue sin código',
  unnamedCarried: 'valor sin nombre a tu vista',
  detectorsTitle: 'Más de un detector',
  detectorsText:
    'dibujaron las cajas de este alcance, así que sus recortes pueden no ser comparables.',
  thinTag: 'menos de 150 recortes',
  unplacedTag: 'sin lugar de prueba',
  undo: 'Deshacer la decisión',
  undoText: 'La categoría vuelve a contar como antes.',
  undoJoinsText: 'La categoría vuelve unida a su rango superior, como las demás de su rango.',
  mergedNote: 'Unida a su rango superior.',
  droppedNote: 'Quitada del conjunto.',
  cappedNote: 'No está en la vista previa, y su tope sigue en la versión.',
  undoCapText: 'El tope de esta categoría sale de la versión.',
  capShared: 'Usa el mismo tope que',
  applyNote:
    'Al aplicar, PACHA sortea de nuevo desde los mismos órdenes al azar y guarda las ' +
    'comprobaciones.',
  unplacedNote: 'Nadie mueve una estación de prueba.',
  exportButton: 'Exportar en COCO Camera Traps',
  exportTitle: 'Versión exportada',
  savedDone: 'Versión guardada.',
  toList: 'Volver a las versiones',
  details: 'Detalles',
  byCategory: 'Categorías y reparto',
  learns: 'Aprende',
  comesFrom: 'Viene de',
  splitRow: 'Reparto',
  groups: 'Cinco grupos',
  randomOrder: 'Orden al azar',
  excluded: 'Excluidas',
  sampling: 'Muestreo',
  detector: 'Detector',
  evidenceRow: 'Evidencia',
  cropsStat: 'Recortes',
  tracksStat: 'Pistas',
  alpha: 'Acuerdo α',
  noRestrictedDropped: 'No se quita ningún campo restringido.',
} as const;

/** The words of each way a read or an act can fail. */
export const FAILURE_TEXTS = {
  role:
    'Tu rol no permite ver los conjuntos de datos: los ven la coordinación y los practicantes ' +
    'de ML.',
  unknown: 'PACHA no reconoce la persona o la versión que pide esta computadora.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede leer los conjuntos ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición, y nada cambió.',
  fault: 'PACHA encontró un error y no pudo atender los conjuntos de datos.',
} as const;
