/**
 * The answer panel of the annotation screen, tab «Etiquetar»: the list of tracks she selects
 * from, the card «Tu respuesta» that shows what PACHA would save, and one card for each field
 * of her batch (UC-02 step 3; Figma frames 46:841, 490:948 and 368:43721).
 *
 * The panel changes nothing in PACHA. It keeps her marks in a draft that the task which saves
 * the answer reads. The tabs «Pistas y cajas» and «Conversación» come with later tasks, and the
 * card above the tracks and the acts of the footer come from the answer area.
 */

import { type KeyboardEvent, type ReactNode, useId, useRef } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { SegmentedControl, SegmentLayout } from '../../components/SegmentedControl.tsx';
import {
  answerRows,
  type AnswerRow,
  type AnswerDraft,
  choiceName,
  type FieldEditing,
  fieldName,
  type FieldStatus,
  type FieldToAnswer,
  groupsOfOtherKinds,
  isAnimal,
  isCountField,
  isDone,
  speciesFieldOf,
  type SpeciesGroup,
  speciesGroups,
  type TrackView,
  trackName,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { FieldsCard } from './FieldsCard.tsx';
import { PREPARING_TEXTS } from './proposal-texts.ts';
import { countOfSpecies, raiseCount, type RaisedCounts } from './raised-counts.ts';
import { RaiseCount } from './RaiseCount.tsx';
import { SpeciesCard } from './SpeciesCard.tsx';
import { isTextEntry } from './text-entry.ts';

import './answer-panel.css';

/** What the panel shows and does. */
export interface AnswerPanelProps {
  /** Whether the tabs of the panel stand above it. */
  readonly tabbed?: boolean | undefined;
  /** The card above the fields: the proposals, the preparation or the blind batch's note. */
  readonly lead?: ReactNode;
  /** Whether this computer still prepares the sequence (UC-02 E7). */
  readonly preparing?: boolean;
  /** Whether the tracker has not ended, so the sequence may still gain its tracks. */
  readonly awaitingTracks?: boolean | undefined;
  /** Whether the core has not said yet how far the preparation of the sequence is. */
  readonly stagesUnread?: boolean | undefined;
  /** The tracks of the sequence, in its order. */
  readonly tracks: readonly TrackView[];
  /** The fields that she answers, in the order of list_fields_to_answer. */
  readonly fields: readonly FieldToAnswer[];
  /** The progress of each field on the sequence. */
  readonly statuses: readonly FieldStatus[];
  /** The identifiers of the selected tracks. */
  readonly selected: readonly string[];
  /** Called with the tracks that she selects. */
  readonly onSelectedChange: (selected: readonly string[]) => void;
  /** What she marked on each animal. */
  readonly draft: AnswerDraft;
  /** Called with the new draft after each choice. */
  readonly onDraftChange: (draft: AnswerDraft, gesture?: symbol) => void;
  /** The counts she raised above the tracks of a species (UC-02 step 3, E5). */
  readonly raised: RaisedCounts;
  /** Called with the new counts after she raises one, lowers one or takes one away. */
  readonly onRaisedChange: (raised: RaisedCounts, gesture?: symbol) => void;
  /** The camera setup mark, which stands above the note on persons (frame 47:3888). */
  readonly setup?: ReactNode;
  /** What ends the card «Tu respuesta»: her comment. */
  readonly extra?: ReactNode;
}

/**
 * Draws the tab «Etiquetar».
 *
 * The key «/» moves the focus to the species search while the focus is inside the panel and
 * outside a text box, as the search's example text in the frame announces; the key works on the
 * panel alone, so a «/» typed elsewhere stays untouched (WCAG 2.2 criterion 2.1.4, D-1106).
 *
 * @param props - The sequence's tracks and fields, her selection, her marks and their handlers.
 * @returns The panel's content.
 */
export function AnswerPanel(props: AnswerPanelProps): ReactNode {
  const { tracks, fields, statuses, selected, draft, onDraftChange, raised, onRaisedChange } =
    props;
  const root = useRef<HTMLDivElement | null>(null);
  const editing: FieldEditing = { draft, selected, statuses, onDraftChange };
  const species = speciesFieldOf(fields);
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>): void => {
    if (
      event.key !== ANSWER_TEXTS.searchKey ||
      event.ctrlKey ||
      event.metaKey ||
      event.altKey ||
      isTextEntry(event.target)
    ) {
      return;
    }
    const search = root.current?.querySelector<HTMLInputElement>('input[type="search"]');
    if (search !== null && search !== undefined) {
      event.preventDefault();
      search.focus();
    }
  };
  return (
    // eslint-disable-next-line jsx-a11y-x/no-static-element-interactions -- the panel only catches the «/» that bubbles from the controls inside it and is never a control itself.
    <div ref={root} className="answer-panel" onKeyDown={onKeyDown}>
      {/* The panel draws its one tab only where no tab «Pistas y cajas» stands beside it. */}
      {props.tabbed === true ? null : (
        <SegmentedControl
          label={ANSWER_TEXTS.panelLabel}
          options={[{ value: 'label', label: ANSWER_TEXTS.tab }]}
          value="label"
          onValueChange={() => undefined}
          layout={SegmentLayout.Fill}
        />
      )}
      {props.lead}
      <TracksCard {...props} />
      <YourAnswerCard
        tracks={tracks}
        fields={fields}
        statuses={statuses}
        draft={draft}
        raised={raised}
        onRaisedChange={onRaisedChange}
        preparing={props.preparing === true}
        stagesUnread={props.stagesUnread === true}
        setup={props.setup}
        extra={props.extra}
      />
      {species === undefined ? null : <SpeciesCard field={species} editing={editing} />}
      <FieldsCard fields={fields} editing={editing} />
    </div>
  );
}

// A person or a vehicle takes no field (frame 490:948), so its row has no box and the selection
// holds animals only.
function TracksCard({
  tracks,
  draft,
  fields,
  statuses,
  selected,
  onSelectedChange,
  awaitingTracks,
  stagesUnread,
}: AnswerPanelProps): ReactNode {
  const listId = useId();
  const species = speciesFieldOf(fields);
  const speciesDone = species !== undefined && isDone(statuses, species);
  const animals = tracks.filter(isAnimal);
  const all = animals.map((track) => track.track);
  const everyOne = animals.length > 0 && selected.length === animals.length;
  // A species that is Done is Final already, so the row names none and never says «sin especie».
  const speciesOf = (track: TrackView): string | undefined => {
    if (speciesDone || !isAnimal(track)) {
      return undefined;
    }
    const entry = species === undefined ? undefined : draft[track.track]?.[species.field];
    if (entry?.kind === 'not visible') {
      return ANSWER_TEXTS.notVisible;
    }
    if (entry?.kind === 'doubt') {
      return ANSWER_TEXTS.withDoubt;
    }
    if (entry?.kind === 'values' && species !== undefined) {
      const choice = species.choices.find((candidate) => candidate.value === entry.values[0]);
      return choice === undefined ? ANSWER_TEXTS.noSpecies : choiceName(choice);
    }
    return ANSWER_TEXTS.noSpecies;
  };
  // Tracks may still come while the tracker runs, and while nobody knows whether it has ended.
  let noTracks: string = ANSWER_TEXTS.noTracks;
  if (awaitingTracks === true) {
    noTracks = PREPARING_TEXTS.tracksToCome;
  } else if (stagesUnread === true) {
    noTracks = PREPARING_TEXTS.tracksUnknown;
  }
  // A sequence of people and vehicles alone has no animal to select, and «Tu respuesta» says why.
  let hint: string | null = null;
  if (animals.length > 0) {
    hint = selected.length === 0 ? ANSWER_TEXTS.noSelection : ANSWER_TEXTS.selectionHint;
  }
  return (
    <section
      className="answer-card answer-card--lifted"
      aria-label={ANSWER_TEXTS.tracksTitle}
      data-guide="tracks"
    >
      <CardHeader
        title={ANSWER_TEXTS.tracksTitle}
        subtitle={ANSWER_TEXTS.tracksSubtitle}
        icon={<Glyph name="film" />}
        iconTone={TileTone.Neutral}
      />
      {tracks.length === 0 ? (
        <p className="answer-note">{noTracks}</p>
      ) : (
        <>
          <ul id={listId} className="answer-tracks" aria-label={ANSWER_TEXTS.tracksList}>
            {tracks.map((track, index) => {
              const named = speciesOf(track);
              return (
                <li key={track.track} className="answer-track">
                  {isAnimal(track) ? (
                    <label className="answer-track__label">
                      <input
                        type="checkbox"
                        className="answer-track__box"
                        checked={selected.includes(track.track)}
                        onChange={(event) => {
                          onSelectedChange(
                            event.target.checked
                              ? all.filter((id) => id === track.track || selected.includes(id))
                              : selected.filter((id) => id !== track.track),
                          );
                        }}
                      />
                      <span className="answer-track__name">{trackName(track, index)}</span>{' '}
                      {named === undefined ? null : (
                        <span className="answer-track__species">{named}</span>
                      )}
                    </label>
                  ) : (
                    <span className="answer-track__label answer-track__label--static">
                      <span className="answer-track__name">{trackName(track, index)}</span>
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
          {animals.length < 2 ? null : (
            <div className="answer-tracks__action">
              <Button
                variant={ButtonVariant.Text}
                onClick={() => {
                  onSelectedChange(everyOne ? [] : all);
                }}
              >
                {everyOne ? ANSWER_TEXTS.markNone : ANSWER_TEXTS.markAll}
              </Button>
            </div>
          )}
          {hint === null ? null : <p className="answer-note">{hint}</p>}
        </>
      )}
    </section>
  );
}

// The card shows what PACHA would save: for each species its count, which comes from the tracks,
// and under it the answers that each animal has in the other fields (UC-02 step 3). Animals that
// have no species yet show only when they have another answer.
function YourAnswerCard({
  tracks,
  fields,
  statuses,
  draft,
  raised,
  onRaisedChange,
  preparing,
  stagesUnread,
  setup,
  extra,
}: {
  readonly setup: ReactNode;
  readonly extra: ReactNode;
  readonly preparing: boolean;
  readonly stagesUnread: boolean;
  readonly tracks: readonly TrackView[];
  readonly fields: readonly FieldToAnswer[];
  readonly statuses: readonly FieldStatus[];
  readonly draft: AnswerDraft;
  readonly raised: RaisedCounts;
  readonly onRaisedChange: (raised: RaisedCounts, gesture?: symbol) => void;
}): ReactNode {
  const species = speciesFieldOf(fields);
  const speciesDone = species !== undefined && isDone(statuses, species);
  const count = fields.find((field) => isCountField(field, fields));
  const animals = tracks.filter(isAnimal);
  const others = groupsOfOtherKinds(tracks);
  // A batch that asks no species field has one group of every animal, which the card names
  // after the list of tracks.
  const groups =
    species === undefined
      ? [{ species: undefined, notVisible: false, doubt: false, tracks: animals }]
      : speciesGroups(draft, animals, species);
  const shown = groups
    .map((group) => ({
      group,
      asked: group.species !== undefined || group.notVisible || group.doubt,
      rows: answerRows(draft, group.tracks, fields),
    }))
    .filter(({ asked, rows }) => asked || rows.some((row) => row.lines.length > 0));
  // The hint under the boxes explains the count that a species' box shows, so it shows only while
  // such a box is there. Frame 490:948 draws it in the state «Con respuesta» and none in
  // «Personas» (D-1117).
  const anySpecies = groups.some(
    (group) => group.species !== undefined || group.notVisible || group.doubt,
  );
  // The text sends her to the list, so it shows only while the list is there: an animal waits for
  // its species, and the species is not Done (UC-02 step 2).
  const askSpecies = species !== undefined && !speciesDone && animals.length > 0 && !anySpecies;
  return (
    <section className="answer-card answer-card--lifted" aria-label={ANSWER_TEXTS.yourTitle}>
      <CardHeader
        title={ANSWER_TEXTS.yourTitle}
        subtitle={ANSWER_TEXTS.yourSubtitle}
        icon={<Glyph name="list-checks" />}
        iconTone={TileTone.Violet}
      />
      {preparing ? <p className="answer-note">{PREPARING_TEXTS.answerToCome}</p> : null}
      {stagesUnread ? <p className="answer-note">{PREPARING_TEXTS.answerUnknown}</p> : null}
      {askSpecies ? (
        <p className="answer-note answer-note--lead">{ANSWER_TEXTS.noSpeciesYet}</p>
      ) : null}
      {shown.map(({ group, asked, rows }) => {
        const title = groupTitle(group, species, speciesDone);
        // She raises the count of a species that she named, never of «No se ve», of a doubt or of
        // animals without a species, which the core's raised counts leave out (UC-02 E5).
        const raisable = asked && count !== undefined ? group.species : undefined;
        const total =
          raisable === undefined
            ? group.tracks.length
            : countOfSpecies(raised, raisable, group.tracks.length);
        const countText =
          total > group.tracks.length ? ANSWER_TEXTS.raisedCount : ANSWER_TEXTS.count;
        return (
          <YourGroup
            key={group.species ?? groupKey(group)}
            title={title}
            count={asked && count !== undefined ? countText(fieldName(count), total) : undefined}
            raise={
              raisable === undefined || count === undefined ? undefined : (
                <RaiseCount
                  field={fieldName(count)}
                  species={title}
                  tracks={group.tracks.length}
                  count={total}
                  onCountChange={(next, gesture) => {
                    onRaisedChange(
                      raiseCount(raised, raisable, group.tracks.length, next),
                      gesture,
                    );
                  }}
                />
              )
            }
            rows={asked ? rows : rows.filter((row) => row.lines.length > 0)}
            tracks={tracks}
          />
        );
      })}
      {others.map(({ kind, tracks: joined }) => (
        <YourGroup
          key={kind}
          title={ANSWER_TEXTS.kindName(kind)}
          count={
            count === undefined ? undefined : ANSWER_TEXTS.count(fieldName(count), joined.length)
          }
          rows={[{ tracks: joined, lines: [] }]}
          tracks={tracks}
        />
      ))}
      {setup}
      {others.length === 0 ? null : (
        <p className="answer-note">
          <span>{ANSWER_TEXTS.peopleNotPublic}</span> <span>{ANSWER_TEXTS.teamAtCamera}</span>{' '}
          <span>{ANSWER_TEXTS.noFieldsOfPeople}</span>
        </p>
      )}
      {count === undefined || !anySpecies ? null : (
        <p className="answer-note">{ANSWER_TEXTS.countHint(fieldName(count))}</p>
      )}
      {extra}
    </section>
  );
}

// The groups that name no species differ by what she answered, so each needs a key of its own.
function groupKey(group: SpeciesGroup): string {
  if (group.notVisible) {
    return 'not-visible';
  }
  return group.doubt ? 'doubt' : 'none';
}

function groupTitle(
  group: SpeciesGroup,
  species: FieldToAnswer | undefined,
  speciesDone: boolean,
): string {
  if (species === undefined) {
    return ANSWER_TEXTS.tracksTitle;
  }
  if (speciesDone && group.species === undefined && !group.notVisible) {
    return ANSWER_TEXTS.speciesDoneGroup;
  }
  if (group.notVisible) {
    return ANSWER_TEXTS.notVisible;
  }
  if (group.doubt) {
    return ANSWER_TEXTS.doubt;
  }
  const choice = species.choices.find((candidate) => candidate.value === group.species);
  return choice === undefined ? ANSWER_TEXTS.withoutSpecies : choiceName(choice);
}

function YourGroup({
  title,
  count,
  raise,
  rows,
  tracks,
}: {
  readonly title: string;
  readonly count: string | undefined;
  readonly raise?: ReactNode;
  readonly rows: readonly AnswerRow[];
  readonly tracks: readonly TrackView[];
}): ReactNode {
  return (
    <div className="answer-group-box">
      <p className="answer-group-box__head">
        <strong className="answer-group-box__name">{title}</strong>
        {count === undefined ? null : <span className="answer-group-box__count">{count}</span>}
      </p>
      {raise}
      <ul className="answer-group-box__tracks">
        {rows.map(({ tracks: joined, lines }) => (
          <li key={joined.map((track) => track.track).join()}>
            <span className="answer-group-box__track">
              {joined.map((track) => trackName(track, tracks.indexOf(track))).join(', ')}
            </span>
            {lines.map((line) => (
              <span key={line.field} className="answer-group-box__line">
                {ANSWER_TEXTS.answerLine(line.field, line.text)}
              </span>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}
