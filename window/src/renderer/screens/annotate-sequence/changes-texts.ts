/**
 * The Spanish texts of the states of UC-02 that reach her from outside her answer: the notices
 * of a changed assignment, the offline and waiting states, the repair, the doubt and the comment
 * (CODING_RULES section 3).
 */

const sentences = (parts: readonly (string | false | undefined)[]): string =>
  parts.filter((part) => typeof part === 'string' && part !== '').join(' ');

const reasonLine = (reason: string | null): string | undefined =>
  reason === null ? undefined : `Motivo: «${reason}».`;

const plural = (count: number, one: string, many: string): string =>
  `${String(count)} ${count === 1 ? one : many}`;

// The answers that the coordinator discarded are not erased, and she is told so (UC-02 E9.1).
const DISCARDED =
  'La coordinadora descartó tus respuestas de este lote: quedan en el historial, sin contar, y una coordinadora puede contarlas más adelante.';

// What a closed assignment takes away from her computer (frame 925:130703).
const LOST =
  'PACHA no guarda nada más de este lote: pierdes lo que no guardaste en la secuencia abierta y en las que dejaste para luego, y las fotos y videos del lote salen de tu computadora.';

// What happens to the answers still in her outbox when her assignment closed without them.
const late = (waiting: number): string | false =>
  waiting === 1
    ? 'La de tu bandeja de salida llegará después y queda en el historial, sin contar.'
    : waiting > 1 &&
      `Las ${String(waiting)} de tu bandeja de salida llegarán después y quedan en el historial, sin contar.`;

// A count of zero gets no sentence, since «Tus 0 respuestas» would say nothing.
const stillCounted = (answered: number | undefined): string | false => {
  if (answered === undefined) {
    return 'Tus respuestas siguen registradas y cuentan.';
  }
  if (answered === 1) {
    return 'Tu respuesta sigue registrada y cuenta.';
  }
  return answered > 1 && `Tus ${String(answered)} respuestas siguen registradas y cuentan.`;
};

const restrictedFields = (fields: readonly string[]): string => {
  const names = fields.map((field) => `«${field}»`).join(', ');
  if (fields.length === 0) {
    return 'La coordinadora marcó un campo de tu lote como restringido. PACHA ya no lo pide.';
  }
  return fields.length === 1
    ? `La coordinadora marcó ${names} como restringido. PACHA lo quitó de tu pantalla, con lo que habías marcado en él sin guardar.`
    : `La coordinadora marcó ${names} como restringidos. PACHA los quitó de tu pantalla, con lo que habías marcado en ellos sin guardar.`;
};

/**
 * The notices of a changed assignment (frames 183:17392, 511:91753, 732:99938, 305:39768,
 * 925:130703 and 925:131701).
 */
export const NOTICE_TEXTS = {
  batch: (code: string) => `Lote ${code}`,
  takeBatch: 'Tomar un lote',
  takeAnother: 'Tomar otro lote',
  home: 'Volver al inicio',
  understood: 'Entendido',
  keepAnnotating: 'Seguir anotando',
  closed: 'No te queda nada por responder en este lote.',
  completedTitle: 'Tu asignación quedó Completada',
  completed: (answered: number | undefined, freed: string | undefined) =>
    sentences([
      'Otras personas respondieron todos los campos de las secuencias que te faltaban, así que no queda nada para ti.',
      'Lo que no guardaste en la secuencia abierta y en las que dejaste para luego se pierde.',
      stillCounted(answered),
      freed === undefined
        ? undefined
        : `PACHA liberó ${freed} de tu computadora; la nube guarda las fotos y videos.`,
    ]),
  replacedTitle: 'Tu asignación se cerró: una coordinadora te reemplazó',
  replaced: (reason: string | null, counted: boolean, waiting: number) =>
    sentences([
      reasonLine(reason),
      counted ? 'Tus respuestas que llegaron antes cuentan.' : DISCARDED,
      late(waiting),
      LOST,
      'Puedes volver a tomar el lote mientras esté en la oferta y tenga secuencias para ti.',
    ]),
  batchCancelledTitle: 'La coordinadora canceló tu lote',
  assignmentCancelledTitle: 'La coordinadora canceló tu asignación',
  cancelled: (reason: string | null, counted: boolean) =>
    sentences([
      reasonLine(reason),
      counted
        ? 'Cuentan tus respuestas que llegaron a la nube antes de la cancelación; las que estaban por enviar llegan tarde y la coordinadora decide si las cuenta.'
        : DISCARDED,
      'PACHA no guarda nada más de este lote: esta secuencia y las que dejaste para luego se descartan, y sus fotos y videos salen de tu computadora.',
    ]),
  handedBackTitle: 'Tu asignación se cerró: devolviste el lote desde otra computadora',
  handedBack: (code: string | undefined, waiting: number) =>
    sentences([
      `Devolviste ${code === undefined ? 'este lote' : `el lote ${code}`} desde otra computadora.`,
      'Tus respuestas que llegaron a la nube cuentan.',
      late(waiting),
      LOST,
    ]),
  freedTitle: 'La coordinadora liberó parte de tu lote',
  freed: (reason: string | null, left: number, closes: boolean, lost: boolean) =>
    sentences([
      reasonLine(reason),
      'La coordinadora liberó las secuencias de tu lote que nadie había respondido, y sus fotos y videos salen de tu computadora.',
      lost && 'Lo que hiciste en esta secuencia se descarta: aún no era una respuesta.',
      'Tus respuestas se quedan y cuentan.',
      closes && 'Ya no te queda nada por responder: tu asignación quedó Completada.',
      !closes && left === 1 && 'Te queda 1 por responder.',
      !closes && left > 1 && `Te quedan ${String(left)} por responder.`,
    ]),
  restrictedTitle: 'Ya no se pide un campo en tu lote',
  // The core names no field, so the words for a restriction that only it told name none.
  restricted: (fields: readonly string[], waiting: number) =>
    sentences([
      restrictedFields(fields),
      'Tus respuestas guardadas en los demás campos cuentan.',
      waiting > 0 &&
        'Lo que tu bandeja de salida traiga en ese campo quedará en el historial, sin contar.',
    ]),
} as const;

/** The offline and waiting states (frames 183:16912, 545:92306, 395:703 and 925:130196). */
export const OFFLINE_TEXTS = {
  title: 'Por enviar',
  explain: (waiting: number, time: string) =>
    `${plural(waiting, 'respuesta espera', 'respuestas esperan')} la conexión. Están guardadas en esta computadora; llevas ${time} sin conexión.`,
  order:
    'Salen solas cuando vuelva la conexión, en el orden en que las diste. Cuentan cuando llegan a la nube; si antes cambia tu lote, pueden no contar.',
  understood: 'Entendido',
  reminder: (hours: number, waiting: number) =>
    sentences([
      `${plural(hours, 'hora', 'horas')} sin conexión.`,
      waiting === 1
        ? 'Tu respuesta cuenta cuando llegue; si antes cambia tu lote, puede no contar.'
        : `Tus ${String(waiting)} respuestas cuentan cuando lleguen; si antes cambia tu lote, pueden no contar.`,
    ]),
  see: (waiting: number) => (waiting === 1 ? 'Verla' : `Ver las ${String(waiting)}`),
  waitingTitle: (count: number) =>
    plural(count, 'secuencia espera sus fotos', 'secuencias esperan sus fotos'),
  barWaiting: (count: number) => plural(count, 'espera sus fotos', 'esperan sus fotos'),
  awaited: (kind: 'still' | 'clip') =>
    kind === 'still' ? 'Esta foto espera la conexión.' : 'Este video espera la conexión.',
  waitingOffline: 'Llegan cuando vuelva la conexión, y siguen en tu lote.',
  needConnection: 'Para terminar este lote necesitas la conexión.',
  otherBatch: (code: string) =>
    `Mientras tanto puedes seguir con tu otro lote, ${code}: sus fotos ya están en esta computadora.`,
  continueWith: (code: string) => `Seguir con ${code}`,
  // Below the floor the core counts the free room as a negative figure, so the words then say
  // how much is lacking.
  waitingRoom: (needed: string, total: string | undefined, free: string, below: boolean) =>
    sentences([
      `Faltan ${needed} de las fotos de este lote${total === undefined ? '' : `, de ${total}`}.`,
      below
        ? `A tu computadora le faltan ${free} para tener los 2 GB que PACHA deja libres,`
        : `Tienes ${free} libres por encima de los 2 GB que PACHA deja libres,`,
      'y por debajo de eso tu computadora no recibe más fotos.',
      'Libera espacio y las fotos llegan.',
    ]),
  meanwhile: (ready: number, size: number | undefined) =>
    sentences([
      ready === 1 && 'Mientras, sigues con la secuencia que ya tiene sus fotos.',
      ready > 1 && `Mientras, sigues con las ${String(ready)} secuencias que ya tienen sus fotos.`,
      size !== undefined && `Terminas el lote solo después de responder las ${String(size)}.`,
    ]),
  retry: 'Volver a intentarlo',
} as const;

const named = (kind: 'still' | 'clip'): string => (kind === 'still' ? 'la foto' : 'el video');

/** The repair of a sequence whose medium does not open (frame 183:15968, UC-02 E1). */
export const REPAIR_TEXTS = {
  again: (kind: 'still' | 'clip', position: number) =>
    `Trayendo ${named(kind)} ${String(position)} otra vez desde la nube…`,
  failedTitle: (kind: 'still' | 'clip', position: number, total: number) =>
    `${kind === 'still' ? 'La foto' : 'El video'} ${String(position)} de ${String(total)} no abre`,
  explain: (kind: 'still' | 'clip') =>
    `PACHA ${kind === 'still' ? 'la' : 'lo'} trae otra vez desde la nube. Si sigue fallando, la secuencia va a reparación y la coordinación la restaura del respaldo verificado. No cuenta entre las que te faltan; si la reparan antes de que termines, vuelve al final con tu trabajo.`,
  sent: (kind: 'still' | 'clip', position: number, total: number) =>
    `${kind === 'still' ? 'La foto' : 'El video'} ${String(position)} de ${String(total)} no abre. La secuencia fue a reparación y la coordinación la restaura del respaldo verificado. No cuenta entre las que te faltan; si la reparan antes de que termines, vuelve al final con tu trabajo.`,
  dismiss: 'Cerrar el aviso',
} as const;

/** The dialog of her doubt (frame 51:2494, UC-02 V4). */
export const DOUBT_TEXTS = {
  title: '¿Qué te hace dudar?',
  description: 'Responde lo que sabes; el dato dudoso va a los expertos y abre una conversación.',
  fields: 'Campos con duda',
  all: 'Todo lo que no respondiste',
  words: 'Tu duda en una frase (opcional)',
  noWords: 'Si no escribes nada, tu duda dirá «No lo sé».',
  locks:
    'Cuando abras la respuesta de los expertos, ya no podrás cambiar tus respuestas en esta secuencia.',
  cancel: 'Cancelar',
  send: 'Enviar a los expertos',
  saved:
    'Tu duda ya está con los expertos. Cuando abras su respuesta, ya no podrás cambiar tus respuestas en esta secuencia.',
} as const;

/** Her comment (frame 305:39802, UC-02 V20) and the camera setup mark (frame 47:3888). */
export const COMMENT_TEXTS = {
  add: 'Añadir un comentario',
  label: 'Tu comentario',
  review: 'Revisar el comentario',
  pending: 'Revisa o quita tu comentario antes de guardar.',
  kept: (text: string) => `Comentario: «${text}»`,
  change: 'Cambiar',
  title: '¿Guardamos este comentario?',
  description:
    'Léelo otra vez antes de guardarlo. Si lo guardas, queda en la historia junto a tu respuesta.',
  keep: 'Guardar el comentario',
  remove: 'Quitar',
  correct: 'Corregir',
  noEnter:
    'El botón de guardar no está donde suele estar el botón principal, y la tecla Enter no guarda: así nadie confirma sin leer.',
  readers: (roles: readonly string[]) => {
    const experts = roles.includes('expert') || roles.includes('specialist');
    return sentences([
      roles.includes('coordinator')
        ? 'Lo leerá la coordinación.'
        : 'Lo leen quienes revisan las respuestas.',
      experts &&
        'Una experta o un especialista lo lee solo después de responder cada campo de esta respuesta que le toca.',
      !roles.includes('annotator') && 'Ninguna otra anotadora lo ve.',
    ]);
  },
  unread: 'PACHA no pudo decir quién lo leerá.',
  cameraSetup: 'Es el equipo instalando, revisando o retirando la cámara',
} as const;
