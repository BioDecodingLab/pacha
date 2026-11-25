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
    storageLabel: 'Tu almacenamiento',
    accountLabel: 'Tu cuenta',
    personal: 'Personal',
    organisationGoogle: 'De tu organización, como Google Workspace',
    organisationMicrosoft: 'De tu organización, como Microsoft 365',
    guideHintGoogle:
      'La guía abre cada página de Google Cloud Console en tu navegador, te dice qué pulsar y escribir, y comprueba cada resultado. Al final publicas el cliente, pegas en PACHA lo que da la consola y entras con tu cuenta de Google.',
    guideHintMicrosoft:
      'La guía abre cada página del portal de Azure en tu navegador, te dice qué pulsar y escribir, y comprueba cada resultado. Al final pegas en PACHA lo que da el portal y entras con tu cuenta de Microsoft.',
    createClient: 'Crear el cliente con la guía',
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
    secretExpiry: 'Vence el secreto',
    check: 'Comprobar el cliente',
    clientIdMissing: 'Falta. Pega el ID que da la consola.',
    problemsIntro: 'La comprobación encontró lo siguiente:',
    openFix: 'Abrir la página para corregirlo',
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
    invalidTitle: 'La carpeta no tiene un registro de fundación válido',
    invalid:
      'Una carpeta con ese nombre no tiene registro de fundación, o su firma falla, así que PACHA no sabe de qué organización es. PACHA no escribió nada en ella.',
    invalidNext: 'Funda la organización con otro nombre o en otro lugar.',
    otherName: 'Usar otro nombre',
  },

  ready: {
    title: 'Tu organización está lista',
    folderNote:
      'Adentro están la carpeta compartida, para cada miembro, y la carpeta de la coordinación, solo para coordinadoras.',
    sharingNotAllowed: (place: string): string =>
      `Google no permite apagar «editores pueden compartir» en las carpetas de una unidad compartida: se aplican los ajustes de «${place}», y la comprobación de acceso avisa de cualquier acceso extra.`,
    joinCode: 'Código para unirse',
    joinCodeNote:
      'Envíalo a cada miembro: lo pega al registrarse. Lleva el cliente de la organización y la huella del registro de fundación.',
    copyCode: 'Copiar el código',
    codeCopied: 'Código copiado.',
    codeNotCopied: 'No se pudo copiar el código; selecciónalo y cópialo a mano.',
    keys: 'La clave de esta computadora quedó en el almacén seguro del sistema: es la primera clave de confianza de la organización. PACHA también hizo tu clave de repuesto, de confianza desde el inicio, y la imprimió como tu código de recuperación: guárdalo en papel. Si se pierden todas las computadoras de coordinadoras de confianza, con ese código tu clave de repuesto firma una clave nueva tuya.',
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
    loginInUse:
      'Cada persona necesita su propio usuario de la computadora, y un usuario tiene una sola cuenta de almacenamiento. No se guardó nada.',
    noCore: 'PACHA todavía no responde en esta computadora. Vuelve a intentarlo en unos segundos.',
    refused: 'PACHA no pudo hacerlo. No se guardó nada.',
    missingSummary: (fields: readonly string[]): string =>
      fields.length === 1 ? `Falta ${fields[0] ?? ''}.` : `Faltan ${joinSpanish(fields)}.`,
  },
} as const;

/** The words of each step of the client guide, by the core's key of its instruction. */
export const GUIDE_INSTRUCTIONS: Readonly<Record<string, string>> = {
  GoogleCreateProject: 'Crea un proyecto para PACHA.',
  GoogleSwitchOnDriveInterface: 'Activa la interfaz de Drive para programas.',
  GoogleSetUpExternalConsentScreen: 'Configura la pantalla de consentimiento como Externa.',
  GoogleSetUpInternalConsentScreen: 'Configura la pantalla de consentimiento como Interna.',
  GoogleCreateDesktopClient: 'Crea un cliente «App de escritorio» y copia su ID.',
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

/** The words of each problem that the check of the client finds. */
export const CLIENT_PROBLEMS: Readonly<Record<Schemas['ClientProblem'], string>> = {
  ClientNotPublished: 'El cliente no está publicado.',
  ProgramInterfaceNotSwitchedOn: 'La interfaz de Drive para programas no está activada.',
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
