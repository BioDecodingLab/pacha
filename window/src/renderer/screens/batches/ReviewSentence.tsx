/** The sentence and the counts of a review partition (frame 237:23053, UC-06 V5). */

import type { ReactNode } from 'react';

import { Glyph } from '../../components/icons.tsx';
import type { PartitionDraft, PartitionProposal } from './partition-view.ts';
import { LockLines, PeriodMenu, type PhraseCardProps, ScopeChoiceMenu } from './PhraseCard.tsx';
import { PhraseMenu, PhraseOptions } from './PhraseMenu.tsx';
import { OFFERED_REASONS, REASONS, REVIEW } from './review-texts.ts';
import { SizeMenu } from './SizeMenu.tsx';
import { doubtsEntering, groupLine, reviewLeftOut } from './review-view.ts';
import { ENTERING, PHRASE } from './texts.ts';
import type { PartitionState } from './use-partition.ts';

// The label of a chip that opens a menu: what she chose, or the words that add a choice.
function chipAnswer(chosen: readonly string[], empty: string): string {
  return chosen.length === 0 ? empty : chosen.join(', ');
}

/**
 * Draws the sentence that asks for review batches.
 *
 * @param props - The sentence, the choices, the places, the fields of the level, the other locks
 *   and the reminder that brought her.
 * @returns The sentence with its filters.
 */
export function ReviewSentence(props: PhraseCardProps): ReactNode {
  const { draft, onDraft, choices, places, fields, otherLocks, reminded } = props;
  const survey = choices.surveys.find((item) => item.survey === draft.survey);
  const criterion = draft.criterion === 'BySurvey' ? 'BySurvey' : 'BySpeciesGroup';
  const names = new Map(fields.map((field) => [field.field, field.name]));
  const reasonsChosen = draft.reasons.map((reason) => REASONS[reason]);
  return (
    <>
      {reminded === undefined ? null : (
        <p className="phrase-reminder" role="status">
          <Glyph name="lightbulb" />
          {REVIEW.reminded(reminded)}
        </p>
      )}
      <div className="phrase-sentence">
        <span>{REVIEW.lead}</span>
        <PhraseMenu label={PHRASE.surveyLabel} answer={survey?.name ?? PHRASE.surveyPrompt}>
          <PhraseOptions
            legend={PHRASE.surveyLabel}
            options={choices.surveys.map((item) => ({ value: item.survey, label: item.name }))}
            chosen={draft.survey === undefined ? [] : [draft.survey]}
            onChoose={([chosen]) => {
              onDraft({ ...draft, survey: chosen, stations: [], deployments: [], fields: [] });
            }}
          />
        </PhraseMenu>
        <span>{REVIEW.in}</span>
        {/* A prioritised set holds sequences to annotate, never doubts (UC-06 V3, V5.2). */}
        <ScopeChoiceMenu
          draft={draft}
          onDraft={onDraft}
          places={places}
          choices={{ ...choices, set: undefined }}
          otherLocks={otherLocks}
          scopeOpen={props.scopeOpen}
          onScopeOpen={props.onScopeOpen}
        />
        <span>{REVIEW.from}</span>
        <PeriodMenu draft={draft} onDraft={onDraft} />
        <span>{REVIEW.by}</span>
        <PhraseMenu label={PHRASE.criterionLabel} answer={REVIEW.criteria[criterion]}>
          <PhraseOptions
            legend={PHRASE.criterionLabel}
            options={Object.entries(REVIEW.criteria).map(([value, label]) => ({ value, label }))}
            chosen={[criterion]}
            onChoose={([chosen]) => {
              onDraft({ ...draft, criterion: chosen as PartitionDraft['criterion'] });
            }}
          />
        </PhraseMenu>
        <span>{REVIEW.of}</span>
        <SizeMenu draft={draft} onDraft={onDraft} invalid={props.sizeError !== undefined} />
        <span>{PHRASE.end}</span>
      </div>
      {props.sizeError === undefined ? null : (
        <p className="phrase-help phrase-help--error" role="alert">
          <Glyph name="warning" />
          {props.sizeError}
        </p>
      )}
      <p className="phrase-help">{criterion === 'BySurvey' ? REVIEW.surveys : REVIEW.groups}</p>
      <LockLines otherLocks={otherLocks} places={places} choices={choices} />
      <div className="phrase-chips">
        <PhraseMenu
          variant="chip"
          label={REVIEW.reasonLabel}
          answer={chipAnswer(reasonsChosen, REVIEW.addReason)}
        >
          <PhraseOptions
            several
            legend={REVIEW.reasonLabel}
            options={OFFERED_REASONS.map((reason) => ({ value: reason, label: REASONS[reason] }))}
            chosen={draft.reasons}
            onChoose={(reasons) => {
              onDraft({ ...draft, reasons: reasons as PartitionDraft['reasons'] });
            }}
          />
        </PhraseMenu>
        <PhraseMenu
          variant="chip"
          label={REVIEW.fieldLabel}
          answer={chipAnswer(
            draft.fields.map((id) => names.get(id) ?? id.slice(0, 8)),
            REVIEW.addField,
          )}
        >
          <PhraseOptions
            several
            legend={REVIEW.fieldLabel}
            // A field Final everywhere may still hold a doubt, such as a sensitive species or
            // the random check, so only a restricted field is refused (UC-06 V5.2, V5.4).
            options={fields
              .filter((field) => field.refusal !== 'Restricted')
              .map((field) => ({ value: field.field, label: field.name }))}
            chosen={draft.fields}
            onChoose={(chosen) => {
              onDraft({ ...draft, fields: chosen });
            }}
          />
        </PhraseMenu>
      </div>
      <p className="phrase-help">{REVIEW.reasonsList}</p>
      <p className="phrase-note">
        <Glyph name="info" />
        {REVIEW.note}
      </p>
    </>
  );
}

/**
 * Draws what enters a review partition, counted in doubtful fields.
 *
 * @param props - The state of the proposal, the size and the counts.
 * @returns The panel «Entran».
 */
export function ReviewEntering({
  state,
  size,
  badSize,
  figures,
}: {
  readonly state: PartitionState;
  readonly size: string;
  readonly badSize: boolean;
  readonly figures: PartitionProposal | undefined;
}): ReactNode {
  // Counts that no proposal gives hold no batch, and their entering figure is already one of
  // doubts (UC-06 E1, E3, E4).
  const entering =
    figures === undefined
      ? 0
      : figures.batches.length === 0
        ? figures.sequences_entering
        : doubtsEntering(figures);
  const out = figures?.left_out.reduce((total, group) => total + group.count, 0) ?? 0;
  const line = figures === undefined ? '' : groupLine(figures.batches);
  return (
    <section className="entering" aria-labelledby="entering-title">
      <h2 id="entering-title">
        <Glyph name="funnel" />
        {ENTERING.title}
      </h2>
      <p role="status" className="entering__status">
        {state.kind === 'proposing' ? ENTERING.proposing : null}
        {state.kind === 'idle' && figures === undefined ? ENTERING.waiting : null}
      </p>
      {figures === undefined ? null : (
        <>
          <dl>
            <div>
              <dt>{REVIEW.waiting}</dt>
              <dd>{entering + out}</dd>
            </div>
            {reviewLeftOut(figures).map((line) => (
              <div key={line.label}>
                <dt>{line.label}</dt>
                <dd>{`− ${String(line.count)}`}</dd>
              </div>
            ))}
          </dl>
          <p className="entering__total">
            <strong>{REVIEW.total(entering)}</strong>
            {badSize ? ENTERING.fixSize : null}
            {badSize || figures.batches.length === 0
              ? null
              : REVIEW.cut(figures.batches.length, Number(size))}
          </p>
          {line === '' ? null : <p className="entering__groups">{line}</p>}
          {entering === 0 ? <p role="alert">{REVIEW.nothing}</p> : null}
        </>
      )}
    </section>
  );
}
