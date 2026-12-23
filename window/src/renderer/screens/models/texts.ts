/**
 * The Spanish texts of the models screen, in sentence case (CODING_RULES §3).
 *
 * The screen keeps every text here, so a change of wording touches one file. The words of the
 * states come from the glossary's «States of model».
 */

import type { ModelKind, ModelOrigin, ModelState } from './model-view.ts';

/** The Spanish name of each state, as frame 60:4739 writes it. */
export const STATE_LABELS: Readonly<Record<ModelState, string>> = {
  Registered: 'Registrado',
  Accepted: 'Aceptado',
  Current: 'Actual',
  Superseded: 'Reemplazado',
  Rejected: 'Rechazado',
};

/** The Spanish name of each kind, as frame 60:4739 writes «Clasificador». */
export const KIND_LABELS: Readonly<Record<ModelKind, string>> = {
  Detector: 'Detector',
  Classifier: 'Clasificador',
};

/**
 * Writes the second line of the column «Modelo»: the kind, and the size when the model has one.
 *
 * The size tells apart two models of one name and version, since each size is a model of its
 * own (D-818).
 *
 * @param kind - The model's kind.
 * @param size - The model's size as typed at its import, or none.
 * @returns Text such as «Clasificador» or «Detector · tamaño compacto».
 */
export function kindAndSize(kind: ModelKind, size: string | null): string {
  return size === null ? KIND_LABELS[kind] : `${KIND_LABELS[kind]} · tamaño ${size}`;
}

/** The texts of the screen, which the tests read through the same names. */
export const TEXTS = {
  screenTitle: 'Modelos',
  // Frame 60:4739 writes this line under the title while models exist.
  screenDescription:
    'El modelo actual propone especies al anotar. Solo un modelo aceptado puede ser el actual.',
  // Frame 136:13650 writes this line while none exists.
  emptyDescription: 'Los modelos proponen cajas y especies; las personas deciden.',
  noMember: 'Entra con tu cuenta para ver los modelos.',
  loading: 'Leyendo los modelos…',
  retry: 'Volver a intentarlo',
  listTitle: 'Todos los modelos',
  search: 'Buscar modelo',
  kindFilter: 'Tipo',
  stateFilter: 'Estado',
  columnModel: 'Modelo',
  columnState: 'Estado',
  columnOrigin: 'Origen',
  columnWeights: 'Pesos',
  // Only assistive tools read the name of the column of the row's acts.
  columnActs: 'Acciones',
  untested: 'Sin probar',
  trainedHere: 'Entrenado aquí',
  publicSource: 'Público',
  fromFile: 'Importado de un archivo',
  weightsRetired: 'Pesos retirados',
  weightsKept: 'Disponibles',
  emptyTitle: 'Todavía no hay modelos',
  emptyText:
    'Importa MegaDetector y SpeciesNet para que las secuencias lleguen con propuestas, o importa los resultados que ya tienes de otro programa.',
  noMatchTitle: 'Ningún modelo coincide',
  noMatchText: 'Cambia la búsqueda o los filtros.',
  pageRange: (first: number, last: number, total: number): string =>
    total === 0 ? '0 de 0' : `${String(first)}–${String(last)} de ${String(total)}`,
} as const;

/** The texts of a read that failed, one for each reason the core or the window gives. */
export const FAILURE_TEXTS = {
  role: 'Tu rol no permite ver los modelos: los ven las personas expertas y quien practica el aprendizaje automático.',
  unknown: 'PACHA no reconoce a la persona que usa esta computadora.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede leer los modelos ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición, y nada cambió.',
  fault: 'PACHA encontró un error y no pudo leer los modelos.',
} as const;

/**
 * Writes the column «Origen» as frame 60:4739 does: «Entrenado aquí · selva-2025-v2» and
 * «Público · Google».
 *
 * @param origin - Where the model came from.
 * @returns The origin in words.
 */
export function originText(origin: ModelOrigin): string {
  switch (origin.kind) {
    case 'trained here':
      return origin.datasetVersion === null
        ? TEXTS.trainedHere
        : `${TEXTS.trainedHere} · ${origin.datasetVersion}`;
    case 'public':
      return `${TEXTS.publicSource} · ${origin.source}`;
    case 'file':
      return TEXTS.fromFile;
  }
}
