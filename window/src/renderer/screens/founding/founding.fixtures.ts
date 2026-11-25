/**
 * The invented founding of the stories and the component tests: a founder, her organisation and
 * the core's answers for each step of UC-46 (D-1082, C32 of D-1070).
 *
 * Every person, organisation, drive and code here is invented, as in the scenarios of
 * `uc_46_found_the_organisation.feature`.
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import type {
  AccessReach,
  AudienceOption,
  ClientGuideStep,
  FoundingSummary,
  StorageFacts,
  StoragePlace,
} from './founding.ts';

/** The founder's Google account. */
export const ACCOUNT = 'valeria.montes@paramovivo.example';

/** The organisation she founds. */
export const ORGANISATION = 'Fundación Páramo Vivo';

/** The shared drive she picks. */
export const SHARED_DRIVE: StoragePlace = {
  place: 'drive-fauna',
  name: 'Fauna',
  kind: 'SharedDrive',
};

/** The places that her Google account offers. */
export const PLACES: readonly StoragePlace[] = [
  { place: 'drive-own', name: 'Mi unidad', kind: 'OwnDrive' },
  SHARED_DRIVE,
  { place: 'drive-archivo', name: 'Archivo 2026', kind: 'SharedDrive' },
];

/** The folder of a network drive that the founder of E2 picks. */
export const NETWORK_FOLDER: StoragePlace = {
  place: 'smb://servidor/proyectos',
  name: 'Proyectos',
  kind: 'NetworkDriveFolder',
};

/** The warnings that the core gives for every shared drive, in its order (D-955). */
export const SHARED_DRIVE_WARNINGS: readonly string[] = [
  'SharedDriveMembersOpenEveryFolder',
  'SharedDriveMembersOnlyCoordinators',
  'SharedDriveOthersAreContributors',
  'SharedDriveExpertsGetRestrictedFolder',
];

/** The warnings that the core gives for the founder's own drive, in its order (D-779). */
export const OWN_DRIVE_WARNINGS: readonly string[] = [
  'OwnDriveFounderOwnsEveryFile',
  'OwnDriveOwnerCannotBeRemoved',
  'OwnDriveClosingAccountDeletesFiles',
  'OwnDriveSharedDriveRecommended',
];

/** The two clients of a Google Workspace account, as the core lists them (UC-46 V4.1). */
export const AUDIENCES: readonly AudienceOption[] = [
  {
    audience: 'Internal',
    shows_warning: false,
    people_limit: null,
    admits: 'WorkspaceAccountsOnly',
  },
  { audience: 'External', shows_warning: true, people_limit: 100, admits: 'AnyGoogleAccount' },
];

/** What the access to Google Drive reaches, in an invented wording of the storage (E9). */
export const DRIVE_REACH: AccessReach = {
  wording: 'Ver, editar, crear y borrar los archivos de Drive que usas con esta aplicación',
  blocked_by_administrator: false,
};

/** The guide of an External Google client, as the core lists it. */
export const GOOGLE_GUIDE: readonly ClientGuideStep[] = [
  ['https://console.cloud.google.com/projectcreate', 'GoogleCreateProject'],
  [
    'https://console.cloud.google.com/apis/library/drive.googleapis.com',
    'GoogleSwitchOnDriveInterface',
  ],
  ['https://console.cloud.google.com/apis/credentials/consent', 'GoogleSetUpExternalConsentScreen'],
  ['https://console.cloud.google.com/apis/credentials/oauthclient', 'GoogleCreateDesktopClient'],
  ['https://console.cloud.google.com/apis/credentials/consent', 'GooglePublishClient'],
].map(([page = '', instruction = '']) => ({ page, instruction, confirmed_by_founder: false }));

/** The guide of a Microsoft client, as the core lists it; it holds no step to publish. */
export const MICROSOFT_GUIDE: readonly ClientGuideStep[] = [
  ['https://portal.azure.com/', 'MicrosoftSignInToAzure'],
  ['https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps', 'MicrosoftRegisterApplication'],
  ['https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps', 'MicrosoftAddDesktopRedirect'],
  ['https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps', 'MicrosoftAllowFilePermissions'],
  [
    'https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps',
    'MicrosoftCreateClientCredential',
  ],
].map(([page = '', instruction = '']) => ({ page, instruction, confirmed_by_founder: false }));

/** The facts of a Microsoft account, which name the Azure account and nothing of its room. */
export const MICROSOFT_FACTS: StorageFacts = {
  storage: 'OneDrive',
  account_kind: 'Personal',
  needs_client: true,
  needs_join_code: true,
  keeps_own_login: false,
  quota: null,
  people_limit: null,
  item_limit: null,
  files_per_season: 390_000,
  alert_share: null,
  required_account: 'AzureAccount',
};

/** The founder's Microsoft account. */
export const MICROSOFT_ACCOUNT = 'valeria.montes@paramovivo.example.onmicrosoft.com';

/** The facts of a personal Google account (D-781). */
export const GOOGLE_PERSONAL_FACTS: StorageFacts = {
  storage: 'GoogleDrive',
  account_kind: 'Personal',
  needs_client: true,
  needs_join_code: true,
  keeps_own_login: false,
  quota: 15_000_000_000,
  people_limit: 100,
  item_limit: 500_000,
  files_per_season: 390_000,
  alert_share: 0.8,
  required_account: null,
};

/** What the founding on the shared drive wrote (UC-46 main.4). */
export const SUMMARY: FoundingSummary = {
  organisation_name: ORGANISATION,
  folder_name: `PACHA · ${ORGANISATION}`,
  first_trusted_key: 'clave-7f3a',
  recovery_code: 'TAPIR-4821-QUINUA-0937-NEBLINA-5512',
  join_code: 'pacha-union-2f9c-81ad-77e0',
  sharing_lock: 'NotAllowed',
  disk_lock: 'Locked',
  checklist: [
    'WriteConfidentialityCommitment',
    'InvitePeople',
    'GiveSpeciesTable',
    'ImportCameraRegister',
    'ConnectEpicollect',
    'ImportCardArchive',
    'ReviewConsensusRule',
  ].map((step) => ({ step, marked: false })),
};

/**
 * Makes a fake core that answers every step of the main flow on OneDrive.
 *
 * @returns The fake, with the Microsoft guide, facts and account in place of Google's.
 */
export function oneDriveApi(): FakeLocalApi {
  return foundingApi()
    .answer('/synchronisation/list_client_guide_steps', {
      outcome: CallOutcome.Done,
      answer: [...MICROSOFT_GUIDE],
    })
    .answer('/synchronisation/get_storage_facts', {
      outcome: CallOutcome.Done,
      answer: MICROSOFT_FACTS,
    })
    .answer('/synchronisation/get_storage_account', {
      outcome: CallOutcome.Done,
      answer: MICROSOFT_ACCOUNT,
    })
    .answer('/synchronisation/list_storage_places', {
      outcome: CallOutcome.Done,
      answer: [{ place: 'onedrive-own', name: 'Mi unidad', kind: 'OwnDrive' }],
    })
    .answer('/synchronisation/get_place_advice', {
      outcome: CallOutcome.Done,
      answer: { kind: 'OwnDrive', warnings: [...OWN_DRIVE_WARNINGS] },
    })
    .answer('/synchronisation/get_founding_summary', {
      outcome: CallOutcome.Done,
      answer: { ...SUMMARY, sharing_lock: 'Off' },
    });
}

/**
 * Makes a fake core that answers every step of the main flow on a Google shared drive.
 *
 * @returns The fake; a test replaces one answer to reach a variant or an exception.
 */
export function foundingApi(): FakeLocalApi {
  return new FakeLocalApi()
    .answer('/synchronisation/list_client_guide_steps', {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    })
    .answer('/synchronisation/get_client_check', {
      outcome: CallOutcome.Done,
      answer: { problems: [], page_to_open: null },
    })
    .answer('/synchronisation/get_storage_facts', {
      outcome: CallOutcome.Done,
      answer: GOOGLE_PERSONAL_FACTS,
    })
    .answer('/synchronisation/get_storage_account', { outcome: CallOutcome.Done, answer: ACCOUNT })
    .answer('/synchronisation/list_storage_places', {
      outcome: CallOutcome.Done,
      answer: [...PLACES],
    })
    .answer('/synchronisation/get_place_advice', {
      outcome: CallOutcome.Done,
      answer: { kind: 'SharedDrive', warnings: [...SHARED_DRIVE_WARNINGS] },
    })
    .answer('/synchronisation/get_folder_check', {
      outcome: CallOutcome.Done,
      answer: { state: 'Free', existing: null },
    })
    .answer('/synchronisation/found_organisation', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/synchronisation/get_founding_summary', { outcome: CallOutcome.Done, answer: SUMMARY })
    .answer('/synchronisation/get_connection_state', {
      outcome: CallOutcome.Done,
      answer: { network_answers: true, storage_answers: false },
    })
    .answer('/synchronisation/list_client_audiences', {
      outcome: CallOutcome.Done,
      answer: [...AUDIENCES],
    })
    .answer('/synchronisation/get_access_reach', {
      outcome: CallOutcome.Done,
      answer: DRIVE_REACH,
    });
}
