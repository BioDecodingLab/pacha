/**
 * The invented organisation and the fake core of the consensus rule page, for the component
 * tests and the stories. The numbers follow the scenarios of UC-37; every person, code and
 * batch is invented (D-1082).
 */

import type { components } from '../../../shared/api/schema.ts';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationRefusal,
  type OperationResult,
} from '../../api/local-api.ts';
import { personId } from '../../api/current-person.tsx';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import type { RuleParameters } from './rule-view.ts';

type Schemas = components['schemas'];
type Version = Schemas['ConsensusRuleVersion'];

const uuid = (tail: number): string => `6f1d2c3b-4a59-4e68-9d7a-${String(tail).padStart(12, '0')}`;

export const IDS = {
  greta: uuid(1),
  ilse: uuid(2),
  iker: uuid(3),
  olga: uuid(4),
  tapir: uuid(11),
  bear: uuid(12),
  deer: uuid(13),
  paca: uuid(14),
  speciesField: uuid(21),
  countField: uuid(22),
  nestField: uuid(23),
  deerSequence: uuid(31),
  countSequence: uuid(32),
  deerRow: uuid(41),
  countRow: uuid(42),
  heldBatch: uuid(51),
  fullBatch: uuid(52),
  restrictedField: uuid(24),
  assignment: uuid(61),
  groupField: uuid(25),
  family: uuid(15),
  proposal: uuid(71),
  otherProposal: uuid(72),
} as const;

/** The coordinator who uses PACHA; with `expert`, she also reviews. */
export function greta(roles: readonly Schemas['Role'][] = ['coordinator']): SignedInPerson {
  return {
    person: personId(IDS.greta),
    organisation: uuid(90),
    organisationName: 'Grupo Bosque Nublado',
    displayName: 'Greta Rivas',
    roles,
    thisComputer: 'b3c1f0a7d94e2685',
  };
}

export const PARAMETERS: RuleParameters = {
  ordinary_target: 0.95,
  sensitive_target: 0.985,
  annotator_starting_reliability: 0.8,
  expert_starting_reliability: 0.97,
  minimum_agreeing_people: 3,
  animal_answer_weight: 1,
  blank_answer_weight: 0.5,
  blank_minimum_annotators: 4,
  detector_blank_weight: 1.39,
  answers_before_experts: 5,
  sensitive_species_experts: 2,
  annotators_beside_one_expert: 2,
  individual_needs_expert: true,
  count_tolerance_share: 0.1,
  blank_audit_share: 0.1,
  random_check_share: 0.1,
  audit_line: 0.7,
  box_match_overlap: 0.5,
  number_field_limits: [{ field: IDS.nestField, range_low: 0, range_high: 20, tolerance: 2 }],
  restricted_field_agreements: [],
  accepted_ranks: [],
  threat_categories: [
    { species: IDS.tapir, iucn: 'Endangered', national: 'Critically Endangered', sensitive: true },
    { species: IDS.bear, iucn: 'Vulnerable', national: 'Endangered', sensitive: true },
  ],
  sensitive_species: [IDS.tapir, IDS.bear, IDS.deer],
  accepted_proposals: [],
};

export const VERSION: Version = {
  version: 7,
  parameters: PARAMETERS,
  replaced: [],
  signed_at: '2026-10-02T21:20:00Z',
  signed_by: 'Greta Rivas',
};

const RANGES: readonly (readonly [keyof RuleParameters, string])[] = [
  ['ordinary_target', '0.51 to 0.995'],
  ['sensitive_target', '0.95 to 0.995'],
  ['annotator_starting_reliability', '0.51 to 0.99'],
  ['expert_starting_reliability', '0.51 to 0.995'],
  ['minimum_agreeing_people', '1 to 10'],
  ['animal_answer_weight', '0.1 to 2'],
  ['blank_answer_weight', '0.1 to 2'],
  ['blank_minimum_annotators', '1 to 10'],
  ['detector_blank_weight', '0 to 1.472219'],
  ['answers_before_experts', '5 to 50'],
  ['sensitive_species_experts', '1 to 3'],
  ['annotators_beside_one_expert', '1 to 5'],
  ['individual_needs_expert', '0 to 1'],
  ['count_tolerance_share', '0 to 0.5'],
  ['blank_audit_share', '0.01 to 0.5'],
  ['random_check_share', '0.01 to 0.5'],
  ['audit_line', '0.51 to 0.99'],
  ['box_match_overlap', '0.1 to 0.95'],
];

export const INFOS: readonly Schemas['RuleParameterInfo'][] = RANGES.map(([name, range]) => ({
  parameter: name,
  value: Number(PARAMETERS[name]),
  default: Number(PARAMETERS[name]),
  definition: 'Invented.',
  effect: 'Invented.',
  range,
}));

export const PROPOSAL: Schemas['ThreatCategoryProposalView'] = {
  proposal: IDS.proposal,
  species: IDS.paca,
  threat_list: 'national',
  category: 'Vulnerable',
  proposed_by: 'Olga Ruiz',
  proposed_at: '2026-10-18T14:05:00Z',
};

const value = (id: string, name: string, scientific: string | null): Schemas['FieldValueView'] => ({
  value: id,
  name,
  scientific_name: scientific,
  status: 'Current',
  answers: 0,
  camtrap_term: null,
  definitions: [],
  earlier_names: [],
  name_translations: [],
  shown_first: false,
  identified_individually: false,
});

const fieldView = (
  field: string,
  name: string,
  kind: Schemas['FieldKind'],
  values: Schemas['FieldValueView'][] = [],
): Schemas['ObservationFieldView'] => ({
  field,
  name,
  kind,
  values,
  answer_granularity: null,
  depends_on: [],
  description: null,
  fixed: true,
  hidden: false,
  name_translations: [],
  range: null,
  readers: null,
  retired: false,
  several_values: false,
  tolerance: null,
  unit: null,
});

export const FIELDS: readonly Schemas['ObservationFieldView'][] = [
  fieldView(IDS.speciesField, 'Especie', 'species', [
    value(IDS.tapir, 'Tapir de montaña', 'Tapirus pinchaque'),
    value(IDS.bear, 'Oso andino', 'Tremarctos ornatus'),
    value(IDS.deer, 'Venado de cola blanca', 'Odocoileus virginianus'),
    value(IDS.paca, 'Paca de montaña', 'Cuniculus taczanowskii'),
  ]),
  fieldView(IDS.countField, 'Cuántos', 'number'),
  { ...fieldView(IDS.nestField, 'Altura del nido', 'number'), unit: 'm' },
  // A field of another kind, whose values are no species.
  fieldView(IDS.groupField, 'Composición del grupo', 'list of values', [
    value(IDS.family, 'Familia', null),
  ]),
];

/** What the core derives for the parameters of version 7. */
export const REQUIREMENTS: Schemas['FinalityRequirement'][] = [
  {
    case: 'OrdinarySpecies',
    combinations: [
      { experts: 0, annotators: 3, confidence: 0.9846 },
      { experts: 1, annotators: 1, confidence: 0.9923 },
    ],
    disagreement: 1,
  },
  {
    case: 'SensitiveSpeciesSpeciesWithExpert',
    combinations: [
      { experts: 1, annotators: 2, confidence: 0.998 },
      { experts: 2, annotators: 0, confidence: 0.999 },
    ],
    disagreement: 0,
  },
  {
    case: 'SensitiveSpeciesSpeciesWithoutExpert',
    combinations: [{ experts: 0, annotators: 4, confidence: 0.9961 }],
    disagreement: 1,
  },
  {
    case: 'SensitiveSpeciesCountSexOrLifeStage',
    combinations: [
      { experts: 0, annotators: 4, confidence: 0.9961 },
      { experts: 1, annotators: 1, confidence: 0.9923 },
    ],
    disagreement: 1,
  },
  {
    case: 'Blank',
    combinations: [{ experts: 0, annotators: 4, confidence: 0.9846 }],
    disagreement: 1,
  },
];

// The core names a batch of the effect by its code and a person by her display name.
export const EFFECT: Schemas['RuleEffect'] = {
  becoming_final: [
    { sequence: IDS.deerSequence, field: IDS.speciesField, asked: 0.975, sureness: 0.979 },
  ],
  leaving_final: [
    { sequence: IDS.countSequence, field: IDS.countField, asked: 0.975, sureness: 0.969 },
  ],
  batches_needing_more: [{ batch: 'RIV06-1014-2c7d', people_difference: 1 }],
  batches_holding_more: [{ batch: 'RIV12-1020-9b3e', people_difference: -1 }],
  assignments_becoming_complete: [
    { assignment: IDS.assignment, batch: 'RIV12-1020-9b3e', person: 'Iker Salas' },
  ],
  sequences_done_changing: [],
  boxes_changing: [],
  number_fields_leaving_final: [],
  stations_changing: [],
};

const answerLine = (author: string, text: string): Schemas['AnswerLine'] => ({
  author,
  value: text,
  arrived_at: '2026-10-01T12:00:00Z',
  counted: true,
  not_counted_reason: null,
  not_blind: false,
});

/** The view of one sequence of the effect, with one field and the batch that holds it. */
export function sequenceView(
  sequence: string,
  code: string,
  field: string,
  row: string,
  batch: string,
  answers: Schemas['AnswerLine'][] | null,
): Schemas['SequenceView'] {
  return {
    sequence,
    code,
    fields: [
      {
        field,
        fields_of_a_sequence: [row],
        state: 'Open',
        answer_count: answers?.length ?? 2,
        answers,
        answers_agree: null,
        reasons: [],
        restricted: false,
      },
    ],
    batches: [{ batch, holds_now: true }],
    deployment: {
      deployment: uuid(80),
      station: 'RIV06',
      camera: 'RIV-C1',
      habitat_name: 'Bosque',
      locality_name: 'Río',
      height: null,
      coordinates: null,
    },
    current_model_untested: false,
    doubtful_fields: [],
    history: [],
    media: [],
    media_unavailable: false,
    no_proposals_reason: null,
    proposals: [],
  };
}

const DEER_VIEW = (hidden: boolean): Schemas['SequenceView'] =>
  sequenceView(
    IDS.deerSequence,
    'RIV06_R1-0091',
    IDS.speciesField,
    IDS.deerRow,
    IDS.fullBatch,
    hidden
      ? null
      : [
          answerLine(IDS.iker, 'Venado de cola blanca'),
          answerLine(IDS.olga, 'Venado de cola blanca'),
        ],
  );

const COUNT_VIEW = sequenceView(
  IDS.countSequence,
  'RIV06_R1-0035',
  IDS.countField,
  IDS.countRow,
  IDS.heldBatch,
  [answerLine(IDS.iker, '1'), answerLine(IDS.olga, '1'), answerLine(IDS.greta, '2')],
);

const done = <P extends OperationPath>(answer: unknown): OperationResult<P> =>
  ({ outcome: CallOutcome.Done, answer }) as OperationResult<P>;

/** A refusal of the core with one status and body. */
export function refused<P extends OperationPath>(
  status: number,
  body: object = {},
): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body } as unknown as OperationRefusal<P>,
  };
}

/** What the store does with the next version that she signs. */
export type Store =
  'stamps' | 'meanwhile' | 'outOfRange' | 'superseded' | 'waits' | 'offline' | 'stays';

/** The version that the second coordinator signs while Greta looks at the effect. */
export const OTHERS_VERSION: Version = {
  version: 8,
  parameters: { ...PARAMETERS, answers_before_experts: 6, blank_audit_share: 0.15 },
  replaced: [{ parameter: 'answers_before_experts', before: 5, after: 6 }],
  signed_at: '2026-10-19T14:12:00Z',
  signed_by: 'Ilse Mora',
};

// The numbers of the settings of fields, named as the core names them in `replaced`.
function settingNumbers(parameters: RuleParameters): Map<string, number> {
  return new Map([
    ...parameters.number_field_limits.flatMap((limits) =>
      (['range_low', 'range_high', 'tolerance'] as const).map(
        (part) => [`number_field_limits[${limits.field}].${part}`, limits[part]] as const,
      ),
    ),
    ...parameters.restricted_field_agreements.map(
      (each) =>
        [
          `restricted_field_agreements[${each.field}].agreeing_answers`,
          each.agreeing_answers,
        ] as const,
    ),
  ]);
}

/**
 * The version that the core makes of the parameters that she signs, as `RuleSettings.of` and
 * `get_consensus_rule` write it: each species' mark follows the sensitive species, a species
 * marked without a category gets an entry, and `replaced` lists the changed numbers alone.
 */
export function signedOver(old: Version, sent: RuleParameters): Version {
  const sensitive = new Set(sent.sensitive_species);
  const categorised = new Set(sent.threat_categories.map((each) => each.species));
  const parameters: RuleParameters = {
    ...sent,
    threat_categories: [
      ...sent.threat_categories.map((each) => ({
        ...each,
        sensitive: sensitive.has(each.species),
      })),
      ...sent.sensitive_species
        .filter((species) => !categorised.has(species))
        .map((species) => ({ species, iucn: null, national: null, sensitive: true })),
    ],
  };
  const now = settingNumbers(parameters);
  return {
    version: old.version + 1,
    parameters,
    replaced: [
      ...RANGES.map(([name]) => ({
        parameter: name,
        before: Number(old.parameters[name]),
        after: Number(parameters[name]),
      })),
      // A setting that only one of the two versions holds has nothing to compare.
      ...[...settingNumbers(old.parameters)].flatMap(([parameter, before]) => {
        const after = now.get(parameter);
        return after === undefined ? [] : [{ parameter, before, after }];
      }),
    ].filter((change) => change.before !== change.after),
    signed_at: '2026-12-22T15:00:00Z',
    signed_by: 'Greta Rivas',
  };
}

/** A fake core of the rule page whose store does what each test sets. */
export class RuleCore extends FakeLocalApi {
  version: Version = VERSION;
  store: Store = 'stamps';
  /** Whether the rule in force cannot be read for now. */
  unreadable = false;
  /** The version that the second coordinator signs, when the store lets hers in first. */
  others: Version = OTHERS_VERSION;
  /** Whether the views of the effect's sequences cannot be read. */
  viewsUnreadable = false;
  #deerHidden: boolean;

  readonly #retired: string | undefined;
  readonly #countAnswers: Schemas['AnswerLine'][] | undefined;

  constructor({
    hidden = true,
    retired,
    countAnswers,
  }: {
    readonly hidden?: boolean;
    /** A species that the organisation no longer offers. */
    readonly retired?: string;
    /** The answers of the count's field, in place of the three that the sequence holds. */
    readonly countAnswers?: Schemas['AnswerLine'][];
  } = {}) {
    super();
    this.#deerHidden = hidden;
    this.#retired = retired;
    this.#countAnswers = countAnswers;
    this.answer('/annotation/list_rule_parameters', done(INFOS))
      .answer('/annotation/list_threat_category_proposals', done([PROPOSAL]))
      .answer(
        '/annotation/list_observation_fields',
        done(
          FIELDS.map((each) => ({
            field: each.field,
            name: each.name,
            current_values: each.values.length,
            retired_values: 0,
            hidden: false,
          })),
        ),
      )
      .answer(
        '/annotation/get_species_threat',
        done({ species: IDS.paca, iucn: 'Near Threatened', national: null, sensitive: false }),
      )
      .answer('/annotation/list_range_violations', done([]))
      .answer('/annotation/get_rule_preview', done({ effect: EFFECT, requirements: REQUIREMENTS }))
      .answer('/annotation/get_rule_feasibility_warning', done(null))
      .answer('/annotation/reject_threat_category_proposal', done(undefined))
      .answer('/annotation/open_sequence_answers', done(undefined))
      .answer('/annotation/open_field_answers', done(undefined))
      // The calibration's card reads who calibrated last, and no calibration counts yet.
      .answer('/annotation/get_counted_calibration', refused(404))
      .answer(
        '/synchronisation/get_people_listing',
        done({ coordinators_folder_holders: 1, only_active_coordinator: true, people: [] }),
      );
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const recorded = super.call(path, input);
    const sent = input as Record<string, unknown>;
    switch (path) {
      case '/annotation/get_consensus_rule':
        return Promise.resolve(this.unreadable ? refused<P>(503) : done<P>(this.version));
      case '/annotation/get_observation_field':
        return Promise.resolve(done<P>(this.#field(sent['field'])));
      case '/annotation/get_sequence_view':
        return Promise.resolve(
          this.viewsUnreadable ? refused<P>(503) : done<P>(this.#view(sent['sequence'])),
        );
      case '/annotation/open_field_answers':
      case '/annotation/open_sequence_answers':
        this.#deerHidden = false;
        return recorded;
      case '/annotation/update_consensus_rule':
        return Promise.resolve(this.#sign<P>(sent));
      default:
        return recorded;
    }
  }

  #field(field: unknown): Schemas['ObservationFieldView'] | undefined {
    const found = FIELDS.find((each) => each.field === field);
    return found === undefined
      ? undefined
      : {
          ...found,
          values: found.values.map((each) =>
            each.value === this.#retired ? { ...each, status: 'Retired' as const } : each,
          ),
        };
  }

  #view(sequence: unknown): Schemas['SequenceView'] {
    const counting = this.#countAnswers;
    const count =
      counting === undefined
        ? COUNT_VIEW
        : {
            ...COUNT_VIEW,
            fields: COUNT_VIEW.fields.map((each) => ({ ...each, answers: counting })),
          };
    return sequence === IDS.deerSequence ? DEER_VIEW(this.#deerHidden) : count;
  }

  #sign<P extends OperationPath>(sent: Record<string, unknown>): OperationResult<P> {
    const parameters = sent['parameters'] as RuleParameters;
    switch (this.store) {
      case 'stays':
        return refused(409, { exception: 'SensitiveSpeciesStaysSensitive' });
      case 'offline':
        return refused(507, { exception: 'CloudNeeded', store: 'Refused' });
      case 'waits':
        return done(undefined);
      case 'meanwhile':
        this.version = this.others;
        this.store = 'stamps';
        return refused(409, { exception: 'RuleChangedMeanwhile' });
      case 'outOfRange':
        this.version = this.others;
        this.store = 'stamps';
        return refused(409, { exception: 'ParameterOutsideRange' });
      case 'superseded':
        this.version = this.others;
        return done(undefined);
      case 'stamps':
        this.version = signedOver(this.version, parameters);
        return done(undefined);
    }
  }
}
