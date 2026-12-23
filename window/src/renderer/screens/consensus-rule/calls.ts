/**
 * How the consensus rule page reads the core: what it loads at its start, the names of the
 * species and fields, and the words of a failed call.
 *
 * Reading and wording a failure stay apart from the page's rules, so the page only says what it
 * reads (C15 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import type { FailedCall, Loaded } from '../../api/loaded.ts';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** What the page needs before it can show the rule. */
export interface RuleData {
  readonly version: Schemas['ConsensusRuleVersion'];
  readonly infos: readonly Schemas['RuleParameterInfo'][];
  readonly proposals: readonly Schemas['ThreatCategoryProposalView'][];
}

/** A species as the page names it. */
export interface SpeciesName {
  readonly name: string;
  readonly scientificName: string | null;
  /** Whether the value is still offered, so that she may add it to the sensitive species. */
  readonly current: boolean;
}

/** The names of species and fields, which other reads than the rule's give (D-1114). */
export interface Names {
  readonly species: ReadonlyMap<string, SpeciesName>;
  readonly fields: ReadonlyMap<string, string>;
  /** The unit of each number field that has one, such as «m». */
  readonly units: ReadonlyMap<string, string>;
  /** Every value of every field, which the calibration's audit names (UC-47 main.2). */
  readonly values: ReadonlyMap<string, string>;
}

/** The names, or why the page has none. */
export type NameState = Loaded<Names> | { readonly kind: 'notBuilt' };

/**
 * Words a failed call for the person.
 *
 * @param result - The failed call.
 * @returns The text that the page shows.
 */
export function failureText(result: FailedCall): string {
  const { failures } = TEXTS;
  switch (result.outcome) {
    case CallOutcome.CoreUnavailable:
      return failures.noCore;
    case CallOutcome.NotSent:
      return failures.notSent;
    case CallOutcome.Refused:
      switch (result.refusal.status) {
        case 403:
          return failures.role;
        case 404:
          return failures.unknown;
        case 501:
          return TEXTS.notBuilt;
        case 503:
          return failures.unavailable;
        default:
          return failures.fault;
      }
  }
}

/**
 * Reads the rule in force, its parameters and the waiting proposals. The core names the
 * people in these answers by their display names, so no other read is needed.
 *
 * @param api - The local API.
 * @param coordinator - The person who reads.
 * @returns What the page needs, or why the rule cannot be read.
 */
export async function readRule(api: LocalApi, coordinator: PersonId): Promise<Loaded<RuleData>> {
  const [version, infos, proposals] = await Promise.all([
    api.call('/annotation/get_consensus_rule', { coordinator }),
    api.call('/annotation/list_rule_parameters', { coordinator }),
    api.call('/annotation/list_threat_category_proposals', { coordinator }),
  ]);
  if (version.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(version) };
  }
  if (infos.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(infos) };
  }
  if (proposals.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(proposals) };
  }
  return {
    kind: 'ready',
    value: { version: version.answer, infos: infos.answer, proposals: proposals.answer },
  };
}

/**
 * Reads the names of the species and of the organisation's fields. A species' identifier is
 * that of its value in the field of the kind species (D-1114).
 *
 * @param api - The local API.
 * @param member - The person who reads.
 * @returns The names, that the core does not build the reads yet, or why they failed.
 */
export async function readNames(api: LocalApi, member: PersonId): Promise<NameState> {
  const listed = await api.call('/annotation/list_observation_fields', { member });
  if (listed.outcome !== CallOutcome.Done) {
    return notNamed(listed);
  }
  const views = await Promise.all(
    listed.answer.map((item) =>
      api.call('/annotation/get_observation_field', { member, field: item.field }),
    ),
  );
  const species = new Map<string, SpeciesName>();
  const fields = new Map<string, string>();
  const units = new Map<string, string>();
  const values = new Map<string, string>();
  for (const view of views) {
    if (view.outcome !== CallOutcome.Done) {
      return notNamed(view);
    }
    fields.set(view.answer.field, view.answer.name);
    if (view.answer.unit !== null) {
      units.set(view.answer.field, view.answer.unit);
    }
    for (const value of view.answer.values) {
      // A species is written with its scientific name (CODING_RULES, section 3), and the core
      // gives that name for no other value.
      const scientific = value.scientific_name === null ? '' : ` (${value.scientific_name})`;
      values.set(value.value, value.name + scientific);
    }
    if (view.answer.kind === 'species') {
      for (const value of view.answer.values) {
        species.set(value.value, {
          name: value.name,
          scientificName: value.scientific_name,
          current: value.status === 'Current',
        });
      }
    }
  }
  return { kind: 'ready', value: { species, fields, units, values } };
}

function notNamed(result: FailedCall): NameState {
  return result.outcome === CallOutcome.Refused && result.refusal.status === 501
    ? { kind: 'notBuilt' }
    : { kind: 'failed', message: failureText(result) };
}
