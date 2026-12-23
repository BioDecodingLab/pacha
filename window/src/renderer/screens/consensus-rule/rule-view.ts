/**
 * The pure rules of the consensus rule page of UC-37: how a value reads, what a new version
 * changes, how her changes move over another version and which species stay sensitive.
 *
 * The functions read no core and draw nothing, so their tests need neither. The vote itself
 * lives in the core: the page shows what the core derives and computes no state of a field
 * (C15 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** The parameters that a coordinator sets, with the settings of fields and species. */
export type RuleParameters = Schemas['RuleParameters'];
/** One species' threat categories on the two lists. */
export type SpeciesThreat = Schemas['SpeciesThreat'];
/** A threat category of the IUCN list. */
export type ThreatCategory = Schemas['ThreatCategory'];
/** The range and tolerance of one number field. */
export type NumberLimits = Schemas['NumberFieldLimits'];

/** The names of the parameters that hold one value each. */
export type ScalarName = {
  [Name in keyof RuleParameters]: RuleParameters[Name] extends number | boolean ? Name : never;
}[keyof RuleParameters];

/** How one parameter with one value reads on the screen. */
export interface ScalarShape {
  /** The parameter's name, as the core names it. */
  readonly name: ScalarName;
  /** What the number input multiplies the value by: 100 for a share that reads as a percent. */
  readonly scale: 1 | 100;
  /** The step of the slider, in the shown unit. */
  readonly step: number;
  /** The fewest decimals that the value shows. */
  readonly decimals: number;
  /** Which points the line under the value states: a target's lead or an answer's weight. */
  readonly points?: 'lead' | 'answer' | undefined;
}

const decimal = (name: ScalarName, step: number, decimals = 2): ScalarShape => ({
  name,
  scale: 1,
  step,
  decimals,
});
const whole = (name: ScalarName): ScalarShape => decimal(name, 1, 0);
const share = (name: ScalarName): ScalarShape => ({ name, scale: 100, step: 1, decimals: 0 });

/** The groups of parameters, in the order of the Figma's frame 793:106668. */
export const GROUPS = {
  confidence: [
    { ...decimal('ordinary_target', 0.005), points: 'lead' },
    { ...decimal('sensitive_target', 0.005), points: 'lead' },
  ],
  people: [
    whole('minimum_agreeing_people'),
    { ...decimal('annotator_starting_reliability', 0.01), points: 'answer' },
    { ...decimal('expert_starting_reliability', 0.005), points: 'answer' },
  ],
  weights: [
    decimal('animal_answer_weight', 0.05),
    decimal('blank_answer_weight', 0.05),
    whole('blank_minimum_annotators'),
    decimal('detector_blank_weight', 0.01),
  ],
  experts: [
    whole('answers_before_experts'),
    whole('sensitive_species_experts'),
    whole('annotators_beside_one_expert'),
  ],
  count: [share('count_tolerance_share')],
  audit: [share('blank_audit_share'), share('audit_line'), share('random_check_share')],
  boxes: [decimal('box_match_overlap', 0.05)],
} as const satisfies Record<string, readonly ScalarShape[]>;

/**
 * Gives what the screen multiplies a parameter's value by.
 *
 * @param parameter - The parameter, as the core names it.
 * @returns 100 for a share that reads as a percent, else 1.
 */
export function scaleOf(parameter: string): 1 | 100 {
  const shapes: readonly ScalarShape[] = Object.values(GROUPS).flat();
  return shapes.find((each) => each.name === parameter)?.scale ?? 1;
}

/**
 * Writes a number with the decimal comma of Spanish.
 *
 * @param value - The number.
 * @param decimals - The fewest decimals to show; six at most are kept.
 * @returns The number, such as «0,80».
 */
export function formatNumber(value: number, decimals = 0): string {
  const trimmed = String(Number(value.toFixed(6)));
  const [units = '', fraction = ''] = trimmed.split('.');
  const padded = fraction.padEnd(decimals, '0');
  return padded === '' ? units : `${units},${padded}`;
}

/**
 * Reads a number that she typed, with a comma or a point.
 *
 * @param text - The typed text.
 * @returns The number, or nothing when the text is no number.
 */
export function parseNumber(text: string): number | undefined {
  return /^\s*-?\d+([.,]\d+)?\s*$/.test(text) ? Number(text.replace(',', '.')) : undefined;
}

/**
 * Writes a probability as a percent rounded down, so a field below its target never shows the
 * target (UC-37, rules).
 *
 * @param probability - A probability from 0 to 1.
 * @returns The percent with at least one decimal, such as «97,0 %».
 */
export function percentDown(probability: number): string {
  // The product of a probability and 10,000 may fall a hair under the whole number it stands for.
  const hundredths = Math.floor(probability * 10_000 + 1e-6);
  return `${formatNumber(hundredths / 100, 1)} %`;
}

/**
 * Gives the points of lead that stand for a probability, the log-odds that the vote adds
 * (D-691).
 *
 * @param probability - A probability above 0 and below 1.
 * @returns The points, such as «2,94», or nothing outside that range.
 */
export function pointsOf(probability: number): string | undefined {
  return probability > 0 && probability < 1
    ? formatNumber(Number(Math.log(probability / (1 - probability)).toFixed(2)), 2)
    : undefined;
}

/**
 * Reads the two ends of a range as the core writes it, «0.51 to 0.995».
 *
 * @param range - The range of the core.
 * @returns The two ends, or nothing for a range of another form.
 */
export function rangeEnds(range: string): readonly [number, number] | undefined {
  const [, low, high] = /^(-?[\d.]+) to (-?[\d.]+)$/.exec(range) ?? [];
  return low === undefined || high === undefined ? undefined : [Number(low), Number(high)];
}

// A list category that protects a species on its own (D-696).
const VULNERABLE_OR_WORSE: ReadonlySet<ThreatCategory> = new Set([
  'Extinct',
  'Extinct in the Wild',
  'Critically Endangered',
  'Endangered',
  'Vulnerable',
]);

/**
 * Lists the species that a version or her entry gives as Vulnerable or worse, which PACHA keeps
 * sensitive (D-696). The core counts both, so a category that she lowers now frees the species
 * only in a later version.
 *
 * @param versions - The parameters whose categories count.
 * @returns The species that stay sensitive.
 */
export function listedSpecies(...versions: readonly RuleParameters[]): ReadonlySet<string> {
  return new Set(
    versions
      .flatMap((version) => version.threat_categories)
      .filter((threat) =>
        [threat.iucn, threat.national].some(
          (category) => category !== null && VULNERABLE_OR_WORSE.has(category),
        ),
      )
      .map((threat) => threat.species),
  );
}

/**
 * Enters the categories of one species. A species that either list gives as Vulnerable or worse
 * joins the sensitive species; no species leaves them here, since only she removes one (D-696).
 *
 * @param draft - The parameters she is setting.
 * @param threat - The species with its two categories.
 * @returns The parameters with the categories entered.
 */
export function withCategories(draft: RuleParameters, threat: SpeciesThreat): RuleParameters {
  const next: RuleParameters = {
    ...draft,
    threat_categories: [
      ...draft.threat_categories.filter((each) => each.species !== threat.species),
      threat,
    ],
  };
  const listed = listedSpecies(next).has(threat.species);
  const species = new Set(draft.sensitive_species);
  if (listed) {
    species.add(threat.species);
  }
  return { ...next, sensitive_species: [...species] };
}

/**
 * Enters the category that one expert's proposal gives a species (UC-37 V2).
 *
 * @param draft - The parameters she is setting.
 * @param proposal - The proposal she accepts.
 * @returns The parameters with the category entered and the species protected when listed.
 */
export function withProposal(
  draft: RuleParameters,
  proposal: Pick<Schemas['ThreatCategoryProposalView'], 'species' | 'threat_list' | 'category'>,
): RuleParameters {
  const list = proposal.threat_list === 'IUCN' ? 'iucn' : 'national';
  return withCategories(draft, {
    ...threatOf(draft, proposal.species),
    [list]: proposal.category,
  });
}

/**
 * Gives the categories that a set of parameters holds for one species.
 *
 * @param parameters - The parameters.
 * @param species - The species.
 * @returns The species' setting, empty when the parameters hold none.
 */
export function threatOf(parameters: RuleParameters, species: string): SpeciesThreat {
  return (
    parameters.threat_categories.find((each) => each.species === species) ?? {
      species,
      iucn: null,
      national: null,
      sensitive: parameters.sensitive_species.includes(species),
    }
  );
}

// The lists that hold one setting per field, species or group, each with the key of an entry.
const KEYED = {
  number_field_limits: (entry: NumberLimits) => entry.field,
  restricted_field_agreements: (entry: Schemas['RestrictedFieldAgreement']) => entry.field,
  // A group that she forms has no identifier until the version is signed, so its name is its key:
  // no two groups share a name (C44).
  accepted_ranks: (entry: Schemas['AcceptedRank']) => entry.species_group ?? entry.name,
  threat_categories: (entry: SpeciesThreat) => entry.species,
} as const;
const SETS = ['sensitive_species', 'accepted_proposals'] as const;

// JSON with the keys of each object in order, so two equal entries read the same. The mark
// `sensitive` of a species' categories is left out: the core derives it from the sensitive
// species when it stores a version (RuleSettings.of), so the entry that she sends and the one
// that comes back may differ in it alone. The species of a group are a set, which the core writes
// in any order.
function canonical(value: unknown): string {
  return JSON.stringify(value, (key, part: unknown) => {
    if (key === 'sensitive') {
      return undefined;
    }
    if (key === 'species' && Array.isArray(part)) {
      return [...(part as string[])].sort();
    }
    return part !== null && typeof part === 'object' && !Array.isArray(part)
      ? Object.fromEntries(Object.entries(part).sort(([a], [b]) => a.localeCompare(b)))
      : part;
  });
}

function rebaseList<Entry>(
  key: (entry: Entry) => string,
  old: readonly Entry[],
  draft: readonly Entry[],
  next: readonly Entry[],
): Entry[] {
  const before = new Map(old.map((entry) => [key(entry), canonical(entry)]));
  const hers = new Map(
    draft
      .filter((entry) => before.get(key(entry)) !== canonical(entry))
      .map((entry) => [key(entry), entry]),
  );
  const merged = next.map((entry) => hers.get(key(entry)) ?? entry);
  const present = new Set(next.map(key));
  return [...merged, ...[...hers].filter(([id]) => !present.has(id)).map(([, entry]) => entry)];
}

/**
 * Moves her changes from the version she read onto another version, so that another
 * coordinator's changes stay unless she changed the same value (UC-37 E2 and E3).
 *
 * @param old - The parameters of the version she read.
 * @param draft - Her parameters, set over that version.
 * @param next - The parameters of the version now in force.
 * @returns The parameters of the version in force with each of her changes entered over them.
 */
export function rebase(
  old: RuleParameters,
  draft: RuleParameters,
  next: RuleParameters,
): RuleParameters {
  const result: Record<string, unknown> = { ...next };
  for (const [name, value] of Object.entries(draft)) {
    if (typeof value !== 'object' && value !== old[name as ScalarName]) {
      result[name] = value;
    }
  }
  for (const [name, key] of Object.entries(KEYED)) {
    const list = name as keyof typeof KEYED;
    result[list] = rebaseList(
      key as (entry: unknown) => string,
      old[list],
      draft[list],
      next[list],
    );
  }
  for (const name of SETS) {
    const merged = new Set(next[name]);
    for (const added of draft[name].filter((id) => !old[name].includes(id))) {
      merged.add(added);
    }
    for (const removed of old[name].filter((id) => !draft[name].includes(id))) {
      merged.delete(removed);
    }
    result[name] = [...merged];
  }
  return result as RuleParameters;
}

/**
 * Says whether two sets of parameters hold the same values, whatever the order of their lists.
 *
 * @param one - The first parameters.
 * @param other - The second parameters.
 * @returns Whether no value differs.
 */
export function sameParameters(one: RuleParameters, other: RuleParameters): boolean {
  const shape = (parameters: RuleParameters): string =>
    canonical(
      Object.fromEntries(
        Object.entries(parameters).map(([name, value]) => [
          name,
          Array.isArray(value) ? value.map(canonical).sort() : value,
        ]),
      ),
    );
  return shape(one) === shape(other);
}

/** One value that her draft changes, for the sentence «Cambias N valores». */
export type Change =
  | { readonly kind: 'scalar'; readonly name: ScalarName; readonly before: number | boolean }
  | { readonly kind: 'species'; readonly added: string[]; readonly removed: string[] }
  | { readonly kind: 'categories'; readonly species: string }
  | { readonly kind: 'number'; readonly field: string }
  | { readonly kind: 'agreements'; readonly field: string }
  | { readonly kind: 'proposals'; readonly count: number };

/**
 * Lists what her draft changes in a version.
 *
 * @param base - The parameters of the version she reads.
 * @param draft - Her parameters.
 * @returns One change per value, species set, field or species that differs.
 */
export function changesOf(base: RuleParameters, draft: RuleParameters): Change[] {
  const changes: Change[] = [];
  for (const shape of Object.values(GROUPS).flat()) {
    if (base[shape.name] !== draft[shape.name]) {
      changes.push({ kind: 'scalar', name: shape.name, before: base[shape.name] });
    }
  }
  if (base.individual_needs_expert !== draft.individual_needs_expert) {
    const before = base.individual_needs_expert;
    changes.push({ kind: 'scalar', name: 'individual_needs_expert', before });
  }
  const added = draft.sensitive_species.filter((id) => !base.sensitive_species.includes(id));
  const removed = base.sensitive_species.filter((id) => !draft.sensitive_species.includes(id));
  if (added.length + removed.length > 0) {
    changes.push({ kind: 'species', added, removed });
  }
  const differing = <Entry>(
    key: (entry: Entry) => string,
    before: readonly Entry[],
    after: readonly Entry[],
  ): string[] => {
    const old = new Map(before.map((entry) => [key(entry), canonical(entry)]));
    return after.filter((entry) => old.get(key(entry)) !== canonical(entry)).map(key);
  };
  // A version holds an entry without categories for each species that she marks by hand, so
  // an entry that is absent reads as one without categories.
  for (const { species } of draft.threat_categories) {
    const before = threatOf(base, species);
    const after = threatOf(draft, species);
    if (before.iucn !== after.iucn || before.national !== after.national) {
      changes.push({ kind: 'categories', species });
    }
  }
  for (const field of differing(
    KEYED.number_field_limits,
    base.number_field_limits,
    draft.number_field_limits,
  )) {
    changes.push({ kind: 'number', field });
  }
  for (const field of differing(
    KEYED.restricted_field_agreements,
    base.restricted_field_agreements,
    draft.restricted_field_agreements,
  )) {
    changes.push({ kind: 'agreements', field });
  }
  const proposals = draft.accepted_proposals.filter((id) => !base.accepted_proposals.includes(id));
  if (proposals.length > 0) {
    changes.push({ kind: 'proposals', count: proposals.length });
  }
  return changes;
}

/**
 * Readies her parameters for the core. A number field with no highest value reaches the window
 * as null, which the core refuses on the way back. An untouched one is left out, since the new
 * version copies the setting that her parameters leave out (D-803).
 *
 * @param base - The parameters of the version she reads.
 * @param draft - Her parameters.
 * @returns The parameters to send, and the fields that she changed and left with no highest value.
 */
export function sendable(
  base: RuleParameters,
  draft: RuleParameters,
): { readonly parameters: RuleParameters; readonly withoutHighest: readonly string[] } {
  const open = (limits: NumberLimits): boolean => !Number.isFinite(limits.range_high);
  const old = new Map(base.number_field_limits.map((each) => [each.field, canonical(each)]));
  return {
    parameters: {
      ...draft,
      number_field_limits: draft.number_field_limits.filter((each) => !open(each)),
    },
    withoutHighest: draft.number_field_limits
      .filter((each) => open(each) && old.get(each.field) !== canonical(each))
      .map((each) => each.field),
  };
}
