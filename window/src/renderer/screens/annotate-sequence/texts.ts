/**
 * The Spanish texts of the annotation canvas, in sentence case (CODING_RULES, section 3).
 *
 * The texts come from the Figma frames 46:841, 47:2461, 395:698, 462:939 and 379:78662. The
 * texts that the frames lack, such as a medium that does not open, follow UC-02's flows.
 */

type MediaKind = 'still' | 'clip';

/** The texts of the screen. */
export const TEXTS = {
  screenLabel: 'Anotar una secuencia',
  batch: (code: string) => `Lote ${code}`,
  sequenceOf: (position: string, size: string) => `Secuencia ${position} de ${size}`,
  left: (count: string) => `${count} por responder`,
  progressLabel: (position: string, size: string) =>
    `Avance del lote: secuencia ${position} de ${size}`,
  mediumOf: (kind: MediaKind, number: number, count: number) =>
    `${kind === 'still' ? 'Foto' : 'Video'} ${String(number)} de ${String(count)}`,
  heightBand: (from: string, to: string) => `${from} a ${to}\u00a0m`,
  zoomOut: 'Alejar',
  zoomIn: 'Acercar',
  zoomLevel: (percent: number) => `${String(percent)} %`,
  zoomLabel: (percent: number) => `Ampliación: ${String(percent)} %`,
  fit: 'Ajustar',
  fitLabel: 'Ajustar a la vista',
  toolsLabel: 'Herramientas de la vista',
  magnifier: 'Lupa',
  magnifierHint: 'Agranda el detalle bajo el puntero, como un pelaje o una marca. Solo en fotos.',
  brightness: 'Brillo y contraste',
  brightnessHint: 'Solo cambia tu vista, no la foto',
  brightnessTip: 'Aclara una foto oscura o de noche. Solo cambia tu vista, no la foto.',
  brightnessSlider: 'Brillo',
  contrastSlider: 'Contraste',
  evenOut: 'Igualar las fotos de noche',
  evenOutHint:
    'Estira los tonos de cada foto: el 2 % más oscuro de sus puntos pasa a negro, el 2 % más claro pasa a blanco y el resto se reparte entre los dos. Útil en fotos de noche.',
  mediaLabel: 'Fotos y video de la secuencia',
  stageLabel: (line: string) => `Vista de la secuencia: ${line}`,
  previousMedium: 'Foto o video anterior',
  nextMedium: 'Foto o video siguiente',
  play: 'Reproducir el video',
  pause: 'Pausar el video',
  speed: 'Velocidad',
  speedValue: (rate: number) => `${String(rate).replace('.', ',')}×`,
  jump: 'Salto',
  jumpValue: (milliseconds: number) => `${String(milliseconds / 1000).replace('.', ',')} s`,
  controlsLabel: 'Controles de la secuencia',
  placeLabel: (line: string, rate: string) => `${line} · ${rate}`,
  opening: (kind: MediaKind) => (kind === 'still' ? 'Abriendo la foto…' : 'Abriendo el video…'),
  doesNotOpen: (kind: MediaKind) =>
    kind === 'still' ? 'Esta foto no se abre.' : 'Este video no se abre.',
  inTheBin: (kind: MediaKind) =>
    kind === 'still' ? 'Esta foto está en la Papelera.' : 'Este video está en la Papelera.',
  erased: 'borrado',
  erasedLabel: (kind: MediaKind) =>
    kind === 'still' ? 'Esta foto fue borrada.' : 'Este video fue borrado.',
  loading: 'Buscando la próxima secuencia…',
  nothingLeft: 'No te quedan secuencias por responder en este lote.',
  retry: 'Volver a intentarlo',
  footerLabel: 'Acciones de la secuencia',
  answered: 'Respondido',
  missing: (fields: string) => `Falta: ${fields}`,
  done: 'Listo, siguiente',
  doubt: 'Duda',
  blank: 'No hay animal',
  later: 'Luego',
  recovered:
    'Recuperamos tu trabajo sin guardar de esta secuencia: PACHA lo guarda con cada cambio.',
  handBack: 'Devolver el lote',
} as const;

/** The texts of a call that failed, by the cause that the window knows. */
export const FAILURE_TEXTS = {
  role: 'Tu rol no permite anotar este lote.',
  unknown: 'Ese lote ya no es tuyo o ya no existe en PACHA.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición.',
  fault: 'PACHA encontró un error al leer la secuencia.',
} as const;

/** The reasons that the core gives for refusing to save an answer, by the contract's exception. */
type SaveRefusal =
  | 'AssignmentNoLongerOpen'
  | 'SequenceNoLongerInBatch'
  | 'FieldNoLongerAsked'
  | 'FieldWithoutAnswer'
  | 'IndividualOnTwoTracks'
  | 'IndividualMergedOrDeleted'
  | 'NoRoomForAnswers';

/**
 * The texts of the confirmation «Guardada» and of a save that fails, from the Figma frame 51:2451
 * and from the exceptions of record_sequence_answers (UC-02 step 4, E4, E8, E10, E15; UC-48 E4 and E5 for an individual).
 */
export const SAVE_TEXTS = {
  saved: 'Guardada',
  summary: 'Esto respondiste en esta secuencia.',
  summaryUnread: 'Tu respuesta quedó guardada.',
  overrode:
    'Las propuestas del detector quedan registradas y tu respuesta las reemplaza; PACHA no pide confirmarlo. Si el detector o alguien más vio un animal aquí, la revisión de vacías la mira otra vez.',
  summaryBlank: 'Respondiste vacía: no hay ningún animal.',
  // The one row of the confirmation of a blank, as frame 513:91694 draws it.
  blankField: 'Respuesta',
  blankValue: 'vacía',
  left: (count: number, label: string) => {
    if (count === 0) {
      return 'No te falta ninguna.';
    }
    return count === 1 ? 'Te falta 1.' : `Te faltan ${label}.`;
  },
  rowsLabel: 'Lo que respondiste',
  next: 'Siguiente secuencia',
  close: 'Cerrar el diálogo',
  countOfTracks: (count: string) => `${count}, de las pistas`,
  doubt: 'Duda',
  failed: 'No se guardó tu respuesta.',
  fault: 'PACHA encontró un error al guardar.',
  reasons: {
    AssignmentNoLongerOpen: 'Tu asignación en este lote ya no está abierta.',
    SequenceNoLongerInBatch: 'La coordinación sacó esta secuencia de tu lote.',
    FieldNoLongerAsked: 'La coordinación dejó de pedir un campo de este lote.',
    FieldWithoutAnswer:
      'Falta responder un campo en alguna pista. Elige un valor o «No se ve» en cada campo.',
    IndividualOnTwoTracks:
      'Elegiste el mismo individuo para dos animales. Un individuo va en una sola pista de la secuencia.',
    IndividualMergedOrDeleted:
      'Otra persona ya unió o borró el individuo que elegiste. Elige otro.',
    NoRoomForAnswers:
      'Tu computadora tiene menos de 500 MB libres. Libera espacio y guarda otra vez.',
  } satisfies Readonly<Record<SaveRefusal, string>>,
} as const;

/**
 * The texts of the checks before the save, from the Figma frames 305:39864 and 51:2537 and from
 * UC-02 E5 and E8. The frame writes the species of the dialog in lower case, and the screen
 * writes it as its list does, with a capital, as the dialog «Guardada» does.
 */
export const CHECK_TEXTS = {
  aField: 'un campo',
  missing: (names: string, offersDoubt: boolean) =>
    `Falta responder ${names}. ${
      offersDoubt ? 'Elige un valor, «No se ve» o marca una duda' : 'Elige un valor o «No se ve»'
    }: todavía no se guardó nada.`,
  otherRule: 'Tu respuesta rompe una regla de PACHA: todavía no se guardó nada.',
  failed: 'No se pudo revisar tu respuesta, y todavía no se guardó nada.',
  tracks: (count: string, one: boolean) => (one ? `${count} pista` : `${count} pistas`),
  raisedSentence: (species: string, count: string, tracks: string) =>
    `Subiste la cuenta de ${species} a ${count}, y hay ${tracks}.`,
  raisedAdvice: (count: string) =>
    `Si el grupo es más grande de lo que puedes marcar uno por uno, guarda otra vez y se queda ${count}. Si no, revisa la cuenta. Enter no guarda.`,
  raisedAdviceMany:
    'Si los grupos son más grandes de lo que puedes marcar uno por uno, guarda otra vez y se quedan esas cuentas. Si no, revisa las cuentas. Enter no guarda.',
  raisedTitle: 'Mira otra vez la cuenta',
  raisedTitleMany: 'Mira otra vez las cuentas',
  keep: (count: string) => `Guardar con ${count}`,
  keepMany: 'Guardar con esas cuentas',
  review: 'Revisar la cuenta',
  reviewMany: 'Revisar las cuentas',
  ruleTitle: 'Mira otra vez tu respuesta',
  ruleDescription:
    'Una regla de PACHA pide que mires otra vez tu respuesta. Si está bien, guárdala otra vez. Si no, corrígela. Enter no guarda.',
  keepRule: 'Guardar así',
  reviewRule: 'Revisar la respuesta',
  close: 'Cerrar el diálogo',
} as const;

/** The texts of the dialog «Atajos de teclado» and of its button in the top bar (frame 51:2644). */
export const SHORTCUT_TEXTS = {
  button: 'Atajos',
  buttonLabel: 'Atajos de teclado',
  title: 'Atajos de teclado',
  subtitle: 'Edita las pistas sin soltar el teclado.',
  understood: 'Entendido',
  close: 'Cerrar el diálogo',
  space: 'Espacio',
  keys: {
    zoom: 'Acercar o alejar la vista',
    play: 'Reproducir o detener el video',
    accept: 'Aceptar las propuestas de los animales resaltados',
    done: 'Listo, siguiente; cuando todas tienen respuesta, PACHA pregunta si terminas el lote',
    blank: 'No hay animal: la secuencia queda vacía',
    doubt: 'Duda: elige los campos que dudas y escribe tu duda',
    magnifier: 'Lupa: agranda el detalle bajo el puntero, solo en fotos',
    brightness: 'Brillo y contraste: abre o cierra la tarjeta',
    recompute: 'Recalcular las propuestas',
    reviewDone:
      'Listo, siguiente: guarda tu respuesta y, una vez guardada, pasa a la siguiente duda',
    species: 'Etiquetar las pistas marcadas con la especie de ese número en la lista',
    search: 'Ir a la búsqueda de especies',
  },
} as const;
