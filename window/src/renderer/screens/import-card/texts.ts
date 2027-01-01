/**
 * The Spanish texts of the screen «Tarjetas y medios», where a coordinator imports a card.
 *
 * Screen texts live apart from the code, because the code is English and only these files hold
 * Spanish (C1 of D-1063). The texts follow the Figma frames of UC-14, in sentence case, with
 * numbers grouped by a no-break space as the frames write them («2 412»).
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  countLabel,
  dayLabel,
  filesLabel,
  hourLabel,
  momentLabel,
  secondsLabel,
  shareLabel,
  sizeLabel,
} from './format.ts';
import type { EntrySetProblem } from './before-copy.ts';
import { Recorder } from './import-flow.ts';

type Schemas = components['schemas'];

/** The texts of the page's header and of the three steps. */
export const PAGE = {
  title: 'Tarjetas y medios',
  description:
    'Las fotos y videos de cada tarjeta entran a PACHA en su despliegue y se agrupan en secuencias. Luego se respaldan y se libera espacio.',
  steps: ['Elegir la tarjeta', 'Revisar lo que leyó', 'Importar y verificar'],
  stepsName: 'Pasos de la importación',
  stepDone: 'hecho',
  noPerson:
    'PACHA aún no sabe quién usa esta computadora, así que no puede importar. Entra con tu cuenta y vuelve aquí.',
  noPersonTitle: 'Falta saber quién eres',
  background:
    'Puedes seguir trabajando: la copia continúa en segundo plano y te avisamos cuando termine.',
} as const;

/** The texts of step 1, where the coordinator gives the card. */
export const CHOOSE = {
  title: 'Elegir la tarjeta',
  subtitle: 'PACHA lee el principio de cada archivo; todavía no copia nada.',
  folder: 'Carpeta de la tarjeta',
  folderPlaceholder: 'E:\\DCIM\\ST03_R1',
  folderMissing: 'Escribe la carpeta de la tarjeta.',
  timeLapse: 'Son fotos de intervalo fijo',
  timeLapseNote: 'Cada foto va sola, sin agrupar en secuencias.',
  read: 'Leer la tarjeta',
  reading: 'Leyendo la tarjeta…',
} as const;

/**
 * The texts of the card «Origen y destino», which asks for the folder's station when its name
 * matches none (UC-14 main.1). The first sentence of the note is the one of the Figma frame
 * [887:116045].
 */
export const STATION = {
  title: 'Origen y destino',
  folder: 'Carpeta de la tarjeta',
  label: 'Estación',
  placeholder: 'Elige una estación',
  note: (folderName: string): string =>
    `El nombre de la carpeta no corresponde a ninguna estación por el patrón del proyecto. Elige la estación una vez: PACHA la recuerda para las próximas tarjetas cuya carpeta lleve el nombre «${folderName}».`,
  none: 'El nombre de la carpeta no corresponde a ninguna estación: PACHA todavía no tiene estaciones. Registra el despliegue de esta cámara y vuelve a leer la tarjeta.',
  confirm: 'Usar esta estación',
  saving: 'Guardando la estación…',
  back: 'Cambiar de carpeta',
} as const;

/** The texts of the card «Lo que PACHA leyó antes de copiar». */
export const READ = {
  eyebrow: (card: string, station: string): string => `Paso 2 · ${card} → ${station}`,
  title: 'Lo que PACHA leyó antes de copiar',
  subtitle:
    'Leyó el principio de cada archivo (fecha, hora y serie de la cámara); todavía no copió nada.',
  done: 'Terminado',
  files: 'Archivos',
  filesNote: (bytes: number): string => sizeLabel(bytes),
  period: 'Periodo',
  periodUntil: (last: string): string => `hasta ${momentLabel(last)}`,
  outside: 'Fuera del periodo',
  outsideNote: (count: number): string =>
    count === 0 ? 'ninguno, con hora comprobada' : 'con hora comprobada',
  already: 'Ya importados',
  alreadyNote: (count: number): string => (count === 0 ? 'ninguno' : 'se saltan al copiar'),
} as const;

/** The visit actions, as the screen names them in a sentence. */
const ACTION_NAMES: Readonly<Record<string, string>> = {
  placement: 'una instalación',
  revision: 'una revisión',
  retrieval: 'una recogida',
  swap: 'un cambio de cámara',
  relocation: 'una reubicación',
};

/** The visit actions, as a tile names them (Figma 791:106029). */
export const ACTION_TITLES: Readonly<Record<string, string>> = {
  placement: 'Instalación',
  revision: 'Revisión',
  retrieval: 'Recogida',
  swap: 'Cambio de cámara',
  relocation: 'Reubicación',
};

/** What step 2 says of the deployment when a visit other than its retrieval took the card (D-679). */
const VISIT_STATE: Readonly<Record<Schemas['DeploymentState'], string>> = {
  Active: 'sigue Activo al importar la tarjeta, y la próxima tarjeta se suma a él.',
  // The state alone does not say why it ended: a lost or stolen camera leaves no retrieval.
  Ended: 'sigue Terminado; pasa a Ingestado solo con la tarjeta de una recogida.',
  Ingested: 'ya está Ingestado y sigue así.',
  Archived: 'sigue Archivado.',
};

/** The texts of the card «Visita de la tarjeta». */
export const VISIT = {
  title: 'Visita de la tarjeta',
  found: (moment: string, action: string): string =>
    `La tarjeta salió en la visita del ${dayLabel(moment)}: ${ACTION_NAMES[action] ?? action}.`,
  ingested: (station: string): string => `${station} queda Ingestado al importar la tarjeta.`,
  stays: (station: string, state: Schemas['DeploymentState']): string =>
    `${station} ${VISIT_STATE[state]}`,
  how: (station: string, first: string): string =>
    `PACHA encontró la visita así: en la estación de su carpeta (${station}), la primera visita después de su primera foto que sacó una tarjeta (primera foto: ${momentLabel(first)}).`,
  others: 'Visitas que sacaron una tarjeta',
  tile: (moment: string): string => dayLabel(moment),
  action: (action: string): string => `${ACTION_TITLES[action] ?? action}: sacó una tarjeta`,
  choose: 'Elegir esta visita',
  chosen: 'Visita elegida',
} as const;

/** The texts of the card «Secuencias según el intervalo». */
export const INTERVAL = {
  title: 'Secuencias según el intervalo',
  method:
    'La línea dice cuántas secuencias salen de esta tarjeta si PACHA une las fotos tomadas a menos de ese intervalo una de otra.',
  field: 'Intervalo de agrupación (segundos)',
  invalid: 'El intervalo debe ser mayor que 0 segundos.',
  above: (limit: number): string =>
    `El intervalo debe ser mayor que ${limit === 0 ? '0 segundos' : secondsLabel(limit)}.`,
  another: 'Escribe otro valor, como 30.',
  unread:
    'PACHA todavía no ha leído la tarjeta con este intervalo. Presiona Enter en el campo para leerla.',
  reading: 'PACHA está leyendo la tarjeta.',
  countTail: (seconds: number): string => `secuencias con ${secondsLabel(seconds)}`,
  suggests: 'PACHA sugiere',
  suggestion: (seconds: number, sequences: number): string =>
    `${secondsLabel(seconds)} · ${countLabel(sequences)} secuencias`,
  stretch: (from: number, to: number, seconds: number): string =>
    `Entre ${secondsLabel(from)} y ${secondsLabel(to)} el número de secuencias no cambia: es el tramo plano más ancho, y ${secondsLabel(seconds)} queda dentro.`,
  apply: (seconds: number): string => `Usar ${secondsLabel(seconds)}`,
  axis: 'intervalo de agrupación (escala logarítmica)',
  flat: 'tramo plano más ancho',
  suggested: (seconds: number): string => `sugerido ${secondsLabel(seconds)}`,
  chosenPoint: (seconds: number, sequences: number): string =>
    `${secondsLabel(seconds)} · ${countLabel(sequences)}`,
  chartName: (seconds: number, sequences: number): string =>
    `Gráfica de secuencias según el intervalo: ${countLabel(sequences)} secuencias con ${secondsLabel(seconds)}.`,
  timeLapseTitle: 'Fotos de intervalo fijo',
  timeLapse: (photos: number): string =>
    `Cada una de las ${countLabel(photos)} fotos es una secuencia propia, sin agrupar con otras.`,
} as const;

/** The texts of the card of files outside the deployment's period (UC-14 E2). */
export const OUTSIDE = {
  title: (count: number): string =>
    `${countLabel(count)} archivos fuera del periodo, con hora comprobada`,
  subtitle: 'Son de las primeras fotos de la tarjeta, cuya hora es correcta.',
  span: (first: string, last: string): string =>
    `Del ${momentLabel(first)} al ${momentLabel(last)}.`,
  question: '¿A qué despliegue pertenecen?',
  here: 'Este despliegue (corregir sus fechas)',
  other: 'Otro despliegue',
  otherField: 'Despliegue',
  otherPlaceholder: 'Elige el despliegue',
  otherChosen: 'Se importan en el despliegue elegido.',
  noOther: 'No hay otro despliegue en PACHA.',
  hereChosen:
    'Se importan en este despliegue. Corrige luego sus fechas en «Campañas y despliegues».',
  note: 'Una foto posterior con hora sin comprobar es una duda de reloj, no un archivo fuera del periodo.',
} as const;

/** How the screen names the source of each control photo. */
const SOURCE_NAMES: Readonly<Record<string, string>> = {
  VisitEntry: 'del registro de la visita',
  MarkedCameraSetup: 'marcada como instalación de cámara',
  PickedFromCard: 'elegida en la tarjeta',
  ArrivalPhoto: 'foto de llegada',
};

/** The texts of the card «Falló el reloj de la cámara» (UC-14 E4). */
export const CLOCK = {
  title: 'Falló el reloj de la cámara',
  subtitle:
    'PACHA corrige la hora solo aquí, al importar, con las fotos de control de la instalación, de cada revisión y de la recogida.',
  where: 'Dónde salta la hora',
  stretchName: (index: number): string => `Tramo ${String(index)}`,
  stretchFiles: (count: number): string => `${countLabel(count)} archivos`,
  jump: (files: number, first: string): string =>
    `Después de ${countLabel(files)} archivos, la hora salta a ${momentLabel(first)}.`,
  leaves:
    'Desde ese archivo las horas salen del periodo del despliegue, pero no están comprobadas: no cuentan como «fuera del periodo» hasta que las corrijas.',
  photos: 'Fotos de control',
  photo: 'Foto de control',
  source: (source: string): string => SOURCE_NAMES[source] ?? source,
  shown: 'Hora de la cámara',
  real: 'Hora real (formulario de campo)',
  unknown: 'No se sabe',
  correct: 'Corregir las horas',
  corrected: 'Horas corregidas con las fotos de control. Revisa el periodo y las secuencias.',
  pending: 'Antes de importar, decide arriba la corrección de la hora.',
} as const;

/** The texts of the card «Confirmar la importación». */
export const CONFIRM = {
  title: 'Confirmar la importación',
  summary: (files: number, sequences: number): string => {
    const checked = files === 1 ? 'lo comprueba' : 'comprueba cada uno';
    const made = sequences === 1 ? '1 secuencia' : `${countLabel(sequences)} secuencias`;
    return `PACHA copia ${filesLabel(files)}, ${checked} con su huella y arma ${made}.`;
  },
  summaryTimeLapse: (files: number): string =>
    files === 1
      ? 'PACHA copia 1 archivo y lo comprueba con su huella; cada foto es una secuencia.'
      : `PACHA copia ${countLabel(files)} archivos y comprueba cada uno con su huella; cada foto es una secuencia.`,
  // A card given again copies no file that PACHA already holds (UC-14 V1.2 and V1.3).
  summaryAgain: (files: number): string =>
    files === 1
      ? 'PACHA copia 1 archivo que falta o falló, lo comprueba con su huella y no duplica ningún registro.'
      : `PACHA copia ${countLabel(files)} archivos que faltan o fallaron, comprueba cada uno con su huella y no duplica ningún registro.`,
  // Frame 237:35090 says «Todo está registrado» of the same case (UC-14 V2).
  allRecorded:
    'Todos los archivos de esta tarjeta ya están registrados, así que no hay nada que copiar.',
  allLeftOut: 'Dejaste fuera los archivos que quedaban por copiar, así que PACHA no copia ninguno.',
  outsideFirst:
    'Antes de importar, di arriba a qué despliegue pertenecen los archivos fuera del periodo.',
  withoutTimeFirst:
    'Antes de importar, di arriba qué hace PACHA con los archivos sin hora legible.',
  otherCameraFirst: 'Antes de importar, di arriba a qué despliegue van las fotos de otra cámara.',
  otherDeploymentFirst:
    'Antes de importar, deja fuera arriba las fotos ya registradas en otro despliegue.',
  arrivalFirst: 'Antes de importar, responde arriba si la foto muestra al equipo llegando.',
  import: 'Importar y verificar',
  cancel: 'Cancelar la importación',
  back: 'Volver al paso 1',
} as const;

/** The texts of step 3 while the card copies. */
export const COPY = {
  title: (card: string): string => `Importando ${card}`,
  subtitle: 'Cada archivo se comprueba con su huella.',
  card: 'Copiado y verificado',
  copy: 'Copiar a esta computadora',
  verify: 'Verificar huellas',
  group: 'Armar secuencias',
  ready: 'listo',
  waiting: 'en espera',
  resume: 'Si se desconecta el disco, PACHA guarda lo copiado y sigue donde quedó.',
  cancel: 'Cancelar la importación',
} as const;

/** The texts of step 3 once the card is imported. */
export const RESULT = {
  title: (card: string): string => `Tarjeta ${card} importada`,
  subtitle: (copied: number, leftOut: number): string => {
    const files =
      copied === 1
        ? '1 archivo copiado y verificado'
        : `${countLabel(copied)} archivos copiados y verificados`;
    if (leftOut === 0) {
      return `${files}.`;
    }
    const out = leftOut === 1 ? '1 dejado fuera' : `${countLabel(leftOut)} dejados fuera`;
    return `${files} · ${out}.`;
  },
  card: 'Resultado de la importación',
  cardSubtitle: (card: string, media: number, sequences: number): string =>
    `${card} · ${countLabel(media)} medios · ${countLabel(sequences)} secuencias`,
  deployment: 'Despliegue',
  states: {
    Active: 'Activo',
    Ended: 'Terminado',
    Ingested: 'Ingestado',
    Archived: 'Archivado',
  } satisfies Record<Schemas['DeploymentState'], string>,
  retrieval: 'La visita de la tarjeta es una recogida.',
  revision: 'La visita de la tarjeta es una revisión.',
  night: 'Medios de noche',
  nightShare: (share: number, station: string): string =>
    `${shareLabel(share)}. PACHA mide su parte desde la posición generalizada de ${station} y su franja de altura de 500 m: la misma cifra para todos.`,
  gps: 'Coordenadas GPS',
  gpsNote:
    'De los archivos que las llevan, el original va solo a la carpeta de la coordinación; la copia sin etiquetas, a la compartida.',
  unverified: (count: number): string => `${countLabel(count)} archivos sin verificar`,
  unverifiedNote:
    'PACHA los marcó sin verificar y no borró nada; importar otra vez la tarjeta los copia de nuevo.',
  unreadable: (count: number): string =>
    count === 1 ? '1 archivo que no se puede leer' : `${filesLabel(count)} que no se pueden leer`,
  unreadableNote: (count: number): string =>
    count === 1
      ? 'PACHA lo guarda como medio del despliegue, marcado ilegible, y no lo pone en ningún lote hasta que un lector lo abra.'
      : 'PACHA los guarda como medios del despliegue, marcados ilegibles, y no los pone en ningún lote hasta que un lector los abra.',
  timestamps: (count: number): string => `${countLabel(count)} archivos con problemas de hora`,
  leftOut: (count: number): string => `${countLabel(count)} archivos dejados fuera`,
  models: 'Los modelos clasifican las secuencias en esta computadora',
  // A repeated import gives the count beside the changed sequences, so this card gives none.
  modelsAgain: 'Los modelos vuelven a clasificar las secuencias que cambiaron',
  modelsAgainSubtitle: 'En esta computadora.',
  modelsSubtitle: (sequences: number): string =>
    `${countLabel(sequences)} secuencias. Puedes seguir la tarea y cancelarla.`,
  untested: 'sin probar',
  untestedNote:
    'PACHA marca así un modelo público que nadie probó con las fotos respondidas de la organización.',
  another: 'Importar otra tarjeta',
} as const;

/** How the screen names each reason why a file is unreadable. */
export const UNREADABLE_REASONS: Readonly<Record<string, string>> = {
  EndsBeforeLastFrame: 'el video termina antes de su último cuadro',
  FormatNotRead: 'ningún lector abre su formato',
  SoundOnly: 'solo tiene sonido',
};

/** How the screen names each timestamp issue. */
export const TIMESTAMP_ISSUES: Readonly<Record<string, string>> = {
  ClockDisagreesWithStills: 'su reloj no coincide con las fotos',
  NoReadableTime: 'sin hora legible',
  TimeUnrecoverable: 'hora no recuperable',
};

// Joins names as a Spanish sentence writes them.
const listed = (names: readonly string[]): string => new Intl.ListFormat('es').format(names);

// No added file joins two sequences into one (UC-14 V1.3).
const UNJOINED = 'PACHA no une ninguna secuencia con otra.';

/** The texts of a card that PACHA already holds, given again (UC-14 V1). */
export const AGAIN = {
  card: 'Archivos que fallaron o faltan',
  cardSubtitle: (card: string, files: number): string => `${card} · ${filesLabel(files)}`,
  failed: 'Fallaron su verificación',
  never: 'Nunca se copiaron',
  title: (card: string): string => `Tarjeta ${card} importada otra vez`,
  subtitle: (replaced: number, added: number): string =>
    `${filesLabel(replaced)} ${replaced === 1 ? 'reemplazado' : 'reemplazados'} y ${countLabel(added)} ${added === 1 ? 'añadido' : 'añadidos'}; ningún registro se duplicó.`,
  sequences: 'Secuencias que cambiaron',
  modelsAgain: (sequences: number): string =>
    sequences === 1
      ? 'Los modelos vuelven a clasificar 1 secuencia'
      : `Los modelos vuelven a clasificar ${countLabel(sequences)} secuencias`,
  counts: (changed: number, made: number): string => {
    const gained =
      changed === 1
        ? '1 secuencia ganó o cambió fotos'
        : `${countLabel(changed)} secuencias ganaron o cambiaron fotos`;
    if (made === 0) {
      return `${gained}. ${UNJOINED}`;
    }
    if (changed === 0) {
      const opened =
        made === 1 ? '1 secuencia es nueva' : `${countLabel(made)} secuencias son nuevas`;
      return `${opened}. ${UNJOINED}`;
    }
    return `${gained} y ${made === 1 ? '1 es nueva' : `${countLabel(made)} son nuevas`}. ${UNJOINED}`;
  },
  answered: (count: number, authors: string): string =>
    `${count === 1 ? 'La que tiene respuestas pasa' : `Las ${countLabel(count)} que tienen respuestas pasan`} a las personas expertas, o a la lista «necesita otro experto o un especialista» si la organización no tiene ninguna. PACHA avisa a ${authors} y a la coordinación.`,
  authorsUnknown: (count: number): string => (count === 1 ? 'quien respondió' : 'sus autores'),
  authors: (names: readonly string[]): string =>
    `${names.length === 1 ? 'quien respondió' : 'sus autores'} (${listed(names)})`,
  sequence: (number: number): string => `Secuencia ${countLabel(number)}`,
  made: 'nueva',
  changed: 'ganó o cambió fotos',
  withAnswers: 'con respuestas',
  unread: 'PACHA no pudo leer las secuencias que cambiaron.',
} as const;

/** The texts of a card that nobody will annotate, read with the models alone (UC-14 V13). */
export const MODELS_ONLY = {
  start: 'Analizar solo con los modelos',
  back: 'Volver al resultado',
  subtitle: 'Nadie la anotará: se analiza con las propuestas de los modelos.',
  level: 'Solo modelos',
  running: 'Los modelos clasifican la tarjeta',
  runningSubtitle: 'En esta computadora. Puedes seguir la tarea y cancelarla.',
  // No article before the count: the run after a second import covers only the new sequences.
  runningText: (models: readonly string[], sequences: number): string =>
    `${listed(models)} ${models.length === 1 ? 'clasifica' : 'clasifican'} ${sequences === 1 ? '1 secuencia' : `${countLabel(sequences)} secuencias`} de la tarjeta, solo con sus fotos y videos. La tarea sigue en la lista de trabajo en segundo plano.`,
  cancel: 'Cancelar la ejecución',
  cancelFailed: 'PACHA no pudo cancelar la ejecución. Vuelve a intentarlo.',
  later: 'Cuando termine',
  laterText:
    'PACHA muestra aquí lo que propusieron los modelos, sin que nadie lo revise. Aparta para una persona las etiquetas de las categorías que un modelo no automatiza, las secuencias donde el detector no encontró nada y las que no tienen resultado.',
  laterWarning:
    'Si cancelas la ejecución, no se escribe nada: las secuencias quedan sin resultado del modelo.',
  method: (models: readonly string[]): string =>
    `Estas etiquetas las ${models.length === 1 ? 'propuso' : 'propusieron'} ${listed(models)} solo a partir de las fotos y los videos. Nadie las revisó.`,
  cancelled: 'La ejecución se canceló y no escribió ningún resultado.',
  failed: 'La ejecución no terminó, así que puede faltar el resultado de algunas secuencias.',
  counted: 'Cuentan solas',
  noneCounted: 'Ninguna etiqueta cuenta sola.',
  apart: 'Para una persona',
  noneApart: 'Ninguna etiqueta queda aparte.',
  nothing: (count: number): string =>
    count === 1
      ? '1 secuencia donde el detector no encontró nada. PACHA nunca la cuenta como vacía.'
      : `${countLabel(count)} secuencias donde el detector no encontró nada. PACHA nunca las cuenta como vacías.`,
  nothingTitle: 'El detector no encontró nada',
  without: 'Sin resultado del modelo',
  withoutText: (count: number): string =>
    count === 1
      ? '1 secuencia sin resultado del modelo.'
      : `${countLabel(count)} secuencias sin resultado del modelo.`,
  species: 'Especie propuesta',
  model: 'Modelo',
  probability: 'Confianza',
  sequence: 'Secuencia',
  open: (number: number): string => `Ver la secuencia ${countLabel(number)}`,
  unknownModel: 'Modelo de la ejecución',
  unreadTask: 'PACHA no pudo leer cómo va la ejecución.',
  unread: 'PACHA no pudo leer lo que propusieron los modelos.',
} as const;

/** The texts of the cut copy (UC-14 E3). */
export const STOPPED = {
  title: (card: string): string => `Se cortó la copia de ${card}`,
  subtitle: 'El disco o la carpeta de origen dejó de responder. La importación falló.',
  card: 'Lo que llegó antes del corte',
  cardSubtitle: (card: string, arrived: number): string =>
    `${card} · ${countLabel(arrived)} archivos llegaron`,
  passed: 'pasaron su verificación',
  unchecked: 'llegaron sin verificar y quedan marcados así',
  missing: 'faltan',
  resume: (unchecked: number, missing: number): string =>
    `Si das la tarjeta otra vez, PACHA copia solo los ${countLabel(unchecked)} y los ${countLabel(missing)}.`,
  again: 'Volver a dar la tarjeta',
} as const;

// Names the files that a cancel removed, with their count when a reading of the copy gave one.
function removedLabel(copied: number | undefined): string {
  if (copied === undefined) {
    return 'los archivos copiados';
  }
  return copied === 1 ? 'el archivo copiado' : `los ${countLabel(copied)} archivos copiados`;
}

// Says what became of the new files of a cancelled repeated import. The count is what the card
// still holds of this import, or undefined when PACHA could not read it.
function newFilesLeft(added: number | undefined): string {
  if (added === undefined) {
    return 'PACHA no pudo comprobar si quedan archivos nuevos de esta vez.';
  }
  if (added === 0) {
    return 'La tarjeta no conserva ningún archivo nuevo de esta importación.';
  }
  return added === 1
    ? 'La tarjeta conserva 1 archivo nuevo, registrado durante esta importación.'
    : `La tarjeta conserva ${countLabel(added)} archivos nuevos, registrados durante esta importación.`;
}

// Says that the files of the earlier imports stay. A card that keeps new files was cancelled
// after all of them arrived, so PACHA had begun to copy failed files again, and they stay too.
function earlierFilesKept(added: number | undefined): string {
  const stay = 'Los archivos de las importaciones anteriores se quedan';
  return added !== undefined && added > 0
    ? `${stay}, también los que PACHA volvió a copiar ahora.`
    : `${stay}.`;
}

/** The texts of a card whose import was cancelled while it copied (UC-14 V15, 886:115989). */
export const CANCELLED = {
  title: (card: string): string => `Importación de ${card} cancelada`,
  subtitle: (copied: number | undefined, files: number): string =>
    copied === undefined
      ? 'Cancelada durante la copia.'
      : `Cancelada en el archivo ${countLabel(copied)} de ${countLabel(files)}.`,
  card: 'PACHA descartó la tarjeta entera',
  sharedCard: 'PACHA quitó lo que copió esta computadora',
  keptCard: 'PACHA conserva lo importado antes',
  cardSubtitle: (card: string, files: number): string => `${card} · ${filesLabel(files)}`,
  stage: 'Copiar a esta computadora',
  stageState: (copied: number): string => `cancelada en el archivo ${countLabel(copied)}`,
  removed: (copied: number | undefined): string =>
    `PACHA quitó ${removedLabel(copied)} y sus registros. De la tarjeta no llegó nada a la nube.`,
  next: (station: string): string =>
    `El despliegue de ${station} y sus visitas siguen como estaban. Si das la tarjeta otra vez, PACHA la copia desde el principio.`,
  sharedRemoved:
    'PACHA quitó los archivos que copió esta computadora y sus registros. Lo que otra computadora haya registrado de la tarjeta se queda.',
  keptRemoved: (added: number | undefined): string =>
    `${newFilesLeft(added)} ${earlierFilesKept(added)}`,
  keptNext: 'Si das la tarjeta otra vez, PACHA copia lo que falte o haya fallado.',
  again: 'Importar otra tarjeta',
} as const;

/** The texts shared by the cards of the files that an import sets apart. */
export const SET_APART = {
  more: (count: number): string => `y ${countLabel(count)} más`,
} as const;

/** The texts of the card of the files without a readable time (UC-14 E5, Figma 237:36392). */
export const WITHOUT_TIME = {
  title: 'Archivos sin hora legible',
  subtitle: (count: number, card: string): string => `${filesLabel(count)} de ${card}`,
  body: 'Con la fecha del archivo, se importan marcados con problemas de hora. Si los dejas fuera, se quedan en la tarjeta.',
  question: '¿Qué hace PACHA con ellos?',
  importThem: 'Importar con la fecha del archivo',
  leaveOut: 'Dejar fuera',
  importChosen:
    'PACHA los importa con la fecha que les da la computadora y los marca con problemas de hora.',
  leaveOutChosen:
    'PACHA los deja en la tarjeta, no registra ninguno y sigue con los demás. Salen en el resultado de la importación.',
} as const;

/** The texts of the card of the files of another camera (UC-14 E7, Figma 237:36826). */
export const OTHER_CAMERA = {
  title: 'Fotos de otra cámara',
  subtitle: (count: number): string =>
    `${filesLabel(count)} ${count === 1 ? 'lleva' : 'llevan'} el número de serie de otra cámara.`,
  method:
    'PACHA compara el número de serie que la cámara escribe en cada archivo con el de la cámara del despliegue.',
  question: '¿A qué despliegue pertenecen?',
  option: (station: string, moment: string): string =>
    `Otra cámara de ${station}, con la visita del ${dayLabel(moment)}`,
  placed: 'PACHA lee la tarjeta otra vez con estos archivos en ese despliegue.',
  nowhere:
    'Ninguna visita de esta tarjeta es de otra cámara, así que PACHA no tiene a qué despliegue llevarlos. Esta pantalla todavía no puede dejarlos fuera.',
} as const;

/** The texts of the card of two files with one name (UC-14 E10, Figma 237:37477). */
export const SAME_NAME = {
  title: 'Mismo nombre, distinto contenido',
  subtitle:
    'La cámara reinició su numeración. PACHA los distingue por su hora y su contenido, e importa todos.',
  file: (time: string | null, bytes: number): string =>
    `${time === null ? 'sin hora' : momentLabel(time)} · ${sizeLabel(bytes)}`,
} as const;

/** The texts of the card of the files already under another deployment (UC-14 E11, 237:37694). */
export const OTHER_DEPLOYMENT = {
  title: 'Fotos ya registradas en otro despliegue',
  subtitle: (count: number): string =>
    `PACHA ya guarda ${filesLabel(count)} de esta tarjeta en otro despliegue, con la misma huella.`,
  group: (count: number, code: string, survey: string | null): string =>
    survey === null
      ? `${filesLabel(count)} en ${code}`
      : `${filesLabel(count)} en ${code} · ${survey}`,
  leaveOut: 'Dejarlas fuera',
  leftOut: 'Se quedan en su despliegue y PACHA no las registra otra vez.',
} as const;

/** The texts of the question on an arrival photo (UC-14 E19; no frame draws it). */
export const ARRIVAL = {
  title: '¿Esta foto muestra al equipo llegando?',
  subtitle: (visit: string): string =>
    `La visita del ${dayLabel(visit)} no dice cómo estaba el reloj, y la hora de su foto de llegada se aleja de la hora de la visita más que la tolerancia.`,
  photo: 'Foto de llegada',
  camera: 'Hora de la cámara',
  visit: 'Hora de la visita',
  method:
    'Si dices que sí, PACHA la marca como instalación de cámara: su hora real es la de la visita, y la diferencia es el error del reloj al llegar. Con ese error corrige las horas.',
  yes: 'Sí, muestra la llegada',
  no: 'No',
} as const;

/**
 * How the screen names who recorded the files of another computer's import (UC-14 E16). The verb
 * comes without its pronoun, which follows the number of files.
 */
const RECORDERS: Readonly<Record<Recorder, { readonly verb: string; readonly name: string }>> = {
  [Recorder.Self]: { verb: 'registraste tú', name: 'Tú' },
  [Recorder.Other]: {
    verb: 'registró otra persona coordinadora',
    name: 'Otra persona coordinadora',
  },
  [Recorder.Several]: { verb: 'registraron varias personas', name: 'Varias personas' },
};

// The screen shows hours and minutes alone, so the files of one minute take one time: the first
// answers of a live copy often hold a single minute (UC-14 E16.1).
function recordedWhen(first: string, last: string): string {
  const [from, to] = [hourLabel(first), hourLabel(last)];
  return from === to ? `a las ${from}` : `entre las ${from} y las ${to}`;
}

/** The texts of the same card imported meanwhile from another computer (UC-14 E16, 886:117080). */
export const ELSEWHERE = {
  /** What a screen reader says when another computer's files first show; 886:117080's title. */
  announce: 'La misma tarjeta se importó desde otra computadora.',
  band: (
    count: number,
    total: number,
    card: string,
    who: Recorder,
    first: string,
    last: string,
  ): string => {
    const files =
      total === 1
        ? `El único archivo de ${card}`
        : `${countLabel(count)} de los ${countLabel(total)} archivos de ${card}`;
    const recorded = `ya ${count === 1 ? 'lo' : 'los'} ${RECORDERS[who].verb} desde otra computadora`;
    return `${files} ${recorded}, ${recordedWhen(first, last)}.`;
  },
  title: 'Archivos ya registrados',
  subtitle: 'Por su huella, con quién y cuándo',
  files: 'Archivos',
  filesValue: (count: number, total: number): string =>
    `${countLabel(count)} de ${countLabel(total)}`,
  who: 'Quién',
  whoValue: (who: Recorder): string => RECORDERS[who].name,
  from: 'Desde',
  fromValue: 'Otra computadora',
  when: 'Cuándo',
  whenValue: (first: string, last: string): string => {
    const when = recordedWhen(first, last);
    return `${when.charAt(0).toUpperCase()}${when.slice(1)}`;
  },
  how: 'Qué hace PACHA',
  howSubtitle: 'Ningún archivo se registra dos veces',
  howFingerprint:
    'PACHA los reconoce por su huella y no registra ninguno dos veces. Sigue con el resto.',
  howGroup:
    'La computadora que registre el último archivo de la tarjeta agrupa las secuencias una sola vez y pone en marcha los modelos.',
  howCancel:
    'Si la otra importación se cancela, esta computadora también copia los archivos que dejó.',
} as const;

/** The texts of a deployment deleted or changed while she imported (UC-14 E17, 886:117331). */
export const CHANGED = {
  title: (card: string): string => `Importando la tarjeta ${card}`,
  subtitle: 'El despliegue cambió mientras importabas.',
  deleted: (code: string, card: string): string =>
    `El despliegue ${code} está borrado: se borró desde otra computadora mientras importabas ${card}.`,
  dates: (code: string, start: string, end: string | null, card: string): string =>
    end === null
      ? `Las fechas del despliegue ${code} cambiaron desde otra computadora: ahora empieza el ${dayLabel(start)} y ya no contiene ${card}.`
      : `Las fechas del despliegue ${code} cambiaron desde otra computadora: ahora va del ${dayLabel(start)} al ${dayLabel(end)} y ya no contiene ${card}.`,
  card: 'Qué hacer con el despliegue',
  cardSubtitle: (code: string): string => `Despliegue ${code}`,
  restore: 'Restaurar el despliegue',
  another: 'Elegir otro despliegue',
  readAgain: 'Volver a leer la tarjeta',
  datesNote: 'Si corriges sus fechas en la gestión de despliegues, vuelve a leer la tarjeta.',
  note: 'Los archivos ya registrados van con el despliegue que restaures, corrijas o elijas.',
} as const;

/** What the screen says when the core refuses or does not answer. */
export const PROBLEMS = {
  unavailable: 'PACHA no responde en esta computadora. Espera un momento y vuelve a intentarlo.',
  cloud:
    'La nube no responde o todavía no confirma tu último cambio, así que PACHA no guardó nada. Vuelve a intentarlo en unos minutos.',
  storeClosed: 'La nube no admite escrituras o está llena.',
  notBuilt: 'Esta parte de PACHA todavía no está lista en esta versión.',
  role: 'Solo una persona coordinadora puede importar tarjetas.',
  unknown: 'PACHA no encuentra la carpeta, la estación o la visita de esta tarjeta.',
  alreadyRegistered: 'Una de las entradas ya está en PACHA. Revisa la propuesta.',
  input: 'PACHA no aceptó los datos de la importación. Revisa la carpeta y el intervalo.',
  fault: 'PACHA tuvo un fallo interno al leer la tarjeta. Vuelve a intentarlo.',
  noRoom: 'No hay espacio en esta computadora para la tarjeta: deben quedar 2 GB libres.',
  deploymentChanged:
    'El despliegue cambió en otra computadora mientras importabas: ya no contiene la tarjeta. Revisa sus fechas.',
  cancelFailed: 'PACHA no pudo cancelar la tarea. Vuelve a intentarlo.',
  restoreConflict:
    'PACHA no puede restaurar el despliegue: otro despliegue ocupa ahora sus fechas o su código. Resuelve el conflicto en la gestión de despliegues.',
} as const;

/** The texts of the states that stop the import before anything is copied (UC-14 V2, E8, E14, E18). */
export const BEFORE = {
  understood: 'Entendido',
  backToStart: 'Volver al paso 1',
  alreadyTitle: 'La tarjeta ya estaba importada',
  already: (count: number): string =>
    `Todo está registrado: ${filesLabel(count)}. No hay nada que importar.`,
  noSpaceTitle: (card: string): string => `No hay espacio para ${card}`,
  failed: 'La importación falló.',
  noSpace: (card: string, size: string, free: string, minimum: string): string =>
    `${card} pesa ${size} y tu computadora tiene ${free} libres. PACHA no copia si quedarían menos de ${minimum} libres. La importación falló.`,
  space: 'Espacio en esta computadora',
  spaceWhen: (card: string): string => `Antes de copiar ${card}`,
  cardSize: 'pesa la tarjeta',
  freeSpace: 'libres en tu computadora',
  minimumSpace: 'deben quedar libres después de copiar',
  freeAndRetry: 'Libera espacio e importa la tarjeta más tarde.',
  storageTitle: {
    FoldersNotShared: 'El almacenamiento rechaza el acceso',
    SignInExpired: 'Tu sesión en el almacenamiento venció',
    StorageUnreachable: 'PACHA no puede llegar al almacenamiento',
  },
  storage: {
    FoldersNotShared:
      'Las carpetas no están compartidas con tu cuenta. Pide que te las compartan y vuelve a elegir la carpeta.',
    SignInExpired: 'Vuelve a iniciar sesión y elige la carpeta otra vez.',
    StorageUnreachable: 'Vuelve a intentarlo más tarde.',
  },
  unreadableTitle: (card: string): string => `Importar la tarjeta ${card}`,
  unreadableSubtitle: 'PACHA no puede leer la tarjeta.',
  read: 'Lo que PACHA leyó',
  nothingCopied: 'Nada se ha copiado',
  unreadable: (card: string): string =>
    `No se puede leer la tarjeta ${card}. Prueba con otro lector.`,
  lost: (card: string): string => `PACHA no encuentra la tarjeta ${card}. Prueba con otro lector.`,
  endWithoutMedia:
    'Si ningún lector la lee, termina el despliegue sin medios: sus noches quedan como trabajadas sin datos.',
  otherCards:
    'Si el despliegue tiene otras tarjetas, marca solo esta como perdida o ilegible; las otras conservan sus noches.',
} as const;

/** The texts of the card of a revision in the result (UC-14 V7). */
export const REVISION = {
  subtitle: (day: string, state: Schemas['DeploymentState']): string =>
    `Visita de revisión del ${day}: ${REVISION_STATE[state]}`,
  title: 'Tarjeta de una revisión',
  note: (state: Schemas['DeploymentState']): string => REVISION_NOTE[state],
} as const;

/** What the card of a revision says of the deployment that takes its files (D-679). */
const REVISION_NOTE: Readonly<Record<Schemas['DeploymentState'], string>> = {
  Active:
    'Se importa al despliegue Activo, que sigue grabando; si la tarjeta de la recogida entró antes, el despliegue ya está Ingestado y sigue así.',
  Ended:
    'Se importa al despliegue Terminado, que pasa a Ingestado solo si entra la tarjeta de una recogida.',
  Ingested:
    'Se importa al despliegue Ingestado: la tarjeta de la recogida entró antes, y el despliegue sigue así.',
  Archived: 'Se importa al despliegue Archivado, que sigue así.',
};

/** What the result says of a deployment's state after a revision's card (D-679). */
const REVISION_STATE: Readonly<Record<Schemas['DeploymentState'], string>> = {
  Active: 'el despliegue sigue Activo y la próxima tarjeta se suma a él.',
  Ended: 'el despliegue sigue Terminado; pasa a Ingestado solo con la tarjeta de una recogida.',
  Ingested: 'el despliegue ya estaba Ingestado y sigue así.',
  Archived: 'el despliegue sigue Archivado.',
};

/** The texts of the deployment proposed from the field register (V11). */
export const VISITS = {
  title: (card: string): string => `Importar la tarjeta ${card}`,
  subtitle: 'Revisa lo que PACHA leyó antes de copiar nada.',
  cancel: 'Cancelar',
  proposed: 'Despliegue propuesto desde Epicollect',
  intro: (station: string): string =>
    `Ninguna visita de esta tarjeta en ${station} está en PACHA. PACHA propone el despliegue entero desde Epicollect.`,
  firstPhoto: 'Fecha y hora de la primera foto',
  firstPhotoNote:
    'PACHA no puede leer esa hora antes de registrar las visitas. Abre la primera foto en la carpeta de la tarjeta y copia su fecha y su hora.',
  propose: 'Proponer el despliegue',
  entry: (action: string, day: string, camera: string): string => `${action} · ${day} · ${camera}`,
  cameras: (cameras: readonly string[], station: string): string =>
    `${listed(cameras)} · ${station}`,
  cardVisit: (card: string): string => `visita de ${card}`,
  registered: 'Ya está en PACHA',
  remove: 'Quitar',
  removeName: (entry: string): string => `Quitar ${entry}`,
  addOther: 'Añadir otra entrada de esta estación',
  add: 'Añadir',
  addName: (entry: string): string => `Añadir ${entry}`,
  noOther: 'No hay más entradas de esta estación desde un año antes de la primera foto.',
  noTaking: (card: string): string =>
    `Ninguna entrada de la lista sacó ${card} después de su primera foto.`,
  cannotConfirm: {
    'two-cameras':
      'Quedan entradas de más de una cámara, y un despliegue tiene una sola. Quita las de la cámara que no corresponde.',
    'swap-or-relocation':
      'PACHA no registra desde aquí un cambio de cámara ni una reubicación. Quita esa entrada y regístrala después en «Campañas y despliegues».',
    'second-placement':
      'Hay una instalación después de otra visita, así que son dos despliegues. Deja las entradas de uno solo.',
    'after-retrieval':
      'Hay una visita después de la recogida, así que son dos despliegues. Deja las entradas de uno solo.',
    'no-placement':
      'Falta la instalación, con la que empieza el despliegue. Añádela desde las otras entradas de esta estación. Si no está ahí, registra el despliegue en «Campañas y despliegues».',
    'partly-registered':
      'La instalación de este despliegue ya está en PACHA. Registra las visitas que faltan en «Campañas y despliegues».',
  } satisfies Record<EntrySetProblem, string>,
  filtered: 'La lista de entradas se filtra por estación y fechas.',
  noEntries: 'Epicollect no tiene entradas para esa fecha en esta estación.',
  byHand:
    'Si Epicollect no tiene entradas, registra el despliegue y sus visitas en «Campañas y despliegues».',
  others: 'Las demás tarjetas de este despliegue encuentran sus visitas solas.',
  confirm: 'Confirmar el despliegue',
} as const;
