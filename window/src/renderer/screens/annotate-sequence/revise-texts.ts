/**
 * The Spanish texts of the view that changes an earlier answer, in sentence case (CODING_RULES,
 * section 3).
 *
 * The texts come from the Figma frame 182:17340. The texts that the frame lacks, such as the way
 * through her answered sequences and what each field still needs, follow UC-02 V10 (D-943).
 */

import { countLabel } from '../import-card/format.ts';

/** The texts of the view «Tu respuesta actual», and of the button that opens it. */
export const REVISE_TEXTS = {
  open: 'Mis respuestas',
  openLabel: 'Ver mis respuestas de este lote',
  heading: 'Tu respuesta actual',
  blank: 'No hay animal',
  noAnswer: 'No tienes una respuesta actual en esta secuencia.',
  answerAgain: 'Responder de nuevo',
  explanation:
    'Si respondes de nuevo, tu nueva respuesta queda como actual; la anterior se guarda en la historia y deja de contar, y PACHA vuelve a contar con la nueva. Puedes cambiarla mientras tu lote siga abierto.',
  limits:
    'Si ya abriste la respuesta de los expertos, no puedes cambiar tus respuestas en esta secuencia. Un campo que respondiste en otro lote se ve «hecho» y no lo cambias aquí.',
  elsewhere: (count: number) =>
    count === 1
      ? 'Un campo que este lote no pregunta: hecho, no lo cambias aquí.'
      : `${countLabel(count)} campos que este lote no pregunta: hechos, no los cambias aquí.`,
  position: (number: number, total: number) =>
    `Respuesta ${countLabel(number)} de ${countLabel(total)}, de la más reciente a la más antigua`,
  older: 'Anterior',
  newer: 'Posterior',
  back: 'Volver al lote',
  loading: 'Buscando tu respuesta…',
  answering: 'Respondes de nuevo esta secuencia.',
  readOnly: 'Para cambiar las cajas, pulsa «Responder de nuevo».',
  savedReadOnly: 'Ya guardaste tu respuesta. Para cambiar las cajas, ábrela en «Mis respuestas».',
  cancel: 'Cancelar',
  removal:
    'Si quitas un animal, PACHA borra enseguida tu respuesta guardada sobre él, aunque luego canceles.',
  inRepair: 'Esta secuencia está en reparación: por ahora no puedes responder de nuevo.',
  saved: 'Tu nueva respuesta quedó como actual.',
  needsTitle: 'Lo que falta para ser Final',
  final: (field: string) => `${field}: Final`,
  missing: (field: string, count: number) =>
    count === 1
      ? `${field}: falta 1 respuesta que coincida para ser Final`
      : `${field}: faltan ${countLabel(count)} respuestas que coincidan para ser Final`,
  notFinal: (field: string) => `${field}: todavía no es Final`,
  seeNeeds: 'Ver lo que falta',
  carryOn: 'Seguir con el lote',
  notInBatch: 'Esa secuencia no la respondiste con este lote.',
  answerGone: 'Ya no tienes una respuesta actual en esa secuencia.',
  answerGoneWhy:
    'Si quitaste su animal, PACHA borró la respuesta que habías guardado y la secuencia vuelve a quedar por responder.',
  batchCrumb: 'Mis respuestas',
} as const;
