/**
 * The Spanish texts of the founding screens (UC-46), kept in one file so that no text of a
 * person's screen hides in the code (C1 of D-1063, CODING_RULES section 3).
 *
 * The core names each guide step, place warning and checklist step by a key, and never writes a
 * screen text, so the tables below word each key (D-775). The texts follow the Figma frames of
 * «Fundar la organización»; where a frame names the organisation of the documents, the text
 * names none (D-1082).
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** The founder's storage, as the window names it. */
export const STORAGE_LABELS: Readonly<Record<Schemas['StorageKind'], string>> = {
  GoogleDrive: 'Google Drive',
  OneDrive: 'OneDrive',
  NetworkDrive: 'Una unidad de red',
};

/** The storage's own company, which names the sign-in button and the account. */
export const STORAGE_COMPANY: Readonly<Record<Schemas['StorageKind'], string>> = {
  GoogleDrive: 'Google',
  OneDrive: 'Microsoft',
  NetworkDrive: 'la unidad',
};

/**
 * What the recovery code is for (UC-46 main.4, D-1004). The ready card says it, and so does the
 * page that the founder prints, since she reads that page when every trusted computer is lost.
 */
const RECOVERY_USE =
  'Si se pierden todas las computadoras de coordinadoras de confianza, con ese código tu clave de repuesto firma una clave nueva tuya.';

/** The texts of the founding screens. */
export const FOUNDING_TEXTS = {
  tagline: 'Fototrampeo con ayuda de la inteligencia artificial.',
  stagesLabel: 'Pasos para fundar la organización',
  stages: ['Entra con tu cuenta', 'Elige dónde va la carpeta', 'Datos de la organización', 'Listo'],
  stageDone: 'hecho',
  stageCurrent: 'paso actual',
  back: 'Volver',
  next: 'Seguir',

  start: {
    title: 'Empieza con PACHA',
    intro:
      'PACHA guarda todo en la carpeta de tu organización. Elige tu almacenamiento y tu tipo de cuenta; luego creas el cliente de la organización con la guía de PACHA.',
    // A network drive has no accounts, so PACHA asks for no client (UC-46 E2, D-812).
    introNetworkDrive:
      'PACHA guarda todo en la carpeta de tu organización. Una unidad de red no necesita cliente.',
    storageLabel: 'Tu almacenamiento',
    accountLabel: 'Tu cuenta',
    personal: 'Personal',
    organisationGoogle: 'De tu organización, como Google Workspace',
    organisationMicrosoft: 'De tu organización, como Microsoft 365',
    // The replacing card shows the kind of account before she picks a storage.
    organisationAny: 'De tu organización',
    guideHintGoogle:
      'La guía abre cada página de Google Cloud Console en tu navegador, te dice qué pulsar y escribir, y comprueba cada resultado. Al final publicas el cliente, pegas en PACHA lo que da la consola y entras con tu cuenta de Google.',
    guideHintMicrosoft:
      'La guía abre cada página del portal de Azure en tu navegador, te dice qué pulsar y escribir, y comprueba cada resultado. Al final pegas en PACHA lo que da el portal y entras con tu cuenta de Microsoft.',
    createClient: 'Crear el cliente con la guía',
    // Frame 936:152695 names the primary «Continuar» while it asks which client the guide creates.
    continue: 'Continuar',
    audienceQuestion: '¿Qué cliente crea la guía?',
    audienceNames: { Internal: 'Interno', External: 'Externo' },
    audienceMissing: 'Elige qué cliente crea la guía.',
    // The parts of each client's description, which the core gives as fields (UC-46 V4.1).
    audienceDetail: {
      theWarning: 'la advertencia',
      theLimit: (people: string): string => `el límite de ${people} personas`,
      anyAccount: (shown: readonly string[]): string =>
        shown.length === 0
          ? 'Admite cualquier cuenta de Google.'
          : `Admite cualquier cuenta de Google, con ${joinSpanish(shown)}.`,
      noWarning: 'no muestra la advertencia de Google',
      noLimit: (people: string): string => `no tiene el límite de ${people} personas`,
      workspaceOnly: (absent: readonly string[]): string =>
        absent.length === 0
          ? 'Solo admite las cuentas de tu Workspace.'
          : `${capitalised(joinSpanish(absent))}, pero solo admite las cuentas de tu Workspace.`,
    },
    loginInUse:
      'Cada persona necesita su propio usuario de la computadora, y cada usuario tiene una sola cuenta de almacenamiento. No se guardó nada. Con esa cuenta llegas a todas las organizaciones que fundas o a las que te unes.',
    understood: 'Entendido',
    networkDrive: [
      'La unidad no tiene cuentas y no necesita cliente: PACHA se salta la guía.',
      'Los miembros no necesitan código para unirse: abren la carpeta de la unidad.',
      'PACHA guarda un usuario y una contraseña propios, de forma protegida.',
      'Solo los permisos de la unidad, que pones allí, mantienen cerrada la carpeta de la coordinación, y la comprobación de acceso lee esos permisos.',
    ],
  },

  guide: {
    title: 'Crea el cliente de la organización',
    intro:
      'Sigue los pasos en orden. Cada enlace abre la página de la consola en tu navegador; al final pegas aquí lo que da la consola.',
    stepsLabel: 'Pasos de la guía',
    openPage: 'Abrir la página',
    openPageOfStep: (step: number): string => `Abrir la página del paso ${String(step)}`,
    unknownStep: 'Sigue lo que pide la página de la consola.',
    confirmPublished: 'Confirmo que publiqué el cliente en la consola.',
    confirmPublishedHint:
      'El archivo del cliente no dice si está publicado, así que lo confirmas tú.',
    confirmPublishedMissing: 'Falta. Publica el cliente en la consola y confírmalo aquí.',
    clientId: 'ID del cliente',
    clientIdPlaceholder: 'Por ejemplo, 1234-abcd.apps.googleusercontent.com',
    secret: 'Secreto del cliente',
    // Google shows a secret only when it creates it, so the hint says how to get another one.
    secretHint: 'Si ya no tienes el secreto, abre el cliente en la consola y agrega uno nuevo.',
    secretMissing: 'Falta. Pega el secreto que da la consola.',
    secretExpiry: 'Vence el secreto',
    check: 'Comprobar el cliente',
    clientIdMissing: 'Falta. Pega el ID que da la consola.',
  },

  clientProblems: {
    checked: 'PACHA comprobó el cliente que pegaste.',
    openPage: 'Abrir esa página de la consola',
    nothingSaved: 'No se guarda nada hasta que pase la comprobación.',
    backToGuide: 'Volver a la guía',
  },

  access: {
    // The storage's short name, as frame 936:152789 says «tu Drive».
    title: (storage: string): string => `PACHA necesita acceso a tu ${storage}`,
    declined: (company: string): string => `Rechazaste en ${company} el acceso que PACHA pide.`,
    blocked: 'El administrador de tu organización bloquea este acceso.',
    // get_access_reach did not answer, so PACHA cannot tell a decline from a block (E9.1).
    notGiven: (company: string): string => `${company} no dio a PACHA el acceso que pide.`,
    needed: 'PACHA necesita este acceso para crear las carpetas de la organización.',
    reach: (company: string, wording: string): string =>
      `Alcanza, como lo describe ${company}: «${wording}».`,
    nothingSaved: 'No se guardó nada.',
    signInAgain: 'Entrar otra vez',
    keepsClient: 'PACHA conserva el cliente que pegaste y no abre la consola otra vez.',
  },

  facts: {
    titleGooglePersonal: 'Antes de fundar: tu cuenta personal de Google',
    titleGoogleOrganisation: 'Antes de fundar: tu cuenta de Google Workspace',
    titleMicrosoft: 'Antes de fundar: tu cuenta de Microsoft',
    // Frame 935:152744 names the kind of account in the intro, as the title does.
    intro: (account: string): string =>
      `El cliente de la organización está listo. Esto es lo que significa fundar con ${account}:`,
    accountGooglePersonal: 'una cuenta personal de Google',
    accountGoogleOrganisation: 'una cuenta de Google Workspace',
    accountMicrosoft: 'una cuenta de Microsoft',
    quota: (gigabytes: number): string =>
      `Tu cuenta tiene ${String(gigabytes)} GB, compartidos con Gmail y Fotos.`,
    whoseStorage:
      'En tu propio Drive, cada archivo usa el almacenamiento de quien lo agrega; en una unidad compartida, el de la organización dueña de la unidad.',
    peopleLimit: (people: number): string =>
      `Google muestra su advertencia una vez a cada persona nueva y admite como máximo ${String(people)} personas en la vida del cliente.`,
    itemLimit: (items: string, files: string, alertShare: string, alertItems: string): string =>
      `Una unidad compartida guarda como máximo ${items} elementos, papelera incluida; una carpeta de tu propio Drive no tiene ese límite. Una temporada trae unos ${files} archivos, y cada computadora agrega archivos de registro todo el año, así que una unidad compartida se llena al comienzo de la segunda temporada. PACHA avisa a cada coordinadora al llegar al ${alertShare}: ${alertItems} elementos.`,
    azureAccount:
      'Necesitas una cuenta de Azure, y el secreto del cliente vence: PACHA te avisa 60 días antes para que lo renueves.',
    microsoftNote:
      'Con Microsoft, PACHA nombra la cuenta de Azure que necesitas y el secreto del cliente que hay que renovar.',
    signIn: (company: string): string => `Entrar con ${company}`,
  },

  network: {
    title: 'Tu unidad de red',
    user: 'Usuario',
    password: 'Contraseña',
    passwordHint: 'PACHA la guarda de forma protegida.',
    missing: 'Falta.',
  },

  place: {
    title: 'Elige dónde va la carpeta de la organización',
    intro:
      'PACHA crea ahí una carpeta con el nombre de tu organización, «PACHA · …», con la carpeta compartida y la de la coordinación adentro.',
    placesLabel: 'Lugares para la carpeta',
    signedIn: (account: string, storage: string): string => `Entraste como ${account} · ${storage}`,
    ownDrive: 'Mi unidad',
    sharedDrives: 'Unidades compartidas',
    sharedDriveKind: 'unidad compartida',
    networkFolderKind: 'carpeta de la unidad',
    usePlace: 'Usar este lugar',
    nonePicked: 'Elige un lugar para la carpeta.',
    noPlaces: 'Tu almacenamiento no ofrece ningún lugar para la carpeta.',
  },

  details: {
    title: 'Funda tu organización',
    folder: 'Carpeta',
    organisationName: 'Nombre de la organización',
    fullName: 'Nombre completo',
    fullNameHint: 'Con un nombre y un apellido basta.',
    displayName: 'Tu nombre visible',
    displayNameHint: 'Así te verán en conversaciones y asignaciones',
    contact: 'Cómo contactarte',
    found: 'Fundar la organización',
    missing: 'Falta.',
    fullNameMissing: 'Falta. Con un nombre y un apellido basta.',
    withdrawn: 'No se fundó la organización: no se guardó nada.',
    // The names that the summary of what is missing uses, with their articles (UC-46 E10).
    missingNames: {
      organisationName: 'el nombre de la organización',
      fullName: 'tu nombre completo',
      displayName: 'tu nombre visible',
    },
  },

  folderTaken: {
    existsTitle: 'La carpeta ya tiene organización',
    exists: (organisation: string, founder: string): string =>
      `«${organisation}» ya está en este lugar, fundada por ${founder}. PACHA lo comprobó con la firma de su registro de fundación.`,
    existsNext:
      'Si es tu organización, regístrate en ella con el código que te envíe una coordinadora. Si no, fúndala con otro nombre.',
    otherName: 'Usar otro nombre',
  },

  folderInvalid: {
    noRecord: 'sin registro de fundación',
    invalid:
      'La carpeta no tiene un registro de fundación válido, así que PACHA no puede saber a qué organización pertenece. No se escribió nada en ella.',
    next: 'Pasa lo mismo si la firma del registro de fundación falla. Elige otro lugar o usa otro nombre.',
    otherPlace: 'Elegir otro lugar',
  },

  // No frame draws a founding whose summary the core could not read, so the card keeps the
  // ready card's place and never says that nothing was recorded, since the organisation exists.
  summaryUnread: {
    title: 'Tu organización está fundada',
    founded:
      'PACHA fundó la organización, pero no pudo leer lo que creó: la carpeta, los códigos y lo que falta por preparar.',
    keepsCode: 'PACHA conserva tu código de recuperación hasta que leas el resumen.',
    failed: 'PACHA no pudo leer el resumen. Vuelve a intentarlo en unos segundos.',
    readAgain: 'Leer el resumen otra vez',
  },

  ready: {
    title: 'Tu organización está lista',
    folderNote:
      'Adentro están la carpeta compartida, para cada miembro, y la carpeta de la coordinación, solo para coordinadoras.',
    sharingNotAllowed: (storage: Schemas['StorageKind'], place: string): string =>
      `${
        storage === 'GoogleDrive'
          ? 'Google no permite apagar «editores pueden compartir» en las carpetas de una unidad compartida'
          : `PACHA no puede apagar «editores pueden compartir» en ${STORAGE_IN_SENTENCE[storage]}`
      }: se aplican los ajustes de «${place}», y la comprobación de acceso avisa de cualquier acceso extra.`,
    sharingOn:
      '«Editores pueden compartir» está activado en las carpetas de la organización: quien puede editarlas puede compartirlas con cualquier persona. Desactívalo en los ajustes de compartir de cada carpeta.',
    joinCode: 'Código para unirse',
    joinCodeNote:
      'Envíalo a cada miembro: lo pega al registrarse. Lleva el cliente de la organización y la huella del registro de fundación.',
    copyCode: 'Copiar el código',
    codeCopied: 'Código copiado.',
    codeNotCopied: 'No se pudo copiar el código; selecciónalo y cópialo a mano.',
    keys: `La clave de esta computadora quedó en el almacén seguro del sistema: es la primera clave de confianza de la organización. PACHA también hizo tu clave de repuesto, de confianza desde el inicio. Imprime su código de recuperación y guárdalo en papel. ${RECOVERY_USE}`,
    recoveryUse: RECOVERY_USE,
    printCode: 'Imprimir el código',
    recoveryCode: 'Código de recuperación',
    recoveryCodeNote: 'PACHA lo muestra solo esta vez.',
    diskNotLocked:
      'El disco de esta computadora no está cifrado. Actívalo en el sistema: BitLocker en Windows, FileVault en macOS o el cifrado del disco en Linux.',
    checklistTitle: 'Lo que falta para preparar la organización',
    checklistNote:
      'Cada paso se marca a medida que avanzas. El compromiso lo aceptas tú misma al guardarlo.',
    marked: 'hecho',
    pending: 'pendiente',
    goHome: 'Ir al inicio',
  },

  failure: {
    unreachable: (storage: string): string => `No se puede llegar a ${storage}. No se guardó nada.`,
    connectionLabel: 'Estado de la conexión',
    networkAnswers: 'La red responde.',
    networkSilent: 'La red no responde.',
    storageAnswers: (storage: string): string => `${storage} responde.`,
    storageSilent: (storage: string): string => `${storage} no responde.`,
    tryAgain: 'Vuelve a intentarlo más tarde.',
    // The local API answers a refused write and a lost connection alike, so the text names both
    // cases of UC-46 E4.1.
    interrupted: (storage: string): string =>
      `PACHA no pudo terminar la fundación: ${storage} rechazó una escritura o se perdió la conexión. PACHA no guardó nada y quita las carpetas que creó, ahora o apenas ${storage} responda.`,
    noCore: 'PACHA todavía no responde en esta computadora. Vuelve a intentarlo en unos segundos.',
    refused: 'PACHA no pudo hacerlo. No se guardó nada.',
    missingSummary: (fields: readonly string[]): string =>
      fields.length === 1 ? `Falta ${fields[0] ?? ''}.` : `Faltan ${joinSpanish(fields)}.`,
  },
} as const;

/**
 * The texts of the dialog in which the founder writes the confidentiality commitment (UC-46
 * main.4, D-959, D-992). No Figma frame draws the dialog, so its words follow the checklist's
 * and the use case's (D-1117).
 */
export const COMMITMENT_TEXTS = {
  title: 'Escribir el compromiso de confidencialidad',
  description: 'Cada persona lo lee y lo acepta al registrarse. Tú misma lo aceptas al guardarlo.',
  // The core keeps the latest text as the one that new members read (Q2 of the command), so a
  // second saving replaces it for the people who register afterwards.
  rewriteDescription:
    'Ya guardaste un compromiso. Si guardas otro texto, lo leerán las personas que se registren después.',
  field: 'Texto del compromiso',
  save: 'Guardar el compromiso',
  cancel: 'Cancelar',
  close: 'Cerrar',
  failure: {
    noPerson:
      'PACHA aún no sabe quién usa esta computadora. Espera unos segundos y vuelve a guardar.',
    noCore:
      'PACHA todavía no responde en esta computadora. No se guardó nada. Vuelve a intentarlo en unos segundos.',
    role: 'Solo una coordinadora puede escribir el compromiso. No se guardó nada.',
    unknownPerson: 'PACHA no encuentra tu persona en la organización. No se guardó nada.',
    blank: 'El texto no puede quedar en blanco. No se guardó nada.',
    storeSilent:
      'No se puede llegar al almacenamiento de la organización. No se guardó nada. Vuelve a intentarlo más tarde.',
    storeRefuses:
      'El almacenamiento de la organización no recibe lo que escribe esta computadora: está lleno o rechaza las escrituras. No se guardó nada.',
    timeUnknown:
      'PACHA no pudo comprobar la hora de confianza, así que no puede fechar el compromiso. No se guardó nada. Vuelve a intentarlo más tarde.',
    keyUnavailable:
      'El almacén seguro del sistema no dio la clave de esta computadora. No se guardó nada.',
    fault:
      'PACHA falló y no pudo confirmar que guardó el compromiso. Vuelve a intentarlo en unos segundos.',
  },
} as const;

/** The texts of the card that replaces the organisation's client (UC-46 V3). */
export const REPLACE_TEXTS = {
  title: 'Reemplazar el cliente de la organización',
  // The notice opens with the day the secret expires only when PACHA reminds her (UC-51 main.2),
  // and its second sentence names the console once she picks her storage.
  notice: {
    expires: (day: string): string => `El secreto del cliente vence el ${day}.`,
    create: (console: string): string => `Crea uno nuevo con la guía y pega lo que da ${console}.`,
    consoleUnknown: 'la consola',
    consoleGoogle: 'Google Cloud Console',
    consoleMicrosoft: 'el portal de Azure',
  },
  storageMissing: 'Elige tu almacenamiento.',
  accountMissing: 'Elige tu tipo de cuenta.',
  // The frame draws the field «Secreto nuevo del cliente»; the day it expires has its own field.
  secret: 'Secreto nuevo del cliente',
  secretExpiry: 'Vence el secreto nuevo',
  expiry: {
    day: (day: string): string => `El secreto nuevo vence el ${day}.`,
    inMonths: (day: string, months: number): string =>
      months === 0
        ? `El secreto nuevo vence el ${day}, en menos de un mes.`
        : `El secreto nuevo vence el ${day}, en ${String(months)} ${months === 1 ? 'mes' : 'meses'}.`,
  },
  replace: 'Reemplazar',
  signed: {
    lead: 'PACHA firmó el registro del nuevo cliente. El registro de fundación no cambia.',
    codeIs: 'Este es el nuevo código para unirse:',
    codeNotRead: 'PACHA no pudo leer el código nuevo para unirse.',
    readAgain: 'Leer el código otra vez',
    alreadySigned: 'El registro ya está firmado: leer el código otra vez no firma nada más.',
    // What a client that keeps its identifier asks of each person. No record carries a new
    // secret, so on Google Drive each computer goes on with the old one while the console keeps
    // it active (D-1114).
    keptClient: 'Si el cliente conserva su identificador, nadie vuelve a entrar.',
    keptGoogleClient:
      'Si el cliente conserva su identificador, nadie vuelve a entrar mientras el secreto anterior siga activo en la consola. Cuando lo desactives, cada persona entra otra vez con el código nuevo.',
    afterwards: (kept: string): string =>
      `Las computadoras toman el cambio en su próxima sincronización. ${kept} Si tiene otro identificador, cada persona entra de nuevo en su próximo inicio. Si la computadora de alguien ya fue rechazada, pega el código nuevo.`,
  },
  noPersonTitle: 'Falta saber quién eres',
  noPerson:
    'PACHA aún no sabe quién usa esta computadora, así que no puede reemplazar el cliente. Entra con tu cuenta y vuelve aquí.',
} as const;

/** The words of each step of the client guide, by the core's key of its instruction. */
export const GUIDE_INSTRUCTIONS: Readonly<Record<string, string>> = {
  GoogleCreateProject: 'Crea un proyecto para PACHA.',
  GoogleSwitchOnDriveInterface: 'Activa la interfaz de Drive para programas.',
  GoogleSetUpExternalConsentScreen: 'Configura la pantalla de consentimiento como Externa.',
  GoogleSetUpInternalConsentScreen: 'Configura la pantalla de consentimiento como Interna.',
  GoogleCreateDesktopClient:
    'Crea un cliente «App de escritorio» y copia su ID y su secreto. Google muestra el secreto una sola vez, al crearlo.',
  GooglePublishClient:
    'Publica el cliente: en modo de prueba, Google corta el acceso de cada persona a los siete días.',
  MicrosoftSignInToAzure: 'Entra al portal de Azure con tu cuenta de Microsoft.',
  MicrosoftRegisterApplication: 'Registra una aplicación para PACHA y copia su ID.',
  MicrosoftAddDesktopRedirect: 'Agrega la plataforma de escritorio con su dirección de retorno.',
  MicrosoftAllowFilePermissions: 'Da a la aplicación el permiso de archivos.',
  MicrosoftCreateClientCredential:
    'Crea un secreto del cliente y copia su valor y su fecha de vencimiento.',
};

/** The key of the one guide step whose result the console's answer cannot show (D-772). */
export const PUBLISH_STEP = 'GooglePublishClient';

/** The words of each problem that the check of the client or its sign-in finds. */
export const CLIENT_PROBLEMS: Readonly<Record<Schemas['ClientProblem'], string>> = {
  ClientNotPublished: 'El cliente no está publicado.',
  ProgramInterfaceNotSwitchedOn:
    'La interfaz de Drive para programas no está activada en tu proyecto. Drive rechaza las llamadas del cliente.',
  ClientNotRecognised:
    'El almacenamiento no reconoce el ID o el secreto del cliente. Cópialos otra vez de la consola; si ya no tienes el secreto, agrega uno nuevo.',
};

/** The storage's own short name, as a person says «tu Drive». */
export const STORAGE_SHORT: Readonly<Record<Schemas['StorageKind'], string>> = {
  GoogleDrive: 'Drive',
  OneDrive: 'OneDrive',
  NetworkDrive: 'unidad de red',
};

/** The storage as the middle of a sentence names it. */
export const STORAGE_IN_SENTENCE: Readonly<Record<Schemas['StorageKind'], string>> = {
  GoogleDrive: 'Google Drive',
  OneDrive: 'OneDrive',
  NetworkDrive: 'la unidad de red',
};

/** The words of each warning of a kind of place, by the core's key (D-779, D-955, D-1023). */
export const PLACE_WARNINGS: Readonly<Record<string, (place: string) => string>> = {
  OwnDriveFounderOwnsEveryFile: () =>
    'Si eliges «Mi unidad», serás la dueña de las carpetas de la organización y de cada archivo que agregues.',
  OwnDriveOwnerCannotBeRemoved: () =>
    'Nadie puede quitarte como dueña: quitar tu rol no cierra la carpeta de la coordinación para ti.',
  OwnDriveClosingAccountDeletesFiles: () =>
    'Si cierras tu cuenta de Google, se borran esas carpetas y archivos.',
  OwnDriveSharedDriveRecommended: () =>
    'PACHA recomienda una unidad compartida de la organización.',
  SharedDriveMembersOpenEveryFolder: () =>
    'Los miembros de una unidad abren todas sus carpetas, también la de la coordinación.',
  SharedDriveMembersOnlyCoordinators: (place) =>
    `Los miembros de «${place}» deben ser solo coordinadoras.`,
  SharedDriveOthersAreContributors: () =>
    'A los demás se les da la carpeta compartida, con el rol de colaborador, que agrega y cambia archivos pero no los borra.',
  SharedDriveExpertsGetRestrictedFolder: () =>
    'A expertas y especialistas, también la tercera carpeta, con los campos restringidos.',
  NetworkDrivePermissionsKeepCoordinatorsClosed: () =>
    'Solo los permisos de la unidad, que pones allí, mantienen cerrada la carpeta de la coordinación.',
  NetworkDriveAccessCheckReadsPermissions: () => 'La comprobación de acceso lee esos permisos.',
};

/** The words of each step left after founding, by the core's key (D-813). */
export const CHECKLIST_STEPS: Readonly<Record<string, string>> = {
  WriteConfidentialityCommitment: 'Escribir el compromiso de confidencialidad',
  InvitePeople: 'Invitar personas',
  GiveSpeciesTable: 'Dar la tabla de especies',
  ImportCameraRegister: 'Importar el registro de cámaras',
  ConnectEpicollect: 'Conectar Epicollect',
  ImportCardArchive: 'Importar el archivo de tarjetas',
  ReviewConsensusRule: 'Revisar la regla de consenso',
};

function joinSpanish(items: readonly string[]): string {
  return items.length <= 1
    ? (items[0] ?? '')
    : `${items.slice(0, -1).join(', ')} y ${items.at(-1) ?? ''}`;
}

function capitalised(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
