/**
 * The Spanish texts of the tab «Registro de campo», apart from its components, so that one
 * place holds every word a person reads (CODING_RULES, section 3).
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** The label of each meaning that a question of the form can fill. */
export const MEANING_LABELS: Readonly<Record<Schemas['VisitAnswerKind'], string>> = {
  Action: 'Acción de la visita',
  DateAndTime: 'Fecha y hora',
  CameraOn: 'Encendida',
  FirstPhotoDate: 'Fecha de la primera foto',
  LastPhotoDate: 'Fecha de la última foto',
  CardTakenOut: 'Tarjeta que sale',
  CardPutIn: 'Tarjeta que entra',
  Camera: 'Cámara',
  CameraBrought: 'Cámara que entra en un reemplazo',
  StationName: 'Nombre de la estación',
  Altitude: 'Altitud',
  GpsReading: 'Lectura del GPS',
  Purposes: 'Objetivos',
  Carcass: 'Carcasa',
  CarcassSupplied: 'Carcasa suministrada',
  CarcassAnimal: 'Animal de la carcasa',
  CarcassWeight: 'Peso de la carcasa',
  CarcassState: 'Estado de la carcasa',
  ControlPhoto: 'Foto de control',
  ClockFoundWrong: 'El reloj estaba mal',
  CameraTimeBeforeCorrection: 'Hora de la cámara antes de corregirla',
};

/** The words of each action of a visit. */
export const ACTION_LABELS: Readonly<Record<Schemas['VisitAction'], string>> = {
  placement: 'Colocación',
  revision: 'Revisión',
  retrieval: 'Retiro',
  swap: 'Reemplazo',
  relocation: 'Reubicación',
};

/** What each change of a question says about it (UC-13 E8). */
export const CHANGE_LABELS: Readonly<Record<Schemas['QuestionChange'], (q: string) => string>> = {
  New: (q) =>
    `La pregunta «${q}» es nueva: no coincide con nada. Emparéjala, o déjala sin emparejar: sus respuestas se guardan como están, solo para verlas.`,
  Renamed: (q) => `La pregunta «${q}» cambió de nombre.`,
  Missing: (q) => `Falta la pregunta «${q}», que estaba emparejada.`,
};

/** Why PACHA cannot read a file (UC-13 E10, D-676). */
export const FILE_PROBLEMS: Readonly<Record<Schemas['RegisterFileProblem'], string>> = {
  ExcelMatrix:
    'PACHA no lee una matriz de Excel en la versión 1. Elige una exportación del proyecto de Epicollect, en CSV o JSON.',
  NotAnEpicollectExport:
    'PACHA solo lee una exportación del proyecto de Epicollect, en CSV o JSON.',
  Damaged: 'PACHA no puede leer el archivo: no existe, está dañado o no es texto.',
};

/** Why Epicollect did not answer (UC-13 E9). */
export const CONNECTION_FAILURES: Readonly<Record<Schemas['ConnectionFailure'], string>> = {
  AccessRefused: 'Epicollect rechaza el ID y el secreto del cliente.',
  Unreachable: 'PACHA no pudo llegar a Epicollect.',
};

/** The texts of the tab and its dialogs. */
export const TEXTS = {
  tab: 'Registro de campo',
  project: {
    title: 'Proyecto de Epicollect',
    readOnly: 'PACHA solo lee: nunca cambia los datos de Epicollect.',
    connected: 'Conectado',
    lastRead: (when: string) => `Última lectura: ${when}.`,
    neverRead: 'PACHA todavía no lee las entradas.',
    secret:
      'El secreto del cliente está en la carpeta de coordinación y en este equipo. PACHA lee en línea, en una computadora de coordinación.',
    name: 'Nombre del proyecto',
    clientId: 'ID del cliente',
    clientSecret: 'Secreto del cliente',
    clientHint: 'Los da la persona que administra el proyecto, en la página de su aplicación.',
    connect: 'Conectar',
    search: 'Buscar entradas nuevas',
    replace: 'Cambiar el ID y el secreto del cliente',
    disconnect: 'Desconectar',
    disconnectTitle: 'Desconectar el proyecto',
    disconnectText:
      'PACHA borra el secreto de la carpeta de coordinación y de cada equipo de coordinación. Los despliegues importados se quedan.',
    replaceTitle: 'Cambiar el cliente del proyecto',
    replaceText: 'PACHA comprueba el acceso y borra el secreto anterior.',
    replaced: 'El proyecto sigue conectado con el cliente nuevo. PACHA borró el secreto anterior.',
    disconnected: 'PACHA desconectó el proyecto y borró el secreto.',
    save: 'Guardar',
    reading: 'Leyendo el estado del proyecto…',
    refused:
      'PACHA no pudo entrar al proyecto: revisa el nombre, el ID y el secreto del cliente, y tu conexión.',
  },
  file: {
    title: 'Importar el registro de campo',
    description:
      'Para cuando el proyecto no está conectado o no responde: una exportación de Epicollect, en CSV o JSON.',
    path: 'Ruta del archivo exportado',
    pathHint: 'Escribe la ruta completa, como /home/ana/visitas.csv.',
    read: 'Leer el archivo',
    kept: 'El archivo tiene coordenadas y nombres del personal: solo una coordinadora lo importa.',
  },
  choices: {
    zone: 'Zona horaria',
    surveys: 'Campañas de sus despliegues (opcional)',
    from: 'Desde',
    to: 'Hasta',
    title: 'Importar desde Epicollect',
    description: 'PACHA lee las entradas del periodo. Nada cambia hasta que confirmes.',
    read: 'Leer las entradas',
  },
  questions: {
    title: 'Preguntas del formulario que cambiaron',
    description: 'Solo una coordinadora lo importa: trae coordenadas y nombres del personal.',
    file: 'Archivo',
    saved: (name: string) => `${name} · exportación de Epicollect, con el emparejamiento guardado`,
    form: 'Formulario',
    connected: 'El proyecto de Epicollect conectado, con el emparejamiento guardado',
    change: 'Cambio',
    kinds: { New: 'Pregunta nueva', Renamed: 'Pregunta renombrada', Missing: 'Falta una pregunta' },
    ifMissing: 'Si falta una',
    ifMissingText:
      'Si falta la pregunta de la acción, empareja otra pregunta con ella, o cancela y PACHA no lee nada.',
    leave: 'Dejarla sin emparejar',
    match: 'Emparejar con otra pregunta',
    next: 'Seguir',
    cancel: 'Cancelar',
  },
  mapping: {
    title: 'Importar el registro de campo',
    description:
      'La primera vez emparejas cada pregunta con un dato de PACHA; después, PACHA usa ese emparejamiento al momento.',
    steps: ['Subir el archivo', 'Emparejar preguntas', 'Revisar', 'Importar'],
    done: 'Hecho:',
    question: 'Pregunta del formulario',
    projectSource: 'Proyecto de Epicollect',
    projectLine: 'Las preguntas del formulario conectado',
    fileLine: (format: string, zone: string) =>
      `Exportación de Epicollect${format} · zona horaria UTC${zone}, la de tu última respuesta`,
    surveyLine: (names: string) => ` · campaña ${names} (opcional)`,
    data: 'Dato de PACHA',
    state: 'Estado',
    none: 'Sin emparejar',
    matched: 'Emparejada',
    keptAsWritten: 'Se guarda como está',
    forCoordinators: 'Solo coordinación',
    waitsCard: 'Espera su tarjeta',
    grouped: 'Se agrupan',
    forClock: 'Para el reloj',
    back: 'Volver',
    importDeployments: 'Importar los despliegues',
    saveOnly: 'Guardar el emparejamiento',
    needed: (names: string) => `Falta emparejar: ${names}.`,
    replaces: 'Al guardar, este emparejamiento reemplaza al anterior. Revisa todas las preguntas.',
    forbidden:
      'Este equipo no guarda el emparejamiento anterior. Conecta el proyecto o importa en el equipo donde se emparejó.',
    missingNeeded: 'Falta una pregunta que los despliegues necesitan: emparéjala o cancela.',
    coordinatesTitle: 'Las coordenadas',
    coordinates:
      'Van a la carpeta de coordinación. Las demás personas ven la estación a un km de distancia, o a once km si allí se registró una especie sensible, como el oso andino.',
    changesTitle: 'Si el formulario cambia',
    changes:
      'Si una pregunta del formulario aparece, cambia de nombre o falta, PACHA la señala y la emparejas otra vez. PACHA solo lee una exportación de Epicollect, en CSV o JSON, no una matriz de Excel.',
    saved: 'PACHA guardó el emparejamiento.',
  },
  preview: {
    title: (visits: string, deployments: string) => `${visits} · ${deployments}`,
    description: (source: string, zone: string) =>
      `${source}, en UTC${zone}. Nada cambia hasta que confirmes.`,
    period: (from: string, to: string) => `Del ${from} al ${to}`,
    fileSource: (name: string) => `Archivo ${name}`,
    clean: 'Sin dudas',
    nothing: 'No hay entradas nuevas para registrar.',
    doubt: 'Duda',
    typed: 'Escrita a mano',
    typedHelp:
      'Los nombres que PACHA no tiene en sus listas: confírmalos como nuevos o emparéjalos con una de ellas.',
    correct: 'Ver y corregir cada agrupación',
    include: 'Confirmar este despliegue',
    includeLabel: (deployment: string) => `Confirmar ${deployment}`,
    visits: (count: string) => `Ver ${count}`,
    noCamera: 'sin cámara',
    noLists:
      'PACHA no pudo leer las listas de cámaras y estaciones, así que un nombre conocido puede entrar como nuevo.',
    grouped: 'Agrupadas',
    groupedText: (cameras: string, stations: string) => `${cameras} y ${stations}`,
    restore: 'Restaurar la cámara borrada',
    asNew: 'Confirmar como nueva',
    listed: 'Emparejar con una de las listas',
    listedHelp: 'Se une a la estación de la lista con ese nombre.',
    accept: 'Aceptar el arreglo',
    refuse: 'No aceptar el arreglo',
    endDate: 'Fecha del retiro',
    atLastPhoto: 'Terminarlo en la última foto con hora confirmada',
    byDate: 'Dar la fecha del retiro',
    waitsCamera: 'Espera que nombres la cámara; PACHA todavía no registra ese nombre.',
    lastPhotoNeeds:
      'Terminarlo en la última foto necesita una foto con hora confirmada. Sin ella, da la fecha del retiro.',
    faults: {
      camera:
        'PACHA no registró nada: un despliegue ya registrado no puede cambiar de cámara. Elige otra vez su cámara o desmarca ese despliegue.',
      photo:
        'PACHA no registró nada. Si ninguna foto del despliegue tiene hora confirmada, elige «Dar la fecha del retiro» y confirma otra vez.',
    },
    mayBeUnread:
      'Si la pregunta que cambió era la de la acción, la fecha y hora o la cámara, PACHA no lee las entradas. Vuelve a leer y elige «Emparejar con otra pregunta».',
    later: 'Después',
    confirmClean: 'Confirmar las que no tienen dudas',
    confirm: (deployments: string) => `Confirmar ${deployments}`,
    done: (deployments: string) => `PACHA registró ${deployments}.`,
  },
  conflict: {
    title: 'Estas entradas ya están registradas',
    text: 'PACHA no registra ninguna dos veces.',
    by: (who: string, when: string) => `${who} las registró el ${when}.`,
    byYou: (when: string) => `Las registraste tú el ${when}.`,
    unknown: 'PACHA no pudo averiguar quién registró sus entradas.',
    line: (deployment: string, said: string) => `${deployment}: ${said}`,
    leftOut: 'Al volver a leer, desmarca el despliegue que ya tiene entradas registradas.',
    other: 'Otra persona de coordinación',
    again: 'Volver a leer',
    close: 'Cerrar',
  },
  changed: {
    title: 'Entradas que cambiaron en Epicollect',
    description:
      'PACHA muestra cada respuesta junto a la que tiene. Nada cambia hasta que confirmes.',
    held: 'PACHA tiene',
    remote: 'Epicollect dice',
    corrected: 'La corrección hecha en PACHA',
    takeRemote: 'Tomar la de Epicollect',
    keep: 'Conservar la de PACHA',
    skip: 'Después',
    confirm: 'Confirmar',
    empty: 'Sin respuesta',
    unchanged: 'Epicollect no la cambió, así que queda la corrección hecha en PACHA.',
    noDeployment:
      'La cámara no tiene un despliegue abierto que empiece antes de la visita. Si confirmas con «Conservar la de PACHA», PACHA no vuelve a ofrecer este cambio. Para aplicarlo, elige «Después», registra ese despliegue e importa otra vez el mismo periodo o archivo.',
    refused:
      'PACHA no registró nada. Puede que no tenga la cámara que da Epicollect, o que las fechas nuevas pongan una cámara en dos despliegues a la vez. Si confirmas con «Conservar la de PACHA», PACHA no vuelve a ofrecer el cambio. Para aplicarlo, elige «Después», registra lo que falta o corrige las fechas, e importa otra vez el mismo periodo o archivo.',
  },
  rebuild: {
    heading: (code: string) => `Así queda ${code} si confirmas`,
    unnamed: 'el despliegue',
    before: 'Antes',
    after: 'Después',
    dates: 'Fechas',
    cards: 'Tarjetas',
    nights: 'Noches-cámara',
    ongoing: 'en curso',
    noCards: 'ninguna',
    same: (value: string) => `${value}, sin cambio`,
    rules:
      'Si un despliegue rehecho no cumple una de las cinco reglas, aparece como duda con su arreglo propuesto, que confirmas o cambias.',
  },
  deleted: {
    title: 'Entradas que ya no están en Epicollect',
    description:
      'PACHA lo revisa una vez al día. Muestra cada visita registrada cuya entrada ya no existe en Epicollect, con una sugerencia. Nada cambia hasta que aceptes o cambies cada una.',
    visit: 'Visita registrada',
    suggestion: 'Qué sugiere PACHA y por qué',
    decide: 'Tú decides',
    suggestDelete: 'Sugiere borrarla',
    suggestKeep: 'Sugiere conservarla',
    repeated: (when: string | undefined) =>
      `La repite otra visita registrada${when === undefined ? '' : `, la del ${when}`}: la misma cámara, estación, día y acción. Si la conservas, queda dos veces.`,
    alone: 'Ninguna otra visita registrada la repite (misma cámara, estación, día y acción).',
    loses: (deployment: string, cards: string) =>
      `Si la borras, ${deployment} pierde esta visita${cards === '' ? '' : ` y la tarjeta ${cards} deja de figurar entre sus tarjetas`}.`,
    kept: 'Si la conservas, su historia dice que ya no está en Epicollect y la revisión diaria no la vuelve a ofrecer.',
    card: (card: string, hour: string) =>
      `Tiene la tarjeta ${card}. Si aceptas, pasa a la visita ${hour}; si no estás de acuerdo, la visita y su tarjeta se quedan.`,
    repeating: (hour: string | undefined) =>
      hour === undefined ? 'que la repite' : `de las ${hour}`,
    move: (card: string, hour: string | undefined) =>
      hour === undefined ? `Mover ${card}` : `Mover ${card} a las ${hour}`,
    noMove: 'No moverla',
    acceptDelete: 'Aceptar: borrarla',
    acceptKeep: 'Aceptar: conservarla',
    changeDelete: 'Cambiar: borrarla',
    changeKeep: 'Cambiar: conservarla',
    camera: (name: string) => `cámara ${name}`,
    cards: (names: string) => `tarjeta ${names}`,
    deployment: 'el despliegue',
    refused:
      'PACHA no registró nada. Puede que las fechas nuevas pongan una cámara en dos despliegues a la vez. Prueba con otra fecha.',
  },
  lists: {
    title: 'Listas para el formulario',
    description:
      'PACHA prepara las listas de cámaras, estaciones y tarjetas para las preguntas de búsqueda del formulario. Quien administra el proyecto las agrega: PACHA solo lee Epicollect.',
    prepare: 'Preparar las listas',
    cameras: 'Cámaras',
    stations: 'Estaciones',
    cards: 'Tarjetas',
    others: (count: string) => `${count} escrituras de tarjetas para revisar`,
    proposed: 'Preguntas opcionales que PACHA propone',
  },
  flow: {
    crumb: 'Importar el registro',
    reading: 'PACHA está leyendo las entradas…',
    back: 'Volver',
    failed: 'PACHA no pudo leer el registro',
  },
  failures: {
    noCore: 'PACHA no pudo hablar con su núcleo. Reintenta en un momento.',
    cloud: {
      Accepted: 'PACHA necesita la nube para guardar esto. Reintenta en un momento.',
      Full: 'La nube no tiene espacio para guardar esto. Libera espacio y reintenta.',
      ReserveOnly: 'La nube está casi llena y solo guarda lo urgente. Libera espacio y reintenta.',
      Refused:
        'La nube rechaza lo que escribe este equipo. Revisa su acceso a la carpeta compartida y reintenta.',
    },
    fault: 'PACHA no pudo completar la acción.',
    role: 'Solo una coordinadora puede hacer esto.',
    unavailable: 'PACHA no pudo llegar a un servicio que necesita. Reintenta en un momento.',
  },
} as const;
