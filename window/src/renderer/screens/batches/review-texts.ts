/** The Spanish texts of the review partition (frame 237:23053, UC-06 V5). */

import type { components } from '../../../shared/api/schema.ts';
import { listWords } from './texts.ts';

type ReviewReason = components['schemas']['ReviewReason'];

/** The words of each reason that brings a field to the review queue. */
export const REASONS: Readonly<Record<ReviewReason, string>> = {
  flag: 'Bandera',
  'answers disagree': 'Respuestas en desacuerdo',
  'disputed blank': 'Vacía en disputa',
  'blank drawn for the audit': 'Vacía de la auditoría',
  'disagreement of the audit': 'Desacuerdo de la auditoría',
  'individual to confirm': 'Individuo por confirmar',
  'sensitive species': 'Especie sensible',
  'random check': 'Comprobación al azar',
  'doubted in an analysis': 'Duda en un análisis',
};

/** The reasons that the menu offers, which the use case lists (UC-06, rules). */
export const OFFERED_REASONS: readonly ReviewReason[] = [
  'flag',
  'answers disagree',
  'sensitive species',
  'random check',
  'doubted in an analysis',
];

const doubts = (count: number): string => (count === 1 ? '1 duda' : `${String(count)} dudas`);

/** The words of the sentence, the counts and the table of a review partition. */
export const REVIEW = {
  lead: 'Quiero lotes de revisión de',
  in: 'en',
  from: 'de',
  by: ', por',
  of: ', de',
  criteria: { BySpeciesGroup: 'grupo de especies', BySurvey: 'campaña' },
  groups: 'Cada grupo de especies da sus lotes, para que los revise quien conoce ese grupo.',
  surveys: 'Cada campaña da sus lotes.',
  addReason: '+ motivo de la duda',
  addField: '+ campo',
  reasonLabel: 'Motivo de la duda',
  fieldLabel: 'Campo de la duda',
  reasonsList: `Motivos: ${OFFERED_REASONS.map((reason) => REASONS[reason]).join(', ')}`,
  note: 'Un lote de revisión lleva campos dudosos de la cola de revisión, no secuencias enteras, y va a la oferta de las expertas. Lleva un campo restringido solo si la coordinación deja que lo vean y lo respondan las expertas y los especialistas.',
  size: (size: string): string => (size === '1' ? '1 duda' : `${size} dudas`),
  sizeInput: 'Dudas por lote',
  sizeProblem: (largest: number | undefined): string =>
    largest === undefined
      ? 'El tamaño del lote debe ser un número entero de 1 o más.'
      : `El tamaño del lote debe ser un número entero entre 1 y ${String(largest)}, las dudas del alcance.`,
  waiting: 'Campos dudosos que esperan',
  total: (count: number): string => `${doubts(count)} ${count === 1 ? 'entra' : 'entran'}`,
  cut: (batches: number, size: number): string =>
    ` · ${batches === 1 ? '1 lote' : `${String(batches)} lotes`} de hasta ${String(size)}`,
  nothing: 'Ninguna duda entra con este pedido.',
  noGroup: 'Varios grupos o ninguno',
  onList: 'En «necesita otro experto o un especialista»',
  waitingOnList: (count: number): string =>
    `${doubts(count)} ${count === 1 ? 'espera' : 'esperan'} en «necesita otro experto o un especialista»: solo ${count === 1 ? 'entra' : 'entran'} en un lote al que nombres un especialista.`,
  badge: 'Revisión',
  title: (batches: number, count: number): string =>
    `Propuesta: ${batches === 1 ? '1 lote' : `${String(batches)} lotes`} de revisión, ${doubts(count)}`,
  columns: {
    group: 'Grupo de especies',
    doubts: 'Dudas',
    sequences: 'Secuencias',
    fields: 'Campos',
    reasons: 'Motivos',
  },
  reservedFor: (
    levels: readonly string[],
    survey: string,
    left: string,
  ): { readonly lead: string; readonly rest: string; readonly left: string } => ({
    lead: `Las dudas de ${levels.length === 0 ? survey : listWords(levels)} quedan reservadas para ti`,
    rest: 'mientras particionas, sea cual sea el periodo o los filtros. Un pedido de anotación no las bloquea. Las demás coordinadoras lo ven en menos de 5 segundos. Se liberan al aceptar o abandonar, o tras 10 minutos sin que tu computadora responda:',
    left: `quedan ${left}`,
  }),
  /** The reminder that brought her here (UC-06 V5). */
  reminded: (waiting: number): string =>
    `PACHA te lo recordó: ${waiting === 1 ? '1 campo dudoso espera' : `${String(waiting)} campos dudosos esperan`} fuera de un lote de revisión${waiting > 50 ? ', más de 50' : ''}.`,
};
