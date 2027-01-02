/**
 * The Spanish words of the observation fields and the species list, kept apart so that the code
 * holds no screen text (C1 of D-1063). The words are those of frames 53:3441, 70:6159 and
 * 925:144851 (D-1117).
 */

import type { NeededColumn } from './fields-view.ts';
import { pageLocale } from '../../language.ts';
import { CATEGORIES, LISTS } from '../consensus-rule/texts.ts';

const counted = (count: number, one: string, many: string): string =>
  `${count.toLocaleString(pageLocale('es'))} ${count === 1 ? one : many}`;

// A retirement and a deletion warn in the same words of the proposals that name it (E2).
const proposals = (count: number): string =>
  `${counted(count, 'propuesta lo nombra. Queda como se hizo', 'propuestas lo nombran. Quedan como se hicieron')}, y desde ahora ninguna anotadora lo verá en ${count === 1 ? 'ella' : 'ellas'}. La especialista en aprendizaje automático puede relacionar otra vez la categoría del modelo.`;

export const FIELDS_TEXTS = {
  title: 'Ajustes de la organización',
  description: 'Lo que preguntan los lotes, cómo un campo llega a Final y los catálogos.',
  tabsLabel: 'Ajustes',
  tabs: { fields: 'Campos de observación', individuals: 'Individuos', campaigns: 'Campañas' },
  fields: 'Campos',
  fieldsNote: 'Lo que los anotadores responden sobre cada animal',
  newField: 'Nuevo campo',
  values: (count: number): string => counted(count, 'valor', 'valores'),
  list: 'lista',
  number: 'número',
  species: 'lista de especies',
  individual: 'individuo',
  pacha: 'de PACHA, fijo',
  restricted: 'restringido',
  hidden: 'oculto',
  retired: 'retirado',
  noRole: 'Solo una experta o una coordinadora define los campos de observación.',
  loading: 'Leyendo los campos…',
  hiddenField: 'La marca de restringido de este campo no te admite, así que no ves sus valores.',
  fixedField: 'PACHA mantiene este campo fijo: nadie lo cambia ni lo borra.',
  kindOf: (kind: string, readers: string): string => `Campo de ${kind} · ${readers}`,
  seenBy: {
    'every member': 'lo ven los anotadores',
    'coordinators only': 'solo lo ven las coordinadoras',
    'coordinators, experts and specialists': 'lo ven las coordinadoras, expertas y especialistas',
  },
  name: 'Nombre',
  otherName: 'Nombre en inglés',
  otherDefinition: 'Definición en inglés',
  kind: 'Tipo',
  listKind: 'Lista de valores',
  numberKind: 'Número',
  numberOption: 'Número:',
  numberNote: 'con su unidad, su rango y cuánto pueden diferir dos respuestas.',
  whatItRecords: 'Qué registra',
  severalValues: 'Una respuesta toma varios valores',
  oneValue: 'Una respuesta toma un valor',
  granularity: 'Cómo se responde',
  perAnimal: 'Una respuesta por animal',
  perTime: 'Rangos de tiempo a lo largo de la pista',
  numberOnce: 'Un número solo admite una respuesta por animal.',
  unit: 'Unidad',
  range: 'Rango',
  rangeValue: (lowest: string, highest: string): string => `de ${lowest} a ${highest}`,
  tolerance: 'Cuánto pueden diferir dos respuestas',
  rangeInRule: 'Una coordinadora cambia el rango y la diferencia en la regla de consenso.',
  openRule: 'Abrir la regla de consenso',
  dependsOn: 'Depende de',
  dependsHint: 'Puede depender de cualquier campo.',
  valuesHeading: (count: number): string =>
    `${counted(count, 'valor', 'valores')} · los marcados se muestran primero`,
  showFirst: (name: string): string => `Mostrar primero «${name}»`,
  retiredAnswers: (count: number): string =>
    `retirado · sigue legible en sus ${counted(count, 'respuesta', 'respuestas')}`,
  editValue: (name: string): string => `Cambiar «${name}»`,
  answers: (count: number): string => counted(count, 'respuesta lo usa', 'respuestas lo usan'),
  earlier: (names: string): string => `antes «${names}»`,
  added: 'nuevo',
  toRetire: 'se retirará',
  toRetireUsed: (uses: string): string => `retirar: ${uses}`,
  inOther: (name: string): string => `en inglés «${name}»`,
  quoted: (text: string): string => `«${text}»`,
  addValue: 'Agregar un valor',
  pasteList: 'Pegar una lista',
  regroup: 'Dividir o unir valores',
  onlyCoordinator: 'Solo una coordinadora puede marcar un campo como restringido.',
  restrict: 'Marcar como restringido',
  changeReaders: 'Cambiar quién lo lee o levantar la marca',
  retireField: 'Retirar el campo',
  keepField: 'No retirar el campo',
  deleteField: 'Borrar el campo',
  preview: 'Vista previa: así lo verá quien anota',
  previewMany: 'Puedes elegir más de uno · los marcados aparecen primero',
  definitionOf: (name: string, definition: string): string => `${name}: ${definition}`,
  unsaved: (count: number, field: string): string =>
    `Tienes ${counted(count, 'cambio', 'cambios')} sin guardar en «${field}»`,
  discard: 'Descartar',
  discardTitle: '¿Descartar los cambios sin guardar?',
  discardText: 'No cambia nada de lo guardado.',
  save: 'Guardar',
  saved: (field: string): string => `Guardado: «${field}».`,
  cancel: 'Cancelar',
  close: 'Cerrar',
  createTitle: 'Nuevo campo',
  createDescription: 'PACHA agrega el campo a tu organización con tu firma.',
  otherNote: (name: string): string => `Sin él, quien lee PACHA en inglés ve «${name}».`,
  listValues: 'Valores, uno por línea; la definición va después de «;»',
  perAnswer: 'Valores por respuesta',
  retiredValues: (count: number): string => counted(count, 'retirado', 'retirados'),
  create: 'Crear campo',
  created: (name: string): string => `Campo creado: «${name}».`,
  firstSetting:
    'El rango y la diferencia cuentan como el primer ajuste del campo en la regla de consenso, con tu firma.',
  needsName: 'Escribe un nombre.',
  needsValues: 'Escribe al menos un valor.',
  needsDescription: 'Escribe qué registra el campo.',
  needsDefinition: 'Escribe la definición.',
  needsNumber: 'Escribe la unidad, el rango («de 0 a 120») y la diferencia, de 0 o más.',
  repeatedValue: (name: string): string => `Dos valores se llaman «${name}».`,
  needsScientific: 'Escribe el nombre científico.',
  valueTitle: (name: string): string => `Valor «${name}»`,
  addValueTitle: 'Nuevo valor',
  valueDescription: 'Las respuestas siguen el nombre vigente; el historial guarda los anteriores.',
  scientificName: 'Nombre científico',
  definition: 'Definición en una línea',
  camtrapTerm: 'Término de Camtrap DP',
  keepValue: 'Guardar el valor',
  retireValue: 'Retirar',
  restoreValue: 'No retirar',
  deleteValue: 'Borrar',
  proposalsTitle: (name: string): string => `El modelo aún propone «${name}»`,
  proposalsText: proposals,
  retireAnyway: 'Retirar de todos modos',
  deleteTitle: (name: string): string => `¿Borrar «${name}»?`,
  deleteText: 'PACHA lo borra solo si ninguna respuesta lo usa.',
  deleteProposals: (count: number): string => `El modelo aún lo propone: ${proposals(count)}`,
  removed: (name: string, sequences: number, batches: readonly string[]): string =>
    [
      `Borrado: «${name}».`,
      sequences === 0
        ? ''
        : `PACHA revisa de nuevo ${counted(sequences, 'secuencia', 'secuencias')}.`,
      batches.length === 0 ? '' : `Salió de los lotes ${batches.join(', ')}.`,
    ]
      .filter(Boolean)
      .join(' '),
  inUse: 'Hay respuestas que lo usan: retíralo en vez de borrarlo. No se borró nada.',
  dependents: (names: string): string => `Dependen de este campo: ${names}. No cambió nada.`,
  restrictDependents: (names: string): string =>
    `Dependen de este campo: ${names}. Sus respuestas podrían revelar lo que esconde, así que no se marcó nada.`,
  circle: (names: string): string => `El cambio haría un círculo de dependencias: ${names}.`,
  nameHeldValue: (name: string, holder: string, field: string): string =>
    `«${name}» ya lo tiene el valor «${holder}» del campo «${field}».`,
  nameHeldField: (name: string, field: string): string =>
    `«${name}» ya lo tiene el campo «${field}».`,
  nameHeldRetired: ' Está retirado.',
  nameHeld: (name: string): string => `«${name}» ya está en uso.`,
  changedMeanwhile: 'Otra persona cambió este campo. Así está ahora.',
  identified: 'Se identifica por individuo',
  individualNameHeld:
    'Otro campo ya se llama «Individuo» o «Individual», el nombre del campo que identifica a cada animal. Cambia el nombre de ese campo y vuelve a intentarlo.',
  leaveTitle: (name: string): string => `Dejar de identificar «${name}» por individuo`,
  leaveCounted: (count: number): string =>
    `El catálogo guarda ${counted(count, 'individuo de esta especie. Dejará', 'individuos de esta especie. Dejarán')} de verse hasta que la especie vuelva a la lista.`,
  leaveUncounted:
    'El catálogo puede guardar individuos de esta especie. Dejarán de verse hasta que la especie vuelva a la lista.',
  leaveConfirm: 'Quitar de la lista',
  tableTitle: 'Importar una lista (CSV)',
  tableDescription:
    'La primera línea nombra las columnas. Cada valor necesita un nombre y, si es una especie, su nombre científico.',
  tableColumns:
    'Columnas que PACHA lee: nombre, nombre científico, definición, clase, orden, familia, gremio trófico, categoría UICN y categoría nacional.',
  file: 'Archivo CSV',
  pasted: 'O pega la tabla aquí',
  importRows: 'Agregar los valores',
  unreadable: 'PACHA no pudo leer la lista: guarda la tabla como CSV UTF-8. No agregó nada.',
  lacksColumn: (column: NeededColumn | null): string =>
    column === null
      ? 'PACHA no encontró una columna que necesita. No se agregó nada.'
      : `A la tabla le falta la columna de ${column === 'name' ? 'nombres' : 'nombres científicos'}. No se agregó nada.`,
  importDone: (added: number, rows: number, species: boolean): string =>
    `Se ${added === 1 ? 'agregó' : 'agregaron'} ${added.toLocaleString(pageLocale('es'))} de ${counted(rows, species ? 'especie' : 'valor', species ? 'especies' : 'valores')}`,
  importInField: (field: string): string => `En el campo «${field}».`,
  importRefused: 'Rechazados porque el nombre ya está en uso:',
  importIncomplete: (count: number): string =>
    `${counted(count, 'fila más no se agregó', 'filas más no se agregaron')}: falta el nombre o el nombre científico, o se repite un nombre.`,
  importThreats:
    'Categorías de amenaza propuestas. Una coordinadora las acepta en la regla de consenso:',
  threat: (list: string, category: string): string => `${list}: ${category}`,
  lists: LISTS,
  categories: CATEGORIES,
  splitTitle: 'Dividir o unir valores',
  splitDescription: 'Las respuestas quedan como se dieron.',
  splitThreats: {
    split:
      'Los valores nuevos toman la categoría de amenaza del anterior y su lugar en la lista sensible, hasta que una coordinadora los cambie en la regla de consenso.',
    merge:
      'El valor nuevo toma la categoría de amenaza y el lugar en la lista sensible del más amenazado de los que se unen, hasta que una coordinadora los cambie en la regla de consenso.',
  },
  split: 'Dividir un valor',
  merge: 'Unir valores',
  splitWhich: 'Valor que se divide',
  mergeWhich: 'Valores que se unen',
  newNames: 'Nombres nuevos, uno por línea; la definición va después de «;»',
  newSpecies: 'Especies nuevas, una por línea: nombre; nombre científico',
  mergedName: 'Nombre nuevo',
  needsSplit: 'Elige un valor y escribe al menos dos nombres nuevos.',
  needsMerge: 'Elige al menos dos valores y escribe el nombre nuevo.',
  regrouped: (before: string, after: string): string =>
    `Cambiado: ${before} ahora es ${after}. Las respuestas quedan como se dieron.`,
  restrictTitle: (field: string): string => `Marcar «${field}» como restringido`,
  restrictValues: (names: readonly string[]): string =>
    `Sus valores: ${names.map((each) => `«${each}»`).join(', ')}.`,
  readers: 'Quién lo ve y lo responde',
  coordinatorsOnly: 'Solo coordinadoras',
  expertsToo: 'También expertas y especialistas',
  agreeing: 'Respuestas que lo dan por Final',
  agreeingHint: 'Una, si no la cambias.',
  onlyCoordinatorMarks:
    'Solo una coordinadora puede marcarlo, porque la marca decide quién ve sus respuestas. «Cuántos» y «Tipo de observación» no se pueden marcar.',
  whenMarked:
    'Solo ven el campo las personas que admite la marca. PACHA lo quita de los lotes abiertos que lo preguntan.',
  restrictNumber: 'Es un campo de número.',
  markingHeading: 'Al marcarlo',
  signed: 'La marca queda registrada con tu firma.',
  markKeeps: (folder: string, values: number): string => {
    const kept =
      values === 0
        ? 'El nombre sigue'
        : values === 1
          ? 'El nombre y su valor siguen'
          : `El nombre y los ${values.toLocaleString(pageLocale('es'))} valores siguen`;
    return `Sus respuestas nuevas van a ${folder}. ${kept} en la configuración firmada.`;
  },
  mark: 'Marcarlo como restringido',
  needsAgreeing: 'Escribe un número entero de 1 a 10.',
  hasAnswers: (count: number): string =>
    `El campo ya tiene ${counted(count, 'respuesta', 'respuestas')}. Sus valores siguen legibles en la carpeta compartida, para cualquier miembro fuera de PACHA, si no las vacías.`,
  datasetVersions: (names: string): string =>
    `Versiones del conjunto de datos que lo llevan: ${names}.`,
  packages: (names: string): string =>
    `Paquetes ya exportados que no se pueden recuperar: ${names}.`,
  blank: 'Vaciar las respuestas, también en las versiones del conjunto de datos',
  restrictedDone: (field: string): string => `«${field}» quedó restringido.`,
  backups: (names: string): string => `Copias de respaldo que PACHA aún no limpia: ${names}.`,
  readersTitle: (field: string): string => `Cambiar quién lee «${field}»`,
  readersNow: {
    'every member': 'Ahora lo leen todos los miembros.',
    'coordinators only': 'Ahora lo leen solo coordinadoras.',
    'coordinators, experts and specialists':
      'Ahora lo leen coordinadoras, expertas y especialistas.',
  },
  moves: (count: number, from: string, to: string): string =>
    `${counted(count, 'respuesta pasa', 'respuestas pasan')} de ${from} a ${to}.`,
  confirmingHeading: 'Al confirmar',
  changeSigned: 'El cambio queda registrado con tu firma.',
  losesAccess:
    'Quienes pierden el acceso dejan de ver el campo. Sus computadoras borran su copia en su próxima actualización.',
  liftHeading: 'Si levantas la marca',
  lift: 'Levantar la marca',
  wouldBeRead: (count: number): string =>
    `${counted(count, 'respuesta pasaría', 'respuestas pasarían')} a la carpeta compartida, donde cualquier miembro puede ${count === 1 ? 'leerla' : 'leerlas'} fuera de PACHA.`,
  folders: {
    'every member': 'la carpeta compartida',
    'coordinators only': 'la carpeta de coordinadores',
    'coordinators, experts and specialists':
      'la carpeta que comparten coordinadoras, expertas y especialistas',
  },
  readersDone: (field: string): string => `Cambiado quién lee «${field}».`,
  confirm: 'Confirmar',
  speciesTitle: 'Especie: la lista de la organización',
  speciesDescription:
    'Una jerarquía de clase, orden, familia, género y especie. Quien anota puede responder en cualquier rango si no está segura.',
  importButton: 'Importar una lista (CSV)',
  newValue: 'Nuevo valor',
  taxonomy: 'Taxonomía',
  taxonomyNote: (count: number): string =>
    `${counted(count, 'valor', 'valores')} · la estrella marca los que se ven primero`,
  search: 'Buscar en la lista',
  noValues: 'La lista aún no tiene especies. Importa tu tabla de especies para anotar.',
  noMatch: 'Nada en la lista coincide.',
  ranks: { species: 'especie', genus: 'género', family: 'familia' },
  fieldRecords: (description: string, answer: string): string => `${description} · ${answer}`,
  first: 'Los que se ven primero',
  firstNote: 'Aparecen primero al anotar.',
  noneFirst: 'Marca con la estrella los que quieras ver primero.',
  changes: 'Cuando la taxonomía cambia',
  changesNote: 'Dividir o unir un valor sin perder respuestas',
  changesText:
    'Al dividir un valor, sus respuestas quedan como se dieron; cada campo Final sigue Final en el rango que comparten los valores nuevos, y su pregunta de especie pasa a las expertas.',
  speciesCrumb: 'Especie',
  failures: {
    noCore: 'PACHA todavía no responde. Inténtalo de nuevo en un momento.',
    notSent: 'No se envió la orden. Cierra PACHA, ábrelo y repite el paso.',
    role: 'Tu rol no permite este paso.',
    notBuilt: 'Esta parte de PACHA todavía no está construida.',
    unavailable: 'PACHA no puede hacerlo ahora. Conéctate a internet e inténtalo de nuevo.',
    fault: 'PACHA no pudo hacerlo. Nada cambió; inténtalo de nuevo.',
  },
};
