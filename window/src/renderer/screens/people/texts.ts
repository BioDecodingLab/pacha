/**
 * The Spanish texts of the screen «Personas» and its dialogs (UC-36), from the Figma frames
 * 53:2871, 53:3183, 134:13675, 61:6174, 929:158628, 61:6227, 61:6255, 929:158698 and
 * 929:158733. A role reads in one form for every person, since PACHA records no gender.
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** Each role as a badge, a switch and a column header name it. */
export const ROLE_NAMES: Readonly<Record<Schemas['Role'], string>> = {
  annotator: 'Anotador',
  expert: 'Experto',
  specialist: 'Especialista',
  coordinator: 'Coordinador',
  'ML practitioner': 'Practicante de ML',
};

/** What each role does, under its switch (frame 53:3183). */
export const ROLE_HINTS: Readonly<Record<Schemas['Role'], string>> = {
  annotator: 'Toma lotes y responde secuencias',
  expert: 'Revisa dudas y corrige campos Final',
  specialist: 'Recibe las secuencias que un experto le escala',
  coordinator: 'Gestiona lotes, personas y la organización',
  'ML practitioner': 'Entrena y evalúa modelos',
};

/** Each folder of the cloud store, as a sentence names it. */
export const FOLDER_NAMES: Readonly<Record<Schemas['FolderKind'], string>> = {
  SharedFolder: 'la carpeta compartida',
  ThirdFolder: 'la de campos restringidos',
  CoordinatorsFolder: 'la de coordinación',
};

/** Each state of an assignment. */
export const ASSIGNMENT_STATES: Readonly<Record<Schemas['AssignmentState'], string>> = {
  Issued: 'Asignada',
  'Being worked': 'En curso',
  Complete: 'Completada',
  'Handed back': 'Devuelta',
  Reassigned: 'Reasignada',
  Cancelled: 'Cancelada',
};

/** What anonymising removes or leaves, one sentence per effect of the core (D-770). */
export const EFFECTS: Readonly<Record<Schemas['DestructiveEffect'], string>> = {
  NameAndContactErased: 'Se borran sus archivos de persona y el texto de su nombre para mostrar.',
  StorageKeepsUploadingAccount: 'El almacenamiento conserva la cuenta que subió cada archivo.',
  OtherOrganisationsKeepName: 'Sus otras organizaciones conservan su nombre.',
  ReturnsAsNewPerson:
    'Si vuelve, se registra como una persona nueva, con la confiabilidad inicial de su rol.',
  ComputerCopiesRemain: 'Las copias en otras computadoras siguen hasta que PACHA se abra en ellas.',
  BackupsKeepPersonFiles:
    'Cada copia de respaldo conserva sus archivos de persona hasta su próxima ejecución.',
  CannotBeUndone: 'No se puede deshacer.',
};

/** Each act that changes a person's access (E12). */
export const SECURITY_ACTS: Readonly<Record<Schemas['SecurityAct'], string>> = {
  RoleRemoved: 'se le quitó un rol',
  PersonSetInactive: 'quedó inactivo',
  ComputerKeyRevoked: 'se revocó una computadora',
};

/** The part of a use case that a role may do, one phrase per code of the core's role matrix. */
export const PARTS: Readonly<Record<string, string>> = {
  review_batch: 'solo lotes de revisión',
  named_review_batch: 'solo lotes que lo nombran',
  survey_design: 'solo el diseño',
  surveys_with_deployments: 'consulta con despliegues',
  surveys_without_deployments: 'consulta sin despliegues',
  own_record: 'solo su registro',
  own_flag_doubt: 'solo su duda',
};

/** The reasons for which the core refuses an act, one sentence each. */
export const REFUSALS = {
  ContactAlreadyRegistered: 'Ya existe una persona con esa cuenta de almacenamiento.',
  PersonHoldsOpenAssignment: 'Tiene una asignación abierta.',
  OwnChangeNeedsAnotherCoordinator:
    'No puedes hacer este cambio sobre tu propio registro. Debe hacerlo otro coordinador.',
  LastActiveCoordinator:
    'La organización quedaría sin un coordinador activo. Nombra antes a otro coordinador.',
  PersonChangedMeanwhile: 'Otra persona cambió este registro. Ahora ves cómo está.',
  AnonymisedStaysInactive:
    'Una persona anonimizada sigue inactiva. Si vuelve, se registra como una persona nueva, ' +
    'con la confiabilidad inicial de su rol.',
  PersonHoldsRecords: 'Algo apunta a esta persona, así que no se puede borrar.',
  ActOutsideRole: 'Tu rol no permite este acto.',
} as const;

/** The other texts of the screen, its pages and its dialogs. */
export const TEXTS = {
  screenTitle: 'Personas',
  lead: (active: number, organisation: string) =>
    `${String(active)} ${active === 1 ? 'persona activa' : 'personas activas'} en ${organisation}.`,
  folderHolders: (count: number) =>
    count === 1
      ? '1 persona tiene la carpeta de coordinación.'
      : `${String(count)} personas tienen la carpeta de coordinación.`,
  rolesButton: 'Qué puede hacer cada rol',
  ownButton: 'Tu registro',
  invite: 'Invitar persona',
  backToPeople: 'Volver a personas',
  onlyCoordinator: (name: string) =>
    `${name} es el único coordinador activo. Si pierde el acceso, nadie podrá invitar ni ` +
    'repartir lotes. Conviene nombrar a otra persona.',
  counts: {
    active: 'activas',
    inactive: 'inactivas',
    annotator: 'anotadores',
    expert: 'expertos',
    specialist: 'especialistas',
    'ML practitioner': 'practicantes de ML',
    coordinator: 'coordinadores',
  },
  countsOne: {
    active: 'activa',
    inactive: 'inactiva',
    annotator: 'anotador',
    expert: 'experto',
    specialist: 'especialista',
    'ML practitioner': 'practicante de ML',
    coordinator: 'coordinador',
  },
  tableTitle: 'Todas las personas',
  search: 'Buscar por nombre o correo',
  filterRole: 'Rol',
  filterStatus: 'Estado',
  columns: {
    person: 'Persona',
    roles: 'Roles',
    status: 'Estado',
    devices: 'Dispositivos',
    synchronised: 'Última sincronización',
  },
  noMatch: 'Ninguna persona coincide con lo que buscas.',
  range: (first: number, last: number, total: number) =>
    `${String(first)}–${String(last)} de ${String(total)}`,
  status: { Active: 'Activo', Inactive: 'Inactivo' },
  statusWord: { Active: 'activo', Inactive: 'inactivo' },
  awaitsRole: 'Espera un rol',
  computers: (count: number) => (count === 1 ? '1 computadora' : `${String(count)} computadoras`),
  openLoad: (count: number) =>
    count === 1 ? '1 asignación abierta' : `${String(count)} asignaciones abiertas`,
  reading: 'Leyendo las personas',
  retry: 'Reintentar',
  coreUnavailable: 'PACHA todavía no responde. Espera un momento y reintenta.',
  readFailed: 'PACHA no pudo leer los datos.',
  cloudFull: 'La nube está llena. Este acto necesita espacio en la nube.',
  actFailed: 'PACHA no pudo completar el acto. Reintenta en un momento.',

  inviteTitle: 'Invitar a una persona',
  inviteLead:
    'Entrará con su cuenta de almacenamiento. PACHA le comparte la carpeta compartida y te ' +
    'muestra un código de unión para enviárselo.',
  inviteLeadNetworkDrive:
    'La organización usa una unidad de red, así que no hay código de unión. Dale acceso con ' +
    'los permisos de la unidad. Cuando se registre, confirma su rol en «Personas».',
  // While the storage is unread, the dialog promises neither a code nor a shared folder.
  inviteLeadUnread: 'Escribe sus datos y elige sus roles.',
  fullName: 'Nombre completo',
  contact: 'Correo de su cuenta de almacenamiento',
  // A network drive has no accounts, so the field asks how to reach the person (D-933).
  contactAny: 'Correo o teléfono',
  roles: 'Roles',
  specialistApart: 'El rol de especialista se da después, desde su registro, con fecha de fin.',
  nameMissing: 'Escribe el nombre completo.',
  contactMissing: 'Escribe el correo de su cuenta.',
  contactAnyMissing: 'Escribe su correo o su teléfono.',
  contactHeld: 'Ya existe una persona con ese contacto.',
  rolesMissing: 'Elige al menos un rol.',
  cancel: 'Cancelar',
  inviteConfirm: 'Invitar',
  // V7 and E1 show the other record's roles and status, which tell two people apart.
  sameName: (name: string, facts: string) =>
    `Ya hay un miembro llamado ${name}: ${facts}. ¿Es otra persona con el mismo nombre?`,
  heldBy: (name: string, facts: string, contact: string) => `Es ${name}: ${facts}, con ${contact}.`,
  otherPerson: 'Es otra persona',
  openRecord: 'Abrir su registro',
  registeredTitle: (name: string) => `Registraste a ${name}`,
  registeredShared: (shared: string, apart: string) =>
    `PACHA compartió ${shared} con su cuenta.${apart === '' ? '' : ` No compartió ${apart}.`}`,
  unreadCode: 'PACHA registró a la persona, pero no pudo leer su código de unión.',
  unreadInvitation: 'PACHA registró a la persona, pero no pudo leer la invitación.',
  readAgain: 'Leer otra vez',
  joinCode: 'Código de unión',
  joinHint: 'Envíaselo. Lo pega al abrir PACHA por primera vez.',
  noJoinCode:
    'La organización usa una unidad de red, así que no hay código de unión. Dale acceso con ' +
    'los permisos de la unidad y confirma su rol cuando se registre.',
  copy: 'Copiar',
  copied: 'Código copiado',
  understood: 'Entendido',

  // «Invitar persona» records the entry, so the question calls an entry an invited person.
  entryTitle: '¿Ya tenía una invitación?',
  entrySubtitle: 'Un registro nuevo puede ser de una persona invitada',
  entryAsk: (name: string) =>
    `${name} se registró en la unidad de red. Pregúntale si es una de estas personas antes de ` +
    'confirmar su rol, porque un nombre igual no lo prueba.',
  entryLegend: 'Según lo que te respondió, es:',
  entrySameName: 'Mismo nombre completo',
  entryOtherHint: 'Confirmarás solo este registro, y las invitaciones seguirán igual.',
  entryEffect:
    'Los roles y la especialidad de la invitación ya están abajo, y puedes cambiarlos. Al ' +
    'guardar, este registro recibirá el contacto de la invitación, y la invitación se borrará.',
  entryUnanswered: 'Responde primero si esta persona ya tenía una invitación.',
  entryJoined: (name: string) => `${name} ahora tiene un solo registro`,
  entryHoldsRecords: (name: string) =>
    `La persona invitada como ${name} ya usó PACHA o ya firmó algo, así que su invitación no ` +
    'se puede unir a este registro. Elige otra respuesta.',
  entryHoldsAssignment: (name: string) =>
    `La persona invitada como ${name} tiene una asignación abierta. Cancélala o pásala a otra ` +
    'persona, y guarda otra vez.',
  // The name went with the anonymising, so the words leave it out (D-770).
  entryAnonymised:
    'Alguien anonimizó a la persona invitada que elegiste, así que su invitación ya no se puede ' +
    'unir a este registro.',

  specialty: 'Especialidad',
  ownSpecialty: 'Tu especialidad',
  specialtySubtitle: 'Las clases, órdenes y familias que conoce',
  ownSpecialtySubtitle: 'Las clases, órdenes y familias que conoces',
  ranks: { class: 'Clase', order: 'Orden', family: 'Familia' },
  readingGroups: 'Leyendo la lista de especies',
  noGroups:
    'La lista de especies todavía no tiene clases, órdenes ni familias. Registra su ' +
    'especialidad después, desde su página.',
  noSpecialty: 'Todavía no está registrada.',
  specialtyHeld: (names: string) => `Registrada: ${names}.`,
  unnamedGroups: (count: number) =>
    count === 1
      ? '1 grupo que la lista de especies no nombra'
      : `${String(count)} grupos que la lista de especies no nombra`,

  deactivate: 'Desactivar',
  reactivate: 'Reactivar',
  save: 'Guardar cambios',
  saved: 'Cambios guardados',
  noChanges: 'No hay cambios que guardar.',
  dataTitle: 'Datos',
  dataSubtitle: 'Su nombre completo y el que eligió',
  displayName: 'Nombre para mostrar',
  noDisplayName: 'Todavía no se registra',
  anonymisedName: 'Persona anonimizada',
  unreadName: 'Persona sin nombre',
  fullNameElsewhere: 'No está en esta computadora',
  sharedFolders: 'Carpetas compartidas',
  noFolders: 'Ninguna',
  // The core names no author of an anonymised person, nor of a grant that it has not read back
  // yet, so the words leave the author out in place of naming a false one (D-580).
  granted: (by: string, day: string) =>
    by === '' ? `Dado el ${day}.` : `Dado por ${by} el ${day}.`,
  rolesTitle: 'Roles',
  rolesSubtitle: 'Lo que puede hacer en PACHA',
  endsOn: 'Fecha de fin',
  escalationDays: 'Días para cada escalamiento',
  batchDays: 'Días para cada lote de revisión',
  specialistMissing: 'Escribe la fecha de fin y los dos plazos en días.',
  specialistUntil: (day: string) => `Especialista hasta el ${day}.`,
  timeLimits: (escalation: number, batch: number) =>
    `Plazos en días: ${String(escalation)} por escalamiento y ${String(batch)} por lote de ` +
    'revisión.',
  activityTitle: 'Actividad',
  activitySubtitle: 'Lo que firmó en PACHA',
  noActivity: 'No ha importado, empezado ni aceptado nada.',
  activity: (imported: number, started: number, accepted: number) =>
    `Importados: ${String(imported)}. Empezados: ${String(started)}. Aceptados: ${String(accepted)}.`,
  // A display name can end in an initial, so no name sits just before a full stop.
  lastAct: (act: string, when: string, by: string) =>
    `Último cambio de acceso${by === '' ? '' : `, por ${by}`}, ${when}: ${act}.`,
  anonymise: 'Anonimizar',
  delete: 'Borrar',
  dangerNote:
    'Anonimizar solo se puede con la persona inactiva. Borrar solo se puede si nada apunta a ella.',
  devicesTitle: 'Dispositivos conectados',
  devicesSubtitle: 'Cada uno firma con su propia llave',
  noDevices: 'Todavía no conecta ninguna computadora.',
  lastSync: (when: string) => `última sincronización: ${when}`,
  computerInUse: 'Esta computadora',
  computerSynced: (day: string, time: string) => `Computadora sincronizada el ${day} a las ${time}`,
  revoked: (when: string, by: string) => `revocada ${when}${by === '' ? '' : ` por ${by}`}`,
  // The revocation counts from its arrival at the cloud (D-603), which has not happened yet.
  revokedWaiting: (by: string) =>
    `revocada${by === '' ? '' : ` por ${by}`}; cuenta cuando llegue a la nube`,
  revoke: 'Revocar',
  revokeNamed: (name: string) => `Revocar ${name}`,
  anotherCoordinator: (names: string) =>
    `No puedes hacer este cambio sobre tu propio registro: ${names} debe hacerlo.`,
  revokeNote:
    'Revoca una computadora perdida o robada. Lo que firmó antes sigue valiendo y PACHA ' +
    'rechaza lo que llegue después.',
  assignmentsTitle: 'Asignaciones',
  assignmentsSubtitle: 'Los lotes que le dieron',
  noAssignments: 'No tiene asignaciones.',
  unknownBatch: 'Lote sin código',

  openAssignmentTitle: (name: string) => `${name} tiene una asignación abierta`,
  openAssignmentText:
    'Antes, en cada una, reemplaza a la persona por otra o cancela la asignación.',
  seeAssignments: 'Ver sus asignaciones',
  revokeTitle: (computer: string) => `Revocar «${computer}»`,
  revokeText: 'Lo que firmó antes sigue valiendo. PACHA rechaza lo que llegue después.',
  revokeNotice: (name: string) =>
    `PACHA avisa a ${name}, en sus otras computadoras, que desconecte esta en «Tu registro».`,
  revokeRecover: 'Si la recuperas, se registra otra vez con una llave nueva.',
  alreadyRevoked: 'Otra persona ya revocó esta computadora.',
  deviceRevoked: 'Computadora revocada',
  retireFirst: 'Desactívala para retirarla.',
  retiredAlready: 'Ya está retirada, porque está inactiva.',
  deactivateTitle: (name: string) => `Desactivar a ${name}`,
  deactivateText:
    'PACHA deja de compartirle todas las carpetas, termina su acceso y borra la copia de la ' +
    'organización en su computadora.',
  readingUnsent: 'PACHA está leyendo qué medios solo tiene su computadora',
  unsentUnknown: 'Si sigues, no sabrás qué medios se pierden.',
  unsentTitle: 'Su computadora tiene medios que la nube no tiene:',
  unsentLine: (card: string, count: number) =>
    `${card}: ${String(count)} ${count === 1 ? 'archivo' : 'archivos'}`,
  unsentNote: 'Espera a que PACHA los envíe, o sigue sabiendo que quedan solo en la tarjeta.',
  backupsTitle: 'Guarda estas copias de respaldo:',
  backupLine: (place: string, holds: string, day: string) => `${place}: ${holds}, del ${day}`,
  keptTitle: 'Copias de respaldo que todavía guarda',
  keptSubtitle: 'Otro coordinador debe recuperarlas',
  recordKeepers: 'Anotar quién las guarda',
  keeperTitle: 'Otro coordinador debe recuperar cada copia',
  keeperText: 'Elige quién la guarda después de recuperarla.',
  keeper: (place: string) => `Quién guarda ${place}`,
  chooseKeeper: 'Elige una persona',
  recordKeeper: 'Anotar quién la guarda',
  keeperRecorded: 'Anotado',
  excludeTitle: (role: string) => `¿Excluir sus respuestas como ${role.toLowerCase()}?`,
  excludeText: (fields: number, sequences: number): string => {
    const kept = 'Sus respuestas siguen contando con el rol que tenía.';
    if (fields === 0) {
      return `${kept} Si las excluyes, ningún campo deja de ser Final.`;
    }
    const inSequences = `${String(sequences)} ${sequences === 1 ? 'secuencia' : 'secuencias'}`;
    const leave =
      fields === 1
        ? `1 campo en ${inSequences} deja de ser Final y pide más respuestas.`
        : `${String(fields)} campos en ${inSequences} dejan de ser Final y piden más respuestas.`;
    return `${kept} Si las excluyes, ${leave}`;
  },
  noAnswers: 'No dio ninguna respuesta que cuente en ese rol, así que no hay nada que excluir.',
  keepAnswers: 'Conservar sus respuestas',
  excludeAnswers: 'Excluir sus respuestas',
  anonymiseTitle: (name: string) => `Anonimizar a ${name}`,
  anonymiseNote: (name: string) => `El nombre ${name} no volverá a aparecer en ningún registro.`,
  anonymised: 'Persona anonimizada',
  deleteTitle: (name: string) => `Borrar a ${name}`,
  deleteText: (contact: string) =>
    `PACHA deja de compartir las carpetas con ${contact} y borra la copia de la organización ` +
    'en su computadora.',
  deleteNote:
    'PACHA borra sus archivos de persona y deja una nota firmada para que ninguna computadora ' +
    'los vuelva a subir.',
  deleted: (name: string, folders: string) =>
    `${name} fue borrado. PACHA dejó de compartirle ${folders}.`,
  notCleaned: 'Estas copias de respaldo todavía guardan sus archivos:',

  matrixTitle: 'Qué puede hacer cada rol',
  matrixLead:
    'Sale de los casos de uso: cada acción la hace el rol que el caso nombra. Una persona ' +
    'puede tener varios roles.',
  action: 'Acción',
  allowed: 'Sí',
  partly: 'En parte',
  notAllowed: 'No',
  folderGroup: 'Carpetas',
  folderRows: {
    SharedFolder: 'Carpeta compartida',
    ThirdFolder: 'Carpeta de campos restringidos',
    CoordinatorsFolder: 'Carpeta de coordinación, con las coordenadas exactas',
  },

  ownTitle: 'Tu registro',
  ownLead: 'Tus computadoras y el idioma de PACHA.',
  language: 'Idioma',
  languages: { Spanish: 'Español', English: 'Inglés' },
  languageSaved: 'PACHA guardó tu idioma. Las pantallas todavía están solo en español.',
  disconnect: 'Desconectar',
  disconnectNamed: (name: string) => `Desconectar ${name}`,
  disconnectTitle: (name: string) => `Desconectar «${name}»`,
  disconnectText:
    'PACHA revoca su llave en cada organización a la que perteneces. Lo que firmó antes ' +
    'sigue valiendo.',
  disconnected: 'Computadora desconectada',
  inUse:
    'Es la que usas ahora. Desconéctala desde otra computadora o pide a un coordinador que la ' +
    'revoque.',
} as const;
