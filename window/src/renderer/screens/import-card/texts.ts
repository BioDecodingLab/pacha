/**
 * The Spanish texts of the screen «Tarjetas y medios», where a coordinator imports a card.
 *
 * Screen texts live apart from the code, because the code is English and only these files hold
 * Spanish (C1 of D-1063). The texts follow the Figma frames of UC-14, in sentence case, with
 * numbers grouped by a no-break space as the frames write them («2 412»).
 */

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
import { Recorder } from './import-flow.ts';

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
const ACTION_TITLES: Readonly<Record<string, string>> = {
  placement: 'Instalación',
  revision: 'Revisión',
  retrieval: 'Recogida',
  swap: 'Cambio de cámara',
  relocation: 'Reubicación',
};

/** The texts of the card «Visita de la tarjeta». */
export const VISIT = {
  title: 'Visita de la tarjeta',
  found: (moment: string, action: string): string =>
    `La tarjeta salió en la visita del ${dayLabel(moment)}: ${ACTION_NAMES[action] ?? action}.`,
  ingested: (station: string): string => `${station} queda Ingestado al importar la tarjeta.`,
  active: (station: string): string =>
    `${station} sigue Activo al importar la tarjeta, y la próxima tarjeta se suma a él.`,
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
  invalid: 'El intervalo debe ser de más de 0 segundos.',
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
  summary: (files: number, sequences: number): string =>
    `PACHA copia ${countLabel(files)} archivos, comprueba cada uno con su huella y arma ${countLabel(sequences)} secuencias.`,
  summaryTimeLapse: (files: number): string =>
    `PACHA copia ${countLabel(files)} archivos y comprueba cada uno con su huella; cada foto es una secuencia.`,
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
  subtitle: (copied: number, leftOut: number): string =>
    leftOut === 0
      ? `${countLabel(copied)} archivos copiados y verificados.`
      : `${countLabel(copied)} archivos copiados y verificados · ${countLabel(leftOut)} dejados fuera.`,
  card: 'Resultado de la importación',
  cardSubtitle: (card: string, media: number, sequences: number): string =>
    `${card} · ${countLabel(media)} medios · ${countLabel(sequences)} secuencias`,
  deployment: 'Despliegue',
  ingested: 'Ingestado',
  active: 'Activo',
  retrieval: 'la visita de la tarjeta es una recogida',
  revision: 'la visita de la tarjeta es una revisión',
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

/** The texts of the cut copy (UC-14 E3) and of a cancelled import. */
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
  cancelled: (card: string): string =>
    `Importación de ${card} cancelada: PACHA descartó la tarjeta entera y nada llegó a la nube.`,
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
  input: 'PACHA no aceptó los datos de la importación. Revisa la carpeta y el intervalo.',
  fault: 'PACHA tuvo un fallo interno al leer la tarjeta. Vuelve a intentarlo.',
  noRoom: 'No hay espacio en esta computadora para la tarjeta: deben quedar 2 GB libres.',
  deploymentChanged:
    'El despliegue cambió en otra computadora mientras importabas: ya no contiene la tarjeta. Revisa sus fechas.',
  cancelFailed: 'PACHA no pudo cancelar la tarea. Vuelve a intentarlo.',
  restoreConflict:
    'PACHA no puede restaurar el despliegue: otro despliegue ocupa ahora sus fechas o su código. Resuelve el conflicto en la gestión de despliegues.',
} as const;
