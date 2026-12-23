/**
 * The audit in plain words: each field where a statistical model is surer of another value than
 * the rule, with the model that says so (UC-47 main.2, D-716, D-739).
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { percent, tail } from './calibration-view.ts';
import type { CalibrationNames } from './calls.ts';
import { MODELS, TEXTS } from './texts.ts';
import { useOpenedFields } from './use-calibration.ts';

type Schemas = components['schemas'];

/**
 * Words one finding by the sentence that the core chose for it.
 *
 * @param finding - The finding.
 * @param value - The name of the value that the surest model prefers.
 * @param line - The audit line, written as a percentage.
 * @returns The sentence.
 */
export function findingText(finding: Schemas['AuditFinding'], value: string, line: string): string {
  const model = MODELS[finding.found_by];
  const share = percent(finding.confidence);
  switch (finding.sentence) {
    case 'ModelsFindOneOtherValue':
      return TEXTS.audit.same(model, value, share, line);
    case 'ModelsFindSeveralOtherValues':
      return TEXTS.audit.several(model, value, share, line);
    default:
      return TEXTS.audit.one(model, value, share, line);
  }
}

/**
 * Draws the findings, once PACHA has recorded that she saw their fields.
 *
 * @param props - The person who reads, the findings, the names, the audit line and what to say
 *   once the record stands.
 * @returns The list, or why it does not show the values.
 */
export function AuditList({
  coordinator,
  findings,
  names,
  line,
  opened = null,
}: {
  readonly coordinator: PersonId;
  readonly findings: readonly Schemas['AuditFinding'][];
  readonly names: CalibrationNames;
  readonly line: number;
  readonly opened?: ReactNode;
}): ReactNode {
  const opening = useOpenedFields(coordinator, findings);
  if (opening !== 'opened') {
    return (
      <p className="calibration-note" role="status">
        {opening === 'opening' ? TEXTS.card.auditOpening : TEXTS.card.auditHidden}
      </p>
    );
  }
  return (
    <>
      <ul className="calibration-list">
        {findings.map((finding) => (
          <li key={finding.field}>
            <span className="calibration-list__title">
              {TEXTS.change.field(tail(finding.field))}
            </span>
            <span className="calibration-list__sub">
              {findingText(finding, names.value(finding.preferred_value), percent(line))}
            </span>
          </li>
        ))}
      </ul>
      {opened}
    </>
  );
}
