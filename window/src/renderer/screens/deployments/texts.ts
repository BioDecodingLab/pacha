/**
 * The Spanish texts of the deployments screen: sentence case, written under the writing
 * directive, with «ejecución» wherever a run is named (CODING_RULES, section 3). Each text
 * follows the Figma's frames 718:98682, 718:99199, 718:99632, 718:100093 and 54:3587, or says in
 * `docs/screens/deployments.md` why it departs (D-1117).
 */

import { formatCount, formatPeriod } from '../surveys/texts.ts';
import type { DateConflictKind, DeploymentDetail } from './deployment-view.ts';

/** The tabs of the screen «Campañas y despliegues», in the order the Figma draws them. */
export const TAB_TEXTS = {
  label: 'Partes de «Campañas y despliegues»',
  surveys: 'Campañas',
  deployments: 'Despliegues',
} as const;

/** The words of the list, the filters and the figures above it (UC-13 Listing). */
export const LIST_TEXTS = {
  title: 'Despliegues',
  description: 'Elige uno para ver su ficha.',
  coordinatorDescription: 'Elige uno para ver su ficha, terminarlo, corregirlo o borrarlo.',
  count: (count: number): string =>
    count === 1 ? '1 despliegue' : `${formatCount(count)} despliegues`,
  newDeployment: 'Nuevo despliegue',
  filterSurvey: 'Campaña',
  filterCamera: 'Cámara',
  filterState: 'Estado',
  filterPeriod: 'Periodo',
  all: 'Todas',
  allMasculine: 'Todos',
  anyPeriod: 'Cualquiera',
  betweenDates: 'Entre dos fechas',
  from: 'Desde',
  to: 'Hasta',
  columnStation: 'Estación',
  columnCamera: 'Cámara',
  columnPlaceExact: 'Lugar',
  columnPlaceGeneralised: 'Lugar generalizado',
  columnPeriod: 'Periodo',
  columnState: 'Estado',
  columnNights: 'Noches-cámara',
  inProgress: 'en curso',
  noDeployments: 'Aún no hay despliegues.',
  noDeploymentsHint:
    'Un despliegue nace cuando una persona de coordinación coloca una cámara en una estación.',
  noMatch: 'Ningún despliegue cumple estos filtros.',
  noMatchHint: 'Quita un filtro o cambia el periodo para ver más despliegues.',
  pageOf: (shown: number, total: number): string =>
    `Mostrando ${formatCount(shown)} de ${formatCount(total)}`,
  statActive: 'Activos',
  statActiveNote: (total: number): string =>
    total === 1 ? 'de 1 despliegue' : `de ${formatCount(total)} despliegues`,
  statNights: 'Noches-cámara',
  statNightsNote: 'de los despliegues de la lista',
  statStations: 'Estaciones',
  statStationsNote: 'con despliegues en la lista',
} as const;

const EXCLUSION_LABELS: Readonly<
  Record<DeploymentDetail['effort_exclusions'][number]['kind'], string>
> = {
  PeriodWithoutWork: 'Periodo sin trabajar',
  NightsWorkedWithoutData: 'Noches trabajadas sin datos',
  UnrecoverableTime: 'Hora no recuperable',
};

// A measure reads with a comma as the decimal mark, as the rest of the screen does.
function formatMetres(value: number): string {
  return String(value).replace('.', ',');
}

/** The words of a deployment's page (UC-13 Retrieve). */
export const CARD_TEXTS = {
  eyebrow: (code: string, surveys: readonly string[]): string =>
    [code, ...surveys].join(' · ').toUpperCase(),
  camera: 'Cámara',
  place: 'Lugar',
  placeGeneralised: 'Lugar generalizado',
  coordinatorsOnly: 'solo coordinación',
  approximately: '≈',
  heightBand: (from: number, to: number): string =>
    `altura entre ${formatCount(from)} y ${formatCount(to)} m`,
  height: (metres: number): string => `${formatCount(metres)} m`,
  start: 'Inicio',
  end: 'Fin',
  open: 'en curso',
  surveys: 'Campañas',
  noSurvey: 'Ninguna',
  surveyNights: (name: string, nights: number): string =>
    `${name} · ${nights === 1 ? '1 noche' : `${formatCount(nights)} noches`}`,
  outsideSurveys: (nights: number): string =>
    `${nights === 1 ? '1 noche queda' : `${formatCount(nights)} noches quedan`} fuera de toda campaña y no cuentan en ninguna`,
  setUpBy: 'Instalada por',
  settings: 'Ajustes',
  delay: (seconds: number): string => `Retardo ${formatCount(seconds)} s`,
  geometry: 'Geometría',
  noGeometry: 'No se midió · opcional',
  geometryText: (geometry: NonNullable<DeploymentDetail['detection_geometry']>): string =>
    `altura ${formatMetres(geometry.height)} m · inclinación ${formatMetres(geometry.tilt)}° · ` +
    `rumbo ${formatMetres(geometry.heading)}° · distancia ${formatMetres(geometry.distance)} m`,
  exclusion: (exclusion: DeploymentDetail['effort_exclusions'][number]): string =>
    [EXCLUSION_LABELS[exclusion.kind], formatPeriod(exclusion.period), exclusion.reason]
      .filter((part) => part !== null && part !== '')
      .join(' · '),
  habitat: 'Hábitat',
  time: 'Hora',
  noMedia: 'Sin fotos ni videos',
  utc: (offset: string): string => `UTC${offset}`,
  group: 'Grupo',
  noGroup: 'Ninguno',
  groupText: (codes: readonly string[], recordingNights: number, notCounted: number): string =>
    `${codes.join(' + ')} · ${formatCount(recordingNights)} noches-cámara juntas; ` +
    (notCounted === 0
      ? 'sin pausa entre ellos'
      : `la pausa de ${notCounted === 1 ? '1 día' : `${formatCount(notCounted)} días`} no cuenta`),
  withoutWork: 'Sin esfuerzo',
  figures: 'Noches-cámara',
  figureNote: (nights: number, ended: boolean): string =>
    `${nights === 1 ? '1 noche' : `${formatCount(nights)} noches`}, ${ended ? 'del inicio al fin' : 'del inicio a hoy'}`,
  media: (count: number): string => (count === 1 ? '1 medio' : `${formatCount(count)} medios`),
  sequences: (count: number): string =>
    count === 1 ? '1 secuencia' : `${formatCount(count)} secuencias`,
  complete: (count: number): string => `${formatCount(count)} completas`,
  openSequences: (count: number): string => `${formatCount(count)} abiertas`,
  unannotated: (count: number): string => `${formatCount(count)} sin anotar`,
  history: 'Historia',
  readOnly:
    'Solo una persona de coordinación registra, termina, corrige o borra despliegues. Ves la posición generalizada: las coordenadas exactas viven en la carpeta de coordinación.',
  loading: 'Leyendo el despliegue…',
} as const;

const yesOrNo = (value: boolean): string => (value ? 'sí' : 'no');

/** What each visit of a deployment's history says: its action, cards, camera and entry. */
export const VISIT_TEXTS = {
  placement: 'Instalación',
  revision: 'Revisión',
  retrieval: 'Retiro',
  swap: 'Cambio de cámara',
  relocation: 'Cambio de lugar',
  card: 'tarjeta',
  camera: (name: string): string => `cámara ${name}`,
  placementOf: (name: string): string => `Instalación de la cámara ${name}`,
  byHand: 'anotada a mano',
  noLongerInEpicollect: 'ya no está en Epicollect',
  cameraOn: (on: boolean): string => `Encendida: ${yesOrNo(on)}`,
  clockFoundWrong: (wrong: boolean): string => `Reloj equivocado: ${yesOrNo(wrong)}`,
  timeBeforeCorrection: (moment: string): string => `Antes de corregirlo marcaba ${moment}`,
  cameraBrought: (name: string): string => `Cámara que trae: ${name}`,
} as const;

/** The words of the form of a new deployment (UC-13 Create, frames 54:3587 and 718:98682). */
export const FORM_TEXTS = {
  title: 'Nuevo despliegue',
  description: 'Queda Activo y la cámara pasa a Desplegada.',
  crumb: 'Nuevo despliegue',
  cameraAndPlace: 'Cámara y lugar',
  cameraSettings: 'Ajustes de la cámara',
  cameraSettingsHint: 'Del registro de campo o de la propia cámara',
  camera: 'Cámara',
  cameraPlaceholder: 'Elige una cámara',
  cameraMissing: '¿No está? Regístrala primero en Cámaras',
  goToCameras: 'Ir a Cámaras',
  registerHere: 'Registrarla aquí',
  station: 'Estación',
  stationPlaceholder: 'Elige una estación',
  newStation: 'Estación nueva…',
  stationGroup: 'Se agrupa con los despliegues anteriores de la estación.',
  stationCode: 'Código de la estación',
  locationName: 'Nombre del lugar',
  latitude: 'Latitud',
  longitude: 'Longitud',
  start: 'Inicio',
  utcOffset: 'Zona horaria',
  utcOffsetNote: 'Se guarda con el despliegue, para exportar las horas de sus medios.',
  surveys: 'Campañas',
  surveysNote: 'Puede estar en varias: cada campaña cuenta solo sus noches dentro de su periodo.',
  noSurveys: 'Aún no hay campañas. Crea una en «Campañas» para colocar la cámara.',
  setUpBy: 'Instalada por',
  setUpByHint: 'Separa los nombres con comas.',
  delay: 'Retardo entre disparos (s)',
  capture: 'Captura',
  height: 'Altura (m)',
  tilt: 'Inclinación (°)',
  heading: 'Rumbo (°)',
  distance: 'Distancia (m)',
  geometryNote: 'La geometría es opcional, pero se guarda entera: da las cuatro medidas o ninguna.',
  save: 'Guardar el despliegue',
  cancel: 'Cancelar',
  saved: (code: string): string => `El despliegue ${code} quedó Activo.`,
  savedPlain: 'El despliegue quedó Activo y su cámara, Desplegada.',
  unlooked: 'PACHA no pudo buscar en Epicollect si una entrada ya tiene esta instalación.',
} as const;

/** What the form says under a field that fails its own check, before any call. */
export const FIELD_TEXTS = {
  camera: 'Elige la cámara que colocas.',
  station: 'Elige la estación o crea una nueva.',
  stationCode: 'Escribe el código de la estación.',
  locationName: 'Escribe el nombre del lugar.',
  latitudeMissing: 'Escribe la latitud.',
  longitudeMissing: 'Escribe la longitud.',
  notANumber: 'Escribe un número, con punto o coma decimal.',
  start: 'Escribe la fecha y la hora de la instalación.',
  surveys: 'Elige al menos una campaña.',
  delay: 'Escribe el retardo en segundos, desde cero.',
  capture: 'Escribe el modo de captura de la cámara.',
  geometryIncomplete: 'Faltan medidas: da las cuatro o ninguna.',
} as const;

/** The words of each answer the core gives before or at the save. */
export const CHECK_TEXTS = {
  coordinatesInvalid: 'Estas coordenadas no existen: revisa la latitud y la longitud.',
  checkThisToo: 'Revisa también este valor.',
  coordinatesFar: (kilometres: string): string =>
    `Queda a ${kilometres} km de los otros despliegues de sus campañas: ¿falta un signo o están cambiadas la latitud y la longitud?`,
  dateConflictsTitle: 'Las fechas chocan',
  dateConflictsDescription: 'PACHA no guarda el despliegue mientras estas fechas choquen.',
  dateConflictsBack: 'Volver al formulario',
  outsideSurveysLead: 'Hay noches fuera de sus campañas.',
  outsideSurveysRest: (periods: string, start: string, nights: number): string =>
    `${periods}; este despliegue, ${start} en adelante. ` +
    `${nights === 1 ? '1 noche queda' : `${formatCount(nights)} noches quedan`} fuera de todas sus campañas y no cuentan en ninguna. Confirma las fechas y las campañas, corregidas o como están.`,
  surveyPeriod: (name: string, from: string, to: string): string =>
    `${name} va del ${from} al ${to}`,
  farLead: 'Hay una coordenada lejos de las demás.',
  farRest: 'Confirma el valor si la estación queda de verdad tan lejos.',
  saveAsIs: 'Guardar así',
  fix: 'Corregir',
} as const;

/** The words of the offer of an entry that waits, frame 870:112150 (UC-13 E15.1). */
export const ENTRY_OFFER_TEXTS = {
  placementTitle: 'Esta instalación ya está en Epicollect',
  visitTitle: 'Esta visita ya está en Epicollect',
  // What the entry holds, as the sentence of the offer names it.
  subjects: {
    placement: 'una instalación',
    revision: 'una revisión',
    retrieval: 'un retiro',
    swap: 'un cambio',
    relocation: 'una reubicación',
  },
  offer: (subject: string, camera: string, place: string, day: string): string =>
    `Una entrada de Epicollect que aún no registraste tiene ${subject} de ${camera} en ${place} el ${day}. ¿Quieres registrar esa entrada en su lugar?`,
  neverTwice:
    'Si la registras y luego guardas la tuya, PACHA dice que ya está registrada y no guarda nada: nunca guarda una visita dos veces.',
  register: 'Registrar la entrada',
} as const;

/** What PACHA says of a registered placement or visit, which it does not save again (E15.1). */
export const REGISTERED_TEXTS = {
  placement: {
    lead: 'Ese despliegue ya está registrado: la misma cámara, en la misma estación, el mismo día.',
    typedByHand: 'Su visita se escribió a mano.',
    byYou: (when: string): string => `Lo registraste tú el ${when}.`,
    by: (who: string, when: string): string => `${who} lo registró el ${when}.`,
  },
  visit: {
    lead: 'Esa visita ya está registrada: la misma acción, con la misma cámara, en la misma estación y el mismo día.',
    typedByHand: 'Se escribió a mano.',
    byYou: (when: string): string => `La registraste tú el ${when}.`,
    by: (who: string, when: string): string => `${who} la registró el ${when}.`,
  },
  otherCoordinator: 'Otra persona de coordinación',
} as const;

const DATE_CONFLICT_TEXTS: Readonly<Record<DateConflictKind, string>> = {
  EndBeforeStart: 'El fin queda antes del inicio.',
  DateInFuture: 'Una fecha es posterior a hoy.',
  OverlapsOtherDeployment: 'El periodo se cruza con otro despliegue de la cámara.',
  VisitBeforePlacement: 'Una visita queda antes de la instalación.',
  VisitAfterEnd: 'Una visita queda después del fin.',
};

/**
 * Words one clash of dates (UC-13 E2).
 *
 * @param kind - The kind of clash that the core named.
 * @param other - The code and the period of the other deployment, for an overlap.
 * @returns The sentence for the dialog.
 */
export function dateConflictText(kind: DateConflictKind, other: string | undefined): string {
  const text = DATE_CONFLICT_TEXTS[kind];
  return other === undefined ? text : `${text} Es ${other}.`;
}

/** What the camera field says when the camera is not Registered (UC-13 E1). */
export const CAMERA_TEXTS = {
  state: {
    Registered: 'Registrada',
    Deployed: 'Desplegada',
    Faulty: 'Dañada',
    Lost: 'Perdida',
    Retired: 'De baja',
  },
  unavailable: (
    identifier: string,
    state: string,
    station: string | null,
    since: string | null,
  ): string => {
    const where = station === null ? '' : ` en ${station}`;
    const day = since === null ? '' : ` desde el ${since}`;
    return `${identifier} está ${state}${where}${day}. Elige otra cámara.`;
  },
  option: (identifier: string, model: string, state: string): string =>
    [identifier, model, state].filter((part) => part !== '').join(' · '),
} as const;

/** The step after the save, which names the deployment that the new one continues (UC-13 V1). */
export const PREVIOUS_TEXTS = {
  title: 'Despliegue anterior',
  description:
    'PACHA propone como despliegue anterior el de la estación que terminó último. Si lo confirmas, los dos quedan en el mismo grupo, con el tiempo entre ellos sin contar.',
  proposed: 'Propuesto',
  otherPlaceholder: 'Elige otro despliegue',
  join: 'Unir al grupo',
  skip: 'No unir',
  ended: (code: string, camera: string, day: string): string =>
    `${code} · ${camera} · terminó el ${day}`,
  stillOpen: (code: string, camera: string): string => `${code} · ${camera} · sigue en curso`,
  joined: 'Los dos despliegues quedaron en el mismo grupo.',
  joinedWith: (recordingNights: number, notCounted: number): string =>
    `Los dos despliegues quedaron en el mismo grupo: ${formatCount(recordingNights)} noches-cámara juntas` +
    (notCounted === 0
      ? '.'
      : `; ${notCounted === 1 ? 'el día' : `los ${formatCount(notCounted)} días`} entre ellos no cuenta${notCounted === 1 ? '' : 'n'}.`),
  skipped: 'El despliegue quedó solo, sin despliegue anterior.',
} as const;

/** The words of a failed read or act, by the status that the core answered. */
export const FAILURE_TEXTS = {
  role: 'Tu rol no permite ver o cambiar despliegues: lo hacen la coordinación, y la experta y el especialista solo leen.',
  unknown: 'Esa cámara, estación, campaña o ese despliegue ya no existe en PACHA.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición, y nada cambió.',
  fault: 'PACHA encontró un error y no cambió nada.',
  invalid: 'PACHA no aceptó los datos del formulario. Revisa los campos y vuelve a guardar.',
  cameraNotAvailable: 'Esa cámara ya no está Registrada. Elige otra.',
  alreadyRegistered:
    'Ese despliegue ya está registrado: la misma cámara, en la misma estación, desde el mismo inicio.',
  datesConflict: 'Las fechas chocan con otro despliegue de la cámara o con hoy.',
  coordinatesInvalid: 'Las coordenadas de la estación no sirven: faltan o están fuera de rango.',
  warningNotConfirmed:
    'Otra computadora cambió lo que PACHA comprobó. Guarda otra vez para ver el aviso de ahora.',
} as const;

/** The texts that cover the screen when it cannot show deployments. */
export const SCREEN_TEXTS = {
  noMember: 'Entra con tu cuenta para ver los despliegues.',
  noAccess:
    'Tu rol no ve los despliegues. Quien anota los ve solo dentro de la secuencia que anota, y quien entrena modelos, solo por el identificador de su lugar.',
  loading: 'Leyendo los despliegues…',
  retry: 'Volver a intentarlo',
} as const;
