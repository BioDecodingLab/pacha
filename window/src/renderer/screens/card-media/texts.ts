/**
 * The Spanish texts of the screen «Tarjetas y medios» beyond the import of one card: the imports
 * done, the media of one card, the move of media, the archive of many cards and the sweep of
 * blanks (UC-14 V3, V9 and V12, UC-16 V7). One file holds them, as section 3 of the coding rules
 * asks, so a wording changes in one place.
 */

import type { components } from '../../../shared/api/schema.ts';
import { countLabel, filesLabel, shareLabel } from '../import-card/format.ts';

type WaitingReason = components['schemas']['WaitingReason'];
type DeploymentState = components['schemas']['DeploymentState'];

const DEPLOYMENT_STATES: Readonly<Record<DeploymentState, string>> = {
  Active: 'activo',
  Ended: 'terminado',
  Ingested: 'ingestado',
  Archived: 'archivado',
};

/** The tabs of the screen and the name of the group they form. */
export const TAB_TEXTS = {
  group: 'Qué hacer con las tarjetas',
  card: 'Una tarjeta',
  archive: 'Un archivo de muchas tarjetas',
  done: 'Importaciones hechas',
  blanks: 'Repaso de vacías',
} as const;

/** Why a call to the core failed, in words a coordinator can act on. */
export const FAILURE_TEXTS = {
  noCore: 'PACHA no está en marcha. Vuelve a intentarlo.',
  notSent: 'La ventana no pudo enviar el pedido a PACHA.',
  role: 'Tu rol no permite este acto.',
  unknown: 'PACHA ya no encuentra lo que pediste. Vuelve a abrir la pantalla.',
  conflict: 'Una condición impide este acto. Vuelve a abrir la pantalla y revisa los datos.',
  invalid: 'Alguno de los datos no sirve. Revísalos.',
  notBuilt: 'Esta función todavía no está construida.',
  unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentarlo en unos minutos.',
  cloud: 'La nube no admite escrituras o está llena.',
  fault: 'PACHA falló al hacerlo. Vuelve a intentarlo.',
  retry: 'Volver a intentar',
  loading: 'Leyendo…',
} as const;

/** The list of the imports done. */
export const DONE_TEXTS = {
  title: 'Importaciones hechas',
  description: 'Las tarjetas que ya entraron a PACHA, por campaña.',
  survey: 'Campaña',
  noSurveys: 'Todavía no hay campañas',
  noSurveysText: 'Registra una campaña en «Campañas y despliegues» para ver sus tarjetas.',
  empty: 'Ninguna tarjeta de esta campaña se importó todavía.',
  deployment: 'Despliegue',
  imported: 'Importada',
  period: 'Fechas de la tarjeta',
  sequences: 'Secuencias',
  unverified: 'Sin verificar',
  actions: 'Acciones',
  open: 'Ver medios',
  openName: (station: string, imported: string): string =>
    `Ver medios de la tarjeta de ${station} importada el ${imported}`,
  unknownStation: 'estación sin código',
  deploymentLabel: (station: string, period: string): string => `${station} · ${period}`,
  periodLabel: (from: string, to: string): string => `${from} – ${to}`,
  since: (from: string): string => `desde el ${from}`,
} as const;

/** The media of one card (Figma frame 137:13475). */
export const CARD_TEXTS = {
  title: (station: string): string => `Tarjeta de ${station}`,
  summary: (files: number, sequences: number, from: string, to: string): string =>
    `${filesLabel(files)} en ${countLabel(sequences)} ${sequences === 1 ? 'secuencia' : 'secuencias'}. La cámara los fechó del ${from} al ${to}.`,
  empty: 'PACHA no tiene medios de esta tarjeta.',
  unverified: (count: number): string =>
    `${filesLabel(count)} sin verificar: su copia no coincide con la huella del origen.`,
  clock: (deployment: string): string =>
    `Las fechas no caben en el despliegue ${deployment}. Corrige la hora con la foto de control antes de anotar.`,
  back: 'Volver a tarjetas',
  moveAll: 'Mover medios',
  size: 'Tamaño de las miniaturas',
  day: (day: string): string => `${day}, según la cámara`,
  noTime: 'Sin hora legible',
  still: 'Foto',
  clip: 'Video',
  mediumLabel: (kind: string, time: string): string => `${kind} ${time}`,
  select: (label: string): string => `Seleccionar ${label}`,
  look: (label: string): string => `Ver ${label}`,
  opening: 'Abriendo…',
  failed: 'PACHA no pudo abrir este archivo.',
  more: 'Mostrar más secuencias',
  shown: (shown: number, total: number): string =>
    `${countLabel(shown)} de ${countLabel(total)} secuencias a la vista`,
  detail: 'Detalle del medio',
  time: 'Hora',
  timeValue: (day: string, time: string): string => `${day}, ${time} (cámara)`,
  sequence: 'Secuencia',
  deployment: 'Despliegue',
  state: 'Estado',
  duration: 'Duración',
  here: 'En esta computadora',
  statuses: {
    NotOnThisComputer: 'No está en esta computadora',
    Missing: 'Falta en la nube',
    Damaged: 'Dañado',
    InRecycleBin: 'En «Papelera»',
    Erased: 'Borrado',
  },
  inSequence: (stills: number, clips: number): string => {
    const photos = `${countLabel(stills)} ${stills === 1 ? 'foto' : 'fotos'}`;
    const videos = `${countLabel(clips)} ${clips === 1 ? 'video' : 'videos'}`;
    return clips === 0 ? photos : stills === 0 ? videos : `${photos} y ${videos}`;
  },
  actions: 'Medios seleccionados',
  selected: (count: number): string =>
    `${countLabel(count)} ${count === 1 ? 'seleccionado' : 'seleccionados'}`,
  move: 'Mover a otro despliegue',
  clear: 'Quitar la selección',
  away: (station: string): string => `Ahora en ${station}`,
} as const;

/** The dialog that moves media to another deployment (Figma frame 791:106769). */
export const MOVE_TEXTS = {
  title: 'Mover medios a otro despliegue',
  description: (station: string, files: number): string =>
    `Tarjeta de ${station} · ${filesLabel(files)}`,
  which: 'Qué medios',
  whole: (files: number): string => `Toda la tarjeta (${filesLabel(files)})`,
  chosen: (files: number): string => `Los seleccionados (${filesLabel(files)})`,
  target: 'A qué despliegue pertenecen',
  targetPlaceholder: 'Elige un despliegue',
  noTarget: 'No hay otro despliegue al que moverlos.',
  what: 'Qué pasa al mover',
  regroups: [
    'Nadie respondió estas secuencias y ningún lote abierto las tiene.',
    'PACHA las reagrupa en los dos despliegues y los modelos las vuelven a clasificar.',
  ],
  held: (answered: number): string =>
    `Las secuencias respondidas o en un lote abierto se mueven enteras, con sus respuestas, y no se reagrupan (${countLabel(answered)} ${answered === 1 ? 'está respondida' : 'están respondidas'}).`,
  others: 'PACHA reagrupa las demás secuencias en los dos despliegues.',
  openBatches: (count: number): string =>
    `${countLabel(count)} ${count === 1 ? 'secuencia se queda en su lote abierto' : 'secuencias se quedan en su lote abierto'}.`,
  versions:
    'Una versión de un conjunto de datos que ya las incluye las conserva como estaban. PACHA la marca, y marca sus evaluaciones.',
  figures: 'PACHA recalcula las cifras de los dos despliegues.',
  cardGoes: 'Como se mueven todos los medios de la tarjeta, la tarjeta pasa con ellos.',
  sensitive:
    'Si una respuesta o una propuesta nombra una especie sensible, la estación de destino queda protegida antes de mover.',
  move: 'Mover',
  cancel: 'Cancelar',
  reading: 'PACHA calcula qué cambia…',
  resultUnread: 'Los medios se movieron, pero PACHA no pudo leer el resultado.',
} as const;

/** What the card view says after a move. */
export const MOVED_TEXTS = {
  done: (count: number, station: string): string =>
    `Se ${count === 1 ? 'movió' : 'movieron'} ${countLabel(count)} ${count === 1 ? 'medio' : 'medios'} a ${station}.`,
  figures: (
    station: string,
    sequences: number,
    media: number,
    night: number,
    state: DeploymentState,
  ): string =>
    `${station} queda ${DEPLOYMENT_STATES[state]}, con ${countLabel(sequences)} ${sequences === 1 ? 'secuencia' : 'secuencias'} y ${countLabel(media)} ${media === 1 ? 'medio' : 'medios'}, el ${shareLabel(night)} de noche.`,
  cardMoved: (station: string): string => `La tarjeta pasó al despliegue de ${station}.`,
  protected: (station: string): string =>
    `La estación ${station} quedó protegida: una especie sensible está en las secuencias movidas.`,
  marked: (versions: number, media: number, evaluations: number): string =>
    `PACHA marcó ${countLabel(versions)} ${versions === 1 ? 'versión' : 'versiones'} de conjuntos de datos y ${countLabel(evaluations)} ${evaluations === 1 ? 'evaluación' : 'evaluaciones'}, con ${countLabel(media)} ${media === 1 ? 'medio que ahora está' : 'medios que ahora están'} en otra estación.`,
} as const;

/** The archive of many cards (Figma frame 791:106368). */
export const ARCHIVE_TEXTS = {
  intro:
    'Un archivo ordenado como Campaña → Localidad → Cámara → Revisión. PACHA lo copia, nunca lo mueve: las carpetas de origen quedan como estaban.',
  sourceTitle: 'Elegir el origen',
  folder: 'Carpeta de arriba',
  folderHint: 'Una carpeta de esta computadora, como D:\\Monitoreo 2025.',
  folderMissing: 'Escribe la carpeta del archivo.',
  pattern: 'Cómo se llaman las carpetas de tarjeta',
  patternHint: 'Usa {station} para la estación y {revision} para la revisión.',
  defaultPattern: '{station}_R{revision}',
  patternProblem: 'El nombre debe marcar {station} una vez y {revision} a lo sumo una vez.',
  read: 'Leer el árbol de carpetas',
  reading: 'Leyendo nombres, tamaños y huellas, sin descargar las fotos.',
  proposalTitle: 'Un despliegue por estación y periodo',
  proposalText:
    'PACHA emparejó cada estación con el registro por su nombre. Confirma cada propuesta.',
  station: 'Estación',
  cards: 'Tarjetas',
  files: 'Archivos',
  deployment: 'Despliegue propuesto',
  survey: 'Campaña',
  confirm: 'Confirmar',
  confirmName: (deployment: string): string => `Confirmar el despliegue ${deployment}`,
  surveyName: (deployment: string): string => `Campaña del despliegue ${deployment}`,
  noSurvey: 'Sin campaña',
  folderSays: (name: string): string => `La carpeta dice «${name}».`,
  registerSays: (name: string): string => `El registro dice «${name}».`,
  unknownStation: 'Estación sin código',
  notYet: 'Sin despliegue en PACHA',
  nothing:
    'PACHA no encontró tarjetas nuevas en esa carpeta. Revisa la ruta: las ya importadas no aparecen.',
  surveysUnread: (reason: string): string =>
    `PACHA no pudo leer las campañas, así que todavía no puede importar. ${reason}`,
  propose: 'Proponer desde Epicollect',
  proposeName: (station: string): string => `Proponer desde Epicollect el despliegue de ${station}`,
  entriesTitle: (station: string): string => `Visitas de ${station} en Epicollect`,
  entriesText: (day: string): string =>
    `PACHA marcó las visitas en torno a la primera foto de la tarjeta, del ${day}. Quita las que no son del despliegue o agrega otras, y regístralo.`,
  noEntries:
    'Epicollect no tiene visitas sin registrar de esta estación en esas fechas. Amplíalas o regístralas a mano en «Campañas y despliegues».',
  from: 'Desde',
  until: 'Hasta',
  search: 'Buscar visitas',
  register: 'Registrar el despliegue',
  entryName: (action: string, day: string, camera: string): string =>
    `${action} del ${day}, cámara ${camera}`,
  actions: {
    placement: 'Instalación',
    revision: 'Revisión',
    retrieval: 'Retiro',
    swap: 'Cambio de cámara',
    relocation: 'Reubicación',
  },
  withoutVisit: 'Tarjetas sin visita',
  withoutVisitName: (card: string): string => `Proponer desde Epicollect la visita de ${card}`,
  unmatched: 'Carpetas que no pudo emparejar',
  unmatchedText: 'Di a qué estación corresponde cada carpeta, o déjala fuera: no se importa.',
  mapping: (folder: string): string => `Estación de la carpeta ${folder}`,
  mappingPlaceholder: 'Dejarla fuera',
  saveMapping: (folder: string): string => `Guardar la estación de ${folder}`,
  save: 'Guardar',
  estimate: (size: string, limit: string, days: number): string =>
    `El archivo pesa ${size}. Con el límite de ${limit} al día necesita al menos ${countLabel(days)} ${days === 1 ? 'día' : 'días'}.`,
  waits:
    'Una tarjeta con un problema que solo tú puedes decidir se copia igual y espera en «Tarjetas por resolver»: sus secuencias no entran en ningún lote hasta que la resuelvas.',
  import: (cards: number): string =>
    `Importar ${countLabel(cards)} ${cards === 1 ? 'tarjeta' : 'tarjetas'}`,
  back: 'Volver al origen',
  copyingTitle: 'Copiar y verificar, tarjeta por tarjeta',
  copying: (done: number, total: number): string =>
    `${countLabel(done)} de ${countLabel(total)} ${total === 1 ? 'tarjeta lista' : 'tarjetas listas'}`,
  progress: 'Avance del archivo',
  background:
    'Puedes seguir trabajando: la copia continúa en segundo plano y te avisamos cuando termine.',
  cancel: 'Cancelar la importación',
  doneTitle: 'Archivo importado',
  stoppedTitle: 'La importación se detuvo',
  cancelledTitle: (archive: string): string => `Importación del archivo «${archive}» cancelada`,
  cancelledAt: (card: string | null): string =>
    card === null ? 'Ninguna tarjeta quedó a medias.' : `Cancelada en la tarjeta ${card}.`,
  archiveCards: 'Tarjetas del archivo',
  archiveSize: (archive: string, cards: number): string =>
    `${archive} · ${cards === 1 ? '1 tarjeta' : `${countLabel(cards)} tarjetas`}`,
  finishedCards: (count: number): string =>
    count === 1 ? '1 tarjeta terminada' : `${countLabel(count)} tarjetas terminadas`,
  stay: (count: number): string => (count === 1 ? 'se queda importada' : 'se quedan importadas'),
  discardedName: (card: string): string => `Tarjeta ${card}`,
  discarded: 'descartada entera',
  removedTitle: (card: string): string => `De la tarjeta ${card} no queda nada en la nube`,
  removedFiles: (card: string, removed: number): string =>
    `PACHA quitó ${removed === 1 ? 'el archivo' : `los ${countLabel(removed)} archivos`} de la tarjeta ${card} que ya había copiado.`,
  hidden: (count: number): string =>
    count === 1
      ? 'Si importas el archivo otra vez, PACHA no propone la carpeta ya importada.'
      : `Si importas el archivo otra vez, PACHA no propone las ${countLabel(count)} carpetas ya importadas.`,
  media: 'Medios registrados',
  mediaDetail: (cards: number, waiting: number): string =>
    `${countLabel(cards)} ${cards === 1 ? 'tarjeta' : 'tarjetas'}, ${countLabel(waiting)} por resolver`,
  sequences: 'Secuencias',
  sequencesDetail: 'armadas al importar cada tarjeta',
  night: 'De noche',
  nightDetail:
    'medido una vez por medio, desde la posición generalizada de su estación y su franja de altura de 500 m',
  unverified: 'Sin verificar',
  unverifiedDetail: (count: number): string =>
    count === 0
      ? 'cada copia coincide con la huella del origen'
      : 'su copia no coincide con la huella del origen',
  byCardTitle: 'Resultado por tarjeta',
  states: {
    Active: 'Activo',
    Ended: 'Terminado',
    Ingested: 'Ingestado',
    Archived: 'Archivado',
  } satisfies Record<DeploymentState, string>,
  mediaColumn: 'Medios',
  notes: 'Avisos',
  noNotes: 'Ninguno',
  cardNotes: (
    times: number,
    unreadable: number,
    leftOut: number,
    missing: number,
    unverified: number,
  ): string =>
    (
      [
        [times, 'con problemas de hora'],
        [unreadable, unreadable === 1 ? 'que no se puede leer' : 'que no se pueden leer'],
        [leftOut, leftOut === 1 ? 'que quedó fuera' : 'que quedaron fuera'],
        [missing, missing === 1 ? 'que falta' : 'que faltan'],
        [unverified, 'sin verificar'],
      ] as const
    )
      .filter(([count]) => count > 0)
      .map(([count, what]) => `${filesLabel(count)} ${what}`)
      .join(' · '),
  again: 'Importar otro archivo',
  waitingTitle: (count: number): string => `Tarjetas por resolver (${countLabel(count)})`,
  waitingText:
    'Se copiaron y se comprobaron como las demás. Sus secuencias no entran en ningún lote hasta que las resuelvas.',
  card: 'Tarjeta',
  problem: 'Problema',
  action: 'Acción',
  reasons: {
    ClockFailed: 'Falló el reloj de la cámara.',
    OtherCameraFiles: 'Trae archivos de otra cámara.',
    FilesOutsidePeriod: 'Trae archivos fuera del periodo del despliegue.',
  } satisfies Record<WaitingReason, string>,
  decide: 'Decidir sobre los archivos',
  decideName: (card: string): string => `Decidir sobre los archivos de la tarjeta ${card}`,
  noClockScreen: 'Ninguna pantalla corrige la hora todavía, así que la tarjeta sigue en espera.',
  openFromList: 'Ábrela en «Importaciones hechas».',
  unread: (reason: string): string =>
    `PACHA no pudo leer el resultado de la importación. ${reason}`,
  readAgain: 'Volver a leer el resultado',
  lastResult: 'Ver el resultado del último archivo',
} as const;

/** The files that a waiting card of an archive asks her about (UC-14 E2.1 and E7.1). */
export const WAITING_TEXTS = {
  titles: {
    OtherCameraFiles: 'Archivos de otra cámara',
    FilesOutsidePeriod: 'Archivos fuera del periodo del despliegue',
  },
  count: (count: number): string => `${filesLabel(count)} en la carpeta de la tarjeta.`,
  file: (name: string, moment: string | undefined): string =>
    `${name} · ${moment ?? 'sin hora legible'}`,
  gone: (folder: string): string =>
    `No pudo leer la carpeta ${folder}. Vuelve a conectarla y abre de nuevo la tarjeta.`,
  unread: (reason: string): string => `PACHA no puede listar estos archivos. ${reason}`,
} as const;

/** The sweep of blanks (UC-16 V7). */
export const BLANK_TEXTS = {
  intro:
    'Las secuencias vacías en disputa y la muestra de auditoría, de una en una y la menos segura primero.',
  method:
    'El detector propuso estos animales y una respuesta «vacía» los tapó. PACHA los ordena de la probabilidad más alta a la más baja.',
  none: 'No quedan vacías por repasar',
  noneText:
    'Cuando tu lote de revisión tenga una vacía en disputa o de la muestra, aparecerá aquí.',
  noSpecies: 'PACHA no encontró el campo de especie, así que no puede guardar la respuesta.',
  place: (station: string, day: string, time: string): string => `${station} · ${day} · ${time}`,
  photo: (index: number): string => `Foto ${countLabel(index)} de la secuencia`,
  video: (index: number): string => `Video ${countLabel(index)} de la secuencia`,
  boxName: (percent: number): string => `Animal propuesto al ${countLabel(percent)} %`,
  proposals: 'Lo que el detector propuso',
  noProposals: 'El detector no propuso ningún animal.',
  answerTitle: 'Tu respuesta',
  blank: 'Está vacía',
  unknown: 'No sé',
  save: 'Guardar la respuesta',
  saveAnyway: 'Guardar de todos modos',
  saved: 'Tu respuesta quedó guardada.',
  earlierUnread: 'PACHA no pudo leer las respuestas anteriores ni el estado del campo.',
  next: 'Siguiente vacía',
  left: (count: number): string =>
    count === 1
      ? 'Queda 1 secuencia en tu revisión, vacía o con dudas.'
      : `Quedan ${countLabel(count)} secuencias en tu revisión, vacías o con dudas.`,
} as const;
