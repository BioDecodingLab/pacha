/**
 * Every Spanish text of the synchronisation pill and dialog, in sentence case, after the Figma
 * frames «Sincronización (UC-10 paso 2, V1–V3)» [51:2790], «Navegación/Sincronización»
 * [395:691] and the revision of 22 October [749:101575] (D-1117, D-583, D-594).
 *
 * The screen says the six steps of an exchange in plain words (D-583). It says «la nube» and
 * never names a provider, since the same words serve Google Drive, OneDrive and a network drive
 * (UC-10 preconditions).
 */

import { CalendarDay, calendarDayOf } from '../../text/calendar-day.ts';

/** The words of the pill at the end of the top bar. */
export const PILL = {
  /** Before the core answers, and when it cannot. */
  unknown: 'Sincronización',
  /** No exchange has ended on this computer (UC-10 V2). */
  never: 'Sin sincronizar',
  /** The last exchange succeeded and nothing waits. */
  synchronised: 'Sincronizado',
  /** An exchange runs now. */
  working: 'Sincronizando…',
  /** The cloud cannot be reached (UC-10 E1). */
  offline: 'Sin conexión',
  /** The store is full (UC-10 E3). */
  storeFull: 'Nube llena',
  /** The store refuses this computer (UC-10 E3). */
  storeRefused: 'Nube no acepta',
  /** The last exchange stopped halfway (UC-10 E2). */
  stoppedHalfway: 'Intercambio cortado',
  /** The core asks for a new key (UC-10 E12). */
  newKeyNeeded: 'Falta una llave',
  /** What a screen reader hears after the pill's words. */
  opens: 'Ver la sincronización',
} as const;

/**
 * Says what waits in the outbox as the Figma's pill does: «Por enviar: 4».
 *
 * @param waiting - How many records wait.
 * @returns The pill's text.
 */
export function waitingPillText(waiting: number): string {
  return `Por enviar: ${String(waiting)}`;
}

/**
 * Adds the outbox to a pill's words, as «Sin conexión · 1 h · 2 por enviar» (frame 62:8867).
 *
 * @param parts - The pill's words and, when known, how long the computer has been offline.
 * @param waiting - How many records wait.
 * @returns The parts joined by «·», with «N por enviar» last when anything waits.
 */
export function pillWithOutbox(parts: readonly string[], waiting: number): string {
  return (waiting > 0 ? [...parts, `${String(waiting)} por enviar`] : [...parts]).join(' · ');
}

/** The words of the dialog that every standing shares. */
export const DIALOG = {
  close: 'Cerrar',
  closeDialog: 'Cerrar el diálogo',
  request: 'Sincronizar ahora',
  working: 'PACHA está sincronizando. Puede tardar unos minutos.',
  loading: 'PACHA lee el estado de la sincronización.',
  unavailable: 'PACHA todavía no responde. La sincronización aparece en cuanto el núcleo conteste.',
  recordsOnly: 'Solo registros ahora; fotos cuando haya mejor conexión',
  showSteps: 'Ver los seis pasos',
  hideSteps: 'Ocultar los seis pasos',
  stepsTitle: 'Los seis pasos de un intercambio',
  /**
   * The band after a request that the core refused. It names no cause: the tile and the rows
   * already show the one that the core logged, such as a full store (UC-10 E3, D-594), and the
   * only refusal that changes the standing, «KeyFilesNotRemembered», turns it into «Falta una
   * llave» (UC-10 E12). `REQUEST_BAND` in SynchronisationDialog.tsx gives the same reason.
   */
  refused:
    'El núcleo no aceptó la sincronización. Lo que espera en la bandeja de salida sigue allí.',
  /** The band after a request that no answer reached. */
  unanswered: 'No llegó respuesta del núcleo. PACHA no sabe si la sincronización empezó.',
} as const;

/** The labels of the rows of the dialog. */
export const ROW = {
  sent: 'Enviado',
  received: 'Recibido',
  changed: 'Cambió de estado',
  outbox: 'Por enviar',
  photos: 'Fotos que esperan',
  whatHappened: 'Qué pasó',
  meanwhile: 'Mientras tanto',
  lastWorked: 'Último que funcionó',
  offlineFor: 'Sin conexión',
  key: 'Llave de esta computadora',
  toReceive: 'Va a recibir',
  takes: 'Tardará',
} as const;

/**
 * The six steps of an exchange in plain words, in the order the exchange runs them: package,
 * send, look at the cloud, download and check, apply, report (D-583, UC-10 main step 2).
 */
export const SIX_STEPS: readonly { readonly name: string; readonly says: string }[] = [
  {
    name: 'Empaquetar',
    says: 'PACHA junta en un archivo por carpeta lo que esperaba en la bandeja de salida, lo firma y pide sus dos sellos de tiempo.',
  },
  {
    name: 'Enviar',
    says: 'Sube el archivo a la nube, primero los registros y después las fotos, y comprueba que cada uno llegó entero.',
  },
  {
    name: 'Mirar la nube',
    says: 'Pregunta qué archivos se agregaron, cambiaron, movieron o quitaron desde la última vez.',
  },
  {
    name: 'Bajar y comprobar',
    says: 'Baja esos archivos y comprueba cada registro, su firma, sus sellos y su lugar en la serie de su computadora.',
  },
  {
    name: 'Aplicar',
    says: 'Aplica los registros que pasaron las comprobaciones y vuelve a calcular los campos que tocaron.',
  },
  {
    name: 'Informar',
    says: 'Dice qué se envió, qué se recibió y qué campos cambiaron de estado.',
  },
];

/** The title, description and fixed rows of each standing's dialog. */
export const CONTENT = {
  synchronisedDescription:
    'PACHA recibe solo cada cinco minutos y envía como mucho un archivo cada 15; lo urgente sale al instante.',
  neverTitle: 'Primera sincronización de esta computadora',
  neverDescription:
    'PACHA recibirá los paquetes semanales de la temporada y los archivos enviados desde el último paquete semanal, y calculará cada campo antes de que trabajes.',
  neverPlanUnread: 'PACHA aún no sabe cuánto va a recibir.',
  offlineTitle: 'Sin conexión',
  offlineDescription:
    'PACHA no llega a la nube. Sigues trabajando: lo que respondas espera en la bandeja de salida y sale solo cuando vuelva la conexión.',
  fullTitle: 'La nube está llena',
  fullWhat: 'La nube no acepta más archivos: no le queda espacio.',
  fullRemedy: 'Una coordinadora libera espacio o amplía el plan. Nada se pierde.',
  refusedTitle: 'La nube no acepta esta computadora',
  refusedWhat: 'La nube no acepta los archivos de esta computadora.',
  refusedRemedy: 'Una coordinadora revisa su acceso. Nada se pierde.',
  meanwhile:
    'Las respuestas, dudas y mensajes esperan en la bandeja de salida; todo lo demás necesita la nube y no se guarda; leer sigue igual.',
  stoppedTitle: 'El último intercambio no terminó',
  stoppedDescription:
    'Nada incompleto se aplicó. Lo que espera en la bandeja de salida sigue allí y sale entero en el próximo intercambio.',
  newKeyTitle: 'Esta computadora necesita una llave nueva',
  newKeyDescription: 'PACHA no envía nada hasta tener una llave nueva.',
  neverTimeUnread: 'PACHA aún no sabe cuánto va a tardar.',
  neverSynchronised: 'ninguno todavía',
} as const;

/**
 * Chooses the singular or the plural by the count.
 *
 * @param count - The count.
 * @param one - The word for one.
 * @param many - The word for any other count.
 * @returns The word that agrees with the count.
 */
export function agree(count: number, one: string, many: string): string {
  return count === 1 ? one : many;
}

/**
 * Groups the thousands with a space, as the Figma's «2 412» does.
 *
 * @param count - A whole number.
 * @returns The number with a no-break space before each group of three digits.
 */
export function groupThousands(count: number): string {
  return String(count).replace(/\B(?=(\d{3})+(?!\d))/gu, ' ');
}

/**
 * Counts records in words.
 *
 * @param count - How many records.
 * @returns The count with its noun, such as «3 registros».
 */
export function recordsText(count: number): string {
  return `${groupThousands(count)} ${agree(count, 'registro', 'registros')}`;
}

/**
 * Counts photos in words, as the Figma does; the core counts every medium, photos and videos
 * alike.
 *
 * @param count - How many photos.
 * @returns The count with its noun, such as «12 fotos».
 */
export function photosText(count: number): string {
  return `${groupThousands(count)} ${agree(count, 'foto', 'fotos')}`;
}

/**
 * Says what a computer sent, as the Figma's row «Enviado» does.
 *
 * @param records - The records sent.
 * @param photos - The media sent.
 * @returns The sentence, or «nada» when nothing went up.
 */
export function sentText(records: number, photos: number): string {
  const parts = [
    ...(records > 0 ? [recordsText(records)] : []),
    ...(photos > 0 ? [photosText(photos)] : []),
  ];
  return parts.length === 0 ? 'nada' : parts.join(' y ');
}

/**
 * Says what a computer received, as the Figma's row «Recibido» does.
 *
 * @param records - The records of other computers that came down.
 * @param photos - The media that came down.
 * @returns The sentence, or «nada nuevo» when nothing came down.
 */
export function receivedText(records: number, photos: number): string {
  const parts = [
    ...(records > 0 ? [`${recordsText(records)} de otras personas`] : []),
    ...(photos > 0 ? [photosText(photos)] : []),
  ];
  return parts.length === 0 ? 'nada nuevo' : parts.join(' y ');
}

/**
 * Says which fields changed state, as the Figma's row «Cambió de estado» does.
 *
 * @param final - The fields that became Final.
 * @param other - The fields that changed to another state.
 * @returns The sentence, or «ningún campo» when none changed.
 */
export function changedText(final: number, other: number): string {
  const parts = [
    ...(final > 0
      ? [`${String(final)} ${agree(final, 'campo llegó', 'campos llegaron')} a Final`]
      : []),
    ...(other > 0
      ? [`${String(other)} ${agree(other, 'campo cambió', 'campos cambiaron')} de estado`]
      : []),
  ];
  return parts.length === 0 ? 'ningún campo' : parts.join(' y ');
}

/**
 * Says what waits in the outbox, as the Figma's row «Por enviar» does.
 *
 * @param waiting - How many records wait.
 * @returns «vacía» for an empty outbox, otherwise the count.
 */
export function outboxText(waiting: number): string {
  return waiting === 0 ? 'vacía' : recordsText(waiting);
}

/**
 * Says how many photos wait for their turn, as the Figma's row «Fotos que esperan» does.
 *
 * @param waiting - The media that wait for their fingerprint or room.
 * @returns The count.
 */
export function waitingPhotosText(waiting: number): string {
  return photosText(waiting);
}

const CLOCK = new Intl.DateTimeFormat('es', { hour: 'numeric', minute: '2-digit' });
const CLOCK_SECONDS = new Intl.DateTimeFormat('es', {
  hour: 'numeric',
  minute: '2-digit',
  second: '2-digit',
});
const DAY_OF_MONTH = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long' });
const DAY_OF_YEAR = new Intl.DateTimeFormat('es', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});

/**
 * Says the time of day of a moment, as «a las 10:42», or «a la 1:05» for the first hour.
 *
 * @param moment - The moment, in the person's time.
 * @param withSeconds - Whether the seconds show, as the Figma's «a las 10:35:22» does.
 * @returns The phrase.
 */
export function atText(moment: Date, withSeconds = false): string {
  // Spanish says «a la» before one o'clock and «a las» before every other hour.
  const article = moment.getHours() === 1 ? 'a la' : 'a las';
  return `${article} ${(withSeconds ? CLOCK_SECONDS : CLOCK).format(moment)}`;
}

/**
 * Says when a moment of the past happened, and names its day unless it is today. The Figma draws
 * the time of day only, which reads as today for a success of an earlier day, so the dialog says
 * «ayer» or the date when the person's day has changed (D-1117, UC-10 E1.1, E3.1). A date
 * without its year reads as this year's, so the date of an earlier year names that year. The
 * calendar rule is the one that the notices of the background work use for «Hoy» and «Ayer».
 *
 * @param moment - The moment, in the person's time.
 * @param now - The present, which the caller gives so that no test reads the clock.
 * @param withSeconds - Whether the seconds show.
 * @returns The phrase, such as «a las 8:12», «ayer a las 8:12», «el 14 de noviembre a las 8:12»
 *   or «el 14 de noviembre de 2025 a las 8:12».
 */
export function whenText(moment: Date, now: Date, withSeconds = false): string {
  const at = atText(moment, withSeconds);
  switch (calendarDayOf(moment, now)) {
    case CalendarDay.Today:
      return at;
    case CalendarDay.Yesterday:
      return `ayer ${at}`;
    case CalendarDay.Earlier: {
      const date = moment.getFullYear() === now.getFullYear() ? DAY_OF_MONTH : DAY_OF_YEAR;
      return `el ${date.format(moment)} ${at}`;
    }
  }
}

/**
 * Says the title of a success, as the Figma's «Sincronizado a las 10:42».
 *
 * @param moment - When the last exchange succeeded, or undefined when the core did not say.
 * @param now - The present.
 * @returns The title, which names the day when the success was not today.
 */
export function synchronisedTitle(moment: Date | undefined, now: Date): string {
  return moment === undefined ? PILL.synchronised : `${PILL.synchronised} ${whenText(moment, now)}`;
}

/**
 * Says how long the computer has been offline, in the short form of the pill: «45 min», «1 h»
 * or «2 d». A shorter time says nothing, since the reminder of UC-02 E3 waits for an hour.
 *
 * @param seconds - The time offline.
 * @returns The phrase, or undefined for less than a minute.
 */
export function offlineText(seconds: number): string | undefined {
  if (seconds < 60) {
    return undefined;
  }
  if (seconds < 3600) {
    return `${String(Math.floor(seconds / 60))} min`;
  }
  return seconds < 86_400
    ? `${String(Math.floor(seconds / 3600))} h`
    : `${String(Math.floor(seconds / 86_400))} d`;
}

/**
 * Says how long the computer has been offline in the row «Sin conexión» of the dialog.
 *
 * @param offline - The time in the short form of `offlineText`, such as «1 h».
 * @returns The phrase, such as «desde hace 1 h».
 */
export function offlineForText(offline: string): string {
  return `desde hace ${offline}`;
}

/**
 * Says how much a first exchange downloads.
 *
 * @param amount - The size, in the unit the core gives.
 * @param unit - Megabytes or gigabytes.
 * @returns The size, such as «1,2 GB».
 */
export function volumeText(amount: number, unit: 'Megabyte' | 'Gigabyte'): string {
  const size = amount.toLocaleString('es', { maximumFractionDigits: 1 });
  return `${size} ${unit === 'Gigabyte' ? 'GB' : 'MB'}`;
}

/**
 * Says how long a first exchange takes, rounded up to the minute.
 *
 * @param seconds - The time the download takes at the speed PACHA measured.
 * @returns The phrase, such as «unos 3 minutos».
 */
export function takesText(seconds: number): string {
  if (seconds <= 60) {
    return 'menos de un minuto';
  }
  const minutes = Math.ceil(seconds / 60);
  return `unos ${String(minutes)} minutos`;
}
