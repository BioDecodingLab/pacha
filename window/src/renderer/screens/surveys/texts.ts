/**
 * Every Spanish text of the surveys screen, and the words for the core's values and keys.
 *
 * The screen's texts live here alone, in sentence case, so a reviewer reads them in one place
 * (CODING_RULES, section 3). The core answers values and keys, never screen texts, so this file
 * also words each value of the contract.
 */

import { readKeyed, SurveyStatus, type Period } from './survey-view.ts';
import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** A survey's sampling design, one of the values of Camtrap DP (D-766). */
export type SamplingDesign = Schemas['SamplingDesign'];

/** A deployment's state in the field register. */
export type DeploymentState = Schemas['DeploymentState'];

// The Figma writes «3 mar 2025»; the browser's own short months vary between versions, such as
// «sept» against «sep», so the screen keeps its own list and reads the same on every system.
const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

/**
 * Writes a whole number with a space between thousands, as the Figma does: «2 055».
 *
 * The space cannot break, so a number never splits across two lines.
 *
 * @param value - The number.
 * @returns The number in Spanish.
 */
export function formatCount(value: number): string {
  return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0');
}

/**
 * Writes a day of the form 2025-03-03 as «3 mar 2025».
 *
 * @param day - The day, as the core writes it.
 * @returns The day in Spanish.
 */
export function formatDay(day: string): string {
  const [year = '', month = '', date = ''] = day.split('-');
  return `${String(Number(date))} ${MONTHS[Number(month) - 1] ?? month} ${year}`;
}

/**
 * Writes a period as «3 mar 2025 – 31 oct 2025».
 *
 * @param period - The period.
 * @returns The period in Spanish.
 */
export function formatPeriod(period: Period): string {
  return `${formatDay(period.start)} – ${formatDay(period.end)}`;
}

/**
 * Writes the day of a moment, on the computer's calendar, as «3 oct 2026».
 *
 * @param moment - The moment, as the core writes it, such as «2026-10-03T14:00:00Z».
 * @returns The day in Spanish.
 */
export function formatMomentDay(moment: string): string {
  const date = new Date(moment);
  return `${String(date.getDate())} ${MONTHS[date.getMonth()] ?? ''} ${String(date.getFullYear())}`;
}

/** The words of each sampling design of Camtrap DP. */
export const DESIGN_LABELS: Readonly<Record<SamplingDesign, string>> = {
  simpleRandom: 'Aleatorio simple',
  systematicRandom: 'Aleatorio sistemático',
  clusteredRandom: 'Aleatorio por conglomerados',
  experimental: 'Experimental',
  targeted: 'Dirigido',
  opportunistic: 'Oportunista',
};

/** The words of each state of a deployment, as the Figma's badges write them. */
export const DEPLOYMENT_STATE_LABELS: Readonly<Record<DeploymentState, string>> = {
  Active: 'Activo',
  Ended: 'Terminado',
  Ingested: 'Ingestado',
  Archived: 'Archivado',
};

/** The words of each position of a survey's period against today. */
export const STATUS_LABELS: Readonly<Record<SurveyStatus, string>> = {
  [SurveyStatus.Upcoming]: 'por empezar',
  [SurveyStatus.Running]: 'en curso',
  [SurveyStatus.Ended]: 'terminada',
};

/** The fixed texts of the screen. */
export const TEXTS = {
  screenTitle: 'Campañas y despliegues',
  screenDescription:
    'Las campañas de la organización, dónde y cuándo estuvo cada cámara, y el registro de campo que llega de Epicollect.',
  noMember: 'Entra con tu cuenta para ver las campañas.',
  loading: 'Leyendo las campañas…',
  retry: 'Volver a intentarlo',
  listTitle: 'Todas las campañas',
  listDescription:
    'Una campaña agrupa los despliegues que corren juntos en un periodo y con un diseño. Abre una para ver sus despliegues.',
  newSurvey: 'Nueva campaña',
  showDeleted: 'Mostrar las borradas',
  emptyTitle: 'Todavía no hay campañas',
  emptyText: 'Crea la primera para agrupar los despliegues de un periodo.',
  columnSurvey: 'Campaña',
  columnPeriod: 'Periodo',
  columnDeployments: 'Despliegues',
  columnState: 'Estado',
  deletedBadge: 'borrada',
  needsFixBadge: 'necesita un arreglo',
  restore: 'Restaurar',
  back: 'Todas las campañas',
  edit: 'Editar',
  editDesign: 'Editar el diseño',
  deleteSurvey: 'Borrar la campaña',
  fieldPeriod: 'Periodo',
  fieldDesign: 'Diseño',
  fieldArea: 'Área',
  fieldContributors: 'Colaboradores',
  fieldEffort: 'Esfuerzo',
  accountMark: 'cuenta de PACHA',
  accountLegend: 'Cuenta de PACHA. Sin marca: alguien de fuera, una persona o una institución.',
  noContributors: 'Sin colaboradores.',
  noArea: 'Sin lugares todavía: ningún despliegue de la campaña tiene posición.',
  deploymentsEyebrow: 'Sus despliegues y su estado',
  deploymentsWarning: 'Añadir o quitar un despliegue cambia las noches-cámara de esta campaña.',
  addDeployments: 'Añadir despliegues',
  removeDeployment: 'Quitar de la campaña',
  noDeployments: 'La campaña no agrupa ningún despliegue todavía.',
  columnDeployment: 'Despliegue',
  columnNights: 'Noches-cámara en esta campaña',
  speciesEyebrow: 'Hasta hoy, secuencias con la especie Final, dentro del periodo',
  speciesTitle: 'Especies vistas',
  noSpecies: 'Todavía ninguna secuencia de la campaña tiene su especie en Final.',
  expertLead: 'Tienes el rol de experto:',
  expertNote:
    'consultas las campañas y cambias su diseño; crearlas, cambiar su nombre o su periodo, borrarlas, restaurarlas y añadir o quitar despliegues es de la coordinación.',
  cancel: 'Cancelar',
  formName: 'Nombre',
  formStart: 'Desde',
  formEnd: 'Hasta',
  formDesign: 'Diseño',
  formDesignPlaceholder: 'Elige un diseño',
  contributorsLegend: 'Colaboradores',
  contributorsLegendNote:
    'cuenta de PACHA: se elige al escribir. Sin marca: alguien de fuera, persona o institución.',
  membersListLabel: 'Miembros de la organización',
  membersFound: (count: number): string =>
    count === 1
      ? '1 miembro coincide. Elígelo con las flechas e Intro.'
      : `${formatCount(count)} miembros coinciden. Elige uno con las flechas e Intro.`,
  memberPicked: (name: string): string => `${name}: cuenta de PACHA elegida.`,
  membersUnread: (reason: string): string => `No se pudo leer la lista de miembros. ${reason}`,
  contributorName: 'Persona o institución',
  contributorKind: 'Es',
  kindPerson: 'Persona',
  kindInstitution: 'Institución',
  contributorRole: 'Rol',
  contributorRoleHint: 'necesario para añadir',
  addContributor: 'Añadir',
  savingContributors: 'Guardando los colaboradores…',
  unnamedAccount: 'Cuenta sin nombre',
  alreadyContributor: (name: string): string => `${name} ya está entre los colaboradores.`,
  contributorsNotSaved: (survey: string, reason: string): string =>
    `No se guardaron los colaboradores de ${survey}. ${reason}`,
  contributorAdded: (name: string, survey: string): string =>
    `${name} quedó entre los colaboradores de ${survey}.`,
  contributorRemoved: (name: string, survey: string): string =>
    `${name} ya no está entre los colaboradores de ${survey}.`,
  create: 'Crear la campaña',
  save: 'Guardar',
  saveAnyway: 'Guardar de todos modos',
  reportsKeepFigures:
    'Los informes ya hechos conservan sus cifras: PACHA calcula las cifras cuando se piden, no guarda ninguna y no nombra ningún informe.',
  editedMeanwhile:
    'Otra persona cambió esta campaña mientras la editabas. El formulario muestra cómo está ahora; vuelve a hacer tu cambio.',
  editedMeanwhileDialog:
    'Otra persona cambió esta campaña mientras tanto, y PACHA no guardó nada. Aquí está como quedó; vuelve a hacer tu cambio.',
  trapNightsMeanwhile:
    'Las noches-cámara de la campaña cambiaron mientras tanto, y PACHA no guardó nada. Vuelve a confirmar con las cifras de ahora.',
  deletionMeanwhile:
    'La campaña cambió mientras tanto, y PACHA no la borró. Vuelve a confirmar con el aviso de ahora.',
  byDates: 'Por fechas',
  fromList: 'Elegir de la lista',
  howToAdd: 'Cómo añadir',
  filterSurvey: 'Campaña',
  filterState: 'Estado',
  filterPeriod: 'Periodo',
  anySurvey: 'Todas',
  anyState: 'Todos',
  anyPeriod: 'Cualquiera',
  betweenDates: 'Entre dos fechas',
  addAnyway: 'Añadir de todos modos',
  noneToAdd: 'Ningún despliegue que falte en la campaña cumple este filtro.',
  pick: 'Elegir',
  removeAnyway: 'Quitar de todos modos',
  deleteAnyway: 'Borrar de todos modos',
  historyKept: 'Todo queda en el historial, y restaurarla lo trae de vuelta.',
  restoreHint: 'Puedes cambiarlo antes de restaurar.',
  restoreBack:
    'Sus despliegues vuelven a contar por ella. Los despliegues borrados desde entonces siguen fuera mientras siga su borrado.',
  undo: 'Deshacer',
  confirm: 'Confirmar',
  surveysCount: (count: number): string =>
    count === 1 ? '1 campaña' : `${formatCount(count)} campañas`,
  deploymentsCount: (count: number): string =>
    count === 1 ? '1 despliegue' : `${formatCount(count)} despliegues`,
  deletedOn: (moment: string): string => `Borrada el ${formatMomentDay(moment)}`,
  open: (name: string): string => `Abrir ${name}`,
  restoreNamed: (name: string): string => `Restaurar ${name}`,
  removeNamed: (code: string): string => `Quitar de la campaña ${code}`,
  pickNamed: (code: string): string => `Elegir ${code}`,
  removeContributorNamed: (name: string): string => `Quitar a ${name}`,
  surveyEyebrow: (code: string): string => `Campaña ${code}`,
  editTitle: (name: string): string => `Editar ${name}`,
  editDesignTitle: (name: string): string => `Cambiar el diseño de ${name}`,
  area: (precision: number, corners: string): string =>
    precision === 0
      ? `${corners}, el rectángulo de los lugares exactos de sus despliegues.`
      : `${corners}, el rectángulo de las posiciones generalizadas de sus despliegues, a unos ${String(precision)} km.`,
  corners: (south: number, west: number, north: number, east: number): string =>
    `De ${String(south)}, ${String(west)} a ${String(north)}, ${String(east)}`,
  trapNights: (trapNights: number): string => `${formatCount(trapNights)} noches-cámara`,
  effortRest: (deployments: number | undefined): string =>
    `${deployments === undefined ? '' : ` en ${TEXTS.deploymentsCount(deployments)}`}: solo lo que cae dentro del periodo de la campaña, calculado desde el registro de cada despliegue y sin los periodos en que la cámara no trabajó.`,
  created: (name: string, code: string): string => `${name} quedó creada como ${code}.`,
  saved: (name: string): string => `${name} quedó guardada.`,
  deleted: (name: string): string =>
    `${name} se borró. Puedes restaurarla desde «Mostrar las borradas».`,
  restored: (name: string): string => `${name} vuelve a las listas.`,
  undone: (name: string): string => `${name} vuelve a estar borrada.`,
  added: (count: number, name: string): string =>
    `${TEXTS.deploymentsCount(count)} ${count === 1 ? 'cuenta' : 'cuentan'} ahora en ${name}.`,
  removed: (code: string, name: string): string => `${code} ya no cuenta en ${name}.`,
  nameInUse: (code: string, name: string): string =>
    `La campaña ${code} ya se llama ${name}. Elige otro nombre.`,
  nameInUseUnknown: (name: string): string =>
    `Otra campaña ya se llama ${name}. Elige otro nombre.`,
  periodInvalid: (start: string, end: string): string =>
    `El final, ${formatDay(end)}, va antes del inicio, ${formatDay(start)}.`,
  trapNightsChange: (name: string, before: number, after: number): string =>
    `${name} pasa de ${formatCount(before)} a ${formatCount(after)} noches-cámara.`,
  addTitle: (name: string): string => `Añadir despliegues a ${name}`,
  addDescription: (period: string): string =>
    `${period}. Un despliegue puede estar en varias campañas: aquí cuenta solo lo que cae dentro de este periodo.`,
  overlappingLead: (count: number): string =>
    `${TEXTS.deploymentsCount(count)} ${count === 1 ? 'se cruza' : 'se cruzan'} con estas fechas`,
  overlappingRest: (nights: number): string =>
    `: aquí contarían ${formatCount(nights)} noches-cámara, solo las del periodo de la campaña.`,
  notYetIn: (count: number, name: string): string =>
    `${TEXTS.deploymentsCount(count)} que aún no ${count === 1 ? 'está' : 'están'} en ${name}. Marca los que quieras añadir.`,
  addAll: (count: number): string =>
    count === 1 ? 'Añadir el despliegue' : `Añadir los ${formatCount(count)} despliegues`,
  addPicked: (count: number): string => `Añadir los elegidos (${formatCount(count)})`,
  nightsHere: (period: string): string => `Noches aquí, dentro de ${period}`,
  removeTitle: (code: string, name: string): string => `Quitar ${code} de ${name}`,
  notInSurvey: (code: string, name: string): string => `${code} ya no está en ${name}.`,
  notDeleted: (name: string): string =>
    `${name} sigue en las listas: PACHA no la tiene como borrada. Vuelve a intentarlo en un momento.`,
  removeText: (name: string, nights: number): string =>
    `Deja de contar en ${name}: ${formatCount(nights)} noches-cámara. Si también está en otra campaña, sigue contando allí.`,
  deleteTitle: (name: string): string => `Borrar ${name}`,
  deleteEmpty:
    'La campaña no agrupa ningún despliegue. Deja las listas, queda en el historial y puedes restaurarla.',
  deleteGroups: (count: number): string => `Esta campaña agrupa ${TEXTS.deploymentsCount(count)}.`,
  deleteGroupsText: (trapNights: number): string =>
    `Conservan el vínculo y la muestran como borrada. Mientras siga borrada, sus ${TEXTS.trapNights(trapNights)} dejan de contar a través de esta campaña; un despliegue que también está en otra campaña sigue contando allí.`,
  countedElsewhere: (code: string, survey: string, nights: number): string =>
    `${code} sigue en ${survey}, con ${formatCount(nights)} noches.`,
  restoreTitle: (name: string, code: string): string => `Restaurar ${name} (${code})`,
  nameTaken: (name: string, code: string): string =>
    `Otra campaña usa ahora el nombre ${name}. PACHA propone otro nombre para ${code}.`,
  restoreRefused:
    'PACHA no puede restaurar esta campaña: ningún arreglo resuelve lo que cambió desde su borrado.',
  undoNamed: (code: string): string => `Deshacer la restauración de ${code}`,
} as const;

/**
 * Words one change that undoing a restore makes, from the core's key (D-674, D-711).
 *
 * @param text - The key and its value, such as «name_returns:Piloto 2024».
 * @param code - The survey's code, such as «PIL24».
 * @returns The change in Spanish.
 */
export function undoChangeText(text: string, code: string): string {
  const { key, value = '' } = readKeyed(text);
  switch (key) {
    case 'deleted_again':
      return `${code} saldrá otra vez de las listas.`;
    case 'name_returns':
      return `Recupera su nombre de antes, ${value}.`;
    case 'deployments_stop_counting':
      return `Sus ${value} despliegues dejarán de contar por ella.`;
    case 'trap_nights_stop_counting':
      return `Sus ${formatCount(Number(value))} noches-cámara dejarán de contar por ella.`;
    default:
      return text;
  }
}

/**
 * Words the act that blocks the undo of a restore, from the core's key (UC-35 V2.4, D-674).
 *
 * @param text - The key and its value, such as «deployment_added:RIV20-01».
 * @returns Why PACHA cannot undo, in Spanish.
 */
export function undoBlockerText(text: string): string {
  const { key, value = '' } = readKeyed(text);
  switch (key) {
    case 'survey_changed':
      return 'No se puede deshacer: alguien cambió la campaña después de restaurarla.';
    case 'deployment_added':
      return `No se puede deshacer: alguien añadió el despliegue ${value} a la campaña.`;
    case 'deployment_removed':
      return `No se puede deshacer: alguien quitó el despliegue ${value} de la campaña.`;
    case 'deployments_changed':
      return 'No se puede deshacer: alguien cambió los despliegues de la campaña.';
    default:
      return `No se puede deshacer: ${text}.`;
  }
}

/** The words of each way a call can fail, which every action of the screen shares. */
export const FAILURE_TEXTS = {
  role: 'Tu rol no permite este cambio: crear, borrar y restaurar campañas y cambiar sus despliegues es de la coordinación.',
  unknown: 'Esa campaña o ese despliegue ya no existe en PACHA.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición, y nada cambió.',
  fault: 'PACHA encontró un error y no cambió nada.',
} as const;
