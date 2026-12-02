/**
 * The Spanish texts of the cameras screen, in sentence case (CODING_RULES §3).
 *
 * The screen keeps every text here, so a change of wording touches one file. The days reuse
 * the surveys screen's format, «2 jun 2026», so both screens write a day alike.
 */

import { formatDay } from '../surveys/texts.ts';
import type { CameraEventKind, CameraListKind, CameraState } from './camera-view.ts';

export { formatDay };

/** The Spanish name of each state, as frame 54:4113 writes it (D-621). */
export const STATE_LABELS: Readonly<Record<CameraState, string>> = {
  Registered: 'Registrada',
  Deployed: 'Desplegada',
  Faulty: 'Dañada',
  Lost: 'Perdida',
  Retired: 'De baja',
};

/**
 * The legend of the state bar, which inflects by count as frames 54:4113 and 688:93313 do:
 * «Perdida 1» beside «Dañadas 0».
 */
export const STATE_LEGEND: Readonly<
  Record<CameraState, { readonly one: string; readonly many: string }>
> = {
  Deployed: { one: 'Desplegada', many: 'Desplegadas' },
  Registered: { one: 'Registrada, lista', many: 'Registradas, listas' },
  Faulty: { one: 'Dañada', many: 'Dañadas' },
  Lost: { one: 'Perdida', many: 'Perdidas' },
  Retired: { one: 'De baja', many: 'De baja' },
};

/**
 * Writes one entry of the state bar's legend, such as «Perdida 1» or «Dañadas 0».
 *
 * @param state - The state.
 * @param count - How many cameras hold it.
 * @returns The state's word for that count, then the count.
 */
export function legendEntry(state: CameraState, count: number): string {
  const words = STATE_LEGEND[state];
  return `${count === 1 ? words.one : words.many} ${String(count)}`;
}

/** Each event's name and the change of state it makes, as frame 694:95711 writes them. */
export const EVENT_TEXTS: Readonly<
  Record<CameraEventKind, { readonly label: string; readonly change: string }>
> = {
  registered: { label: 'Registrada', change: 'Entra en la lista como Registrada.' },
  'retrieved and working': {
    label: 'Retiro, funciona',
    change: 'Desplegada → Registrada. La recogió del campo y funciona.',
  },
  'retrieved and failed': {
    label: 'Retiro con falla',
    change: 'Desplegada → Dañada. La recogió del campo porque falla.',
  },
  'not found at a visit': {
    label: 'No estaba en la visita',
    change: 'Desplegada → Perdida. Fue a la estación y no la encontró.',
  },
  lost: { label: 'Perdida', change: 'Desplegada → Perdida. Se perdió en el campo.' },
  stolen: { label: 'Robada', change: 'Desplegada → Perdida. Se la robaron.' },
  'fails a check before going out': {
    label: 'Falla en la revisión',
    change: 'Registrada → Dañada. La revisó antes de llevarla al campo y no funciona.',
  },
  repaired: {
    label: 'Reparada',
    change: 'Dañada → Registrada. Volvió de la reparación y funciona.',
  },
  'written off': {
    label: 'Dada de baja',
    change: 'Dañada o Perdida → De baja. No tiene arreglo, o no va a volver.',
  },
  'withdrawn from use': {
    label: 'Sale de uso',
    change: 'Registrada → De baja. Funciona, pero la organización deja de usarla.',
  },
  recovered: { label: 'Encontrada', change: 'Perdida → Registrada. Apareció y funciona.' },
  'recovered damaged': {
    label: 'Encontrada dañada',
    change: 'Perdida → Dañada. Apareció, pero no funciona.',
  },
  correction: { label: 'Corrección', change: 'Corrige el evento anterior.' },
};

/**
 * Writes the event that left a camera Faulty or Lost as «Dónde» names it, in lower case, as
 * frames 693:95465 and 691:94529 write «retiro con falla el 2 jun» and «no estaba el 28 abr».
 *
 * @param kind - The event.
 * @returns The event's words, such as «retiro con falla».
 */
export function whereEventWords(kind: CameraEventKind): string {
  return kind === 'not found at a visit'
    ? 'no estaba'
    : EVENT_TEXTS[kind].label.toLocaleLowerCase('es');
}

/** The name of each recorded list, for the panel of a new name (frame 693:94412). */
export const LIST_TEXTS: Readonly<
  Record<CameraListKind, { readonly field: string; readonly fresh: string; readonly none: string }>
> = {
  Make: { field: 'Marca', fresh: 'Marca nueva', none: 'Sin marca' },
  Model: { field: 'Modelo', fresh: 'Modelo nuevo', none: 'Sin modelo' },
  Owner: { field: 'Dueño', fresh: 'Dueño nuevo', none: 'Sin dueño' },
};

/**
 * Joins words in Spanish: «a», «a y b», «a, b y c».
 *
 * @param words - The words.
 * @returns The joined words.
 */
export function joinWords(words: readonly string[]): string {
  if (words.length < 2) {
    return words.join('');
  }
  return `${words.slice(0, -1).join(', ')} y ${words.at(-1) ?? ''}`;
}

/**
 * Writes a count with its noun, singular for one.
 *
 * @param count - The count.
 * @param one - The noun for one, such as «cámara».
 * @param many - The noun for any other count, such as «cámaras».
 * @returns The count and its noun, such as «1 cámara».
 */
export function counted(count: number, one: string, many: string): string {
  return `${String(count)} ${count === 1 ? one : many}`;
}

/** The make and model of a camera, or «Sin marca ni modelo» when neither is recorded. */
export function makeAndModel(make: string | null, model: string | null): string {
  const words = [make, model].filter((word): word is string => word !== null && word !== '');
  return words.length === 0 ? 'Sin marca ni modelo' : words.join(' ');
}

/** The texts of the screen and its dialogs. */
export const TEXTS = {
  screenTitle: 'Cámaras',
  screenDescription: (cameras: number, deployed: number): string =>
    `${counted(cameras, 'cámara', 'cámaras')} · ${counted(deployed, 'desplegada', 'desplegadas')}`,
  noMember: 'Entra con tu cuenta para ver las cámaras.',
  loading: 'Leyendo las cámaras…',
  retry: 'Volver a intentarlo',
  registerOne: 'Registrar cámara',
  registerMany: 'Registrar varias desde una lista',
  statsLabel: 'Estados de las cámaras',
  statsNote: 'cámaras · en qué estado está cada una',
  listTitle: 'Todas las cámaras',
  search: 'Buscar cámara',
  stateFilter: 'Estado',
  ownerFilter: 'Dueño',
  showDeleted: 'Mostrar las borradas',
  columnCamera: 'Cámara',
  columnMakeModel: 'Marca y modelo',
  columnOwner: 'Dueño',
  columnState: 'Estado',
  columnWhere: 'Dónde',
  columnAction: 'Acción',
  event: 'Evento',
  eventOf: (identifier: string): string => `Registrar un evento de ${identifier}`,
  openCamera: (identifier: string): string => `Ver la historia de ${identifier}`,
  ready: 'lista para desplegar',
  noPlace: 'sin despliegue',
  deleted: 'Borrada',
  needsFix: 'Necesita un arreglo',
  restore: 'Restaurar',
  restoreOf: (identifier: string): string => `Restaurar ${identifier}`,
  emptyTitle: 'Todavía no hay cámaras',
  emptyText: 'Registra la primera, o varias desde la lista de tu hoja de cálculo.',
  noMatchTitle: 'Ninguna cámara coincide',
  noMatchText: 'Cambia la búsqueda o los filtros.',
  pageRange: (first: number, last: number, total: number): string =>
    total === 0 ? '0 de 0' : `${String(first)}–${String(last)} de ${String(total)}`,
  // The history panel (frame 688:93313).
  historyEyebrow: 'Historia de la cámara',
  pickCamera: 'Elige una cámara de la lista para ver su historia.',
  factIdentifier: 'Identificador',
  factMakeModel: 'Marca y modelo',
  factSerial: 'Número de serie',
  factOwner: 'Dueño',
  factState: 'Estado',
  factWhere: 'Dónde',
  factComment: 'Comentario',
  stateSince: (state: string, day: string): string => `${state} desde el ${formatDay(day)}`,
  noOwner: 'Sin dueño',
  noComment: 'Sin comentario',
  correctData: 'Corregir datos',
  delete: 'Borrar',
  recordEvent: 'Registrar un evento',
  deployments: 'Despliegues, del más reciente al primero',
  noDeployments: 'Ningún despliegue la nombra todavía.',
  current: 'en curso',
  events: 'Eventos',
  undoLast: 'Deshacer el último evento',
  changeResult: 'Cambiar el resultado del retiro',
  correctGrouping: 'Corregir la agrupación del registro',
  eventRow: (event: string, state: string | undefined): string =>
    state === undefined ? event : `${event} → ${state}`,
  // A correction's row names the event it undid and that event's day (688:93313, 691:93543).
  undidRow: (event: string, day: string): string => `Deshizo "${event}" del ${formatDay(day)}`,
  whereDeployed: (place: string, day: string): string => `${place}, desde el ${formatDay(day)}`,
  whereSince: (state: string, day: string): string =>
    `${state.toLocaleLowerCase('es')} desde el ${formatDay(day)}`,
  whereEvent: (event: string, day: string): string => `${event} el ${formatDay(day)}`,
  whereLost: (place: string, event: string): string => `${place}, ${event}`,
  deployedAt: (place: string): string => `Desplegada en ${place}`,
  // V6 and E7: what the photos of a card say (frames 691:94059 and 693:94999).
  proposalTitle: (card: string): string => `Las fotos de la tarjeta ${card} dicen la marca`,
  proposalText: (found: string, identifier: string): string =>
    `Dicen ${found}. ¿Lo guardas para ${identifier}? Nada cambia sin tu confirmación.`,
  useProposal: 'Usar estos datos',
  keepAsIs: 'Dejar como está',
  mismatchTitle: (card: string): string => `Las fotos de la tarjeta ${card} dicen otro modelo`,
  mismatchText: (found: string, identifier: string, recorded: string): string =>
    `Dicen ${found}, pero ${identifier} está registrada como ${recorded}. La tarjeta puede estar en otro despliegue, o los datos de la cámara están mal.`,
  useMismatch: 'Corregir con lo que dicen las fotos',
  serial: (serial: string): string => `número de serie ${serial}`,
  proposalSaved: (identifier: string): string => `${identifier} guarda los datos de las fotos.`,
  // Register and correct (frames 61:6538 and 693:94412).
  registerTitle: 'Registrar una cámara',
  registerDescription: 'Queda Registrada, lista para desplegar.',
  correctTitle: (identifier: string): string => `Corregir los datos de ${identifier}`,
  correctDescription: 'Cambia solo lo que está mal; la historia de la cámara queda igual.',
  identifier: 'Identificador',
  identifierHint: 'El que lleva pintado la cámara.',
  identifierMissing: 'Escribe el identificador que lleva pintado la cámara.',
  serialNumber: 'Número de serie',
  comment: 'Comentario',
  commentPlaceholder: 'Opcional: de dónde vino, qué tiene de particular',
  add: 'Añadir…',
  chooseMakeFirst: 'Elige primero la marca.',
  closeName: (typed: string, recorded: string): string =>
    `¿Quisiste decir «${recorded}»? «${typed}» se parece a «${recorded}», que ya está en la lista.`,
  useRecorded: (recorded: string): string => `Usar «${recorded}»`,
  addAnyway: (typed: string): string => `Añadir «${typed}» igual`,
  dontAdd: 'No añadir',
  newNameMissing: 'Escribe el nombre nuevo o elige uno de la lista.',
  newNameChecked: (typed: string): string => `«${typed}» se añade a la lista al guardar.`,
  listsNote:
    'El dueño, la marca y el modelo son opcionales. Son listas: «Añadir…» suma uno nuevo, y PACHA avisa si se parece a otro.',
  holderTaken: (identifier: string, what: string): string => `Ya existe: ${identifier} es ${what}.`,
  holderDeleted: (identifier: string): string => `${identifier} es de una cámara borrada.`,
  restoreHolder: (identifier: string): string =>
    `¿Restaurar ${identifier} con su historia en lugar de registrar una nueva?`,
  keepIdentifier: (identifier: string): string => `Usar ${identifier} para la nueva`,
  keptIdentifier: (identifier: string): string =>
    `La cámara nueva usará ${identifier}; si restauras la borrada, PACHA le propondrá otro identificador.`,
  editedMeanwhile: (identifier: string): string =>
    `Otra persona cambió ${identifier} mientras editabas. Ves la cámara como está ahora; haz tu cambio otra vez.`,
  register: 'Registrar la cámara',
  saveChanges: 'Guardar los cambios',
  cancel: 'Cancelar',
  registered: (identifier: string): string => `${identifier} quedó Registrada.`,
  corrected: (identifier: string): string => `${identifier} guardó sus datos nuevos.`,
  // Record an event (frames 61:6588 and 694:95711).
  eventTitle: (identifier: string): string => `Registrar un evento de ${identifier}`,
  eventDescription: (what: string, state: string): string => `${what} · ahora está ${state}`,
  whatHappened: 'Qué le pasó',
  possibleFrom: (identifier: string, state: string, events: string): string =>
    `${identifier} está ${state}: desde ahí caben ${events}.`,
  nothingFits: (identifier: string, state: string): string =>
    `${identifier} está ${state}: ningún evento de esta lista cabe desde ahí.`,
  visitsForm:
    'Un retiro se registra en el formulario de visitas, con la tarjeta que sale, la que entra y la cámara que la reemplaza. «Cámaras» no lo guarda.',
  openVisits: 'Ir a Campañas y despliegues',
  date: 'Fecha',
  allowedDates: (earliest: string, latest: string): string =>
    `Entre el ${formatDay(earliest)} y el ${formatDay(latest)}, hoy.`,
  dateMissing: 'Escribe la fecha del evento.',
  dateOutside: (earliest: string, latest: string): string =>
    `Las fechas permitidas van del ${formatDay(earliest)} al ${formatDay(latest)}: desde su último evento, o el inicio de su despliegue actual, hasta hoy.`,
  lastWorking: 'Último día que funcionó',
  lastWorkingHint:
    'Su última revisión en el campo. El despliegue termina ese día, y las noches siguientes no cuentan en el esfuerzo.',
  lastWorkingMissing: 'Escribe el último día en que se vio funcionar.',
  lastWorkingEarly: (earliest: string): string =>
    `No antes del ${formatDay(earliest)}: el inicio del despliegue o su última foto con hora confirmada. Las fotos sin hora confirmada no cuentan.`,
  reason: 'Motivo',
  reasonHint: 'Solo la coordinación ve el motivo.',
  reasonMissing: 'Escribe por qué sale de uso.',
  reasonSuggestion: 'Devuelta a su dueño',
  saveEvent: 'Guardar el evento',
  eventSaved: (identifier: string, event: string): string =>
    `${identifier} guardó el evento «${event}».`,
  eventNotAllowed: (identifier: string): string =>
    `Ese evento ya no cabe en el estado de ${identifier}. Elige uno de los que caben ahora.`,
  // Undo the last event (V5, V7, frames 688:93313, 691:93543 and 691:94529).
  undoTitle: (event: string, identifier: string): string =>
    `¿Deshacer «${event}» de ${identifier}?`,
  undoTitleOfLast: (identifier: string): string => `¿Deshacer el último evento de ${identifier}?`,
  undoDescription: (day: string | undefined): string =>
    day === undefined
      ? 'Solo el último evento que sigue en pie.'
      : `Solo el último evento, del ${formatDay(day)}.`,
  undoReturns: (identifier: string, state: string, event: string): string =>
    `${identifier} vuelve a ${state}, como estaba antes de «${event}».`,
  undoReopens: 'Su despliegue vuelve a quedar abierto.',
  undoNights: (nights: number): string =>
    `${counted(nights, 'noche vuelve', 'noches vuelven')} al esfuerzo.`,
  undoNewer: (place: string, day: string): string =>
    `El despliegue más nuevo en ${place}, desde el ${day}, se borra y se puede restaurar; su cámara vuelve al estado de antes.`,
  undoKeeps: 'Los dos eventos quedan en su historia, y este deshacer no se puede deshacer.',
  undoConfirm: 'Deshacer el evento',
  offerTitle: '¿El error fue solo el resultado del retiro?',
  offerRetrieval: (identifier: string, day: string, result: string): string =>
    `${identifier} se retiró el ${formatDay(day)} con «${result}».`,
  offerText:
    'Si el resultado quedó mal escrito, cámbialo en lugar de deshacer el retiro: la cámara toma el estado del nuevo resultado, y la historia guarda los dos eventos.',
  offerRefusedTitle: '¿El error fue el resultado del retiro?',
  offerRefusedText:
    'Si el resultado quedó mal escrito, cámbialo: la cámara toma el estado del nuevo resultado, el despliegue y sus fotos no cambian, y la historia guarda los dos eventos.',
  undone: (identifier: string, state: string): string =>
    `${identifier} volvió a ${state}. Su historia guarda los dos eventos.`,
  lastEventChanged: (identifier: string): string =>
    `Otra persona registró un evento de ${identifier} mientras confirmabas. Nada cambió; ves la cámara como está ahora.`,
  // Refusals of E8 and E9 (frame 693:95465).
  refusedUndo: 'No se puede deshacer',
  refusedChange: 'No se puede cambiar el resultado',
  refusalMedia: (refused: string, place: string, day: string): string =>
    `${refused}: el despliegue en ${place}, desde el ${day}, ya tiene fotos o videos.`,
  refusalMediaProof: 'Prueban que el evento sí pasó.',
  refusalLater: (refused: string, identifier: string, place: string, day: string): string =>
    `${refused}: ${identifier} tiene un despliegue posterior al evento, en ${place} desde el ${day}.`,
  refusalLaterUndo: 'Deshacerlo dejaría dos despliegues activos.',
  refusalFix: 'Si hay que corregir los despliegues, se hace en «Campañas y despliegues».',
  refusalEnded: (place: string): string =>
    `El resultado del retiro de su despliegue terminado en ${place} se corrige en «Campañas y despliegues».`,
  close: 'Cerrar',
  // Change a retrieval's result (V8, frame 691:95092).
  resultTitle: (identifier: string): string => `¿Cambiar el resultado del retiro de ${identifier}?`,
  resultDescription: 'Corrige un resultado mal escrito.',
  resultChange: (identifier: string, from: string, to: string): string =>
    `${identifier} pasa de ${from} a ${to}.`,
  resultLeave: (nights: number): string =>
    `${counted(nights, 'noche sale', 'noches salen')} del esfuerzo de su despliegue.`,
  resultReturn: (nights: number): string =>
    `${counted(nights, 'noche vuelve', 'noches vuelven')} al esfuerzo de su despliegue.`,
  resultKeeps:
    'Las fotos y videos de la estación quedan como están, y la historia guarda el primer resultado y la corrección.',
  resultConfirm: 'Cambiar el resultado',
  resultChanged: (identifier: string, state: string): string =>
    `${identifier} ahora está ${state}.`,
  // Delete (E3).
  deleteTitle: (identifier: string): string => `¿Borrar ${identifier}?`,
  deleteDescription: 'Sale de las listas y no se puede desplegar otra vez; se puede restaurar.',
  deleteNoDeployments: 'Ningún despliegue la nombra.',
  deleteNamed: (count: number): string =>
    `${counted(count, 'despliegue la nombra', 'despliegues la nombran')}; conservan su enlace y la muestran como borrada:`,
  deleteOpen:
    'El despliegue abierto sigue abierto hasta su próxima visita, con la cámara en su estado, y sus tarjetas se siguen importando.',
  deleteNoneOpen: 'Ninguno sigue abierto.',
  open: 'abierto',
  deleteConfirm: 'Borrar la cámara',
  deletedNotice: (identifier: string): string =>
    `${identifier} salió de las listas. Se puede restaurar.`,
  // Restore and undo the restore (V4).
  restoreTitle: (identifier: string): string => `¿Restaurar ${identifier}?`,
  restoreDescription: 'Vuelve a las listas en el estado que tenía antes de borrarla.',
  noConflicts: 'PACHA no encontró conflictos con lo que se registró después del borrado.',
  conflictIdentifier:
    'Otra cámara usa ahora su identificador. PACHA propone otro, que puedes cambiar.',
  conflictUnresolved: (what: string): string =>
    `${what} Ningún arreglo lo resuelve, así que PACHA no puede restaurarla.`,
  newIdentifier: 'Identificador nuevo',
  restoreConfirm: 'Restaurar la cámara',
  restoreRefused: 'Un conflicto quedó sin arreglo; PACHA no restauró la cámara.',
  restoredNotice: (identifier: string): string => `${identifier} volvió a las listas.`,
  undo: 'Deshacer',
  undoRestoreTitle: (identifier: string): string => `¿Deshacer la restauración de ${identifier}?`,
  undoRestoreDescription: 'Deshace la restauración y sus arreglos en un solo acto.',
  undoRestoreConfirm: 'Deshacer la restauración',
  undoRestoreBlocked: (what: string): string => `No se puede deshacer: ${what} depende de ella.`,
  deletedAgain: (identifier: string): string => `${identifier} vuelve a estar borrada.`,
  identifierReturns: (identifier: string): string =>
    `Vuelve su identificador de antes, ${identifier}.`,
  restoreUndone: (identifier: string): string => `${identifier} volvió a estar borrada.`,
  // Many from a list (V3).
  manyTitle: 'Registrar varias cámaras desde una lista',
  manyDescription: 'Pega las filas de tu hoja de cálculo; PACHA revisa cada una antes de guardar.',
  rowsLabel: 'Filas de la hoja',
  rowsHint:
    'Una cámara por fila: identificador, marca, modelo y dueño, separados por tabulador o punto y coma. Solo el identificador es obligatorio.',
  rowsMissing: 'Pega al menos una fila con su identificador.',
  readRows: 'Revisar las filas',
  backToRows: 'Volver a las filas',
  rowWillRegister: 'Se registra',
  rowRefused: (what: string): string => `Ya existe: es ${what}`,
  rowLeftOut: 'Queda fuera',
  rowChoice: (identifier: string): string => `Qué hacer con ${identifier}`,
  rowRestore: (identifier: string): string => `Restaurar la borrada ${identifier}`,
  rowAsNew: 'Registrarla como nueva',
  rowLeaveOut: 'Dejarla fuera',
  rowsCount: (count: number): string => `Registrar ${counted(count, 'cámara', 'cámaras')}`,
  rowsSaved: (registered: number, refused: number): string =>
    `${counted(registered, 'cámara registrada', 'cámaras registradas')}; ${counted(refused, 'fila rechazada', 'filas rechazadas')}.`,
  rowsRestoreFailed: (identifier: string): string =>
    `${identifier} no se restauró: ábrela en las borradas para ver su conflicto.`,
  columnRow: 'Fila',
  columnOutcome: 'Qué hará PACHA',
  // Correct the register's grouping (V9).
  groupingTitle: (identifier: string): string => `Corregir la agrupación de ${identifier}`,
  groupingDescription:
    'Escribe cómo la anotó el equipo de campo en el registro; todas las visitas que la escriben así pasan a esta cámara.',
  spelling: 'Cómo la anotó el equipo de campo',
  spellingMissing: 'Escribe la forma en que aparece en el registro, por ejemplo «RIV CT 22».',
  groupingConfirm: 'Mover sus visitas',
  groupingSaved: (spelling: string, identifier: string): string =>
    `Las visitas que dicen «${spelling}» ahora son de ${identifier}.`,
} as const;

/** The words of each conflict of a restore (D-674). */
export const CONFLICT_TEXTS = {
  IdentifierTaken: 'Otra cámara usa ahora su identificador.',
  CameraUnavailable: 'La cámara no está disponible.',
  PeriodOverlap: 'Su periodo se cruza con el de otro despliegue.',
  NameTaken: 'Otro registro usa ahora su nombre.',
} as const;

/** The texts of the failures that every operation shares, one per status. */
export const FAILURE_TEXTS = {
  role: 'Tu rol no permite este cambio: registrar, cambiar, borrar y restaurar cámaras es de la coordinación.',
  unknown: 'Esa cámara ya no existe en PACHA.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición, y nada cambió.',
  fault: 'PACHA encontró un error y no cambió nada.',
} as const;
