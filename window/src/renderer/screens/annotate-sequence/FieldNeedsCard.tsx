/**
 * The panel once her new answer is saved: what each asked field of the sequence still needs to
 * become Final again (UC-02 V10 step 4; D-943).
 *
 * No frame draws it. «Seguir con el lote» goes back to the batch, whose question to end it comes
 * again once nothing is left to answer (UC-02 V10 step 5).
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { useAnswerTo } from '../../api/loaded.ts';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { fieldName, type FieldToAnswer } from './answer-draft.ts';
import type { FieldNeed } from './earlier-sequence.ts';
import { failure } from './failure.ts';
import { REVISE_TEXTS } from './revise-texts.ts';
import { TEXTS } from './texts.ts';

import './answer-panel.css';
import './revise.css';

/** What the panel needs. */
export interface FieldNeedsCardProps {
  readonly annotator: string;
  /** The sequence she answered again. */
  readonly sequence: string;
  /** The fields that her batch asks. */
  readonly fields: readonly FieldToAnswer[];
  readonly onCarryOn: () => void;
}

function lineOf(field: FieldToAnswer, need: FieldNeed | undefined): string {
  const name = fieldName(field);
  if (need?.state === 'Final') {
    return REVISE_TEXTS.final(name);
  }
  // A field that no count tells, such as one with no row yet, says only that it is not Final.
  return need === undefined || need.answers_still_needed === 0
    ? REVISE_TEXTS.notFinal(name)
    : REVISE_TEXTS.missing(name, need.answers_still_needed);
}

/**
 * Reads the needs of the sequence and lists them by field.
 *
 * @param props - Her, the sequence, the fields and the way back to the batch.
 * @returns The panel, whose heading takes the focus once it shows (WCAG 2.2 criterion 2.4.3).
 */
export function FieldNeedsCard({
  annotator,
  sequence,
  fields,
  onCarryOn,
}: FieldNeedsCardProps): ReactNode {
  const api = useLocalApi();
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  const [attempt, setAttempt] = useState(0);
  const question = `${annotator}/${sequence}/${String(attempt)}`;
  const needs = useAnswerTo<readonly FieldNeed[]>(question, async () => {
    const result = await api.call('/annotation/list_field_needs', { annotator, sequence });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failure(result) };
  });
  return (
    <div className="answer-panel revise-panel">
      <h2 ref={heading} className="revise-panel__heading" tabIndex={-1}>
        {REVISE_TEXTS.needsTitle}
      </h2>
      <p role="status" className="revise-panel__explanation">
        {REVISE_TEXTS.saved}
      </p>
      {needs.kind === 'failed' ? (
        <>
          <p role="alert">{needs.message}</p>
          <div>
            <Button
              variant={ButtonVariant.Soft}
              onClick={() => {
                // The button leaves while the core is asked again, so the heading takes the focus.
                heading.current?.focus();
                setAttempt((count) => count + 1);
              }}
            >
              {TEXTS.retry}
            </Button>
          </div>
        </>
      ) : null}
      {needs.kind === 'ready' ? (
        <ul className="revise-panel__needs">
          {fields.map((field) => (
            <li key={field.field}>
              {lineOf(
                field,
                needs.value.find((one) => one.field === field.field),
              )}
            </li>
          ))}
        </ul>
      ) : null}
      <div>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="arrow-right" />}
          onClick={onCarryOn}
        >
          {REVISE_TEXTS.carryOn}
        </Button>
      </div>
    </div>
  );
}
