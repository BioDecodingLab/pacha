/**
 * The rules of the sign-up screens that need no drawing: what a join code carries, which storage
 * it signs in to, what a refusal of the core means and what the ready card says (UC-44).
 *
 * The screen keeps these rules here, apart from React, so the unit and property tests check
 * each rule alone (C15 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import { SIGN_UP_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** One organisation whose folder the storage account can reach. */
export type OrganisationFound = Schemas['OrganisationFound'];
/** One folder shared with the account. */
export type SharedFolder = Schemas['SharedFolder'];
/** One of the roles that an organisation grants. */
export type Role = Schemas['Role'];
/** The lock that the operating system offers for the disk. */
export type DiskLockAdvice = Schemas['DiskLockAdvice'];
/** A storage that has accounts, so that a join code names a client for it. */
export type AccountStorage = Extract<Schemas['StorageKind'], 'GoogleDrive' | 'OneDrive'>;

// The core names an organisation's folder «PACHA · name» (D-779).
const FOLDER_PREFIX = 'PACHA · ';

/**
 * Gives the name whose initials the avatar of a shared folder shows.
 *
 * @param sharer - Who shared the folder; empty where the storage names nobody, such as for a
 *     folder of her own drive.
 * @param name - The organisation's name, or the name of its folder.
 * @returns The sharer, or else the organisation, as the card of a network drive shows it.
 */
export function sharerOrOrganisation(sharer: string, name: string): string {
  if (sharer !== '') {
    return sharer;
  }
  return name.startsWith(FOLDER_PREFIX) ? name.slice(FOLDER_PREFIX.length) : name;
}

// The core writes a join code as this prefix and the content's JSON in URL-safe base64. The
// sign-up form reads the code itself, because the storage sign-in needs the client before any
// operation can open a folder (UC-44 E11.1, D-772).
const PREFIX = 'pacha-join-1.';
const BASE64_URL = /^[A-Za-z0-9_-]+$/u;
const FINGERPRINT = /^[0-9a-f]{64}$/u;
const GOOGLE_CLIENT_SUFFIX = '.apps.googleusercontent.com';

/** What a join code carries, apart from the fingerprint that only the core compares. */
export interface JoinCodeContent {
  readonly clientId: string;
  /** The client's secret; none for a client that has none. */
  readonly secret: string | null;
}

/**
 * Reads the client out of a join code, as the core's `read_join_code` does.
 *
 * @param text - The code as she pastes it, with or without spaces around it.
 * @returns The client, or undefined for a text that is no join code, such as a code that a
 *     mail program cut (UC-44 E11).
 */
export function readJoinCode(text: string): JoinCodeContent | undefined {
  const code = text.trim();
  const payload = code.slice(PREFIX.length);
  if (!code.startsWith(PREFIX) || !BASE64_URL.test(payload)) {
    return undefined;
  }
  let content: unknown;
  try {
    content = JSON.parse(decodeUtf8(payload));
  } catch {
    // A cut code gives text that is neither base64, UTF-8 nor JSON.
    return undefined;
  }
  return isJoinContent(content)
    ? { clientId: content.client_id, secret: content.secret }
    : undefined;
}

interface JoinContentJson {
  readonly client_id: string;
  readonly secret: string | null;
  readonly founding_fingerprint: string;
}

// The core refuses a field it does not know, so the form refuses the same text.
function isJoinContent(content: unknown): content is JoinContentJson {
  if (typeof content !== 'object' || content === null || Object.keys(content).length !== 3) {
    return false;
  }
  const fields = content as Partial<Record<keyof JoinContentJson, unknown>>;
  return (
    typeof fields.client_id === 'string' &&
    fields.client_id !== '' &&
    (fields.secret === null || typeof fields.secret === 'string') &&
    typeof fields.founding_fingerprint === 'string' &&
    FINGERPRINT.test(fields.founding_fingerprint)
  );
}

function decodeUtf8(payload: string): string {
  const base64 = payload.replaceAll('-', '+').replaceAll('_', '/');
  const bytes = Uint8Array.from(atob(base64), (character) => character.charCodeAt(0));
  return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
}

/**
 * Names the storage of a client by the form of its identifier: Google ends every client
 * identifier with the same domain, and Azure gives a plain identifier.
 *
 * @param clientId - The client's identifier.
 * @returns Google Drive or OneDrive, the two storages with accounts that version 1.0 supports
 *     (TC-7).
 */
export function storageOfClient(clientId: string): AccountStorage {
  return clientId.endsWith(GOOGLE_CLIENT_SUFFIX) ? 'GoogleDrive' : 'OneDrive';
}

/**
 * Gives the storage client that the sign-in takes, from what a join code carries.
 *
 * @param content - The client of the code.
 * @returns The input of `get_storage_account`; the secret's expiry and the audience are the
 *     coordinator's to know.
 */
export function clientOfCode(content: JoinCodeContent): Schemas['StorageClient'] {
  return {
    client_id: content.clientId,
    secret: content.secret,
    secret_expiry: null,
    audience: null,
    // A member joins only a published client, since the coordinator sends its code after the
    // publishing.
    published_confirmed: true,
  };
}

/** What a refused call means for the sign-up. */
export type Refusal =
  /** Another person or account already uses PACHA under this computer login (E7). */
  | { readonly kind: 'login-in-use' }
  /** Another member already uses the display name (E6). */
  | { readonly kind: 'name-in-use' }
  /** The core knows no record of her account. */
  | { readonly kind: 'no-record' }
  /** PACHA failed, so after an act it cannot tell what it saved. */
  | { readonly kind: 'fault' }
  /** Any other refusal, worded for her. */
  | { readonly kind: 'message'; readonly text: string };

/** How a call that did not succeed ended, as the client of the local API gives it. */
export type Failure =
  | { readonly outcome: 'refused'; readonly refusal: { status: number; body: unknown } }
  | { readonly outcome: 'core-unavailable' }
  | { readonly outcome: 'not-sent' };

/**
 * Reads why a call did not succeed.
 *
 * @param failure - How the call ended.
 * @returns What the refusal means; a core that does not answer is worded as a message.
 */
export function readRefusal(failure: Failure): Refusal {
  const texts = SIGN_UP_TEXTS.failure;
  if (failure.outcome !== 'refused') {
    return message(texts.noCore);
  }
  const { status, body } = failure.refusal;
  const exception = (body as { readonly exception?: unknown } | null)?.exception;
  if (status === 409 && exception === 'ComputerLoginInUse') {
    return { kind: 'login-in-use' };
  }
  if (status === 409 && exception === 'DisplayNameInUse') {
    return { kind: 'name-in-use' };
  }
  if (status === 404) {
    return { kind: 'no-record' };
  }
  if (status === 507 || exception === 'CloudStoreUnavailable') {
    return message(texts.noStore);
  }
  if (exception === 'TrustedTimeUnknown') {
    return message(texts.noTime);
  }
  if (exception === 'SecureStoreUnavailable') {
    return message(texts.noSecureStore);
  }
  return exception === 'CoreNotStarted' ? message(texts.noCore) : { kind: 'fault' };
}

/**
 * Reads why an act that writes her record did not succeed.
 *
 * @param failure - How the act ended.
 * @returns What the refusal means. A connection that dropped may have followed the writing, so
 *     it reads as a fault, whose words say that PACHA could not confirm the act.
 */
export function readActRefusal(failure: Failure): Refusal {
  return failure.outcome === 'core-unavailable' ? { kind: 'fault' } : readRefusal(failure);
}

function message(text: string): Refusal {
  return { kind: 'message', text };
}

/** What the form lacks before PACHA may save her record. */
export interface Missing {
  readonly fullName: boolean;
  readonly displayName: boolean;
  /** She has not accepted the commitment, so nothing is recorded (V2, D-959). */
  readonly commitment: boolean;
  /** She turned off the registration of this computer, without which she cannot enter. */
  readonly computer: boolean;
}

/** The sign-up form as she filled it. */
export interface SignUpForm {
  readonly fullName: string;
  readonly displayName: string;
  readonly commitment: boolean;
  readonly computer: boolean;
}

/**
 * Says what the form lacks (UC-44 E6, V2).
 *
 * @param form - What she filled.
 * @returns Each missing part; a name of white space counts as empty.
 */
export function missingOf(form: SignUpForm): Missing {
  return {
    fullName: form.fullName.trim() === '',
    displayName: form.displayName.trim() === '',
    commitment: !form.commitment,
    computer: !form.computer,
  };
}

/**
 * Says whether the form lacks nothing.
 *
 * @param missing - What the form lacks.
 * @returns True when she may enter.
 */
export function isComplete(missing: Missing): boolean {
  return !missing.fullName && !missing.displayName && !missing.commitment && !missing.computer;
}

/** The folders that this computer copies, by her roles (UC-44 main.4, V8). */
export type FolderAccess = 'coordinator' | 'restricted' | 'shared';

/**
 * Says which folders her roles open.
 *
 * @param roles - Her roles; none for a member who awaits one (E2).
 * @returns The coordinator's three folders, the shared and restricted folders of an expert or
 *     specialist, or the shared folder alone.
 */
export function folderAccessOf(roles: readonly Role[]): FolderAccess {
  if (roles.includes('coordinator')) {
    return 'coordinator';
  }
  return roles.includes('expert') || roles.includes('specialist') ? 'restricted' : 'shared';
}

/**
 * Words her roles.
 *
 * @param roles - Her roles.
 * @returns The roles in Spanish, or the status of a member who awaits a role (D-774).
 */
export function rolesText(roles: readonly Role[]): string {
  return roles.length === 0
    ? SIGN_UP_TEXTS.ready.awaitingRole
    : roles.map((role) => SIGN_UP_TEXTS.roles[role]).join(', ');
}
