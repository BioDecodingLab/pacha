/**
 * Invented fields and species for the stories and tests of UC-43 (D-1082).
 *
 * `FieldsCore` fakes the core for the two pages: it answers each field's detail from the list it
 * holds, and a story or test replaces the answers that its flow needs.
 */

import type { components } from '../../../shared/api/schema.ts';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { NORA } from '../../api/sign-in-fixtures.ts';

type Schemas = components['schemas'];
type View = Schemas['ObservationFieldView'];
type Value = Schemas['FieldValueView'];

/** The invented coordinator, who is also an expert. */
export const COORDINATOR: SignedInPerson = personWith(['coordinator', 'expert']);

/** The invented expert, who restricts no field. */
export const EXPERT: SignedInPerson = personWith(['expert']);

/** The invented annotator, whom the screen tells that she defines no field. */
export const ANNOTATOR: SignedInPerson = personWith(['annotator']);

function personWith(roles: SignedInPerson['roles']): SignedInPerson {
  return {
    person: NORA.person as SignedInPerson['person'],
    organisation: '7d2e41c8-5b3a-4f19-a6c0-91e8d4b25f37',
    organisationName: 'Grupo Bosque Nublado',
    displayName: 'Nora Salcedo',
    roles,
    thisComputer: 'b3c1f0a7d94e2685',
  };
}

/** Makes the result of a call that succeeded. */
export function answered<P extends OperationPath>(answer: unknown): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer } as OperationResult<P>;
}

/** Makes the result of a call that the core refused with an exception. */
export function refused<P extends OperationPath>(
  exception: string,
  status = 409,
): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body: { exception } },
  } as unknown as OperationResult<P>;
}

function value(id: string, name: string, extra: Partial<Value> = {}): Value {
  return {
    value: id,
    name,
    scientific_name: null,
    status: 'Current',
    shown_first: false,
    identified_individually: false,
    answers: 0,
    earlier_names: [],
    definitions: [],
    name_translations: [],
    camtrap_term: null,
    ...extra,
  };
}

function view(field: string, name: string, extra: Partial<View> = {}): View {
  return {
    field,
    name,
    kind: 'list of values',
    description: null,
    depends_on: [],
    fixed: false,
    hidden: false,
    retired: false,
    readers: 'every member',
    several_values: false,
    answer_granularity: 'one answer per animal',
    unit: null,
    range: null,
    tolerance: null,
    name_translations: [],
    values: [],
    ...extra,
  };
}

/** The species list of the invented organisation. */
export const SPECIES = view('f-especie', 'Especie', {
  kind: 'species',
  values: [
    value('s-tapir', 'Tapir de montaña', {
      scientific_name: 'Tapirus pinchaque',
      shown_first: true,
      answers: 12,
    }),
    value('s-oso', 'Oso andino', {
      scientific_name: 'Tremarctos ornatus',
      identified_individually: true,
      answers: 4,
    }),
    value('s-zorro', 'Zorro andino', {
      scientific_name: 'Lycalopex culpaeus',
      earlier_names: ['Lobo de páramo'],
    }),
    value('s-comadreja', 'Comadrejas y afines', { scientific_name: 'Mustelidae' }),
  ],
});

/** «Qué hace», a list field whose answers take several values. */
export const DOING = view('f-hace', 'Qué hace', {
  several_values: true,
  values: [
    value('v-camina', 'Camina', { shown_first: true, answers: 40 }),
    value('v-come', 'Come', { shown_first: true }),
    value('v-descansa', 'Descansa', { answers: 3 }),
  ],
});

/** «Cuántos», one of PACHA's fixed fields. */
export const COUNT = view('f-cuantos', 'Cuántos', {
  kind: 'number',
  fixed: true,
  unit: 'animales',
  range: { lowest: 1, highest: 30 },
  tolerance: 0,
  several_values: null,
});

/** A number field of the organisation. */
export const TAIL = view('f-cola', 'Largo de la cola', {
  kind: 'number',
  unit: 'cm',
  range: { lowest: 0, highest: 120 },
  tolerance: 2,
  // The core gives the dependencies by name.
  depends_on: ['Especie'],
});

/** A restricted field whose mark admits the coordinator. */
export const NEST = view('f-nido', 'Lugar de la madriguera', {
  readers: 'coordinators only',
  values: [value('v-cueva', 'Cueva', { answers: 2 })],
});

/** The fields in the order of the core's list. */
export const ALL_FIELDS: readonly View[] = [SPECIES, COUNT, DOING, TAIL, NEST];

function listItem(each: View): Schemas['ObservationFieldListItem'] {
  return {
    field: each.field,
    name: each.name,
    hidden: each.hidden,
    current_values: each.values.filter((v) => v.status === 'Current').length,
    retired_values: each.values.filter((v) => v.status === 'Retired').length,
  };
}

/** A fake core of the two pages of UC-43. */
export class FieldsCore extends FakeLocalApi {
  #fields: readonly View[];

  constructor(fields: readonly View[] = ALL_FIELDS) {
    super();
    this.#fields = fields;
    this.answer('/annotation/list_observation_fields', answered(fields.map(listItem)));
    this.answer('/annotation/count_proposals_naming', answered(0));
  }

  /** Changes one field, as an act would, so that the next read shows it changed. */
  change(changed: View): void {
    this.#fields = this.#fields.map((each) => (each.field === changed.field ? changed : each));
  }

  /** Removes one field, as its deletion would. */
  remove(field: string): void {
    this.#fields = this.#fields.filter((each) => each.field !== field);
    this.answer('/annotation/list_observation_fields', answered(this.#fields.map(listItem)));
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    // The call is recorded even where this class answers it.
    const answer = super.call(path, input);
    if (path !== '/annotation/get_observation_field') {
      return answer;
    }
    const { field } = input as { readonly field: string };
    return Promise.resolve(answered<P>(this.#fields.find((each) => each.field === field)));
  }
}
