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
