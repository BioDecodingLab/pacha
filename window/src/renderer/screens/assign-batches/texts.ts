/** The Spanish texts of the screen that gives batches to people (UC-07). */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

const plural = (count: number, one: string, many: string): string =>
  `${String(count)} ${count === 1 ? one : many}`;

/** The words of each state of an assignment. */
export const STATES: Readonly<Record<Schemas['AssignmentState'], string>> = {
  Issued: 'Emitida',
  'Being worked': 'En curso',
  Complete: 'Completada',
  'Handed back': 'Devuelta',
  Reassigned: 'Reasignada',
  Cancelled: 'Cancelada',
};

/** The dialog «Asignar personas» (frames 739:100936, 740:101253, 740:101773). */
export const ASSIGN = {
  open: 'Asignar personas',
  chooseFirst: 'Elige primero los lotes en la columna «Elegir».',
  level: 'Nivel: el lote entero',
  chosen: (count: number): string => plural(count, 'lote elegido', 'lotes elegidos'),
  column: 'Elegir',
  pick: (code: string): string => `Elegir ${code}`,
  title: 'Asignar personas',
  description:
    'Cada lote recibe personas; cada persona, su propia asignación. PACHA no propone ningún reparto: tú nombras.',
  loading: 'Trayendo las personas y lo que les falta a los lotes…',
  annotation: 'De anotación',
  review: 'De revisión',
  needs: (answers: number, more: number, minutes: number): string =>
    `${answers === 1 ? 'Le falta' : 'Le faltan'} ${plural(answers, 'respuesta', 'respuestas')} · admite ${plural(more, 'persona más', 'personas más')} si todas coinciden · unos ${String(minutes)} min en total.`,
  holders: (names: string, one: boolean): string => `Ya lo ${one ? 'tiene' : 'tienen'} ${names}.`,
  heldOff: (name: string, note: string): string =>
    `Fuera de la oferta: ${name} lo devolvió por un problema con los medios. «${note}»`,
  openFields: (count: number): string =>
    `Todas las personas respondieron y ${count === 1 ? 'queda' : 'quedan'} ${plural(count, 'campo abierto', 'campos abiertos')}: puedes nombrar a otra persona.`,
  people: (code: string): string => `Personas para ${code}`,
  load: (count: number): string =>
    count === 0 ? 'carga abierta: ninguna' : `carga abierta: ${String(count)}`,
  specialty: (names: string): string => `especialidad: ${names}`,
  accessEnd: (day: string): string => `acceso hasta el ${day}`,
  ownLimit: (days: number): string =>
    `tiempo límite ${plural(days, 'día', 'días')} por lote de revisión`,
  limit: (name: string): string => `Tiempo límite de ${name}, en días`,
  limitHint: 'Vacío usa su tiempo límite habitual.',
  badLimit: 'El tiempo límite es un número entero de días desde 1.',
  needsFields: (fields: number, answers: number): string =>
    `${plural(fields, 'campo pide', 'campos piden')} ${plural(answers, 'respuesta que coincida', 'respuestas que coincidan')}.`,
  unfinishable: (fields: number): string =>
    `Con estas personas, ${plural(fields, 'campo no puede', 'campos no pueden')} hacerse Final. Puedes asignar igual.`,
  noOtherExpert: (fields: number): string =>
    `${plural(fields, 'campo quedará', 'campos quedarán')} en «necesita otro experto o un especialista»: no alcanza ni con todas las personas expertas y especialistas activas.`,
  finality: (fields: number, waiting: number): string =>
    `Las personas nombradas responderían ${plural(fields, 'campo que ya es Final', 'campos que ya son Final')}.${waiting > 0 ? ` ${plural(waiting, 'campo espera', 'campos esperan')} en «necesita otro experto o un especialista».` : ''}`,
  room: (name: string, free: string, size: string): string =>
    `Aviso, no bloquea: a ${name} le quedan ${free} libres sobre los 2 GB que PACHA guarda, y los medios del lote ocupan ${size}.`,
  beforeTitle: 'Antes de confirmar',
  beforeRow: (code: string, names: string, count: number, offer: string): string =>
    `${code} para ${names}: ${count === 1 ? '1 asignación, Emitida' : `${String(count)} asignaciones, cada una Emitida`}. ${offer}`,
  staysOnOffer: (review: boolean, more: number): string =>
    `El lote sigue en la oferta de ${review ? 'revisión' : 'anotación'}, para ${String(more)} más.`,
  leavesOffer: (review: boolean): string =>
    `El lote sale de la oferta de ${review ? 'revisión' : 'anotación'}, y vuelve si las respuestas no coinciden.`,
  staysHeld: 'El lote sigue fuera de la oferta por el problema con los medios.',
  told: 'Cada persona recibe un aviso al momento y los medios del lote empiezan a llegar a su computadora.',
  frozen: 'Un lote que alguien tiene ya no se puede partir ni cambiar.',
  earlier: 'Las respuestas ya dadas no cambian: las nuevas se suman a ellas.',
  nobodyNamed: 'Nombra al menos a una persona.',
  abandon: 'Abandonar',
  confirm: 'Asignar',
  issuedTitle: 'Asignaciones emitidas',
  issuedNote: 'PACHA avisa a cada persona nombrada.',
  issuedPending: 'PACHA todavía registra algunas asignaciones; aparecerán en unos momentos.',
  issuedRow: (code: string, name: string, sequences: string): string =>
    `${code} · ${name} · ${sequences}`,
  sequences: (count: number): string => plural(count, 'secuencia', 'secuencias'),
  close: 'Volver a los lotes',
  nobody: 'Nadie activo tiene el rol que pide este lote: no se puede asignar a nadie.',
};

/** Why PACHA refuses to name a person (UC-07 E2, E3, E6 and E7). */
export const REFUSALS: Readonly<
  Record<Schemas['RefusalReason'], (name: string, field: string, others: string) => string>
> = {
  PersonInactive: (name) => `La cuenta de ${name} está inactiva y no puede recibir lotes.`,
  RoleMissing: (name) => `${name} no tiene el rol que pide este lote.`,
  AccessEnded: (name) => `El acceso de ${name} terminó.`,
  FieldNotVisible: (name, field) =>
    `${name} no puede ver el campo «${field}». Parte ese campo en un lote para los roles que pueden verlo.`,
  AlreadyHoldsBatch: (name) => `${name} ya tiene este lote.`,
  NothingLeftToAnswer: (name) => `A ${name} no le queda nada por responder en este lote.`,
  RuleNeedsNoMorePeople: (name, _field, others) =>
    `${others === '' ? 'El lote ya tiene' : `Con ${others}, el lote ya tiene`} lo que pide su regla de consenso si todas las respuestas coinciden. ${name} queda fuera.`,
  AlreadyAnswered: (name) => `${name} ya respondió esto.`,
  AlreadyFlagged: (name) => `${name} ya lo marcó.`,
};

/** The refusals of the acts, which name no person. */
export const ACT_REFUSALS: Readonly<Record<string, string>> = {
  PersonMayNotHoldBatch: 'Una persona no puede tener este lote.',
  PersonAlreadyHoldsBatch: 'Una persona ya tiene este lote.',
  BatchNoLongerOnOffer: 'Un lote ya no está en oferta: cambió mientras elegías.',
  PersonHasNothingLeftInBatch: 'A una persona no le queda nada por responder.',
  TooManyPeopleForBatch: 'Hay más personas de las que pide la regla de consenso.',
  IdleDaysBelowOne: 'Los días deben ser un número entero desde 1.',
};

/** Why a chosen batch drops out of the distribution (UC-07 E4 and E5). */
export const EXCLUSIONS: Readonly<Record<Schemas['ExclusionReason'], string>> = {
  NothingLeftToReview: 'no queda nada por revisar',
  BatchDeleted: 'se borró',
  BatchCancelled: 'se canceló',
  BatchChanged: 'cambió',
  BatchBeingChanged: 'se está cambiando',
};

/** How the line of a dropped batch says when, and who, after its reason (UC-07 E4 and E5). */
export const EXCLUDED = {
  onDay: (day: string): string => `el ${day}`,
  sinceHour: (hour: string): string => `desde las ${hour}`,
  line: (code: string, reason: string, who: string, when: string): string => {
    const details = [who, when].filter((each) => each !== '').join(', ');
    return `${code} sale del reparto porque ${reason}${details === '' ? '' : ` (${details})`}.`;
  },
};

/** The dialog of the assignments of one batch (UC-07 V1, V2, V5, V8 and V9). */
export const PEOPLE = {
  menu: 'Personas y respuestas',
  menuHint: 'Reemplazar, cancelar o descartar',
  title: (code: string): string => `Personas de ${code}`,
  description: 'Cada persona tiene su propia asignación. Una asignación nunca pasa a otra persona.',
  none: 'Nadie tiene este lote.',
  left: (count: number): string =>
    `${count === 1 ? 'falta' : 'faltan'} ${plural(count, 'secuencia', 'secuencias')}`,
  silent: (day: string): string => `sin responder desde el ${day}`,
  replace: (name: string): string => `Reemplazar a ${name}`,
  cancel: (name: string): string => `Cancelar la asignación de ${name}`,
  discard: (name: string): string => `Descartar las respuestas de ${name}`,
  replaceShort: 'Reemplazar',
  cancelShort: 'Cancelar la asignación',
  discardShort: 'Descartar las respuestas',
  release: 'Volver a ofrecer el lote',
  released: 'El lote vuelve a la oferta.',
  stillHeld: 'El lote sigue fuera de la oferta.',
  shortfall: (name: string, waiting: number, needed: string, free: string): string =>
    `A la computadora de ${name} le falta espacio y ${plural(waiting, 'secuencia espera', 'secuencias esperan')}: los medios piden ${needed} y quedan ${free} libres sobre los 2 GB.`,
  recorded:
    'PACHA guardó tu decisión. La lista la mostrará cuando llegue su registro, así que no la repitas.',
  discardRecorded:
    'PACHA guardó tu decisión. La asignación sigue Completada, y las respuestas descartadas dejan de contar cuando llegue su registro, así que no repitas el descarte.',
  close: 'Volver a los lotes',
};

/** The band of the list that names a silent assignment (frame 52:2737, UC-07 V6). */
export const SILENT = {
  title: (name: string, code: string, day: string): string =>
    `${name} no responde en ${code} desde el ${day}`,
  left: (count: number): string =>
    `Tiene ${plural(count, 'secuencia', 'secuencias')} del lote sin responder.`,
  note: 'PACHA no hace nada por sí solo: puedes reemplazar a la persona o cancelar su asignación.',
};

/** The dialogs that replace, cancel and discard (frames 61:6006, 61:6129, 563:92835). */
export const ACT = {
  replaceText:
    'Su asignación se cierra como Reasignada y quien elijas recibe una nueva; las dos personas reciben un aviso.',
  cancelText: (name: string, code: string): string =>
    `${name} deja ${code} y lo sabe al momento, con tu motivo. El lote sigue abierto y vuelve a la oferta mientras le falten personas.`,
  discardText: (code: string, answers: number | undefined): string =>
    `Su asignación en ${code} sigue Completada. Antes de decidir, mira cómo se comparan sus ${answers === undefined ? 'respuestas' : plural(answers, 'respuesta', 'respuestas')} con las de las demás personas.`,
  discardNothing: (code: string): string =>
    `Su asignación en ${code} sigue Completada. No queda ninguna respuesta suya que cuente, así que no hay nada que descartar.`,
  recent: (name: string, day: string): string =>
    `${name} respondió hace poco, el ${day}. Piénsalo antes del reemplazo.`,
  lastAnswer: (day: string, code: string): string =>
    `Respondió por última vez el ${day}, en ${code}.`,
  noAnswer: 'No ha respondido todavía.',
  by: 'Por',
  choosePerson: 'Elige a la persona',
  personOption: (name: string, roles: string, load: number): string =>
    `${name} · ${roles} · ${load === 0 ? 'nada abierto' : plural(load, 'lote abierto', 'lotes abiertos')}`,
  question: (count: number): string =>
    `¿Qué haces con sus ${plural(count, 'respuesta', 'respuestas')}?`,
  compared: 'Comparadas con las de las demás personas en las mismas secuencias',
  match: 'coincide con la respuesta que va delante',
  others: (share: string): string => `las demás entre sí: ${share}`,
  cannotJudge: 'no se puede juzgar todavía',
  keep: 'Conservarlas',
  drop: 'Descartarlas',
  keepMeaning: '«Conservarlas»: PACHA las sigue usando.',
  dropMeaning:
    '«Descartarlas»: PACHA deja de usarlas. Quedan en el historial, y quien coordina puede volver a contarlas.',
  suggestKeep:
    'PACHA sugiere conservarlas: la diferencia cabe en lo que explica el azar (prueba al 5 %).',
  suggestDiscard:
    'PACHA sugiere descartarlas: la diferencia es mayor que lo que explica el azar (prueba al 5 %).',
  suggestNothing:
    'PACHA no sugiere nada: las demás respondieron muy pocas de estas secuencias para la prueba al 5 %.',
  seeAnswers: (count: number): string =>
    `Ver sus ${plural(count, 'respuesta', 'respuestas')}, primero las que no coinciden`,
  answerColumns: {
    theirs: 'Su respuesta',
    lead: 'Delante',
    final: 'Final',
  },
  firstDiffering: 'Las primeras que no coinciden',
  hidden: (shown: number, total: number, canOpen: boolean): string =>
    `PACHA muestra ${String(shown)} de sus ${String(total)} respuestas. Las demás son de campos que aún no son Final${canOpen ? ' y que puedes abrir a propósito' : ''}.`,
  openSequence: (number: number): string =>
    `Mostrar las respuestas de la secuencia ${String(number)}`,
  openField: (number: number): string => `Mostrar el campo ${String(number)}`,
  openWarning:
    'Al mostrarlas, tus respuestas sobre ellas se cierran y otra persona las responde. ¿Mostrar?',
  confirmOpen: 'Mostrar de todos modos',
  keepHidden: 'No mostrar',
  discardEffects:
    'PACHA aplica otra vez la regla de consenso sin ellas. Los campos que dejen de ser Final vuelven a estar abiertos; el lote los necesita otra vez y vuelve a la oferta mientras le falten personas.',
  discardAgain: (name: string): string =>
    `${name} puede recibir de nuevo este lote. Si conservas todos los campos, no cambia nada.`,
  reason: 'Motivo',
  reasonHelp: (name: string): string => `${name} lo lee en su aviso.`,
  back: 'Volver',
  replace: 'Reemplazar',
  cancel: 'Cancelar la asignación',
  discardAll: 'Descartar sus respuestas',
  keepAll: 'Conservarlas',
  loading: 'Trayendo sus respuestas…',
};

/** The dialog of the days of the notice (frame 563:92883, UC-07 V7 and E9). */
export const IDLE = {
  open: 'Aviso sin respuesta',
  title: 'Aviso de asignaciones sin respuesta',
  description:
    'PACHA avisa a las personas que coordinan cuando una asignación pasa estos días sin ninguna respuesta. No hace nada por sí solo: tú decides si reemplazas a la persona, cancelas la asignación o esperas.',
  label: 'Días sin respuesta',
  unit: 'días',
  less: 'Un día menos',
  more: 'Un día más',
  hint: 'Un número entero, desde 1. Por defecto, 14. Vale para toda la organización y lo puede cambiar cualquier persona que coordine.',
  back: 'Volver',
  save: 'Guardar',
  saved: 'El plazo del aviso se guardó.',
};
