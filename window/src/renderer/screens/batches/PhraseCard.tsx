/**
 * The sentence that the coordinator builds, «Quiero lotes de … en … de …», with its filters,
 * the fields that the batches ask, and the count of the sequences that enter (UC-06 main.1,
 * main.2, frame 52:3183).
 */

import { type ReactNode, type SyntheticEvent, useId, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import type { components } from '../../../shared/api/schema.ts';
import type { Choices, FieldChoice, SurveyPlaces } from './calls.ts';
import {
  DIFFICULTIES,
  leftOutLines,
  type PartitionDraft,
  type PartitionFilters,
  type PartitionProposal,
  ScopeChoice,
  sentencePeriod,
  sequencesInScope,
  type Criterion,
} from './partition-view.ts';
import { lockedSentence, lockOver } from './locks.ts';
import { PhraseMenu, PhraseOptions } from './PhraseMenu.tsx';
import { SizeMenu } from './SizeMenu.tsx';
import { draftOfKind } from './review-view.ts';
import { ReviewEntering, ReviewSentence } from './ReviewSentence.tsx';
import { ENTERING, fewWords, FILTER_CHOICES, FILTERS, listWords, PHRASE } from './texts.ts';
import type { PartitionState } from './use-partition.ts';

type Schemas = components['schemas'];

/** What the card shows and the changes that it asks for. */
export interface PhraseCardProps {
  readonly draft: PartitionDraft;
  readonly onDraft: (draft: PartitionDraft) => void;
  readonly choices: Choices;
  readonly places: SurveyPlaces;
  /** The fields that the scope may ask, or the words of E1. */
  readonly fields: readonly FieldChoice[];
  readonly fieldsProblem: string | undefined;
  readonly state: PartitionState;
  /** The locks of other coordinators (UC-06 main.1). */
  readonly otherLocks: readonly Schemas['LockConflict'][];
  /** What is wrong with the sentence's size, such as one above the largest, or none. */
  readonly sizeError: string | undefined;
  /** What the panel «Entran» counts, or undefined while nothing is counted. */
  readonly figures: PartitionProposal | undefined;
  /** Whether the options of the scope show, which a banner may also ask for (UC-06 E6). */
  readonly scopeOpen: boolean;
  readonly onScopeOpen: (open: boolean) => void;
  /** The doubtful fields that the reminder of UC-06 V5 counted, when she came from it. */
  readonly reminded?: number | undefined;
}

function scopeAnswer(draft: PartitionDraft, places: SurveyPlaces): string {
  const named = (chosen: readonly string[], codes: ReadonlyMap<string, string>): string =>
    chosen.length === 0
      ? PHRASE.nothingChosen
      : fewWords(chosen.map((id) => codes.get(id) ?? id.slice(0, 8)));
  switch (draft.choice) {
    case ScopeChoice.Survey:
      return PHRASE.wholeSurvey;
    case ScopeChoice.Stations:
      return named(draft.stations, new Map(places.stations.map((s) => [s.station, s.code])));
    case ScopeChoice.Deployments:
      return named(
        draft.deployments,
        new Map(places.deployments.map((d) => [d.deployment, d.code])),
      );
    case ScopeChoice.Set:
      return PHRASE.prioritisedShort;
  }
}

function spanishDate(day: string): string {
  return new Intl.DateTimeFormat('es', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(day));
}

// What keeps a period out of the sentence: one day only, or a first day after the last.
function periodProblem(from: string, to: string): string | undefined {
  if ((from === '') !== (to === '')) {
    return PHRASE.periodHalf;
  }
  return from > to ? PHRASE.periodBackwards : undefined;
}

/**
 * Draws the menu of the level: the whole survey, some stations, some deployments or the set.
 *
 * @param props - The sentence, the places, the choices, the other locks and whether it is open.
 * @returns The menu.
 */
export function ScopeChoiceMenu({
  draft,
  onDraft,
  places,
  choices,
  otherLocks,
  scopeOpen,
  onScopeOpen,
}: Pick<
  PhraseCardProps,
  'draft' | 'onDraft' | 'places' | 'choices' | 'otherLocks' | 'scopeOpen' | 'onScopeOpen'
>): ReactNode {
  const { set } = choices;
  const holderOf = (station: string, deployment?: string): string | undefined => {
    const lock = lockOver(otherLocks, places, {
      station,
      ...(deployment === undefined ? {} : { deployment }),
    });
    return lock === undefined
      ? undefined
      : PHRASE.lockedOption(choices.people.get(lock.holder) ?? PHRASE.someone);
  };
  return (
    <PhraseMenu
      label={PHRASE.scopeLabel}
      answer={scopeAnswer(draft, places)}
      open={scopeOpen}
      onOpenChange={onScopeOpen}
    >
      <PhraseOptions
        legend={PHRASE.scopeLabel}
        options={[
          { value: ScopeChoice.Survey, label: PHRASE.wholeSurvey },
          { value: ScopeChoice.Stations, label: PHRASE.stations },
          { value: ScopeChoice.Deployments, label: PHRASE.deployments },
          ...(set === undefined
            ? []
            : [
                {
                  value: ScopeChoice.Set,
                  label: PHRASE.prioritised,
                  note: PHRASE.prioritisedText(
                    set.count,
                    set.released_by,
                    spanishDate(set.released_on),
                  ),
                },
              ]),
        ]}
        chosen={[draft.choice]}
        onChoose={([choice]) => {
          onDraft({
            ...draft,
            choice: choice as ScopeChoice,
            set: choice === ScopeChoice.Set ? set?.set : undefined,
          });
        }}
      />
      {draft.choice === ScopeChoice.Stations ? (
        <PhraseOptions
          legend={PHRASE.stations}
          several
          options={places.stations.map((s) => ({
            value: s.station,
            label: s.code,
            note: holderOf(s.station),
          }))}
          chosen={draft.stations}
          onChoose={(stations) => {
            onDraft({ ...draft, stations });
          }}
        />
      ) : null}
      {draft.choice === ScopeChoice.Deployments ? (
        <PhraseOptions
          legend={PHRASE.deployments}
          several
          options={places.deployments.map((d) => ({
            value: d.deployment,
            label: d.code,
            note: holderOf(d.station, d.deployment),
          }))}
          chosen={draft.deployments}
          onChoose={(deployments) => {
            onDraft({ ...draft, deployments });
          }}
        />
      ) : null}
    </PhraseMenu>
  );
}

/**
 * Draws the menu of the first and last day, which narrow any level.
 *
 * @param props - The sentence and the way to change it.
 * @returns The menu.
 */
export function PeriodMenu({
  draft,
  onDraft,
}: Pick<PhraseCardProps, 'draft' | 'onDraft'>): ReactNode {
  const [from, setFrom] = useState(draft.from);
  const [to, setTo] = useState(draft.to);
  const answer =
    draft.from === '' ? PHRASE.anyPeriod : sentencePeriod({ start: draft.from, end: draft.to });
  const problem = periodProblem(from, to);
  const handleSubmit = (event: SyntheticEvent): void => {
    event.preventDefault();
    if (problem === undefined) {
      onDraft({ ...draft, from, to });
    }
  };
  return (
    <PhraseMenu label={PHRASE.periodLabel} answer={answer}>
      <form className="phrase-form" onSubmit={handleSubmit}>
        <label>
          {PHRASE.periodFrom}
          <input
            type="date"
            value={from}
            onChange={(event) => {
              setFrom(event.target.value);
            }}
          />
        </label>
        <label>
          {PHRASE.periodTo}
          <input
            type="date"
            value={to}
            onChange={(event) => {
              setTo(event.target.value);
            }}
          />
        </label>
        {problem === undefined ? null : <p role="alert">{problem}</p>}
        <Button variant={ButtonVariant.Soft} type="submit">
          {PHRASE.usePeriod}
        </Button>
        <Button
          variant={ButtonVariant.Text}
          onClick={() => {
            setFrom('');
            setTo('');
            onDraft({ ...draft, from: '', to: '' });
          }}
        >
          {PHRASE.clearPeriod}
        </Button>
      </form>
    </PhraseMenu>
  );
}

type FilterKey = keyof typeof FILTERS;

function filterOptions(
  name: FilterKey,
  cameras: ReadonlyMap<string, string>,
): readonly (readonly [string, string])[] {
  if (name === 'camera') {
    return [...cameras];
  }
  if (name === 'difficulty') {
    return DIFFICULTIES.map((difficulty) => [String(difficulty.share), difficulty.name]);
  }
  return FILTER_CHOICES[name];
}

function filterValue(name: FilterKey, value: string | null): Partial<PartitionFilters> {
  let parsed: string | number | boolean | null = value;
  if (value !== null && name === 'difficulty') {
    parsed = Number(value);
  } else if (value !== null && name === 'individually_identified') {
    parsed = value === 'true';
  }
  return { [name]: parsed };
}

function FilterChips({
  draft,
  onDraft,
  choices,
}: Pick<PhraseCardProps, 'draft' | 'onDraft' | 'choices'>): ReactNode {
  const apply = (name: FilterKey, value: string | null): void => {
    onDraft({ ...draft, filters: { ...draft.filters, ...filterValue(name, value) } });
  };
  return (
    <div className="phrase-filters">
      {/* The frame draws the applied filters before those that may be added. */}
      {(Object.keys(FILTERS) as FilterKey[])
        .sort(
          (first, second) =>
            Number(draft.filters[second] !== null) - Number(draft.filters[first] !== null),
        )
        .map((name) => {
          const current = draft.filters[name];
          const options = filterOptions(name, choices.cameras);
          const { chip, title } = FILTERS[name];
          if (current === null) {
            return (
              <PhraseMenu key={name} label={title} answer={PHRASE.addFilter(chip)} variant="chip">
                <PhraseOptions
                  legend={title}
                  options={options.map(([value, label]) => ({ value, label }))}
                  chosen={[]}
                  onChoose={([value]) => {
                    apply(name, value ?? null);
                  }}
                />
              </PhraseMenu>
            );
          }
          const words =
            options.find(([value]) => value === String(current))?.[1] ?? String(current);
          return (
            <span key={name} className="phrase-applied">
              {`${title}: ${words}`}
              <button
                type="button"
                aria-label={PHRASE.removeFilter(title)}
                onClick={() => {
                  apply(name, null);
                }}
              >
                <Glyph name="close" />
              </button>
            </span>
          );
        })}
    </div>
  );
}

function Fields({
  draft,
  onDraft,
  fields,
  fieldsProblem,
  scope,
}: Pick<PhraseCardProps, 'draft' | 'onDraft' | 'fields' | 'fieldsProblem'> & {
  readonly scope: number | undefined;
}): ReactNode {
  const helpId = useId();
  const restricted = fields.filter((field) => field.refusal === 'Restricted');
  return (
    <fieldset className="phrase-fields" aria-describedby={helpId}>
      <legend>{PHRASE.fieldsTitle}</legend>
      <p id={helpId} className="phrase-help">
        {PHRASE.fieldsHelp}
      </p>
      {fieldsProblem === undefined ? null : <p role="alert">{fieldsProblem}</p>}
      {fields.length === 0 && fieldsProblem === undefined ? (
        <p className="phrase-help">{PHRASE.noFields}</p>
      ) : null}
      <div className="phrase-fields__list">
        {fields.map((field) => (
          <label key={field.field} className="phrase-field">
            <input
              type="checkbox"
              disabled={field.refusal !== null}
              checked={draft.fields.includes(field.field)}
              onChange={(event) => {
                onDraft({
                  ...draft,
                  fields: event.target.checked
                    ? [...draft.fields, field.field]
                    : draft.fields.filter((chosen) => chosen !== field.field),
                });
              }}
            />
            <span>{field.name}</span>
            <span className="phrase-field__note">
              {field.refusal === null
                ? PHRASE.finalIn(field.finalIn, scope)
                : PHRASE.refused[field.refusal]}
            </span>
          </label>
        ))}
      </div>
      {restricted.length === 0 ? null : (
        <p className="phrase-note">
          <Glyph name="lock" />
          {PHRASE.restricted(listWords(restricted.map((field) => `«${field.name}»`)))}
        </p>
      )}
      <p className="phrase-note">
        <Glyph name="info" />
        {PHRASE.dependencies}
      </p>
    </fieldset>
  );
}

function Entering({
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
              <dt>{ENTERING.inScope}</dt>
              <dd>{sequencesInScope(figures)}</dd>
            </div>
            {leftOutLines(figures).map((line) => (
              <div key={line.label}>
                <dt>{line.label}</dt>
                <dd>{`− ${String(line.count)}`}</dd>
              </div>
            ))}
          </dl>
          <p className="entering__total">
            <strong>{ENTERING.total(figures.sequences_entering)}</strong>
            {badSize ? ENTERING.fixSize : null}
            {/* Counts that no proposal gives have no batch to number (UC-06 E1, E3). */}
            {badSize || figures.batches.length === 0
              ? null
              : ENTERING.cut(figures.batches.length, Number(size))}
          </p>
          {figures.sequences_entering === 0 ? <p role="alert">{ENTERING.nothing}</p> : null}
        </>
      )}
    </section>
  );
}

/**
 * Says each lock of another coordinator: who holds what, since when and what that coordinator
 * asked for (UC-06 E3.1).
 *
 * @param props - The locks, the places and the names.
 * @returns A line per lock.
 */
export function LockLines({
  otherLocks,
  places,
  choices,
}: Pick<PhraseCardProps, 'otherLocks' | 'places' | 'choices'>): ReactNode {
  return otherLocks.map((lock) => (
    <p key={`${lock.holder}-${lock.since}`} className="phrase-help">
      <Glyph name="lock" />
      {lockedSentence(lock, places, choices.people)}
    </p>
  ));
}

/**
 * Draws the card of the request.
 *
 * @param props - The sentence, its choices and what the proposal says.
 * @returns The card.
 */
export function PhraseCard(props: PhraseCardProps): ReactNode {
  const { draft, onDraft, choices, places, state, otherLocks, figures } = props;
  // How many sequences the level holds, which the core counts.
  const counted = figures === undefined ? undefined : sequencesInScope(figures);
  const set = draft.choice === ScopeChoice.Set;
  const survey = choices.surveys.find((item) => item.survey === draft.survey);
  return (
    <section className="phrase-card" aria-label={PHRASE.cardLabel}>
      <div className="phrase-card__request">
        {draft.kind === 'Review' ? (
          <ReviewSentence {...props} />
        ) : (
          <>
            <div className="phrase-sentence">
              <span>{PHRASE.lead}</span>
              <PhraseMenu label={PHRASE.surveyLabel} answer={survey?.name ?? PHRASE.surveyPrompt}>
                <PhraseOptions
                  legend={PHRASE.surveyLabel}
                  options={choices.surveys.map((item) => ({
                    value: item.survey,
                    label: item.name,
                  }))}
                  chosen={draft.survey === undefined ? [] : [draft.survey]}
                  onChoose={([chosen]) => {
                    onDraft({
                      ...draft,
                      survey: chosen,
                      stations: [],
                      deployments: [],
                      fields: [],
                    });
                  }}
                />
              </PhraseMenu>
              <span>{PHRASE.in}</span>
              <ScopeChoiceMenu
                draft={draft}
                onDraft={onDraft}
                places={places}
                choices={choices}
                otherLocks={otherLocks}
                scopeOpen={props.scopeOpen}
                onScopeOpen={props.onScopeOpen}
              />
              {set ? (
                <span>{PHRASE.byRank}</span>
              ) : (
                <>
                  <span>{PHRASE.of}</span>
                  <PeriodMenu draft={draft} onDraft={onDraft} />
                  <span>{PHRASE.by}</span>
                  <PhraseMenu
                    label={PHRASE.criterionLabel}
                    answer={PHRASE.criteria[draft.criterion as keyof typeof PHRASE.criteria]}
                  >
                    <PhraseOptions
                      legend={PHRASE.criterionLabel}
                      options={Object.entries(PHRASE.criteria).map(([value, label]) => ({
                        value,
                        label,
                      }))}
                      chosen={[draft.criterion]}
                      onChoose={([criterion]) => {
                        onDraft({ ...draft, criterion: criterion as Criterion });
                      }}
                    />
                  </PhraseMenu>
                  <span>{PHRASE.of}</span>
                </>
              )}
              <SizeMenu draft={draft} onDraft={onDraft} invalid={props.sizeError !== undefined} />
              <span>{PHRASE.end}</span>
            </div>
            {props.sizeError === undefined ? null : (
              <p className="phrase-help phrase-help--error" role="alert">
                <Glyph name="warning" />
                {props.sizeError}
              </p>
            )}
            {props.sizeError === undefined && Number(draft.size) === choices.lastSize ? (
              <p className="phrase-help">{PHRASE.lastSize(choices.lastSize)}</p>
            ) : null}
            <LockLines otherLocks={otherLocks} places={places} choices={choices} />
            <FilterChips draft={draft} onDraft={onDraft} choices={choices} />
            <Fields
              draft={draft}
              onDraft={onDraft}
              fields={props.fields}
              fieldsProblem={props.fieldsProblem}
              scope={counted}
            />
          </>
        )}
      </div>
      <div className="phrase-card__side">
        <SegmentedControl
          label={PHRASE.kindLabel}
          value={draft.kind}
          options={[
            { value: 'Annotation', label: PHRASE.annotation },
            { value: 'Review', label: PHRASE.review },
          ]}
          onValueChange={(kind) => {
            const size = kind === 'Review' ? choices.lastReviewSize : choices.lastSize;
            if (kind !== draft.kind) {
              onDraft(draftOfKind(draft, kind, size));
            }
          }}
        />
        {draft.kind === 'Review' ? (
          <ReviewEntering
            state={state}
            size={draft.size}
            badSize={props.sizeError !== undefined}
            figures={figures}
          />
        ) : (
          <Entering
            state={state}
            size={draft.size}
            badSize={props.sizeError !== undefined}
            figures={figures}
          />
        )}
      </div>
    </section>
  );
}
