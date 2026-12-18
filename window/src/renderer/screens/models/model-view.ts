/**
 * The rules of the models screen: which models a search and the filters keep, and where a
 * model came from (UC-27 main step 1, UC-28 V1.1 and V4.1).
 *
 * The window filters the models that `list_registered_models` gave, so a change of filter costs
 * no call. The core already orders the rows by state, name, version and size (LM6 of
 * `docs/design/models-and-datasets.md`), so no rule here sorts them.
 */

import type { components } from '../../../shared/api/schema.ts';
import { foldText } from '../../text/fold-text.ts';

type Schemas = components['schemas'];

/** One model of the organisation, as the core lists it. */
export type ModelRow = Schemas['RegisteredModelRow'];

/** The identifier of a model, as the core's ModelId writes it; no other identifier passes as one. */
export type ModelId = string & { readonly brand: 'ModelId' };

/**
 * Marks a text that the core gave as a model's identifier.
 *
 * The core lists every identifier, so the window checks none of them here.
 *
 * @param text - The `model` field of a row of the list.
 * @returns The same text, typed as a model's identifier.
 */
export function modelId(text: string): ModelId {
  return text as ModelId;
}

/** The state of a model in its life: Registered, Accepted, Current, Superseded or Rejected. */
export type ModelState = Schemas['ModelState'];

/** What a model does: a detector draws boxes, and a classifier names the values of a field. */
export type ModelKind = Schemas['ModelKind'];

/** The states in the order that the core lists them, which the filter menu keeps. */
export const STATE_ORDER: readonly ModelState[] = [
  'Current',
  'Accepted',
  'Registered',
  'Superseded',
  'Rejected',
];

/** The kinds in the order that the filter menu lists them. */
export const KIND_ORDER: readonly ModelKind[] = ['Detector', 'Classifier'];

/** What a person typed and ticked to narrow the list. */
export interface ModelFilter {
  /** The typed text; every word of it must occur in the model's name, version, size or origin. */
  readonly text: string;
  /** The ticked kinds; none ticked keeps every kind. */
  readonly kinds: readonly ModelKind[];
  /** The ticked states; none ticked keeps every state. */
  readonly states: readonly ModelState[];
}

/**
 * Where a model came from, which the column «Origen» words: made by a training run of PACHA, with
 * the dataset version when it is known; imported from a named public source; or imported from a
 * file, which is never a public model (D-920).
 */
export type ModelOrigin =
  | { readonly kind: 'trained here'; readonly datasetVersion: string | null }
  | { readonly kind: 'public'; readonly source: string }
  | { readonly kind: 'file' };

/**
 * Tells where a model came from.
 *
 * A model that a training run made wins over a public source, because an imported model never
 * has a training run of its own (LM5 of `docs/design/models-and-datasets.md`).
 *
 * @param model - A row of the list.
 * @returns The origin the row's three fields tell.
 */
export function originOf(model: ModelRow): ModelOrigin {
  if (model.trained_here) {
    return { kind: 'trained here', datasetVersion: model.dataset_version_name };
  }
  if (model.public_source !== null) {
    return { kind: 'public', source: model.public_source };
  }
  return { kind: 'file' };
}

// The texts that the search reads: what the row shows, and the size and source that tell apart
// two models with one name and version (D-818).
function searchedText(model: ModelRow): string {
  return foldText(
    [
      model.model_name,
      model.model_version,
      model.model_size ?? '',
      model.public_source ?? '',
      model.dataset_version_name ?? '',
    ].join(' '),
  );
}

/**
 * Narrows the list by the person's search and filters.
 *
 * @param models - The models of the list, in the core's order.
 * @param filter - The search and the filters.
 * @returns The models that pass, in the list's order. Capitals and accents never matter, so
 *     «aguila» finds «Águila».
 */
export function filterModels(
  models: readonly ModelRow[],
  filter: ModelFilter,
): readonly ModelRow[] {
  const words = foldText(filter.text)
    .split(/\s+/u)
    .filter((word) => word !== '');
  return models.filter((model) => {
    const searched = searchedText(model);
    return (
      words.every((word) => searched.includes(word)) &&
      (filter.kinds.length === 0 || filter.kinds.includes(model.model_kind)) &&
      (filter.states.length === 0 || filter.states.includes(model.state))
    );
  });
}
