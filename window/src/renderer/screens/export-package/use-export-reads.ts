/**
 * The two reads that the form needs before and while she fills it: the surveys and the default
 * licences at the start, and the surveys' facts once she chooses a scope.
 *
 * Reading stays apart from the form's rules (C15 of D-1066), so the form says only what it shows.
 */

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { failureText, type Loaded, useLoaded } from './calls.ts';
import type { SurveyId, SurveyItem } from './export-form.ts';
import type { SurveyFacts } from './scope-view.ts';

/** The two licences that every export starts with. */
export type DefaultLicences = components['schemas']['DefaultLicences'];

/** What the form needs before it opens: the surveys to choose from and the default licences. */
export interface Setup {
  /** Every survey of the organisation, as `list_surveys` gives them. */
  readonly surveys: readonly SurveyItem[];
  /** The licences that the organisation set, empty texts while it set none. */
  readonly defaults: DefaultLicences;
}

/**
 * Reads the surveys and the default licences of the organisation (UC-11 main step 1, V4.2).
 *
 * @param member - The coordinator, or none before she enters.
 * @param retries - Raised by the screen to read again after a failure.
 * @returns The state of the read; it fails with the words of the first call that failed.
 */
export function useSetup(member: PersonId | undefined, retries: number): Loaded<Setup> {
  const api = useLocalApi();
  return useLoaded(
    async () => {
      if (member === undefined) {
        return {
          kind: 'ready',
          value: { surveys: [], defaults: { data_licence: '', media_licence: '' } },
        };
      }
      const [surveys, defaults] = await Promise.all([
        api.call('/field_register/list_surveys', { member }),
        api.call('/publication/get_default_licences', { coordinator: member }),
      ]);
      if (surveys.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(surveys) };
      }
      if (defaults.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(defaults) };
      }
      return { kind: 'ready', value: { surveys: surveys.answer, defaults: defaults.answer } };
    },
    `${member ?? ''}/${String(retries)}`,
  );
}

/**
 * Reads the chosen surveys, whose contributors and sampling design the package carries.
 *
 * @param member - The coordinator, or none before she enters.
 * @param chosen - The surveys of the scope.
 * @returns The surveys in the order chosen; it fails with the words of the first call that failed.
 */
export function useSurveyFacts(
  member: PersonId | undefined,
  chosen: readonly SurveyId[],
): Loaded<readonly SurveyFacts[]> {
  const api = useLocalApi();
  return useLoaded(
    async () => {
      if (member === undefined || chosen.length === 0) {
        return { kind: 'ready', value: [] };
      }
      const results = await Promise.all(
        chosen.map((survey) => api.call('/field_register/get_survey', { member, survey })),
      );
      const facts: SurveyFacts[] = [];
      for (const result of results) {
        if (result.outcome !== CallOutcome.Done) {
          return { kind: 'failed', message: failureText(result) };
        }
        facts.push(result.answer);
      }
      return { kind: 'ready', value: facts };
    },
    `${member ?? ''}/${chosen.join(',')}`,
  );
}
