/**
 * The Spanish words of the acts on a deployment: ending, correcting, deleting and restoring it.
 *
 * The words sit apart from the dialogs that show them (CODING_RULES, section 3), in sentence case
 * and in the words of the Figma's frames of UC-13.
 */

import { formatCount } from '../surveys/texts.ts';
import type { Act, HandAction } from './act-view.ts';

/** The buttons under a deployment's page, by act. */
export const ACT_LABELS: Readonly<Record<Act, string>> = {
  end: 'Terminar',
  lost: 'Se perdió o la robaron',
  visit: 'Añadir una visita',
  correct: 'Corregir',
  surveys: 'Cambiar sus campañas',
  period: 'Periodo sin trabajar',
  card: 'Tarjeta perdida o ilegible',
  delete: 'Borrar',
  reason: 'Anotar por qué no hay medios',
};

/** Words shared by the dialogs and by the list of deleted deployments. */
export const ACT_TEXTS = {
  actions: 'Acciones del despliegue',
  showDeleted: 'Ver borrados',
  hideDeleted: 'Ocultar borrados',
  deletedTitle: 'Despliegues borrados',
  noDeleted: 'No hay despliegues borrados.',
  needsFix: 'Necesita un arreglo',
  deleted: 'Borrado',
  restore: 'Restaurar',
  restoreNamed: (name: string): string => `Restaurar ${name}`,
  undoRestore: 'Deshacer la restauración',
  undo: 'Deshacer',
  confirmAnyway: 'Guardar así',
  loading: 'Leyendo…',
} as const;

/** The refusals of the core, worded for the person who must act on them. */
export const REFUSALS = {
  DeploymentEditedMeanwhile:
    'Otra persona cambió este despliegue. Así está ahora: repite tu cambio.',
  DatesConflict:
    'Las fechas chocan: el fin va después del inicio, no pasa de hoy y no se cruza con otro despliegue de la cámara.',
  DatesExcludeImportedMedia: 'Las fechas dejan fuera medios importados.',
  CoordinatesInvalid: 'Las coordenadas de la estación faltan o no son válidas.',
  CameraNotAvailable: 'La cámara ya no está disponible.',
  LastVerifiedWorkingTooEarly:
    'La última fecha verificada es anterior al inicio del despliegue o a sus fotos con hora comprobada.',
  EventDateOutsideAllowedDates: 'La fecha queda fuera de las que admite la historia de la cámara.',
  CameraEventNotAllowedFromState: 'El estado de la cámara ya no permite registrar esto.',
  CameraEditedMeanwhile:
    'Otra persona cambió esta cámara. Ábrela en «Cámaras», revísala y repite tu cambio.',
  VisitAlreadyRegistered: 'Esa visita ya está registrada, así que PACHA no guarda nada.',
  PeriodWithoutWorkNotAllowed: 'El periodo cae fuera del despliegue o se cruza con otro periodo.',
  RestoreConflictUnresolved: 'Algo registrado sigue chocando. Revisa los arreglos.',
  WarningNotConfirmed: 'PACHA pide que confirmes antes de guardar. Vuelve a intentarlo.',
  RestoreUndoBlocked:
    'Algo registrado después depende de la restauración, así que ya no se puede deshacer.',
} as const;

/** The sentences of the media times that refuse a date (UC-13 E6). */
export const MEDIA_BOUNDS = {
  first: (moment: string): string => `El primer medio es del ${moment}.`,
  // UC-13 E6 names the card that holds the last of them; the core gives its label.
  last: (moment: string, card: string | null): string =>
    `Hay fotos con hora comprobada${card === null ? '' : ` en la tarjeta ${card}`} hasta el ${moment}.`,
};

/** The dialog that ends a deployment (frame 61:6494; UC-13 Update, V2 and V5). */
export const END_TEXTS = {
  title: (name: string): string => `Terminar ${name}`,
  retrieved: (camera: string): string =>
    `Pasa a Terminado. ${camera} vuelve a Registrada, o queda Dañada si el retiro fue con falla.`,
  card: (camera: string): string =>
    `Pasa a Terminado sin medios y nunca llega a Ingestado. ${camera} vuelve a Registrada, o queda Dañada si el retiro fue con falla.`,
  lost: (camera: string): string =>
    `Pasa a Terminado en la última fecha verificada. ${camera} queda Perdida.`,
  how: 'Cómo terminó',
  modeRetrieved: 'Tarjeta retirada',
  modeLost: 'Cámara perdida o robada',
  modeCard: 'Tarjeta perdida o ilegible',
  end: 'Fin',
  result: 'Resultado del retiro',
  working: 'Retiro, funciona',
  failed: 'Retiro con falla',
  reason: 'Motivo',
  reasonHint: 'Por qué no hay fotos ni videos.',
  cardNote:
    'Las noches de la tarjeta cuentan como trabajadas sin datos: salen del esfuerzo de las tasas de detección y de la ocupación.',
  lostNote:
    'Las noches desde la última tarjeta retirada cuentan como trabajadas sin datos: salen del esfuerzo de las tasas de detección y de la ocupación.',
  lastWorking: 'Última fecha verificada funcionando',
  what: 'Qué pasó',
  wasLost: 'Se perdió',
  wasStolen: 'La robaron',
  confirm: 'Terminar',
  needsEnd: 'Escribe la fecha y la hora del fin.',
  needsReason: 'Escribe el motivo.',
  needsLastWorking: 'Escribe la última fecha verificada.',
  reasonTitle: (name: string): string => `Por qué no hay medios: ${name}`,
  reasonDescription:
    'El despliegue ya terminó. Anota por qué no tiene fotos ni videos; no llegará a Ingestado.',
  reasonConfirm: 'Anotar el motivo',
  reasonSaved: 'PACHA anotó por qué no hay medios.',
  reasonNotSaved: (failure: string): string =>
    `El despliegue terminó, pero PACHA no guardó el motivo. ${failure}`,
} as const;

/** The dialogs that correct a deployment and change its surveys. */
export const CHANGE_TEXTS = {
  correctTitle: (name: string): string => `Corregir ${name}`,
  correctDescription: 'Cambia lo que se anotó mal. Solo se guarda lo que cambies.',
  surveysTitle: (name: string): string => `Campañas de ${name}`,
  surveysDescription: 'Cada campaña cuenta las noches que caen dentro de su periodo.',
  start: 'Inicio',
  end: 'Fin',
  offset: 'Zona horaria',
  delay: 'Retardo en segundos',
  capture: 'Captura',
  setUpBy: 'Instalada por',
  setUpByHint: 'Separa los nombres con comas.',
  surveys: 'Campañas',
  confirm: 'Guardar los cambios',
  nothing: 'No cambiaste nada.',
  badDelay: 'Escribe los segundos con un número entero, sin signo.',
  needsStart: 'Escribe la fecha y la hora del inicio.',
  offsetHint: 'Si cambias la zona, PACHA guarda el inicio y el fin que ves en los campos.',
  camera: 'Cámara',
  station: 'Estación',
  result: 'Resultado del retiro',
  geometry: {
    distance: 'Distancia de detección (m)',
    height: 'Altura de la cámara (m)',
    tilt: 'Inclinación (°)',
    heading: 'Rumbo (°)',
    angle: 'Ángulo de visión (°)',
    area: 'Área marcada (m²)',
  },
  geometryLegend: 'Geometría de detección',
  geometryHint: 'Si la mides, escribe al menos distancia, altura, inclinación y rumbo.',
  badGeometry: 'Escribe distancia, altura, inclinación y rumbo con números.',
  confirmWarning: 'Confirma si es así.',
} as const;

/** The lines of the warnings before a change saves (UC-13 E4, E5 and UC-35 E3). */
export const WARNING_TEXTS = {
  outside: (nights: number): string =>
    nights === 1
      ? '1 noche queda fuera de todas sus campañas y no cuenta en ninguna.'
      : `${formatCount(nights)} noches quedan fuera de todas sus campañas y no cuentan en ninguna.`,
} as const;

/** The dialog of the habitat and the periods without work (frame 788:105279; UC-13 V7, E12). */
export const PERIOD_TEXTS = {
  title: 'Hábitat y periodos sin trabajar',
  from: 'No funcionó desde',
  to: 'Hasta',
  reason: 'Por qué',
  habitat: 'Hábitat del sitio',
  confirm: 'Registrar',
  confirmAnyway: 'Registrar así',
  changePeriod: 'Cambiar el periodo',
  nothing: 'Escribe un periodo o cambia el hábitat.',
  needsBoth: 'Escribe las dos fechas del periodo.',
  reversed: 'La segunda fecha va después de la primera: un periodo cubre al menos una noche.',
  habitatNotSaved: (failure: string): string =>
    `PACHA registró el periodo, pero no guardó el hábitat. ${failure}`,
  needsReason: 'Escribe por qué, ya que el periodo cubre medios importados.',
  outside: 'El periodo cae fuera del despliegue.',
  overlap: (code: string): string =>
    `El periodo se cruza con otro despliegue de la cámara: ${code}.`,
  covers: (media: number, nights: number, from: string, to: string, reason: string): string =>
    `Este periodo cubre ${formatCount(media)} ${media === 1 ? 'medio ya importado' : 'medios ya importados'}, en ${formatCount(nights)} ${nights === 1 ? 'noche' : 'noches'} (del ${from} al ${to}).${reason === '' ? '' : ` Motivo: «${reason}».`} Esas noches y esos medios no cuentan en el esfuerzo ni en las tasas de detección. Los medios sí cuentan para saber qué especies se vieron.`,
  saved: 'PACHA registró los cambios del despliegue.',
} as const;

/** The dialog of a visit recorded by hand (frame 786:104945; UC-13 V11). */
export const HAND_VISIT_TEXTS = {
  title: 'Añadir una visita',
  intro:
    'Escribe la visita con las respuestas del formulario de Epicollect. Cambia el despliegue como lo cambia una visita de Epicollect.',
  action: 'Acción',
  actions: {
    revision: 'Revisión de cámara',
    retrieval: 'Retiro de cámara',
    swap: 'Cambio de cámara',
    relocation: 'Reubicación',
  } satisfies Readonly<Record<HandAction, string>>,
  moment: 'Fecha y hora',
  on: 'Encendida',
  yes: 'Sí',
  no: 'No',
  cardOut: 'Tarjeta retirada',
  cardIn: 'Tarjeta colocada',
  cardsHint: 'Si no escribes ninguna tarjeta, la tarjeta sigue en la cámara.',
  pastRevision: 'El despliegue ya terminó y sigue así: la revisión queda en su historia.',
  brought: 'La cámara que trae',
  station: 'Estación nueva',
  otherStation: 'Una que no está en la lista',
  code: 'Código de la estación',
  place: 'Nombre del lugar',
  latitude: 'Latitud',
  longitude: 'Longitud',
  clockWrong: '¿Estaba mal el reloj?',
  noAnswer: 'Sin respuesta',
  clockShowed: 'Hora que mostraba el reloj',
  confirm: 'Anotar la visita',
  needsMoment: 'Escribe la fecha y la hora de la visita.',
  needsBrought: 'Elige la cámara que trae el equipo.',
  needsStation: 'Elige la estación nueva.',
  needsNewStation: 'Escribe el código, el nombre y las dos coordenadas de la estación.',
  saved: 'PACHA anotó la visita, marcada como añadida a mano.',
  unlooked: 'PACHA no pudo buscar en Epicollect si una entrada ya tiene esta visita.',
  after: {
    revision: (camera: string): string =>
      `La cámara ${camera} sigue «Desplegada» y el despliegue sigue Activo.`,
    retrieval: (camera: string): string =>
      `El despliegue termina y ${camera} vuelve a Registrada; si estaba apagada, queda Dañada.`,
    swap: (): string =>
      'El despliegue termina y empieza otro en la misma estación con la cámara que trae el equipo.',
    relocation: (): string => 'El despliegue termina y empieza otro en la estación nueva.',
  },
} as const;

/** The dialog of one card among several that was lost or cannot be read (UC-13 V12). */
export const CARD_PROBLEM_TEXTS = {
  title: 'Tarjeta perdida o ilegible',
  description: 'Solo las noches de esa tarjeta cuentan como trabajadas sin datos.',
  card: 'La tarjeta',
  option: (moment: string, action: string): string => `Salió el ${moment} (${action})`,
  what: 'Qué pasó',
  lost: 'Se perdió',
  unreadable: 'No se puede leer',
  reason: 'Motivo',
  confirm: 'Registrar',
  needsCard: 'Elige la tarjeta.',
  needsReason: 'Escribe el motivo.',
  saved: 'PACHA registró que la tarjeta no tiene datos.',
} as const;

/** The warning before a deployment is deleted (frame 61:6466; UC-13 Delete, E3 and V17). */
export const DELETE_TEXTS = {
  title: (name: string): string => `Borrar ${name}`,
  withMedia: (media: number): string =>
    media === 1
      ? 'Este despliegue tiene 1 foto o video'
      : `Este despliegue tiene ${formatCount(media)} fotos y videos`,
  answers: (answers: number): string => {
    const count = answers === 1 ? '1 respuesta' : `${formatCount(answers)} respuestas`;
    const also = answers === 0 ? '' : `Y ${count}. `;
    return `${also}Conservan su enlace pero dejan de contar en análisis y exportaciones. Puedes restaurarlo.`;
  },
  empty: 'Sale de las listas y no recibe medios. Puedes restaurarlo.',
  batches: (
    holds: readonly { readonly batch: string; readonly sequence_count: number }[],
  ): string => {
    const names = joined(holds.map((hold) => hold.batch));
    const counts = joined(holds.map((hold) => formatCount(hold.sequence_count)));
    const subject =
      holds.length === 1 ? `El lote abierto ${names} tiene` : `Los lotes abiertos ${names} tienen`;
    return `${subject} ${counts} de sus secuencias: se quedan allí, y las respuestas que se den mientras tanto cuentan al momento para la regla de consenso. Solo los análisis y las exportaciones esperan a la restauración.`;
  },
  move: 'Los medios de otro despliegue se mueven a este con «Importar medios»; no se borran.',
  reopen: (replaced: string, camera: string): string =>
    `Este reemplazó el despliegue ${replaced} de ${camera}: reabrirlo y devolver esa cámara a Desplegada.`,
  noReopen: 'Por eso PACHA no ofrece reabrir el despliegue que este reemplazó.',
  confirm: 'Borrar',
  confirmAnyway: 'Borrar igual',
  saved: (name: string): string => `PACHA borró ${name}. Puedes restaurarlo desde «Ver borrados».`,
} as const;

/** The restore of a deleted deployment and its undo (frames 789:105484 and 789:105916). */
export const RESTORE_TEXTS = {
  title: (name: string): string => `Restaurar ${name}`,
  plain: 'Vuelve a las listas como estaba, y sus medios y observaciones vuelven a contar.',
  conflicting:
    'Desde que se borró se registró algo que choca con este despliegue. PACHA propone un arreglo para cada choque, y puedes cambiarlo. Nada cambia hasta que confirmes.',
  cameraUnavailable: (state: string, station: string | null, since: string): string =>
    `La cámara está ${state}${station === null ? '' : ` en ${station}`}${since === '' ? '' : ` desde el ${since}`}.`,
  endRange: (from: string, to: string): string =>
    `Si la cámara salió antes, escribe cuándo: el fin puede ir del ${from} al ${to}.`,
  overlap: (code: string, start: string): string =>
    `Se cruza con ${code}, que empieza el ${start}.`,
  identifierTaken: 'Otro despliegue usa su identificador.',
  nameTaken: 'Otro despliegue usa su nombre.',
  proposedEnd: (end: string): string => `Arreglo propuesto: terminarlo el ${end}.`,
  proposedCode: (code: string): string => `Arreglo propuesto: usar el identificador ${code}.`,
  noFix: 'PACHA no tiene arreglo para este choque, así que no puede restaurarlo.',
  end: (name: string): string => `Fin de ${name}`,
  result: 'Cómo estaba la cámara al retirarla',
  code: 'Identificador nuevo',
  confirm: 'Restaurar',
  confirmAndEnd: 'Restaurar y terminarlo',
  needsEnd: 'Escribe la fecha y la hora del fin.',
  needsCode: 'Escribe el identificador nuevo.',
  undoTitle: (name: string): string => `Deshacer la restauración de ${name}`,
  undoDescription: 'Quita la restauración y sus arreglos de una vez.',
  // The core blocks the undo for any later act, a visit as much as a period (D-674).
  blocked: 'Un registro posterior depende de la restauración.',
  changes: {
    deleted_again: (): string => 'Vuelve a quedar borrado.',
    end_returns_open: (): string => 'Vuelve a quedar sin fin.',
    end_returns: (value: string): string => `Recupera el fin del ${value}.`,
    code_returns: (value: string): string => `Recupera el identificador ${value}.`,
    name_returns: (value: string): string => `Recupera el nombre ${value}.`,
    identifier_returns: (value: string): string => `Recupera el identificador ${value}.`,
  } satisfies Readonly<Record<string, (value: string) => string>>,
  unknownChange: 'Cambia además algo que esta versión de PACHA no sabe nombrar.',
  undone: (name: string): string => `PACHA deshizo la restauración de ${name}.`,
} as const;

/** The banner that says what an act changed (frames 786:105435 and 789:105916). */
export const RESULT_TEXTS = {
  ended: (name: string): string => `${name} terminado. Resultado:`,
  restored: (name: string): string => `${name} restaurado. Resultado:`,
  camera: (camera: string, state: string, station: string | null, since: string): string =>
    `Cámara ${camera}: ${state}${station === null ? '' : ` en ${station}`}${since === '' ? '' : ` desde el ${since}`}.`,
  cameraSince: (camera: string, state: string, since: string, failed: boolean): string =>
    `Cámara ${camera}: ${state}${since === '' ? '' : ` desde el ${since}`}${failed ? ' (retiro con falla)' : ''}.`,
  end: (moment: string): string => `Termina el ${moment}.`,
  deploymentEnd: (code: string, moment: string): string =>
    `Despliegue ${code}: termina el ${moment}.`,
  open: 'Vuelve a las listas, Activo como estaba.',
  media: (media: number): string =>
    media === 1
      ? 'Su medio y sus observaciones vuelven a contar en análisis y exportaciones.'
      : `Sus ${formatCount(media)} medios y sus observaciones vuelven a contar en análisis y exportaciones.`,
  idle: (from: string, to: string, nights: number): string =>
    `Periodo sin trabajar: del ${from} al ${to} (${nightCount(nights)}), fuera del esfuerzo.`,
  idleStart:
    'Empieza en la última foto con hora comprobada o en la última visita que halló la cámara funcionando, lo que sea posterior.',
  noData: (from: string, to: string, nights: number): string =>
    `Noches trabajadas sin datos: del ${from} al ${to} (${nightCount(nights)}), fuera del esfuerzo de las tasas de detección y de la ocupación.`,
  nights: (nights: number, until: string): string =>
    `Noches-cámara: ${formatCount(nights)}${until === '' ? '' : ` hasta el ${until}`}.`,
  nightsAtEnd: (before: number, after: number, idle: number): string =>
    `Noches-cámara: ${formatCount(before)} hasta hoy → ${formatCount(after)} hasta el fin${idle === 0 ? '' : `, sin ${nightCount(idle)} sin trabajar`}.`,
  corrected: (name: string): string => `${name} corregido. Resultado:`,
  effort: (before: number, after: number): string => {
    if (after === before) {
      return `Las noches-cámara no cambian: ${formatCount(after)}.`;
    }
    const moved = nightCount(Math.abs(after - before));
    const way = after < before ? 'salen del esfuerzo' : 'vuelven al esfuerzo';
    return `${moved} ${way}: quedan ${formatCount(after)} noches-cámara.`;
  },
  // The core leaves out these three kinds of night (D-668), so the method names each.
  method:
    'PACHA cuenta las noches desde la instalación hasta el fin, menos los periodos sin trabajar, las noches trabajadas sin datos y las de una tarjeta que se fue con la cámara.',
  undoHint: 'Se puede deshacer mientras nada registrado después dependa de la restauración.',
  close: 'Cerrar el resultado',
} as const;

/** Says where a camera is, as a refusal names it (UC-13 E1.1, V17.1). */
export function cameraIs(identifier: string, state: string, station: string | null): string {
  return `${identifier} está ${state}${station === null ? '' : ` en ${station}`}.`;
}

function nightCount(nights: number): string {
  return nights === 1 ? '1 noche' : `${formatCount(nights)} noches`;
}

// Joins the parts of a list as Spanish writes it: «a», «a y b», «a, b y c».
function joined(parts: readonly string[]): string {
  const last = parts.at(-1) ?? '';
  return parts.length < 2 ? last : `${parts.slice(0, -1).join(', ')} y ${last}`;
}
