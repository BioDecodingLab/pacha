/**
 * The invented organisation of the stories and tests of the dataset versions (D-1082): its
 * surveys, fields, versions and the preview of a new one, and the fake core that answers for them.
 */

import type { components } from '../../../shared/api/schema.ts';
import { personId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import type { Preview, Proposal, Report, Saved } from './version-view.ts';

type Schemas = components['schemas'];

function id(group: number, number: number): string {
  return `${String(group).repeat(8)}-0000-4000-8000-${String(number).padStart(12, '0')}`;
}

export const MEMBER = personId('9c4b7e21-6a3d-4f58-8e0a-1d5c2b7f9a36');

export const IDS = {
  survey: id(1, 1),
  species: id(2, 1),
  behaviour: id(2, 2),
  tapir: id(3, 1),
  bear: id(3, 2),
  margay: id(3, 3),
  oncilla: id(3, 4),
  leopardus: id(3, 5),
  pava: id(3, 6),
  walking: id(3, 7),
  eating: id(3, 8),
  stations: [1, 2, 3, 4, 5, 6, 7, 8].map((number) => id(4, number)),
  v1: id(5, 1),
  v2: id(5, 2),
  old: id(5, 3),
  saved: id(5, 4),
} as const;

function station(number: number): string {
  return IDS.stations[number - 1] ?? '';
}

const CODES = ['RIV01', 'RIV02', 'RIV03', 'RIV04', 'PAR01', 'PAR02', 'PAR03', 'PAR04'] as const;

function categoryCount(value: string, frames: number, tracks: number): Schemas['CategoryCount'] {
  return {
    category: { field: IDS.species, value },
    frames,
    crops: frames,
    tracks,
    sequences: tracks,
    deployments: 4,
    stations: 4,
    examples: frames,
  };
}

function report(facts: {
  readonly version: string;
  readonly name: string;
  readonly parent: string | null;
  readonly date: string;
  readonly unseen: readonly number[];
  readonly categories: Schemas['CategoryCount'][];
  readonly extra?: Partial<Report>;
}): Report {
  return {
    version: facts.version,
    name: facts.name,
    hash: '9f2c41e0a1b2c3d4',
    line: 'selva-2026',
    parent: facts.parent,
    replaces_line: null,
    generated_on: facts.date,
    generated_by: 'Nora Salcedo',
    generated_by_role: 'coordinator',
    request: null,
    scope: { surveys: [IDS.survey], deployments: [], period: null },
    target_fields: ['Especie'],
    other_fields: ['Comportamiento'],
    evidence_level: 'Final fields',
    detector: { detector: 'Detector de invención v2', threshold: 0.2 },
    media_showing_people: null,
    categories: facts.categories,
    stations: CODES.map((code, index) => ({
      station: code,
      part: facts.unseen.includes(index + 1) ? 'Unseen' : index < 2 ? 'Validation' : 'Taught',
      locality: index < 4 ? 'localidad 1' : 'localidad 2',
    })),
    runs: [],
    evaluations: [],
    deletable: true,
    deletion_blockers: [],
    changes_from_parent: null,
    labels_changed: 0,
    media_moved: [],
    absent_media: null,
    blanked_values: 0,
    split_notes: [],
    restricted_fields: [],
    no_longer_in_use: false,
    ...facts.extra,
  };
}

export const FIRST_VERSION = report({
  version: IDS.v1,
  name: 'selva-2025-v1',
  parent: null,
  date: '2025-09-12',
  unseen: [3, 6],
  categories: [categoryCount(IDS.tapir, 1400, 70), categoryCount(IDS.bear, 1050, 52)],
  extra: {
    runs: [{ run: id(6, 1), model: 'Modelo inventado v1', model_state: 'Current' }],
    evaluations: [{ evaluation: id(6, 2), model: 'Modelo inventado v1' }],
    deletable: false,
    deletion_blockers: ['TrainingRunNamesVersion', 'EvaluationRestsOnVersion'],
    labels_changed: 12,
  },
});

export const SECOND_VERSION = report({
  version: IDS.v2,
  name: 'selva-2026-v2',
  parent: 'selva-2025-v1',
  date: '2026-10-21',
  unseen: [3, 6, 7],
  categories: [
    categoryCount(IDS.tapir, 2000, 90),
    categoryCount(IDS.bear, 1200, 60),
    categoryCount(IDS.pava, 150, 9),
  ],
  extra: {
    request: { request: id(6, 3), reason: 'la tasa de corrección del tapir pasó su línea' },
    media_showing_people: 46,
    changes_from_parent: {
      categories_added: [IDS.pava],
      categories_removed: [],
      examples: [{ category: IDS.tapir, in_parent: 1400, in_version: 2000 }],
      kept_stations: ['RIV03', 'PAR02'],
      new_stations: [{ station: 'PAR03', draw: 0.13, share: 0.2, to_test: true }],
      answers_used: 3118,
    },
    split_notes: [
      { kind: 'KeptSplitFailsCheck', category: null, station: 'PAR03', test_share: 0.6 },
    ],
  },
});

export const OLD_VERSION = report({
  version: IDS.old,
  name: 'selva-2024-v1',
  parent: null,
  date: '2024-05-02',
  unseen: [],
  categories: [categoryCount(IDS.tapir, 300, 20)],
  extra: {
    no_longer_in_use: true,
    split_notes: [{ kind: 'NoFairSplit', category: null, station: null, test_share: null }],
    absent_media: {
      awaiting_restore: 0,
      erased: 3,
      in_bin: [{ count: 2, erase_on: '2027-01-05' }],
      lost: 0,
      retained: 0,
    },
  },
});

function category(
  value: string,
  facts: {
    readonly frames: number;
    readonly crops: number;
    readonly test: number;
    readonly stations: number;
    readonly night: number;
    readonly leftOut?: number;
    readonly unplaced?: boolean;
    readonly warnings?: Schemas['CategoryWarning'][];
  },
): Schemas['CategoryPreview'] {
  // A category that no held-back station recorded has all its tracks in training and validation.
  const tested = facts.unplaced === true ? 0 : facts.test;
  return {
    category: { field: IDS.species, value },
    rank: 'species',
    frames: facts.frames,
    crops: facts.crops,
    tracks: facts.test * 5 + tested,
    sequences: facts.test * 7,
    deployments: facts.stations + 1,
    stations: facts.stations,
    night_share: facts.night,
    night_media_left_out: facts.leftOut ?? 0,
    warnings: facts.warnings ?? [],
    training_tracks: facts.test * 3,
    validation_tracks: facts.test * 2,
    test_tracks: tested,
    test_crops: facts.unplaced === true ? 0 : Math.round(facts.crops / 5),
    held_back_stations: facts.unplaced === true ? [] : [station(3)],
  };
}

export const PREVIEW: Preview = {
  categories: [
    category(IDS.tapir, { frames: 1400, crops: 1180, test: 14, stations: 9, night: 0.18 }),
    category(IDS.margay, {
      frames: 120,
      crops: 94,
      test: 2,
      stations: 3,
      night: 0.85,
      leftOut: 12,
      warnings: ['FewTrainingCrops', 'FewFrames'],
    }),
    category(IDS.pava, {
      frames: 150,
      crops: 168,
      test: 4,
      unplaced: true,
      stations: 2,
      night: 0.05,
      warnings: ['NotTestedAtNewPlace'],
    }),
  ],
  split: {
    held_back_stations: [station(3), station(6)],
    groups: [
      { group: 1, stations: [station(3), station(6)] },
      { group: 2, stations: [station(1), station(5)] },
      { group: 3, stations: [station(2)] },
      { group: 4, stations: [station(4), station(7)] },
      { group: 5, stations: [station(8)] },
    ],
    station_places: CODES.map((_, index) => ({
      station: station(index + 1),
      locality: index < 4 ? 'localidad 1' : 'localidad 2',
      habitat: index < 4 ? 'páramo' : 'bosque montano',
    })),
    checks_passed: [
      'MinimumHeldBackStations',
      'NoStationOverHalfOfTestTracks',
      'SpreadOverLocalitiesAndHabitats',
      'EachCategoryInTwoGroups',
    ],
    draws_made: 3,
    random_order: [3, 6, 1, 5, 2, 4, 7, 8].map(station),
  },
  // The core lists the target field among the carried ones too.
  carried_fields: [
    { field: IDS.species, values: [IDS.tapir] },
    { field: IDS.behaviour, values: [IDS.walking, IDS.eating] },
  ],
  balance: {
    empty_share: 0.07,
    imbalance: 11.7,
    people_media_count: 46,
    people_media_included: false,
  },
  box_figures: { box_sizes: [], crops_per_track: [3, 40, 12] },
  detectors: [{ detector: id(6, 4), sequences_drawn: 412, threshold: 0.2 }],
  label_quality: {
    accepted_proposals: [{ model: id(6, 5), person: id(6, 6), label_count: 1000 }],
    agreement: [{ field: IDS.species, alpha: 0.84 }],
    expert_share: 0.38,
    final_share: 0.62,
    other_share: 0,
    unchanged_acceptance_share: 0.2,
  },
  unplaced_categories: [
    { category: { field: IDS.species, value: IDS.pava }, stations: [station(7), station(8)] },
  ],
  failed_checks: [],
  fair_split_warning: null,
  near_identical_groups: [],
  nothing_to_train_on: null,
};

export const PROPOSALS: Proposal[] = [
  {
    category: { field: IDS.species, value: IDS.margay },
    proposed_action: 'merge into coarser rank',
    coarser_category: { field: IDS.species, value: IDS.leopardus },
    merged_with: [{ field: IDS.species, value: IDS.oncilla }],
    training_crops: 94,
  },
];

export const SAVED: Saved = {
  version: IDS.saved,
  line: 'selva-2026',
  number: 1,
  hash: '9f2c41e0a1b2c3d4',
  parent_version: null,
  author: MEMBER,
  target_fields: [IDS.species],
  categories: [categoryCount(IDS.tapir, 1400, 70), categoryCount(IDS.pava, 150, 9)],
  // A saved version keeps neither the count of its draws nor the checks that passed.
  split: { ...PREVIEW.split, draws_made: 0, checks_passed: [] },
  agreement: [
    { field: IDS.behaviour, alpha: 0.31 },
    { field: IDS.species, alpha: 0.84 },
  ],
  media_excluded: [{ media: id(7, 1), reason: 'shows people' }],
  frames_per_second: 1,
  crops_per_track: 40,
  detectors: [{ detector: id(6, 4), sequences_drawn: 412, threshold: 0.2 }],
  evidence_level: 'Final fields',
  no_test_at_new_place: false,
};

const SPECIES: readonly (readonly [string, string, string | null])[] = [
  [IDS.tapir, 'Tapir de montaña', 'Tapirus pinchaque'],
  [IDS.bear, 'Oso andino', 'Tremarctos ornatus'],
  [IDS.margay, 'Margay', 'Leopardus wiedii'],
  [IDS.oncilla, 'Tigrillo', 'Leopardus tigrinus'],
  [IDS.leopardus, 'Leopardus', null],
  [IDS.pava, 'Pava andina', 'Penelope montagnii'],
  [IDS.walking, 'caminando', null],
  [IDS.eating, 'comiendo', null],
];

function done<T>(answer: T): { readonly outcome: typeof CallOutcome.Done; readonly answer: T } {
  return { outcome: CallOutcome.Done, answer };
}

/**
 * Gives the fake core of the invented organisation, which answers every call of the screen.
 *
 * @returns The fake; a test replaces one answer to shape its case.
 */
export function versionsApi(): FakeLocalApi {
  return new FakeLocalApi()
    .answer(
      '/field_register/list_surveys',
      done([
        {
          survey: IDS.survey,
          name: 'Monitoreo 2026',
          code: 'M26',
          deployments_count: 8,
          period: { start: '2026-02-01', end: '2026-06-30' },
        },
      ]),
    )
    .answer(
      '/annotation/list_observation_fields',
      done([
        {
          field: IDS.species,
          name: 'Especie',
          current_values: 6,
          retired_values: 0,
          hidden: false,
        },
        {
          field: IDS.behaviour,
          name: 'Comportamiento',
          current_values: 4,
          retired_values: 0,
          hidden: false,
        },
      ]),
    )
    .answer('/annotation/list_target_fields', done([{ field: IDS.species, name: 'Especie' }]))
    .answer(
      '/annotation/get_observation_field',
      done({
        field: IDS.species,
        name: 'Especie',
        name_translations: [],
        description: null,
        kind: 'species',
        unit: null,
        range: null,
        tolerance: null,
        several_values: false,
        answer_granularity: null,
        depends_on: [],
        fixed: true,
        hidden: false,
        retired: false,
        readers: 'every member',
        values: SPECIES.map(([value, name, scientific]) => ({
          value,
          name,
          scientific_name: scientific,
          name_translations: [],
          definitions: [],
          camtrap_term: null,
          shown_first: false,
          identified_individually: false,
          earlier_names: [],
          answers: 0,
          status: 'Current' as const,
        })),
      }),
    )
    .answer(
      '/annotation/list_job_values',
      done(
        SPECIES.map(([value, name, scientific]) => ({
          value,
          name,
          scientific_name: scientific,
          rank: 'species' as const,
          name_translations: [],
          status: 'Current' as const,
        })),
      ),
    )
    .answer(
      '/field_register/list_deployments',
      done(
        CODES.map((code, index) => ({
          deployment: id(8, index + 1),
          code: `${code}_R1`,
          station: station(index + 1),
          camera: null,
          start: '2026-02-01',
          end: null,
          state: 'Active' as const,
          trap_nights: null,
          place: {
            code,
            exact_coordinates: null,
            generalised_position: null,
            location_name: null,
            habitat: null,
            height: null,
            height_band: null,
          },
        })),
      ),
    )
    .answer(
      '/models/get_dataset_version_listing',
      done({ versions: [SECOND_VERSION, FIRST_VERSION], versions_left_out: 1 }),
    )
    .answer('/models/list_dataset_versions_no_longer_in_use', done([OLD_VERSION]))
    .answer(
      '/models/list_registered_models',
      done([
        {
          model: id(6, 4),
          model_name: 'Detector de invención',
          model_version: 'v2',
          model_size: null,
          model_kind: 'Detector',
          state: 'Current',
          jobs: [],
          dataset_version_name: null,
          public_source: null,
          local_use_only: false,
          trained_here: false,
          untested: false,
          weights_retired: false,
        },
      ]),
    )
    .answer('/models/get_dataset_preview', done(PREVIEW))
    .answer('/models/list_category_proposals', done(PROPOSALS))
    .answer('/models/generate_dataset_version', done(undefined))
    .answer('/models/abandon_dataset_version', done(undefined))
    .answer('/models/get_last_dataset_version', done(SAVED))
    .answer(
      '/models/get_dataset_export',
      done({
        folder: 'dataset-versions/9f2c41e0',
        parts: ['CocoAnnotations', 'Checksums'],
        media_left_out: 1,
        dropped_fields: [],
      }),
    );
}
