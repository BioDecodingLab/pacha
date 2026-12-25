/** The Spanish texts of «Seguimiento del trabajo» (frames 52:3857 and 934:152601, UC-42). */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** The heading, the filters and the table of the report. */
export const REPORT = {
  title: 'Seguimiento del trabajo',
  description: 'Por lote o por persona, con su estado, su avance y su última respuesta.',
  batches: 'Lotes',
  rows: (count: number): string => (count === 1 ? '1 fila' : `${String(count)} filas`),
  hint: 'Una asignación es un lote dado a una persona para trabajarlo.',
  search: 'Persona o lote',
  readBy: 'Leer el informe',
  byBatch: 'Por lote',
  byPerson: 'Por persona',
  batch: 'Lote',
  anyBatch: 'Todos los lotes',
  person: 'Persona',
  anyPerson: 'Todas las personas',
  state: 'Estado',
  anyState: 'Todos los estados',
  period: 'Periodo',
  anyPeriod: 'Cualquier periodo',
  silentOnly: (count: number): string => `Sin respuesta · ${String(count)}`,
  columns: {
    batch: 'Lote',
    person: 'Persona',
    kind: 'Tipo',
    state: 'Estado',
    progress: 'Avance',
    issued: 'Quién la emitió y cuándo',
    last: 'Última respuesta',
    actions: 'Acciones',
  },
  empty: 'Ninguna fila coincide con lo que pediste.',
  showing: (first: number, last: number, total: number): string =>
    `${String(first)}–${String(last)} de ${String(total)}`,
  loading: 'Leyendo las asignaciones…',
  signIn: 'Entra con tu cuenta para ver el trabajo de las personas.',
  retry: 'Reintentar',
  close: 'Cerrar',
  batchGone: 'Ese lote ya no está disponible.',
};

/** The words of one row. */
export const ROW = {
  annotationBatch: 'lote de anotación',
  review: (doubts: number): string =>
    `Revisión · ${String(doubts)} ${doubts === 1 ? 'duda' : 'dudas'}`,
  escalation: (fields: number): string =>
    `escalación de ${String(fields)} ${fields === 1 ? 'campo' : 'campos'}`,
  escalated: 'Campos escalados',
  fromOffer: 'De la oferta',
  silent: 'sin respuesta',
  since: (day: string): string => `desde el ${day}`,
  today: 'hoy',
  none: '—',
  timeLeft: (days: number): string =>
    days === 1 ? 'le queda 1 día' : `le quedan ${String(days)} días`,
  timeOver: 'se acabó su plazo',
  timeLimit: 'de su tiempo límite',
  acts: (person: string, code: string): string => `Acciones de ${person} en ${code}`,
};

/** The kind of each assignment, by the verb of the work. */
export const KIND_TEXTS: Readonly<Record<Schemas['AssignmentKind'], string>> = {
  annotation: 'Anotar',
  review: 'Revisar',
  escalation: 'Escalación',
};

/** The unit that the progress of each kind counts. */
export const PROGRESS_UNITS: Readonly<Record<Schemas['AssignmentKind'], [string, string]>> = {
  annotation: ['secuencia', 'secuencias'],
  review: ['duda', 'dudas'],
  escalation: ['campo', 'campos'],
};

/** Each reason of a hand-back as the coordinator reads it (UC-05). */
export const HAND_BACK_REASONS: Readonly<Record<Schemas['HandBackReason'], string>> = {
  'no time': 'no tiene tiempo',
  'too hard': 'demasiado difícil para esta persona',
  'a problem with the media': 'un problema con las fotos o videos',
  'PACHA too slow on her computer': 'PACHA va lento en su computadora',
  'leaving the project': 'deja el proyecto',
  'another reason': 'otro motivo',
  'her time ran out': 'se acabó su plazo',
};

/** The lines of a batch's history (UC-42 main.2). */
export const HISTORY = {
  handedBack: (who: string, day: string, reason: string, note: string | null): string =>
    `${who} devolvió este lote el ${day} · Motivo: ${reason}${note === null ? '' : ` · Nota: «${note}»`}`,
  replaced: (who: string): string => `Reemplazaron a ${who} en este lote`,
  escalated: (by: string, to: string, day: string, answered: number, total: number): string =>
    `${by} escaló campos a ${to} el ${day} · ${String(answered)} de ${String(total)} ${
      total === 1 ? 'campo' : 'campos'
    }`,
  onBatch: (code: string, line: string): string => `En ${code}: ${line}`,
};

/** The banner of the longest silence and of the offline computer (E2, frame 398:88267). */
export const BANNERS = {
  silentNote:
    'Ya pasaron los días del aviso sin una respuesta. PACHA no hace nada por sí solo: puedes reemplazar a la persona o cancelar su asignación.',
  offline: (when: string): string =>
    `Ves el trabajo como lo recibió esta computadora ${when}. Los estados y el avance pueden haber cambiado desde entonces.`,
  neverSynchronised:
    'Esta computadora todavía no ha sincronizado. Ves solo lo que se registró en ella, y los estados y el avance de otras computadoras pueden faltar.',
  atHour: (hour: string): string => `a las ${hour}`,
  onDay: (day: string, hour: string): string => `el ${day} a las ${hour}`,
};

/** The menu of a row, whose acts start the dialogs of UC-07 (V2). */
export const MENU = {
  replace: (name: string): string => `Reemplazar a ${name}…`,
  cancel: 'Cancelar su asignación…',
  discard: 'Descartar sus respuestas…',
  see: (code: string): string => `Ver el lote ${code}`,
  note: 'Aquí no se guarda nada: la asignación sigue igual hasta que confirmes.',
  discardNote:
    'Aquí no se guarda nada: la asignación sigue completada y sus respuestas siguen contando hasta que confirmes.',
};
