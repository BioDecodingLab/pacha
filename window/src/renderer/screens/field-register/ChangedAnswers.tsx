/**
 * The visits whose Epicollect answers changed since PACHA registered them: each answer beside
 * the one PACHA holds, and her choice between them (UC-13 V14, D-656).
 */

import { type ReactNode, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Choice } from './Choice.tsx';
import { RebuildReview } from './RebuildReview.tsx';
import { MEANING_LABELS, TEXTS } from './texts.ts';
import { answerLabel } from './view.ts';

type Change = components['schemas']['VisitAnswerChange'];
type Source = components['schemas']['AnswerSource'];

export interface ChangedAnswersProps {
  readonly member: PersonId;
  readonly changes: readonly Change[];
  /** The offset of the import's zone, in minutes, in which the times show. */
  readonly offset: number;
  /** Runs once the core recorded her choices. */
  readonly onConfirmed: () => void;
  /** Runs when she leaves the changes for later. */
  readonly onSkip: () => void;
}

const keyOf = (change: Change): string => `${change.visit} ${change.question}`;

// The core names a question that no mapping holds by its meaning, such as «CameraOn».
const questionLabel = (question: string): string =>
  Object.entries(MEANING_LABELS).find(([meaning]) => meaning === question)?.[1] ?? question;

/**
 * Draws the changed answers and, once she chose each, what the deployments become.
 *
 * @param props - The coordinator, the changes and what follows.
 * @returns The dialog.
 */
export function ChangedAnswers({
  member,
  changes,
  offset,
  onConfirmed,
  onSkip,
}: ChangedAnswersProps): ReactNode {
  const [chosen, setChosen] = useState<ReadonlyMap<string, Source>>(new Map());
  // The core gives no Epicollect answer for one that only she corrected, so PACHA keeps her
  // correction and asks her for no choice (UC-13 V14.1, D-656).
  const open = changes.filter((change) => change.epicollect_answer !== null);
  const choices = open.flatMap((change) => {
    const source = chosen.get(keyOf(change));
    return source === undefined
      ? []
      : [{ visit: change.visit, question: change.question, chosen_source: source }];
  });
  return (
    <FrameDialog
      width="table"
      onClose={onSkip}
      title={TEXTS.changed.title}
      description={TEXTS.changed.description}
      icon={<Glyph name="arrows-clockwise" />}
    >
      {changes.map((change) => {
        const words = (answer: string): string => answerLabel(answer, offset);
        const label = questionLabel(change.question);
        const remote = change.epicollect_answer;
        return (
          <section key={keyOf(change)} className="register-card">
            <h3>{label}</h3>
            <dl className="register-facts">
              <dt>{TEXTS.changed.held}</dt>
              <dd>{words(change.held_answer) || TEXTS.changed.empty}</dd>
              {remote === null ? null : (
                <>
                  <dt>{TEXTS.changed.remote}</dt>
                  <dd>{words(remote) || TEXTS.changed.empty}</dd>
                </>
              )}
              {change.coordinator_answer === null ? null : (
                <>
                  <dt>{TEXTS.changed.corrected}</dt>
                  <dd>{words(change.coordinator_answer) || TEXTS.changed.empty}</dd>
                </>
              )}
            </dl>
            {remote === null ? (
              <p>{TEXTS.changed.unchanged}</p>
            ) : (
              <Choice
                label={label}
                options={[
                  { value: 'Epicollect', label: TEXTS.changed.takeRemote },
                  { value: 'Coordinator', label: TEXTS.changed.keep },
                ]}
                value={chosen.get(keyOf(change))}
                onChange={(value) => {
                  setChosen(new Map(chosen).set(keyOf(change), value as Source));
                }}
              />
            )}
          </section>
        );
      })}
      {choices.length === open.length ? (
        <RebuildReview
          member={member}
          changes={{
            answer_choices: choices,
            visit_corrections: [],
            visit_deletions: [],
            doubt_resolutions: [],
          }}
          refusal={TEXTS.changed.refused}
          onDone={onConfirmed}
        />
      ) : null}
      <div className="register-actions">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onSkip}>
          {TEXTS.changed.skip}
        </Button>
      </div>
    </FrameDialog>
  );
}
