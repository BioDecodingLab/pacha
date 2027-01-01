/**
 * A fake core for the views of «Tarjetas y medios» beyond the import of one card: an invented
 * card of station ST03 with its imports, a move, an archive and one blank (D-1082).
 *
 * The fake answers list_sequence_media by the sequence asked, so a view that mixes two sequences
 * shows it.
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationAnswer,
  type OperationInput,
  type OperationPath,
  type OperationRefusal,
  type OperationResult,
} from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { outcomeOf } from '../review-field/fixtures.ts';

type Schemas = components['schemas'];

/** The survey of the card. */
export const SURVEY = '5f0f3d6e-6d0a-4a8e-8a53-0c3a2f0e1a11';
/** Station ST03, whose deployment holds the card. */
export const STATION = 'a1a1a1a1-0000-4000-8000-000000000003';
/** Station ST06, where a move goes. */
export const OTHER_STATION = 'a1a1a1a1-0000-4000-8000-000000000006';
/** The deployment that holds the card. */
export const HOLDER = 'b2b2b2b2-0000-4000-8000-000000000003';
/** The deployment a move goes to. */
export const TARGET = 'b2b2b2b2-0000-4000-8000-000000000006';
/** Station ST07, which is new to PACHA and has no deployment. */
export const NEW_STATION = 'a1a1a1a1-0000-4000-8000-000000000007';
/** The visit of the card that the archive's result brings. */
export const VISIT = 'f6f6f6f6-0000-4000-8000-000000000001';
/** The card. */
export const CARD = 'c3c3c3c3-0000-4000-8000-000000000001';
/** The sequences of the card. */
export const SEQUENCES = [
  'd4d4d4d4-0000-4000-8000-000000000001',
  'd4d4d4d4-0000-4000-8000-000000000002',
] as const;
/** The value of the species field that marks a blank. */
export const BLANK_VALUE = 'e5e5e5e5-0000-4000-8000-000000000001';
/** A species of the list. */
export const SPECIES_VALUE = 'e5e5e5e5-0000-4000-8000-000000000002';

// A green rectangle of 16 by 12 pixels, so every picture loads and draws the same.
const PICTURE =
  'iVBORw0KGgoAAAANSUhEUgAAABAAAAAMCAIAAADkharWAAAAFUlEQVR4nGNIqIohCTGMahjVgB0BABfx6IHMNm1yAAAAAElFTkSuQmCC';

/**
 * Gives a result in which the core answered.
 *
 * @param answer - The answer.
 * @returns The result.
 */
export function done<P extends OperationPath>(answer: OperationAnswer<P>): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer };
}

/**
 * Gives a result in which the core refused.
 *
 * @param status - The HTTP status.
 * @returns The result.
 */
export function refused<P extends OperationPath>(status: number): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body: {} } as OperationRefusal<P>,
  };
}

/**
 * Makes one medium of a sequence.
 *
 * @param medium - Its identifier.
 * @param time - Its camera time, with the deployment's offset.
 * @param more - What else differs from a photo on this computer.
 * @returns The medium.
 */
export function mediumOf(
  medium: string,
  time: string | null,
  more: Partial<Schemas['MediaSummary']> = {},
): Schemas['MediaSummary'] {
  return { medium, taken_at: time, kind: 'still', duration: null, status: null, ...more };
}

/** The media of the two sequences: two photos of one burst, then a photo and a clip. */
export const MEDIA: Readonly<Record<string, readonly Schemas['MediaSummary'][]>> = {
  [SEQUENCES[0]]: [
    mediumOf('m-1', '2025-09-20T14:12:18-05:00'),
    mediumOf('m-2', '2025-09-20T14:12:18-05:00'),
  ],
  [SEQUENCES[1]]: [
    mediumOf('m-3', '2025-09-23T18:48:02-05:00'),
    mediumOf('m-4', '2025-09-23T18:48:05-05:00', { kind: 'clip', duration: 'PT15S' }),
  ],
};

function deploymentOf(
  deployment: string,
  station: string,
  code: string,
  start: string,
  end: string | null,
): Schemas['DeploymentSummary'] {
  return {
    deployment,
    station,
    code,
    start,
    end,
    state: 'Ingested',
    camera: null,
    trap_nights: null,
    place: {
      code,
      exact_coordinates: null,
      generalised_position: null,
      habitat: null,
      height: null,
      height_band: null,
      location_name: null,
    },
  };
}

/** The deployments: ST03, which holds the card, and ST06. */
export const DEPLOYMENTS = [
  deploymentOf(HOLDER, STATION, 'ST03', '2025-05-13T10:00:00-05:00', '2025-10-04T10:00:00-05:00'),
  deploymentOf(TARGET, OTHER_STATION, 'ST06', '2025-05-14T10:00:00-05:00', null),
];

/** The card as the list of imports gives it. */
export const IMPORTED: Schemas['ImportedCard'] = {
  card: CARD,
  computer: 'a-computer',
  deployment: HOLDER,
  imported_at: '2025-10-14T09:30:00-05:00',
  imported_by: 'a-person',
  media_unverified: 0,
  model_run: null,
  period_start: '2025-09-20',
  period_end: '2025-09-23',
  sequences: 2,
};

/** The sequences of the card. */
export const CARD_SEQUENCES: readonly Schemas['SequenceSummary'][] = [
  {
    sequence: SEQUENCES[0],
    media_count: 2,
    start: '2025-09-20T14:12:18-05:00',
    end: '2025-09-20T14:12:18-05:00',
  },
  {
    sequence: SEQUENCES[1],
    media_count: 2,
    start: '2025-09-23T18:48:02-05:00',
    end: '2025-09-23T18:48:05-05:00',
  },
];

/** What a move of the whole card to ST06 makes. */
export const MOVE_RESULT: Schemas['MediaMoveResult'] = {
  moved_media: 4,
  // The visit of ST06 that took the card out, as the core names it.
  card_moved_to: 'e5e5e5e5-0000-4000-8000-000000000006',
  target_station_protected: true,
  source: {
    deployment: HOLDER,
    media_count: 0,
    sequence_count: 0,
    night_share: 0,
    state: 'Ended',
  },
  target: {
    deployment: TARGET,
    media_count: 9,
    sequence_count: 5,
    night_share: 0.4,
    state: 'Ingested',
  },
  marked_dataset_versions: [
    { dataset_version: 'v-1', evaluations: ['ev-1'], media_now_elsewhere: ['m-1', 'm-2'] },
  ],
};

function archiveCard(label: string, files: number, visit = VISIT): Schemas['ArchiveCard'] {
  return {
    card_label: label,
    folder: `D:\\Monitoreo 2025\\${label}`,
    file_count: files,
    first_photo_time: '2025-03-04T08:00:00-05:00',
    size: 1_000_000,
    visit,
    waiting_reason: null,
  };
}

/** A proposal with one registered deployment, one new station and two folders unmatched. */
export const PROPOSAL: Schemas['ArchiveProposal'] = {
  registered_deployments: [
    {
      key: HOLDER,
      deployment: HOLDER,
      station: STATION,
      survey_name: 'Monitoreo 2025',
      proposed_survey: null,
      cards: [
        archiveCard('ST03_R1', 120, 'f6f6f6f6-0000-4000-8000-000000000003'),
        archiveCard('ST03_R2', 80),
      ],
    },
  ],
  new_deployments: [
    {
      key: NEW_STATION,
      deployment: null,
      station: NEW_STATION,
      survey_name: 'Monitoreo 2025',
      proposed_survey: null,
      cards: [archiveCard('ST07_R1', 60)],
    },
  ],
  cards_without_visit: [archiveCard('ST03_R9', 12)],
  unmatched_folders: ['CAM22_R1'],
  // The core's limit is 750 GB of 2^30 bytes a day.
  estimate: { daily_limit: 805_306_368_000, minimum_days: 2, total_size: 1_500_000_000_000 },
};

/** The result of an archive with one card that waits for her. */
export const ARCHIVE_RESULT: Schemas['ArchiveImportResult'] = {
  task: '9a9a9a9a-0000-4000-8000-000000000001',
  discarded_card: null,
  removed_files: 0,
  waiting_cards: [{ card_label: 'ST03_R2', reason: 'ClockFailed' }],
  imported_cards: [
    {
      card: CARD,
      import_task: '9a9a9a9a-0000-4000-8000-000000000001',
      media_recorded: 200,
      media_copied: 200,
      added_files: 0,
      replaced_files: 0,
      sequence_count: 50,
      night_share: 0.4,
      deployment_state: 'Ingested',
      files_left_out: [],
      missing_files: [],
      unverified_files: [],
      unreadable_videos: [],
      timestamp_issues: [],
      classification: { models: [], sequence_count: 50, task: 't' },
      visit: {
        visit: VISIT,
        action: 'retrieval',
        camera: 'a-camera',
        deployment: HOLDER,
        deployment_state: 'Ingested',
        moment: '2025-10-04T10:00:00-05:00',
        station: 'ST03',
      },
    },
  ],
};

/** The species field, whose blank value carries the Camtrap DP term «blank». */
export const SPECIES_FIELD: Schemas['ObservationFieldView'] = {
  field: '7b7b7b7b-0000-4000-8000-000000000001',
  name: 'Especie',
  name_translations: [],
  kind: 'species',
  answer_granularity: null,
  depends_on: [],
  description: null,
  fixed: true,
  hidden: false,
  range: null,
  readers: null,
  retired: false,
  several_values: false,
  tolerance: null,
  unit: null,
  values: [
    valueOf(BLANK_VALUE, 'Vacía', 'blank', null),
    valueOf(SPECIES_VALUE, 'Venado colorado', null, 'Mazama rufina'),
  ],
};

function valueOf(
  value: string,
  name: string,
  term: string | null,
  scientific: string | null,
): Schemas['FieldValueView'] {
  return {
    value,
    name,
    name_translations: [],
    camtrap_term: term,
    scientific_name: scientific,
    answers: 0,
    definitions: [],
    earlier_names: [],
    shown_first: true,
    identified_individually: false,
    status: 'Current',
  };
}

/** A blank that the detector's animal at 41 % disputes (UC-16 V7). */
export const BLANK: Schemas['BlankUnderSweep'] = {
  field: '8c8c8c8c-0000-4000-8000-000000000001',
  sequence: SEQUENCES[0],
  place: {
    station: 'ST03',
    date: '2025-09-20',
    time: '14:12:18',
    height_band: { from_metres: 2500, to_metres: 3000 },
  },
  media: [mediumOf('m-1', '2025-09-20T14:12:18-05:00')],
  overridden_proposals: [
    {
      media: 'm-1',
      probability: 0.41,
      box: {
        media: 'm-1',
        bbox_x: 0.05,
        bbox_y: 0.3,
        bbox_width: 0.3,
        bbox_height: 0.4,
        origin: 'ProposedByDetector',
      },
    },
  ],
};

/**
 * The fake core of the views, which answers by its input where the core does: the media of the
 * sequence asked, a move of as many media as it received, and the code of the folder asked.
 */
export class CardsCore extends FakeLocalApi {
  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const answered = super.call(path, input);
    if (path === '/media/list_sequence_media') {
      const { sequence } = input as OperationInput<'/media/list_sequence_media'>;
      return Promise.resolve(
        done<P>([...(MEDIA[sequence] ?? [])] as unknown as OperationAnswer<P>),
      );
    }
    if (path === '/media/get_media_move_result') {
      const { media } = input as OperationInput<'/media/get_media_move_result'>;
      return answered.then((result) =>
        result.outcome === CallOutcome.Done
          ? done<P>({ ...(result.answer as unknown as object), moved_media: media.length } as never)
          : result,
      );
    }
    if (path === '/media/get_folder_station') {
      const { card_folder: folder } = input as OperationInput<'/media/get_folder_station'>;
      // A test that set an answer of its own keeps it.
      return answered.then((result) =>
        result.outcome === CallOutcome.CoreUnavailable
          ? done<P>(folderStationOf(folder) as never)
          : result,
      );
    }
    return answered;
  }
}

// The pattern {station}_R{revision} of the fake archive reads this code from a folder's name.
function folderStationOf(cardFolder: string): Schemas['FolderStation'] {
  const name = cardFolder.split('\\').at(-1) ?? cardFolder;
  const code = /^(.*)_R\d+$/.exec(name)?.[1] ?? name;
  return { folder_name: code, station: code === 'ST03' ? STATION : null };
}

/**
 * One entry of the Epicollect register for a station, not yet in PACHA.
 *
 * @param entry - Its identifier, which also names its camera.
 * @param action - What the visit did.
 * @param moment - When the visit happened.
 * @returns The entry.
 */
export function entryOf(
  entry: string,
  action: Schemas['VisitAction'],
  moment: string,
): Schemas['EntryOffer'] {
  return { entry, action, moment, camera_label: entry, station_label: 'ST07', registered: false };
}

/** The entries around the first photo of ST07's card: its placement and its retrieval. */
export const CARD_ENTRIES: readonly Schemas['EntryOffer'][] = [
  entryOf('e-1', 'placement', '2025-03-01T09:00:00-05:00'),
  entryOf('e-2', 'retrieval', '2025-06-01T09:00:00-05:00'),
];

/** Every entry of ST07 not yet in PACHA, with a later season. */
export const UNREGISTERED_ENTRIES: readonly Schemas['EntryOffer'][] = [
  ...CARD_ENTRIES,
  entryOf('e-3', 'placement', '2025-07-01T09:00:00-05:00'),
];

/**
 * Gives the fake core of the main flows of the views.
 *
 * @returns The core, on which a story or a test sets what differs.
 */
export function cardsApi(): CardsCore {
  const api = new CardsCore();
  api
    .answer(
      '/field_register/list_surveys',
      done([
        {
          survey: SURVEY,
          code: 'S25',
          name: 'Monitoreo 2025',
          deployments_count: 2,
          period: { start: '2025-05-01T00:00:00-05:00', end: '2025-10-31T00:00:00-05:00' },
        },
      ]),
    )
    .answer('/field_register/list_deployments', done([...DEPLOYMENTS]))
    .answer('/media/list_imports', done([IMPORTED]))
    .answer('/media/list_card_sequences', done([...CARD_SEQUENCES]))
    .answer(
      '/media/get_medium',
      done({ medium: 'm-1', kind: 'still', content: PICTURE, opens: true }),
    )
    .answer(
      '/media/get_media_move_warning',
      done({ sequences_with_answers: 0, sequences_in_open_batches: 0 }),
    )
    .answer('/media/move_media', done(undefined))
    .answer('/media/get_media_move_result', done(MOVE_RESULT))
    .answer('/field_register/list_card_entries', done([...CARD_ENTRIES]))
    .answer('/field_register/list_unregistered_entries', done([...UNREGISTERED_ENTRIES]))
    .answer('/field_register/register_deployment_from_entries', done(undefined))
    .answer('/media/save_folder_mapping', done(undefined))
    .answer('/media/save_folder_name_pattern', done(undefined))
    .answer('/media/get_archive_proposal', done(PROPOSAL))
    .answer('/media/import_archive', done(undefined))
    .answer('/desktop_shell/get_background_task', done({ state: 'Finished' } as never))
    .answer('/media/get_archive_import_result', done(ARCHIVE_RESULT))
    .answer('/annotation/get_next_blank', done(BLANK))
    .answer(
      '/annotation/list_observation_fields',
      done([
        {
          field: SPECIES_FIELD.field,
          name: 'Especie',
          hidden: false,
          current_values: 2,
          retired_values: 0,
        },
      ]),
    )
    .answer('/annotation/get_observation_field', done(SPECIES_FIELD))
    .answer('/annotation/list_broken_consistency_rules', done([]))
    .answer('/annotation/record_answer', done(undefined));
  return api;
}

/** What get_answered_field shows after her answer: an annotator had answered blank. */
export const ANSWERED: Schemas['AnsweredFieldView'] = {
  outcome: outcomeOf(BLANK.field, {
    standing: { agreeing_people: 2, retirement_threshold: 2_940_000, options: [] },
  }),
  conversation: [
    {
      addressed_to_me: false,
      author: 'Ana Ruiz',
      author_role: 'expert',
      field: null,
      message: null,
      reference: null,
      text: 'La cámara se movió ese día.',
      text_erased: false,
      waiting_to_be_sent: false,
      written_at: '2025-09-21T10:00:00-05:00',
    },
  ],
  proposals: [
    {
      detection_threshold: 0.2,
      model: 'm',
      probability: 0.41,
      untested: true,
      value: SPECIES_VALUE,
    },
  ],
  sequences_left: ['s-2', 's-3'],
  earlier_answers: [
    {
      author: 'Marta Quispe',
      author_role: 'annotator',
      kind: 'value',
      value: BLANK_VALUE,
      comment: 'Solo se mueve la hierba.',
      count: null,
      rank: null,
      doubt: null,
      flagged: false,
      not_blind: false,
      counted_as_vote: true,
      points: null,
      tracks: [],
    },
  ],
};
