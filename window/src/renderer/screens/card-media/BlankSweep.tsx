/**
 * The sweep of blanks (UC-16 V7): one disputed or audited blank at a time, with the detector's
 * proposals that the blank answer covered, and the expert's answer.
 *
 * The earlier answers stay hidden until she answers, so they never pull her answer (D-735). The
 * Figma draws no screen for the sweep, so the view takes the parts of the review screen: the
 * canvas that plays clips, the species search and the cards of step 4.
 */

// Every sheet is global in the built window, so their order is the review screen's own, or the
// review screen's rules at 1024 px lose to the annotation screen's.
import '../annotate-sequence/annotate-sequence.css';
import '../annotate-sequence/answer-panel.css';
import '../review-field/review.css';

import { type ReactNode, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SequenceCanvas } from '../annotate-sequence/Canvas.tsx';
import { conversationHash } from '../conversation/address.ts';
import { dayLabel } from '../import-card/format.ts';
import { answerFailure, checkFailure } from '../review-field/review-failure.ts';
import {
  canvasOf,
  type Choice,
  earlierRows,
  fieldInfoOf,
  namesOf,
  type Names,
} from '../review-field/review-view.ts';
import { ConversationList, EarlierCard, OutcomeCard } from '../review-field/ReviewCards.tsx';
import { ValuePicker } from '../review-field/ValuePicker.tsx';
import { failureText } from './calls.ts';
import { BLANK_TEXTS as TEXTS, FAILURE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type Blank = Schemas['BlankUnderSweep'];
type Answer = Schemas['Answer'];
type Answered = Schemas['AnsweredFieldView'];

interface Species {
  readonly view: Schemas['ObservationFieldView'];
  readonly blank: string | undefined;
  readonly names: Names;
}

interface Saved {
  // Undefined when the read failed, which says nothing about who answered.
  readonly view: Answered | undefined;
}

/** What the sweep needs. */
export interface BlankSweepProps {
  /** The expert. */
  readonly person: string;
}

/**
 * Draws the sweep of blanks.
 *
 * @param props - Who sweeps.
 * @returns The view.
 */
export function BlankSweep({ person }: BlankSweepProps): ReactNode {
  const api = useLocalApi();
  const [asked, setAsked] = useState(0);
  const next = useLoaded(
    async (): Promise<Loaded<{ asked: number; blank: Blank | null }>> => {
      const result = await api.call('/annotation/get_next_blank', { member: person });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: { asked, blank: result.answer } }
        : { kind: 'failed', message: failureText(result) };
    },
    `${person}:${String(asked)}`,
  );
  // The blank is a value of the species field, so the sweep reads that field's values.
  const species = useLoaded(async (): Promise<Loaded<Species>> => {
    const fields = await api.call('/annotation/list_observation_fields', { member: person });
    if (fields.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(fields) };
    }
    for (const { field } of fields.answer) {
      const read = await api.call('/annotation/get_observation_field', { member: person, field });
      if (read.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(read) };
      }
      if (read.answer.kind === 'species') {
        const blank = read.answer.values.find((value) => value.camtrap_term === 'blank')?.value;
        return {
          kind: 'ready',
          value: { view: read.answer, blank, names: namesOf(read.answer) },
        };
      }
    }
    return { kind: 'failed', message: TEXTS.noSpecies };
  }, person);

  const failed =
    next.kind === 'failed' ? next.message : species.kind === 'failed' ? species.message : null;
  if (failed !== null) {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
        {failed}
      </Banner>
    );
  }
  // The blank just answered counts as loading too, so the next card starts with no choice.
  if (next.kind !== 'ready' || species.kind !== 'ready' || next.value.asked !== asked) {
    return <p role="status">{FAILURE_TEXTS.loading}</p>;
  }
  if (next.value.blank === null) {
    return (
      <EmptyState icon={<Glyph name="check" />} title={TEXTS.none} headingLevel={2}>
        {TEXTS.noneText}
      </EmptyState>
    );
  }
  return (
    <BlankCard
      person={person}
      blank={next.value.blank}
      species={species.value}
      onNext={() => {
        setAsked(asked + 1);
      }}
    />
  );
}

interface BlankCardProps {
  readonly person: string;
  readonly blank: Blank;
  readonly species: Species;
  readonly onNext: () => void;
}

function BlankCard({ person, blank, species, onNext }: BlankCardProps): ReactNode {
  const api = useLocalApi();
  const [choice, setChoice] = useState<Choice | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  // The warnings of the last check of this choice; saving again goes past them (UC-16 E5).
  const [warnings, setWarnings] = useState<readonly string[]>();
  const [saved, setSaved] = useState<Saved>();
  // The canvas takes its letter keys from this element.
  const scope = useRef<HTMLDivElement>(null);

  function choose(next: Choice | null): void {
    setChoice(next);
    setWarnings(undefined);
    setProblem(undefined);
  }

  async function save(chosen: Choice): Promise<void> {
    setBusy(true);
    setProblem(undefined);
    const answer: Answer = {
      kind: chosen.kind === 'unknown' ? 'unknown' : 'value',
      value: chosen.kind === 'value' ? chosen.value : null,
      rank: null,
      count: null,
      comment: null,
      tracks: [],
    };
    const act = { member: person, field_of_a_sequence: blank.field, answer };
    if (warnings === undefined) {
      const check = await api.call('/annotation/list_broken_consistency_rules', act);
      if (check.outcome !== CallOutcome.Done) {
        setProblem(checkFailure(check));
        setBusy(false);
        return;
      }
      const errors = check.answer.filter((rule) => rule.severity === 'Error');
      if (errors.length > 0) {
        setProblem(errors.map((rule) => rule.rule).join(' '));
        setBusy(false);
        return;
      }
      if (check.answer.length > 0) {
        setWarnings(check.answer.map((rule) => rule.rule));
        setBusy(false);
        return;
      }
    }
    const recorded = await api.call('/annotation/record_answer', act);
    if (recorded.outcome !== CallOutcome.Done) {
      setProblem(answerFailure(recorded));
      setBusy(false);
      return;
    }
    const read = await api.call('/annotation/get_answered_field', {
      member: person,
      field_of_a_sequence: blank.field,
    });
    setSaved({ view: read.outcome === CallOutcome.Done ? read.answer : undefined });
    setBusy(false);
  }

  const { place, media, overridden_proposals: proposals } = blank;
  const nameOf = (index: number): string =>
    media[index]?.kind === 'clip' ? TEXTS.video(index + 1) : TEXTS.photo(index + 1);
  const locked = busy || saved !== undefined;
  const unknown = choice?.kind === 'unknown';
  const empty = choice?.kind === 'value' && choice.value === species.blank;
  const picked = fieldInfoOf({
    ...species.view,
    values: species.view.values.filter((value) => value.value !== species.blank),
  });
  return (
    <div className="blank-sweep" ref={scope}>
      <p>{TEXTS.intro}</p>
      <section className="import-card" aria-labelledby="blank-sequence">
        <h2 id="blank-sequence" className="import-card__title">
          {TEXTS.place(place.station, dayLabel(`${place.date}T00:00:00`), place.time.slice(0, 5))}
        </h2>
        <div className="blank-sweep__canvas">
          <SequenceCanvas
            sequence={canvasOf(blank)}
            annotator={person}
            scope={scope}
            // The canvas keeps a place for the annotation screen's notices, which the sweep lacks.
            noticeRef={noNotice}
            boxes={proposals.map((proposal) => ({
              medium: proposal.media,
              label: TEXTS.boxName(Math.round(proposal.probability * 100)),
              box: proposal.box,
            }))}
          />
        </div>
      </section>
      <section className="import-card" aria-labelledby="blank-proposals">
        <h2 id="blank-proposals" className="import-card__title">
          {TEXTS.proposals}
        </h2>
        {proposals.length === 0 ? (
          <p>{TEXTS.noProposals}</p>
        ) : (
          <>
            <p>{TEXTS.method}</p>
            <ol>
              {proposals.map((proposal, place) => (
                <li key={place}>
                  {`${nameOf(media.findIndex((each) => each.medium === proposal.media))}: ${TEXTS.boxName(
                    Math.round(proposal.probability * 100),
                  )}`}
                </li>
              ))}
            </ol>
          </>
        )}
      </section>
      <section className="import-card" aria-labelledby="blank-answer">
        <h2 id="blank-answer" className="import-card__title">
          {TEXTS.answerTitle}
        </h2>
        {species.blank === undefined ? null : (
          <button
            type="button"
            className="choice-chip"
            aria-pressed={empty}
            data-state={empty ? 'on' : 'off'}
            disabled={locked}
            onClick={() => {
              choose(empty ? null : { kind: 'value', value: species.blank ?? '' });
            }}
          >
            {TEXTS.blank}
          </button>
        )}
        <ValuePicker
          info={picked}
          choice={empty ? null : choice}
          disabled={locked}
          onChoose={choose}
        >
          <button
            type="button"
            className="choice-chip"
            aria-pressed={unknown}
            data-state={unknown ? 'on' : 'off'}
            disabled={locked}
            onClick={() => {
              choose(unknown ? null : { kind: 'unknown' });
            }}
          >
            {TEXTS.unknown}
          </button>
        </ValuePicker>
        {warnings?.map((warning) => (
          <Banner
            key={warning}
            tone={BannerTone.Warning}
            icon={<Glyph name="warning" />}
            role="alert"
          >
            {warning}
          </Banner>
        ))}
        {problem === undefined ? null : (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {problem}
          </Banner>
        )}
        {saved === undefined ? (
          <div>
            <Button
              variant={ButtonVariant.Primary}
              busy={busy}
              disabled={choice === null || busy}
              onClick={() => {
                if (choice !== null) {
                  void save(choice);
                }
              }}
            >
              {warnings === undefined ? TEXTS.save : TEXTS.saveAnyway}
            </Button>
          </div>
        ) : (
          <>
            <Banner tone={BannerTone.Success} icon={<Glyph name="check" />} role="status">
              {TEXTS.saved}
            </Banner>
            {saved.view === undefined ? <p>{TEXTS.earlierUnread}</p> : null}
          </>
        )}
      </section>
      {saved?.view === undefined ? null : (
        <AfterAnswer view={saved.view} names={species.names} sequence={blank.sequence} />
      )}
      {saved === undefined ? null : (
        <div>
          <Button variant={ButtonVariant.Primary} onClick={onNext}>
            {TEXTS.next}
          </Button>
        </div>
      )}
    </div>
  );
}

function noNotice(): undefined {
  return undefined;
}

interface AfterAnswerProps {
  readonly view: Answered;
  readonly names: Names;
  readonly sequence: string;
}

// Step 4 of the main flow, which the sweep continues at (UC-16 V7.4): the earlier answers and the
// proposals, the field's state, the conversation and the sequences left.
function AfterAnswer({ view, names, sequence }: AfterAnswerProps): ReactNode {
  return (
    <>
      <EarlierCard rows={earlierRows(view, names)} outcome={view.outcome} />
      <OutcomeCard outcome={view.outcome} names={names} />
      <ConversationList messages={view.conversation} href={conversationHash(sequence)} />
      <p>{TEXTS.left(view.sequences_left.length)}</p>
    </>
  );
}
