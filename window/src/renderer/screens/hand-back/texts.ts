/**
 * The Spanish texts of the hand-back of a batch (UC-05; CODING_RULES, section 3).
 *
 * The frames «Devolver el lote (UC-05)» [51:2697], «Lote devuelto (UC-05 paso 4)» [545:92357]
 * and «Tu asignación ya está cerrada» [737:100828] give the wording. Where a frame speaks of
 * data that no read of the core gives, such as who replaced her, the sentence leaves it out
 * (D-1117); docs/screens/hand-back-a-batch.md lists each case.
 */
import type { components } from '../../../shared/api/schema.ts';
import type { BatchKindShown } from './hand-back-view.ts';

export type HandBackReason = components['schemas']['HandBackReason'];
export type AssignmentState = components['schemas']['AssignmentState'];

/** The reason that PACHA alone gives, at a specialist's time limit (D-511). */
export const TIME_RAN_OUT: HandBackReason = 'her time ran out';

/** Each reason as the person reads it (UC-05 step 2). */
export const REASON_TEXTS: Readonly<Record<HandBackReason, string>> = {
  'no time': 'No tengo tiempo',
  'too hard': 'Es muy difícil para mí',
  'a problem with the media': 'Un problema con las fotos o videos',
  'PACHA too slow on her computer': 'PACHA va lento en mi computadora',
  'leaving the project': 'Dejo el proyecto',
  'another reason': 'Otro motivo',
  'her time ran out': 'Se acabó el plazo',
};

/** Each state of a closed assignment as the person reads it. */
export const STATE_TEXTS: Readonly<Record<AssignmentState, string>> = {
  Issued: 'Emitida',
  'Being worked': 'En curso',
  Complete: 'Completada',
  'Handed back': 'Devuelta',
  Reassigned: 'Reasignada',
  Cancelled: 'Cancelada',
};

/** The words of the box «Se pierde» for one kind of batch (UC-05 step 1). */
export interface LossTexts {
  /** Names what she has open; the place in the batch is undefined while nothing gives it. */
  readonly open: (number: number | undefined) => string;
  /** Counts what she set aside. */
  readonly aside: (count: number) => string;
  /** Says what becomes of her work on the lost ones, of which there are `count`. */
  readonly detail: (count: number) => string;
  /** The link back to them, before she hands back (V3). */
  readonly finishFirst: (count: number) => string;
}

/** A sequence is feminine in Spanish and a field masculine, so each kind has its own words. */
export const LOSS_TEXTS: Readonly<Record<BatchKindShown, LossTexts>> = {
  annotation: {
    open: (number) =>
      number === undefined
        ? 'La secuencia que tienes abierta'
        : `La secuencia ${String(number)}, que tienes abierta`,
    aside: (count) =>
      `${String(count)} ${count === 1 ? 'secuencia' : 'secuencias'} que dejaste para luego`,
    detail: (count) =>
      `Lo que hiciste en ${count === 1 ? 'ella' : 'ellas'} no se guardó como respuesta.`,
    finishFirst: (count) => (count === 1 ? 'Terminarla primero' : 'Terminarlas primero'),
  },
  review: {
    open: () => 'El campo que tienes abierto',
    aside: (count) => `${String(count)} ${count === 1 ? 'campo' : 'campos'} que dejaste para luego`,
    detail: (count) =>
      `Lo que hiciste en ${count === 1 ? 'él' : 'ellos'} no se guardó como respuesta.`,
    finishFirst: (count) => (count === 1 ? 'Terminarlo primero' : 'Terminarlos primero'),
  },
};

/**
 * The pieces of the notice of a closed assignment (UC-05 E2). Frame 737:100828 writes the batch
 * code and the state in bold, so the sentence comes in pieces around them.
 */
export const CLOSING_TEXTS = {
  lead: 'Tu asignación ',
  of: 'de ',
  unnamed: 'del lote',
  closedAs: ' se cerró como ',
  when: (day: string, clock: string): string => ` el ${day} a las ${clock}`,
  timeRanOut: ' porque pasó tu plazo',
  handBackReason: (reason: string): string => ` con el motivo «${reason}»`,
  otherReason: (words: string): string => `. Motivo: «${words}»`,
  end: '. Nada cambia.',
} as const;

export const TEXTS = {
  lossList: (parts: readonly string[]): string => `${parts.join(', y ')}.`,
  title: (code: string | undefined): string =>
    code === undefined ? 'Devolver el lote' : `Devolver ${code}`,
  reading: 'Buscando lo que se queda y lo que se pierde…',
  readFailed: 'PACHA no pudo leer lo que pasa al devolver. No se devolvió nada.',
  retry: 'Reintentar',
  annotationOffer:
    'El lote vuelve a la oferta mientras a alguna secuencia le falten personas para el ' +
    'acuerdo, salvo si el motivo es un problema con las fotos o videos: entonces queda fuera ' +
    'hasta que la coordinación lo libere. Sus fotos y videos salen de tu computadora.',
  reviewOffer:
    'El lote vuelve a la oferta de las expertas mientras a algún campo le falten personas ' +
    'para el acuerdo. PACHA avisa a la coordinación, que puede nombrar a otra persona. Sus ' +
    'fotos y videos salen de tu computadora.',
  kept: 'Se queda',
  keptCount: (count: number): string =>
    count === 1 ? '1 respuesta' : `${String(count)} respuestas`,
  keptAnnotation: 'Cuentan para el acuerdo, y su historial se guarda.',
  keptReview: 'Cuentan con el peso de una experta, y su historial se guarda.',
  lost: 'Se pierde',
  nothingLost: 'Nada: no tienes trabajo abierto ni dejado para luego.',
  outboxWarning:
    'Si otra computadora tuya tiene respuestas por enviar, llegarán después de la devolución: ' +
    'no cuentan y quedan en el historial, donde la coordinación puede contarlas.',
  outboxWaiting: 'PACHA todavía no confirma la llegada de algunas de tus respuestas.',
  question: '¿Por qué lo devuelves?',
  note: 'Nota (opcional; obligatoria con «Otro motivo»)',
  needsReason: 'Devolver siempre lleva su motivo, y «Otro motivo» su nota.',
  handBack: 'Devolver el lote',
  keep: 'Seguir con el lote',
  sending: 'Devolviendo el lote…',
  notSent: 'No se devolvió el lote: PACHA no responde. Intenta otra vez.',
  cloudRefuses:
    'No se devolvió el lote: la nube no acepta cambios desde esta computadora. ' +
    'Intenta otra vez cuando los acepte.',
  fault: 'No se devolvió el lote: algo falló en PACHA. Intenta otra vez.',
  noTrustedTime:
    'No se devolvió el lote: PACHA no pudo comprobar la hora de confianza. Intenta otra vez.',
  keyUnavailable:
    'No se devolvió el lote: el almacén seguro del sistema no dio la clave de esta computadora.',
  offlineTitle: 'Se corta la conexión al devolver',
  offlineText: 'Devolver necesita la nube: el lote sigue siendo tuyo.',
  waitingTitle: 'Tu devolución quedó guardada',
  waitingText:
    'PACHA todavía no confirma que llegó a la nube. Si falta, sale en el siguiente ' +
    'intercambio y, al llegar, cierra tu asignación. Hasta entonces el lote sigue siendo tuyo.',
  completeTitle: 'La asignación ya está Completada',
  completeText: 'No hay nada que devolver; volver a anotar es cosa de la coordinación.',
  understood: 'Entendido',
  closedTitle: 'Tu asignación ya está cerrada',
  closedText: 'Si quieres otro lote, puedes tomar uno.',
  closedUnknown: 'Tu asignación ya está cerrada. Nada cambia.',
  seeBatches: 'Ver los lotes que puedes tomar',
  doneTitle: (code: string | undefined): string =>
    code === undefined ? 'Devolviste el lote' : `Devolviste ${code}`,
  keptFigure: 'respuestas: se quedan y cuentan',
  closedFigure: 'tu asignación, con tu motivo',
  annotationOn:
    'El lote vuelve a la oferta mientras a alguna secuencia le falten personas para el ' +
    'acuerdo; si vuelves a tomarlo, solo verás las secuencias que no respondiste.',
  annotationOff: 'El lote no vuelve a la oferta por ahora.',
  reviewOn:
    'El lote está en la oferta de las expertas mientras a algún campo le falten personas para ' +
    'el acuerdo, y PACHA avisó a la coordinación.',
  reviewOff: 'El lote no vuelve a la oferta por ahora. PACHA avisó a la coordinación.',
  mediaGone: (size: string | undefined): string =>
    size === undefined
      ? 'Sus fotos y videos salieron de tu computadora; la nube los guarda.'
      : `Sus fotos y videos salieron de tu computadora y liberaron ${size}; la nube los guarda.`,
  mediaProblem:
    'Con «Un problema con las fotos o videos»: avisamos a la coordinación, y el lote queda ' +
    'fuera de la oferta hasta que lo libere.',
  tooHard: 'Si es la segunda vez que vuelve por muy difícil, avisamos a la coordinación.',
  chooseAnother: 'Elegir otro lote',
} as const;
