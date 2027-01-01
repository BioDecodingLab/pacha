/**
 * The Spanish screen texts of the background work and the notices (CODING_RULES, section 3).
 *
 * Every text that a person reads on these screens lives here, in sentence case, so a reviewer
 * reads them in one place. The words follow the Figma frames of UC-50 and UC-51 V2, and the
 * texts that the Figma lacks say why beside them (D-1117).
 */

import type { components } from '../../../shared/api/schema.ts';
import { type CalendarDay, calendarDayOf } from '../../text/calendar-day.ts';

type TaskKind = components['schemas']['TaskKind'];
type TaskState = components['schemas']['TaskState'];
type RestartReason = components['schemas']['RestartReason'];
type StopReason = components['schemas']['StopReason'];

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
  startAgain: 'Empezar otra vez',
  cancelledRun: 'Fallida · cancelada',
  waitsForOther: 'Espera una tarea de otra persona en esta computadora',
  queued: 'espera su turno y empieza sola',
  waitingForLimit:
    'el almacenamiento no acepta más por hoy; sigue sola cuando el límite se renueve',
  stopping: 'se detiene en el próximo punto seguro',
  // Only the core's restart leaves an interrupted task with no reason. PACHA cannot tell a quit
  // from a shutdown or a power cut, so the line names them all, where case 3 of the Figma names
  // the shutdown (UC-50 V3.1; D-1117).
  interruptedByRestart: 'interrumpida porque PACHA se cerró o la computadora se apagó',
  discarded: 'se descartó entera',
  // An archive import keeps the cards it finished and discards only the card in progress
  // (UC-50 V1.2); the Figma draws no cancelled archive import (D-1117).
  discardedCard: 'se descartó la tarjeta en curso',
  reminder: 'recordatorio de hoy: sus fotos aún no están en la nube',
  // The core accepts a restart at once, yet the transfer moves only after its record arrives, so
  // the row says when it goes on (RP11 and MA17 of the Media design; D-370, D-1117).
  restartAccepted: 'sigue con la próxima sincronización',
  continuesAlone: 'continúa sola',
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

// The units of these kinds are photos, cards, an evaluation's runs or a training's epochs, which
// Spanish names in the feminine; the task carries no unit, so the row names none (D-1117).
const FEMININE_UNITS: ReadonlySet<TaskKind> = new Set([
  'Upload',
  'Download',
  'ArchiveImport',
  'Evaluation',
  'Training',
]);

// How each kind words the units that a stopped task finished (UC-50 E1, V3).
function finishedUnitsText(kind: TaskKind, done: number, total: number): string {
  const units = unitsText(done, total);
  if (kind === 'Download') {
    return `recibiste ${units}`;
  }
  if (kind === 'Upload') {
    return `${units} ya en la nube`;
  }
  return FEMININE_UNITS.has(kind) ? `${units} terminadas` : `${units} terminados`;
}

// What a retry does with the units left (UC-50 V2.1). A training run continues from its last
// checkpoint, so its epochs left say nothing about where the retry starts.
function retryFromText(kind: TaskKind, left: number): string {
  if (kind === 'Training') {
    return 'al reintentar sigue desde el último punto de control';
  }
  const feminine = FEMININE_UNITS.has(kind);
  if (left === 1) {
    return `al reintentar sigue con ${feminine ? 'la otra' : 'el otro'}`;
  }
  return `al reintentar sigue con ${feminine ? 'las otras' : 'los otros'} ${left.toLocaleString('es')}`;
}

/**
 * Says what a failed or interrupted task kept and where its retry continues (UC-50 E1, V3).
 *
 * @param kind - The kind of the task, which words its units.
 * @param done - The units finished, at least one.
 * @param total - The units to do.
 * @returns The phrase, such as «recibiste 40 de 120; al reintentar sigue con las otras 80»; a
 *   task with no unit left only says what it finished.
 */
export function keptForRetryText(kind: TaskKind, done: number, total: number): string {
  const finished = finishedUnitsText(kind, done, total);
  return done < total ? `${finished}; ${retryFromText(kind, total - done)}` : finished;
}

/**
 * Says how many photos a cancelled transfer had completed (UC-50 V5).
 *
 * @param done - The photos complete.
 * @param total - The photos to move.
 * @returns The count, such as «2 de 6 completas».
 */
export function completePhotosText(done: number, total: number): string {
  return `${unitsText(done, total)} completas`;
}

const WEEKDAY = new Intl.DateTimeFormat('es', { weekday: 'long' });

/**
 * Says the day on which a photo transfer was cancelled, within the week that it stays listed
 * (UC-50 V5).
 *
 * @param moment - The instant of the cancel, in the person's own time.
 * @param now - The present.
 * @returns The phrase, such as «cancelada el lunes» or «cancelada ayer».
 */
export function cancelledOnText(moment: Date, now: Date): string {
  switch (calendarDayOf(moment, now)) {
    case 'today':
      return 'cancelada hoy';
    case 'yesterday':
      return 'cancelada ayer';
    case 'earlier': {
      // The same weekday as today names a day of last week, which the word «pasado» tells apart.
      const past = moment.getDay() === now.getDay() ? ' pasado' : '';
      return `cancelada el ${WEEKDAY.format(moment)}${past}`;
    }
  }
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

// Why a run of a model stopped, as a clause that reads after «falló:» and after «interrumpida
// porque». The type makes the compiler ask for the words of each new reason of the core.
const STOP_REASON_WORDS: Readonly<Record<StopReason, string>> = {
  Cancelled: 'se canceló',
  // The core records one code for a graphics card that fails, for a models worker that stops
  // early and for a restart that finds the run under way, so the clause names every cause (W13
  // of the Models and datasets design; UC-29 E3; D-1117).
  CrashOrShutdown:
    'hubo un fallo de la tarjeta gráfica o al ejecutar el modelo, PACHA se cerró o la computadora se apagó',
  CheckpointDamaged: 'el punto de control está dañado',
  OutOfGraphicsMemory: 'la memoria gráfica no alcanzó',
  MediaNotOnThisComputer: 'faltan fotos en esta computadora',
  MediaMissingOrChanged: 'faltan fotos o cambiaron',
  MediaErased: 'se borraron fotos',
  HpcJobFailed: 'el trabajo en el HPC no terminó',
  ContinuedByNewRun: 'una ejecución nueva la continúa',
  WeightsDeleted: 'se borraron los pesos del modelo',
  ResultsFailChecksums: 'los resultados no pasan la comprobación',
  NoRoomInLocalStore: 'no hay espacio en el almacén local',
  CannotContinue: 'no se puede continuar donde quedó',
  TrainingPackNotDownloaded: 'no se descargó el paquete de entrenamiento',
};

// The codes of a failed download, of a version or of the training pack (D-592, D-1096), and of a
// synchronisation that did not complete (UC-10 E1 to E3). The contract types them as free text.
const FAILURE_CODE_WORDS = {
  NotDownloaded: 'la descarga no se completó',
  SignatureInvalid: 'la firma de lo descargado no es válida',
  unreachable: 'el almacenamiento no responde',
  refused: 'el almacenamiento rechazó el acceso',
  full: 'el almacenamiento está lleno',
  stopped: 'la sincronización se detuvo a medias',
} as const;

const REASON_WORDS: ReadonlyMap<string, string> = new Map(
  Object.entries({ ...STOP_REASON_WORDS, ...FAILURE_CODE_WORDS }),
);

/**
 * Says why a task stopped that nobody stopped. A code of the core reads in Spanish; any other
 * reason is a sentence of the core, which shows as it comes.
 *
 * @param reason - The task's failure, such as «CrashOrShutdown».
 * @param interrupted - Whether the task shows interrupted, which did not fail (UC-50 V3.1).
 * @returns The phrase, such as «falló: la memoria gráfica no alcanzó».
 */
export function stoppedText(reason: string, interrupted: boolean): string {
  const why = REASON_WORDS.get(reason) ?? reason;
  return interrupted ? `interrumpida porque ${why}` : `falló: ${why}`;
}

const CLOCK = new Intl.DateTimeFormat('es', { hour: 'numeric', minute: '2-digit' });
const DAY_OF_MONTH = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long' });
const DAY_WITH_YEAR = new Intl.DateTimeFormat('es', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});

/**
 * Says when something happened, such as «a las 9:10», «ayer a las 18:05» or «el 10 de noviembre
 * a las 9:30».
 *
 * A date of another year names its year, since a date without one reads as this year's.
 *
 * @param moment - The moment, in the person's time.
 * @param day - The calendar day of that moment, counted from the present.
 * @param now - The present, which tells whether the year differs.
 * @returns The phrase.
 */
export function momentText(moment: Date, day: CalendarDay, now: Date): string {
  // Spanish says «a la» before one o'clock and «a las» before every other hour.
  const at = `${moment.getHours() === 1 ? 'a la' : 'a las'} ${CLOCK.format(moment)}`;
  switch (day) {
    case 'today':
      return at;
    case 'yesterday':
      return `ayer ${at}`;
    case 'earlier': {
      const date = moment.getFullYear() === now.getFullYear() ? DAY_OF_MONTH : DAY_WITH_YEAR;
      return `el ${date.format(moment)} ${at}`;
    }
  }
}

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
  // A finished task leaves the list after seven days, so its date needs no year.
  return `terminada ${momentText(moment, day, moment)}`;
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

/** The fixed texts of the coordinators' notices of UC-10 and of the dialog that shows them. */
export const COORDINATOR = {
  dialogTitle: 'Avisos para coordinadoras',
  close: 'Cerrar',
  understood: 'Entendido',
  reviewAccess: 'Revisar el acceso',
  // The Figma draws the files that do not count as cards only; the list on «Avisos» has no
  // frame (D-1117).
  refusedHeading: 'Actos que no cuentan',
  refusedUnavailable: 'PACHA no pudo leer los actos que no cuentan. Vuelve a entrar en «Avisos».',
  aPerson: 'una persona del equipo',
  // An anonymised person has no name left (D-770), and «Personas» calls her the same.
  anonymised: 'una persona anonimizada',
} as const;

/**
 * Says under the dialog's title whose computer shows the notices.
 *
 * @param name - The coordinator's name.
 * @returns The line.
 */
export function dialogLine(name: string): string {
  return `En la computadora de ${name}, coordinador. Cada coordinador recibe estos avisos en la suya.`;
}

/** The title and the sentence of one notice, as a row and as a card draw them. */
export interface NoticeText {
  readonly title: string;
  readonly detail: string;
}

// The core countersigns by itself, and no computer applies the files of a key before it does
// (UC-10 V6.1, E12.3; D-954).
const untilSigned = (files: string): string =>
  `Antes de aplicar los archivos ${files}, las demás computadoras esperan la firma de una computadora de la coordinación.`;

/**
 * Words the notice of a member who added a computer (UC-10 V6.1).
 *
 * @param name - The member's name.
 * @param when - When the registration arrived, such as «a las 9:10», or null when unknown.
 * @returns The title and the sentence.
 */
export function computerAddedText(name: string, when: string | null): NoticeText {
  const arrived = when === null ? '' : ` Llegó ${when}.`;
  return {
    title: 'Computadora nueva',
    detail: `${capitalised(name)} añadió una computadora. ${untilSigned('de la computadora nueva')}${arrived}`,
  };
}

/**
 * Words the notice of a new key of a computer that was restored or copied (UC-10 E12.3).
 *
 * @param name - The computer's person.
 * @param when - When the registration arrived, or null when unknown.
 * @returns The title and the sentence.
 */
export function newKeyText(name: string, when: string | null): NoticeText {
  const arrived = when === null ? '' : ` Llegó ${when}.`;
  return {
    title: 'Llave nueva',
    detail: `La computadora de ${name} tiene una llave nueva: se restauró desde una copia o se clonó. ${untilSigned('firmados con la llave nueva')}${arrived}`,
  };
}

/** The notice of a key registration that a coordinator's computer refused (UC-10 E15.2). */
export const KEY_REFUSED: NoticeText = {
  title: 'Registro de llave rechazado',
  detail:
    'Una computadora de la coordinación no firmó el registro de una llave, porque lo escribió una cuenta ajena o porque no prueba la contraseña de PACHA de la persona. Ninguna computadora confía en esa llave.',
};

/**
 * Words the notice of a record file without a valid signature (UC-10 E15.1).
 *
 * @param key - The first characters of the key that the file names.
 * @returns The title and the sentence.
 */
export function falseSignatureText(key: string): NoticeText {
  return {
    title: 'Archivo rechazado',
    detail: `Un archivo nombra la computadora con la llave ${key}…, pero su firma no es la de esa computadora. No se aplicó nada de él; sigue en la nube tal como está.`,
  };
}

/**
 * Words the notice of a record file whose key nobody registered (UC-10 E15.1). The file keeps
 * waiting, so a registration that arrives later still applies it.
 *
 * @param key - The first characters of the key that the file names.
 * @returns The title and the sentences.
 */
export function unregisteredKeyText(key: string): NoticeText {
  return {
    title: 'Archivo de una llave sin registro',
    detail: `Un archivo nombra la computadora con la llave ${key}…, pero esa llave no está registrada a nombre de nadie: en un día no llegó su registro. No se aplicó nada de él; sigue en la nube, y PACHA lo vuelve a revisar si llega el registro.`,
  };
}

/**
 * Words the notice of the item limit of the organisation's shared drive (UC-10 E27.1).
 *
 * @param items - The items that remain.
 * @returns The title and the sentence.
 */
export function itemsRemainingText(items: number): NoticeText {
  return {
    title: 'Quedan pocos elementos en la nube',
    detail: `La carpeta de la organización llegó al 80 % del límite de elementos de su unidad compartida. Quedan ${items.toLocaleString('es')}. Se sigue importando y respondiendo.`,
  };
}

/**
 * Words the notice of a backup place recorded lost (UC-15 V6.2), which the core lists under the
 * same kind as the item limit.
 *
 * @param deployments - The deployments whose only verified copy lived there.
 * @returns The title and the sentence.
 */
export function copiesLostText(deployments: number): NoticeText {
  const which =
    deployments === 1
      ? 'un despliegue necesita'
      : `${deployments.toLocaleString('es')} despliegues necesitan`;
  return {
    title: 'Se perdió un lugar de respaldo',
    detail: `Desde que se registró la pérdida, ${which} una copia verificada nueva.`,
  };
}

// What stops while no coordinator's computer synchronises, by the name that the core gives it
// (`StoppedCheck` in synchronisation/coordinator_days.py).
const STOPPED_CHECKS: Readonly<Partial<Record<string, string>>> = {
  AccessCheck: 'la revisión de accesos',
  Witnessing: 'la constancia de los archivos pendientes',
  KeyCountersigning: 'la firma de llaves nuevas',
  CopyRemoval: 'el borrado de copias fuera de lugar',
  PositionBlanking: 'el borrado de la posición antigua de las estaciones protegidas',
  WeeklyBundle: 'el paquete semanal',
};

/**
 * Words the notice that no coordinator's computer synchronised for three days (UC-10 E28.1).
 *
 * @param stopped - The checks that stopped, by the core's names; a name without words is left out.
 * @returns The title and the sentence.
 */
export function silentCoordinatorsText(stopped: readonly string[]): NoticeText {
  const words = stopped.flatMap((check) => STOPPED_CHECKS[check] ?? []);
  const list = words.length === 0 ? '' : `Están detenidos: ${joined(words)}. `;
  return {
    title: 'Ninguna computadora de coordinación sincronizó en tres días',
    detail: `${list}Se pide a la coordinación que deje una computadora en línea.`,
  };
}

/** One access to a folder that the access check met, worded for the notice (UC-10 E10.2). */
export interface AccessWords {
  /** The access, such as «el acceso de Tania Rosero a la carpeta compartida». */
  readonly phrase: string;
  /** Whether the storage removed the access. */
  readonly removed: boolean;
  /** The folder of an access whose holder PACHA could not tell, or null for any other access. */
  readonly unknownIn: string | null;
  /** Who granted it and when, as `grantText` words them, or null when nothing is reported. */
  readonly grant: string | null;
}

// The folders of the organisation, by the name of their kind (`FolderKind` in the schema).
const FOLDERS: Readonly<Partial<Record<string, string>>> = {
  SharedFolder: 'la carpeta compartida',
  CoordinatorsFolder: 'la carpeta de la coordinación',
  ThirdFolder: 'la tercera carpeta',
};

/**
 * Names a folder by its kind.
 *
 * @param kind - The kind that the core gives.
 * @returns The folder's words, or null for a kind without them.
 */
export function folderName(kind: string): string | null {
  return FOLDERS[kind] ?? null;
}

const UNKNOWN_ACCOUNT = 'una cuenta desconocida';

/**
 * Words one access to a folder.
 *
 * @param kind - The folder's kind.
 * @param audience - «Account», «Group» or «Anyone», as the core names it.
 * @param holder - The name of the person who holds the access, or null.
 * @param account - The account or the group's address when no person holds it. Null for an
 *   account that may be a member's whose contact this computer lacks (D-770), and for one that
 *   the storage reports without its address.
 * @param onDrive - Whether the folder sits on a network drive, which has permissions and no link
 *   (D-812).
 * @returns The phrase, such as «el enlace de la carpeta compartida abierto a cualquiera».
 */
export function accessPhrase(
  kind: string,
  audience: string,
  holder: string | null,
  account: string | null,
  onDrive: boolean,
): string {
  const folder = folderName(kind);
  if (audience === 'Anyone') {
    return onDrive
      ? `el permiso de ${folder ?? 'una carpeta'} para los demás usuarios de la unidad`
      : `el enlace de ${folder ?? 'una carpeta'} abierto a cualquiera`;
  }
  const group = account === null ? 'de un grupo' : `del grupo ${account}`;
  const who = audience === 'Group' ? group : `de ${holder ?? account ?? UNKNOWN_ACCOUNT}`;
  return folder === null ? `el acceso ${who}` : `el acceso ${who} a ${folder}`;
}

/**
 * Says who granted one access and when (UC-10 E10.1, D-595).
 *
 * @param phrase - The access, as `accessPhrase` words it.
 * @param granter - The granter's name or account, or null when the storage reports none.
 * @param when - When, such as «ayer a las 18:05», or null when the storage reports no day.
 * @returns The sentence, or null when the storage reports neither.
 */
export function grantText(
  phrase: string,
  granter: string | null,
  when: string | null,
): string | null {
  if (granter === null && when === null) {
    return null;
  }
  const given = granter === null ? 'se dio' : `lo dio ${granter}`;
  const day = when === null ? '' : ` ${when}`;
  return `${capitalised(phrase)}: ${given}${day}.`;
}

/** What one alert of the access check names, in the words of its sentences. */
export interface AccessAlert {
  /** Each access met, with whether the storage removed it. */
  readonly accesses: readonly AccessWords[];
  /** The folders whose «los editores pueden compartir» PACHA turned off. */
  readonly sharingOff: readonly string[];
  /** What the storage refused to share, by the name of the member who lacks it. */
  readonly notShared: readonly NotShared[];
  /** Whether the folders sit on a network drive, which has no links and no cloud (D-812). */
  readonly onDrive: boolean;
}

/** What the storage refused to share with one member. */
export interface NotShared {
  readonly name: string;
  /** The folders of their roles that the member still lacks. */
  readonly folders: readonly string[];
  /** Whether the shared drive refused to take the member, a coordinator, as a manager (D-878). */
  readonly drive: boolean;
}

/**
 * Words the alert of the access check, as the Figma's row of UC-10 E10 does (128:13338).
 *
 * An access of an unknown account may be a coordinator's, so its words ask her to look before
 * she removes it, and claim neither that it is extra nor that PACHA tried to remove it.
 *
 * The frame draws no folder that the storage refused to share, so those sentences follow the
 * shape of the others: what PACHA could not do, then what the coordinator does in the storage
 * (UC-36 main-create.2).
 *
 * @param alert - What the alert names.
 * @returns The title and the sentences.
 */
export function folderAccessText(alert: AccessAlert): NoticeText {
  const { accesses, sharingOff, notShared, onDrive } = alert;
  const known = accesses.filter((access) => access.unknownIn === null);
  const phrases = (removed: boolean): readonly string[] =>
    known.filter((access) => access.removed === removed).map((access) => access.phrase);
  // One folder may hold many unknown accounts, and the sentence names the folder once.
  const unknownIn = [...new Set(accesses.flatMap((access) => access.unknownIn ?? []))];
  const removed = phrases(true);
  const left = phrases(false);
  const off =
    sharingOff.length === 0 ? [] : [`«los editores pueden compartir» en ${joined(sharingOff)}`];
  const sentences = [
    ...(removed.length === 0 ? [] : [`Quitó ${joined(removed)}`]),
    ...(off.length === 0 ? [] : [`Apagó ${joined(off)}`]),
    ...(left.length === 0 ? [] : [`No pudo quitar ${joined(left)}`]),
  ];
  // A check that only turned a setting off met no access, so there is none to remove by hand.
  const advice =
    known.length === 0
      ? []
      : [
          `Lo que no puede quitar, quítalo en ${onDrive ? 'los permisos de la unidad' : 'la nube'}: el aviso se repite.`,
        ];
  const lacking = notShared.flatMap(({ name, folders, drive }) => [
    ...(folders.length === 0 ? [] : [`No pudo compartir ${joined(folders)} con ${name}.`]),
    ...(drive
      ? [`No pudo agregar a ${name} a la unidad compartida con el acceso «Administrador».`]
      : []),
  ]);
  const shareByHand =
    lacking.length === 0
      ? []
      : [
          notShared.some(({ drive }) => drive)
            ? 'Lo que no pudo hacer, hazlo en la nube: el aviso se repite.'
            : 'Lo que no pudo compartir, compártelo en la nube: el aviso se repite.',
        ];
  const unknown = unknownIn.length === 0 ? [] : [unknownAccountsText(unknownIn)];
  return {
    title:
      known.length === 0 && unknownIn.length > 0
        ? 'Una cuenta que PACHA no reconoce puede abrir una carpeta'
        : accessTitle(removed.length, left.length, lacking.length),
    detail: [
      ...sentences.map((sentence) => `${sentence}.`),
      ...advice,
      ...unknown,
      ...lacking,
      ...shareByHand,
    ].join(' '),
  };
}

// Two causes leave an account unknown: this computer lacks a contact, or the storage gives the
// account without its address. The sentence holds for both.
function unknownAccountsText(folders: readonly string[]): string {
  return `PACHA no sabe de quién son algunas cuentas con acceso a ${joined(folders)}, así que no las quitó. Antes de quitar una, comprueba en la nube de quién es.`;
}

// The frame's title says that PACHA removed an access, which holds only when it removed one.
// A folder to share by hand asks for an act, and a setting turned off asks for none.
function accessTitle(removed: number, left: number, lacking: number): string {
  if (removed > 0) {
    return 'PACHA quitó un acceso que no debería existir';
  }
  if (left > 0) {
    return 'Alguien que no debería puede abrir una carpeta';
  }
  return lacking > 0
    ? 'PACHA no pudo compartir una carpeta'
    : 'PACHA apagó «los editores pueden compartir»';
}

/**
 * Words the notice that tells a person that a coordinator removed one of their roles
 * (UC-16 E7.1). No frame draws it.
 *
 * @param role - The role in Spanish, as the person's card writes it.
 * @returns The title and the sentence.
 */
export function roleEndedText(role: string): NoticeText {
  return {
    title: `Tu rol de ${role} terminó`,
    detail: `Una coordinadora quitó tu rol de ${role}.`,
  };
}

/**
 * Words the notice of members who wait for a role that no coordinator invited (UC-10 E10.1).
 *
 * @param names - Their names, at least one.
 * @returns The title and the sentence.
 */
export function awaitingRoleText(names: readonly string[]): NoticeText {
  const one = names.length === 1;
  return {
    title: one ? 'Alguien sin invitación espera un rol' : 'Personas sin invitación esperan un rol',
    detail: `${capitalised(joined(names))} ${one ? 'espera' : 'esperan'} un rol, y ninguna coordinadora envió esa invitación. Revisa en «Personas» antes de dar el rol.`,
  };
}

/** What ended before the kept acts arrived: the author's access, her role, or either. */
export const KEPT_CAUSE = { Access: 'Access', Role: 'Role', Either: 'Either' } as const;

/** One of the causes of the kept acts. */
export type KeptCause = (typeof KEPT_CAUSE)[keyof typeof KEPT_CAUSE];

// What ended, as the sentence says it of one act and of several.
const ENDED: Readonly<Record<KeptCause, (one: boolean) => string>> = {
  Access: () => 'su acceso',
  Role: (one) => `el rol que ${one ? 'lo' : 'los'} permitía`,
  Either: (one) => `su acceso o el rol que ${one ? 'lo' : 'los'} permitía`,
};

/**
 * Words the notice of acts kept but not counted that a coordinator may count (UC-10 E9.1).
 *
 * @param name - Their author's name.
 * @param acts - How many acts, at least one.
 * @param cause - What ended before they arrived.
 * @returns The title and the sentence.
 */
export function keptActsText(name: string, acts: number, cause: KeptCause): NoticeText {
  const one = acts === 1;
  const which = one ? 'un acto que llegó' : `${acts.toLocaleString('es')} actos que llegaron`;
  return {
    title: one ? 'Acto guardado que no cuenta' : 'Actos guardados que no cuentan',
    detail: `${capitalised(name)} envió ${which} después de que terminara ${ENDED[cause](one)}. ${one ? 'Se guarda' : 'Se guardan'} sin contar, y la coordinación puede contar${one ? 'lo' : 'los'}.`,
  };
}

/** The records of one file that PACHA does not count and no coordinator can count. */
export interface RefusedFileWords {
  /** The name of their author. */
  readonly name: string;
  /** The first characters of the key that signed the file. */
  readonly key: string;
  /** How many records of the file, at least one. */
  readonly records: number;
  /** When the file arrived, such as «a las 21:05». */
  readonly when: string;
}

const NEVER_COUNTED =
  'Se guarda marcado «no contado», con su razón, y ninguna coordinadora puede contarlo.';

/**
 * Words the file of a revoked key (UC-10 E18.1).
 *
 * @param file - The author, the key, the records and the arrival.
 * @returns The title and the sentence.
 */
export function revokedKeyText({ name, key, records, when }: RefusedFileWords): NoticeText {
  const holds = records === 1 ? 'un registro' : `${records.toLocaleString('es')} registros`;
  return {
    title: 'Archivo que no cuenta',
    detail: `Un archivo de ${name} con ${holds} llegó ${when}, firmado con la llave ${key}…, que estaba revocada. ${NEVER_COUNTED}`,
  };
}

/**
 * Words the acts that their author was not allowed to make (UC-10 E23.1).
 *
 * @param file - The author, the key, the records and the arrival.
 * @returns The title and the sentence.
 */
export function actNotAllowedText({ name, key, records, when }: RefusedFileWords): NoticeText {
  const one = records === 1;
  const acts = one ? 'un acto' : `${records.toLocaleString('es')} actos`;
  return {
    title: one ? 'Acto que no cuenta' : 'Actos que no cuentan',
    detail: `${capitalised(name)} envió, con la llave ${key}…, ${acts} que no podía hacer. ${one ? 'El acto llegó' : 'Los actos llegaron'} ${when}. ${one ? 'Se guarda marcado «no contado»' : 'Se guardan marcados «no contados»'}, con su razón, y ninguna coordinadora puede contar${one ? 'lo' : 'los'}.`,
  };
}

/**
 * Words the records that PACHA cannot read (UC-10 E23.1). Only they do not count: PACHA judges
 * every other record of the file on its own (UC-10 E23.2).
 *
 * @param file - The author, the key, the records and the arrival.
 * @returns The title and the sentence.
 */
export function unreadableText({ name, key, records, when }: RefusedFileWords): NoticeText {
  const one = records === 1;
  const holds = one ? 'un registro' : `${records.toLocaleString('es')} registros`;
  const kept = one
    ? 'El registro se guarda marcado «no contado», con su razón, y ninguna coordinadora puede contarlo.'
    : 'Los registros se guardan marcados «no contados», con su razón, y ninguna coordinadora puede contarlos.';
  return {
    title: one ? 'Registro que no se puede leer' : 'Registros que no se pueden leer',
    detail: `PACHA no pudo leer ${holds} de un archivo de ${name}. El archivo, firmado con la llave ${key}…, llegó ${when}. ${kept}`,
  };
}

function joined(words: readonly string[]): string {
  const last = words.at(-1) ?? '';
  return words.length < 2 ? last : `${words.slice(0, -1).join(', ')} y ${last}`;
}

function capitalised(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
