/**
 * The Spanish texts of the home and of the search, after the frames of UC-51 (52:2415,
 * 48:1489, 191:16621, 191:16740, 191:16815 and 136:13303), kept apart so that the code holds
 * no screen text.
 */

import type { components } from '../../../shared/api/schema.ts';

type Role = components['schemas']['Role'];
type ItemKind = components['schemas']['PendingItemKind'];
type ItemWarning = components['schemas']['ItemWarning'];
type MatchKind = components['schemas']['MatchKind'];

/** The label of the screen in the sidebar, the breadcrumbs and the window's title. */
export const HOME_LABEL = 'Inicio';

/** The role that a card of «Lo siguiente, por rol» names, in the one form of «Personas». */
export const ROLE_LABEL: Readonly<Record<Role, string>> = {
  annotator: 'Anotador',
  expert: 'Experto',
  specialist: 'Especialista',
  coordinator: 'Coordinador',
  'ML practitioner': 'Practicante de ML',
};

/** The title of each kind of pending item; the count goes beside it. */
export const ITEM_TITLE: Readonly<Record<ItemKind, string>> = {
  BatchSequencesLeft: 'Secuencias que te quedan',
  AnswerToDoubt: 'Respuestas a tus dudas',
  ReviewBatchDoubts: 'Dudas que esperan tu revisión',
  CorrectionAsked: 'Campos Final con pedido de corrección',
  EvaluationAwaitingDecision: 'Evaluaciones por revisar',
  ModelAwaitingDecision: 'Modelos que esperan tu aceptación',
  ConversationNamingHer: 'Mensajes que te nombran',
  SequencesToPrioritise: 'Secuencias para priorizar',
  UntestedModelReminder: 'Meses en uso de un modelo marcado «sin probar»',
  EscalatedSequence: 'Escaladas a ti',
  NamedReviewBatch: 'Dudas de un lote a tu nombre',
  AccessEnding: 'Tu acceso termina',
  WorkByStage: 'Trabajo por etapa',
  IdleAssignment: 'Asignaciones sin respuesta',
  LateActsGroup: 'Respuestas tardías',
  RefusedActs: 'Actos rechazados',
  MemberAwaitingRole: 'Miembros que esperan un rol',
  FieldNeedingAnotherExpert: 'Campos que «necesita otro experto o un especialista»',
  ClientPlacesUsed: 'De los 100 lugares del cliente de Google sin verificar, usados',
  FoundingStepsLeft: 'Pasos que faltan para preparar la organización',
  RegisterNotesYearlyLine: 'La pregunta del año sobre las notas y los audios',
  ClientSecretRenewal: 'Días para que venza el secreto del cliente',
  RunInProgress: 'Ejecuciones en curso',
  EvaluationFinished: 'Evaluaciones terminadas',
  PendingRetrainingRequest: 'Pedidos de reentrenamiento «Pendiente»',
  FailedRunOrEvaluation: 'Ejecuciones o evaluaciones fallidas',
  InterruptedRunOrEvaluation: 'Ejecuciones o evaluaciones interrumpidas',
};

/** The title of an item whose count is one, where Spanish needs the singular. */
export const ITEM_TITLE_ONE: Partial<Readonly<Record<ItemKind, string>>> = {
  BatchSequencesLeft: 'Secuencia que te queda',
  AnswerToDoubt: 'Respuesta a tus dudas',
  ReviewBatchDoubts: 'Duda que espera tu revisión',
  CorrectionAsked: 'Campo Final con pedido de corrección',
  EvaluationAwaitingDecision: 'Evaluación por revisar',
  ModelAwaitingDecision: 'Modelo esperando tu aceptación',
  ConversationNamingHer: 'Mensaje que te nombra',
  SequencesToPrioritise: 'Secuencia para priorizar',
  UntestedModelReminder: 'Mes en uso de un modelo marcado «sin probar»',
  EscalatedSequence: 'Escalada a ti',
  NamedReviewBatch: 'Duda de un lote a tu nombre',
  IdleAssignment: 'Asignación sin respuesta',
  LateActsGroup: 'Respuesta tardía',
  RefusedActs: 'Acto rechazado',
  MemberAwaitingRole: 'Miembro que espera un rol',
  FieldNeedingAnotherExpert: 'Campo que «necesita otro experto o un especialista»',
  ClientPlacesUsed: 'De los 100 lugares del cliente de Google sin verificar, usado',
  FoundingStepsLeft: 'Paso que falta para preparar la organización',
  ClientSecretRenewal: 'Día para que venza el secreto del cliente',
  RunInProgress: 'Ejecución en curso',
  EvaluationFinished: 'Evaluación terminada',
  PendingRetrainingRequest: 'Pedido de reentrenamiento «Pendiente»',
  FailedRunOrEvaluation: 'Ejecución o evaluación fallida',
  InterruptedRunOrEvaluation: 'Ejecución o evaluación interrumpida',
};

/**
 * The name of each stage that the core counts, keyed by the subject of its `WorkByStage` item;
 * the core sends the stage's identifier and no screen text (D-1063).
 */
export const STAGE_NAME: Readonly<Partial<Record<string, string>>> = {
  OpenBatches: 'Lotes abiertos',
  DoubtsInReview: 'Dudas en revisión',
  FinalFields: 'Campos Final',
};

/**
 * The words for each reason for which a group of late acts waits for a coordinator, keyed by the
 * value of `NotCountedReason` that ends the item's subject (D-370, D-1063).
 */
export const LATE_REASON: Readonly<Partial<Record<string, string>>> = {
  'assignment closed': 'asignación cerrada',
  'failed the consistency rules': 'reglas de coherencia incumplidas',
  'given after her answers closed': 'respuestas ya cerradas',
  'role or access ended': 'rol o acceso terminado',
};

/** A sentence that tells what an item of some kinds asks, beside what the item names. */
export const ITEM_NOTE: Partial<Readonly<Record<ItemKind, string>>> = {
  LateActsGroup: 'Un grupo que espera que lo cuentes o lo dejes.',
  RefusedActs: 'Ninguna coordinadora puede contarlos.',
  ClientPlacesUsed: 'Cada persona que se registra ocupa un lugar.',
  ClientSecretRenewal: 'Renuévalo antes de que venza.',
  FailedRunOrEvaluation: 'Esperan que las reintentes.',
  InterruptedRunOrEvaluation: 'Esperan que las reintentes.',
};

/** The note of an item whose count is one, where the plural note would read wrong. */
export const ITEM_NOTE_ONE: Partial<Readonly<Record<ItemKind, string>>> = {
  RefusedActs: 'Ninguna coordinadora puede contarlo.',
  FailedRunOrEvaluation: 'Espera que la reintentes.',
  InterruptedRunOrEvaluation: 'Espera que la reintentes.',
};

/** The note of the client's places once they near the limit or reach it (UC-44 E14). */
export const PLACES_NOTE: Readonly<Record<ItemWarning, string>> = {
  ClientPlacesNearLimit: 'Pasaste los 80.',
  ClientFull:
    'El cliente está lleno: Google no admite a nadie más. Reemplázalo y envía el código nuevo a quien espera.',
};

/** The verb of the button of an item; a kind without its own says «Abrir». */
export const ITEM_VERB: Partial<Readonly<Record<ItemKind, string>>> = {
  AnswerToDoubt: 'Ver la conversación',
  ReviewBatchDoubts: 'Revisar',
  CorrectionAsked: 'Revisar',
  EvaluationAwaitingDecision: 'Revisar',
  EscalatedSequence: 'Revisar',
  NamedReviewBatch: 'Revisar',
  ConversationNamingHer: 'Leer',
  ModelAwaitingDecision: 'Decidir',
  SequencesToPrioritise: 'Priorizar',
  PendingRetrainingRequest: 'Atender',
  RunInProgress: 'Ver',
  EvaluationFinished: 'Ver',
  FailedRunOrEvaluation: 'Reintentar',
  InterruptedRunOrEvaluation: 'Reintentar',
};

/** The button of an item whose kind names no verb of its own. */
export const OPEN = 'Abrir';

/** The texts of the home, shared by its layouts. */
export const HOME = {
  loading: 'Buscando lo que te espera…',
  noPerson: 'Falta saber quién eres',
  noPersonDetail: 'Entra con tu cuenta para ver lo que te espera.',
  unavailable: 'PACHA todavía no puede mostrar lo que te espera.',
  coordinatorSummary: 'Lo que espera a tu coordinación.',
  expertSummary: 'Lo que espera tu revisión y tus decisiones como experto.',
  specialistSummary: 'Solo ves lo que una experta te escaló por nombre.',
  practitionerSummary: 'Tus modelos, entrenamientos y evaluaciones.',
  annotatorSummary: 'Aquí está lo que te espera.',
  annotatorIdleSummary: 'No tienes trabajo pendiente.',
  keepAnnotating: 'Seguir anotando',
  takeBatch: 'Tomar un lote',
  resuming: 'Abriendo tu lote…',
  yourBatch: 'Tu lote',
  handBack: 'Devolver el lote',
  importCard: 'Importar una tarjeta',
  splitBatches: 'Partir en lotes',
  review: 'Revisar',
  seeModels: 'Ver los modelos',
  nextByRole: 'Lo siguiente, por rol',
  next: 'Lo siguiente',
  pending: 'Pendientes',
  forYouToday: 'Para ti hoy',
  nothingPending: 'No tienes pendientes.',
  nothingTitle: 'No te espera nada',
  nothingOffered: 'Ahora no hay lotes en oferta.',
  prepare: 'Prepara tu organización',
  stages: 'Trabajo por etapa',
  thisWeek: 'Esta semana',
  answersThisWeek: 'Respuestas de esta semana',
  activity: 'Actividad',
  doubtAnswers: 'Respuestas a tus dudas',
  expertsAnswered: 'Los expertos contestaron',
  doubtFootnote: 'Al abrir la respuesta se cierran tus respuestas en esta secuencia.',
  working: 'Lo que PACHA está haciendo',
  onThisComputer: 'En esta computadora',
  idle: 'Nada en curso.',
  seeAll: 'Ver todo',
  notices: 'Avisos',
  noUnread: 'Sin avisos nuevos.',
  seeNotices: 'Ver todos los avisos',
  noticesUnavailable: 'PACHA todavía no puede mostrar tus avisos.',
  offlineTitle: 'Trabajas sin conexión',
  accessTitle: 'Especialista invitado hasta el',
  accessText:
    'Cuando termine la colaboración, tu cuenta queda; tu rol vence y la carpeta deja de compartirse contigo. Tus respuestas firmadas siguen verificables.',
  awaitingTitle: 'Eres un miembro que espera un rol',
  awaitingText:
    'Una coordinadora debe darte uno. Hasta entonces, PACHA no te muestra nada del trabajo de la organización.',
  awaitingNote: 'Cuando tengas un rol, aquí verás lo que te espera.',
  openFirst: 'Abrir la primera',
  morning: 'Buenos días',
  afternoon: 'Buenas tardes',
  evening: 'Buenas noches',
  coordinatorHello: 'Hola',
  yesterday: 'ayer',
  followRun: 'Seguir la ejecución',
} as const;

/** The texts of the home that carry a number, a name or a date. */
export const HOME_PHRASES = {
  greeting: (hello: string, name: string): string => `${hello}, ${name}`,
  unreadNotices: (count: number): string => `${HOME.notices} · ${String(count)} sin leer`,
  unreadFirst: (count: number): string => `${String(count)} sin leer, primero los sin leer`,
  left: (count: number): string =>
    count === 1 ? 'Queda 1 secuencia' : `Quedan ${String(count)} secuencias`,
  batchTitle: (batch: string): string => `Lote ${batch}`,
  annotatorNext: (batch: string): string => `Lo siguiente: el lote ${batch}.`,
  reviewBatch: (batch: string): string => `Lote de revisión ${batch}`,
  annotatorNextItem: (title: string, subject: string): string =>
    `Lo siguiente, en «${title}»: ${subject}.`,
  annotatorLeft: (count: number, batch: string): string =>
    `${count === 1 ? 'Te queda 1' : `Te quedan ${String(count)}`} en tu lote ${batch}`,
  answered: (count: number): string => (count === 1 ? 'respondida' : 'respondidas'),
  minutes: (minutes: number): string =>
    `${minutes === 1 ? 'cerca de 1 minuto' : `unos ${String(minutes)} minutos`}, según tu mediana`,
  // The core counts whole days, so a wait of less than one day reads «hoy».
  waited: (days: number): string =>
    days === 0 ? 'hoy' : `hace ${String(days)} ${days === 1 ? 'día' : 'días'}`,
  // The reason of a next thing names its kind, since a name or a code alone does not say what
  // waits (UC-51 main.2).
  unanswered: (title: string, days: number): string =>
    `${title} desde ${HOME_PHRASES.waited(days)}: es lo que más esperó.`,
  waitedMost: (title: string, days: number): string =>
    `${title}. Espera desde ${HOME_PHRASES.waited(days)}: es lo que más esperó.`,
  amongThem: (subject: string): string => `Entre ellas, ${subject}`,
  due: (date: string): string => `vence el ${date}`,
  stepsLeft: (count: number): string =>
    count === 1 ? 'Falta 1 paso' : `Faltan ${String(count)} pasos`,
  untested: (name: string, months: number): string =>
    `Recordatorio del mes: ${name}, marcado «sin probar», lleva ${String(months)} ${
      months === 1 ? 'mes' : 'meses'
    } en uso. Sigue hasta que un modelo probado ocupe su lugar.`,
  onOffer: (count: number, recommends: boolean): string =>
    `Puedes tomar un lote: hay ${String(count)} en oferta${
      recommends ? ', y «Anotar» marca el que PACHA te recomienda' : ''
    }.`,
  offline: (when: string): string =>
    `PACHA muestra lo que tiene esta computadora. Sincronizó por última vez ${when}; las cifras que dependen de otras personas pueden estar desactualizadas.`,
  doubtsWaiting: (count: number): string =>
    count === 1 ? '1 duda espera tu revisión' : `${String(count)} dudas esperan tu revisión`,
  escalated: (count: number): string =>
    count === 1 ? '1 secuencia escalada a ti' : `${String(count)} secuencias escaladas a ti`,
  minutesAgo: (count: number): string => `hace ${String(count)} min`,
  hoursAgo: (count: number): string => `hace ${String(count)} h`,
  today: (time: string): string => `hoy a las ${time}`,
  onDay: (date: string, time: string): string => `el ${date} a las ${time}`,
  itemName: (verb: string, title: string): string => `${verb}: ${title}`,
} as const;

/** The yearly line on the field register's typed notes and recorded audio (UC-51 V6). */
export const REGISTER = {
  question:
    'Una vez al año: ¿siguen haciendo falta las notas escritas y los audios del registro de campo?',
  yes: 'Sí',
  no: 'No',
  dialogTitle: 'Respondiste «no»: esto se iría',
  dialogQuestion:
    '¿Siguen haciendo falta las notas escritas y los audios grabados del registro de campo?',
  backups: 'Cada respaldo también los quita en su próxima copia.',
  footnote: (signer: string, role: string): string =>
    `Pasan a «Papelera»: esperan 30 días y se pueden restaurar; después se borran como con «Borrar el archivo», y sus registros quedan marcados «borrado». Las visitas conservan sus respuestas estándar, como la cámara, la tarjeta y las horas. Respondes con tu firma: ${signer} (${role}).`,
  cancel: 'Cancelar',
  confirm: 'Confirmar',
  kept: 'Respuesta registrada: las notas y los audios siguen. PACHA vuelve a preguntar dentro de un año.',
  failed: 'PACHA no pudo guardar tu respuesta. Vuelve a intentarlo.',
  cloudNeeded:
    'PACHA necesita la nube para guardar tu respuesta. Vuelve a intentarlo cuando haya conexión.',
  previewFailed: 'PACHA no pudo calcular lo que se iría. Vuelve a intentarlo.',
  notes: (count: number): string =>
    count === 1
      ? '1 nota escrita de las visitas'
      : `${String(count)} notas escritas de las visitas`,
  audios: (count: number): string =>
    count === 1
      ? '1 audio grabado de las visitas'
      : `${String(count)} audios grabados de las visitas`,
  visits: (count: number): string =>
    count === 1 ? 'De 1 visita.' : `De ${String(count)} visitas.`,
  erased: (audios: number): string =>
    `Las notas escritas y ${
      audios === 1 ? 'el audio' : `los ${String(audios)} audios`
    } de las visitas pasaron a «Papelera». Esperan 30 días y se pueden restaurar; después se borran. Las visitas conservan sus respuestas estándar, como la cámara, la tarjeta y las horas.`,
  asksAgain: (date: string): string =>
    `La pregunta salió del inicio de todas las coordinadoras. PACHA vuelve a preguntar el ${date}.`,
} as const;

/** The dialog «Buscar en PACHA», which Ctrl K opens (frame 136:13303). */
export const SEARCH = {
  title: 'Buscar en PACHA',
  placeholder: 'Buscar en PACHA',
  actions: 'Acciones',
  goTo: 'Ir a',
  results: (query: string): string => `Resultados para «${query}»`,
  settings: 'Ajustes',
  coordinate: 'Coordinar',
  cards: 'Tarjetas y medios',
  annotate: 'Anotar',
  organisation: 'Organización',
  noScreen: 'Todavía sin pantalla',
  unavailable: 'PACHA todavía no puede buscar por nombre.',
  searching: 'Buscando…',
  none: 'Nada de lo que puedes ver coincide.',
  count: (count: number): string => (count === 1 ? '1 resultado' : `${String(count)} resultados`),
  keys: '↑↓ moverse · Intro abrir · Tab saltar de grupo · Esc cerrar',
} as const;

/** The kind of a match, which its row names under the match. */
export const MATCH_LABEL: Readonly<Record<MatchKind, string>> = {
  Sequence: 'Secuencia',
  Batch: 'Lote',
  Camera: 'Cámara',
  Deployment: 'Despliegue',
  Survey: 'Campaña',
  Person: 'Persona',
};
