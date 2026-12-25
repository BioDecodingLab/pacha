/**
 * The Spanish texts of the models' proposals, of the preparation of a sequence and of the guide
 * of a first sequence, in sentence case (UC-02 V5, V18, E6 and E7; CODING_RULES section 3).
 *
 * A proposal names its model by number, since no query gives an annotator a model's name.
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** A part of the guide of a first sequence. */
export type GuidePartName = Schemas['GuidePartName'];

/** A stage in which this computer prepares a sequence. */
export type StageName = Schemas['StageName'];

/** A percentage with the no-break space that Spanish writes before the sign. */
function percent(probability: number): string {
  return `${String(Math.round(probability * 100))}\u00a0%`;
}

// A threshold as Spanish writes it, such as «0,10».
function decimal(value: number): string {
  return value.toFixed(2).replace('.', ',');
}

export const PROPOSAL_TEXTS = {
  decimal,
  title: 'Tu respuesta, campo por campo',
  subtitle: 'Cada campo trae la propuesta de su modelo',
  disagreementTitle: 'Dos modelos, dos opiniones',
  disagreementSubtitle:
    'Ninguna va por defecto y las aceptaciones de varios campos no toman ninguna: decide tú.',
  // Two values that one model gave, as after a recompute, are no two opinions (UC-02 E6, V16).
  oneModelTitle: 'Un mismo modelo, resultados distintos',
  oneModelSubtitle:
    'Ninguno va por defecto y las aceptaciones de varios campos no toman ninguno: decide tú.',
  cardLabel: 'Propuestas de los modelos',
  method:
    'La cifra es la probabilidad que el modelo da a su propuesta. Un valor aceptado guarda de qué modelo vino.',
  answersAre: '«No se ve» es una respuesta; una duda va a los expertos.',
  waitFor: (fields: readonly string[]): string =>
    fields.length === 1
      ? `«${String(fields[0])}» espera tu especie.`
      : `«${fields.slice(0, -1).join('», «')}» y «${String(fields.at(-1))}» esperan tu especie.`,
  countNote: (field: string, counted: string): string =>
    `${field} sale de las pistas: ${counted}. Si es un grupo que no puedes marcar uno por uno, lo subes.`,
  enterHint: 'Enter acepta las propuestas de los animales resaltados.',
  acceptInAll: 'Aceptar en todos:',
  acceptFieldInAll: (field: string): string => `Aceptar ${field} en todos los animales`,
  acceptAgreed: (count: number): string => `Aceptar lo que coincide (${String(count)})`,
  acceptAnimal: (count: number): string => `Aceptar el animal (${String(count)})`,
  acceptAnimalLabel: (animal: string, count: number): string =>
    `Aceptar el animal (${String(count)}): ${animal}`,
  percent,
  model: (number: number): string => `modelo ${String(number)}`,
  models: (numbers: readonly number[]): string =>
    numbers.length === 1
      ? `modelo ${String(numbers[0])}`
      : `modelos ${numbers.slice(0, -1).join(', ')} y ${String(numbers.at(-1))}`,
  // The name starts with the words on the button, so a person who speaks them finds it
  // (WCAG 2.2, 2.5.3; D-1106).
  accept: (value: string, field: string, animal: string, chance: string, models: string): string =>
    `${value} ${chance} · ${models}: aceptar en ${field} de ${animal}`,
  chosen: 'elegida por ti',
  accepted: 'aceptada',
  other: 'Otra',
  choose: 'Elegir',
  otherLabel: (field: string, animal: string): string => `Otra: ${field} de ${animal}`,
  chooseLabel: (field: string, animal: string): string => `Elegir ${field} de ${animal}`,
  none: 'sin propuesta',
  waits: 'espera tu especie',
  done: 'ya está resuelto',
  preview: 'Ver',
  previewLabel: (animal: string): string => `Ver ${animal}`,
  remove: (animal: string): string => `Quitar ${animal}`,
  acceptFailed: 'PACHA no aceptó la propuesta.',
  removeFailed: 'PACHA no quitó el animal.',
  blindTitle: 'Lote a ciegas',
  blindSubtitle: 'Sin propuestas del modelo',
  blindText:
    'En este lote el modelo no propone nada: ni cajas, ni pistas, ni especies. Dibujas cada animal y eliges su especie. PACHA sigue a cada animal desde tu caja y rellena entre tus cajas. No se ofrece recalcular las propuestas.',
} as const;

export const PREVIEW_TEXTS = {
  title: (animal: string): string => `Cuadros de ${animal}`,
  subtitle: 'Solo los cuadros en que el detector halló este animal, con sus cajas.',
  frame: (number: number, total: number): string => `Cuadro ${String(number)} de ${String(total)}`,
  frameImage: (animal: string, number: number, total: number): string =>
    `${animal}, cuadro ${String(number)} de ${String(total)}`,
  previous: 'Cuadro anterior',
  next: 'Cuadro siguiente',
  play: 'Reproducir los cuadros',
  pause: 'Detener la reproducción',
  close: 'Cerrar',
  loading: 'PACHA lee los cuadros…',
  failed: 'PACHA no pudo leer los cuadros.',
  none: 'El detector no dibujó cajas para este animal.',
} as const;

const STAGES: Readonly<Record<StageName, { readonly name: string; readonly line: string }>> = {
  Detector: { name: 'Animales', line: 'el detector busca los animales' },
  Tracker: { name: 'Pistas', line: 'el seguidor une sus cajas en pistas' },
  SpeciesModel: { name: 'Especie', line: 'el modelo de especies' },
  BehaviourModel: { name: 'Comportamiento', line: 'el modelo de comportamiento' },
  SexModel: { name: 'Sexo', line: 'el modelo del sexo, según la especie' },
  LifeStageModel: {
    name: 'Etapa de vida',
    line: 'el modelo de la etapa de vida, según la especie',
  },
  IndividualModel: { name: 'Individuo', line: 'el modelo de individuos, según la especie' },
};

export const PREPARING_TEXTS = {
  stage: (name: StageName): { readonly name: string; readonly line: string } => STAGES[name],
  cardTitle: 'Propuestas del modelo',
  cardSubtitle: (step: string): string => `Preparando las propuestas de esta secuencia… ${step}`,
  step: (done: number, total: number, name: StageName): string =>
    `${String(done)} de ${String(total)}: ${STAGES[name].name.toLowerCase()}`,
  ring: (step: string): string => `Preparando · ${step}`,
  done: 'lista',
  running: 'en curso',
  waiting: 'pendiente',
  note: (usual: string): string =>
    `Tarda según la secuencia y tu computadora${usual === '' ? '' : `: esta etapa suele tardar ${usual}`}. Puedes pulsar «Luego» y seguir con otra.`,
  band: 'PACHA prepara las propuestas etapa por etapa. Espera unos segundos, o pulsa «Luego» y sigue con otra.',
  tracksToCome:
    'Sin pistas todavía: aparecen cuando el seguidor termina. Dibujas y guardas cuando terminen todas las etapas.',
  answerToCome: 'Cada parte de tu respuesta se llena cuando termina su etapa.',
  tracksUnknown: 'Sin pistas todavía: PACHA aún no sabe si terminó de preparar la secuencia.',
  answerUnknown: 'Podrás guardar cuando PACHA sepa si terminó de preparar la secuencia.',
  unreadable:
    'PACHA no pudo leer cómo va la preparación de la secuencia y vuelve a intentarlo. Guardas cuando lo lea.',
  nothingYet: 'Todavía nada',
  stagesToEnd: 'que terminen las etapas',
  laterFailed: 'PACHA no apartó la secuencia.',
} as const;

export const GUIDE_TEXTS = {
  banner: 'Estás en la guía de la primera vez · unos 2\u00a0minutos',
  end: 'Terminar la guía',
  skip: 'Saltar la guía',
  back: 'Atrás',
  next: 'Siguiente',
  finish: 'Empezar a anotar',
  step: (number: number, total: number): string => `Paso ${String(number)} de ${String(total)}`,
  replay: 'Ver la guía de la primera vez',
  parts: {
    Media: {
      title: 'Las fotos y el video',
      line: 'Miras la secuencia aquí: las fotos en orden y el video. Acerca con + y −; Espacio reproduce el video.',
    },
    Tracks: {
      title: 'Las pistas',
      line: 'Cada animal, persona o vehículo es una pista: su caja a lo largo de las fotos y el video. Con Tab llegas a cada animal para responder por él.',
    },
    ModelProposals: {
      title: 'Las propuestas del modelo',
      line: 'El modelo propone una especie por animal. «Ver» muestra solo sus cuadros; al pulsar un valor lo aceptas. Enter acepta las de los animales resaltados.',
    },
    Timeline: {
      title: 'La línea de tiempo',
      line: 'Aquí pasas de una foto a otra, reproduces el video y eliges su velocidad. Espacio lo reproduce o lo detiene.',
    },
    Answer: {
      title: 'Tu respuesta',
      line: '«Listo, siguiente» (A) la guarda y abre la próxima. Duda (D) la manda a los expertos; «No hay animal» (B) la deja vacía.',
    },
  } satisfies Readonly<Record<GuidePartName, { readonly title: string; readonly line: string }>>,
} as const;

/** The texts of the recompute of a sequence's proposals (UC-02 V16; Figma frame 51:2565). */
export const RECOMPUTE_TEXTS = {
  tool: 'Recalcular propuestas',
  toolHint: 'El detector y el seguidor vuelven a mirar esta secuencia.',
  title: 'Recalcular las propuestas',
  description:
    'El detector y el seguidor vuelven a mirar solo esta secuencia. Las propuestas anteriores quedan en el historial.',
  threshold: 'Umbral del detector',
  usual: 'el de siempre',
  brighter: 'Usar una copia con más brillo',
  help: 'Puedes bajar el umbral, usar la copia con más brillo o las dos cosas. PACHA anota con qué umbral y con qué imagen se hizo cada propuesta. La foto guardada no cambia. Las propuestas nuevas solo las ves tú. Las demás personas y las cifras de PACHA siguen con el resultado hecho con el umbral de siempre.',
  unchanged: 'Baja el umbral o usa la copia con más brillo para recalcular.',
  cancel: 'Cancelar',
  confirm: 'Recalcular',
  refused: 'No se pudo pedir el recálculo.',
  missing:
    'PACHA no puede recalcular en esta computadora: no hay un detector en uso, faltan o están dañados los archivos del detector, o no están las fotos de esta secuencia.',
  running: 'Recalculando las propuestas…',
  found: 'El recálculo terminó. Cada propuesta nueva dice con qué umbral e imagen se hizo.',
  nothing: 'El recálculo terminó sin propuestas nuevas.',
  failed: 'El recálculo no terminó. Puedes pedirlo otra vez.',
  listTitle: 'Propuestas del recálculo',
  typeField: 'Tipo de observación',
  /**
   * Writes one result of a recompute, such as «Animal 1 · Especie: Oso andino, 61 %».
   *
   * @param animal - The name of the track, such as «Animal 1».
   * @param field - The field's name.
   * @param value - The proposed value's name.
   * @param chance - The probability, such as «61 %».
   * @returns The line of the list.
   */
  made: (animal: string, field: string, value: string, chance: string): string =>
    `${animal} · ${field}: ${value}, ${chance}`,
  /**
   * Names how one recomputed value was made (UC-02 V16; TC-6).
   *
   * @param threshold - The detection threshold, such as «0,10».
   * @param input - Whether the detector read the media as taken or their brighter copy.
   * @returns The note under the value.
   */
  note: (threshold: string, input: Schemas['MediaInput']): string =>
    `Recalculada: umbral ${threshold}, ${input === 'BrighterCopy' ? 'copia con más brillo' : 'imagen guardada'}`,
} as const;
