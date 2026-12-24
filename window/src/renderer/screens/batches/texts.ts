/** Every Spanish text of the screen «Lotes» and its partition (UC-06). */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** The names of the months, as periods show them. */
export const MONTHS = [
  'ene',
  'feb',
  'mar',
  'abr',
  'may',
  'jun',
  'jul',
  'ago',
  'sep',
  'oct',
  'nov',
  'dic',
] as const;

/** The months as the sentence words them, such as «mayo y junio» (frame 52:3183). */
export const LONG_MONTHS = [
  'enero',
  'febrero',
  'marzo',
  'abril',
  'mayo',
  'junio',
  'julio',
  'agosto',
  'septiembre',
  'octubre',
  'noviembre',
  'diciembre',
] as const;

/** The words that join the parts of a period of the sentence. */
export const SENTENCE_PERIOD = {
  day: (day: number, month: string): string => `${String(day)} de ${month}`,
  // Two whole months that follow one another read «y», and every other range reads «a».
  range: (first: string, last: string, pair: boolean): string =>
    `${first} ${pair ? 'y' : 'a'} ${last}`,
};

const SPANISH_LIST = new Intl.ListFormat('es', { type: 'conjunction' });

/** Such as «RIV03», «RIV03 y RIV04» or «RIV03, RIV04 y RIV05». */
export const listWords = (items: readonly string[]): string => SPANISH_LIST.format(items);

/**
 * Words a list that may hold dozens, such as the free deployments of a survey: the first two
 * names and the count of the rest once there are more than three.
 */
export const fewWords = (items: readonly string[]): string =>
  items.length > 3
    ? listWords([...items.slice(0, 2), `${String(items.length - 2)} más`])
    : listWords(items);

/** The words of the levels that a lock holds (UC-06 E3). */
export const LEVELS = {
  survey: 'la campaña',
  station: { one: 'la estación', many: 'las estaciones' },
  deployment: { one: 'el despliegue', many: 'los despliegues' },
};

/** The causes that keep sequences out, in the words of the Figma's count. */
export const LEFT_OUT_LABELS: Readonly<Record<Schemas['LeftOutReason'], string>> = {
  ScopeHoldsNone: 'Sin secuencias en el alcance',
  FiltersLeaveOut: 'Fuera por tus filtros',
  MediumUnverifiedOrUnreadable: 'Sin verificar o ilegible',
  EveryMediumInPapeleraOrErased: 'Con todos sus medios en la Papelera o borrados',
  Withdrawn: 'Retiradas de la anotación',
  HeldByOpenBatch: 'Ya en un lote abierto',
  EveryFieldFinalOrWaitingForExperts: 'Todo lo que pides ya es Final o espera a las expertas',
  RestrictedFieldKeptToCoordinators: 'Con un campo restringido solo para la coordinación',
  OnCoordinatorsList: 'En la lista de la coordinación',
};

/** The classes of difficulty. */
export const DIFFICULTY_NAMES = { easy: 'Fácil', medium: 'Media', hard: 'Difícil' } as const;

/** The reasons of a difficulty that the core names, in words. */
export const REASON_WORDS: Readonly<Record<string, string>> = {
  'uncertain models': 'modelos inseguros',
  'set by the coordinator': 'puesta por ti',
};

/** The share of day or night of a batch. */
export const DAY_NIGHT = {
  night: (share: string): string => `${share} de noche`,
  day: (share: string): string => `${share} de día`,
};

/** The message of a batch size that does not fit (UC-06 E4). */
export function sizeMessage(scope: number | undefined): string {
  return scope === undefined
    ? 'El tamaño del lote debe ser un número entero de 1 o más.'
    : `El tamaño del lote debe ser un número entero entre 1 y ${String(scope)}, las secuencias del alcance.`;
}

/** The words of a call that did not succeed. */
export const FAILURES = {
  noCore: 'El núcleo de PACHA no responde todavía. Vuelve a intentarlo en un momento.',
  notSent: 'PACHA no envió la llamada. Cierra y abre PACHA.',
  role: 'Solo la coordinación parte secuencias en lotes.',
  unknown: 'Algo de lo que pides ya no existe. Vuelve a armar la frase.',
  notBuilt: 'PACHA todavía no puede partir este pedido: quita los filtros o cambia el alcance.',
  unavailable: 'PACHA no pudo escribir en el almacén. Revisa la conexión y el espacio.',
  fault: 'PACHA no pudo completar el pedido. Vuelve a intentarlo.',
  nothingEnters: 'Nada de este alcance puede entrar en un lote. No se reserva nada.',
  // Without the names of the fields she could choose none, so the page cannot start.
  noFieldNames:
    'PACHA todavía no puede leer los campos de la organización, así que no puede partir secuencias.',
  heldUnread: 'PACHA no pudo leer qué secuencias ya están en un lote abierto.',
  unverifiedUnread: 'PACHA no pudo leer qué secuencias tienen un medio sin verificar o ilegible.',
};

const plural = (count: number, one: string, many: string): string =>
  `${String(count)} ${count === 1 ? one : many}`;

/** Such as «1 lote» or «4 lotes». */
export const batchesCount = (count: number): string => plural(count, 'lote', 'lotes');
/** Such as «1 secuencia» or «152 secuencias». */
export const sequencesCount = (count: number): string => plural(count, 'secuencia', 'secuencias');

/** The texts of the landing page «Lotes». */
export const LANDING = {
  goneBatch: 'Ese lote ya no está abierto, y la lista solo tiene los abiertos.',
  title: 'Lotes',
  subtitle: 'Aquí verás cada lote, su avance por campo y quién lo tiene.',
  loading: 'Trayendo los lotes desde el almacén de la organización…',
  loadingNote:
    'Suele tardar unos segundos; la primera vez del día puede tardar hasta medio minuto.',
  loadingLabel: 'Cargando los lotes',
  emptyTitle: 'Todavía no hay lotes',
  emptyText:
    'Un lote reúne secuencias para que alguien las anote. Primero importa una tarjeta; luego parte sus secuencias en lotes.',
  partition: 'Partir en lotes',
  importCard: 'Importar una tarjeta',
  signIn: 'Entra con tu cuenta para partir secuencias en lotes.',
  retry: 'Volver a intentar',
};

/** The texts of the sentence and its filters. */
export const PHRASE = {
  title: 'Partir en lotes',
  subtitle: 'Arma la frase y PACHA propone los lotes. Nada se crea hasta que aceptes.',
  cardLabel: 'Tu pedido',
  lead: 'Quiero lotes de',
  in: 'en',
  of: 'de',
  by: ', por',
  end: '.',
  surveyLabel: 'Campaña',
  surveyPrompt: 'elige una campaña',
  scopeLabel: 'Alcance',
  wholeSurvey: 'toda la campaña',
  stations: 'Estaciones',
  deployments: 'Despliegues',
  prioritised: 'El conjunto priorizado por las expertas',
  prioritisedText: (count: number, by: string, on: string): string =>
    `${sequencesCount(count)}, liberado por ${by} el ${on}`,
  prioritisedShort: 'el conjunto priorizado',
  nothingChosen: 'elige el alcance',
  periodLabel: 'Periodo',
  anyPeriod: 'cualquier periodo',
  periodFrom: 'Desde',
  periodTo: 'Hasta',
  usePeriod: 'Usar este periodo',
  clearPeriod: 'Cualquier periodo',
  periodHalf: 'Escribe las dos fechas del periodo.',
  periodBackwards: 'El periodo empieza después de terminar: corrige las fechas.',
  byRank: 'por orden de rango, de',
  criterionLabel: 'Criterio',
  criteria: { ByCard: 'tarjeta', ByStation: 'estación', AtRandom: 'azar' },
  sizeLabel: 'Tamaño',
  sizeText: (size: string): string => `${size} secuencias`,
  sizeInput: 'Secuencias por lote',
  useSize: 'Usar este tamaño',
  lastSize: (size: number): string => `${sequencesCount(size)}: el tamaño que usaste la última vez`,
  locked: (holder: string, shared: string, asked: string, since: string): string => {
    const request = asked === shared ? ',' : ` y pidió ${asked},`;
    return `${holder} reservó ${shared} desde las ${since}${request} con todos los campos: no puedes pedir esa parte mientras tanto.`;
  },
  someone: 'otra persona de la organización',
  lockedOption: (holder: string): string => `reservada por ${holder}`,
  kindLabel: 'Tipo de lote',
  annotation: 'De anotación',
  review: 'De revisión',
  fieldsTitle: 'Campos que piden los lotes',
  fieldsHelp: 'Marca al menos un campo.',
  finalIn: (count: number, scope: number | undefined): string => {
    if (count === 0) {
      return 'ninguna es Final todavía';
    }
    return scope === undefined
      ? `${String(count)} ya son Final`
      : `${String(count)} de ${String(scope)} ya son Final`;
  },
  refused: {
    FinalEverywhere: 'ya es Final en todas: no se pide',
    Restricted: 'restringido',
  },
  restricted: (names: string): string =>
    `${names}: un campo restringido solo lo ve y lo responde la coordinación, y las expertas y los especialistas cuando ella lo permite. El que la coordinación se reserva solo puede ir en un lote propio, que esta pantalla todavía no arma.`,
  dependencies:
    'Un campo trae consigo los campos de los que depende, donde aún no son Final, y los de esos a su vez. Conteo, sexo, etapa de vida e individuo traen la especie.',
  noFields: 'Elige la campaña para ver los campos que puedes pedir.',
  removeFilter: (name: string): string => `Quitar el filtro ${name}`,
  addFilter: (name: string): string => `+ ${name}`,
};

/** The filters of a request, with the words of their chips and choices. */
export const FILTERS = {
  camera: { chip: 'cámara', title: 'Cámara' },
  observation_type: { chip: 'especie o tipo', title: 'Especie o tipo' },
  confidence_band: { chip: 'confianza', title: 'Confianza' },
  day_or_night: { chip: 'día o noche', title: 'Día o noche' },
  difficulty: { chip: 'dificultad', title: 'Dificultad' },
  field_state: { chip: 'estado de los campos', title: 'Estado de los campos' },
  individually_identified: { chip: 'especies con individuos', title: 'Especies con individuos' },
} as const;

/** The choices of each filter. */
export const FILTER_CHOICES = {
  observation_type: [
    ['animal', 'Animales'],
    ['person', 'Personas'],
    ['vehicle', 'Vehículos'],
  ],
  confidence_band: [
    ['Sure', 'Segura (0,80 o más)'],
    ['Unsure', 'Insegura (de 0,50 a menos de 0,80)'],
    ['VeryUnsure', 'Muy insegura (menos de 0,50)'],
    ['WithoutProposal', 'Sin propuesta'],
  ],
  day_or_night: [
    ['Day', 'De día'],
    ['Night', 'De noche'],
  ],
  field_state: [
    ['AlreadyFinal', 'Ya Final'],
    ['StillMissing', 'Aún falta'],
  ],
  individually_identified: [
    ['true', 'Solo las especies que se identifican por individuo'],
    ['false', 'Solo las demás especies'],
  ],
} as const;

/** The count of the sequences that enter. */
export const ENTERING = {
  title: 'Entran',
  inScope: 'En el alcance',
  total: (count: number): string => `${sequencesCount(count)} entran`,
  cut: (batches: number, size: number): string =>
    ` · ${batchesCount(batches)} de hasta ${String(size)}`,
  nothing: 'Ninguna secuencia puede entrar con este pedido: no se reserva nada.',
  fixSize: ' · corrige el tamaño',
  waiting: 'PACHA cuenta las secuencias cuando la frase esté completa.',
  proposing: 'Preparando la propuesta…',
};

/** The sentence of her reservation, in the parts that the screen weighs apart. */
export interface Reservation {
  /** What is reserved and for whom. */
  readonly lead: string;
  /** How long it stays so (D-535, D-904). */
  readonly rest: string;
  /** The time left before the lock lapses. */
  readonly left: string;
}

/** The texts of the table of the proposal. */
export const TABLE = {
  title: (batches: number, sequences: number): string =>
    `Propuesta: ${batchesCount(batches)}, ${sequencesCount(sequences)}`,
  columns: {
    batch: 'Lote',
    card: 'Tarjeta y cámaras',
    period: 'Periodo',
    sequences: 'Sec.',
    proposals: 'Propuestas',
    night: 'Noche',
    difficulty: 'Dificultad',
    priority: 'Prioridad',
    blind: 'Ciego',
  },
  batch: (index: number): string => `Lote ${String(index + 1)}`,
  asks: (fields: readonly string[]): string => `pide ${fields.join(', ')}`,
  mark: (name: string): string => `Marcar ${name}`,
  camera: (cameras: string): string => `cámara ${cameras}`,
  noCard: 'Varias tarjetas',
  yes: 'Sí',
  no: 'No',
  hidden: 'Ocultas',
  none: '—',
  difficultyMenu: (name: string, value: string): string =>
    `Dificultad de ${name}: ${value}. Cambiar`,
  blindSwitch: (name: string): string => `${name} a ciegas`,
  markAll: 'Marcar todos los lotes',
  rank: (priority: number): string => `rango ${String(priority)}`,
  unproven:
    'El modelo actual está «sin probar»: toma con cautela la confianza, el orden y la dificultad.',
  reservedFor: (levels: readonly string[], set: boolean, left: string): Reservation => {
    const whole = set
      ? 'El conjunto priorizado queda reservado'
      : 'Toda la campaña queda reservada';
    const several = levels.length > 1;
    let lead = `${whole} para ti`;
    let covered = set ? ', sean cuales sean los filtros' : '';
    if (levels.length > 0) {
      lead = `${listWords(levels)} ${several ? 'quedan reservadas' : 'queda reservada'} para ti`;
      covered = ', con todas sus secuencias, sea cual sea el periodo o los filtros';
    }
    const freed = several ? 'Se liberan' : 'Se libera';
    return {
      lead,
      rest: `mientras particionas${covered}. Las demás coordinadoras lo ven en menos de 5 segundos. ${freed} al aceptar o abandonar, o tras 10 minutos sin que tu computadora responda:`,
      left: `quedan ${left}`,
    };
  },
  marked: (names: string): string => `${names} marcado`,
  nothingMarked: 'Marca un lote para cambiarlo',
  move: 'Mover secuencias',
  split: 'Dividir',
  merge: 'Unir',
  actions: 'Cambiar la propuesta',
  unverified: (count: number): string =>
    `${sequencesCount(count)} con un medio sin verificar o ilegible: ${count === 1 ? 'queda' : 'quedan'} fuera. Se reparan en`,
  showUnverified: 'Ver esas secuencias',
  repair: 'Importar medios',
  abandon: 'Abandonar',
  accept: 'Aceptar la partición',
};

/** The problems that keep a medium out (UC-06 E5). */
export const MEDIUM_PROBLEMS: Readonly<Record<Schemas['MediaProblem'], string>> = {
  Unverified: 'sin verificar',
  Unreadable: 'ilegible',
  NotOnThisComputer: 'no está en este equipo',
  MarkedLost: 'marcado como perdido',
  Erased: 'borrado',
  Retained: 'retenido',
};

/** The texts of the dialog that moves or splits sequences (UC-06 V1). */
export const MOVE = {
  moveTitle: (batch: string): string => `Mover secuencias de ${batch}`,
  splitTitle: (batch: string): string => `Dividir ${batch}`,
  moveText: (summary: string): string => `${summary}. Marca las que pasan a otro lote.`,
  splitText: (summary: string): string => `${summary}. Marca las que pasan a un lote nuevo.`,
  summary: (card: string, period: string, count: number): string =>
    `${card} · ${period} · ${sequencesCount(count)}`,
  all: (count: number): string => `Marcar las ${String(count)} que ves`,
  narrowTime: 'Mostrar por día o noche',
  everyTime: (count: number): string => `Todas · ${String(count)}`,
  byDay: (count: number): string => `De día · ${String(count)}`,
  byNight: (count: number): string => `De noche · ${String(count)}`,
  narrowCamera: 'Mostrar por cámara',
  everyCamera: 'Todas las cámaras',
  cameraName: (name: string): string => `Cámara ${name}`,
  day: 'de día',
  night: 'de noche',
  marked: (count: number): string => (count === 1 ? '1 marcada' : `${String(count)} marcadas`),
  sequence: (index: number): string => `Secuencia ${String(index + 1)}`,
  proposal: (value: string, confidence: string): string => `${value} ${confidence}`,
  noProposal: 'sin propuesta',
  shiftHint: 'Con la tecla de mayúsculas',
  shiftHintRest: 'y un clic marcas un tramo. El lote que las recibe las ordena por fecha.',
  crossTitle: 'Las fechas se cruzarán.',
  crossText: (source: string, target: string): string =>
    ` ${source} y ${target} ya no serán bloques de días seguidos, como los corta PACHA. Puedes mover igual.`,
  neverEmpty: (batch: string): string =>
    `Un lote no se queda vacío: si marcas todas las secuencias de ${batch}, no puedes moverlas.`,
  to: 'Moverlas a',
  // Why the list of targets lacks a batch of the proposal (D-513).
  onlyAlike: (reasons: readonly string[]): string => {
    const rule = 'Solo lotes que piden los mismos campos y son igual de ciegos';
    return reasons.length === 0 ? `${rule}.` : `${rule}: ${reasons.join('; ')}.`;
  },
  leftOutBlind: (batch: string): string => `${batch} no está, porque es a ciegas`,
  leftOutSighted: (batch: string): string => `${batch} no está, porque no es a ciegas`,
  leftOutFields: (batch: string): string => `${batch} no está, porque pide otros campos`,
  option: (batch: string, card: string, period: string): string => `${batch} · ${card} · ${period}`,
  noTarget: 'Ningún otro lote pide los mismos campos y es igual de ciego.',
  back: 'Volver',
  move: (count: number): string =>
    count === 0 ? 'Mover secuencias' : `Mover ${sequencesCount(count)}`,
  split: (count: number): string => `Separar ${sequencesCount(count)}`,
  close: 'Cerrar',
  failed: 'PACHA no hizo el cambio.',
};

/** The texts of the dialog of the sequences that open batches hold (UC-06 E2). */
export const HELD = {
  title: (count: number): string =>
    `${sequencesCount(count)} ya ${count === 1 ? 'está' : 'están'} en un lote abierto`,
  batch: (code: string, holders: string, complete: number, total: number): string =>
    `Están en ${code}${holders === '' ? '' : `, que tiene ${holders}`}: ${String(complete)} de sus ${String(total)} secuencias están completas.`,
  rest: 'No entran en los lotes nuevos; quedan libres cuando están completas, o si cancelas ese lote o liberas lo que nadie respondió.',
  understood: 'Entendido',
  close: 'Cerrar',
};

/** The texts of a level that another coordinator locked (UC-06 E3). */
export const LOCKED = {
  title: 'Otra coordinadora reservó parte de lo que pides',
  unknown: 'Acota tu alcance o espera a que la libere.',
  taken: (holder: string, asked: string, since: string): string =>
    `${holder} reservó ${asked} desde las ${since}`,
  body: (hers: string, shared: string, only: string | undefined): string => {
    const way = only === undefined ? 'Espera' : `Pide solo ${only}, que nadie reservó, o espera`;
    return `Pidió todos los campos. Tu pedido, ${hers}, comparte con esa reserva ${shared}. ${way}: su reserva vence 10 minutos después de que su computadora deje de responder.`;
  },
  only: (codes: string): string => `Pedir solo ${codes}`,
  wait: 'Esperar',
  changeScope: 'Cambiar el alcance',
};

/** The words of a lapsed lock, and of an acceptance that shows no batches (UC-06 E6). */
export const NOTICES = {
  // Shown while PACHA asks for the lock again, and beside a lock that the core cannot describe.
  lapsed: 'Tu reserva se venció y no se creó ningún lote.',
  // Spanish contracts «de el» to «del», as in «del despliegue».
  takenTitle: (hers: string): string =>
    `Tu reserva ${hers.startsWith('el ') ? `del ${hers.slice(3)}` : `de ${hers}`} venció`,
  taken: (
    silentSince: string,
    lapsedAt: string,
    holder: string,
    asked: string,
    since: string,
    shared: string,
    acceptedAt: string | undefined,
  ): string => {
    const end =
      acceptedAt === undefined
        ? 'PACHA no creó ningún lote.'
        : `Aceptaste a las ${acceptedAt} y PACHA no creó ningún lote.`;
    return `Tu computadora dejó de responder a las ${silentSince}, y tu reserva venció a las ${lapsedAt}. ${holder} reservó ${asked} a las ${since}: los dos pedidos comparten ${shared}. ${end}`;
  },
  untouchedTitle: (hers: string): string => `Tu reserva venció, pero nadie tocó ${hers}`,
  changedTitle: 'Tu reserva venció y la propuesta cambió',
  sameTitle: 'Tu reserva venció y la propuesta es la misma',
  heldTitle: 'Otra coordinadora tuvo reservada parte de lo que pides',
  again:
    'No se creó ningún lote. PACHA volvió a reservar para ti y rehizo la propuesta con las secuencias que ningún lote abierto tiene ahora.',
  nothingChanged: 'No cambió nada.',
  counted: (sequences: number, batches: number): string =>
    `${sequencesCount(sequences)} en ${batchesCount(batches)}`,
  figures: (before: string, after: string): string => `Cambió: antes ${before}, ahora ${after}.`,
  sameFigures: 'Cambiaron las secuencias o los campos de algún lote.',
  lostChanges: 'Tus cambios a la propuesta se perdieron: vuelve a hacerlos.',
  // The level holds nothing that could enter a new batch, so there is no change to redo.
  emptied:
    'No se creó ningún lote. Ninguna secuencia puede entrar ya, así que PACHA no reservó nada.',
  lostForGood: 'Tus cambios a la propuesta se perdieron.',
  createdUnseen: (why: string): string => `PACHA creó los lotes, pero no pudo mostrarlos. ${why}`,
};

/** The card of a request that nothing can enter (UC-06 E1, frame 237:23356). */
export const NOTHING = {
  title: 'Ninguna secuencia entra',
  text: 'No hay secuencias que partir con este alcance y estos filtros.',
  clear: 'Quitar los filtros',
};

/** The same card for a review request, which counts doubtful fields (UC-06 E1.1). */
export const NOTHING_REVIEW = {
  title: 'Ninguna duda entra',
  text: 'No hay campos dudosos que partir con este alcance y estos filtros.',
  clear: 'Quitar los filtros',
};

/** The card of a batch size that does not fit (UC-06 E4, frame 237:23962). */
export const BAD_SIZE = 'Corrige el tamaño para ver la propuesta.';

/** The texts of the batches that the acceptance created (UC-06 main.4). */
export const CREATED = {
  title: (count: number): string =>
    count === 1 ? 'Se creó 1 lote' : `Se crearon ${String(count)} lotes`,
  // Batches that do not count have no rows in the core, so the page has none to number.
  notCountedTitle: 'Tus lotes no cuentan',
  subtitle: 'Cada lote tiene su código. Repártelos o deja que las anotadoras los tomen.',
  notCounted:
    'Otra coordinadora llegó primero al almacén: estos lotes quedan en el historial, sin contar.',
  earlier: (act: string): string => `Antes: ${act}.`,
  code: 'Lote y campaña',
  card: 'Tarjeta y cámaras',
  period: 'Periodo y secuencias',
  asks: 'Campos y propuestas',
  difficulty: 'Noche, dificultad y prioridad',
  progress: 'Avance y pendientes',
  carries: 'Con propuestas',
  carriesNone: 'Sin propuestas',
  noPriority: 'Sin prioridad',
  complete: (share: string): string => `${share} completas`,
  final: (field: string, final: number, asked: number): string =>
    `${field}: ${String(final)} de ${String(asked)} Final`,
  needed: (answers: number, minutes: number): string => {
    const missing = answers === 1 ? 'Falta 1 respuesta' : `Faltan ${String(answers)} respuestas`;
    return `${missing} · unos ${String(minutes)} min`;
  },
  seeWaiting: 'Ver lo que falta',
  seeWaitingOf: (code: string): string => `Ver lo que falta de ${code}`,
  waitingTitle: (code: string): string => `Lo que falta de ${code}`,
  holders: (names: string): string =>
    names === '' ? 'Nadie lo tiene todavía.' : `Lo tiene: ${names}.`,
  reading: 'Leyendo las secuencias pendientes…',
  nothingWaiting: 'Ninguna secuencia espera.',
  waitingField: (field: string, count: number): string =>
    `${field}: ${sequencesCount(count)} por responder`,
  close: 'Cerrar',
  again: 'Partir otras secuencias',
  done: 'Volver a Lotes',
  list: 'Lotes creados',
};
