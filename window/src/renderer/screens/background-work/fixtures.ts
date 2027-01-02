/**
 * Invented tasks and notices for the tests and the stories, after the scenarios of UC-50 and
 * UC-51 V2 with invented names (D-1082).
 */

import { personId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { OperationInput, OperationPath, OperationResult } from '../../api/local-api.ts';
import { done as signedIn, NORA, SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import type { components } from '../../../shared/api/schema.ts';
import type { BackgroundTask } from './task-view.ts';

type Notice = components['schemas']['Notice'];

/** The person of every fixture. */
export const MEMBER = personId('0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182');

/** The present of every fixture: Monday 16 November 2026 at 11:00 in the morning. */
export const NOW = new Date(2026, 10, 16, 11, 0);

const ORGANISATION = 'Reserva Los Robles';

/**
 * Makes a task, with no progress and no action unless the case gives them.
 *
 * @param task - The task's identifier.
 * @param fields - The fields that the case sets.
 * @returns The task as the core gives it.
 */
export function aTask(task: string, fields: Partial<BackgroundTask>): BackgroundTask {
  return {
    task,
    kind: 'Import',
    organisation: ORGANISATION,
    state: 'Running',
    units_done: null,
    units_total: null,
    time_left: null,
    speed: null,
    days_left_at_limit: null,
    room_on_this_computer: null,
    result: null,
    failure: null,
    kept: null,
    listed_until: null,
    daily_reminder: false,
    waits_for_other_person: false,
    restart_reason: null,
    offered: [],
    ...fields,
  };
}

const IN_FIVE_DAYS = new Date(2026, 10, 21, 10, 0).toISOString();

/**
 * Gives the day a task that ended at a moment leaves the list, seven days later, as the core
 * does for a finished or cancelled task (UC-50 main.2).
 *
 * @param end - When the task ended.
 * @returns The day the task leaves the list, as the core writes it.
 */
export function listedAfter(end: Date): string {
  return new Date(end.getTime() + 7 * 86_400_000).toISOString();
}

/** The main flow of UC-50: an import finished, the model on its card, the upload and a sync. */
export const MAIN_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000001', {
    state: 'Finished',
    units_done: 6,
    units_total: 6,
    result: '6 fotos',
    listed_until: listedAfter(new Date(2026, 10, 16, 10, 52)),
  }),
  aTask('00000000-0000-4000-8000-000000000002', {
    kind: 'Inference',
    units_done: 4,
    units_total: 6,
    time_left: 'PT2S',
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000003', {
    kind: 'Upload',
    units_done: 1,
    units_total: 6,
    time_left: 'PT15M',
    days_left_at_limit: 0.1,
    room_on_this_computer: 55_000_000,
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000004', {
    kind: 'Synchronisation',
    state: 'Finished',
    units_done: 1,
    units_total: 1,
    listed_until: listedAfter(new Date(2026, 10, 16, 10, 40)),
  }),
];

/**
 * UC-50 V1: a cancelled training run, an evaluation that warns, a discarded dataset, a sync and
 * an archive import that keeps its finished cards. The core sends `kept` for every cancelled or
 * stopping task, as the units it had finished, and a time left for every task with units done and
 * a total, whatever its state.
 */
export const CANCEL_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000011', {
    kind: 'Training',
    organisation: 'Grupo de ecología',
    state: 'Failed',
    failure: 'cancelada',
    units_done: 9,
    units_total: 24,
    time_left: 'PT25H',
    kept: '9',
    listed_until: IN_FIVE_DAYS,
  }),
  aTask('00000000-0000-4000-8000-000000000012', {
    kind: 'Evaluation',
    units_done: 6,
    units_total: 10,
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000013', {
    kind: 'DatasetGeneration',
    state: 'Cancelled',
    kept: '0',
    listed_until: IN_FIVE_DAYS,
  }),
  aTask('00000000-0000-4000-8000-000000000014', {
    kind: 'Synchronisation',
    organisation: 'Grupo de ecología',
    units_done: 1,
    units_total: 2,
  }),
  aTask('00000000-0000-4000-8000-000000000015', {
    kind: 'ArchiveImport',
    state: 'Cancelled',
    units_done: 30,
    units_total: 40,
    time_left: 'PT20M',
    kept: '30',
    listed_until: IN_FIVE_DAYS,
  }),
];

/** UC-50 V2 and E2: an export that starts again, one that continues, one that stops safely. */
export const RETRY_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000021', {
    kind: 'Export',
    units_done: 1,
    units_total: 20,
    restart_reason: 'Anonymisation',
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000022', {
    kind: 'Export',
    state: 'Stopping',
    units_done: 11,
    units_total: 20,
    kept: '11',
  }),
];

/**
 * UC-50 E1 and V4: a failed download, an interrupted import, a dismissed upload. Each keeps the
 * time left that the core computed before it stopped.
 */
export const FAILED_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000031', {
    kind: 'Download',
    state: 'Failed',
    failure: 'se cortó la conexión',
    units_done: 40,
    units_total: 120,
    time_left: 'PT2M',
    offered: ['Retry', 'Dismiss'],
  }),
  aTask('00000000-0000-4000-8000-000000000032', {
    state: 'Interrupted',
    units_done: 211,
    units_total: 400,
    time_left: 'PT9M',
    offered: ['Retry', 'Dismiss'],
  }),
  aTask('00000000-0000-4000-8000-000000000033', {
    kind: 'Upload',
    state: 'Cancelled',
    units_done: 2,
    units_total: 6,
    time_left: 'PT40M',
    kept: '2',
    daily_reminder: true,
    offered: ['StartAgain'],
  }),
  aTask('00000000-0000-4000-8000-000000000034', {
    kind: 'Inference',
    state: 'Queued',
    organisation: null,
    waits_for_other_person: true,
  }),
];

/** UC-50 V3: PACHA opened again after a power cut, which two network tasks outlived. */
export const RESTARTED_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000041', {
    state: 'Interrupted',
    units_done: 211,
    units_total: 400,
    offered: ['Retry', 'Dismiss'],
  }),
  aTask('00000000-0000-4000-8000-000000000042', {
    kind: 'Upload',
    units_done: 2,
    units_total: 6,
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000043', {
    kind: 'EpicollectFetch',
    units_done: 1,
    units_total: 2,
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000044', {
    kind: 'Backup',
    state: 'Interrupted',
    offered: ['Retry', 'Dismiss'],
  }),
];

/** UC-50 V5: an upload cancelled with 2 of its 6 photos complete, which she may start again. */
export const CANCELLED_UPLOAD: BackgroundTask = aTask('00000000-0000-4000-8000-000000000051', {
  kind: 'Upload',
  state: 'Cancelled',
  units_done: 2,
  units_total: 6,
  kept: '2',
  daily_reminder: true,
  offered: ['StartAgain'],
});

/** UC-50 E1: a download that failed after PACHA had received 40 of its 120 photos. */
export const FAILED_DOWNLOAD: BackgroundTask = aTask('00000000-0000-4000-8000-000000000061', {
  kind: 'Download',
  state: 'Failed',
  failure: 'se cortó la conexión',
  units_done: 40,
  units_total: 120,
  offered: ['Retry', 'Dismiss'],
});

/** A list whose tasks only wait: a model in the queue and an upload held by the daily limit. */
export const WAITING_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000071', {
    kind: 'Inference',
    state: 'Queued',
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000072', {
    kind: 'Upload',
    state: 'WaitingForDailyLimit',
    units_done: 3,
    units_total: 40,
    offered: ['Cancel'],
  }),
];

/**
 * Makes a notice raised at a time of the fixture's days.
 *
 * @param notice - The notice's identifier.
 * @param text - The notice's text.
 * @param raised - When it was raised.
 * @param read - Whether the person marked it read.
 * @returns The notice as the core gives it.
 */
export function aNotice(notice: string, text: string, raised: Date, read = false): Notice {
  return {
    kind: 'DoubtAnswered',
    reason: null,
    assignment: null,
    field: null,
    notice,
    text,
    read,
    raised_at: raised.toISOString(),
  };
}

/** The notices of UC-51 V2: two unread today, one read yesterday. */
export const NOTICES: readonly Notice[] = [
  aNotice(
    '00000000-0000-4000-8000-000000000101',
    'Las fotos de tu lote ya están en tu computadora',
    new Date(2026, 10, 16, 9, 12),
  ),
  aNotice(
    '00000000-0000-4000-8000-000000000102',
    'El conteo de la secuencia RIV03_R1-0398 se reabrió y necesita más respuestas',
    new Date(2026, 10, 16, 8, 40),
  ),
  aNotice(
    '00000000-0000-4000-8000-000000000103',
    'Respondieron tu duda sobre la secuencia RIV03_R1-0412',
    new Date(2026, 10, 15, 18, 5),
    true,
  ),
];

/**
 * Gives one item of a fixture's list, so a test names it by its place.
 *
 * @param items - The list.
 * @param index - The item's place, from 0.
 * @returns The item.
 * @throws Error when the list holds no item at that place, a fault of the test.
 */
export function nth<T>(items: readonly T[], index: number): T {
  const item = items[index];
  if (item === undefined) {
    throw new Error(`The list holds no item at place ${String(index)}.`);
  }
  return item;
}

/** The coordinator of the notices of UC-10, whom the sign-in fixtures name. */
export const NORA_ID = personId(NORA.person);

/** Invented members whom the notices and the refused acts name by identifier. */
export const TANIA = '5d0c1a7e-2b4f-4c9a-8e61-7f3a9d2b4c18';
export const BRUNO = '9a41f6c3-0d87-4b52-a7e9-1c6f8b3d5e20';

const NAMES: Readonly<Partial<Record<string, string>>> = {
  [TANIA]: 'Tania Rosero',
  [BRUNO]: 'Bruno Salas',
};

/**
 * An invented fingerprint of a computer key, as the core writes one. It is built from parts, so
 * that the secret scanner does not take it for a real key (C22 of D-1066).
 */
export const KEY = ['56b11927', '4c0e8a35'].join('');

/**
 * Makes a notice of a kind whose text is a JSON object or a number, as the core lists them.
 *
 * @param end - The last three digits of the identifier.
 * @param kind - The kind.
 * @param text - What the notice names; an object is written as JSON.
 * @param read - Whether it is marked read.
 * @returns The notice, raised today at 9:10.
 */
export function aKindNotice(
  end: string,
  kind: Notice['kind'],
  text: object | string | null,
  read = false,
): Notice {
  return {
    ...aNotice(`00000000-0000-4000-8000-000000000${end}`, '', new Date(2026, 10, 16, 9, 10), read),
    kind,
    text: typeof text === 'object' && text !== null ? JSON.stringify(text) : text,
  };
}

/** UC-10 V6: a member added a computer. */
export const ADDED = aKindNotice('401', 'ComputerAdded', {
  act: 'register_computer_key',
  person: TANIA,
});

/** UC-10 E12: a restored computer made a new key. */
export const NEW_KEY = aKindNotice('402', 'ComputerAdded', {
  act: 'make_computer_key',
  person: BRUNO,
});

/** UC-10 E15: a file without a valid signature, and a registration that no computer signs. */
export const FORGED_FILE = aKindNotice('403', 'RecordFileRejected', {
  computer_key: KEY,
  folder: 'SharedFolder',
  number: 4,
  path: 'records/4.jsonl',
  reason: 'the signature of the file does not check',
});
export const REFUSED_KEY = aKindNotice('404', 'KeyRegistrationRefused', null);

/** UC-10 E27: the items left in the organisation's shared drive. */
export const ITEMS = aKindNotice('405', 'ItemsRemaining', '100000');

/** UC-10 E9.1: acts kept that a coordinator may count. */
export const KEPT = aKindNotice('406', 'RecordsKeptNotCounted', {
  acts: 3,
  author: TANIA,
  cause: "its author's access had ended when it arrived",
});

/** UC-36 V11: a network drive kept the permission of its other users on the shared folder (D-812). */
export const DRIVE_ACCESS = aKindNotice('440', 'FolderAccess', {
  accesses: [
    {
      account: null,
      audience: 'Anyone',
      folder: 'SharedFolder',
      holder: null,
      granter: null,
      granted_by: null,
      granted_at: null,
      removed: false,
    },
  ],
  sharing_turned_off: [],
  not_shared: [],
});

/** UC-36 main-create.2: the storage refused to share two folders with an expert. */
export const NOT_SHARED = aKindNotice('441', 'FolderAccess', {
  accesses: [],
  sharing_turned_off: [],
  not_shared: [
    { folder: 'SharedFolder', person: BRUNO },
    { folder: 'ThirdFolder', person: BRUNO },
  ],
});

/** UC-36 main-create.2: a shared drive refused to take a new coordinator as a member (D-878). */
export const NOT_IN_DRIVE = aKindNotice('442', 'FolderAccess', {
  accesses: [],
  sharing_turned_off: [],
  not_shared: [{ folder: null, person: BRUNO }],
});

/** The storage client of an organisation on Google Drive, which one on a network drive lacks. */
const CLIENT = {
  storage: 'GoogleDrive',
  client_id: 'bosque.apps.example',
  secret_expiry: null,
  audience: null,
} as const;

/**
 * UC-10 E10: the access check removed one access, which the storage says a member granted the
 * day before, and could not remove another, which an account granted on an unreported day.
 */
export const ACCESS = aKindNotice('407', 'FolderAccess', {
  accesses: [
    {
      account: null,
      audience: 'Account',
      folder: 'CoordinatorsFolder',
      holder: BRUNO,
      granter: TANIA,
      granted_by: null,
      granted_at: new Date(2026, 10, 15, 18, 5).toISOString(),
      removed: true,
    },
    {
      account: null,
      audience: 'Anyone',
      folder: 'SharedFolder',
      holder: null,
      granter: null,
      granted_by: 'alguien@ejemplo.org',
      granted_at: null,
      removed: false,
    },
  ],
  sharing_turned_off: ['SharedFolder'],
});

/** UC-10 E28: no coordinator's computer synchronised for three days. */
export const SILENCE = aKindNotice('408', 'NoCoordinatorSynchronised', {
  last_file_at: '2026-11-13T09:00:00+00:00',
  stopped: ['AccessCheck', 'Witnessing', 'WeeklyBundle'],
});

/** UC-10 E10.1: a member who waits for a role that no coordinator invited. */
export const AWAITING_ROLE = aKindNotice('409', 'MemberAwaitingRole', { members: [TANIA] });

/** UC-15 V6.2: a backup place recorded lost, which two deployments kept their only copy in. */
export const COPIES_LOST = aKindNotice('410', 'ItemsRemaining', { deployments: 2 });

/** The notices of the dialog of the bell, one of each kind that a frame draws. */
export const CARD_NOTICES: readonly Notice[] = [ADDED, FORGED_FILE, ITEMS];

type RefusedAct = components['schemas']['RefusedAct'];

/**
 * Makes one record of a file that does not count.
 *
 * @param number - The file's number.
 * @param reason - Why it does not count.
 * @param author - Its author.
 * @returns The record, whose file arrived today at 9:05.
 */
export function aRefusedAct(
  number: number,
  reason: RefusedAct['reason'],
  author: string = BRUNO,
): RefusedAct {
  return {
    record_file: { computer_key: KEY, folder: 'SharedFolder', number },
    record: '00000000-0000-4000-8000-000000000501',
    author,
    computer_key: KEY,
    reason,
    arrived_at: new Date(2026, 10, 16, 9, 5).toISOString(),
  };
}

/** UC-10 E18 and E23: a file of a revoked key with two records, and an act outside a role. */
export const REFUSED_ACTS: readonly RefusedAct[] = [
  aRefusedAct(7, 'KeyRevoked'),
  aRefusedAct(7, 'KeyRevoked'),
  aRefusedAct(8, 'ActNotAllowed', TANIA),
];

/** What the fake core of a coordinator holds. */
export interface CoordinatorLists {
  readonly notices?: readonly Notice[];
  readonly refused?: readonly RefusedAct[];
  /** Whether the organisation keeps its folders on a network drive, so it has no client (D-812). */
  readonly onDrive?: boolean;
}

/**
 * A fake core that signs a coordinator in, lists her notices and her refused acts, names each
 * person by her identifier and takes every mark of reading.
 *
 * A mark takes no notice off the list, so a test that needs one gone answers the list again.
 */
export class CoordinatorCore extends FakeLocalApi {
  /**
   * @param lists - The notices and the refused acts; none when left out.
   */
  constructor({ notices = [], refused = [], onDrive = false }: CoordinatorLists = {}) {
    super();
    this.answer('/synchronisation/get_storage_client', {
      outcome: 'done',
      answer: onDrive ? null : CLIENT,
    });
    this.answer(SIGNED_IN_PATH, signedIn(NORA));
    this.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [...notices] });
    this.answer('/synchronisation/list_refused_acts', { outcome: 'done', answer: [...refused] });
    this.answer('/desktop_shell/mark_notices_read', { outcome: 'done', answer: undefined });
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const result = super.call(path, input);
    if (path !== '/synchronisation/get_person') {
      return result;
    }
    const { person } = input as OperationInput<'/synchronisation/get_person'>;
    const name = NAMES[person];
    return name === undefined
      ? result
      : Promise.resolve({
          outcome: 'done',
          answer: { full_name: name, display_name: null },
        } as unknown as OperationResult<P>);
  }
}
