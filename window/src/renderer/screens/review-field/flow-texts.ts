/**
 * The Spanish texts of the kinds of answer in a review: boxes before the answer, several doubts,
 * a person, a coarser rank, a reopened field, a locked answer and an answer not blind (UC-16 V1
 * to V4, V8, V10, V12 and E9; C1 keeps Spanish to the screen-text files).
 */

import { countLabel } from '../import-card/format.ts';

const counted = (count: number, one: string, many: string): string =>
  `${countLabel(count)} ${count === 1 ? one : many}`;

/** The texts of her boxes before she answers. */
export const BOX_TEXTS = {
  title: 'Tus cajas',
  hint: 'Con «Dibujar caja» (N) añades una caja y con «Seleccionar» (V) la mueves o la ajustas. Las cajas de quienes anotaron no cambian.',
  kindLabel: 'La caja nueva muestra',
  kinds: { animal: 'El animal', person: 'Una persona', vehicle: 'Un vehículo' },
  pending: (count: number) =>
    `${counted(count, 'caja tuya', 'cajas tuyas')} sin guardar: PACHA ${count === 1 ? 'la' : 'las'} guarda con tu respuesta.`,
  discard: 'Quitar mis cajas',
  track: (kind: 'animal' | 'person' | 'vehicle', number: number) =>
    `${{ animal: 'Animal', person: 'Persona', vehicle: 'Vehículo' }[kind]} ${countLabel(number)}`,
  newBox: (kind: 'animal' | 'person' | 'vehicle', number: number) =>
    `${{ animal: 'Animal nuevo', person: 'Persona nueva', vehicle: 'Vehículo nuevo' }[kind]} ${countLabel(number)}`,
} as const;

/** The texts of the other kinds of answer. */
export const FLOW_TEXTS = {
  unknownCounts: 'Tu «No sé» cuenta como voto.',
  unknownOpen: 'El campo sigue Abierto para otra experta.',
  unknownFinal: 'El campo quedó Final como desconocido.',
  yourComment: (comment: string) => `Tu comentario: «${comment}».`,
  commentLabel: 'Tu comentario (opcional)',
  onlyExpert:
    'Ninguna otra experta puede responderlo: el campo espera en «necesita otro experto o un especialista».',
  ranks: { genus: 'género', family: 'familia', order: 'orden', class: 'clase' },
  coarserCounts: (rank: string) =>
    `Tu respuesta cuenta en el rango ${rank} y en los rangos superiores.`,
  coarserOpen: 'El campo sigue Abierto para otra experta o un especialista.',
  doubtsTitle: 'Dudas de esta secuencia',
  // «Persona» is feminine, while «Animal» and «Vehículo» are masculine.
  ofTrack: { animal: 'del', person: 'de la', vehicle: 'del' },
  doubtOfTrack: (field: string, of: string, track: string) => `${field} ${of} ${track}`,
  doubtAnswered: 'respondida',
  doubtWaits: 'sin responder',
  doubtReading: 'Leyendo el campo…',
  peopleTitle: 'Personas y vehículos',
  people: (people: number, vehicles: number) =>
    `Las pistas de esta secuencia muestran ${counted(people, 'persona', 'personas')} y ${counted(vehicles, 'vehículo', 'vehículos')}.`,
  notPublic: (count: number) =>
    count === 0
      ? 'Ninguna foto ni ningún video está marcado para no publicarse.'
      : `${counted(count, 'foto o video no se publica', 'fotos o videos no se publican')}.`,
  peopleMethod:
    'PACHA cuenta las personas y los vehículos por sus pistas, y no publica las fotos ni los videos que los muestran.',
  peopleUnread: 'PACHA no pudo contar las personas y los vehículos.',
  reopened: (field: string) => `${field} vuelve a Abierto.`,
  reopenedLead: (value: string, gap: string, points: string, asked: string) =>
    `Era Final cuando respondiste. Con tu respuesta, «${value}» lidera por ${gap} puntos (${points}), menos de los ${asked} que pide la regla.`,
  reopenedPlain: 'Era Final cuando respondiste y con tu respuesta la regla ya no se cumple.',
  against: (first: string, second: string) => `${first} contra ${second}`,
  reopenedTold:
    'Pasa a las demás expertas. PACHA avisa a quienes lo respondieron y a la coordinación.',
  reopenedAlone:
    'Ninguna otra experta puede responderlo: pasa a la lista de la coordinación, «necesita otro experto o un especialista». PACHA avisa a quienes lo respondieron y a la coordinación.',
  lockedIn: (field: string) =>
    `Tu respuesta en ${field} está bloqueada: ya viste las respuestas anteriores y cambiarla podría copiarlas.`,
  offerBoth:
    'Puedes añadir un comentario a tu respuesta o escalar el campo a otra experta o a un especialista.',
  offerComment: 'Puedes añadir un comentario a tu respuesta.',
  addComment: 'Añadir un comentario',
  escalateAgain: 'Escalar a otra experta',
  lockUnread: 'PACHA no pudo leer qué puedes hacer con tu respuesta.',
  notBlind: 'no a ciegas',
  shownAlone:
    'Viste las respuestas de este campo como coordinadora, así que no puedes responderlo a ciegas. Eres la única experta activa: respóndelo marcado «no a ciegas». La calibración no aprende de tu respuesta.',
  shownOther:
    'Este campo lo responde otra experta. Viste las respuestas de este campo como coordinadora.',
} as const;
