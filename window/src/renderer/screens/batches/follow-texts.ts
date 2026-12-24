/** The Spanish texts of the list of batches and of the acts on them (UC-06 V2 to V11). */

import type { components } from '../../../shared/api/schema.ts';
import { daysOf, exceedsDays } from './follow-view.ts';
import { listWords, MOVE } from './texts.ts';

type Schemas = components['schemas'];

const plural = (count: number, one: string, many: string): string =>
  `${String(count)} ${count === 1 ? one : many}`;

const freed = (count: number): string =>
  count === 1 ? 'Su secuencia queda libre' : `Sus ${String(count)} secuencias quedan libres`;

// Parts the pieces of a line. The space before the dot does not break, so that a line that wraps
// never begins with the dot.
export const SEPARATOR = '\u00a0· ';

/** The texts of the list, of the menus and of the reminders. */
export const FOLLOW = {
  months: ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'],
  subtitle: (survey: string | undefined, count: number): string =>
    `${survey === undefined ? '' : `${survey} · `}${plural(count, 'lote', 'lotes')}: avance, lo que falta y quién lo tiene.`,
  search: 'Buscar lote o cámara',
  survey: 'Campaña',
  difficulty: 'Dificultad',
  holder: 'Quién lo tiene',
  attention: 'Necesitan atención',
  tableTitle: 'Todos los lotes',
  columns: {
    code: 'Código',
    cameras: 'Cámaras y periodo',
    sequences: 'Sec.',
    night: 'Noche',
    progress: 'Avance por campo',
    complete: 'Completas',
    missing: 'Faltan',
    holder: 'Quién lo tiene',
    menu: 'Acciones',
  },
  several: 'Varias',
  review: 'Revisión',
  complete: 'Completo',
  boxes: 'Con cajas',
  noBoxes: 'Sin cajas',
  // The two words of a rank stay on one line.
  rank: (rank: number): string => `rango\u00a0${String(rank)}`,
  doubtsIn: (doubts: number, sequences: number): string =>
    `${plural(doubts, 'duda', 'dudas')} en ${plural(sequences, 'secuencia', 'secuencias')}`,
  doubts: (count: number): string => plural(count, 'duda', 'dudas'),
  waitsForOthers: (count: number): string =>
    `${plural(count, 'campo espera', 'campos esperan')} a otra persona`,
  night: (share: string): string => `${share} noche`,
  progress: (field: string, done: number, asked: number): string =>
    `${field}: ${String(done)} de ${String(asked)} secuencias con respuesta Final`,
  completeOf: (done: number, total: number): string => `${String(done)} de ${String(total)}`,
  completeCard: (complete: string): string => `${complete} completas`,
  answers: (count: number): string => plural(count, 'respuesta', 'respuestas'),
  minutes: (minutes: number): string => `unos ${String(minutes)} min`,
  nothingMissing: 'Nada',
  nobody: 'Nadie lo tiene',
  answeredOf: (person: string, answered: number, total: number): string =>
    `${person} · ${String(answered)} de ${String(total)}`,
  assignment: (state: string): string => `Asignación ${state}`,
  ofPerson: (person: string, state: string): string => `${person} ${state}`,
  noAnswers: 'Sin respuestas todavía',
  silent: (count: number): string =>
    plural(count, 'asignación sin responder', 'asignaciones sin responder'),
  missing: (what: string): string => `Faltan: ${what}`,
  sequencesShort: (count: number): string => `${String(count)} sec.`,
  unreadRows: (count: number): string =>
    count === 1
      ? 'PACHA no pudo leer 1 lote, que falta en la lista.'
      : `PACHA no pudo leer ${String(count)} lotes, que faltan en la lista.`,
  someone: 'alguien',
  showing: (from: number, to: number, total: number): string =>
    `${String(from)}–${String(to)} de ${plural(total, 'lote', 'lotes')}`,
  noMatch: 'Ningún lote cumple los filtros.',
  menu: (code: string): string => `Acciones de ${code}`,
  see: 'Ver el avance',
  seeHint: 'Por campo: lo que falta y quién lo tiene',
  acts: {
    change: 'Cambiar',
    delete: 'Borrar',
    cancel: 'Cancelar…',
    discard: 'Descartar las respuestas…',
  },
  blockedByHolder: (names: string): string => `Lo tiene ${names}: para rehacerlo, cancélalo`,
  blockedByAnswers: 'Tiene respuestas: para quitarlo, cancélalo',
  // The age shows once the wait passes 3 days, the limit that raises the reminder (UC-06 V5.1).
  reviewReminder: (waiting: number, longestWait: string): string => {
    const days = daysOf(longestWait);
    const age = !exceedsDays(longestWait, 3)
      ? ''
      : `, el más antiguo desde hace ${days > 3 ? '' : 'más de '}${String(days)} días`;
    return `PACHA te recuerda: ${plural(waiting, 'campo dudoso espera', 'campos dudosos esperan')} fuera de un lote de revisión${age}.`;
  },
  makeReview: 'Hacer lotes de revisión',
  reopenedReminder: (waiting: number, surveys: string, cause: Schemas['ReopenCause']): string =>
    `PACHA te recuerda: ${plural(waiting, 'campo dejó de ser Final y espera', 'campos dejaron de ser Final y esperan')} fuera de un lote en ${surveys}. Se reabrieron porque ${REOPENED_BECAUSE[cause]}.`,
  cutReopened: 'Partir estos campos',
  reminderFailed: 'PACHA no pudo leer los recordatorios.',
};

/** The words of the state of an assignment that is still at work. */
export const ASSIGNMENT_STATES: Readonly<Record<string, string>> = {
  Issued: 'emitida',
  'Being worked': 'en curso',
};

/** Why fields stopped being Final (UC-06 V11). */
export const REOPENED_BECAUSE: Readonly<Record<Schemas['ReopenCause'], string>> = {
  AnswersDiscarded: 'se descartaron respuestas',
  RuleChanged: 'cambió la regla de consenso',
  Calibration: 'se aceptó una calibración',
};

/** The texts of the dialogs that delete, cancel, free and discard (frames 61:6046 to 578:93289). */
export const ACTS = {
  back: 'Volver',
  reason: 'Motivo',
  deleteTitle: (code: string): string => `Borrar ${code}`,
  deleteText: (sequences: number): string =>
    `Nadie lo tiene y no tiene respuestas que se vean. ${freed(sequences)} para otra partición.`,
  deleteNote: 'No se puede deshacer, pero no se pierde ninguna respuesta.',
  delete: 'Borrar el lote',
  cancelTitle: (code: string): string => `Cancelar ${code}`,
  told: (names: string): string => `${names} lo sabrá al momento, con tu motivo.`,
  toldMany: (names: string): string => `${names} lo sabrán al momento, con tu motivo.`,
  untold: 'Nadie lo tiene ahora.',
  whatToFree: '¿Qué liberas?',
  wholeName: 'Todo el lote:',
  whole: (sequences: number): string =>
    `se cancela, sale de la oferta y queda en el historial. ${freed(sequences)}.`,
  someName: 'Solo las que nadie ha respondido:',
  some: 'quedan libres y el lote sigue con las otras.',
  freeNote: 'Las respuestas dadas no cambian.',
  lateTitle: 'Alguien respondió en este lote hace poco.',
  lateText:
    ' Lo que llegue tarde de las secuencias que liberas no contará. Puedes liberarlas igual.',
  whatAnswers: '¿Qué haces con las respuestas dadas en él?',
  keepName: 'Conservarlas:',
  keep: 'PACHA las sigue usando.',
  discardName: 'Descartarlas:',
  discardMeaning:
    'PACHA deja de usarlas. Quedan en el historial, y una coordinadora puede volver a contarlas.',
  cancel: 'Cancelar el lote',
  free: 'Liberar',
  discardTitle: (code: string): string => `Descartar las respuestas de ${code}`,
  discardText: (sequences: number): string =>
    `El lote está completo, con ${plural(sequences, 'secuencia', 'secuencias')}.`,
  discardEffects: [
    'Sus respuestas dejan de contar y quedan en el historial.',
    'Quienes respondieron lo sabrán al momento, con tu motivo.',
    'Los campos que eran Final vuelven a abrirse, y las secuencias que dejan de estar completas quedan libres para otra partición.',
    'El lote sigue completo, marcado «respuestas descartadas».',
    'Una coordinadora puede volver a contarlas más tarde.',
  ],
  discardReasonHelp: 'Quienes respondieron lo leen en su aviso.',
  discard: 'Descartar las respuestas',
  failed: 'PACHA no pudo hacerlo: puede que alguien ya haya tomado el lote o respondido en él.',
};

/** Why an act was refused, where the words of the partition would speak of the wrong thing. */
export const ACT_FAILURES = {
  role: 'Solo la coordinación cambia, borra o cancela lotes.',
  unknown: 'El lote ya no existe. Cierra y vuelve a abrir la lista.',
  notBuilt: 'PACHA todavía no puede hacer este cambio.',
};

/** The texts of the dialogs that change a batch (frames 578:92755 and 603:93057). */
export const CHANGE = {
  title: (code: string): string => `Cambiar ${code}`,
  takeOutTitle: (code: string): string => `Sacar secuencias de ${code}`,
  subtitle: (card: string, sequences: number): string =>
    `${card} · ${plural(sequences, 'secuencia', 'secuencias')}. Nadie lo tiene y no tiene respuestas.`,
  takeOutSubtitle: (where: string, sequences: number): string =>
    `${where} · ${plural(sequences, 'secuencia', 'secuencias')}. Las que saques quedan libres, en ningún lote.`,
  held: (sequences: number): string =>
    `Mientras lo cambias, ${sequences === 1 ? 'su secuencia queda reservada' : `sus ${String(sequences)} secuencias quedan reservadas`} para ti y nadie ve este lote en la oferta.`,
  what: '¿Qué cambias?',
  split: 'Dividirlo en dos',
  splitNote: (first: number, second: number): string =>
    `Quedan dos lotes de ${first === second ? String(first) : `${String(first)} y ${String(second)}`} secuencias.`,
  merge: 'Unirlo con otro lote',
  move: 'Mover secuencias a otro lote',
  takeOut: 'Sacar secuencias',
  takeOutNote: 'Marcas en una lista las que salen; quedan libres, en ningún lote.',
  annotationOnly: 'Solo en un lote de anotación.',
  partnerNeeded:
    'Solo con otro lote que nadie tenga, sin respuestas, que pida los mismos campos y sea igual de ciego: ahora no hay ninguno.',
  partner: 'El otro lote',
  after: 'Así quedan',
  newBatch: (index: number, card: string): string => `Lote nuevo ${String(index + 1)} · ${card}`,
  count: (sequences: number): string => plural(sequences, 'secuencia', 'secuencias'),
  splitEnds: (code: string): string =>
    `${code} termina, como borrado, y los dos lotes nuevos llevan códigos nuevos. El historial guarda todo.`,
  mergeEnds: (codes: string): string =>
    `${codes} terminan, como borrados, y el lote nuevo lleva un código nuevo. El historial guarda todo.`,
  apply: 'Aplicar el cambio',
  pick: 'Elegir las secuencias',
  close: 'Cerrar',
  leave: 'Dejarlo como está',
  confirmTakeOut: (marked: number): string => `Sacar ${plural(marked, 'secuencia', 'secuencias')}`,
  all: 'Todas',
  day: 'De día',
  night: 'De noche',
  tabs: 'Luz de las secuencias',
  markAll: (count: number): string => (count === 1 ? 'Marcar 1' : `Marcar las ${String(count)}`),
  marked: (count: number): string => plural(count, 'marcada', 'marcadas'),
  noProposal: 'sin propuesta',
  confidence: (value: number): string => value.toFixed(2).replace('.', ','),
  shiftHint: 'Con la tecla de mayúsculas',
  shiftHintRest:
    'y un clic marcas un tramo. Un lote no se queda vacío: si las sacas todas, mejor bórralo.',
  reasonNeeded: 'Escribe el motivo.',
  loading: 'Leyendo el lote…',
  unread: 'PACHA no pudo leer las secuencias del lote.',
  locked: 'Otra coordinadora tiene estas secuencias reservadas.',
  lockedBy: (holder: string, shared: string, asked: string, since: string): string =>
    `${holder} tiene reservado lo que compartes: ${shared}. Pidió ${asked} desde las ${since}.`,
  someBatches: (codes: readonly string[]): string =>
    `${codes.length === 1 ? 'el lote' : 'los lotes'} ${listWords(codes)}`,
  crossTitle: MOVE.crossTitle,
  crossText: MOVE.crossText,
  lockFailed: 'PACHA no pudo reservar las secuencias.',
  lapsed: 'Tu reserva venció y PACHA no cambió nada. Cierra y vuelve a abrir el cambio.',
};

/** The words of each act that arrived before hers (UC-06 V2.2, V6.2, V8.2, V9.4). */
export const EARLIER_ACTS: Readonly<Record<string, string>> = {
  cancel: 'una cancelación',
  'cancel and discard': 'una cancelación con descarte',
  delete: 'un borrado',
  free: 'una liberación',
  'free and cancel': 'una liberación',
  change: 'un cambio',
};

/** What the screen says once an act arrived (UC-06 V2, V6, V8, V9, V10). */
export const DONE = {
  refused: (code: string, earlier: string | undefined): string =>
    `PACHA no hizo el cambio en ${code}: antes llegó ${earlier ?? 'una respuesta o una asignación'}.`,
  over: (code: string): string => `PACHA no hizo el cambio en ${code}: el lote ya no está abierto.`,
  deleted: (code: string, sequences: number): string => `${code} borrado. ${freed(sequences)}.`,
  // A cancellation ends no membership, so the core counts no freed sequence for it: the sequences
  // that the batch still held are the free ones (UC-06 V6.2).
  cancelled: (code: string, sequences: number, result: Schemas['BatchChangeResult']): string =>
    `${code} cancelado. ${freed(sequences)}.${DONE.discardedPart(result)}`,
  freed: (code: string, sequences: number, result: Schemas['BatchChangeResult']): string =>
    result.batches[0]?.state === 'Cancelled'
      ? `Nadie había respondido ninguna secuencia: ${code} queda cancelado.`
      : `${plural(sequences, 'secuencia queda libre', 'secuencias quedan libres')}. ${code} sigue abierto con las respondidas.`,
  discarded: (code: string, result: Schemas['BatchChangeResult']): string =>
    `Respuestas de ${code} descartadas.${DONE.discardedPart(result)}`,
  changed: (codes: string): string => `Cambio hecho: ${codes}.`,
  discardedPart: (result: Schemas['BatchChangeResult']): string =>
    result.answers_discarded === 0
      ? ''
      : ` ${plural(result.answers_discarded, 'respuesta descartada', 'respuestas descartadas')}; ${plural(result.fields_reopened, 'campo vuelve', 'campos vuelven')} a abrirse.`,
  unread: (code: string): string =>
    `PACHA envió el cambio de ${code} pero no pudo leer su resultado. Lo vuelve a intentar sola.`,
  waiting: (code: string): string =>
    `PACHA envió el cambio de ${code}. Contará cuando tenga su sello de tiempo; esta página lo revisa sola.`,
  close: 'Cerrar el aviso',
};
