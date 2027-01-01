/**
 * Invented cards for the stories and the tests of the import screen.
 *
 * Every station, person and file is invented (D-1082); the figures follow the scenarios of
 * UC-14, such as a card of 2 412 files that makes 702 sequences at 30 seconds.
 */

import type { components } from '../../../shared/api/schema.ts';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { personId } from '../../api/current-person.tsx';
import type { ShellList } from '../../../shared/api/shell-lists.ts';

type Schemas = components['schemas'];

/** The invented coordinator who imports the cards. */
export const COORDINATOR = personId('0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90');

/** The folder of the invented card. */
export const FOLDER = 'E:\\DCIM\\ST03_R4';

/** The folder of a camera's first card, whose name matches no station. */
export const UNMATCHED_FOLDER = 'E:\\DCIM\\CAM22_R1';

/** The station that the folder of the invented card names. */
export const ST03_STATION = '1f0c2b3a-4d5e-4f60-8a9b-0c1d2e3f4a5b';
/** Another station of the organisation, whose code sorts before ST10. */
export const ST9_STATION = '2a1d3c4b-5e6f-4071-9bac-1d2e3f4a5b6c';
/** A third station of the organisation. */
export const ST10_STATION = '3b2e4d5c-6f70-4182-acbd-2e3f4a5b6c7d';

// One row of list_deployments at a station; the screen reads the station and its place alone.
function deploymentAt(
  deployment: string,
  station: string,
  code: string,
  locationName: string | null,
): Schemas['DeploymentSummary'] {
  return {
    deployment,
    code: null,
    camera: null,
    station,
    place: {
      code,
      location_name: locationName,
      habitat: null,
      height: null,
      height_band: null,
      exact_coordinates: null,
      generalised_position: null,
    },
    start: '2025-03-03T09:00:00-05:00',
    end: null,
    state: 'Active',
    trap_nights: null,
  };
}

/**
 * The deployments of three stations, out of their code's order. ST9 holds two deployments, and
 * ST03 names no location.
 */
export const STATION_DEPLOYMENTS: readonly Schemas['DeploymentSummary'][] = [
  deploymentAt('d0000000-0000-4000-8000-000000000001', ST10_STATION, 'ST10', 'Quebrada honda'),
  deploymentAt('d0000000-0000-4000-8000-000000000002', ST9_STATION, 'ST9', 'Sendero del mirador'),
  deploymentAt('d0000000-0000-4000-8000-000000000003', ST9_STATION, 'ST9', 'Sendero del mirador'),
  deploymentAt('d0000000-0000-4000-8000-000000000004', ST03_STATION, 'ST03', null),
];

/** The retrieval that ended the invented deployment on 31 oct 2025, the card's last photo. */
export const RETRIEVAL: Schemas['CardVisit'] = {
  visit: '6a1c3f0e-2b4d-4e8f-8a7b-1c9d0e2f3a4b',
  deployment: '9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b',
  camera: '3c4d5e6f-7a8b-4c9d-8e0f-1a2b3c4d5e6f',
  station: 'ST03',
  action: 'retrieval',
  deployment_state: 'Active',
  moment: '2025-10-31T10:02:00-05:00',
};

/**
 * A revision of the same deployment on 26 sep 2025. It came after the card's first photo of
 * 2 sep 2025, so the core finds it first, as frame 791:106029 shows a revision found (D-683).
 */
export const FOUND_REVISION: Schemas['CardVisit'] = {
  ...RETRIEVAL,
  visit: '7b2d4f1a-3c5e-4f9a-9b8c-2d0e1f3a4b5c',
  action: 'revision',
  moment: '2025-09-26T11:40:00-05:00',
};

/** A revision of the station's next deployment, which also took a card out. */
export const NEXT_REVISION: Schemas['CardVisit'] = {
  ...RETRIEVAL,
  visit: '8c3e5a2b-4d6f-4a0b-8c9d-3e1f2a4b5c6d',
  deployment: '0f1e2d3c-4b5a-4f6e-9d8c-7b6a5f4e3d2c',
  action: 'revision',
  moment: '2025-12-05T08:20:00-05:00',
};

// The counts of a card at each interval: a staircase whose widest flat stretch runs from 45 s
// to 149 s at 641 sequences, where PACHA suggests 60 s.
const CHART: readonly [number, number][] = [
  [5, 1284],
  [7, 1180],
  [10, 1050],
  [15, 941],
  [20, 880],
  [25, 780],
  [30, 702],
  [40, 655],
  [45, 641],
  [60, 641],
  [90, 641],
  [149, 641],
  [200, 615],
  [300, 598],
];

/**
 * Gives the preview of the invented card, with the fields a test changes.
 *
 * @param changes - The fields that differ from the main flow.
 * @returns The preview.
 */
export function previewOf(
  changes: Partial<Schemas['CardImportPreview']> = {},
): Schemas['CardImportPreview'] {
  return {
    card_label: FOLDER,
    visit: RETRIEVAL,
    other_visit_candidates: [],
    file_count: 2412,
    total_size: 14_200_000_000,
    span: { first: '2025-09-02T08:14:00-05:00', last: '2025-10-31T10:02:00-05:00' },
    carries_gps: true,
    files_outside_period: 0,
    files_already_imported: 0,
    clock_errors_on_arrival: [],
    grouping_interval: 'PT30S',
    sequence_count: 702,
    suggested_interval: 'PT60S',
    interval_chart: CHART.map(([seconds, sequence_count]) => ({
      grouping_interval: `PT${String(seconds)}S`,
      sequence_count,
    })),
    camera_proposal: null,
    metadata_warnings: [],
    ...changes,
  };
}

/**
 * Gives the preview of a card that PACHA attaches to the revision of 26 sep 2025, while the
 * card left at the retrieval of 31 oct (UC-14 main.3).
 *
 * The other candidates are those the core lists: every visit after the card's first photo that
 * took a card out, the earliest first, and never a placement (D-683).
 *
 * @param changes - The fields that differ from this preview.
 * @returns The preview.
 */
export function anotherVisitPreview(
  changes: Partial<Schemas['CardImportPreview']> = {},
): Schemas['CardImportPreview'] {
  return previewOf({
    visit: FOUND_REVISION,
    other_visit_candidates: [RETRIEVAL, NEXT_REVISION],
    ...changes,
  });
}

/** The clock check of a card whose times hold no jump. */
export const STEADY_CLOCK: Schemas['ClockCheck'] = {
  jumps: [],
  control_photo_offers: [],
  clock_errors_on_arrival: [],
};

/** The clock check of a card whose clock went back to its factory date (UC-14 E4). */
export const FAILED_CLOCK: Schemas['ClockCheck'] = {
  jumps: [
    { file_count: 1210, first_time_after_jump: '2019-01-01T00:00:00-05:00', leaves_period: true },
  ],
  control_photo_offers: [
    {
      control_photo: 'E:\\DCIM\\ST03_R4\\05050001.JPG',
      source: 'VisitEntry',
      time_shown: '2026-05-05T09:58:00-05:00',
      visit: RETRIEVAL.visit,
    },
    {
      control_photo: 'E:\\DCIM\\ST03_R4\\02150771.JPG',
      source: 'PickedFromCard',
      time_shown: '2019-02-15T22:40:00-05:00',
      visit: null,
    },
  ],
  clock_errors_on_arrival: [],
};

/** The files outside the deployment's period, with confirmed times (UC-14 E2). */
export const OUTSIDE_FILES: readonly Schemas['FileView'][] = [
  {
    file: 'E:\\DCIM\\ST03_R4\\01100001.JPG',
    file_name: '01100001.JPG',
    problem: 'OutsideDeploymentPeriod',
    size_bytes: 4_200_000,
    time: '2026-01-10T16:20:00-05:00',
  },
  {
    file: 'E:\\DCIM\\ST03_R4\\01110002.JPG',
    file_name: '01110002.JPG',
    problem: 'OutsideDeploymentPeriod',
    size_bytes: 4_100_000,
    time: '2026-01-11T07:45:00-05:00',
  },
];

// One file of the invented card, as the core lists the files it sets apart.
function fileOf(
  name: string,
  problem: Schemas['FileProblem'] | null,
  time: string | null,
  bytes = 4_000_000,
): Schemas['FileView'] {
  return { file: `${FOLDER}\\${name}`, file_name: name, problem, size_bytes: bytes, time };
}

/** Six files that carry no time in their metadata (UC-14 E5). */
export const WITHOUT_TIME_FILES: readonly Schemas['FileView'][] = Array.from(
  { length: 6 },
  (_, index) => fileOf(`0915000${String(index + 1)}.JPG`, 'NoReadableTime', null),
);

/** 212 files that carry the serial number of the station's second camera (UC-14 E7). */
export const OTHER_CAMERA_FILES: readonly Schemas['FileView'][] = Array.from(
  { length: 212 },
  (_, index) =>
    fileOf(
      `IMG_${String(index + 1).padStart(4, '0')}.JPG`,
      'FromAnotherCamera',
      '2025-09-14T06:10:00-05:00',
    ),
);

/** A revision of the deployment of the station's second camera, which also took a card out. */
export const SECOND_CAMERA_REVISION: Schemas['CardVisit'] = {
  ...FOUND_REVISION,
  visit: '9d4f6b3c-5e7a-4b1c-9d0e-4f2a3b5c6d7e',
  deployment: '1a2b3c4d-5e6f-4a7b-9c8d-0e1f2a3b4c5d',
  camera: '6f7a8b9c-0d1e-4f2a-8b3c-4d5e6f7a8b9c',
};

/** Two files that share one name after the camera restarted its numbering (UC-14 E10). */
export const SAME_NAME_FILES: readonly Schemas['SameNameFiles'][] = [
  {
    file_name: '06120001.JPG',
    files: [
      fileOf('06120001.JPG', null, '2025-09-03T07:12:00-05:00', 4_310_000),
      {
        ...fileOf('06120001.JPG', null, '2025-10-02T18:40:00-05:00', 4_020_000),
        file: `${FOLDER}\\100MEDIA\\06120001.JPG`,
      },
    ],
  },
];

/** 120 files that PACHA already holds under another deployment (UC-14 E11). */
export const IN_OTHER_DEPLOYMENT: readonly Schemas['FileInOtherDeployment'][] = Array.from(
  { length: 120 },
  (_, index) => ({
    file: fileOf(`0920${String(index).padStart(4, '0')}.JPG`, null, '2025-09-20T09:00:00-05:00'),
    deployment: '2b3c4d5e-6f7a-4b8c-9d0e-1f2a3b4c5d6f',
    code: 'ST04',
    survey_name: 'Campaña de prueba 2026',
  }),
);

/** A file that an earlier import of this card recorded under its own deployment (UC-14 V1). */
export const RECORDED_HERE: readonly Schemas['FileInOtherDeployment'][] = [
  {
    file: fileOf('09190001.JPG', null, '2025-09-19T09:00:00-05:00'),
    deployment: RETRIEVAL.deployment,
    code: 'ST03',
    survey_name: 'Campaña de prueba 2026',
  },
];

/** 1 200 files that the same coordinator recorded from another computer (UC-14 E16). */
export const RECORDED_ELSEWHERE: readonly Schemas['FileAlreadyRecorded'][] = Array.from(
  { length: 1200 },
  (_, index) => ({
    file: `${FOLDER}\\0902${String(index).padStart(4, '0')}.JPG`,
    imported_by: COORDINATOR,
    imported_at: `2025-11-04T10:${String(2 + Math.floor((index * 13) / 1199)).padStart(2, '0')}:00-05:00`,
  }),
);

/** The arrival photo of the found revision, five hours behind its visit (UC-14 E19). */
export const ARRIVAL_QUESTION: Schemas['ArrivalPhotoQuestion'] = {
  visit: FOUND_REVISION.visit,
  arrival_photo: `${FOLDER}\\09260412.JPG`,
  camera_time: '2025-09-26T06:40:00-05:00',
  visit_time: FOUND_REVISION.moment,
};

/** The invented deployment, deleted from another computer during the import (UC-14 E17). */
export const DELETED_DEPLOYMENT: Schemas['DeploymentStatus'] = {
  deployment: RETRIEVAL.deployment,
  code: 'ST03',
  camera: RETRIEVAL.camera,
  deleted: true,
  start: '2025-09-01T08:00:00-05:00',
  end: '2025-10-31T10:02:00-05:00',
  state: 'Active',
};

/**
 * Gives the result of the invented card's import, with the fields a test changes.
 *
 * @param changes - The fields that differ from a finished import.
 * @returns The result.
 */
export function resultOf(
  changes: Partial<Schemas['CardImportResult']> = {},
): Schemas['CardImportResult'] {
  return {
    card: '5b6c7d8e-9f0a-4b1c-8d2e-3f4a5b6c7d8e',
    visit: { ...RETRIEVAL, deployment_state: 'Ingested' },
    media_recorded: 2412,
    media_copied: 2412,
    sequence_count: 702,
    deployment_state: 'Ingested',
    night_share: 0.38,
    unverified_files: [],
    missing_files: [],
    unreadable_videos: [],
    files_left_out: [],
    timestamp_issues: [],
    replaced_files: 0,
    added_files: 0,
    classification: {
      task: '7d8e9f0a-1b2c-4d3e-8f4a-5b6c7d8e9f0a',
      sequence_count: 702,
      models: [
        {
          job: '1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d',
          model: '2b3c4d5e-6f7a-4b8c-9d0e-1f2a3b4c5d6e',
          name: 'Detector público v6',
          untested: false,
        },
        {
          job: '3c4d5e6f-7a8b-4c9d-0e1f-2a3b4c5d6e7f',
          model: '4d5e6f7a-8b9c-4d0e-1f2a-3b4c5d6e7f8a',
          name: 'Modelo de especies v3',
          untested: true,
        },
      ],
    },
    import_task: '8e9f0a1b-2c3d-4e4f-9a5b-6c7d8e9f0a1b',
    ...changes,
  };
}

/** A copy cut after 1 206 of 2 136 files arrived (UC-14 E3; the split is invented). */
export const CUT_RESULT = resultOf({
  media_recorded: 1206,
  media_copied: 1150,
  sequence_count: 0,
  deployment_state: 'Active',
  unverified_files: Array.from({ length: 56 }, (_, index) => ({
    file: `E:\\DCIM\\ST03_R4\\U${String(index)}.JPG`,
    file_name: `U${String(index)}.JPG`,
    problem: null,
    size_bytes: 4_000_000,
    time: null,
  })),
  missing_files: Array.from({ length: 930 }, (_, index) => ({
    file: `E:\\DCIM\\ST03_R4\\M${String(index)}.JPG`,
    file_name: `M${String(index)}.JPG`,
    problem: null,
    size_bytes: 4_000_000,
    time: null,
  })),
});

/**
 * Gives the background task of the invented card's import in one state (UC-50).
 *
 * @param state - The task's state.
 * @returns The task, as get_background_task answers it.
 */
export function importTaskOf(state: Schemas['TaskState']): Schemas['BackgroundTask'] {
  return {
    task: resultOf().import_task,
    kind: 'Import',
    state,
    daily_reminder: false,
    days_left_at_limit: null,
    failure: null,
    kept: null,
    listed_until: null,
    offered: [],
    organisation: null,
    restart_reason: null,
    result: null,
    room_on_this_computer: null,
    speed: null,
    time_left: null,
    units_done: null,
    units_total: null,
    waits_for_other_person: false,
  };
}

/** The answer of an operation that succeeded. */
export function done<P extends OperationPath>(answer: unknown): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer } as OperationResult<P>;
}

/** Two files whose copy failed its check and five never copied (UC-14 V1.1). */
export const FILES_TO_COPY: readonly Schemas['FileToCopy'][] = Array.from(
  { length: 7 },
  (_, index) => ({
    file: fileOf(`0600000${String(index + 1)}.JPG`, null, '2025-09-04T07:00:00-05:00'),
    problem: index < 2 ? 'FailedCheck' : 'NeverCopied',
  }),
);

/** The invented annotator whose answers a changed sequence carries. */
export const AUTHOR = '9c8d7e6f-5a4b-4c3d-8e2f-1a0b9c8d7e6f';

/** Two sequences that gained photos, one of them answered, and a new one (UC-14 V1.4). */
export const CHANGED_SEQUENCES: readonly Schemas['ChangedSequence'][] = [
  {
    sequence: '11111111-1111-4111-8111-111111111111',
    gained_or_changed_photos: true,
    is_new: false,
    carries_answers: true,
    authors: [AUTHOR],
  },
  {
    sequence: '22222222-2222-4222-8222-222222222222',
    gained_or_changed_photos: true,
    is_new: false,
    carries_answers: false,
    authors: [],
  },
  {
    sequence: '33333333-3333-4333-8333-333333333333',
    gained_or_changed_photos: true,
    is_new: true,
    carries_answers: false,
    authors: [],
  },
];

/** What a repeated import of the invented card created: 37 files replaced and 12 added. */
export const REPEATED_RESULT = resultOf({ replaced_files: 37, added_files: 12 });

/** The models' proposals for the invented card: none counts by itself (UC-14 V13). */
export const MODEL_RESULT: Schemas['CardModelResult'] = {
  labelled_sequences: [],
  listed_apart: [
    {
      sequence: '11111111-1111-4111-8111-111111111111',
      model: resultOf().classification.models[1]?.model ?? '',
      scientific_name: 'Tapirus pinchaque',
      probability: 0.92,
    },
  ].map((label) => ({ ...label, automated: false })),
  detector_found_nothing: [
    '44444444-4444-4444-8444-444444444444',
    '55555555-5555-4555-8555-555555555555',
  ],
  without_result: ['66666666-6666-4666-8666-666666666666'],
};

/**
 * Gives a fake core that answers the main flow of the invented card.
 *
 * @param preview - The preview it answers.
 * @param clock - The clock check it answers.
 * @returns The fake, whose answers a test or a story may change.
 */
export function mainFlowApi(
  preview: Schemas['CardImportPreview'] = previewOf(),
  clock: Schemas['ClockCheck'] = STEADY_CLOCK,
): FakeLocalApi {
  return new FakeLocalApi()
    .answer('/media/get_folder_station', done({ station: ST03_STATION, folder_name: 'ST03' }))
    .answer('/field_register/list_deployments', done(STATION_DEPLOYMENTS))
    .answer('/media/save_folder_mapping', done(undefined))
    .answer('/media/get_card_import_preview', done(preview))
    .answer('/media/get_clock_check', done(clock))
    .answer('/media/list_files_outside_period', done(OUTSIDE_FILES))
    .answer('/media/import_card', done(undefined))
    .answer('/media/get_card_import_result', done(resultOf()))
    .answer('/desktop_shell/get_background_task', done(importTaskOf('Running')))
    .answer('/desktop_shell/cancel_task', done(undefined))
    .answer('/media/list_files_without_time', done([]))
    .answer('/media/list_files_of_other_camera', done([]))
    .answer('/media/list_same_name_files', done([]))
    .answer('/media/list_files_in_other_deployment', done([]))
    .answer('/media/list_files_to_copy_again', done([]))
    .answer('/media/list_files_recorded_by_other_import', done([]))
    .answer('/media/get_arrival_photo_question', done(ARRIVAL_QUESTION))
    .answer('/field_register/get_deployment_status', done(DELETED_DEPLOYMENT))
    .answer('/field_register/restore_deployment', done(undefined))
    .answer('/media/list_files_to_copy_again', done(FILES_TO_COPY))
    .answer('/media/list_changed_sequences', done(CHANGED_SEQUENCES))
    .answer('/models/get_card_model_result', done(MODEL_RESULT))
    .answer(
      '/synchronisation/get_person',
      done({ display_name: 'Nadia', full_name: 'Nadia Vera' }),
    );
}

/**
 * Gives a fake core for a card folder whose name matches no station, so the screen asks for its
 * station (UC-14 main.1).
 *
 * @returns The fake, which answers the folder's station with none and then the main flow.
 */
export function mappingApi(): FakeLocalApi {
  return mainFlowApi().answer(
    '/media/get_folder_station',
    done({ station: null, folder_name: 'CAM22' }),
  );
}

/**
 * A core that holds one operation's answer until the test lets it end, as a long copy does.
 *
 * The fake answers every other operation at once, so a story shows the copy under way, or the
 * save of the folder's station.
 */
export class HoldingLocalApi implements LocalApi {
  readonly #fake: FakeLocalApi;
  readonly #held: (() => void)[] = [];
  readonly #heldPath: OperationPath;

  /**
   * Wraps a fake core.
   *
   * @param fake - The fake that answers every operation.
   * @param heldPath - The operation whose answer waits for release.
   */
  constructor(fake: FakeLocalApi, heldPath: OperationPath = '/media/import_card') {
    this.#fake = fake;
    this.#heldPath = heldPath;
  }

  /** The fake behind the held operation. */
  get fake(): FakeLocalApi {
    return this.#fake;
  }

  /**
   * Calls the fake, holding the answer of the held operation until release.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The fake's answer.
   */
  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const answer = this.#fake.call(path, input);
    if (path !== this.#heldPath) {
      return answer;
    }
    return new Promise((resolve) => {
      this.#held.push(() => {
        resolve(answer);
      });
    });
  }

  /**
   * Listens to the changed lists of the fake.
   *
   * @param listener - Receives each changed list.
   * @returns A function that stops the listening.
   */
  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.#fake.onListChanged(listener);
  }

  /** Lets every held call end. */
  release(): void {
    for (const resolve of this.#held.splice(0)) {
      resolve();
    }
  }
}
