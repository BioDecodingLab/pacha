/** Every Spanish text of the conversation screen (UC-45), in one place (CODING_RULES, section 3). */

import type { Schemas } from './view.ts';

const SPANISH_LIST = new Intl.ListFormat('es', { type: 'conjunction' });

/**
 * Joins the names of a list as Spanish writes it.
 *
 * @param names - The names, in order.
 * @returns Such as «Irene, Nuria y Celia».
 */
export function spanishList(names: readonly string[]): string {
  return SPANISH_LIST.format(names);
}

/** The short names of the months, as the Figma writes a date. */
export const MONTHS: readonly string[] = 'ene feb mar abr may jun jul ago sep oct nov dic'.split(
  ' ',
);

/** The role in which a message was written, as the message's line shows it. */
export const ROLE_NAMES: Readonly<Record<Schemas['Role'], string>> = {
  annotator: 'anotadora o anotador',
  expert: 'experta o experto',
  specialist: 'especialista',
  coordinator: 'coordinación',
  'ML practitioner': 'aprendizaje automático',
};

/** Why a person cannot read a message (UC-45 E3, V9). */
export const BARRIERS: Readonly<Record<Schemas['NotReadableBecause'], string>> = {
  MlPractitionerNeverReads: 'quien hace aprendizaje automático no lee conversaciones',
  AnnotatorReadsOnlyFlaggedFinalField:
    'una anotadora o un anotador lee solo los mensajes de su duda, cuando el campo es Final',
  SpecialistNotEscalatedOrNamed:
    'una o un especialista lee solo un campo que le escalaron o un lote de revisión que la nombra',
  RestrictedFieldNotSeen: 'no puede ver ese campo restringido',
  InactiveOrAccessEnded: 'está inactiva o su acceso terminó',
};

export const TEXTS = {
  title: 'Conversaciones',
  conversation: 'conversación',
  loading: 'Leyendo la conversación…',
  retry: 'Volver a intentar',
  unreachable: 'PACHA no pudo leer la conversación.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  // E1, in the words of the Figma's case card (398:88320).
  notReadableTitle: 'No puedes leer esta conversación',
  notReadable:
    'La conversación es de expertas, especialistas y coordinación. Una experta o especialista lee los mensajes de un campo solo después de responderlo, y una anotadora lee los de su duda cuando el campo es Final.',
  noPersonTitle: 'Falta saber quién usa PACHA',
  noPerson: 'Inicia sesión para leer las conversaciones.',

  // The card of the list, which only a person with flagged doubts has rows for.
  repliedTab: (count: number) => `Con respuesta · ${String(count)}`,
  unrepliedTab: (count: number) => `Sin respuesta · ${String(count)}`,
  listTabs: 'Tus dudas',
  listLoading: 'Leyendo tus dudas…',
  doubtRow: (station: string, field: string) => `${station} · tu duda en ${field}`,
  noReplied: 'Ninguna de tus dudas tiene respuesta todavía.',
  noUnreplied: 'Ningún campo con duda quedó Final sin respuesta.',
  noList:
    'PACHA todavía no lista las conversaciones. Se abren desde su secuencia, como en «Revisar».',
  chooseTitle: 'Ninguna conversación abierta',
  choose: 'Abre una conversación desde su secuencia o desde tu lista.',

  // E5.
  unrepliedTitle: (count: number) =>
    count === 1 ? 'Nadie respondió a tu duda' : 'Nadie respondió a tus dudas',
  unreplied: (fields: readonly string[]) =>
    `${
      fields.length === 1
        ? `El campo ${fields.join('')} ya es Final y nadie respondió a tu duda`
        : `Los campos ${spanishList(fields)} ya son Finales y nadie respondió a tus dudas`
    }. Tus respuestas en esta secuencia siguen abiertas.`,

  // How long ago a message was written, as frame 51:2216 says it.
  justNow: 'ahora',
  minutesAgo: (minutes: number) => `hace ${String(minutes)} min`,
  anHourAgo: 'hace 1 h',
  today: 'hoy',
  yesterday: 'ayer',
  daysAgo: (days: number) => `hace ${String(days)} días`,

  // The names of the media, and which media the sequence holds (E4).
  photo: (place: number) => `foto ${String(place)}`,
  video: 'video',
  numberedVideo: (place: number) => `video ${String(place)}`,
  someMedium: 'un medio',
  citedMedium: 'medio citado',
  citedVideo: 'video citado',
  atMoment: (name: string, clock: string) => `${name} en ${clock}`,
  photos: (count: number) => (count === 1 ? '1 foto' : `${String(count)} fotos`),
  videoLasting: (seconds: number) => `un video de ${String(seconds)} segundos`,
  held: (media: string) => `La secuencia tiene ${media}.`,
  momentRange: (end: string) => `El momento debe estar entre 0:00 y ${end}.`,

  // V3.
  openReplyTitle: '¿Abrir la respuesta a tu duda?',
  openReply: 'Al abrirla se cierran tus respuestas en esta secuencia.',
  openReplyMore: 'Una respuesta tuya posterior en esta secuencia no cuenta.',
  openReplyConfirm: 'Abrir la respuesta',
  openFailed: 'PACHA no pudo abrir la respuesta.',
  readOnly: (fields: readonly string[]) =>
    `Solo lectura: ${
      fields.length === 1
        ? `tu campo ${fields.join('')} ya es Final`
        : `tus campos ${spanishList(fields)} ya son Finales`
    }. Al abrir la respuesta se cerraron tus respuestas en esta secuencia.`,
  openedWithDoubt: 'empezó con tu duda',
  fieldTitle: (station: string, fields: readonly string[]) =>
    `${station} · ${fields.length === 1 ? 'campo' : 'campos'} ${spanishList(fields)}`,

  media: 'Medios de la secuencia',
  mediaUnread: 'PACHA no pudo leer los medios de la secuencia.',
  fieldsUnread: 'PACHA no pudo leer los campos, así que no puede guardar un mensaje.',
  noMedia: 'La secuencia no tiene medios en esta computadora.',
  opening: 'Abriendo el medio…',
  unopened: 'PACHA no pudo abrir este medio.',
  cited: (count: number) => (count === 1 ? '1 mensaje' : `${String(count)} mensajes`),

  messages: 'Mensajes',
  noMessages: 'Nadie ha escrito todavía.',
  doubtTag: (field: string) => `duda en ${field}`,
  fieldTag: (field: string) => `campo: ${field}`,
  forYou: 'para ti',
  waiting: 'por enviar',
  erased: 'mensaje eliminado',
  reply: 'Responder',
  replyTo: (author: string) => `Respondes a ${author}`,
  cancelReply: 'Dejar de responder',
  erase: 'Borrar el texto',
  replyLabel: (author: string, when: string) => `Responder a ${author}, ${when}`,
  eraseLabel: (author: string, when: string) => `Borrar el texto de ${author}, ${when}`,
  backups: (names: string) => `Copias de respaldo que aún tienen el texto: ${names}.`,

  // Main flow 2 and V8.
  lockedNote:
    'Ves los mensajes de los campos que respondiste, y tu respuesta en ellos queda bloqueada.',
  // When the hidden messages show, which the reader's roles decide (D-744, D-1018).
  hiddenUntilAnswered: (fields: string) =>
    `Los mensajes de ${fields} se muestran cuando respondas cada campo.`,
  hiddenUntilShown: (fields: string) =>
    `Los mensajes de ${fields} se muestran cuando cada campo sea Final o si decides mostrarlos.`,
  hiddenUntilSequence: (fields: string) =>
    `Los mensajes de ${fields} se muestran cuando respondas la secuencia.`,
  // A specialist gets no list of fields, so the note cannot name them.
  otherFields: 'otros campos',
  hiddenCount: (field: string, count: number) => `${field} (${String(count)})`,
  showHidden: (field: string, count: number) => `Mostrar los de ${field} · ${String(count)}`,
  showTitle: (field: string) => `¿Mostrar los mensajes de ${field}?`,
  showDescription: 'El campo saldrá de tu trabajo de revisión y lo revisará otra persona experta.',
  showBody:
    'Si eres la única persona experta activa y respondes el campo después, tu respuesta se marcará como no ciega. Las respuestas del campo, su estado y los demás mensajes no cambian.',
  show: 'Mostrar',
  cancel: 'Cancelar',

  // The composer.
  readyReplies: 'Respuestas cortas',
  cite: 'Citar un momento',
  citeTitle: 'Citar un momento',
  citeDescription: 'El mensaje lleva esa referencia y quien lo lee abre la secuencia ahí.',
  citeMedium: 'Medio',
  citeInstant: 'Instante del video',
  citeInstantHint: 'minutos:segundos, como 0:07',
  citeBadClock: 'Escribe el instante como 0:07.',
  citeConfirm: 'Citar',
  citeFailed: 'PACHA no pudo comprobar la cita.',
  citing: (name: string) => `Citas ${name}`,
  removeCitation: 'Quitar la cita',
  messageLabel: 'Mensaje',
  messagePlaceholder: 'Escribe un mensaje…',
  fieldLabel: 'Campo del mensaje',
  fieldPlaceholder: 'Elige un campo',
  addresseeLabel: 'Para',
  nobody: 'Nadie en particular',
  readers: (names: string) => `Pueden leer este campo: ${names}.`,
  send: 'Enviar',
  discard: 'Descartar',
  needsField: 'Elige el campo del mensaje.',
  cannotWriteYet:
    'Todavía no puedes escribir desde aquí: PACHA no le da a una o un especialista los campos de la secuencia.',

  // What a write came to.
  saved: (author: string) => `Mensaje guardado y firmado por ${author}.`,
  savedWaiting: 'Sale con la próxima sincronización.',
  readsLater: (person: string, field: string) =>
    `${person} lo leerá cuando responda el campo ${field}, y su aviso se lo dice.`,
  privateData:
    'El mensaje lleva coordenadas, un teléfono o un correo, y un mensaje vive en la carpeta compartida, donde lo lee cada miembro. No se guardó nada: quítalo y, si quieres, nombra el código de la estación.',
  cannotRead: (person: string, reason: string) => `${person} no puede leer el mensaje: ${reason}.`,
  // Only a specialist gains the right this way, so no other reason carries the advice.
  askToEscalate:
    'Una experta puede escalarle el campo o la coordinación puede nombrarla en un lote de revisión.',
  cannotReadUnknown: 'La persona nombrada no puede leer el mensaje.',
  notSaved: 'PACHA no pudo guardar el mensaje.',
  noSuchField: 'La secuencia no tiene ese campo. Elige otro campo.',
  notErased: 'PACHA no pudo borrar el texto, que sigue en el mensaje.',
  notShown: 'PACHA no pudo mostrar los mensajes.',
  outsideRole: 'Tu rol no permite hacer esto.',

  // V7, in the words of frame 961:183451.
  eraseTitle: 'Borrar el texto de este mensaje',
  eraseDoubt: (author: string, field: string) =>
    `Duda de ${author} (anotadora o anotador) sobre ${field}.`,
  eraseMessage: (author: string, role: string, field: string) =>
    `Mensaje de ${author} (${role}) sobre ${field}.`,
  eraseFirst:
    'Es el primer mensaje: su texto sale también de la pantalla de revisión de las expertas.',
  eraseLaterDoubt: 'Es una duda: su texto sale también de la pantalla de revisión de las expertas.',
  // No message says whether an escalation wrote it, so the line holds the condition.
  eraseMaybeEscalation:
    'Si es la duda de un escalamiento, su texto sale también de la pantalla de revisión de las expertas.',
  eraseKept: 'En su lugar queda «mensaje eliminado», con su autora, rol, fecha y campo.',
  eraseReason: 'Motivo',
  eraseReasonPlaceholder: 'Escribe por qué lo borras',
  eraseReasonMissing: 'Escribe el motivo.',
} as const;
