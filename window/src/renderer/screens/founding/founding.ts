/**
 * The rules of the founding screens that need no drawing: which stage each step belongs to, what
 * the form lacks, the folder's name and the facts of the founder's account (UC-46).
 *
 * The screen keeps these rules here, apart from React, so the unit and property tests check
 * each rule alone (C15 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import { FOUNDING_TEXTS, PUBLISH_STEP } from './texts.ts';

type Schemas = components['schemas'];

/** A storage that the founder may pick. */
export type StorageKind = Schemas['StorageKind'];
/** The founder's kind of account. */
export type AccountKind = Schemas['AccountKind'];
/** What the core knows of the founder's storage. */
export type StorageAccess = Schemas['StorageAccess'];
/** The client of the organisation, as the founder pasted it. */
export type StorageClient = Schemas['StorageClient'];
/** One step of the client guide. */
export type ClientGuideStep = Schemas['ClientGuideStep'];
/** The facts of the founder's storage. */
export type StorageFacts = Schemas['StorageFacts'];
/** One place where the organisation's folder may go. */
export type StoragePlace = Schemas['StoragePlace'];
/** What the founding wrote. */
export type FoundingSummary = Schemas['FoundingSummary'];
/** An organisation that the place already holds. */
export type ExistingOrganisation = Schemas['ExistingOrganisation'];
/** What the check of the folder's place found. */
export type FolderState = Schemas['FolderState'];
/** One client that the guide may create for a Google Workspace account (UC-46 V4). */
export type AudienceOption = Schemas['AudienceOption'];
/** Internal or External: whom the organisation's Google client admits (D-772). */
export type ClientAudience = Schemas['ClientAudience'];
/** One thing that PACHA's check found wrong or missing in the client (E11). */
export type ClientProblem = Schemas['ClientProblem'];
/** What the access that PACHA asks of the storage reaches, in the storage's words (E9). */
export type AccessReach = Schemas['AccessReach'];

/** The cards of the founding, in the order the founder meets them. */
export const FoundingStep = {
  /** The storage, the kind of account and a Workspace client's audience (main.1, V4). */
  Storage: 'storage',
  /** The guide that creates the organisation's client (main.1, D-772). */
  Guide: 'guide',
  /** What the check of the client found wrong, with the console page to open (E11). */
  ClientProblems: 'client-problems',
  /** What the kind of account means, before the sign-in (main.1, D-781). */
  Facts: 'facts',
  /** The founder declined the access, or an administrator blocks it (E9). */
  AccessDeclined: 'access-declined',
  /** Her computer login already holds another storage account (E13). */
  LoginInUse: 'login-in-use',
  /** The user name and password of a network drive (E2). */
  NetworkLogin: 'network-login',
  /** The place of the organisation's folder (main.1, D-779). */
  Place: 'place',
  /** A folder of that name in the place holds no valid founding record (E12). */
  FolderInvalid: 'folder-invalid',
  /** The organisation's name and the founder's names (main.3). */
  Details: 'details',
  /** The place already holds the organisation that the folder's record names (V1). */
  FolderTaken: 'folder-taken',
  /** The organisation is founded, and its summary waits for a read that works (main.4). */
  SummaryUnread: 'summary-unread',
  /** The organisation is ready (main.4). */
  Ready: 'ready',
} as const;

/** One card of the founding. */
export type FoundingStep = (typeof FoundingStep)[keyof typeof FoundingStep];

// The brand panel lists four stages, as the Figma frames number them: the sign-in, the place,
// the data and the end. A network drive's login belongs to the sign-in, since it replaces it.
// Frame 938:152865 draws the folder without a valid record (E12) at the place's stage.
const STAGE_OF_STEP: Readonly<Record<FoundingStep, number>> = {
  storage: 0,
  guide: 0,
  'client-problems': 0,
  facts: 0,
  'access-declined': 0,
  'login-in-use': 0,
  'network-login': 0,
  place: 1,
  'folder-invalid': 1,
  details: 2,
  'folder-taken': 2,
  'summary-unread': 3,
  ready: 3,
};

/**
 * Gives the stage of the brand panel's list that a card belongs to.
 *
 * @param step - The card shown.
 * @returns The stage's position, from 0 for «Entra con tu cuenta» to 3 for «Listo».
 */
export function stageOf(step: FoundingStep): number {
  return STAGE_OF_STEP[step];
}

/** A field of the founding form that the founder must fill (D-811). */
export const RequiredDetail = {
  OrganisationName: 'organisationName',
  FullName: 'fullName',
  DisplayName: 'displayName',
} as const;

/** One required field of the founding form. */
export type RequiredDetail = (typeof RequiredDetail)[keyof typeof RequiredDetail];

/** What the founder wrote in the founding form. */
export interface DetailsDraft {
  readonly organisationName: string;
  readonly fullName: string;
  readonly displayName: string;
  readonly contact: string;
}

/** An empty form, as the founder first meets it. */
export const EMPTY_DETAILS: DetailsDraft = {
  organisationName: '',
  fullName: '',
  displayName: '',
  contact: '',
};

const REQUIRED_ORDER: readonly RequiredDetail[] = [
  RequiredDetail.OrganisationName,
  RequiredDetail.FullName,
  RequiredDetail.DisplayName,
];

/**
 * Lists the required fields that hold nothing but spaces, in the order of the form.
 *
 * A name of spaces names nobody, so the form treats it as missing before it sends the command,
 * as P3 of found_organisation expects of the screen (UC-46 E10, D-811).
 *
 * @param draft - What the founder wrote.
 * @returns The missing fields; empty when the form may go.
 */
export function missingDetails(draft: DetailsDraft): readonly RequiredDetail[] {
  return REQUIRED_ORDER.filter((field) => draft[field].trim() === '');
}

/**
 * Says in one sentence which required fields are missing, as the banner of UC-46 E10 does.
 *
 * @param missing - The missing fields, in the order of the form.
 * @returns «Faltan el nombre de la organización y tu nombre completo.», for example.
 */
export function missingSummary(missing: readonly RequiredDetail[]): string {
  const names = FOUNDING_TEXTS.details.missingNames;
  return FOUNDING_TEXTS.failure.missingSummary(missing.map((field) => names[field]));
}

/**
 * Names the organisation's folder as the core names it: «PACHA · » and the name (D-779).
 *
 * A slash or a backslash in the name would open a folder inside a folder in the storage, so the
 * core turns each into a hyphen, and the preview does the same.
 *
 * @param organisationName - The name the founder wrote.
 * @returns «PACHA · Fauna-Flora» for «Fauna/Flora», for example.
 */
export function folderNameOf(organisationName: string): string {
  return `PACHA · ${organisationName.trim().replaceAll('/', '-').replaceAll('\\', '-')}`;
}

/**
 * Says whether the founder confirmed every result that the console's answer cannot show.
 *
 * Only the publishing of a Google client needs her word, since the client file does not say it
 * (UC-46 main.1, D-772). A guide without that step, such as Microsoft's or an Internal client's,
 * has nothing to publish, so it counts as confirmed.
 *
 * @param steps - The steps of the guide.
 * @param confirmed - Whether she ticked the confirmation.
 * @returns True when the client may go to the check.
 */
export function publishedConfirmed(steps: readonly ClientGuideStep[], confirmed: boolean): boolean {
  return confirmed || !steps.some((step) => step.instruction === PUBLISH_STEP);
}

/**
 * The space between a number's digit groups and before «%».
 *
 * The space does not break, so a line never ends inside «400 000» or between «80» and «%».
 */
export const NUMBER_SPACE = '\u00a0';

/**
 * Writes a whole number with a space every three digits, as Spanish texts group them.
 *
 * @param value - The number, such as 500000.
 * @returns «500 000», for example, with a space that does not break.
 */
export function groupDigits(value: number): string {
  return String(Math.round(value)).replace(/\B(?=(\d{3})+(?!\d))/gu, NUMBER_SPACE);
}

const GIGABYTE = 1000 ** 3;

/**
 * Words the facts of the founder's storage as the bullets of the card «Antes de fundar».
 *
 * Each fact that the core leaves empty adds no bullet, because the design states it for one
 * storage only: Microsoft's room and limits, for example (D-781).
 *
 * @param facts - The facts of her storage and kind of account.
 * @returns The bullets, in the order of the Figma frame.
 */
export function factLines(facts: StorageFacts): readonly string[] {
  const texts = FOUNDING_TEXTS.facts;
  const lines: string[] = [];
  if (facts.quota !== null) {
    lines.push(texts.quota(Math.round(facts.quota / GIGABYTE)));
  }
  if (facts.storage === 'GoogleDrive') {
    lines.push(texts.whoseStorage);
  }
  if (facts.people_limit !== null) {
    lines.push(texts.peopleLimit(facts.people_limit));
  }
  if (facts.item_limit !== null && facts.files_per_season !== null && facts.alert_share !== null) {
    lines.push(
      texts.itemLimit(
        groupDigits(facts.item_limit),
        groupDigits(facts.files_per_season),
        `${String(Math.round(facts.alert_share * 100))}${NUMBER_SPACE}%`,
        groupDigits(facts.item_limit * facts.alert_share),
      ),
    );
  }
  if (facts.required_account === 'AzureAccount') {
    lines.push(texts.azureAccount);
  }
  return lines;
}

/**
 * Gives the title of the card «Antes de fundar» for the founder's storage and kind of account.
 *
 * @param storage - Her storage.
 * @param accountKind - Her kind of account.
 * @returns The card's title.
 */
export function factsTitle(storage: StorageKind, accountKind: AccountKind): string {
  const texts = FOUNDING_TEXTS.facts;
  if (storage === 'OneDrive') {
    return texts.titleMicrosoft;
  }
  return accountKind === 'Personal' ? texts.titleGooglePersonal : texts.titleGoogleOrganisation;
}

/**
 * Says whether the guide must ask which client it creates.
 *
 * Only a Google account of a Workspace organisation chooses between an Internal and an External
 * client, as precondition P1 of list_client_audiences states (UC-46 V4, D-772).
 *
 * @param storage - Her storage.
 * @param accountKind - Her kind of account.
 * @returns True for Google Drive with an organisation's account.
 */
export function needsAudience(storage: StorageKind, accountKind: AccountKind): boolean {
  return storage === 'GoogleDrive' && accountKind === 'Organisation';
}

/** The choice that the guide and the check take: the storage, the account and the audience. */
export interface GuideChoice {
  readonly storage: StorageKind;
  readonly account_kind: AccountKind;
  readonly audience: ClientAudience | null;
}

/**
 * Gives a choice as one text, so that two choices compare by value. A card keeps it to tell
 * whether an answer of the core still belongs to what she has chosen.
 *
 * @param choice - The storage, the account and the audience.
 * @returns A text that is equal for two choices only when all three parts are equal.
 */
export function guideKeyOf(choice: GuideChoice): string {
  return `${choice.storage}|${choice.account_kind}|${choice.audience ?? ''}`;
}

/**
 * Words what Google shows and whom it admits for one client the guide may create (UC-46 V4.1).
 *
 * An Internal client has no limit of people, so its text borrows the limit of the option that
 * has one: the founder then reads which limit she avoids.
 *
 * @param option - The client described.
 * @param options - Every client offered, in the core's order.
 * @returns «Admite cualquier cuenta de Google, con la advertencia y el límite de 100 personas.»
 *     for an External client, for example.
 */
export function audienceDetail(option: AudienceOption, options: readonly AudienceOption[]): string {
  const texts = FOUNDING_TEXTS.start.audienceDetail;
  if (option.admits === 'AnyGoogleAccount') {
    const shown = [
      ...(option.shows_warning ? [texts.theWarning] : []),
      ...(option.people_limit === null ? [] : [texts.theLimit(groupDigits(option.people_limit))]),
    ];
    return texts.anyAccount(shown);
  }
  const avoided = options.find((other) => other.people_limit !== null)?.people_limit ?? null;
  const absent = [
    ...(option.shows_warning ? [] : [texts.noWarning]),
    ...(option.people_limit === null && avoided !== null
      ? [texts.noLimit(groupDigits(avoided))]
      : []),
  ];
  return texts.workspaceOnly(absent);
}

/**
 * Says whether the founder or coordinator must give the secret of the storage's client.
 *
 * Google's token service refuses a client without its secret, so the founding and the
 * replacement send nothing for Google until she gives it (UC-46 main.1, ruled under D-1114).
 * Nobody has verified whether Microsoft needs the secret (D-899), so it stays optional on
 * OneDrive. A network drive has no client (UC-46 E2).
 *
 * @param storage - The storage picked.
 * @returns True for Google Drive alone.
 */
export function requiresSecret(storage: StorageKind): boolean {
  return storage === 'GoogleDrive';
}

/**
 * Gives the secret and its day of expiry as the client of a storage carries them.
 *
 * A paste can bring spaces around the secret, which the storage would refuse. Only the Azure
 * portal gives a day of expiry (D-899), so no client of another storage carries one.
 *
 * @param storage - The storage picked.
 * @param secret - What she pasted in the field of the secret.
 * @param expiry - The day in the field of the expiry, as `2027-05-31`, or empty.
 * @returns The two parts of the client; null stands for a part she did not give.
 */
export function secretParts(
  storage: StorageKind,
  secret: string,
  expiry: string,
): Pick<StorageClient, 'secret' | 'secret_expiry'> {
  const pasted = secret.trim();
  return {
    secret: pasted === '' ? null : pasted,
    secret_expiry: storage === 'OneDrive' && expiry !== '' ? expiry : null,
  };
}

/**
 * Says whether a refusal of get_storage_account is the declined access of UC-46 E9.
 *
 * The storage gives no account when the founder declines the access or an administrator blocks
 * it (B1 of get_storage_account). The local API names no refusal for it, so the core's server
 * answers 500 with its own plain text in place of the JSON body of a named refusal. A CoreFault
 * also answers 500, with a JSON body, and stays a fault.
 *
 * @param refusal - The status and body of the refused call.
 * @returns True for a 500 whose body is the server's plain text.
 */
export function isDeclinedAccess(refusal: {
  readonly status: number;
  readonly body: unknown;
}): boolean {
  return refusal.status === 500 && typeof refusal.body === 'string';
}

/** A problem of the client that the storage names only when somebody signs in (UC-46 E11). */
export type RefusedClient = Extract<ClientProblem, Schemas['UnavailableReason']>;

// The step of the guide on whose page the founder mends each problem, in each storage's guide.
const MENDING_STEPS: Readonly<Record<RefusedClient, readonly string[]>> = {
  ClientNotRecognised: ['GoogleCreateDesktopClient', 'MicrosoftCreateClientCredential'],
  ProgramInterfaceNotSwitchedOn: ['GoogleSwitchOnDriveInterface'],
};

/**
 * Reads which problem of the client made the storage refuse a sign-in.
 *
 * @param refusal - The status and body of the refused get_storage_account.
 * @returns The problem; undefined for a refusal that has another reason.
 */
export function refusedClientIn(refusal: {
  readonly status: number;
  readonly body: unknown;
}): RefusedClient | undefined {
  const exception = (refusal.body as { readonly exception?: unknown } | null)?.exception;
  return refusal.status === 503 && namesRefusedClient(exception) ? exception : undefined;
}

function namesRefusedClient(exception: unknown): exception is RefusedClient {
  return typeof exception === 'string' && Object.hasOwn(MENDING_STEPS, exception);
}

/**
 * Gives the console page on which the founder mends a client that the storage refused (E11.1).
 *
 * @param steps - The steps of the guide that she followed.
 * @param problem - Why the storage refused the client.
 * @returns The page's address; null for a guide without the step.
 */
export function pageThatMends(
  steps: readonly ClientGuideStep[],
  problem: RefusedClient,
): string | null {
  const mending = steps.find((step) => MENDING_STEPS[problem].includes(step.instruction));
  return mending?.page ?? null;
}

/**
 * Gives the intro of the card «Antes de fundar», which names the founder's kind of account.
 *
 * @param storage - Her storage.
 * @param accountKind - Her kind of account.
 * @returns The sentence that opens the card.
 */
export function factsIntro(storage: StorageKind, accountKind: AccountKind): string {
  const texts = FOUNDING_TEXTS.facts;
  if (storage === 'OneDrive') {
    return texts.intro(texts.accountMicrosoft);
  }
  return texts.intro(
    accountKind === 'Personal' ? texts.accountGooglePersonal : texts.accountGoogleOrganisation,
  );
}
