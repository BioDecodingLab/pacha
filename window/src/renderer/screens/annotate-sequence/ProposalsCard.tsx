/**
 * The card of the models' proposals at the top of the answer panel: one block for each animal
 * with a row for each field, where she accepts a proposed value, a whole animal, one field on
 * every animal or everything on which the models agree (UC-02 V5 and E6; Figma frames 182:16785,
 * 47:3005 and component 492:961).
 *
 * Nothing here is chosen for her: two models that disagree show both values, neither as the
 * default (UC-02 E6). A field that is Done shows as done and takes no proposal (UC-02 step 2).
 * The screen records an acceptance through accept_proposals and then writes the values into her
 * draft, which the saved answer carries with the model that made each one. A list on the card
 * says of each result of a recompute how it was made (UC-02 V16.2).
 */

import { type ReactNode, useId } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import {
  type AnswerDraft,
  choiceName,
  type FieldDraft,
  type FieldStatus,
  type FieldToAnswer,
  fieldName,
  isAnimal,
  isCountField,
  isDone,
  speciesFieldOf,
  speciesGroups,
  trackName,
  type TrackView,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import {
  type AcceptedValues,
  fieldsFilled,
  hasDisagreement,
  isAgreed,
  modelNumbers,
  keepingHers,
  openCells,
  opposesModels,
  type ProposalAcceptance,
  type ProposalCell,
  proposalCells,
  type ProposedValue,
  proposalFields,
  type ProposalView,
  takenBy,
  waitingFields,
  waitsForSpecies,
} from './proposals.ts';
import { PROPOSAL_TEXTS, RECOMPUTE_TEXTS } from './proposal-texts.ts';
import { countOfSpecies, type RaisedCounts } from './raised-counts.ts';
import { lineKey, noteOf, type RecomputedProposal } from './recompute.ts';
import { SAVE_TEXTS } from './texts.ts';

import './proposals.css';

/** What the card needs. */
export interface ProposalsCardProps {
  /** The tracks of the sequence, which name the animals. */
  readonly tracks: readonly TrackView[];
  /** The models' proposals of the sequence. */
  readonly proposals: readonly ProposalView[];
  /** The fields that she answers. */
  readonly fields: readonly FieldToAnswer[];
  /** The progress of each field on the sequence. */
  readonly statuses: readonly FieldStatus[];
  /** The counts she raised above the tracks of a species (UC-02 E5). */
  readonly raised: RaisedCounts;
  /** What she marked. */
  readonly draft: AnswerDraft;
  /** Which of those values she accepted from a model. */
  readonly accepted: AcceptedValues;
  /** Whether an acceptance or a removal is waiting for the core. */
  readonly busy: boolean;
  /** Why the last acceptance or removal failed; none while none has failed. */
  readonly problem: string | undefined;
  /** Accepts what she clicked. */
  readonly onAccept: (acceptance: ProposalAcceptance) => void;
  /** Shows the frames of one animal. */
  readonly onPreview: (track: string) => void;
  /** Removes an animal with its track, such as a leaf taken for one. */
  readonly onRemove: (track: string) => void;
  /** Takes her to the control that answers a field of an animal. */
  readonly onChoose: (track: string, field: string) => void;
  /** The results of her recomputes, each listed with how it was made (UC-02 V16). */
  readonly made?: readonly RecomputedProposal[] | undefined;
}

/**
 * Draws the card of the proposals.
 *
 * @param props - The proposals, her draft and the acts.
 * @returns The card.
 */
export function ProposalsCard(props: ProposalsCardProps): ReactNode {
  const { tracks, proposals, fields, statuses, draft, busy, problem, onAccept, made = [] } = props;
  const cells = proposalCells(proposals);
  // What she may take now; the card still shows every cell, with its reason where it is closed.
  const open = openCells(cells, fields, statuses, draft);
  const rows = proposalFields(fields);
  const animals = tracks.filter(isAnimal).map((track) => track.track);
  let heading: { readonly title: string; readonly subtitle: string } = PROPOSAL_TEXTS;
  if (hasDisagreement(cells, fields, statuses)) {
    const words = opposesModels(cells, fields, statuses)
      ? {
          title: PROPOSAL_TEXTS.disagreementTitle,
          subtitle: PROPOSAL_TEXTS.disagreementSubtitle,
        }
      : { title: PROPOSAL_TEXTS.oneModelTitle, subtitle: PROPOSAL_TEXTS.oneModelSubtitle };
    heading = {
      title: words.title,
      subtitle: withWaiting(words.subtitle, waitingFields(fields, statuses, draft, cells, animals)),
    };
  }
  const numbers = modelNumbers(proposals);
  const count = (acceptance: ProposalAcceptance): number =>
    fieldsFilled(keepingHers(takenBy(acceptance, open, fields), draft, fields));
  const inAll = rows.filter(
    (field) =>
      count({
        scope: 'FieldForAllAnimals',
        field: field.field,
        track: null,
        value: null,
        model: null,
      }) > 0,
  );
  const agreed: ProposalAcceptance = {
    scope: 'AgreedValues',
    track: null,
    field: null,
    value: null,
    model: null,
  };
  const agreedCount = count(agreed);
  const countLine = countNote(props);
  return (
    <section
      className="answer-card answer-card--lifted proposals"
      aria-label={PROPOSAL_TEXTS.cardLabel}
      data-guide="proposals"
    >
      <CardHeader
        title={heading.title}
        subtitle={heading.subtitle}
        icon={<Glyph name="sparkle" />}
        iconTone={TileTone.Violet}
      />
      <p className="answer-note">{PROPOSAL_TEXTS.method}</p>
      {inAll.length === 0 ? null : (
        <div className="proposals__in-all">
          <span className="proposals__in-all-label">{PROPOSAL_TEXTS.acceptInAll}</span>
          {inAll.map((field) => (
            <Button
              key={field.field}
              variant={ButtonVariant.Soft}
              aria-label={PROPOSAL_TEXTS.acceptFieldInAll(fieldName(field))}
              disabled={busy}
              onClick={() => {
                onAccept({
                  scope: 'FieldForAllAnimals',
                  field: field.field,
                  track: null,
                  value: null,
                  model: null,
                });
              }}
            >
              {fieldName(field)}
            </Button>
          ))}
        </div>
      )}
      {agreedCount === 0 ? null : (
        <div className="proposals__agreed">
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="check" />}
            disabled={busy}
            onClick={() => {
              onAccept(agreed);
            }}
          >
            {PROPOSAL_TEXTS.acceptAgreed(agreedCount)}
          </Button>
        </div>
      )}
      {problem === undefined ? null : (
        <p role="alert" className="proposals__problem">
          {problem}
        </p>
      )}
      {made.length === 0 ? null : <RecomputedList tracks={tracks} fields={fields} made={made} />}
      {tracks.map((track, at) =>
        isAnimal(track) ? (
          <AnimalBlock
            key={track.track}
            {...props}
            animal={trackName(track, at)}
            track={track.track}
            cells={cells}
            rows={rows}
            numbers={numbers}
            takes={count({
              scope: 'AnimalValues',
              track: track.track,
              field: null,
              value: null,
              model: null,
            })}
          />
        ) : null,
      )}
      {countLine === undefined ? null : <p className="answer-note">{countLine}</p>}
      <p className="answer-note">{PROPOSAL_TEXTS.answersAre}</p>
      <p className="answer-note">{PROPOSAL_TEXTS.enterHint}</p>
    </section>
  );
}

// Frame 47:3005 says under its title which fields wait for her species.
function withWaiting(subtitle: string, waiting: readonly FieldToAnswer[]): string {
  return waiting.length === 0
    ? subtitle
    : `${subtitle} ${PROPOSAL_TEXTS.waitFor(waiting.map(fieldName))}`;
}

// The note of frame 182:16785: how many of each species her tracks give, or the count she raised.
function countNote({ tracks, fields, draft, raised }: ProposalsCardProps): string | undefined {
  const species = speciesFieldOf(fields);
  const count = fields.find((field) => isCountField(field, fields));
  if (species === undefined || count === undefined) {
    return undefined;
  }
  const counted = speciesGroups(draft, tracks.filter(isAnimal), species).flatMap((group) =>
    group.species === undefined
      ? []
      : [
          `${String(countOfSpecies(raised, group.species, group.tracks.length))} ${nameOfValue(
            species,
            group.species,
          ).toLocaleLowerCase('es')}`,
        ],
  );
  return counted.length === 0
    ? undefined
    : PROPOSAL_TEXTS.countNote(fieldName(count), counted.join(', '));
}

function AnimalBlock({
  animal,
  track,
  cells,
  rows,
  numbers,
  takes,
  fields,
  statuses,
  draft,
  accepted,
  busy,
  onAccept,
  onPreview,
  onRemove,
  onChoose,
}: ProposalsCardProps & {
  readonly animal: string;
  readonly track: string;
  readonly cells: readonly ProposalCell[];
  readonly rows: readonly FieldToAnswer[];
  readonly numbers: ReadonlyMap<string, number>;
  readonly takes: number;
}): ReactNode {
  return (
    <div className="proposals__animal" role="group" aria-label={animal} data-track={track}>
      <div className="proposals__head">
        <h3 className="proposals__name">{animal}</h3>
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="player-play" />}
          aria-label={PROPOSAL_TEXTS.previewLabel(animal)}
          data-preview
          onClick={() => {
            onPreview(track);
          }}
        >
          {PROPOSAL_TEXTS.preview}
        </Button>
        <button
          type="button"
          className="proposals__remove"
          aria-label={PROPOSAL_TEXTS.remove(animal)}
          disabled={busy}
          onClick={() => {
            onRemove(track);
          }}
        >
          <Glyph name="trash" />
        </button>
        {takes === 0 ? null : (
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="check" />}
            aria-label={PROPOSAL_TEXTS.acceptAnimalLabel(animal, takes)}
            aria-keyshortcuts="Enter"
            disabled={busy}
            onClick={() => {
              onAccept({
                scope: 'AnimalValues',
                track,
                field: null,
                value: null,
                model: null,
              });
            }}
          >
            {PROPOSAL_TEXTS.acceptAnimal(takes)}
          </Button>
        )}
      </div>
      <dl className="proposals__rows">
        {rows.map((field) => (
          <div key={field.field} className="proposals__row">
            <dt>{fieldName(field)}</dt>
            <dd>
              <FieldValue
                animal={animal}
                track={track}
                field={field}
                fields={fields}
                statuses={statuses}
                draft={draft}
                accepted={accepted}
                cell={cells.find((one) => one.track === track && one.field === field.field)}
                cells={cells}
                numbers={numbers}
                busy={busy}
                onAccept={onAccept}
                onChoose={onChoose}
              />
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

// Each result of her recomputes says here how it was made, also where no row offers its value:
// the batch may not ask its field, the usual run may name the value, the field may be Done, or
// the track may follow a person or a vehicle (UC-02 V16.2).
function RecomputedList({
  tracks,
  fields,
  made,
}: {
  readonly tracks: readonly TrackView[];
  readonly fields: readonly FieldToAnswer[];
  readonly made: readonly RecomputedProposal[];
}): ReactNode {
  const title = useId();
  return (
    <div className="proposals__animal">
      <h3 className="proposals__name" id={title}>
        {RECOMPUTE_TEXTS.listTitle}
      </h3>
      <ul className="proposals__made" aria-labelledby={title}>
        {tracks.flatMap((track, at) =>
          made
            .filter((one) => one.proposal.track === track.track)
            .map((one) => (
              <li key={lineKey(one)}>
                <span>{resultOf(one, track, at, fields)}</span>
                <span className="proposals__recomputed">{noteOf(one)}</span>
              </li>
            )),
        )}
      </ul>
    </div>
  );
}

// A recompute runs the detector alone (recompute_proposals Q3), so a field that the batch does
// not ask is the detector's «Tipo de observación», whose value is what the track follows.
function resultOf(
  { proposal }: RecomputedProposal,
  track: TrackView,
  at: number,
  fields: readonly FieldToAnswer[],
): string {
  const field = fields.find((candidate) => candidate.field === proposal.field);
  return RECOMPUTE_TEXTS.made(
    trackName(track, at),
    field === undefined ? RECOMPUTE_TEXTS.typeField : fieldName(field),
    field === undefined
      ? ANSWER_TEXTS.kindName(track.observation_type).toLocaleLowerCase('es')
      : nameOfValue(field, proposal.value),
    PROPOSAL_TEXTS.percent(proposal.probability),
  );
}

function nameOfValue(field: FieldToAnswer, value: string): string {
  const choice = field.choices.find((one) => one.value === value);
  return choice === undefined ? value : choiceName(choice);
}

function textOfDraft(field: FieldToAnswer, entry: FieldDraft): string {
  switch (entry.kind) {
    case 'not visible':
      return ANSWER_TEXTS.notVisible;
    case 'doubt':
      return SAVE_TEXTS.doubt;
    case 'number':
      return String(entry.value);
    case 'values':
      return entry.values.map((value) => nameOfValue(field, value)).join(', ');
  }
}

// «aceptada» stands only when a model proposed every value of her answer, so the word never
// covers a value that she chose.
function cameFromModels(
  entry: FieldDraft,
  models: Readonly<Record<string, string>> | undefined,
): boolean {
  const values =
    entry.kind === 'values' ? entry.values : entry.kind === 'number' ? [String(entry.value)] : [];
  return values.length > 0 && values.every((value) => models?.[value] !== undefined);
}

function FieldValue({
  animal,
  track,
  field,
  fields,
  statuses,
  draft,
  accepted,
  cell,
  cells,
  numbers,
  busy,
  onAccept,
  onChoose,
}: {
  readonly animal: string;
  readonly track: string;
  readonly field: FieldToAnswer;
  readonly fields: readonly FieldToAnswer[];
  readonly statuses: readonly FieldStatus[];
  readonly cells: readonly ProposalCell[];
  readonly draft: AnswerDraft;
  readonly accepted: AcceptedValues;
  readonly cell: ProposalCell | undefined;
  readonly numbers: ReadonlyMap<string, number>;
  readonly busy: boolean;
  readonly onAccept: (acceptance: ProposalAcceptance) => void;
  readonly onChoose: (track: string, field: string) => void;
}): ReactNode {
  const name = fieldName(field);
  const entry = draft[track]?.[field.field];
  const link = (text: string, label: string): ReactNode => (
    <button
      type="button"
      className="proposals__link"
      aria-label={label}
      onClick={() => {
        onChoose(track, field.field);
      }}
    >
      {text}
    </button>
  );
  // One button for each proposed value, so one press accepts it, also beside a value of hers.
  const offers = (proposedValues: readonly ProposedValue[], agreed: boolean): ReactNode =>
    proposedValues.map((proposed) => {
      const value = nameOfValue(field, proposed.value);
      const chance = PROPOSAL_TEXTS.percent(proposed.probability);
      const models = PROPOSAL_TEXTS.models(proposed.models.map((model) => numbers.get(model) ?? 0));
      return (
        <button
          key={proposed.value}
          type="button"
          className={agreed ? 'proposals__offer' : 'proposals__offer proposals__offer--opinion'}
          aria-label={PROPOSAL_TEXTS.accept(value, name, animal, chance, models)}
          disabled={busy}
          onClick={() => {
            onAccept({
              scope: 'OneValue',
              track,
              field: field.field,
              value: proposed.value,
              // She picks between two models, so her answer records the one she picked.
              model: agreed ? null : (proposed.models[0] ?? null),
            });
          }}
        >
          <span className="proposals__offer-value">{value}</span>{' '}
          {/* The words keep the order of the accessible name; the style puts the badge first. */}
          {agreed ? null : (
            <>
              <span className="proposals__badge">{chance}</span>{' '}
            </>
          )}
          <span className="proposals__offer-detail">
            {agreed ? `${chance} · ${models}` : models}
          </span>
        </button>
      );
    });
  if (isDone(statuses, field)) {
    return <span className="proposals__none">{PROPOSAL_TEXTS.done}</span>;
  }
  if (entry !== undefined) {
    // A field of several values still offers each proposed value that she has not marked (D-688).
    const more =
      field.several_values && entry.kind === 'values'
        ? (cell?.values ?? []).filter((one) => !entry.values.includes(one.value))
        : [];
    return (
      <>
        <span className="proposals__value">
          {textOfDraft(field, entry)}
          <span className="proposals__tag">
            {cameFromModels(entry, accepted[track]?.[field.field])
              ? PROPOSAL_TEXTS.accepted
              : PROPOSAL_TEXTS.chosen}
          </span>
        </span>
        {offers(more, true)}
        {link(PROPOSAL_TEXTS.other, PROPOSAL_TEXTS.otherLabel(name, animal))}
      </>
    );
  }
  if (waitsForSpecies(field, fields, statuses, draft, cells, track)) {
    return <span className="proposals__none">{PROPOSAL_TEXTS.waits}</span>;
  }
  if (cell === undefined) {
    return (
      <>
        <span className="proposals__none">{PROPOSAL_TEXTS.none}</span>
        {link(PROPOSAL_TEXTS.choose, PROPOSAL_TEXTS.chooseLabel(name, animal))}
      </>
    );
  }
  return (
    <>
      {offers(cell.values, isAgreed(cell, field))}
      {link(PROPOSAL_TEXTS.other, PROPOSAL_TEXTS.otherLabel(name, animal))}
    </>
  );
}

/** Says that a blind batch shows no proposal (UC-02 V17; component 492:961). */
export function BlindCard(): ReactNode {
  return (
    <section
      className="answer-card answer-card--lifted"
      aria-label={PROPOSAL_TEXTS.blindTitle}
      data-guide="proposals"
    >
      <CardHeader
        title={PROPOSAL_TEXTS.blindTitle}
        subtitle={PROPOSAL_TEXTS.blindSubtitle}
        icon={<Glyph name="eye" />}
        iconTone={TileTone.Violet}
      />
      <p className="answer-note">{PROPOSAL_TEXTS.blindText}</p>
    </section>
  );
}
