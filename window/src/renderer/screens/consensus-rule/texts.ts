/**
 * The Spanish texts of the consensus rule page, from the frames of UC-37 (D-1117). The core
 * writes no screen text, so the words of each parameter, case and refusal live here (C1 of
 * D-1063). The frames' decision codes and prototype marks are left out.
 */

import type { components } from '../../../shared/api/schema.ts';
import type { ScalarName } from './rule-view.ts';

type Schemas = components['schemas'];

/** The label, definition and effect of each parameter with one value (D-692). */
export const PARAMETERS: Record<
  ScalarName,
  { readonly label: string; readonly definition: string; readonly effect: string }
> = {
  ordinary_target: {
    label: 'Confianza objetivo',
    definition: 'La seguridad que un campo necesita para quedar Final.',
    effect: 'Subirla deja menos campos Final y pide más respuestas. Bajarla deja más.',
  },
  sensitive_target: {
    label: 'Confianza objetivo para especies sensibles',
    definition: 'La seguridad que necesita un campo de una especie sensible.',
    effect: 'Subirla pide más respuestas para las especies sensibles.',
  },
  minimum_agreeing_people: {
    label: 'Personas de acuerdo, como mínimo',
    definition: 'Las personas que deben coincidir en un valor. Una experta cuenta como dos.',
    effect: 'Subirlo pide más personas por campo. Bajarlo pide menos.',
  },
  annotator_starting_reliability: {
    label: 'Confiabilidad inicial de una anotadora',
    definition: 'La probabilidad de que acierte, hasta que una calibración aprenda la suya.',
    effect: 'Solo cuenta para quien aún no tiene una confiabilidad aprendida.',
  },
  expert_starting_reliability: {
    label: 'Confiabilidad inicial de una experta o una especialista',
    definition: 'La probabilidad de que acierte, hasta que una calibración aprenda la suya.',
    effect: 'Solo cuenta para quien aún no tiene una confiabilidad aprendida.',
  },
  animal_answer_weight: {
    label: 'Peso de una respuesta de animal',
    definition: 'Cuánto cuenta una respuesta que nombra un animal, elegida o aceptada.',
    effect: 'Con un peso mayor, un animal llega antes a lo que pide la regla.',
  },
  blank_answer_weight: {
    label: 'Peso de una respuesta vacía',
    definition: 'Cuánto cuenta una respuesta de secuencia vacía.',
    effect: 'Con un peso menor, una vacía necesita más respuestas o el voto del detector.',
  },
  blank_minimum_annotators: {
    label: 'Anotadoras de acuerdo en una vacía, como mínimo',
    definition: 'Cuántas anotadoras deben responder vacía antes de que quede Final.',
    effect: 'Una vacía queda Final solo sin ninguna detección y sin que nadie vea un animal.',
  },
  detector_blank_weight: {
    label: 'Tope del voto del detector',
    definition: 'El voto fijo, en puntos, del detector cuando no encuentra nada en una vacía.',
    effect: 'Con un tope menor, el detector pesa menos. Ninguna calibración lo aprende.',
  },
  answers_before_experts: {
    label: 'Respuestas antes de ir a expertas',
    definition: 'Respuestas de anotadoras tras las que un campo que no es Final va a expertas.',
    effect: 'Con un número menor, los campos difíciles llegan antes a las expertas.',
  },
  sensitive_species_experts: {
    label: 'Expertas de acuerdo',
    definition: 'Cuántas expertas deben coincidir en la especie de una especie sensible.',
    effect: 'Una especialista cuenta como experta.',
  },
  annotators_beside_one_expert: {
    label: 'Anotadoras de acuerdo junto a una experta',
    definition: 'Cuántas anotadoras bastan junto a una sola experta en una especie sensible.',
    effect: 'El campo va a las expertas con el motivo «Especie sensible».',
  },
  individual_needs_expert: {
    label: 'Experta entre quienes coinciden',
    definition: 'Si el campo del individuo necesita una experta entre quienes coinciden.',
    effect: 'Sin una experta entre quienes coinciden, el campo del individuo espera.',
  },
  count_tolerance_share: {
    label: 'Tolerancia del conteo',
    definition:
      'La parte de la mediana dentro de la que coinciden dos conteos subidos a mano. Un conteo de las pistas coincide solo si es exacto.',
    effect: 'Una parte mayor deja coincidir conteos más distintos.',
  },
  blank_audit_share: {
    label: 'Parte de las vacías que se auditan',
    definition: 'La parte de las vacías Final que se sortean para que una experta las revise.',
    effect: 'Con una parte mayor, las expertas revisan más vacías.',
  },
  audit_line: {
    label: 'Línea de la auditoría',
    definition: 'La seguridad de un modelo en otro valor que manda un campo a las expertas.',
    effect: 'Una línea menor manda más campos a las expertas.',
  },
  random_check_share: {
    label: 'Parte de las secuencias que una experta revisa al azar',
    definition: 'La parte de las secuencias Final que se sortean para una experta.',
    effect: 'La calibración aprende de estas revisiones y valida la regla.',
  },
  box_match_overlap: {
    label: 'Superposición para emparejar',
    definition: 'La superposición desde la que dos cajas o dos tramos son lo mismo.',
    effect: 'Subirla empareja menos cajas y tramos. Bajarla empareja más.',
  },
};

/** The heading of each group of parameters. */
export const GROUP_TITLES = {
  confidence: 'Confianza',
  people: 'Personas',
  weights: 'Pesos y topes',
  experts: 'Cuándo va a las expertas',
  count: 'Conteo',
  audit: 'Auditoría',
  boxes: 'Cajas y tramos de comportamiento',
} as const;

/** The units that follow a number input. */
export const UNITS: Partial<Record<ScalarName, string>> = {
  blank_minimum_annotators: 'anotadoras',
  detector_blank_weight: 'pts',
  count_tolerance_share: '%',
  blank_audit_share: '%',
  audit_line: '%',
  random_check_share: '%',
};

const people = (count: number, one: string, many: string): string =>
  `${String(count)} ${count === 1 ? one : many}`;

/** The name of each case of the requirements (D-945). */
export const CASES: Record<Schemas['FinalityCase'], string> = {
  OrdinarySpecies: 'Una especie común',
  SensitiveSpeciesSpeciesWithExpert: 'La especie de una especie sensible',
  SensitiveSpeciesSpeciesWithoutExpert: 'La especie de una especie sensible, sin experta activa',
  SensitiveSpeciesCountSexOrLifeStage:
    'El conteo, el sexo o la etapa de vida de una especie sensible',
  Blank: 'Una vacía',
};

/** The Spanish words of each threat category. */
export const CATEGORIES: Record<Schemas['ThreatCategory'], string> = {
  Extinct: 'Extinta',
  'Extinct in the Wild': 'Extinta en estado silvestre',
  'Critically Endangered': 'En peligro crítico',
  Endangered: 'En peligro',
  Vulnerable: 'Vulnerable',
  'Near Threatened': 'Casi amenazada',
  'Least Concern': 'Preocupación menor',
  'Data Deficient': 'Datos insuficientes',
  'Not Evaluated': 'No evaluada',
};

/** The name of each threat list. */
export const LISTS: Record<Schemas['ThreatList'], string> = {
  IUCN: 'Lista de la UICN',
  national: 'Lista nacional',
};

/** Every other text of the page. */
export const TEXTS = {
  title: 'Regla de consenso',
  description: (organisation: string) =>
    `La regla única de ${organisation} decide cuándo un campo queda Final. Cada computadora la aplica a las respuestas que tiene y recalcula los campos cuando llega una versión nueva.`,
  noRole: 'Solo una coordinadora ve y cambia la regla de consenso.',
  loading: 'Cargando la regla…',
  retry: 'Reintentar',
  inForce: 'Regla vigente',
  version: (version: number) => `Versión ${String(version)}`,
  signed: (name: string, when: string) => `firmada por ${name} · ${when}`,
  stepsLabel: 'Pasos',
  steps: ['Da los parámetros', 'Ve el efecto', 'Confirma', 'Regla vigente'],
  parameters: 'Parámetros',
  valuesOf: (version: number) => `Valores de la versión ${String(version)} y lo que cambies`,
  valuesStamped: (version: number) => `Valores de la versión ${String(version)}`,
  intro:
    'Dos algoritmos: el voto de cada campo y el emparejamiento de cajas y tramos de comportamiento. Cada parámetro muestra el valor que PACHA recomienda.',
  allRecommended: 'Todos los valores son los recomendados.',
  apart: (count: number) =>
    count === 1
      ? '1 parámetro se aparta de lo recomendado.'
      : `${String(count)} parámetros se apartan de lo recomendado.`,
  restoreAll: 'Volver a todos los recomendados',
  restore: (label: string) => `Volver al recomendado: ${label}`,
  restoreShort: 'Volver al recomendado',
  recommended: 'Recomendado',
  recommendedIs: (value: string) => `Recomendado: ${value}`,
  before: (value: string) => `antes ${value}`,
  about: (label: string) => `Qué es «${label}»`,
  range: (low: string, high: string) => `Rango: de ${low} a ${high}.`,
  fieldRange: (low: string, high: string, unit: string, tolerance: string) =>
    `De ${low} a ${high}${unit} · tolerancia de ${tolerance}${unit}`,
  lead: (points: string) => `= ${points} puntos de ventaja`,
  perAnswer: (points: string) => `= ${points} puntos por respuesta`,
  notANumber: 'Escribe un número.',
  between: (label: string, low: string, high: string) =>
    `${label}: debe estar entre ${low} y ${high}.`,
  below: (label: string, high: string) => `${label}: debe ser menor que ${high}.`,
  dependsOn: (label: string) => `Depende de «${label}».`,
  needsHighest: (name: string) => `Escribe el valor más alto de «${name}» para guardar el cambio.`,
  yes: 'sí',
  no: 'no',
  flagTitle: 'Campo con bandera',
  flag: 'Un campo con bandera espera a una experta aunque ya tenga lo que pide la regla.',
  waiver:
    'Mientras la organización no tiene una experta activa, ni una especialista activa para una especie sensible, PACHA no espera a la experta de una especie sensible ni de un campo con bandera.',
  restricted: 'Respuestas de acuerdo en un campo restringido',
  noRestricted: 'La organización no tiene campos restringidos.',
  agreements: (name: string) => `Respuestas de acuerdo en «${name}»`,
  agreementsDefinition: 'Las respuestas de acuerdo que hacen Final el campo, las dé quien las dé.',
  agreementsEffect: 'El campo queda Final cuando tantas respuestas coinciden, quien las dé.',
  numberFields: 'Campos de número de la organización',
  noNumberFields: 'La organización no tiene campos de número con rango.',
  numberNote:
    'Si acortas el rango, las respuestas fuera de él dejan de contar y quedan en el historial.',
  lowest: (name: string) => `Valor más bajo de «${name}»`,
  highest: (name: string) => `Valor más alto de «${name}»`,
  tolerance: (name: string) => `Tolerancia de «${name}»`,
  lowestShort: 'Desde',
  highestShort: 'Hasta',
  toleranceShort: 'Tolerancia',
  species: 'Especies',
  sensitive: 'Especies sensibles',
  sensitiveNote:
    'Por defecto, las vulnerables o peores en la lista de la UICN o la nacional. Las que tienen candado no se quitan. Una especie con Datos insuficientes o No evaluada no es sensible hasta que la añadas a mano.',
  noSensitive: 'Ninguna especie es sensible.',
  remove: (name: string) => `Quitar «${name}» de las especies sensibles`,
  locked: (name: string) => `«${name}» no se puede quitar. Ver por qué`,
  addSpecies: 'Añadir una especie sensible',
  choose: 'Elige una especie',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  namesLoading: 'Cargando los nombres…',
  keptSpecies: (count: number) =>
    `${people(count, 'especie sensible se conserva', 'especies sensibles se conservan')} sin cambios.`,
  staysTitle: (name: string) => `«${name}» sigue siendo sensible`,
  stays:
    'La tabla de especies la da como Vulnerable o peor. Sus estaciones ya protegidas siguen protegidas. Sin la protección, una estación donde se responda o se adivine desde ahora se vería dentro de PACHA a unos 1 km, en vez de unos 11 km, para quienes no son coordinadoras. Los archivos que salen de PACHA siguen mostrando todas las estaciones a unos 11 km. Una posición que se filtró no se puede recuperar.',
  understood: 'Entendido',
  lowered: (name: string) =>
    `«${name}» sigue siendo sensible. Sale de las especies sensibles solo cuando una coordinadora la quita a mano, en una versión posterior a la que baja sus categorías.`,
  today: (iucn: string, national: string) => `Hoy: UICN, ${iucn}; lista nacional, ${national}.`,
  categories: 'Categorías de amenaza',
  categoriesNote:
    'La categoría de cada especie en la lista de la UICN y en la nacional. Solo una coordinadora las cambia; una experta las propone desde la tabla de especies.',
  editCategories: 'Ver y cambiar las categorías de una especie',
  noCategory: 'Sin categoría',
  proposals: 'Propuestas de las expertas',
  noProposals: 'Propuestas de las expertas: ninguna espera.',
  proposal: (species: string, list: string, category: string) =>
    `${species}: ${category} (${list})`,
  proposedBy: (name: string, when: string) => `Propuesta de ${name} · ${when}`,
  accept: (species: string) => `Aceptar la propuesta sobre «${species}»`,
  reject: (species: string) => `Rechazar la propuesta sobre «${species}»`,
  acceptShort: 'Aceptar',
  rejectShort: 'Rechazar',
  accepted: 'Aceptada: se aplica al confirmar la regla.',
  undo: 'Deshacer',
  rejectTitle: 'Rechazar la propuesta',
  rejectDescription: 'La propuesta sale de la lista y la regla no cambia.',
  reason: 'Motivo',
  cancel: 'Cancelar',
  alreadyDecided: 'Otra coordinadora ya decidió esa propuesta.',
  ranks: 'Rango aceptado de cada grupo',
  noGroups: 'La organización todavía no tiene grupos de especies.',
  boxesNote:
    'Segundo algoritmo: junta las cajas y los tramos de comportamiento que varias personas marcaron sobre lo mismo.',
  boxWeightTitle: 'Peso de cada caja o tramo',
  boxWeight:
    'Lo que la calibración aprendió de cómo dibuja su autora. Hasta la primera calibración, los puntos de su autora en el voto; después, una persona sin cajas confirmadas pesa el promedio aprendido de su rol.',
  boxPresenceTitle: 'Si la caja o el tramo está',
  boxPresence: 'Lo decide el voto.',
  boxMedian:
    'La caja de la observación toma, en cada lado, la mediana ponderada de las cajas emparejadas.',
  seeEffect: 'Ver el efecto',
  backTo: (version: number) => `Volver a la versión ${String(version)}`,
  confirm: 'Confirmar la regla',
  keep: 'Mantener la regla vigente',
  working: 'Calculando el efecto…',
  sending: 'Enviando la regla a la nube y esperando su confirmación.',

  voteTitle: 'Cómo vota la regla',
  voteRows: {
    annotator: 'Anotadora',
    expert: 'Experta',
    specialist: 'Especialista',
    final: 'Final',
    blank: 'Una vacía',
    sensitive: 'Especie sensible',
    individual: 'Individuo',
    unknown: '«No sé»',
    notVisible: '«No se ve»',
  },
  voteAnswer: (reliability: string, points: string) =>
    `${reliability} de confiabilidad = ${points} puntos por respuesta`,
  voteExpert: ' Una experta cuenta como dos personas.',
  voteFinal: (
    points: string,
    target: string,
    sensitivePoints: string,
    sensitive: string,
    minimum: number,
  ) =>
    `El valor que va adelante gana por ${points} puntos (${target}) o ${sensitivePoints} en una especie sensible (${sensitive}), con al menos ${people(minimum, 'persona', 'personas')} de acuerdo.`,
  voteBlank: (weight: string, annotators: number, detector: string) =>
    `Cada respuesta vale ${weight} de sus puntos. Queda Final con al menos ${people(annotators, 'anotadora', 'anotadoras')}, ninguna detección y nadie que vea un animal, y el detector suma su voto de ${detector} puntos si no encuentra nada.`,
  voteSensitive: (experts: number, beside: number) =>
    `La especie pide ${people(experts, 'experta', 'expertas')}, o 1 experta y ${people(beside, 'anotadora', 'anotadoras')} de acuerdo con ella.`,
  voteIndividual: 'Una experta entre quienes coinciden.',
  voteNoIndividual: 'No pide una experta.',
  voteUnknown: 'De una anotadora pone una bandera: el campo espera la respuesta de una experta.',
  voteNotVisible: 'Es un valor: vota como cualquier otro.',

  requirements: 'Lo que hace falta para que un campo quede Final',
  requirementsNote:
    'Con los valores que estás poniendo y cada rol en su confiabilidad inicial. Cada porcentaje se redondea hacia abajo.',
  needs: (mixes: string) => `Hace falta: ${mixes}.`,
  needsBlank: (mixes: string) =>
    `Hace falta: ${mixes}, con el detector sin hallar nada y nadie que avise de un animal.`,
  mix: (experts: number, annotators: number, percent: string) =>
    `${[
      experts > 0 ? people(experts, 'experta', 'expertas') : '',
      annotators > 0 ? people(annotators, 'anotadora', 'anotadoras') : '',
    ]
      .filter((part) => part !== '')
      .join(' y ')} (${percent})`,
  or: ', o ',
  against: (count: number, before: number) =>
    `Una respuesta en contra pide ${people(count, 'persona más', 'personas más')} de acuerdo. Tras ${people(before, 'respuesta', 'respuestas')} de anotadoras, el campo va a las expertas.`,
  againstAnnotators: (count: number) =>
    count === 0
      ? 'Una respuesta en contra no pide a nadie más.'
      : `Una respuesta en contra pide ${people(count, 'anotadora más', 'anotadoras más')} de acuerdo.`,
  againstBlank:
    'Una respuesta que avisa de un animal detiene la vacía y la manda a la revisión de vacías, donde responde 1 experta.',

  effect: 'El efecto de los valores nuevos',
  unconfirmed: 'sin confirmar: nada cambió todavía',
  changes: (count: number, list: string) =>
    `Cambias ${people(count, 'valor', 'valores')}: ${list}.`,
  noChanges: 'No cambias ningún valor.',
  changeSpecies: (added: string, removed: string) =>
    [
      added === '' ? '' : `añades ${added} a las especies sensibles`,
      removed === '' ? '' : `quitas ${removed}`,
    ]
      .filter((part) => part !== '')
      .join(' y '),
  changeCategories: (name: string) => `categorías de ${name}`,
  changeNumber: (name: string) => `rango o tolerancia de «${name}»`,
  changeAgreements: (name: string) => `respuestas de acuerdo en «${name}»`,
  changeProposals: (count: number) => people(count, 'propuesta aceptada', 'propuestas aceptadas'),
  aSpecies: 'una especie',
  aField: 'un campo',
  method:
    'PACHA hace Final un campo cuando la suma de los puntos de quienes coinciden supera a las demás lo que pide la regla. La vista previa cuenta a cada persona con su confiabilidad aprendida. Si no tiene una, cuenta con el promedio de su rol en la última calibración o, antes de la primera, con la inicial de su rol.',
  becoming: (count: number) => `Pasarían a Final (${String(count)})`,
  leaving: (count: number) => `Dejarían de ser Final (${String(count)})`,
  none: 'Ninguno.',
  columns: {
    field: 'Campo',
    value: 'Valor adelante',
    now: 'Ahora',
    then: 'Con los valores nuevos',
  },
  isFinal: 'Final',
  needsPeople: 'necesita otra persona',
  sure: (percent: string, asked: string) => `${percent} seguro · la regla pide ${asked}`,
  answered: (value: string, count: number) =>
    `«${value}»: ${String(count)} ${count === 1 ? 'respuesta' : 'respuestas'}`,
  noAnswers: 'Sin respuestas contadas',
  // The core writes an answer that holds no value by its kind, in English.
  kinds: new Map([
    ['not visible', 'No se ve'],
    ['unknown', 'No sé'],
  ]),
  hidden: 'Respuestas ocultas',
  show: (field: string) => `Mostrar las respuestas de ${field}`,
  showShort: 'Mostrar las respuestas',
  showTitle: '¿Mostrar las respuestas de este campo?',
  showExpert: 'El campo sale de tu trabajo de revisión y pasa a otra experta.',
  showOwn: 'PACHA cierra tus propias respuestas de esa secuencia.',
  loadingRow: 'Cargando…',
  unreadRow: 'PACHA no pudo leer esta secuencia.',
  more: 'Ver más filas',
  batches: 'Lotes y asignaciones',
  needing: 'Lotes retenidos que necesitarían más personas',
  holding: 'Lotes que tendrían más personas de las que necesitan',
  completing: 'Asignaciones que pasarían a Completa',
  needingLine: (batch: string, count: number) =>
    `${batch}: necesitaría ${people(count, 'persona más', 'personas más')}.`,
  holdingLine: (batch: string, count: number) =>
    `${batch}: tendría ${people(count, 'persona más', 'personas más')} de las que necesita. Nadie sale del lote.`,
  completingLine: (name: string, batch: string) => `${name}, en ${batch}.`,
  sequences: (count: number) => `Secuencias que se cerrarían o se reabrirían (${String(count)})`,
  noSequences: 'Ninguna: no cambias el rango aceptado de ningún grupo.',
  sequenceLine: (done: boolean) => (done ? 'se cerraría' : 'se reabriría'),
  notCalculated: 'PACHA todavía no calcula esta parte.',
  narrowedInLaterVersion: 'PACHA calculará esta parte en la versión 0.5.0.',
  boxCount: (count: number) =>
    people(count, 'caja o tramo cambiaría.', 'cajas o tramos cambiarían.'),
  fieldCount: (count: number) =>
    people(count, 'campo dejaría de ser Final.', 'campos dejarían de ser Final.'),
  stationCount: (count: number) => people(count, 'estación cambiaría.', 'estaciones cambiarían.'),
  narrowed: 'Campos que dejarían de ser Final por un rango más corto',
  noNarrowed: 'Ninguno: no acortas el rango de ningún campo de número.',
  boxes: 'Cajas y tramos que aparecerían, desaparecerían o se moverían',
  noBoxes: 'Ninguna: no cambias el emparejamiento, ni quién pesa en el voto.',
  stations: 'Estaciones cuya posición compartida cambiaría',
  noStations: 'Ninguna: no cambias las especies sensibles.',
  protectedStays: 'Una estación ya protegida sigue protegida.',
  removedSpecies: (name: string) =>
    `Una estación donde se responda o se adivine «${name}» desde ahora se vería dentro de PACHA a unos 1 km, en vez de unos 11 km, para quienes no son coordinadoras.`,

  warningTitle: 'Las personas activas no alcanzan',
  annotatorsShort:
    'Las anotadoras activas no bastan para hacer Final un campo. Una experta cuenta como dos personas.',
  keepOrChange: 'Puedes mantener el valor o cambiarlo.',
  sensitiveShort: (experts: number, beside: number) =>
    `Ningún campo de especie de una especie sensible puede quedar Final, porque pide ${people(experts, 'experta', 'expertas')}, o 1 experta y ${people(beside, 'anotadora', 'anotadoras')}.`,
  onList: (count: number) =>
    `${people(count, 'campo esperaría', 'campos esperarían')} en la lista «necesita otro experto o un especialista».`,
  forExpert: (count: number) =>
    `${people(count, 'campo esperaría', 'campos esperarían')} a una experta.`,
  changeValue: 'Cambiar el valor',

  meanwhileTitle: 'Otra coordinadora cambió la regla',
  meanwhile: (version: number, name: string, when: string) =>
    `Rige la versión ${String(version)}, de ${name}, del ${when}. Tus cambios siguen puestos sobre ella: revisa su efecto y confirma otra vez.`,
  supersededTitle: 'Tu cambio no cuenta',
  superseded: (version: number, name: string, when: string) =>
    `La versión ${String(version)}, de ${name}, del ${when}, llegó antes a la nube y es la que cuenta. Tu cambio queda en el historial como «No cuenta»: hazlo de nuevo sobre ella.`,
  reapply: (version: number) => `Cargar la versión ${String(version)} con mi cambio`,
  waitingTitle: 'Tu cambio espera la confirmación',
  waiting: 'La nube todavía no sella tu cambio, y la versión anterior sigue vigente.',
  readAgain: 'Volver a leer',
  cloudNeeded:
    'PACHA necesita la nube para guardar la regla. Conéctate y vuelve a confirmar; tus cambios siguen puestos.',
  staysRefused:
    'Una especie que una lista da como Vulnerable o peor no puede dejar de ser sensible. Vuelve a añadirla.',

  confirmedTitle: 'La regla en vigor',
  confirmed: (version: number, name: string) =>
    `Versión ${String(version)} en vigor, firmada por ${name}.`,
  replaced: (version: number) => `Reemplazó estos valores de la versión ${String(version)}:`,
  replacedLine: (label: string, before: string, after: string) => `${label}: ${before} → ${after}`,
  noMaximum: 'sin máximo',
  speciesAdded: (name: string) => `Especies sensibles: se añadió ${name}.`,
  speciesRemoved: (name: string) => `Especies sensibles: se quitó ${name}.`,
  categoryOf: (list: string, species: string) => `${list}, ${species}`,
  after: [
    'Cada otra computadora la aplica en su próximo intercambio: en cinco minutos si está conectada, o en el primero cuando vuelva a conectarse.',
    'Un campo que deja de ser Final vuelve a ofrecerse a quien falte.',
    'Ninguna respuesta cambia, y la versión anterior queda en el historial.',
  ],
  failures: {
    noCore: 'PACHA todavía no responde.',
    notSent: 'PACHA no pudo enviar el pedido.',
    role: 'Tu rol no permite esta acción.',
    unknown: 'PACHA ya no encuentra ese registro.',
    unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentarlo en un momento.',
    fault: 'PACHA tuvo un error. Vuelve a intentarlo.',
  },
} as const;
