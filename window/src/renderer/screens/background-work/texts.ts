/**
 * The Spanish screen texts of the background work and the notices (CODING_RULES, section 3).
 *
 * Every text that a person reads on these screens lives here, in sentence case, so a reviewer
 * reads them in one place. The words follow the Figma frames of UC-50 and UC-51 V2, and the
 * texts that the Figma lacks say why beside them (D-1117).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { CalendarDay } from '../../text/calendar-day.ts';

type TaskKind = components['schemas']['TaskKind'];
type TaskState = components['schemas']['TaskState'];
type RestartReason = components['schemas']['RestartReason'];

/** The name of each kind of task, as the title of its row. */
export const TASK_TITLE: Readonly<Record<TaskKind, string>> = {
  Import: 'Importación de una tarjeta',
  ArchiveImport: 'Importación de un archivo de tarjetas',
  Upload: 'Subida de fotos',
  Download: 'Descarga de fotos',
  Synchronisation: 'Sincronización',
  NotaryStamp: 'Sello de tiempo',
  EpicollectFetch: 'Búsqueda en Epicollect',
  Inference: 'Modelo sobre las fotos',
  Training: 'Ejecución de entrenamiento',
  Evaluation: 'Evaluación',
  DatasetGeneration: 'Generación de conjunto de datos',
  Export: 'Exportación',
  Backup: 'Copia de respaldo',
  RecycleBinEmptying: 'Vaciado de la «Papelera»',
  FileErasure: 'Borrado de un archivo',
  MessageErasure: 'Borrado de un mensaje',
  CopyRemoval: 'Retiro de una copia',
};

/** What PACHA is doing in each kind of task, for the pill of the top bar. */
export const TASK_DOING: Readonly<Record<TaskKind, string>> = {
  Import: 'Importando',
  ArchiveImport: 'Importando un archivo',
  Upload: 'Subiendo fotos',
  Download: 'Descargando fotos',
  Synchronisation: 'Sincronizando',
  NotaryStamp: 'Sellando',
  EpicollectFetch: 'Buscando en Epicollect',
  Inference: 'Ejecutando el modelo',
  Training: 'Entrenando',
  Evaluation: 'Evaluando',
  DatasetGeneration: 'Generando el conjunto de datos',
  Export: 'Exportando',
  Backup: 'Haciendo la copia de respaldo',
  RecycleBinEmptying: 'Vaciando la «Papelera»',
  FileErasure: 'Borrando un archivo',
  MessageErasure: 'Borrando un mensaje',
  CopyRemoval: 'Retirando una copia',
};

/** The badge of each state of a task. */
export const STATE_LABEL: Readonly<Record<TaskState, string>> = {
  Running: 'En curso',
  Queued: 'En cola',
  WaitingForDailyLimit: 'Espera el límite diario',
  Stopping: 'Deteniéndose',
  Finished: 'Terminada',
  Failed: 'Fallida',
  Interrupted: 'Interrumpida',
  Cancelled: 'Cancelada',
};

/** Why a retried task starts again from the beginning (UC-50 V2.2). */
export const RESTART_REASON: Readonly<Record<RestartReason, string>> = {
  Anonymisation: 'se anonimizó a un colaborador',
  AccessChanged: 'cambió tu acceso',
  AnswerBlanked: 'se vació una respuesta',
  FileErased: 'se borró un archivo',
  MessageErased: 'se borró un mensaje',
  PeopleMediaChoiceChanged: 'cambió la elección sobre fotos con personas',
  NotPublicMarkChanged: 'cambió una marca de no público',
};

/** The texts of the dialog «Lo que PACHA está haciendo». */
export const WORK = {
  title: 'Lo que PACHA está haciendo',
  description:
    'En esta computadora, con tu usuario, para todas tus organizaciones. Puedes seguir trabajando.',
  filterLabel: 'Mostrar las tareas',
  filterAll: 'Todas',
  filterActive: 'En curso',
  filterFinished: 'Terminadas',
  filterFailed: 'Fallidas',
  close: 'Cerrar',
  cancel: 'Cancelar',
  retry: 'Reintentar',
  dismiss: 'Descartar',
  cancelledRun: 'Fallida · cancelada',
  waitsForOther: 'Espera una tarea de otra persona en esta computadora',
  queued: 'espera su turno y empieza sola',
  waitingForLimit:
    'el almacenamiento no acepta más por hoy; sigue sola cuando el límite se renueve',
  stopping: 'se detiene en el próximo punto seguro',
  discarded: 'se descartó entera',
  // An archive import keeps the cards it finished and discards only the card in progress
  // (UC-50 V1.2); the Figma draws no cancelled archive import (D-1117).
  discardedCard: 'se descartó la tarjeta en curso',
  reminder:
    'sigue detenida y en la lista, con su recordatorio diario, hasta que sus fotos estén en la nube',
  notCancellable: 'no se puede cancelar',
  // The Figma lacks the empty list and the list before the core answers (D-1117).
  emptyList: 'No hay tareas en esta lista.',
  nothingRunning: 'Nada en segundo plano',
  loading: 'Leyendo el trabajo de esta computadora…',
  coreUnavailable:
    'PACHA todavía no responde. La lista aparece en cuanto el núcleo de PACHA arranque.',
  // The band names only what the window knows: the core refused, or no answer came.
  actionRefused: 'PACHA no pudo hacerlo. La lista muestra la tarea como está ahora.',
  actionUnanswered:
    'PACHA no pudo hacerlo, porque no obtuvo respuesta. Inténtalo otra vez en un momento.',
  cancelUnchecked:
    'PACHA no pudo hacerlo: no supo cuánto trabajo terminado se pierde, así que no canceló la tarea. Inténtalo otra vez en un momento.',
  footnote:
    'Una tarea terminada o cancelada queda siete días; las canceladas e interrumpidas se ven en «Fallidas», con su motivo. Una fallida o interrumpida queda hasta que la reintentes o la descartes. En una computadora compartida ves solo tus tareas: la que espera a la de otra persona dice «Espera una tarea de otra persona en esta computadora». Una subida grande dice cuántos días tarda como mínimo al límite diario del almacenamiento, y sigue sola cuando el límite se renueva.',
} as const;

/**
 * Says how many units a task finished, such as «4 de 6».
 *
 * @param done - The units finished.
 * @param total - The units to do.
 * @returns The count in words.
 */
export function unitsText(done: number, total: number): string {
  return `${done.toLocaleString('es')} de ${total.toLocaleString('es')}`;
}

/**
 * Says which checkpoint a cancelled training run keeps (UC-50 V1.2; D-816).
 *
 * @param epoch - The last epoch the run finished, as the core counts it.
 * @returns The phrase, such as «conserva el punto de control de la época 9 siete días».
 */
export function checkpointText(epoch: string): string {
  return `conserva el punto de control de la época ${epoch} siete días`;
}

/**
 * Says how many cards a cancelled archive import keeps (UC-50 V1.2).
 *
 * @param cards - The cards it finished, at least one.
 * @returns The phrase, such as «conserva 30 tarjetas terminadas».
 */
export function keptCardsText(cards: number): string {
  return cards === 1
    ? 'conserva 1 tarjeta terminada'
    : `conserva ${cards.toLocaleString('es')} tarjetas terminadas`;
}

// A task stays listed at most seven days, so the Figma writes the days in words.
const DAYS_IN_WORDS = ['dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete'] as const;

/**
 * Says how long a task stays listed.
 *
 * @param days - The whole days left, at least one.
 * @returns The phrase, such as «queda cinco días más en la lista».
 */
export function listedText(days: number): string {
  if (days === 1) {
    return 'queda un día más en la lista';
  }
  return `queda ${DAYS_IN_WORDS[days - 2] ?? days.toString()} días más en la lista`;
}

/** The unit in which a time left is said, from the smallest. */
export const TimeUnit = {
  Seconds: 'seconds',
  Minutes: 'minutes',
  Hours: 'hours',
  Days: 'days',
} as const;

/** One of the units of a time left. */
export type TimeUnit = (typeof TimeUnit)[keyof typeof TimeUnit];

// Spanish says one unit in the singular and in words, as «falta una hora», never «unas 1 h».
const ONE_UNIT_LEFT: Readonly<Record<TimeUnit, string>> = {
  [TimeUnit.Seconds]: 'falta un segundo',
  [TimeUnit.Minutes]: 'falta un minuto',
  [TimeUnit.Hours]: 'falta una hora',
  [TimeUnit.Days]: 'falta un día',
};

/**
 * Says a time left in rough words, as the Figma does.
 *
 * @param amount - The amount after rounding, such as 15, or 5.3 for days.
 * @param unit - The unit of the amount.
 * @returns The phrase, such as «faltan unos 15 min», or «falta una hora» for one unit.
 */
export function timeLeftWords(amount: number, unit: TimeUnit): string {
  if (amount === 1) {
    return ONE_UNIT_LEFT[unit];
  }
  const shown = amount.toLocaleString('es', { maximumFractionDigits: 1 });
  switch (unit) {
    case TimeUnit.Seconds:
      return `faltan unos ${shown} s`;
    case TimeUnit.Minutes:
      return `faltan unos ${shown} min`;
    case TimeUnit.Hours:
      return `faltan unas ${shown} h`;
    case TimeUnit.Days:
      return `faltan unos ${shown} días`;
  }
}

/**
 * Says a number of hours in words, for the warning of UC-50 V1.1.
 *
 * @param hours - The whole hours, from 0.
 * @returns The hours, such as «14 horas», or «menos de una hora».
 */
export function hoursWords(hours: number): string {
  if (hours < 1) {
    return 'menos de una hora';
  }
  return hours === 1 ? 'una hora' : `${hours.toLocaleString('es')} horas`;
}

/**
 * Says why a task failed, with the reason that the core gives.
 *
 * @param reason - The core's reason, such as «se cortó la conexión».
 * @returns The phrase, such as «falló: se cortó la conexión».
 */
export function failedText(reason: string): string {
  return `falló: ${reason}`;
}

const CLOCK = new Intl.DateTimeFormat('es', { hour: 'numeric', minute: '2-digit' });
const DAY_OF_MONTH = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long' });

/**
 * Says when a task finished, as the Figma's rows do: «terminada a las 10:52».
 *
 * A finished task stays listed seven days, so a task of an earlier day names its day too, which
 * the Figma does not draw (D-1117).
 *
 * @param moment - When the task finished, in the person's time.
 * @param day - The calendar day of that moment, counted from the present.
 * @returns The phrase, such as «terminada ayer a las 18:05».
 */
export function finishedText(moment: Date, day: CalendarDay): string {
  // Spanish says «a la» before one o'clock and «a las» before every other hour.
  const at = `${moment.getHours() === 1 ? 'a la' : 'a las'} ${CLOCK.format(moment)}`;
  switch (day) {
    case 'today':
      return `terminada ${at}`;
    case 'yesterday':
      return `terminada ayer ${at}`;
    case 'earlier':
      return `terminada el ${DAY_OF_MONTH.format(moment)} ${at}`;
  }
}

/**
 * Says how many days an upload takes at the storage's daily limit.
 *
 * @param days - The days, which may hold a fraction.
 * @returns The phrase, such as «5,3 días como mínimo al límite diario».
 */
export function daysAtLimitText(days: number): string {
  if (days < 1) {
    return 'menos de un día al límite diario';
  }
  // The days show with one decimal, so 1.04 days reads as one day, in the singular.
  const rounded = Math.round(days * 10) / 10;
  if (rounded === 1) {
    return 'un día como mínimo al límite diario';
  }
  return `${rounded.toLocaleString('es', { maximumFractionDigits: 1 })} días como mínimo al límite diario`;
}

/**
 * Says what room the photos of an upload take until they are up.
 *
 * @param size - The size in words, such as «55 MB».
 * @returns The phrase.
 */
export function roomText(size: string): string {
  return `ocupan ${size} en tu computadora hasta que suban`;
}

/**
 * Says why a retried task starts again from the beginning.
 *
 * @param reason - The event since the stop.
 * @returns The phrase, such as «empieza otra vez desde el principio: desde la detención se
 *   anonimizó a un colaborador».
 */
export function restartText(reason: RestartReason): string {
  return `empieza otra vez desde el principio: desde la detención ${RESTART_REASON[reason]}`;
}

/**
 * Warns how much finished work a cancel throws away (UC-50 V1.1).
 *
 * @param hours - The hours of finished runs, rounded.
 * @returns The warning.
 */
export function cancelWarningText(hours: string): string {
  return `Si la cancelas, se pierden ${hours} de ejecuciones ya terminadas.`;
}

/** The two buttons under the warning, named after what they keep or cancel. */
export const WARNING_BUTTONS = {
  keep: 'Seguir con la tarea',
  cancel: 'Cancelar la tarea',
  keepEvaluation: 'Seguir con la evaluación',
  cancelEvaluation: 'Cancelar la evaluación',
} as const;

/** The texts of the notices screen «Avisos» (UC-51 V2). */
export const NOTICES = {
  title: 'Avisos',
  description:
    'Lo que te escalaron, las respuestas a tus dudas, el estado de tus importaciones y cualquier acceso que no debería existir y lo que PACHA quitó.',
  markAll: 'Marcar todo como leído',
  markOne: 'Marcar como leído',
  filterLabel: 'Mostrar los avisos',
  unreadOnly: 'Solo sin leer',
  all: 'Todos',
  unread: 'Sin leer',
  read: 'Leído',
  today: 'Hoy',
  yesterday: 'Ayer',
  bell: 'Avisos',
  listLabel: 'Tus avisos',
  // The core's notice carries no text for a few kinds; the row then names the notice plainly.
  untitled: 'Aviso de PACHA',
  // The Figma lacks the empty list (D-1117).
  noneUnread: 'No tienes avisos sin leer.',
  none: 'No tienes avisos.',
  loading: 'Leyendo tus avisos…',
  coreUnavailable:
    'PACHA todavía no responde. Tus avisos aparecen en cuanto el núcleo de PACHA arranque.',
  markFailed: 'PACHA no pudo marcar los avisos. Inténtalo otra vez.',
  noPerson: 'Tus avisos aparecen cuando entres con tu cuenta en esta computadora.',
  footnote:
    'Con «Solo sin leer», un aviso que marcas como leído sale de la lista; con «Todos», sigue en ella, marcado como leído. Tus marcas de lectura quedan solo en tu computadora; nadie más las ve.',
} as const;

/**
 * The parts of the text that the check of the cloud store gives its notices (UC-10 E20, E24).
 *
 * The core writes no screen text, so each notice of the check carries these keys as JSON and
 * the window words them here (row SC11 of the Media design).
 */
export interface StoreFinding {
  /** What the check found: «Missing», «Altered», «Planted» or «ErasedAgain». */
  readonly problem: string;
  /** The folder of the cloud store that holds the file: «SharedFolder» or «CoordinatorsFolder». */
  readonly folder: string;
  /** The file's name in the store. */
  readonly name: string;
  /** The photo's name on its card, when an import names it. */
  readonly file: string | null;
  /** The card's label, when a card holds the photo. */
  readonly card: string | null;
}

const STORE_FOLDERS: Readonly<Record<string, string>> = {
  SharedFolder: 'la carpeta compartida',
  CoordinatorsFolder: 'la carpeta de la coordinación',
};

/** The photo or the file that a finding names, and the pronoun that stands for it. */
function findingSubject(finding: StoreFinding): { readonly phrase: string; readonly it: string } {
  if (finding.file === null) {
    return { phrase: `el archivo ${finding.name}`, it: 'lo' };
  }
  const card = finding.card === null ? '' : ` de la tarjeta ${finding.card}`;
  return { phrase: `la foto ${finding.file}${card}`, it: 'la' };
}

/**
 * Words a notice of the check of the cloud store in Spanish (UC-10 E20, E24).
 *
 * @param finding - The keys that the notice's text carries.
 * @returns The sentences of the notice, or null for a problem that this window does not know.
 */
export function storeFindingText(finding: StoreFinding): string | null {
  const folder = STORE_FOLDERS[finding.folder] ?? 'el almacenamiento';
  const { phrase, it } = findingSubject(finding);
  const subject = `${phrase.charAt(0).toUpperCase()}${phrase.slice(1)}`;
  switch (finding.problem) {
    case 'Missing':
      return `Falta ${phrase} en ${folder}. PACHA ${it} marcó sin verificar.`;
    case 'Altered':
      return `${subject} cambió en ${folder}. PACHA ${it} marcó sin verificar.`;
    case 'Planted':
      return `Ninguna importación nombra ${phrase}, que está en ${folder}. PACHA ${it} ignora y ${it} deja allí.`;
    case 'ErasedAgain':
      // The store does not say who put the file back, so the sentence names no one (D-956).
      return `${subject}, que se borró con «Borrar el archivo», reapareció en ${folder}. PACHA ${it} borró otra vez.`;
    default:
      return null;
  }
}
