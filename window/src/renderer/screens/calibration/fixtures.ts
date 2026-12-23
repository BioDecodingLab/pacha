/**
 * The invented calibration of the tests and stories, and a fake core that walks the flows of
 * UC-47. Every person, species group and figure is invented (D-1082).
 */

import type { components } from '../../../shared/api/schema.ts';
import { CallOutcome, type OperationInput, type OperationPath } from '../../api/local-api.ts';
import type { OperationResult } from '../../api/local-api.ts';
import { IDS, PARAMETERS, refused, RuleCore, VERSION } from '../consensus-rule/fixtures.ts';

type Schemas = components['schemas'];

const done = <P extends OperationPath>(answer: unknown): OperationResult<P> =>
  ({ outcome: CallOutcome.Done, answer }) as OperationResult<P>;

const uuid = (number: number): string =>
  `00000000-0000-4000-8000-${String(number).padStart(12, '0')}`;

/** A UUID version 7 of an instant, as the core names each preview. */
export function previewId(instant: string, serial = 1): string {
  const hex = Date.parse(instant).toString(16).padStart(12, '0');
  return `${hex.slice(0, 8)}-${hex.slice(8)}-7000-8000-${String(serial).padStart(12, '0')}`;
}

export const PEOPLE_IDS = {
  olga: uuid(101),
  iker: uuid(102),
  ilse: uuid(103),
  bruno: uuid(104),
  nora: uuid(105),
} as const;

const GROUPS = { mammals: uuid(111), felines: uuid(112) } as const;
const MODEL = uuid(121);
// A field that the rule page's reads name, so the card shows its name.
const LIFE_STAGE = IDS.groupField;

export const PREVIOUS = uuid(131);
export const OTHER = uuid(132);

/** When the core computed the invented preview. */
export const COMPUTED_AT = '2026-10-19T15:43:00.000Z';

export const PEOPLE: readonly Schemas['PersonListItem'][] = (
  [
    [PEOPLE_IDS.olga, 'Olga Peña'],
    [PEOPLE_IDS.iker, 'Iker Salas'],
    [PEOPLE_IDS.ilse, 'Ilse Duarte'],
    [PEOPLE_IDS.bruno, 'Bruno Prado'],
    [PEOPLE_IDS.nora, 'Nora Salcedo'],
  ] as const
).map(([person, full_name]) => ({
  person,
  full_name,
  open_load: 0,
  roles: ['annotator'],
  status: 'Active',
}));

/** The fields of a sequence that the invented calibration moves. */
export const ROWS = { becomes: uuid(141), stops: uuid(142), audited: uuid(143) } as const;

export const AUDIT: readonly Schemas['AuditFinding'][] = [
  {
    field: ROWS.audited,
    found_by: 'MACE',
    confidence: 0.81,
    preferred_value: IDS.deer,
    sentence: 'ModelsFindOneOtherValue',
  },
];

function reliability(
  person: string,
  values: readonly [number, number, number, number, number],
  atBound = false,
): Omit<Schemas['GroupReliability'], 'group'> {
  const [next, record, in_use, easy_score, hard_score] = values;
  return { person, reliability: next, record, in_use, easy_score, hard_score, at_bound: atBound };
}

export const PREVIEW: Schemas['CalibrationPreview'] = {
  calibration: previewId(COMPUTED_AT),
  replaces: PREVIOUS,
  rule_version: VERSION.version,
  group_reliabilities: [
    { group: GROUPS.mammals, ...reliability(PEOPLE_IDS.olga, [0.91, 0.92, 0.88, 0.92, 0.75]) },
    { group: GROUPS.felines, ...reliability(PEOPLE_IDS.iker, [0.62, 0.6, 0.7, 0.66, 0.51]) },
    { group: GROUPS.mammals, ...reliability(PEOPLE_IDS.ilse, [0.995, 1, 0.97, 1, 1], true) },
  ],
  field_reliabilities: [
    { field: LIFE_STAGE, ...reliability(PEOPLE_IDS.olga, [0.71, 0.65, 0.68, 0.72, 0.62]) },
  ],
  flagged_annotators: [PEOPLE_IDS.bruno],
  drawing_weights: [],
  model_precisions: [{ model: MODEL, category: IDS.deer, precision: 0.96 }],
  become_final: [{ field: ROWS.becomes, sureness: 0.99, asked: 0.95, earlier_changes: 0 }],
  stop_being_final: [{ field: ROWS.stops, sureness: 0.925, asked: 0.975, earlier_changes: 2 }],
  audit: [...AUDIT],
  since_first_computed: null,
};

export const SINCE: Schemas['ArrivalSummary'] = {
  expert_confirmed_fields: 15,
  changed_fields: 1,
  other_answers: 40,
};

export const PREVIOUS_ENTRY: Schemas['CalibrationEntry'] = {
  calibration: PREVIOUS,
  saved_at: '2026-10-01T15:00:00Z',
  saved_by: 'Nora Salcedo',
  counted: true,
};

export const OTHER_ENTRY: Schemas['CalibrationEntry'] = {
  calibration: OTHER,
  saved_at: '2026-10-19T15:46:00Z',
  saved_by: 'Nora Salcedo',
  counted: true,
};

export const NEWER_RULE: Schemas['RuleChange'] = {
  changed_at: '2026-10-19T15:49:00Z',
  changed_by: 'Nora Salcedo',
  rule_version: VERSION.version + 1,
};

export const RESULT: Schemas['CalibrationResult'] = {
  calibration: PREVIEW.calibration,
  replaces: PREVIOUS,
  rule_version: VERSION.version,
  signed_by: 'Greta Rivas',
  became_final: PREVIEW.become_final,
  stopped_being_final: PREVIEW.stop_being_final,
  disagreements: AUDIT.map((each) => ({ ...each, sentence: 'OneModelFindsAnotherValue' })),
};

const interval = (value: number, low: number, high: number): Schemas['IntervalMeasure'] => ({
  value,
  low,
  high,
});

const SPECIES = ['Odocoileus virginianus', 'Tremarctos ornatus'] as const;

// A share with an interval of two points to each side, which the invented figures use.
const around = (value: number): Schemas['IntervalMeasure'] =>
  interval(value, Math.max(value - 0.02, 0), Math.min(value + 0.02, 1));

function method(
  name: Schemas['ValidationMethod'],
  accuracy: Schemas['IntervalMeasure'],
  [missed, answers, fit, deer, bear]: readonly [number, number, number | null, number, number],
): Schemas['MethodFigures'] {
  return {
    method: name,
    accuracy,
    missed_animals: missed,
    answers_per_final_field: answers,
    confidence_fit: fit,
    // Out of order, since the core's order of the species is no promise of the contract.
    recall_per_species: [
      { species: SPECIES[1], recall: around(bear) },
      { species: SPECIES[0], recall: around(deer) },
    ],
  };
}

const monthly = (
  month: string,
  shares: readonly [number, number, number, number],
): Schemas['MonthlyAccuracy'][] =>
  (['RuleInUse', 'PlainMajority', 'Mace', 'HierarchicalDawidSkene'] as const).map(
    (name, index) => ({ method: name, month, accuracy: around(shares[index] ?? 0) }),
  );

export const REPORT: Schemas['ValidationReport'] = {
  sequences: 412,
  below_validation_size: true,
  methods: [
    method('RuleInUse', interval(0.968, 0.951, 0.985), [3, 3, 0.96, 0.97, 0.93]),
    method('PlainMajority', interval(0.913, 0.885, 0.94), [11, 4, null, 0.92, 0.85]),
    method('Mace', interval(0.961, 0.942, 0.978), [4, 5, 0.94, 0.95, 0.91]),
    method('HierarchicalDawidSkene', interval(0.971, 0.955, 0.987), [2, 6, 0.97, 0.98, 0.9]),
  ],
  // Out of order, since the core's order of the months is no promise of the contract.
  months: [
    ...monthly('2026-10-01', [0.974, 0.92, 0.966, 0.975]),
    ...monthly('2026-08-01', [0.961, 0.9, 0.955, 0.965]),
    ...monthly('2026-09-01', [0.952, 0.89, 0.945, 0.958]),
  ],
  expert_agreement: [
    { expert: PEOPLE_IDS.ilse, agreed: 92, compared: 93, agreement: interval(0.99, 0.95, 1) },
    { expert: PEOPLE_IDS.nora, agreed: 92, compared: 97, agreement: interval(0.95, 0.9, 0.98) },
    { expert: PEOPLE_IDS.olga, agreed: 92, compared: 94, agreement: interval(0.98, 0.93, 1) },
  ],
  confirmation_by_kind: {
    accepted_proposal: interval(0.96, 0.94, 0.98),
    chosen_by_people: interval(0.94, 0.91, 0.96),
  },
  detector_misses: {
    threshold: 0.2,
    by_day: { missed: 2, animal_sequences: 181 },
    at_night: { missed: 4, animal_sequences: 87 },
  },
  strict_rule_fields: 6,
};

/** The audit line of the version that another coordinator saves while she reviews (E3). */
export const NEWER_AUDIT_LINE = 0.75;

/** What becomes of a calibration that the coordinator accepts. */
export type Fate =
  | 'counts'
  | 'anotherFirst'
  | 'ruleFirst'
  | 'waits'
  | 'ruleChanged'
  | 'answersChanged'
  | 'arrived'
  | 'offline'
  | 'silent';

/** The rule page's fake core, with the calibration's operations. */
export class CalibrationCore extends RuleCore {
  fate: Fate = 'counts';
  preview: Schemas['CalibrationPreview'] = PREVIEW;
  /** The calibration counted now; null when the roles' starting values rule. */
  counted: Schemas['CalibrationEntry'] | null = PREVIOUS_ENTRY;
  /** The reads of the calibration that fail for now. */
  readonly unavailable = new Set<OperationPath>();
  /** What a second computation says arrived since the first one; null when it says nothing. */
  since: Schemas['ArrivalSummary'] | null = SINCE;
  result: Schemas['CalibrationResult'] = RESULT;
  latest: Schemas['RuleChange'] = {
    changed_at: '2026-10-02T15:20:00Z',
    changed_by: 'Nora Salcedo',
    rule_version: VERSION.version,
  };
  /** Whether no expert has confirmed an answer yet (UC-47 E1). */
  nothingToLearn = false;

  constructor() {
    super();
    this.version = {
      ...VERSION,
      parameters: {
        ...PARAMETERS,
        accepted_ranks: [
          {
            name: 'Mamíferos medianos',
            rank: 'species',
            species: [],
            species_group: GROUPS.mammals,
          },
          { name: 'Felinos', rank: 'genus', species: [], species_group: GROUPS.felines },
        ],
      },
    };
    this.answer(
      '/synchronisation/get_people_listing',
      done({ coordinators_folder_holders: 2, only_active_coordinator: false, people: PEOPLE }),
    )
      .answer('/annotation/open_field_answers', done(undefined))
      .answer('/annotation/decline_calibration', done(undefined))
      .answer('/annotation/get_validation_report', done(REPORT));
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (this.unavailable.has(path)) {
      this.answer(path, refused(503));
      return super.call(path, input);
    }
    switch (path) {
      case '/annotation/get_calibration_preview': {
        const { first_computed_at } = input as { readonly first_computed_at: string | null };
        this.answer(
          path,
          this.nothingToLearn
            ? refused(409, { exception: 'NothingToLearn' })
            : done(
                first_computed_at === null
                  ? this.preview
                  : { ...this.preview, since_first_computed: this.since },
              ),
        );
        break;
      }
      case '/annotation/accept_calibration':
        this.answer(path, this.#accept() as OperationResult<P>);
        break;
      case '/annotation/get_counted_calibration':
        this.answer(path, this.counted === null ? refused(404) : done(this.counted));
        break;
      case '/annotation/get_latest_rule_change':
        this.answer(path, done(this.latest));
        break;
      case '/annotation/get_calibration_result':
        this.answer(path, done(this.result));
        break;
      default:
        break;
    }
    return super.call(path, input);
  }

  // Another coordinator signs a version with another audit line and another detector's vote.
  #saveNewerRule(): void {
    this.latest = NEWER_RULE;
    this.version = {
      ...this.version,
      version: NEWER_RULE.rule_version,
      signed_by: NEWER_RULE.changed_by,
      signed_at: NEWER_RULE.changed_at,
      parameters: {
        ...this.version.parameters,
        audit_line: NEWER_AUDIT_LINE,
        detector_blank_weight: 1.2,
      },
    };
  }

  #accept(): OperationResult<'/annotation/accept_calibration'> {
    const refusal = (exception: string): OperationResult<'/annotation/accept_calibration'> =>
      refused(409, { exception });
    switch (this.fate) {
      case 'ruleChanged':
        this.#saveNewerRule();
        this.preview = { ...this.preview, rule_version: NEWER_RULE.rule_version };
        this.fate = 'counts';
        return refusal('RuleChangedDuringReview');
      case 'answersChanged':
        this.fate = 'counts';
        return refusal('AnswersChangedSincePreview');
      case 'arrived':
        this.counted = OTHER_ENTRY;
        return refusal('AnotherCalibrationArrived');
      case 'offline':
        return refused(507, { exception: 'CloudNeeded', store: 'Refused' });
      case 'silent':
        return { outcome: CallOutcome.CoreUnavailable };
      case 'anotherFirst':
        this.counted = OTHER_ENTRY;
        return done(undefined);
      case 'ruleFirst':
        this.#saveNewerRule();
        return done(undefined);
      case 'waits':
        return done(undefined);
      case 'counts':
        this.counted = {
          calibration: this.preview.calibration,
          saved_at: '2026-10-19T15:50:00Z',
          saved_by: 'Greta Rivas',
          counted: true,
        };
        return done(undefined);
    }
  }
}
