/**
 * The pure rules of the screen «Personas»: who to show, how to count, what a moment reads and
 * what each cell of the role matrix says. No rule here calls the core or draws anything.
 */

import type { components } from '../../../shared/api/schema.ts';
import { PARTS, ROLE_NAMES, TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** The shapes of the core that the screen's rules read, under the names the screen uses. */
export type Role = Schemas['Role'];
export type PersonListItem = Schemas['PersonListItem'];
export type PersonDetail = Schemas['PersonDetail'];
export type ConnectedDevice = Schemas['ConnectedDevice'];

/** The roles in the order of the Figma's switches and columns. */
export const ROLES: readonly Role[] = [
  'annotator',
  'expert',
  'specialist',
  'coordinator',
  'ML practitioner',
];

/** Rows that one page of the listing shows, as frame 53:2871 draws it. */
export const PAGE_SIZE = 5;

/** The facts that say how to name a person. */
export type Named = Pick<PersonListItem, 'full_name' | 'status'> & {
  /** Her display name: null when she chose none, and absent while the screen has not read it. */
  readonly display_name?: string | null | undefined;
};

/**
 * Tells whether a coordinator anonymised the person, as far as this computer can know.
 *
 * Anonymising erases her full name and her display name, and she stays inactive (UC-36 E7,
 * E13). Her full name alone is also empty until an exchange reads her person file, since no
 * record carries it (D-770), so a display name shows that she is not anonymised.
 *
 * @param one - The person's names as the core gives them, and her status.
 * @returns True for an inactive person who has neither name.
 */
export function isAnonymised(one: Named): boolean {
  return one.full_name === '' && one.display_name === null && one.status === 'Inactive';
}

/**
 * Names a person, so no row, heading or dialog is ever blank (WCAG 2.2, 4.1.2).
 *
 * @param one - The person's names as the core gives them, and her status.
 * @returns Her full name, else her display name, else the words that stand in for both.
 */
export function shownName(one: Named): string {
  const name = one.full_name === '' ? (one.display_name ?? '') : one.full_name;
  if (name !== '') {
    return name;
  }
  return isAnonymised(one) ? TEXTS.anonymisedName : TEXTS.unreadName;
}

/**
 * Words the field «Nombre completo», which never shows the display name as the full one.
 *
 * @param one - The person's names as the core gives them, and her status.
 * @returns Her full name, or why the field has none.
 */
export function fullNameText(one: Named): string {
  const standIn = isAnonymised(one) ? TEXTS.anonymisedName : TEXTS.fullNameElsewhere;
  return one.full_name || standIn;
}

/**
 * Sums a person up in the line under her name, on her page and among the entries.
 *
 * @param one - The person as the core gives her.
 * @returns Her roles, or that she awaits one, then her status, then her contact when the core
 *     gives it.
 */
export function rolesStatusAndContact(one: PersonDetail): string {
  return [
    one.roles.map((held) => ROLE_NAMES[held.role]).join(', ') || TEXTS.awaitsRole,
    TEXTS.statusWord[one.status],
    ...(one.contact === null ? [] : [one.contact]),
  ].join(' · ');
}

/**
 * Words a computer, for which the core keeps no name: this one, or the moment of its last
 * synchronisation, which tells two computers apart (WCAG 2.2, 2.4.6).
 *
 * @param device - One computer of the person.
 * @param now - The present.
 * @returns The computer's words.
 */
export function computerName(device: ConnectedDevice, now: Date): string {
  if (device.in_use) {
    return TEXTS.computerInUse;
  }
  const moment = new Date(device.last_synchronised);
  const time = `${String(moment.getHours())}:${String(moment.getMinutes()).padStart(2, '0')}`;
  return TEXTS.computerSynced(dayText(moment, now), time);
}

/** What the coordinator asks the listing to show. */
export interface PeopleFilter {
  readonly query: string;
  readonly roles: readonly Role[];
  readonly statuses: readonly Schemas['PersonStatus'][];
}

/**
 * Narrows the listing by name, role and status.
 *
 * A query that holds «@» is a contact, which only the core can match, so it narrows nothing
 * here and the screen shows the person that the core names.
 *
 * @param people - Every person of the organisation.
 * @param filter - The words typed and the roles and statuses chosen; none chosen keeps all.
 * @param byContact - The identifier that the core gives the typed contact, or null for none.
 * @returns The people to show, in the core's order.
 */
export function narrow(
  people: readonly PersonListItem[],
  filter: PeopleFilter,
  byContact: string | null,
): readonly PersonListItem[] {
  const query = fold(filter.query);
  return people.filter(
    (one) =>
      (query === '' ||
        (query.includes('@') ? one.person === byContact : fold(shownName(one)).includes(query))) &&
      (filter.roles.length === 0 || one.roles.some((role) => filter.roles.includes(role))) &&
      (filter.statuses.length === 0 || filter.statuses.includes(one.status)),
  );
}

/**
 * Tells whether the person signed up on a network drive and still waits for a coordinator.
 *
 * She wrote her display name when she signed up. Her computer's key counts here only once a
 * coordinator confirms her with a role, so a waiting sign-up has neither a role nor a computer
 * (UC-44 E2, D-1003).
 *
 * @param one - The person as the core gives her.
 * @returns True for a sign-up that no coordinator has confirmed.
 */
export function awaitsConfirmation(one: PersonDetail): boolean {
  return one.display_name !== null && one.roles.length === 0 && one.devices.length === 0;
}

/**
 * Tells whether the person is an entry: recorded by a coordinator, and never signed up.
 *
 * Only the person herself writes her display name and connects a computer, when she signs up.
 *
 * @param one - The person as the core gives her.
 * @returns True for an entry. An anonymised person lacks both too, and she is none.
 */
export function isEntry(one: PersonDetail): boolean {
  return one.display_name === null && one.devices.length === 0 && !isAnonymised(one);
}

/**
 * Tells whether an entry has the full name that a sign-up wrote.
 *
 * @param entry - The entry.
 * @param fullName - The sign-up's full name, empty until an exchange reads her person file.
 * @returns True for the same name, whatever its capitals and accents; never for an empty one.
 */
export function hasSameName(entry: PersonDetail, fullName: string): boolean {
  return fullName !== '' && fold(entry.full_name) === fold(fullName);
}

/**
 * Puts the entries that PACHA proposes before the others (UC-36 V11).
 *
 * @param entries - The entries, in the core's order.
 * @param fullName - The full name that the sign-up wrote.
 * @returns The entries of that name first, each group in the core's order.
 */
export function sameNameFirst(
  entries: readonly PersonDetail[],
  fullName: string,
): readonly PersonDetail[] {
  return [
    ...entries.filter((one) => hasSameName(one, fullName)),
    ...entries.filter((one) => !hasSameName(one, fullName)),
  ];
}

// Lower case and no accents, so «sofia» finds «Sofía».
function fold(text: string): string {
  return text.trim().normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase();
}

/** One figure of the strip above the table. */
export interface Count {
  readonly key: string;
  readonly value: number;
  readonly label: string;
}

/**
 * Counts the people by status, and the active ones by role.
 *
 * @param people - Every person of the organisation.
 * @returns The figures in the order of frame 53:2871.
 */
export function counts(people: readonly PersonListItem[]): readonly Count[] {
  const active = people.filter((one) => one.status === 'Active');
  const figure = (key: keyof typeof TEXTS.counts, value: number): Count => ({
    key,
    value,
    label: value === 1 ? TEXTS.countsOne[key] : TEXTS.counts[key],
  });
  const ofRole = (role: Role): Count =>
    figure(role, active.filter((one) => one.roles.includes(role)).length);
  return [
    figure('active', active.length),
    figure('inactive', people.length - active.length),
    ofRole('annotator'),
    ofRole('expert'),
    ofRole('specialist'),
    ofRole('ML practitioner'),
    ofRole('coordinator'),
  ];
}

const MINUTE = 60_000;
const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

/**
 * Says how long ago a moment was, as the Figma's «hace 2 h» does.
 *
 * @param moment - A moment that the core wrote, in UTC.
 * @param now - The present.
 * @returns Minutes within the hour, hours within the local day, days within a month, and the
 *     date after that.
 */
export function agoText(moment: string, now: Date): string {
  const then = new Date(moment);
  const minutes = Math.floor((now.getTime() - then.getTime()) / MINUTE);
  if (minutes < 1) {
    return 'hace un momento';
  }
  if (minutes < 60) {
    return `hace ${String(minutes)} min`;
  }
  const midnight = (date: Date): number =>
    new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  // Rounded, since a change of the clocks makes a day of 23 or 25 hours.
  const days = Math.round((midnight(now) - midnight(then)) / (1440 * MINUTE));
  if (days === 0) {
    return `hace ${String(Math.floor(minutes / 60))} h`;
  }
  if (days < 30) {
    return days === 1 ? 'ayer' : `hace ${String(days)} días`;
  }
  return dayText(then, now);
}

/**
 * Writes a date as «1 oct», with its year when that is not the present one.
 *
 * @param date - The date to write.
 * @param now - The present.
 * @returns The date in the screen's short form.
 */
export function dayText(date: Date, now: Date): string {
  const short = `${String(date.getDate())} ${MONTHS[date.getMonth()] ?? ''}`;
  return date.getFullYear() === now.getFullYear()
    ? short
    : `${short} ${String(date.getFullYear())}`;
}

/**
 * Gives the last synchronisation of any of a person's computers.
 *
 * @param devices - The computers connected to the person.
 * @returns The latest moment, or null for a person with no computer.
 */
export function lastSynchronised(devices: readonly ConnectedDevice[]): string | null {
  return devices.reduce<string | null>(
    (latest, one) =>
      latest === null || Date.parse(one.last_synchronised) > Date.parse(latest)
        ? one.last_synchronised
        : latest,
    null,
  );
}

/**
 * Says how far an assignment has gone.
 *
 * @param assignment - One assignment of the person.
 * @returns The percentage of its sequences done, or null when the core counts none.
 */
export function percentDone(assignment: Schemas['AssignmentSummary']): number | null {
  const { sequence_count: total, sequences_left: left } = assignment;
  if (total === null || left === null || total === 0) {
    return null;
  }
  return Math.round(((total - left) / total) * 100);
}

/** What the coordinator set in the switches of a person's page. */
export interface RoleForm {
  readonly roles: readonly Role[];
  readonly endsOn: string;
  readonly escalationDays: string;
  readonly batchDays: string;
}

/**
 * Gives the switches and fields as they start for one person, or as an entry fills them in.
 *
 * @param detail - The person whose roles the form takes.
 * @returns Her roles, with the end date and the limits of a specialist.
 */
export function formOf(detail: PersonDetail): RoleForm {
  const specialist = detail.roles.find((one) => one.role === 'specialist');
  return {
    roles: detail.roles.map((one) => one.role),
    endsOn: specialist?.ends_on ?? '',
    escalationDays: String(specialist?.escalation_days ?? ''),
    batchDays: String(specialist?.review_batch_days ?? ''),
  };
}

/**
 * Turns the switches into the changes that the core takes.
 *
 * @param held - The roles the person holds now.
 * @param form - The switches and, for a new specialist, her end date and time limits.
 * @returns The changes, null when nothing changed, or «incomplete» when a new specialist
 *     lacks her end date or a time limit (V2).
 */
export function roleChanges(
  held: readonly Role[],
  form: RoleForm,
): Schemas['PersonChanges'] | 'incomplete' | null {
  const granted = form.roles.filter((role) => !held.includes(role));
  const removed = held.filter((role) => !form.roles.includes(role));
  if (granted.length === 0 && removed.length === 0) {
    return null;
  }
  const days = [form.escalationDays, form.batchDays].map(Number);
  if (
    granted.includes('specialist') &&
    (form.endsOn === '' || days.some((value) => !Number.isInteger(value) || value < 1))
  ) {
    return 'incomplete';
  }
  return {
    roles_to_grant: granted.map((role) => {
      const specialist = role === 'specialist';
      return {
        role,
        ends_on: specialist ? form.endsOn : null,
        escalation_days: specialist ? Number(form.escalationDays) : null,
        review_batch_days: specialist ? Number(form.batchDays) : null,
        specialty: [],
      };
    }),
    roles_to_remove: removed,
    specialty: null,
    status: null,
  };
}

/**
 * Says whether any of the roles judges species, which is what a specialty is recorded for (D-768).
 *
 * @param roles - The roles held or chosen.
 * @returns True for an expert or a specialist.
 */
export function hasSpecialty(roles: readonly Role[]): boolean {
  return roles.includes('expert') || roles.includes('specialist');
}

/**
 * Gives the specialty that a save sends, which the core takes whole in place of the old one.
 *
 * Only a real change is sent. A change of specialty needs room in the cloud, so sending it with a
 * removed role would make a full cloud refuse that security act (UC-36 E12).
 *
 * @param held - The groups she holds.
 * @param chosen - The groups that the page has chosen.
 * @param roles - The roles that the page has switched on.
 * @returns The chosen groups, or null to leave her specialty alone.
 */
export function specialtyChange(
  held: readonly string[],
  chosen: readonly string[],
  roles: readonly Role[],
): string[] | null {
  const same = chosen.length === held.length && chosen.every((one) => held.includes(one));
  return hasSpecialty(roles) && !same ? [...chosen] : null;
}

/** One row of the role matrix: an action and the use cases that hold it. */
export interface MatrixRow {
  readonly action: string;
  readonly useCases: readonly string[];
}

/** One group of rows of the role matrix. */
export interface MatrixGroup {
  readonly name: string;
  readonly rows: readonly MatrixRow[];
}

const row = (action: string, ...numbers: number[]): MatrixRow => ({
  action,
  useCases: numbers.map((number) => `UC-${String(number).padStart(2, '0')}`),
});

/**
 * The actions of frame 134:13675, each with its use cases. Use cases share a row only when
 * every role holds all of them or none, so «En parte» means what the core's role matrix says;
 * «Tomar un lote y anotar» is the frame's own row, where the expert takes and does not annotate.
 */
export const MATRIX: readonly MatrixGroup[] = [
  {
    name: 'Anotar',
    rows: [
      row('Tomar un lote y anotar', 1, 2),
      row('Devolver un lote', 5),
      row('Conversar sobre una secuencia', 45),
      row('Consultar trabajo pendiente', 51),
      row('Consultar secuencias', 52),
    ],
  },
  {
    name: 'Revisar',
    rows: [
      row('Revisar dudas y vacías', 16),
      row('Corregir un campo Final', 18),
      row('Escalar una secuencia', 19),
      row('Priorizar secuencias para anotar', 20),
      row('Identificar individuos', 48),
      row('Gestionar el catálogo de individuos', 49),
    ],
  },
  {
    name: 'Coordinar',
    rows: [
      row('Partir y repartir lotes', 6, 7),
      row('Cámaras y despliegues', 12, 13),
      row('Importar, respaldar y liberar espacio', 14, 15, 41),
      row('Campañas', 35),
      row('Configurar y calibrar la regla de consenso', 37, 47),
      row('Gestionar personas y roles', 36),
      row('Campos de observación', 43),
      row('Exportar el paquete', 11),
    ],
  },
  {
    name: 'Analizar y modelos',
    rows: [
      row('Analizar observaciones', 21, 22, 23),
      row('Medir el acuerdo y las asignaciones', 9, 42),
      row('Generar conjuntos de datos', 8),
      row('Informes de conjuntos de datos y de inferencia', 38, 40),
      row('Informes de evaluación', 39),
      row('Aceptar el modelo y elegir el actual', 24, 25, 26),
      row('Importar, entrenar y evaluar modelos', 28, 29, 30, 31, 32, 34),
      row('Ejecutar el modelo', 33),
      row('Borrar pesos de un modelo', 27),
    ],
  },
  {
    name: 'En cada computadora',
    rows: [row('Sincronizar', 10), row('Seguir el trabajo en segundo plano', 50)],
  },
];

/** What one cell of the matrix says. */
export type Cell =
  | { readonly kind: 'whole' }
  | { readonly kind: 'none' }
  | { readonly kind: 'part'; readonly parts: readonly string[] };

/**
 * Says how much of one action a role may do.
 *
 * @param permissions - What the core allows the role.
 * @param useCases - The use cases of the action.
 * @returns Whole when the role may start every one in full, none when it may start none, and
 *     otherwise the part, with the phrase of each partial use case.
 */
export function cell(permissions: Schemas['RolePermissions'], useCases: readonly string[]): Cell {
  const allowed = permissions.use_cases.filter((one) => useCases.includes(one.use_case));
  if (allowed.length === 0) {
    return { kind: 'none' };
  }
  const parts = [
    ...new Set(allowed.flatMap((one) => (one.part === null ? [] : [PARTS[one.part] ?? one.part]))),
  ];
  return parts.length === 0 && allowed.length === useCases.length
    ? { kind: 'whole' }
    : { kind: 'part', parts };
}
