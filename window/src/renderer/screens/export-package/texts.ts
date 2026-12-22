/**
 * The Spanish texts of the export screen, in sentence case (CODING_RULES §3).
 *
 * The screen keeps every text here, so a change of wording touches one file. The texts follow
 * frames 58:5368, 58:5621 and 959:174266 of the Figma, and where a frame lacks a state the text
 * is new and the docs page lists it (D-1117).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { EvidenceLevel, ExportRequest, FieldKey } from './export-form.ts';

type Schemas = components['schemas'];

/**
 * Writes a count as the frames do, with a no-break space between the thousands: «4 812».
 *
 * The frames' separator is no locale's own, since Spanish writes «4.812» in Spain and «4,812» in
 * Mexico, so the function groups the digits itself and never reads the computer's language.
 *
 * @param count - A whole number, zero or more.
 * @returns Text such as «4 812».
 */
export function countText(count: number): string {
  return String(count).replace(/\B(?=(\d{3})+(?!\d))/gu, '\u00A0');
}

/** The Spanish name of each sampling design of Camtrap DP, as the surveys screen words it. */
export const DESIGN_LABELS: Readonly<Record<Schemas['SamplingDesign'], string>> = {
  simpleRandom: 'Aleatorio simple',
  systematicRandom: 'Aleatorio sistemático',
  clusteredRandom: 'Aleatorio por conglomerados',
  experimental: 'Experimental',
  targeted: 'Dirigido',
  opportunistic: 'Oportunista',
};

/** The words of the four evidence levels: the control's label, and the sentence of the result. */
export const EVIDENCE_TEXTS: Readonly<
  Record<EvidenceLevel, { readonly option: string; readonly sentence: string }>
> = {
  'Final fields': { option: 'Final', sentence: 'solo campos Final' },
  'Final fields and expert answers': {
    option: '+ expertas',
    sentence: 'campos Final y de expertas',
  },
  'every human answer': { option: 'Humano', sentence: 'todas las respuestas humanas' },
  'models only': { option: 'Modelo', sentence: 'solo modelos' },
};

/** The licences that the form offers; the core accepts any text for an internal package. */
export const LICENCES: readonly string[] = ['CC0', 'CC BY 4.0', 'CC BY-NC 4.0'];

/** The texts of the screen, which the tests read through the same names. */
export const TEXTS = {
  screenTitle: 'Exportar',
  // Frame 58:5368 adds «o publicar, o entradas para R». The screen offers neither yet.
  screenDescription: 'Un paquete Camtrap DP para compartir.',
  noMember: 'Entra con tu cuenta para exportar.',
  loading: 'Leyendo las campañas y las licencias…',
  retry: 'Volver a intentarlo',
  includesLabel: 'Qué incluye y qué no incluye un paquete',
  includesTitle: 'Incluye',
  includes: [
    'Despliegues, cámaras y sus periodos sin trabajar',
    'Observaciones al nivel de evidencia que elijas',
    'Las fotos y videos, si eliges que vayan dentro',
    'Las licencias de datos y de medios',
  ],
  excludesTitle: 'No incluye',
  // Frame 58:5368 sets the group in two columns of four and three items.
  excludesFirst: [
    'Archivos de fotos con personas, salvo en un paquete interno',
    'Coordenadas exactas, salvo si las pides en un paquete interno',
    'Lo que no alcanza el nivel de evidencia elegido',
    'Lo que está en la «Papelera» o marcado «borrado»',
  ],
  excludesSecond: [
    'Los campos marcados restringidos',
    'El sonido de los clips, si es para publicar',
    'Las conversaciones',
  ],
  contentTitle: 'Qué va en el paquete',
  scope: 'Alcance',
  scopeHint: 'una o varias campañas',
  scopePlaceholder: 'Elige una o varias campañas',
  scopeAll: 'Todas las campañas',
  scopeMany: (count: number): string => `${countText(count)} campañas`,
  scopeNote: 'Si las campañas difieren en diseño de muestreo, sale un paquete por diseño.',
  evidence: 'Nivel de evidencia',
  evidenceNote: 'Con «Modelo», las categorías no automatizadas salen sin clasificar.',
  files: 'Incluir los archivos de fotos y videos',
  peopleFiles: 'Incluir fotos con personas (solo paquete interno)',
  peopleFilesNote: 'Solo si la organización lo permitió con una elección firmada.',
  exactPlaces: 'Incluir las coordenadas exactas de las estaciones',
  lockNote:
    'Si eliges las coordenadas exactas o las fotos con personas, PACHA pide una contraseña y bloquea el paquete.',
  password: 'Contraseña del paquete',
  passwordHint: 'bloquea el paquete entero',
  produce: 'Producir el paquete',
  metadataTitle: 'Metadatos',
  title: 'Título',
  authors: 'Autores',
  authorsHint: 'con su rol y sin correo: quien lee escribe a la organización',
  authorsPlaceholder: 'Se toman de la campaña',
  design: 'Diseño de muestreo',
  designHint: 'se fija en la campaña',
  designPlaceholder: 'Se fija en la campaña',
  designOfSurvey: (name: string): string => `El de ${name}`,
  designOfEach: 'El de cada campaña',
  dataLicence: 'Licencia de los datos',
  mediaLicence: 'Licencia de las fotos',
  licencePlaceholder: 'Elige una licencia',
  byDefault: 'por defecto de la organización',
  saveDefaults: 'Usar estas licencias por defecto',
  defaultsSaved:
    'Las licencias por defecto de la organización quedaron guardadas, firmadas por ti.',
  destination: 'Destino',
  destinationHint: 'carpeta o unidad',
  // The Figma's example path, which a Windows computer writes; the field accepts any folder.
  destinationExample: 'D:\\Exportes',
  // The first two sentences are the words of frame 237:31792.
  noPackages:
    'Nada alcanza el nivel de evidencia. El paquete quedaría vacío. Cambia el alcance o el nivel.',
  noSurveys:
    'La organización todavía no tiene campañas. Crea una en «Campañas y despliegues» para exportar sus datos.',
} as const;

/** The texts of the dialog that asks before PACHA writes (UC-11 main steps 2 and 3). */
export const BEFORE_TEXTS = {
  title: 'Antes de escribir el paquete',
  subtitle: (scope: string, destination: string): string =>
    `${scope} · paquete interno · a ${destination}`,
  goesIn: 'Va en el paquete',
  leftOut: 'Queda fuera',
  nothingLeftOut: 'Nada queda fuera.',
  packageHeading: (design: string): string => `Diseño ${design.toLowerCase()}`,
  lock: (marks: string): string =>
    `PACHA bloquea el paquete entero con tu contraseña y lo marca «${marks}».`,
  cancel: 'Cancelar',
  close: 'Cerrar',
  produce: 'Producir el paquete',
} as const;

// The photos and videos of a package: their files, or only a reference to each.
function mediaPart(count: number, content: ExportRequest['media_content']): string {
  const one = count === 1;
  if (content === 'ReferencesOnly') {
    return `${countText(count)} ${one ? 'referencia de foto o video' : 'referencias de fotos y videos'}`;
  }
  return `${countText(count)} ${one ? 'foto o video' : 'fotos y videos'}`;
}

/** What a package holds, in the line that frame 959:174266 writes under «Va en el paquete». */
export function holdsLine(
  facts: {
    readonly deployments: number;
    readonly media: number;
    readonly observations: number;
    readonly individuals: number;
  },
  content: ExportRequest['media_content'],
): string {
  const deployments = `${countText(facts.deployments)} ${facts.deployments === 1 ? 'despliegue' : 'despliegues'}`;
  const media = mediaPart(facts.media, content);
  const observations = `${countText(facts.observations)} ${facts.observations === 1 ? 'observación' : 'observaciones'}`;
  const individuals = `${countText(facts.individuals)} ${facts.individuals === 1 ? 'individuo identificado' : 'individuos identificados'}`;
  return `${deployments}, ${media}, ${observations} y ${individuals}`;
}

/** The marks of an internal package, as the sidecar of the package names them (D-951, D-1005). */
export const MARK_TEXTS: Readonly<Record<Schemas['PackageMark'], string>> = {
  InternalPeople: 'interno: personas',
  InternalExactCoordinates: 'interno: coordenadas exactas',
};

/**
 * Where the screen lists what stays out. Frames 959:174266 and 58:5621 word some lines in two
 * ways, so the dialog and the result each take their frame's words.
 */
export const LeftOutPlace = { Dialog: 'dialog', Result: 'result' } as const;

/** One of the two places that list what stays out. */
export type LeftOutPlace = (typeof LeftOutPlace)[keyof typeof LeftOutPlace];

/**
 * The line of a package of references only. The core counts no file as left out for such a
 * request, so the screen says it itself (UC-11 main step 2).
 */
export const REFERENCES_ONLY_LINE = 'Los archivos de las fotos y videos: van solo sus referencias';

const ROUNDED = 'a 0,1 grado (unos 11 km), con la incertidumbre anotada';

/**
 * Writes the line of one thing that the export leaves out, as its frame words it.
 *
 * @param reason - What the core counted.
 * @param count - How many files, stations, sequences or fields the core counted.
 * @param place - Whether the dialog or the result lists the line.
 * @returns The line, without a final stop.
 */
export function leftOutLine(
  reason: Schemas['ExportLeftOutReason'],
  count: number,
  place: LeftOutPlace,
): string {
  const n = countText(count);
  const one = count === 1;
  const inDialog = place === LeftOutPlace.Dialog;
  switch (reason) {
    case 'MediaShowingPeople':
      if (!inDialog) {
        return one ? '1 foto con personas' : `${n} fotos con personas`;
      }
      return one
        ? 'El archivo de la foto con personas'
        : `Los archivos de las ${n} fotos con personas`;
    case 'ExactCoordinates':
      if (one) {
        return `Las coordenadas exactas: la estación sale ${ROUNDED}`;
      }
      return inDialog
        ? `Las coordenadas exactas: cada estación sale ${ROUNDED}`
        : `Las coordenadas exactas: las ${n} estaciones salen ${ROUNDED}`;
    case 'FieldBelowEvidenceLevel': {
      const sequences = one ? '1 secuencia' : `${n} secuencias`;
      return inDialog
        ? `Los campos por debajo del nivel elegido, en ${sequences}`
        : `${sequences} con campos por debajo del nivel`;
    }
    case 'RestrictedField':
      return one ? 'Un campo marcado restringido' : `${n} campos marcados restringidos`;
    case 'MediumInPapeleraOrErased':
      return one
        ? '1 foto o video en la «Papelera» o marcado «borrado»'
        : `${n} fotos y videos en la «Papelera» o marcados «borrado»`;
    case 'NoPersonAnswer':
      return one
        ? 'El archivo de 1 foto que ninguna persona respondió'
        : `Los archivos de ${n} fotos que ninguna persona respondió`;
    case 'PersonOrVehicleInAnswerOrProposal':
      return one
        ? 'El archivo de 1 foto o video con una persona o un vehículo en una respuesta o una propuesta'
        : `Los archivos de ${n} fotos y videos con una persona o un vehículo en una respuesta o una propuesta`;
    case 'ProtectedStation':
      return one
        ? 'El archivo de 1 foto de una estación protegida'
        : `Los archivos de ${n} fotos de estaciones protegidas`;
    case 'ClipSound':
      return one ? 'El sonido de 1 clip' : `El sonido de ${n} clips`;
    case 'UnclassifiedSequence':
      return one
        ? '1 secuencia que sale sin clasificar'
        : `${n} secuencias que salen sin clasificar`;
  }
}

/** The texts of the page while the core writes the package. */
export const WRITING_TEXTS = {
  title: 'PACHA está escribiendo el paquete',
  description:
    'PACHA revisa cada archivo y lo escribe en la carpeta de destino. Puedes seguir con otro trabajo.',
  waiting: 'Esperando a que empiece el trabajo…',
  running: 'Escribiendo el paquete…',
  queued: 'Esperando su turno…',
  stopping: 'Deteniéndose…',
  progress: 'Avance de la escritura',
  readFailed: 'PACHA no pudo leer el avance del trabajo. Vuelve a intentarlo en un momento.',
  stopped:
    'La exportación se detuvo y no dejó nada en la carpeta de destino. Puedes volver a producir el paquete.',
  failedUnread:
    'La exportación falló y PACHA no pudo leer sus causas. Nada llegó a la carpeta de destino.',
} as const;

// Where the species of a package come from at each level: a field that is not Final takes the
// answer that the consensus rule puts ahead, and at «Modelo» a model names it (UC-11 main step 2,
// D-530, D-839). Frame 58:5621 words only the Final case.
const SPECIES_SOURCES: Readonly<Record<EvidenceLevel, string>> = {
  'Final fields': 'al rango en que llegó a Final',
  'Final fields and expert answers':
    'de campos Final o de la respuesta que la regla de consenso pone delante donde respondió una experta o un especialista',
  'every human answer':
    'de campos Final o de la respuesta que la regla de consenso pone delante donde respondió una persona',
  'models only': 'según los modelos, en las categorías que su evaluación automatizó',
};

/** The texts of the page «Paquete listo» (UC-11 main step 4, frame 58:5621). */
export const READY_TEXTS = {
  title: (packages: number): string => (packages === 1 ? 'Paquete listo' : 'Paquetes listos'),
  // The core gives the standard with its version, as «Camtrap DP 1.0.2».
  validated: (standard: string): string => `válido según ${standard}`,
  locked: 'bloqueado con contraseña',
  another: 'Exportar otro',
  unread: (packages: number): string =>
    packages === 1
      ? 'El paquete se escribió, pero PACHA no pudo leer su nombre en la carpeta de destino.'
      : 'Los paquetes se escribieron, pero PACHA no pudo leer sus nombres en la carpeta de destino.',
  stats: {
    deployments: 'Despliegues',
    media: 'Fotos y videos',
    mediaReferences: 'Referencias de fotos y videos',
    observations: 'Observaciones',
    individuals: 'Individuos identificados',
  },
  figuresLabel: 'Cifras del paquete',
  knowTitle: 'Lo que conviene saber',
  evidence: 'Evidencia',
  evidenceValue: (level: EvidenceLevel): string =>
    `${EVIDENCE_TEXTS[level].sentence}, escrito en el paquete`,
  species: 'Especies',
  speciesValue: (level: EvidenceLevel, species: readonly string[]): string => {
    if (species.length === 0) {
      return 'Ninguna va en el paquete.';
    }
    const several = species.length > 1;
    const count = several ? `${countText(species.length)} especies` : '1 especie';
    const each = several && level === 'Final fields' ? 'cada una ' : '';
    return `${count}, ${each}${SPECIES_SOURCES[level]}: ${species.join(', ')}`;
  },
  leftOut: 'Quedó fuera',
  tags: 'Como etiquetas',
  tagsValue: (count: number): string =>
    count === 1
      ? 'Un campo de las observaciones, porque Camtrap DP no tiene columna para él'
      : `${countText(count)} campos de las observaciones, porque Camtrap DP no tiene columna para ellos`,
  lock: 'Bloqueo',
  lockValue: (marks: string): string =>
    `El paquete está bloqueado con tu contraseña y lleva la marca «${marks}».`,
  review: 'Revisión',
  reviewScanned: 'PACHA revisó cada archivo: no hay coordenadas exactas ni GPS en las fotos.',
  reviewExact:
    'Pediste las coordenadas exactas, así que PACHA no las busca en los archivos del paquete.',
  record: 'Registro',
  recordValue:
    'Registro de publicación firmado por ti: lleva la regla de consenso, los archivos de registro que PACHA leyó y la hora de la última conexión con la nube.',
} as const;

/** The texts of the band that lists what stopped the export (UC-11 E3). */
export const PROBLEM_TEXTS = {
  title: 'El paquete no se escribió',
  description: 'Nada llegó a la carpeta de destino. Corrige lo que sigue y vuelve a producirlo.',
  kinds: {
    ValidationError: 'No pasó la validación de Camtrap DP',
    MetadataIncomplete: 'Faltan metadatos',
    LicenceNotAccepted: 'Licencia no aceptada',
    DestinationLacksRoom: 'El destino no tiene espacio',
    ExportStopped: 'La exportación se detuvo',
    CloudStoreUnreachable: 'No hay conexión con la nube',
    ExactCoordinateFound: 'Hay una coordenada exacta',
  } satisfies Record<Schemas['ExportProblemKind'], string>,
  file: (file: string): string => `archivo ${file}`,
  field: (field: string): string => `campo ${field}`,
  // The errors that sit under a field of the form, as frame 58:5368 words «Falta la licencia de
  // las fotos».
  fields: {
    scope: 'Elige al menos una campaña.',
    title: 'Falta el título del paquete.',
    authors: 'Una campaña del alcance no tiene autores. Añádelos en la campaña.',
    design: 'Una campaña del alcance no tiene diseño de muestreo. Fíjalo en la campaña.',
    dataLicence: 'Falta la licencia de los datos.',
    mediaLicence: 'Falta la licencia de las fotos.',
    password: 'Falta la contraseña que bloquea el paquete.',
    peopleFiles: 'La organización no permitió los archivos de las fotos con personas.',
    destination: 'Escribe la carpeta o la unidad de destino.',
  } satisfies Record<FieldKey, string>,
  licenceNotAccepted: 'GBIF no acepta esta licencia de datos. Usa CC0, CC BY 4.0 o CC BY-NC 4.0.',
} as const;

/** The texts of a call that failed, one for each reason the core or the window gives. */
export const FAILURE_TEXTS = {
  role: 'Tu rol no permite exportar: el paquete lo produce la coordinación.',
  unknown: 'PACHA no reconoce a la persona o a una campaña del alcance.',
  invalid:
    'PACHA no aceptó la petición. Puede que otra exportación siga en curso; espera a que termine y vuelve a intentarlo.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición, y nada cambió.',
  fault: 'PACHA encontró un error y no pudo seguir.',
} as const;
