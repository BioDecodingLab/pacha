/**
 * The choices that an import from a file and one from Epicollect share: the time zone of the
 * register and the surveys its deployments join (UC-13 V6, V9, D-785).
 */

import type { ReactNode } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { SelectField } from '../../components/SelectField.tsx';
import { computerOffset, OFFSET_CHOICES, offsetLabel } from '../deployments/deployment-view.ts';
import { failureText } from './calls.ts';
import { rememberedOffset } from './memory.ts';
import { TEXTS } from './texts.ts';

/** Her choices: the offset in minutes and the chosen surveys. */
export interface Choices {
  readonly offset: number;
  readonly surveys: readonly string[];
  /** The names of the chosen surveys, which the mapping page shows. */
  readonly surveyNames?: readonly string[];
}

/**
 * Gives the choices at their start: the last import's time zone, else this computer's.
 *
 * @returns The starting choices, with no survey.
 */
export function startingChoices(): Choices {
  return { offset: rememberedOffset() ?? computerOffset(new Date()), surveys: [] };
}

export interface ImportChoicesProps {
  readonly member: PersonId;
  readonly value: Choices;
  readonly onChange: (value: Choices) => void;
}

/**
 * Draws the time zone and the surveys.
 *
 * @param props - The coordinator, the choices and what a change does.
 * @returns The two fields.
 */
export function ImportChoices({ member, value, onChange }: ImportChoicesProps): ReactNode {
  const api = useLocalApi();
  const surveys: Loaded<readonly { survey: string; name: string }[]> = useLoaded(async () => {
    const result = await api.call('/field_register/list_surveys', { member });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, member);
  return (
    <>
      <SelectField
        label={TEXTS.choices.zone}
        options={OFFSET_CHOICES.map((minutes) => ({
          value: String(minutes),
          label: `UTC${offsetLabel(minutes)}`,
        }))}
        value={String(value.offset)}
        onValueChange={(next) => {
          onChange({ ...value, offset: Number(next) });
        }}
      />
      {surveys.kind === 'failed' ? <p role="alert">{surveys.message}</p> : null}
      {surveys.kind === 'ready' && surveys.value.length > 0 ? (
        <fieldset className="register-surveys">
          <legend>{TEXTS.choices.surveys}</legend>
          {surveys.value.map(({ survey, name }) => (
            <label key={survey}>
              <input
                type="checkbox"
                checked={value.surveys.includes(survey)}
                onChange={(event) => {
                  const rest = value.surveys.filter((chosen) => chosen !== survey);
                  const next = event.target.checked ? [...rest, survey] : rest;
                  onChange({
                    ...value,
                    surveys: next,
                    surveyNames: surveys.value
                      .filter((one) => next.includes(one.survey))
                      .map((one) => one.name),
                  });
                }}
              />
              {name}
            </label>
          ))}
        </fieldset>
      ) : null}
    </>
  );
}
