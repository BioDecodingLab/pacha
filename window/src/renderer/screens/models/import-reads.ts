/**
 * How the import reads the core: the fields a model may fill, the public models, the values of a
 * field, the categories of the model, the dataset versions and the summary of a registered model.
 * It also reads what the warnings of UC-28 E3 and E4 and the refusals E1, E6 and E7 show.
 *
 * Each read belongs to the key that names its inputs, so an answer for an earlier model or field
 * never shows for the one that she chose since (UC-28 main step 1). Reading and wording a failure
 * stay apart from the dialog's rules (C15 of D-1066).
 */

import { useEffect, useEffectEvent, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { Loaded } from '../../api/loaded.ts';
import { failureText } from './calls.ts';
import {
  type DatasetVersion,
  type DownloadOutcome,
  type ImportWarnings,
  type JobValue,
  type ModelCategories,
  type ModelImportDeclaration,
  type ModelSummary,
  type ModelToImport,
  type TargetField,
  type ValidationFailure,
  warningsOf,
  type WeightsRoom,
} from './import-model.ts';
import { CHECK_FAILURES, READ_FAILURES, WARNING_FAILURES } from './import-texts.ts';

/** The state of a read that may wait for its inputs. */
export type Read<T> = Loaded<T> | { readonly kind: 'idle' };

/** The end of a read that the dialog awaits before it acts: its value, or why it failed. */
export type Answered<T> = Exclude<Loaded<T>, { readonly kind: 'loading' }>;

/**
 * Gives the list that a read holds.
 *
 * @param read - The state of a read of a list.
 * @returns The list once the read ended, and an empty list while it waits or failed.
 */
export function listOf<T>(read: Read<readonly T[]>): readonly T[] {
  return read.kind === 'ready' ? read.value : [];
}

/**
 * Reads the core whenever the key changes, and shows nothing but loading until the read of the
 * current key ends.
 *
 * `useLoaded` keeps the last answer while a new read runs, which suits a list that rereads after
 * a change. The dialog needs the opposite: the values of one field must never stand for another.
 *
 * @param key - Names the inputs of the read; none while an input is missing.
 * @param load - Reads the core and gives the state; the latest one runs.
 * @returns Idle without a key, loading until the read of the key ends, then its state.
 */
export function useRead<T>(key: string | undefined, load: () => Promise<Loaded<T>>): Read<T> {
  const [done, setDone] = useState<{ readonly key: string; readonly state: Loaded<T> }>();
  const run = useEffectEvent(load);
  useEffect(() => {
    if (key === undefined) {
      return undefined;
    }
    let current = true;
    void run().then((state) => {
      if (current) {
        setDone({ key, state });
      }
    });
    return () => {
      current = false;
    };
  }, [key]);
  if (key === undefined) {
    return { kind: 'idle' };
  }
  return done?.key === key ? done.state : { kind: 'loading' };
}

/**
 * Reads the fields that a model may fill (UC-28 main step 1).
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @returns The fields, or the words of the failure.
 */
export async function readTargetFields(
  api: LocalApi,
  member: PersonId,
): Promise<Loaded<readonly TargetField[]>> {
  const result = await api.call('/annotation/list_target_fields', { ml_practitioner: member });
  return result.outcome === CallOutcome.Done
    ? { kind: 'ready', value: result.answer }
    : { kind: 'failed', message: failureText(result, READ_FAILURES) };
}

/**
 * Reads the public models that this version of PACHA can download.
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @returns The rows of the table, or the words of the failure.
 */
export async function readPublicModels(
  api: LocalApi,
  member: PersonId,
): Promise<Loaded<readonly ModelToImport[]>> {
  const result = await api.call('/models/list_public_models', { ml_practitioner: member });
  return result.outcome === CallOutcome.Done
    ? { kind: 'ready', value: result.answer }
    : { kind: 'failed', message: failureText(result, READ_FAILURES) };
}

/**
 * Reads the values of a field, the current and the retired ones.
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @param job - The field's identifier.
 * @returns The values, or the words of the failure.
 */
export async function readJobValues(
  api: LocalApi,
  member: PersonId,
  job: string,
): Promise<Loaded<readonly JobValue[]>> {
  const result = await api.call('/annotation/list_job_values', { ml_practitioner: member, job });
  return result.outcome === CallOutcome.Done
    ? { kind: 'ready', value: result.answer }
    : { kind: 'failed', message: failureText(result, READ_FAILURES) };
}

/**
 * Reads the categories of the model: the ones that PACHA proposes a value for, and the ones that
 * match no value of the field (UC-28 E5).
 *
 * The two queries stand for one table, so a failure of either fails the read.
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @param model - The public model or the file.
 * @param job - The field's identifier.
 * @returns The categories, or the words of the failure.
 */
export async function readCategories(
  api: LocalApi,
  member: PersonId,
  model: ModelToImport,
  job: string,
): Promise<Loaded<ModelCategories>> {
  const input = { ml_practitioner: member, model_to_import: model, job };
  const [proposed, unmatched] = await Promise.all([
    api.call('/models/list_proposed_category_mappings', input),
    api.call('/models/list_unmatched_categories', input),
  ]);
  if (proposed.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(proposed, READ_FAILURES) };
  }
  if (unmatched.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(unmatched, READ_FAILURES) };
  }
  return { kind: 'ready', value: { proposed: proposed.answer, unmatched: unmatched.answer } };
}

/**
 * Reads what she must confirm before the import: what the licence restricts and what hardware the
 * model needs (UC-28 E3.1 and E4.1).
 *
 * The core asks nothing after the call, so a read that fails stops the import: she cannot confirm
 * a warning that she never saw.
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @param declaration - The declaration that she is about to send.
 * @returns The warnings, none when there is nothing to confirm, or the words of the failure.
 */
export async function readWarnings(
  api: LocalApi,
  member: PersonId,
  declaration: ModelImportDeclaration,
): Promise<Answered<ImportWarnings | undefined>> {
  const [restrictions, need] = await Promise.all([
    api.call('/models/get_licence_restriction', {
      ml_practitioner: member,
      licence: declaration.licence,
    }),
    api.call('/models/get_hardware_need', {
      ml_practitioner: member,
      model_to_import: declaration.model_to_import,
    }),
  ]);
  if (restrictions.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(restrictions, WARNING_FAILURES) };
  }
  if (need.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(need, WARNING_FAILURES) };
  }
  return { kind: 'ready', value: warningsOf(restrictions.answer, need.answer) };
}

/**
 * Reads the checks that the declared model fails (UC-28 E1.1).
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @param declaration - The declaration to check.
 * @returns The failures, or the words of why the check failed.
 */
export async function readValidationFailures(
  api: LocalApi,
  member: PersonId,
  declaration: ModelImportDeclaration,
): Promise<Answered<readonly ValidationFailure[]>> {
  const result = await api.call('/models/list_validation_failures', {
    ml_practitioner: member,
    declaration,
  });
  return result.outcome === CallOutcome.Done
    ? { kind: 'ready', value: result.answer }
    : { kind: 'failed', message: failureText(result, CHECK_FAILURES) };
}

/**
 * Reads the size of the weights and the free room of this computer (UC-28 E6.1).
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @param model - The model that the core refused.
 * @returns Both sizes, or none when the core cannot say.
 */
export async function readWeightsRoom(
  api: LocalApi,
  member: PersonId,
  model: ModelToImport,
): Promise<WeightsRoom | undefined> {
  const result = await api.call('/models/get_weights_room', {
    ml_practitioner: member,
    model_to_import: model,
  });
  return result.outcome === CallOutcome.Done ? result.answer : undefined;
}

/**
 * Reads how the download of the weights ended (UC-28 E7.1).
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @param model - The model whose download failed.
 * @returns How it ended, or none when this core knows of no failed download.
 */
export async function readDownloadOutcome(
  api: LocalApi,
  member: PersonId,
  model: ModelToImport,
): Promise<DownloadOutcome | undefined> {
  const result = await api.call('/models/get_download_outcome', {
    ml_practitioner: member,
    model_to_import: model,
  });
  return result.outcome === CallOutcome.Done ? result.answer : undefined;
}

/**
 * Reads the dataset versions in use, which she names when the model learned from the
 * organisation's photos (UC-28 V3).
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @returns The versions, newest first, or the words of the failure.
 */
export async function readDatasetVersions(
  api: LocalApi,
  member: PersonId,
): Promise<Loaded<readonly DatasetVersion[]>> {
  const result = await api.call('/models/get_dataset_version_listing', {
    member,
    survey: null,
    period: null,
    target_field: null,
  });
  return result.outcome === CallOutcome.Done
    ? { kind: 'ready', value: result.answer.versions }
    : { kind: 'failed', message: failureText(result, READ_FAILURES) };
}

/**
 * Reads what the core keeps of a registered model (UC-28 main step 2 and E2).
 *
 * @param api - The local API.
 * @param member - The ML practitioner.
 * @param model - The model's name, version and size.
 * @returns The summary, or the words of the failure.
 */
export async function readModelSummary(
  api: LocalApi,
  member: PersonId,
  model: { readonly name: string; readonly version: string; readonly size: string },
): Promise<Loaded<ModelSummary>> {
  const result = await api.call('/models/get_model_summary', {
    ml_practitioner: member,
    model_name: model.name,
    model_version: model.version,
    model_size: model.size,
  });
  return result.outcome === CallOutcome.Done
    ? { kind: 'ready', value: result.answer }
    : { kind: 'failed', message: failureText(result, READ_FAILURES) };
}
