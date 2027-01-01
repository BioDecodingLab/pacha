/**
 * The Spanish texts of the sign-up screens (UC-44), kept in one file so that no text of a
 * person's screen hides in the code (C1 of D-1063, CODING_RULES section 3).
 *
 * The texts follow the Figma frames of «Registrarse»; where a frame names the organisation or
 * a person of the documents, the text takes the name that the core returns (D-1082).
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** The lock that the operating system offers, as she finds it in its settings (UC-44 V7). */
export const DISK_LOCK_NAMES: Readonly<Record<Schemas['DiskLockAdvice'], string>> = {
  BitLocker: 'BitLocker',
  DeviceEncryption: '«Cifrado de dispositivo»',
  FileVault: 'FileVault',
  Luks: 'LUKS',
};

/** The texts of the sign-up screens. */
export const SIGN_UP_TEXTS = {
  windowTitle: 'Registrarse',
  stagesLabel: 'Pasos para registrarse',
  stages: ['Entra con tu cuenta', 'Tu nombre visible', 'Listo'],
  back: 'Volver',
  understood: 'Entendido',

  join: {
    title: 'Entra con la cuenta a la que llegó la invitación',
    codeLabel: 'Código para unirse',
    otherCodeLabel: (number: number) => `Código para unirse ${String(number)}`,
    codePlaceholder: 'Pega el código aquí',
    codeHint:
      'Te lo envió la coordinación de tu organización. Lleva el cliente de la organización y la huella del registro de fundación.',
    addCode: 'Añadir el código de otra organización',
    onlyMatch:
      'PACHA abre solo la carpeta cuyo registro de fundación coincide con tu código, aunque otra se llame igual.',
    signIn: (company: string) => `Entrar con ${company}`,
    googleWarning:
      'Google te mostrará un aviso una sola vez, porque el cliente de la organización aún no está verificado.',
    log: 'Los archivos de registro guardan, de cada acto, quién lo hizo y cuándo. Todos los miembros pueden leerlos, también fuera de PACHA. La organización los guarda para su investigación y los revisa una vez al año.',
    missingCode:
      'La coordinación de tu organización te envía el código para unirte cuando te invita. PACHA no guardó nada.',
    invalidCode: 'Este código no es válido. PACHA no guardó nada.',
    refusedClient:
      'El almacenamiento no acepta el cliente de este código. Avisa a la coordinación de tu organización. Si te envía un código nuevo, pégalo aquí. PACHA no guardó nada.',
    mixedAccounts:
      'Los códigos entraron con cuentas distintas. Un usuario de la computadora guarda una sola cuenta de almacenamiento.',
    foundOffer: 'Si tu organización todavía no usa PACHA, fúndala aquí.',
    found: 'Fundar una organización',
    networkDrive: 'La carpeta de mi organización está en una unidad de red',
  },

  declined: {
    message: (storage: string) =>
      `PACHA necesita acceso a tu ${storage} para abrir la carpeta de tu organización. PACHA no guardó nada.`,
    reachLabel: (company: string) => `Lo que alcanza, según ${company}`,
    blocked: 'El administrador de tu organización bloquea este acceso.',
  },

  mayBeFull: {
    message:
      'Google no le respondió a PACHA. Si la página de Google te dijo que la aplicación llegó a su límite de personas, el cliente de tu organización ya admitió a todas las que permite. PACHA no guardó nada.',
    wait: 'En ese caso, espera el código nuevo para unirte: la coordinación te lo enviará.',
    codePlaceholder: 'Pega aquí el código nuevo',
  },

  confirm: {
    title: (count: number) =>
      count === 1 ? 'Confirma tu organización' : 'Confirma tus organizaciones',
    intro: (company: string, count: number) =>
      count === 1
        ? `Entraste con tu cuenta de ${company}. Esta carpeta compartida contigo coincide con tu código:`
        : `Entraste con tu cuenta de ${company}. Estas carpetas compartidas contigo coinciden con tus códigos:`,
    sharedBy: (name: string) => `Te compartió la carpeta ${name}`,
    signed: 'Su registro de fundación lleva la firma válida de su fundador.',
    apart:
      'PACHA mantiene cada organización aparte: sus datos, su sincronización, tu rol y tu nombre visible, y una llave de esta computadora para cada una, que no une las dos.',
    join: (count: number) =>
      count < 2 ? 'Unirme' : count === 2 ? 'Unirme a las dos' : `Unirme a las ${String(count)}`,
    none: 'Elige al menos una organización.',
  },

  network: {
    title: 'Abre la carpeta de tu organización',
    intro:
      'Esta unidad de red no tiene cuentas: no necesitas código para unirte ni entrar con otra cuenta. PACHA guarda un usuario y una contraseña propios, protegidos.',
    folder: 'Carpeta',
    open: 'Abrir la carpeta',
    signed: 'La firma de su fundador es válida',
    user: 'Usuario',
    password: 'Contraseña',
    passwordHint: 'PACHA la guarda protegida, nunca a la vista.',
    next: 'Seguir',
    folderMissing: 'Escribe la carpeta de tu organización.',
    noOrganisation:
      'Esta carpeta no tiene un registro de fundación con la firma de su fundador. PACHA no guardó nada.',
    loginMissing: 'Escribe tu usuario y tu contraseña.',
    folderRead: 'La carpeta tiene un registro de fundación con la firma de su fundador.',
    cannotAdd:
      'PACHA todavía no puede agregar otra computadora en una unidad de red. No se guardó nada.',
  },

  details: {
    title: '¿Cómo te verán los demás?',
    organisation: (name: string) => `Organización: ${name}`,
    matched: 'tu cuenta coincide con tu registro',
    fullName: 'Tu nombre completo',
    fullNameFilled:
      'PACHA lo llenó con el registro que hizo la coordinación. Un nombre y un apellido bastan.',
    fullNameHint: 'Un nombre y un apellido bastan.',
    fullNameMissing: 'Falta tu nombre completo. Un nombre y un apellido bastan.',
    displayName: 'Nombre visible',
    displayNameHint:
      'Aparece en conversaciones y asignaciones. Lo escribes tú, también si la coordinación te registró antes.',
    displayNameMissing: 'Falta tu nombre visible.',
    displayNameInUse: 'Otro miembro de la organización ya usa este nombre visible.',
    accept: 'Acepto el compromiso de la organización:',
    commitmentHint:
      'La organización escribe el texto de su compromiso. Si no lo aceptas, PACHA no guarda nada.',
    commitmentMissing: 'Para entrar, acepta el compromiso. Si no, PACHA no guarda nada.',
    computer: 'Esta computadora queda registrada a mi nombre',
    computerMissing: 'Para entrar, esta computadora debe quedar registrada a tu nombre.',
    cancel: 'Cancelar',
    enter: 'Entrar a PACHA',
    already: 'Ya me registré en otra computadora',
    notRegistered: 'PACHA no encuentra tu registro. Completa el formulario.',
    nothingSaved: 'No se guardó nada.',
    unconfirmed: 'PACHA no pudo confirmar si guardó algo.',
  },

  roles: {
    annotator: 'anotador',
    expert: 'experto',
    specialist: 'especialista',
    coordinator: 'coordinador',
    'ML practitioner': 'practicante de ML',
  } satisfies Readonly<Record<Schemas['Role'], string>>,

  ready: {
    title: 'Tu registro está listo',
    titleReturning: 'Agregaste esta computadora',
    unreadTitle: 'Tu registro se guardó',
    unread: 'PACHA no pudo leer el resumen de tu registro.',
    readAgain: 'Leer el resumen otra vez',
    awaitingRole: 'miembro esperando un rol',
    recognised: 'PACHA reconoció tu cuenta',
    awaiting: 'Eres un miembro esperando un rol. PACHA avisó a la coordinación para que te dé uno.',
    awaitingDrive: 'La coordinación confirma tu registro en «Personas».',
    locked: 'Disco bloqueado.',
    unlocked: (lock: string) =>
      `El disco de esta computadora no está bloqueado. Para bloquearlo, activa ${lock}.`,
    unlockedRecheck:
      'PACHA no detiene tu registro y vuelve a revisar el disco en cada inicio hasta que esté bloqueado.',
    diskOpen: (lock: string) => `Disco sin bloquear: ${lock} está apagado.`,
    diskUnread: 'PACHA no pudo revisar el disco.',
    key: (organisation: string) =>
      `Llave de esta computadora para ${organisation}: creada, registrada a tu nombre y en tus dispositivos conectados.`,
    keyAdded: (organisation: string) =>
      `Llave de esta computadora para ${organisation}: creada, registrada a tu nombre junto a tu otra computadora y en tus dispositivos conectados.`,
    coordinatorLock:
      'La carpeta de coordinación, la de campos restringidos y lo que PACHA arma con ellas quedan bajo el candado de PACHA, con la llave en el almacén de llaves de esta computadora.',
    folders: {
      coordinator:
        'Tres carpetas copiadas: la compartida; la de coordinación, con las coordenadas exactas y los contactos; y la de campos restringidos.',
      restricted:
        'Carpeta compartida y carpeta de campos restringidos copiadas. La de campos restringidos queda bajo el candado de PACHA, con la llave en el almacén de llaves de esta computadora.',
      shared:
        'Carpeta compartida copiada a esta computadora. La carpeta de coordinación y la de campos restringidos siguen cerradas para ti.',
    },
    told: 'PACHA avisó a la coordinación que agregaste una computadora.',
    arrives:
      'Tus asignaciones y respuestas llegan en la primera sincronización. PACHA no te pide otra vez tus nombres ni el compromiso.',
    readable:
      'Los demás miembros de la organización pueden leer tus respuestas, asignaciones, avance y razones de devolución, también fuera de PACHA, porque están en la carpeta compartida.',
    start: 'Ir al inicio',
    nextOrganisation: (name: string) => `Seguir con ${name}`,
  },

  noOrganisation: {
    title: 'No hay ninguna organización para esta cuenta',
    message: (account: string) => `Ninguna organización compartió su carpeta con ${account}.`,
    advice:
      'La coordinación de tu organización debe compartirte la carpeta. Si nadie te invitó, puedes fundar una organización.',
    otherAccount: 'Entrar con otra cuenta',
  },

  unsigned: {
    title: 'Esta carpeta no pasa la revisión',
    message: 'El registro de fundación de esta carpeta no pasa su revisión. PACHA no guardó nada.',
    folder: 'Carpeta',
    sharedBy: 'La compartió',
    where: 'Dónde está',
    place: (storage: string) => `«Compartidos conmigo», en tu ${storage}`,
    ownPlace: (storage: string) => `En tu ${storage}`,
    otherCode: 'Pegar otro código',
  },

  mismatch: {
    title: 'Ninguna carpeta coincide con tu código',
    message:
      'Ninguna carpeta compartida contigo tiene un registro de fundación que coincida con tu código. PACHA no abrió ni guardó nada.',
    listLabel: 'Carpetas con registro de fundación compartidas contigo:',
    sharedBy: (name: string) => `La compartió ${name} · no coincide con tu código`,
    notShared: 'No coincide con tu código',
    advice: 'La coordinación de tu organización debe compartirte la carpeta y enviarte el código.',
  },

  loginInUse: {
    title: 'Ya hay alguien en PACHA con este usuario',
    message:
      'En esta computadora, otra persona ya usa PACHA con este usuario. PACHA no guardó nada.',
    ownLogin:
      'Cada persona necesita su propio usuario de la computadora, porque la llave de firma y el almacén local son de ese usuario.',
    oneAccount:
      'Un usuario guarda una sola cuenta de almacenamiento. Si tienes dos cuentas, usa dos usuarios.',
  },

  offered: {
    title: 'Otra organización compartió su carpeta contigo',
    intro: '¿Quieres unirte? Pega el código para unirte que te envió esa organización.',
    codeHint: 'PACHA abre la carpeta solo si su registro de fundación coincide con el código.',
    decline: 'No unirme',
    join: 'Unirme',
  },

  notJoined: {
    title: (organisation: string) => `No te uniste a ${organisation}`,
    message: (organisation: string, joined: string) =>
      `PACHA no guardó nada de ${organisation}. Tu registro en ${joined} sigue igual.`,
    unconfirmedTitle: (organisation: string) => `No se confirmó que te unieras a ${organisation}`,
    unconfirmedMessage: (organisation: string, joined: string) =>
      `PACHA no pudo confirmar si guardó algo de ${organisation}. Tu registro en ${joined} sigue igual.`,
  },

  clash: {
    title: 'Elige otro nombre visible',
    message: (name: string) => `Otro miembro ya usa el nombre visible «${name}». Escribe otro.`,
    keeps:
      'Tu registro, tu rol y la llave de esta computadora siguen igual. No tienes que aceptar otra vez el compromiso.',
    hint: 'Aparece en conversaciones y asignaciones.',
    save: 'Guardar',
  },

  failure: {
    noCore: 'PACHA todavía no responde en esta computadora. No se guardó nada.',
    noStore: 'No se puede llegar al almacenamiento de tu organización. No se guardó nada.',
    noTime: 'PACHA no puede comprobar la hora confiable. No se guardó nada.',
    noSecureStore: 'El almacén seguro del sistema no responde. No se guardó nada.',
    fault: 'PACHA falló y no pudo confirmar la operación.',
  },
} as const;
