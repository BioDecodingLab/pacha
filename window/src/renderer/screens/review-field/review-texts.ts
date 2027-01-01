/**
 * The Spanish texts of the review screen, in sentence case (CODING_RULES, section 3).
 *
 * The texts come from the Figma frames 50:1784 and 235:16388 (the field blind and after her
 * answer), 926:137802 (the second look) and 927:139341 (the assignment Complete). A text that the
 * frames lack, such as a refused answer or a core that does not answer, follows UC-16 and its
 * exceptions and is listed in the docs page as a refinement (D-1117).
 */

import { countLabel } from '../import-card/format.ts';

// « en «Cuántos»» after a rule's name, or nothing when the part has no name.
function inField(field: string | undefined): string {
  return field === undefined ? '' : ` en «${field}»`;
}

/** The texts of the screen, the cards and the top bar. */
export const REVIEW_TEXTS = {
  screenLabel: 'Revisar un campo con duda',
  /** The crumb that names the batch, as the annotation screen writes it. */
  batch: (code: string) => `Lote ${code}`,
  /** The crumb of the field's place: «Revisión · 12 de 62 dudas». */
  position: (position: number, total: number) =>
    `Revisión · ${countLabel(position)} de ${countLabel(total)} ${total === 1 ? 'duda' : 'dudas'}`,
  /** The line after the paws: «50 dudas por responder». */
  left: (count: number) => `${countLabel(count)} ${count === 1 ? 'duda' : 'dudas'} por responder`,
  progressLabel: (position: number, total: number) =>
    `Avance de la revisión: duda ${countLabel(position)} de ${countLabel(total)}`,
  loading: 'Buscando tu próxima duda…',
  loadingField: 'Leyendo el campo…',
  retry: 'Volver a intentarlo',
  nothingLeft: 'No tienes dudas por responder.',
  /** The pager at the end of the line above the stage. */
  pagerLabel: 'Dudas del lote',
  pagerPosition: (position: number, total: number) =>
    `Duda ${countLabel(position)} de ${countLabel(total)}`,
  previousField: 'Duda anterior',
  nextField: 'Duda siguiente',
  /** The panel's tabs. */
  panelLabel: 'Panel de revisión',
  tabLabel: 'Etiquetar',
  tabConversation: 'Conversación',
} as const;

/** The texts of the cards of the panel. */
export const CARD_TEXTS = {
  whyTitle: 'Por qué llegó aquí',
  hiddenUntilAnswer:
    'Su duda, las propuestas del modelo, las respuestas anteriores y la conversación se muestran cuando respondas.',
  /** The line of a flag that someone set: «Marcado con una duda por Marta Quispe en Especie.» */
  flaggedBy: (who: string, field: string) => `Marcado con una duda por ${who} en ${field}.`,
  flagged: (field: string) => `Marcado con una duda en ${field}.`,
  answersDisagree: (field: string) => `Las respuestas de ${field} no coinciden.`,
  disputedBlank: 'Alguien discute que la secuencia esté vacía.',
  blankForAudit: 'Una secuencia vacía que PACHA eligió para la auditoría.',
  auditDisagreement: (field: string) => `La auditoría no coincide con ${field}.`,
  individualToConfirm: (field: string) => `Hay un individuo por confirmar en ${field}.`,
  sensitiveSpecies: 'Especie sensible: la especie espera a una experta o un experto.',
  randomCheck: 'Comprobación al azar: el campo ya es Final y PACHA lo elige para comprobarlo.',
  doubtedInAnalysis: (field: string) => `Otra experta dudó de ${field} en un análisis.`,
  /** The card of the field: «Campo con duda: especie». */
  fieldTitle: (field: string) => `Campo con duda: ${field}`,
  markedBy: (who: string) => `Marcado por ${who}`,
  /** A field that the rule already holds Final, such as a random check or a sensitive species. */
  alreadyFinal: 'El campo ya es Final. Tu respuesta lo comprueba.',
  valueUnnamed: 'El valor no se nombra.',
  /** The doubt's own words, once she answered, as the frame quotes them. */
  doubtQuote: (text: string) => `«${text}»`,
  doubtBy: (who: string, field: string, text: string | null) =>
    text === null ? `Duda de ${who} en ${field}.` : `Duda de ${who} en ${field}: «${text}»`,
  /** The card of her own answer. */
  yourAnswerTitle: 'Tu respuesta como experta',
  searchLabel: 'Buscar el valor por nombre',
  rankHint: 'Puedes responder a nivel de género si no estás segura',
  results: 'Resultados',
  noResults: 'Ningún valor coincide con tu búsqueda.',
  valuesLabel: 'Valores',
  numberLabel: (field: string, unit: string | null) =>
    unit === null ? field : `${field} (${unit})`,
  numberRange: (lowest: string, highest: string) => `Entre ${lowest} y ${highest}`,
  individualField:
    'Este campo se responde al identificar un individuo, que esta pantalla todavía no ofrece.',
  unknown: 'Tampoco sé',
  comment: 'Añadir un comentario',
  locked: 'Respuesta bloqueada',
  revealedNote: 'Ahora ves las respuestas anteriores, sus comentarios y la conversación.',
  saved: (answer: string) => `Tu respuesta quedó guardada: ${answer}`,
  /** «Respuestas anteriores»: the people and the models before her. */
  earlierTitle: 'Respuestas anteriores',
  earlierNone: 'Nadie más respondió este campo ni lo propuso un modelo.',
  earlierRows: 'Respuestas y propuestas',
  rowDoubt: 'duda',
  rowVote: 'voto',
  rowNoVote: 'sin voto',
  rowProposal: 'propuesta',
  rowUntested: 'sin probar',
  doubtIn: (field: string) => `Duda en ${field}`,
  unknownAnswer: 'No sabe',
  /** Her own unknown, in the first person, as frame 237:39499 words it. */
  ownUnknown: 'No sé',
  /** The two options of a standing that are no value of the field's list. */
  optionUnknown: 'desconocido',
  optionNotVisible: 'no se ve',
  notVisibleAnswer: 'No se ve',
  model: 'Modelo',
  proposalDetail: (value: string, percent: string, threshold: string | null) =>
    threshold === null
      ? `${value} ${percent}`
      : `${value} ${percent} · umbral del detector ${threshold}`,
  /** The outcome card: what her answer did to the field. */
  outcomeTitle: 'Qué hizo tu respuesta',
  stateOpen: 'La regla de consenso aún no decide.',
  stateFinal: 'La regla de consenso decidió: el campo quedó Final.',
  becameFinalBefore: 'El campo ya era Final cuando respondiste.',
  inQueue: 'El campo sigue en la cola de revisión.',
  waitsForAnother: 'Necesita a otra experta o un especialista.',
  method:
    'La regla de consenso suma los puntos de cada respuesta. El campo queda Final cuando el valor que va adelante supera al siguiente por la ventaja que la regla pide.',
  standingLead: (value: string, points: string) => `Va adelante ${value} con ${points} puntos.`,
  standingNext: (value: string, points: string) => `El siguiente, ${value}, suma ${points}.`,
  standingGap: (gap: string, asked: string) =>
    `La ventaja es de ${gap} puntos y la regla pide ${asked}.`,
  standingAlone: (asked: string) =>
    `Ningún otro valor suma puntos. La regla pide una ventaja de ${asked}.`,
  standingNone: 'Todavía ningún valor suma puntos.',
  unreadAnswers: 'PACHA guardó tu respuesta, pero no pudo leer las respuestas anteriores.',
  /** The conversation tab. */
  conversationTitle: 'Conversación',
  conversationNone: 'Nadie escribió en este campo.',
  conversationOpen: 'Abrir la conversación',
  messageErased: 'mensaje eliminado',
  messageWaiting: 'Esperando conexión para enviarse',
  messageToYou: 'Para ti',
} as const;

/** The texts of the footer's line of fields and of the failures. */
export const FAILURE_TEXTS = {
  role: 'Tu rol no permite revisar este campo.',
  unknown: 'Ese campo ya no es tuyo o ya no existe en PACHA.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición.',
  fault: 'PACHA encontró un error al leer el campo.',
  /** A refusal of the next doubtful field: her assignment closed meanwhile (UC-16 E8). */
  closed: 'Tu asignación de revisión ya no está abierta.',
  fieldReadFailed: 'PACHA no pudo leer los valores de este campo.',
} as const;

/** The texts of a refused or failed answer (UC-16 E7 and E8, V12). */
export const ANSWER_FAILURE_TEXTS = {
  failed: 'No se guardó tu respuesta.',
  fault: 'PACHA encontró un error al guardar.',
  reasons: {
    AnswererLostRole: 'Ya no tienes el rol que pide este campo. PACHA no guardó nada.',
    AssignmentNoLongerOpen: 'Tu asignación de revisión ya no está abierta.',
    AnswerLocked: 'Tu respuesta en este campo ya está bloqueada.',
  },
  needsConnection: 'Guardar necesita conexión. Tu respuesta sigue sin guardar.',
  missing: (field: string) =>
    `Falta responder ${field}. Elige un valor o «Tampoco sé»: todavía no se guardó nada.`,
  asideFailed: 'No se dejó la duda para después.',
  checkFailed: 'No se pudo revisar tu respuesta, y todavía no se guardó nada.',
  /**
   * The sentence of each rule at the level Error, which names the rule and the part that breaks it
   * (UC-16 E5.1). `field` is the part's name, or undefined when the screen cannot name it.
   */
  rules: {
    countOfZero: (field: string | undefined) =>
      `Tu respuesta rompe la regla «un animal con cuenta cero»${inField(field)}: la cuenta no puede ser cero.`,
    /** A rule that the screen has no words for: it still names the part. */
    other: (field: string | undefined) => `Tu respuesta rompe una regla de PACHA${inField(field)}.`,
  },
  /** The end of the band that blocks the save. */
  nothingSaved: 'Todavía no se guardó nada.',
  /** The second look of a count above the tracks, without the species that frame 926:137802 names. */
  raisedSentence: (count: string, tracks: string) =>
    `Subiste la cuenta a ${count}, y la secuencia tiene ${tracks}.`,
} as const;

/** The texts of the end of a review batch (UC-16 V6). */
export const END_REVIEW_TEXTS = {
  question: '¿Quieres terminar el lote de revisión?',
  hint: 'Revisa los conteos. Hasta que lo termines puedes volver a tus respuestas.',
  countsLabel: 'Tus conteos',
  answered: (count: number) => (count === 1 ? 'respondido' : 'respondidos'),
  escalated: (count: number) => (count === 1 ? 'escalado' : 'escalados'),
  /** The sentence of frame 237:41351: «Respondiste o escalaste los 62 campos del lote …». */
  summary: (fields: number, code: string | null) => {
    const batch = code === null ? 'de tu lote de revisión' : `del lote ${code}`;
    if (fields === 0) {
      return `No respondiste ni escalaste ningún campo ${batch}.`;
    }
    if (fields === 1) {
      return `Respondiste o escalaste el único campo ${batch}.`;
    }
    return `Respondiste o escalaste los ${countLabel(fields)} campos ${batch}.`;
  },
  consequence:
    'Después de terminar, las fotos y videos del lote salen de tu computadora; la nube los guarda. Enter no termina el lote.',
  end: 'Terminar el lote',
  review: 'Revisar mis respuestas',
  retry: 'Volver a intentarlo',
  readFailed: 'PACHA no pudo contar tus respuestas.',
  completedTitle: 'Tu asignación de revisión quedó Completada',
  endedTitle: 'Terminaste tu lote de revisión',
  finished: (code: string | null) =>
    code === null ? 'Terminaste el lote de revisión.' : `Terminaste el lote de revisión ${code}.`,
  freed: 'PACHA liberó el espacio de tu computadora; la nube guarda las fotos y videos.',
  home: 'Volver al inicio',
  /** Closes the card of the ended batch, which has no frame for a screen without a home. */
  close: 'Cerrar',
  needsConnection:
    'Terminar el lote necesita conexión. PACHA no terminó nada y tu asignación sigue abierta.',
  cloudRefuses:
    'La nube no recibe ahora lo que escribe esta computadora. PACHA no terminó nada y tu asignación sigue abierta.',
  notEnded: 'No se terminó el lote.',
  fault: 'PACHA encontró un error al terminar el lote.',
  closedAssignment: 'Tu asignación de revisión ya no está abierta, y no queda nada por terminar.',
} as const;

/** The keys of the screen's shortcuts dialog and the footer's act. */
export const REVIEW_KEYS = { done: 'A' } as const;

/** The texts of the row «Revisar» in the sidebar and of the screen that asks who she is. */
export const ROUTE_TEXTS = {
  label: 'Revisar',
  noPersonTitle: 'Falta saber quién eres',
  noPersonText: 'PACHA necesita saber qué persona revisa antes de ofrecerle sus dudas.',
} as const;
