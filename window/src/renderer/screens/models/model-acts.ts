/**
 * The rules of the two acts on a model's row: the change of its mapping and its deletion
 * (UC-28 V1 and V4, D-853, D-949).
 *
 * The rules are pure functions of what the core answers, so the flows only draw and call.
 */

import type { components } from '../../../shared/api/schema.ts';
import type { CategoryMapping, JobValue } from './import-model.ts';
import type { ModelRow } from './model-view.ts';

type Schemas = components['schemas'];

/** One use that keeps a model from deletion, as `list_model_uses` answers it. */
export type ModelUse = Schemas['ModelUseView'];

/** The model that a deletion removed, with the size of its weights in MB. */
export type ModelRemoval = Schemas['ModelRemoval'];

/**
 * Says whether the row offers the deletion of its model.
 *
 * UC-28 V1 deletes a model that was imported by mistake. A model that a training run made is
 * deleted from that run's screen (UC-29 V2), so its row does not offer the act. The core
 * refuses the deletion of an imported model that something uses (UC-28 E9).
 *
 * @param model - The row of the model.
 * @returns Whether the row draws «Borrar el modelo».
 */
export function canBeDeleted(model: ModelRow): boolean {
  return !model.trained_here;
}

/**
 * Names a model by its name, version and size, which identify it (D-818), in one line as UC-28
 * and the frames write it.
 *
 * @param model - The name, version and size; a model without a size has `null`.
 * @returns The label, such as «MegaDetector v6 large».
 */
export function fullModelName(model: {
  readonly model_name: string;
  readonly model_version: string;
  readonly model_size: string | null;
}): string {
  return [model.model_name, model.model_version, model.model_size ?? '']
    .filter((part) => part !== '')
    .join(' ');
}

/**
 * Lists the lines of a mapping whose value the practitioner changed.
 *
 * `update_category_mappings` takes only the categories that change, and each one stands for the
 * value she chose (UC-28 V4), so a line that she set back to its saved value is not sent.
 *
 * @param saved - The mapping that the core holds.
 * @param chosen - The value that she chose for each category that she touched.
 * @returns The changed lines, in the order of the saved mapping.
 */
export function changedLines(
  saved: readonly CategoryMapping[],
  chosen: ReadonlyMap<string, string>,
): CategoryMapping[] {
  return saved.flatMap((line) => {
    const value = chosen.get(line.model_category);
    return value === undefined || value === line.mapped_value
      ? []
      : [{ model_category: line.model_category, mapped_value: value }];
  });
}

/**
 * Lists the values that a category may map to.
 *
 * A retired value is offered to no category (UC-43). The value that the category maps to today
 * stays in its list even when retired, so the select names what she changes.
 *
 * @param values - Every value of the model's jobs, current and retired.
 * @param saved - The value that the category maps to today.
 * @returns The current values, with the saved one among them.
 */
export function choicesFor(values: readonly JobValue[], saved: string): readonly JobValue[] {
  return values.filter((value) => value.status === 'Current' || value.value === saved);
}
