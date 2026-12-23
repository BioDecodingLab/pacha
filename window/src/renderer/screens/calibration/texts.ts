/**
 * The Spanish texts of the calibration (CODING_RULES, section 3), with the words of the methods
 * that the audit and the report name (section 1).
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

const plural = (count: number, one: string, many: string): string =>
  `${String(count)}\u00a0${count === 1 ? one : many}`;

/** The plain words of each model of the audit. */
export const MODELS: Readonly<Record<Schemas['AuditModel'], string>> = {
  MACE: 'MACE',
  'hierarchical Dawid–Skene': 'Dawid–Skene jerárquico',
};

/** The plain words of each method of the report, with what a model estimates. */
export const METHODS: Readonly<
  Record<Schemas['ValidationMethod'], { readonly name: string; readonly note: string }>
> = {
  RuleInUse: { name: 'Regla en uso (versión vigente)', note: '' },
  PlainMajority: { name: 'Mayoría simple', note: '' },
  Mace: {
    name: 'MACE',
    note: 'Estima cuántas veces cada persona responde por conocimiento y no al azar.',
  },
  HierarchicalDawidSkene: {
    name: 'Dawid–Skene jerárquico',
    note: 'Estima cuántas veces cada persona confunde una respuesta con otra.',
  },
};

/** Every text of the calibration. */
export const TEXTS = {
  calibrate: 'Calibrar con las respuestas de expertos',
  calculating: 'Calculando la calibración…',
  understood: 'Entendido',
  close: 'Cerrar',

  card: {
    title: 'Confiabilidad aprendida',
    intro: 'Calibra la regla para ver qué enseñan las respuestas de los expertos.',
    startingValues: 'Sin calibración: la regla usa el valor de partida de cada rol',
    reviewed: 'De la calibración que revisas',
    calibrated: (day: string, by: string): string => `Calibrada el ${day} por ${by}`,
    decide: 'Decidir sobre esta calibración',
    report: 'Ver el informe de validación',
    byGroup: 'Por persona y grupo de especies',
    byField: 'Por persona y campo',
    nothingByGroup: 'Ningún valor por grupo de especies todavía.',
    nothingByField: 'Ningún valor por campo todavía.',
    record: (share: string): string => `acertó el ${share}`,
    scores: (easy: string, hard: string): string => `fáciles ${easy} · difíciles ${hard}`,
    inUse: (value: string): string => `en uso ${value}`,
    atBound: 'en el tope',
    boundNote: (value: string): string =>
      `La regla la mantiene en ${value}, el límite del rango de su rol.`,
    flagged: 'Coinciden con expertos más de lo que explica el azar',
    flaggedNote: 'Solo las coordinadoras ven esta marca, que no pesa en ningún voto.',
    weights: 'Peso de sus cajas y tramos',
    weight: (box: string, span: string): string => `cajas ${box} · tramos ${span}`,
    becomes: 'Pasarían a ser Final',
    stops: 'Dejarían de ser Final',
    noChanges: 'Ningún campo cambiaría de estado.',
    precision: 'Precisión de cada modelo por categoría',
    precisionNote:
      'Se mide sobre las propuestas de cada modelo, con los ajustes habituales de la ' +
      'organización. No pesa en ningún voto.',
    audit: 'Auditoría',
    auditHidden:
      'PACHA no pudo anotar que viste estos campos, así que no muestra sus valores. Calibra ' +
      'otra vez cuando haya conexión.',
    auditOpening: 'Anotando que viste estos campos…',
  },

  change: {
    field: (code: string): string => `Campo de una secuencia (${code})`,
    becomes: (sureness: string): string => `Pasaría a ser Final · ${sureness}`,
    became: (sureness: string): string => `Pasó a ser Final · ${sureness} seguro`,
    stops: (sureness: string): string => `Dejaría de ser Final · ${sureness}`,
    stopped: 'Dejó de ser Final · necesita más respuestas',
    earlier: (count: number): string =>
      ` · cambió de estado ${plural(count, 'vez', 'veces')} antes`,
  },

  audit: {
    none: 'La auditoría no encontró ningún campo por encima de la línea de auditoría.',
    found: (count: number, line: string): string =>
      `La auditoría encontró ${plural(count, 'campo', 'campos')} donde un modelo estadístico ` +
      `está más seguro de otro valor que la regla (línea de auditoría: ${line}).`,
    methods:
      'MACE estima cuántas veces cada persona responde por conocimiento y no al azar. ' +
      'Dawid–Skene jerárquico estima cuántas veces cada persona confunde una respuesta con ' +
      'otra.',
    one: (model: string, value: string, share: string, line: string): string =>
      `${model} ve más probable «${value}» (${share}) que la regla, por encima de la línea ` +
      `de auditoría del ${line}.`,
    same: (model: string, value: string, share: string, line: string): string =>
      `Los dos modelos ven más probable «${value}» que la regla; el más seguro es ${model} ` +
      `(${share}), por encima de la línea de auditoría del ${line}.`,
    several: (model: string, value: string, share: string, line: string): string =>
      `Los dos modelos ven más probables valores distintos que la regla; el más seguro es ` +
      `${model}, que ve «${value}» (${share}), por encima de la línea de auditoría del ${line}.`,
  },

  dialog: {
    ready: 'Nueva calibración lista',
    ruleChanged: 'La regla cambió',
    recalculated: 'Se calculó otra vez',
    changes: (become: number, stop: number): string =>
      `${plural(become, 'campo pasaría', 'campos pasarían')} a ser Final y ` +
      `${String(stop)}\u00a0${stop === 1 ? 'dejaría' : 'dejarían'} de serlo.`,
    newVersion: (by: string, version: number, time: string): string =>
      `${by} guardó la versión ${String(version)} de la regla a las ${time}. PACHA calculó ` +
      `todo otra vez con la versión ${String(version)}.`,
    since: (when: string, confirmed: number, changed: number, others: number): string =>
      `Desde ${when} ${confirmed === 1 ? 'llegó' : 'llegaron'} ` +
      `${plural(confirmed, 'campo confirmado', 'campos confirmados')} por expertos, ` +
      `${plural(changed, 'campo Final cambió', 'campos Final cambiaron')} y ` +
      `${others === 1 ? 'llegó' : 'llegaron'} ` +
      `${plural(others, 'respuesta más', 'respuestas más')}.`,
    sinceUnknown: 'Llegaron respuestas desde que se calcularon los valores.',
    atTime: (time: string): string => `las ${time}`,
    onDay: (day: string, time: string): string => `el ${day} a las ${time}`,
    modelNote: 'Precisión por categoría: no pesa en ningún voto',
    noValueChanges: 'Ningún valor cambiaría.',
    keep: 'Mantener los valores',
    accept: 'Aceptar la calibración',
    review: 'Revisar los valores',
  },

  nothing: {
    title: 'Todavía no hay respuestas confirmadas por expertos',
    text:
      'Ningún experto ha confirmado todavía una respuesta de la organización: no hay nada que ' +
      'aprender. PACHA mantiene los valores en uso. Desde la primera respuesta confirmada, ' +
      'cada número empieza a moverse hacia el registro de su persona.',
  },

  otherCounted: {
    title: 'Otra coordinadora calibró antes',
    text: (by: string, time: string): string =>
      `${by} guardó una calibración a las ${time} y llegó primero a la nube, así que cuenta. ` +
      'Tu calibración queda en el historial como no contada. Revisa otra vez los valores.',
  },

  arrived: {
    title: 'Llegó otra calibración',
    text: (by: string, time: string): string =>
      `${by} guardó una calibración a las ${time} y llegó a tu computadora antes de que ` +
      'aceptaras. Revisa los valores otra vez. No se guardó nada tuyo.',
  },

  ruleFirst: {
    title: 'Tu calibración no cuenta',
    text: (by: string, time: string, version: number, previous: boolean): string =>
      `${by} cambió la regla a las ${time} y la nube la registró antes que tu calibración. ` +
      'Tu calibración queda en el historial como no contada. PACHA juzga otra vez cada campo ' +
      `con la versión ${String(version)} y ${
        previous ? 'la calibración anterior' : 'el valor de partida de cada rol'
      }.`,
  },

  waiting: {
    title: 'Tu calibración espera a la nube',
    text:
      'PACHA la guardó y la envió. Contará cuando la nube la registre, y PACHA lo comprueba ' +
      'cada pocos segundos.',
    readAgain: 'Leer otra vez',
  },

  unread: {
    title: 'PACHA no pudo leer el estado de tu calibración',
    text:
      'PACHA la guardó y la envió, pero no pudo leer si ya cuenta. Lo intenta otra vez cada ' +
      'pocos segundos.',
  },

  declined:
    'No se guardó ninguna calibración. Las discrepancias de la auditoría siguen yendo a la ' +
    'cola de revisión, y las anotadoras marcadas siguen marcadas solo para las coordinadoras.',

  saved: {
    title: 'Calibración guardada',
    description: (by: string, replaces: boolean, version: number): string =>
      `Calibración guardada, firmada por ${by} y enviada al momento. ` +
      `${replaces ? 'Reemplaza a la calibración anterior' : 'Es la primera calibración'} y se ` +
      `calculó con la versión ${String(version)} de la regla.`,
    judged: 'Campos juzgados otra vez',
    judgedNote: 'Con los valores nuevos, en esta computadora y en las demás',
    noChanges: 'Ningún campo cambió de estado.',
    told:
      'PACHA avisa a todas las coordinadoras y a quienes respondieron los campos que dejaron ' +
      'de ser Final.',
    audit: 'Auditoría',
    auditNote: 'Discrepancias guardadas con la calibración',
    toReview: (count: number): string =>
      `${plural(count, 'discrepancia va', 'discrepancias van')} a la cola de revisión.`,
    noDisagreements: 'La auditoría no encontró discrepancias.',
    notYourBatches: 'No llegan a tus lotes de revisión, porque ya viste sus valores aquí.',
    restricted:
      'De un campo restringido solo se nombra el campo; sus valores se quedan en su carpeta.',
  },

  report: {
    title: 'Informe de validación',
    description: (sequences: number): string =>
      `Reproduce ${sequences === 1 ? 'la secuencia' : `las ${String(sequences)} secuencias`} ` +
      'que los expertos comprobaron al azar. Cada campo se decide solo con lo que PACHA sabía ' +
      'cuando quedó Final.',
    back: 'Volver',
    loading: 'Calculando el informe…',
    nothingChecked: 'Los expertos todavía no han comprobado ninguna secuencia al azar.',
    accuracy: 'Acierto por método',
    accuracyNote: (sequences: number): string =>
      `${plural(sequences, 'secuencia comprobada', 'secuencias comprobadas')} al azar · ` +
      'versión vigente de la regla',
    method: 'Método',
    hit: 'Acierto',
    interval: 'Intervalo al 95\u00a0%',
    between: (low: string, high: string): string => `${low} a ${high}`,
    others: 'Otras cifras de cada método',
    missed: 'Animales perdidos',
    answers: 'Respuestas por campo Final',
    confidence: 'Aciertos en lo que da por seguro al 95\u00a0%',
    noConfidence: 'nada seguro todavía',
    monthly: 'Acierto de cada método, mes a mes',
    recall:
      'Aciertos por especie: de las secuencias que son de cada especie, cuántas reconoce cada ' +
      'método',
    recallShare: 'Aciertos',
    confirmed: {
      accepted: (share: string, low: string, high: string): string =>
        `Los expertos confirman el ${share} de las propuestas aceptadas (intervalo al ` +
        `95\u00a0%: ${low} a ${high}).`,
      chosen: (share: string, low: string, high: string): string =>
        `Los expertos confirman el ${share} de las especies que eligieron las personas ` +
        `(intervalo al 95\u00a0%: ${low} a ${high}).`,
      noAccepted: 'Ninguna propuesta aceptada está todavía entre lo que comprobaron los expertos.',
      noChosen:
        'Ninguna especie elegida por una persona está todavía entre lo que comprobaron los ' +
        'expertos.',
    },
    experts: 'Acuerdo entre expertos',
    expertsNote: 'Las mismas secuencias, respondidas sin verse',
    expertsCompared: 'Cada experto, comparado con la mayoría de los otros:',
    noExperts:
      'Todavía no hay acuerdo que medir: hace falta que dos expertos o más respondan las ' +
      'mismas secuencias. Con un experto o ninguno, PACHA no mide el error de los expertos.',
    agreed: (agreed: number, compared: number): string =>
      `${String(agreed)} de ${String(compared)}`,
    agreement: (share: string, low: string, high: string): string =>
      `${share}, de ${low} a ${high}`,
    twoExperts: 'Con solo dos expertos, PACHA no puede decir cuál se equivocó.',
    detector: (
      threshold: string,
      dayMissed: number,
      day: number,
      nightMissed: number,
      night: number,
    ): string =>
      `Con su umbral de ${threshold}, el detector no encontró nada en ${String(dayMissed)} de ` +
      `las ${String(day)} secuencias con animal de día y en ${String(nightMissed)} de las ` +
      `${String(night)} de noche.`,
    detectorVote: (points: string): string =>
      `Estos fallos dejan su voto fijo en ${points} puntos.`,
    strict: (fields: number): string =>
      'Con la regla estricta de especie sensible siempre que una respuesta nombre una, ' +
      `${plural(fields, 'campo más habría ido', 'campos más habrían ido')} a los expertos.`,
    small: (sequences: number): string =>
      `Este informe se basa en ${plural(sequences, 'secuencia', 'secuencias')}; validar la ` +
      'regla necesita 1\u00a0000.',
  },

  names: {
    person: (code: string): string => `Persona ${code}`,
    group: (code: string): string => `Grupo ${code}`,
    field: (code: string): string => `Campo ${code}`,
    value: (code: string): string => `otro valor (${code})`,
    model: (code: string): string => `Modelo ${code}`,
  },

  failures: {
    accept: {
      needsCloud: 'Guardar una calibración necesita conexión con la nube. No se guardó nada.',
      unconfirmed:
        'PACHA no pudo confirmar si guardó la calibración. Comprueba la fecha de la última ' +
        'calibración antes de intentarlo otra vez.',
    },
    decline: {
      needsCloud: 'Guardar la auditoría necesita conexión con la nube. No se guardó nada.',
      unconfirmed:
        'PACHA no pudo confirmar si guardó la auditoría y las marcas. Mantener los valores no ' +
        'guarda ninguna calibración.',
    },
  },
} as const;
