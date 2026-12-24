/**
 * The Spanish words of the screen «Secuencias» (UC-52), as its Figma frames write them
 * (975:186454, 976:187118 and the case screens of 980:187130).
 */

import type { components } from '../../../shared/api/schema.ts';
import { countLabel } from '../import-card/format.ts';

type Schemas = components['schemas'];

/** The words of the screen's heading and of its tabs. */
export const LIST = {
  title: 'Secuencias',
  signIn: 'Entra con tu cuenta para consultar las secuencias.',
  subtitle: (survey: string): string =>
    `${survey} · Busca secuencias y abre una para ver todo lo que PACHA sabe de ella. ` +
    'Consultar no cambia nada.',
  noSurvey: 'Aún no hay secuencias: se crean al importar medios.',
  tabs: 'Qué consultar',
  all: 'Todas',
  queue: 'Cola de revisión',
  imports: 'Importaciones',
  partition: 'Partir estas secuencias',
  reviewPartition: 'Hacer lotes de revisión con estos campos',
  loading: 'Leyendo…',
} as const;

/** The words of the filters and of the sort order. */
export const FILTERS = {
  code: 'Buscar por código',
  stations: 'Estaciones',
  confidence: 'Confianza del modelo',
  batch: 'Lote',
  period: 'Periodo',
  from: 'Desde',
  to: 'Hasta',
  more: 'Más filtros',
  deployments: 'Despliegues',
  removeDeployments: 'Quitar los despliegues elegidos',
  removePeriod: 'Quitar el periodo elegido',
  survey: 'Campaña',
  camera: 'Cámara',
  dayOrNight: 'Día o noche',
  difficulty: 'Dificultad',
  fieldState: 'Estado de los campos',
  observationType: 'Especie o tipo',
  individuals: 'Especies con individuos',
  where: 'Dónde está',
  card: 'Tarjeta',
  answeredBy: 'Quién respondió',
  any: 'Cualquiera',
  order: 'Orden',
  remove: (label: string): string => `Quitar «${label}»`,
} as const;

/** The places of a sequence that the list narrows by. */
export const WHERE: Readonly<Record<Schemas['SequenceWhere'], string>> = {
  InOpenAnnotationBatch: 'En un lote abierto',
  InNoBatch: 'En ningún lote abierto',
  WithDoubtfulFields: 'Con dudas en la cola de revisión',
  WithMediumUnverified: 'Con un medio sin verificar',
};

/** The four orders of the list (UC-52 V4). */
export const ORDERS: Readonly<Record<Schemas['SequenceOrder'], string>> = {
  CameraOrder: 'el de la cámara',
  MostRecentFirst: 'las más recientes primero',
  ModelConfidenceLowestFirst: 'confianza del modelo, la menor primero',
  MostAnswersMissingFirst: 'las que más respuestas faltan primero',
};

/** The footer of the list, which names its order. */
export const ORDERED_BY: Readonly<Record<Schemas['SequenceOrder'], string>> = {
  CameraOrder: 'en el orden de la cámara',
  MostRecentFirst: 'las más recientes primero',
  ModelConfidenceLowestFirst: 'por confianza del modelo, la menor primero',
  MostAnswersMissingFirst: 'las que más respuestas faltan primero',
};

/** The words of each confidence band of a proposal (D-500). */
export const BANDS: Readonly<Record<'Sure' | 'Unsure' | 'VeryUnsure', string>> = {
  Sure: 'Segura',
  Unsure: 'Insegura',
  VeryUnsure: 'Muy insegura',
};

/** The words of a field's state. */
export const STATES: Readonly<Record<Schemas['FieldState'], string>> = {
  Unannotated: 'Sin respuestas',
  Open: 'Abierto',
  Final: 'Final',
};

/** The words of the list, its columns and its empty state. */
export const TABLE = {
  count: (count: number): string => (count === 1 ? '1 secuencia' : `${String(count)} secuencias`),
  withProposal: (count: number): string => `${String(count)} con propuesta`,
  inOpenBatch: (count: number): string => `${String(count)} en un lote abierto`,
  doubtful: (count: number): string => `${String(count)} con dudas en la cola de revisión`,
  code: 'Código',
  station: 'Estación y cámara',
  when: 'Fecha y hora',
  proposal: 'Mejor propuesta',
  fields: 'Campos',
  batch: 'Lote abierto',
  doubts: 'Dudas en la cola',
  open: 'Abrir',
  openSequence: (code: string): string => `Abrir ${code}`,
  media: (count: number): string => (count === 1 ? '1 medio' : `${String(count)} medios`),
  untested: 'sin probar',
  noProposal: 'Sin propuesta',
  noBatch: 'En ningún lote abierto',
  none: '—',
  allUnanswered: 'Todos: Sin respuestas',
  others: 'Los demás: Sin respuestas',
  footer: (count: number, order: string): string => `${TABLE.count(count)}, ${order}`,
  nothingTitle: 'Ninguna secuencia cumple todo lo que pides',
  leftOut: (label: string, count: number): string =>
    `El filtro que más deja fuera es «${label}»: sin él ${count === 1 ? 'entraría' : 'entrarían'} ` +
    `${TABLE.count(count)}.`,
  emptyScope: 'No hay nada en este alcance: cambia la campaña, las estaciones o el periodo.',
  readAnswers: (person: string): string => `Leer las respuestas de ${person} una por una`,
} as const;

/** The words of the period of the scope. */
export const PERIOD = {
  between: (from: string, to: string): string => `del ${from} al ${to}`,
  since: (from: string): string => `desde el ${from}`,
  until: (to: string): string => `hasta el ${to}`,
} as const;

/** The words of the foot of a table that shows one page of its rows. */
export const PAGES = {
  range: (first: number, last: number, total: string): string =>
    `${String(first)}–${String(last)} de ${total}`,
} as const;

/** The words of the review queue (UC-52 V2). */
export const QUEUE = {
  reason: 'Motivo',
  field: 'Campo',
  count: (count: number): string =>
    count === 1 ? '1 campo dudoso' : `${String(count)} campos dudosos`,
  outside: (count: number): string =>
    count === 1
      ? '1 espera fuera de un lote de revisión'
      : `${String(count)} esperan fuera de un lote de revisión`,
  note: 'Nadie los responde desde aquí: las expertas revisan en lotes de revisión.',
  sequence: 'Secuencia',
  since: 'Espera desde',
  where: 'Dónde espera',
  waitingOutside: 'Fuera de un lote de revisión',
  held: (code: string): string => `En el lote de revisión ${code}`,
  heldUnnamed: 'En un lote de revisión',
  another: 'Espera otra experta o un especialista',
  openField: (code: string, field: string): string => `Abrir ${code}, ${field}`,
  nothingTitle: 'Ningún campo dudoso cumple lo que pides',
  leftOut: (label: string, count: number): string => `Sin «${label}» habría ${QUEUE.count(count)}.`,
} as const;

/** The words of the imports of a survey (UC-52 V1). */
export const IMPORTS = {
  search: 'Buscar una tarjeta',
  count: (count: number): string => (count === 1 ? '1 tarjeta' : `${String(count)} tarjetas`),
  note: 'Importar medios crea las secuencias; aquí solo se ven.',
  card: 'Tarjeta',
  period: 'Periodo',
  imported: 'Importada',
  sequences: 'Secuencias',
  unverified: 'Sin verificar',
  model: 'Propuestas del modelo',
  see: 'Ver',
  seeCard: (card: string): string => `Ver las secuencias de ${card}`,
  unverifiedCount: (count: number): string => TABLE.count(count),
  computer: (name: string): string => `en ${name}`,
  afterImport: 'Tras importarla',
  notRun: 'Sin ejecutar',
  empty: 'No hay tarjetas importadas en esta campaña.',
  nothingTitle: 'Ninguna tarjeta cumple lo que buscas',
  leftOut: (label: string, count: number): string =>
    `Sin «${label}» habría ${IMPORTS.count(count)}.`,
} as const;

/** The words of a model run that has not finished. */
export const RUNS: Readonly<Record<Schemas['InferenceRunState'], string>> = {
  Queued: 'En cola',
  Running: 'En ejecución',
  'Waiting for room': 'Esperando espacio',
  'Out on an HPC': 'En un HPC',
  Interrupted: 'Interrumpida',
  Finished: IMPORTS.afterImport,
  Failed: 'Falló',
};

/** The words of the dialog «Partir estas secuencias» (UC-52 V3). */
export const PARTITION = {
  title: 'Partir estas secuencias',
  reviewTitle: 'Hacer lotes de revisión',
  description: 'Se abre una nueva partición con lo que la partición puede llevar.',
  scope: 'Alcance',
  carried: 'Pasa',
  uncarried: 'No pasa',
  nothing: 'Ningún filtro',
  everything: 'Todo lo que filtras pasa.',
  unknown: 'PACHA no pudo averiguarlo.',
  note: 'En la partición solo entran las secuencias que ningún lote abierto tiene.',
  reviewNote: 'La partición toma los campos dudosos de la cola de revisión.',
  back: 'Volver',
  open: 'Abrir la partición',
  deployments: (codes: string): string => `Los despliegues ${codes}`,
  wholeSurvey: 'Toda la campaña',
  withPeriod: (scope: string, period: string): string => `${scope}, ${period}`,
  stations: (codes: string): string => `Estaciones ${codes}`,
  uncarriedWords: (filter: string, reason: string): string => `${filter}. ${reason}`,
  uncarriedNames: {
    code: { title: 'El código', reason: 'La partición no filtra por código.' },
    card: { title: 'La tarjeta', reason: 'La partición no filtra por tarjeta.' },
    batch: { title: 'El lote', reason: 'La partición no filtra por lote.' },
    where: { title: 'Dónde está', reason: 'La partición lo decide por sí misma.' },
    answered_by: {
      title: 'Quién respondió',
      reason: 'La partición no filtra por quién respondió.',
    },
  },
} as const;

/** The words of one sequence (UC-52 step 4). */
export const SEQUENCE = {
  back: 'Volver a la lista',
  previous: 'Anterior',
  next: 'Siguiente',
  place: (place: number, total: number): string => `${String(place)} de ${String(total)}`,
  doubts: (count: number): string =>
    count === 1 ? '1 duda en la cola de revisión' : `${String(count)} dudas en la cola de revisión`,
  unreadableBadge: (count: number): string =>
    count === 1 ? 'Un medio no se puede leer' : `${String(count)} medios no se pueden leer`,
  awayBadge: 'Sin conexión: las fotos esperan la nube',
  noProposalBadge: 'Sin propuesta',
  photo: 'Foto',
  clip: 'Vídeo',
  medium: (kind: string, place: number, total: number): string =>
    `${kind} ${String(place)} de ${String(total)}`,
  inBin: 'En la Papelera',
  lost: 'Perdida',
  erased: 'borrado',
  erasedBecause: (reason: string): string => `Archivo borrado: ${reason}`,
  unreadable: (name: string): string => `${name} no se puede leer`,
  unreadableText: 'No pasó su verificación, y la copia de la nube tampoco se puede leer.',
  unreadableNote: (names: string, several: boolean): string =>
    `La secuencia no entra en ningún lote hasta que ${names} ` +
    `${several ? 'se restauren' : 'se restaure'} desde el respaldo verificado, en Importar ` +
    'medios. Un medio sin ninguna copia se marca como perdido, y la secuencia se anota con los ' +
    'demás, marcada incompleta.',
  lostTitle: (name: string): string => `${name} · sin ninguna copia`,
  lostText: 'La secuencia se anota con los demás medios, marcada incompleta.',
  binnedTitle: (name: string): string => `${name} · en la Papelera`,
  binnedText: 'Esta computadora no tiene una copia que se pueda abrir.',
  toImport: 'Ir a Importar medios',
  away: 'Los medios de esta secuencia no están en esta computadora',
  awayText: 'Llegan cuando la nube responda.',
  awayNote:
    'Sin conexión con la nube. Ves lo que esta computadora tiene de la secuencia desde la ' +
    'última sincronización: sus campos, sus respuestas y su historial.',
  boxes: (boxes: number, media: number, tracks: number): string =>
    `Cajas del detector: ${String(boxes)} en ${String(media)} medios; ` +
    (tracks === 1 ? '1 pista.' : `${String(tracks)} pistas.`),
  noBoxes: 'Sin cajas del detector en esta secuencia.',
  deployment: 'Despliegue',
  station: 'Estación',
  habitat: 'Hábitat',
  height: 'Altura',
  coordinates: 'Coordenadas',
  camera: 'Cámara',
  card: (code: string): string => `tarjeta ${code}`,
  metres: (metres: number): string => `${countLabel(Math.round(metres))} m`,
  exactPlace: 'El lugar exacto sale de la carpeta de coordinación: solo la coordinación lo ve.',
  proposals: 'Propuestas del modelo',
  proposal: (value: string, confidence: string): string => `${value} · ${confidence}`,
  noProposals: 'Sin propuestas',
  whoRuns:
    'Ningún modelo se ha ejecutado sobre esta secuencia: lo ejecuta una persona practicante de ' +
    'ML o quien coordina. Si la secuencia entra antes en un lote, la computadora de quien la ' +
    'anota prepara sus propuestas mientras trabaja.',
  untestedModel: 'El modelo actual está marcado «sin probar».',
} as const;

/** Why a sequence has no proposal (UC-52 V9). */
export const NO_PROPOSALS: Readonly<Record<Schemas['NoProposalsReason'], string>> = {
  ImportedBeforeAutomaticRun:
    'Su tarjeta se importó antes de que PACHA ejecutara los modelos tras cada importación.',
  RunNotFinished: 'La ejecución tras importar la tarjeta no ha terminado.',
  RunCancelled: 'La ejecución tras importar la tarjeta se canceló.',
  WaitingForNewCurrentModel: 'Espera un nuevo modelo actual.',
};

/** The words of the fields, their answers and what hides them. */
export const FIELDS = {
  title: 'Campos y respuestas',
  queued: (reason: string): string => `En la cola de revisión: ${reason}`,
  marked: 'El campo que abriste desde la cola',
  restricted: 'Campo restringido',
  // The core counts only the answers that count, so a field with a count of zero may still hold
  // discarded ones (D-967).
  answers: (count: number): string => {
    if (count === 0) {
      return 'Ninguna respuesta que cuente';
    }
    return count === 1 ? '1 respuesta' : `${String(count)} respuestas`;
  },
  agree: 'que coinciden',
  disagree: 'que no coinciden',
  hidden: (count: number, agreement: string): string => {
    // At zero the field may hold no answer at all, so the sentence must not say that one exists.
    if (count === 0) {
      return `${FIELDS.answers(count)}. Si hay alguna, está oculta.`;
    }
    return agreement === ''
      ? `${FIELDS.answers(count)}. Quién respondió qué está oculto.`
      : `${FIELDS.answers(count)}, ${agreement}. Quién respondió qué está oculto.`;
  },
  finalClosed: (count: number): string => `${FIELDS.answers(count)}.`,
  show: 'Mostrar las respuestas',
  showOf: (field: string): string => `Mostrar las respuestas de ${field}`,
  see: 'Ver las respuestas',
  seeOf: (field: string): string => `Ver las respuestas de ${field}`,
  notCounted: (reason: string): string => `No cuenta: ${reason}.`,
  notCountedWithoutReason: 'No cuenta.',
  notBlind: 'No ciega',
  warnTitle: 'Antes de mostrar las respuestas',
  warnReview:
    'Si las muestras, este campo sale de tu trabajo de revisión y lo responde otra persona ' +
    'experta.',
  warnAnswer:
    'Si las muestras, tus respuestas en esta secuencia se cierran y las demás personas la ' +
    'responden.',
  warnAnswerExpert: 'Además, todos sus campos salen de tu trabajo de revisión.',
  warnFinal:
    'Si las ves, este campo no se sortea para tus comprobaciones al azar y, si se reabre, sale ' +
    'de tu trabajo de revisión.',
  confirm: 'Mostrar',
  failed: 'No se pudieron abrir las respuestas. Vuelve a intentarlo.',
} as const;

/**
 * Why an answer does not count, by the core's value of `NotCountedReason`. The schema types the
 * value as a text, so a test holds these keys to the values of the core.
 */
export const NOT_COUNTED: Readonly<Record<string, string>> = {
  'role or access ended': 'su rol o su acceso había terminado',
  'assignment closed': 'la asignación estaba cerrada',
  'discarded by a coordinator': 'quien coordina la descartó',
  'failed the consistency rules': 'no cumple las reglas de coherencia',
  'named an individual of a corrected species': 'nombra un individuo de una especie corregida',
  'given after her answers closed': 'llegó después de que sus respuestas se cerraran',
};

/** The words of the batches, the doubts and the conversation (UC-52 V6 and V7). */
export const BATCHES = {
  title: 'Lotes',
  now: 'Ahora',
  before: 'Antes',
  none: 'Ningún lote la ha tenido.',
  noOther: 'Ningún otro lote la tuvo.',
  noOpen: 'Ningún lote abierto la tiene.',
  line: (
    code: string,
    kind: string,
    holders: { readonly words: string; readonly count: number },
    share: number,
  ): string =>
    `${code}, lote de ${kind}. ` +
    (holders.count === 0
      ? 'Nadie lo tiene. '
      : `${holders.count === 1 ? 'Lo tiene' : 'Lo tienen'}: ${holders.words}. `) +
    `${String(Math.round(share * 100))} % completo.`,
  annotation: 'anotación',
  review: 'revisión',
  unnamed: 'Un lote que no se pudo leer.',
  see: 'Ver en «Lotes»',
  seeBatch: (code: string): string => `Ver en «Lotes» ${code}`,
} as const;

/** The words of the doubts and their conversation. */
export const DOUBTS = {
  title: 'Dudas',
  author: (name: string, role: string): string => `${name} (${role})`,
  waiting: (count: number): string => `${String(count)} en la cola de revisión`,
  none: 'Ningún campo está en la cola de revisión.',
  line: (field: string, reason: string): string =>
    `${field} · ${reason}. Una persona experta la responde en un lote de revisión.`,
  read: 'Leer la conversación',
  readOf: (field: string): string => `Leer la conversación de ${field}`,
  conversation: (field: string): string => `Conversación de la duda · ${field}`,
  hidden: 'La conversación queda oculta hasta que muestres las respuestas o respondas.',
  nobody: 'Nadie ha escrito todavía.',
  erased: 'mensaje eliminado',
  escalated: (from: string, to: string): string => `${from} la pasó a ${to}.`,
  instant: (seconds: number): string => `segundo ${String(seconds)}`,
  write: 'Escribir aquí es de Conversar sobre una secuencia.',
  openConversations: 'Abrir en Conversaciones',
} as const;

/** The words of the history of a sequence (IFR-5). */
export const HISTORY = {
  title: 'Historial',
  camera: (count: number): string => `La cámara tomó la secuencia: ${TABLE.media(count)}.`,
  imported: (person: string, card: string): string =>
    `${person} importó ${['la tarjeta', card].filter(Boolean).join(' ')}.`,
  importedUnnamed: (card: string): string =>
    `Se importó ${['la tarjeta', card].filter(Boolean).join(' ')}.`,
  model: 'PACHA ejecutó un modelo sobre la secuencia.',
  entered: (code: string): string => `Entró en el lote ${code}.`,
  enteredUnnamed: 'Entró en un lote cuyo código no se pudo leer.',
  answered: (person: string): string => `${person} respondió.`,
  opened: (person: string): string =>
    `${person} abrió la respuesta de las expertas a su duda: sus respuestas se cerraron.`,
} as const;

/** The words of a person's answers, one by one (UC-52 V8). */
export const PERSON = {
  banner: (person: string, differing: number): string =>
    `Lees las respuestas de ${person} una por una: ` +
    (differing === 0
      ? 'ninguna difiere de lo que más respondieron las demás.'
      : `primero ${TABLE.count(differing)} en que difiere de lo que más respondieron las demás.`),
  title: (person: string): string => `Respuestas de ${person}, junto a las demás`,
  differs: 'Difiere',
  agrees: 'Coincide',
  leading: 'Lo que más respondieron las demás',
  noLeading: 'Ninguna respuesta va primero',
  differsIn: (fields: string): string => `Difiere en ${fields}`,
  final: 'Final',
  notFinal: 'Aún no',
  hidden: 'Sus respuestas aquí están ocultas hasta que muestres las del campo.',
  leave: 'Dejar de leer sus respuestas',
  empty: 'No hay respuestas suyas que puedas leer en esta campaña.',
} as const;

/** What to call someone or something whose name the window could not read. */
export const UNNAMED = {
  person: 'Una persona',
  field: 'Campo',
  station: 'Estación',
  camera: 'Cámara',
} as const;
