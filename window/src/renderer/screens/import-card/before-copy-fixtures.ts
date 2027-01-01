/**
 * Invented stations, deployments and register entries that the tests and stories of the states
 * before the copy share (D-1082).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { done, FOLDER, mainFlowApi, previewOf, resultOf } from './fixtures.ts';

type Schemas = components['schemas'];

/** The station of the folders that the tests give. */
export const HOLLOW_CREEK = '6f0d3c1e-9a47-4b52-8e1d-7c2b5a904f13';

/** The date and time field's value for the card's first photo, on this computer's clock. */
export const FIRST_PHOTO = '2025-03-01T08:14';

/** Two deployments at the station, which is all PACHA knows of its stations. */
export const STATION_DEPLOYMENTS: readonly Schemas['DeploymentSummary'][] = ['1', '2'].map(
  (part) => ({
    camera: null,
    code: `DEP-HC-${part}`,
    deployment: `8b1a6d2f-35c4-4e89-a0d7-19f4c6b2e58${part}`,
    end: '2024-12-01T10:00:00-05:00',
    place: {
      code: 'HC01',
      exact_coordinates: null,
      generalised_position: null,
      habitat: null,
      height: null,
      height_band: null,
      location_name: 'Hollow Creek',
    },
    start: `202${part}-02-10T10:00:00-05:00`,
    state: 'Ingested',
    station: HOLLOW_CREEK,
    trap_nights: null,
  }),
);

// One entry of the field register at the station.
function entry(id: string, action: Schemas['VisitAction'], day: string): Schemas['EntryOffer'] {
  return {
    action,
    camera_label: 'CAM 7',
    entry: id,
    moment: `${day}T10:00:00-05:00`,
    registered: false,
    station_label: 'Hollow Creek',
  };
}

/** The four entries of the proposed deployment (UC-14 V11.1). */
export const CARD_ENTRIES: readonly Schemas['EntryOffer'][] = [
  entry('placed', 'placement', '2025-02-27'),
  entry('revised-march', 'revision', '2025-03-28'),
  entry('revised-may', 'revision', '2025-05-07'),
  entry('retrieved-july', 'retrieval', '2025-07-02'),
];

/** The station's unregistered entries, one of them outside the proposal (UC-14 V11.2). */
export const UNREGISTERED_ENTRIES: readonly Schemas['EntryOffer'][] = [
  ...CARD_ENTRIES,
  entry('retrieved-august', 'retrieval', '2025-08-04'),
];

/** The refusal that the core answers, with its status and body. */
export function refusal<P extends OperationPath>(
  status: number,
  body: unknown,
): OperationResult<P> {
  return { outcome: CallOutcome.Refused, refusal: { status, body } } as OperationResult<P>;
}

/** The refusal of a card that no visit took out, which the core answers with 404. */
export const NO_VISIT = refusal<'/media/get_card_import_preview'>(404, {
  exception: 'UnknownIdentifier',
});

/** The refusal of a folder that nothing on this computer can read. */
export const UNREADABLE = refusal<'/media/get_card_import_preview'>(422, {
  problems: [{ message: 'the folder cannot be read; get_card_reading_problem gives the reason' }],
});

/** The sizes of a card that would leave less than the minimum free (UC-14 E8). */
export const NO_ROOM: Schemas['FreeSpaceCheck'] = {
  card_size: 58_400_000_000,
  free_space: 21_700_000_000,
  minimum_free: 2 ** 31,
};

// Answers a query anew once the screen makes an act, as the core does after it saves the act.
function changesAfter<P extends OperationPath>(
  api: FakeLocalApi,
  act: OperationPath,
  query: P,
  answer: OperationResult<P>,
): FakeLocalApi {
  const call = api.call.bind(api);
  api.call = <Q extends OperationPath>(path: Q, input: OperationInput<Q>) => {
    if (path === act) {
      api.answer(query, answer);
    }
    return call(path, input);
  };
  return api;
}

/** A card whose every file PACHA already holds (UC-14 V2). */
export function alreadyImportedApi(): FakeLocalApi {
  return mainFlowApi(previewOf({ files_already_imported: 2412 }))
    .answer('/media/count_files_already_imported', done(2412))
    .answer('/media/get_card_import_result', done(resultOf()));
}

/** A card whose visits are not in PACHA yet, at a station that the folder names (UC-14 V11). */
export function missingVisitsApi(): FakeLocalApi {
  const api = mainFlowApi()
    .answer('/media/get_folder_station', done({ folder_name: 'ST03_R4', station: HOLLOW_CREEK }))
    .answer('/media/get_card_import_preview', NO_VISIT)
    .answer('/field_register/list_deployments', done(STATION_DEPLOYMENTS))
    .answer('/field_register/list_card_entries', done(CARD_ENTRIES))
    .answer('/field_register/list_unregistered_entries', done(UNREGISTERED_ENTRIES))
    .answer('/field_register/register_deployment_from_entries', done(undefined));
  return changesAfter(
    api,
    '/field_register/register_deployment_from_entries',
    '/media/get_card_import_preview',
    done(previewOf()),
  );
}

/** A card that no reader reads, while no storage answers for its folder (UC-14 E18). */
export function unreadableCardApi(): FakeLocalApi {
  return mainFlowApi()
    .answer('/media/get_card_import_preview', UNREADABLE)
    .answer('/media/get_storage_problem', refusal(501, {}))
    .answer('/media/get_card_reading_problem', done({ card_folder: FOLDER, reason: 'unreadable' }));
}

/** A folder that its storage refuses (UC-14 E14). */
export function refusedStorageApi(): FakeLocalApi {
  return unreadableCardApi().answer('/media/get_storage_problem', done('FoldersNotShared'));
}
