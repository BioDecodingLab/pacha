/**
 * The card of the species field: a search over the organisation's list by name and scientific
 * name at every rank, her recent answers and the values that the coordination shows first
 * (UC-02 step 3; Figma frame 46:841, card «Especie»).
 */

import { type KeyboardEvent, type ReactNode, useId, useState } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { countLabel } from '../import-card/format.ts';
import {
  type ChoiceView,
  chooseValue,
  coarserAnswers,
  type FieldEditing,
  fieldName,
  type FieldToAnswer,
  choiceName,
  isDone,
  type Mark,
  markOfDoubt,
  markOfNotVisible,
  markOfValue,
  toggleDoubt,
  toggleNotVisible,
  type TaxonRank,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { ChoiceGroup, type ChoiceItem } from './ChoiceGroup.tsx';
import { isTextEntry } from './text-entry.ts';
import { firstChoices, rankWord, recentChoices, searchChoices } from './species-search.ts';

const RANK_TONES: Readonly<Record<TaxonRank, BadgeTone>> = {
  species: BadgeTone.Success,
  genus: BadgeTone.Info,
  family: BadgeTone.Violet,
  order: BadgeTone.Neutral,
  class: BadgeTone.Neutral,
};

/** The most values that the shortcuts 1 to 9 reach. */
const SHORTCUTS = 9;

// A species row shows the common name, then the scientific name, and the rank at its end, so
// the rank never rests on colour alone: the badge says it in words (D-1106).
function rowOf(choice: ChoiceView, shortcut: number | undefined): ChoiceItem {
  return {
    value: choice.value,
    name: choiceName(choice),
    detail: choice.scientific_name ?? undefined,
    lead: shortcut === undefined ? undefined : String(shortcut),
    shortcut: shortcut === undefined ? undefined : String(shortcut),
    trail:
      choice.rank === null ? undefined : (
        <Badge tone={RANK_TONES[choice.rank]}>{rankWord(choice.rank)}</Badge>
      ),
  };
}

/**
 * Draws the species card.
 *
 * At its head, the row «No sé qué animal es» flags the species of the selected animals with a
 * doubt, and a value of a coarser rank than the species shows with a note that says how PACHA
 * counts it (UC-02 V2 and V3). Her recent answers come first under «Tus últimas respuestas»,
 * ordered by the time of her latest answer, and then every value that the coordination marked as
 * shown first. A text in the search box replaces both with the values that match it. The keys 1
 * to 9 choose one of the first nine values of the first list while the focus is inside the card
 * and outside the search box, so a digit typed in the box stays text (WCAG 2.2 criterion 2.1.4).
 *
 * @param props - The species field and what the panel knows of her marks.
 * @returns The card.
 */
export function SpeciesCard({
  field,
  editing,
}: {
  readonly field: FieldToAnswer;
  readonly editing: FieldEditing;
}): ReactNode {
  const { draft, selected, statuses, onDraftChange } = editing;
  const [query, setQuery] = useState('');
  const labelId = useId();
  const recentId = useId();
  const noteId = useId();
  const name = fieldName(field);
  const header = (
    <CardHeader
      title={name}
      subtitle={ANSWER_TEXTS.speciesSubtitle(countLabel(field.choices.length))}
      icon={<Glyph name="list-checks" />}
      iconTone={TileTone.Warning}
    />
  );
  if (isDone(statuses, field)) {
    return (
      <section
        className="answer-card answer-card--field"
        data-field={field.field}
        aria-label={name}
      >
        {header}
        <DoneNote />
      </section>
    );
  }
  const noSelection = selected.length === 0;
  const flag = markOfDoubt(draft, selected, field.field);
  const coarser = coarserAnswers(draft, selected, field);
  const choose = (value: string): void => {
    onDraftChange(chooseValue(draft, selected, field, value));
  };
  const searching = query.trim() !== '';
  const found = searchChoices(field.choices, query);
  const recents = searching ? [] : recentChoices(field.choices);
  const first = firstChoices(field.choices);
  const shown = searching ? found.shown.map((choice) => rowOf(choice, undefined)) : null;
  // Every marked value shows (UC-43 V4 step 2), but a digit reaches only the first nine, so the
  // rows after the ninth carry no key.
  const firstRows = first.map((choice, index) =>
    rowOf(choice, index < SHORTCUTS ? index + 1 : undefined),
  );
  const markOf = (value: string) => markOfValue(draft, selected, field.field, value);
  const notVisible = markOfNotVisible(draft, selected, field.field);
  const onKeyDown = (event: KeyboardEvent<HTMLElement>): void => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) {
      return;
    }
    if (isTextEntry(event.target) || searching || noSelection) {
      return;
    }
    const choice = /^[1-9]$/u.test(event.key) ? first[Number(event.key) - 1] : undefined;
    if (choice !== undefined) {
      event.preventDefault();
      choose(choice.value);
    }
  };
  return (
    // eslint-disable-next-line jsx-a11y-x/no-noninteractive-element-interactions -- the card only catches the digits that bubble from the controls inside it, so a digit pressed elsewhere on the screen does nothing (WCAG 2.2 criterion 2.1.4).
    <section
      className="answer-card answer-card--field"
      data-field={field.field}
      aria-label={name}
      onKeyDown={onKeyDown}
    >
      {header}
      <FlagRow
        mark={flag}
        disabled={noSelection}
        onToggle={() => {
          onDraftChange(toggleDoubt(draft, selected, field));
        }}
      />
      {coarser.length === 0 ? null : (
        <div className="answer-group">
          <ul className="answer-yours" aria-label={ANSWER_TEXTS.coarserLabel}>
            {coarser.map(({ choice, rank }) => (
              <li key={choice.value} className="answer-yours__row">
                <span className="answer-yours__icon" aria-hidden="true">
                  <Glyph name="check-circle" />
                </span>
                <span className="answer-yours__text">
                  <span className="answer-yours__name">{choiceName(choice)}</span>
                  <span className="answer-yours__detail">
                    {ANSWER_TEXTS.yourRank(rankWord(rank), choice.scientific_name)}
                  </span>
                </span>
              </li>
            ))}
          </ul>
          <p className="answer-info" role="status">
            {ANSWER_TEXTS.coarserNote}
          </p>
        </div>
      )}
      <SearchField
        label={ANSWER_TEXTS.searchLabel}
        value={query}
        aria-keyshortcuts={ANSWER_TEXTS.searchKey}
        onChange={(event) => {
          setQuery(event.target.value);
        }}
      />
      <p className="answer-note">{ANSWER_TEXTS.rankHint}</p>
      {recents.length === 0 ? null : (
        <div className="answer-group">
          <p id={recentId} className="answer-group__label">
            {ANSWER_TEXTS.recent}
          </p>
          <ChoiceGroup
            labelledBy={recentId}
            items={recents.map((choice) => ({
              value: choice.value,
              name: choiceName(choice),
              lead: <Glyph name="clock" />,
            }))}
            layout="chips"
            several={false}
            markOf={markOf}
            onChoose={choose}
            disabled={noSelection}
          />
        </div>
      )}
      <div className="answer-group">
        <p id={labelId} className="answer-group__label">
          {shown === null ? ANSWER_TEXTS.firstOfList : ANSWER_TEXTS.results}
        </p>
        {shown !== null && found.total === 0 ? (
          <p className="answer-note" role="status">
            {ANSWER_TEXTS.noResults}
          </p>
        ) : (
          <ChoiceGroup
            labelledBy={labelId}
            items={shown ?? firstRows}
            layout="rows"
            several={false}
            markOf={markOf}
            onChoose={choose}
            disabled={noSelection}
          />
        )}
        {shown !== null && found.total > found.shown.length ? (
          <p className="answer-note" role="status">
            {ANSWER_TEXTS.resultCount(countLabel(found.shown.length), countLabel(found.total))}
          </p>
        ) : null}
        {shown === null ? <p className="answer-note">{ANSWER_TEXTS.firstNote}</p> : null}
      </div>
      <button
        type="button"
        className="choice-chip answer-not-visible"
        aria-pressed={notVisible === 'mixed' ? 'mixed' : notVisible === 'on'}
        aria-describedby={noteId}
        disabled={noSelection}
        onClick={() => {
          onDraftChange(toggleNotVisible(draft, selected, field));
        }}
        data-state={notVisible === 'on' ? 'on' : 'off'}
        data-mixed={notVisible === 'mixed' ? true : undefined}
      >
        {ANSWER_TEXTS.notVisible}
      </button>
      <p id={noteId} className="answer-note">
        {ANSWER_TEXTS.notVisibleNote}
      </p>
    </section>
  );
}

// The row that flags the species. It stands at the head of the card, as frame 182:15693 draws it,
// and it is a toggle, so the one control sets the flag and takes it off (UC-02 V2). The button
// covers the whole row and holds only the name, and the hint stays outside it as the description,
// as the rows of the list do, so the control's name is the text it shows (WCAG 2.2 criterion
// 2.5.3, D-1106). The note that says what a flag does shows while a selected animal holds one.
function FlagRow({
  mark,
  disabled,
  onToggle,
}: {
  readonly mark: Mark;
  readonly disabled: boolean;
  readonly onToggle: () => void;
}): ReactNode {
  const hintId = useId();
  const noteId = useId();
  return (
    <div className="answer-group">
      <div
        className="answer-flag"
        data-state={mark === 'on' ? 'on' : 'off'}
        data-mixed={mark === 'mixed' ? true : undefined}
      >
        <span className="answer-flag__icon" aria-hidden="true">
          <Glyph name="question" />
        </span>
        <button
          type="button"
          className="answer-flag__button"
          aria-pressed={mark === 'mixed' ? 'mixed' : mark === 'on'}
          aria-describedby={mark === 'off' ? hintId : `${hintId} ${noteId}`}
          disabled={disabled}
          onClick={onToggle}
        >
          {ANSWER_TEXTS.flagTitle}
        </button>
        <span id={hintId} className="answer-flag__hint">
          {ANSWER_TEXTS.flagHint}
        </span>
      </div>
      {mark === 'off' ? null : (
        <p id={noteId} className="answer-info" role="status">
          {ANSWER_TEXTS.flagNote}
        </p>
      )}
    </div>
  );
}

/**
 * Says that a field is already resolved and asks nothing of her (D-805).
 *
 * @returns The note with its mark.
 */
export function DoneNote(): ReactNode {
  return (
    <p className="answer-done">
      <Badge tone={BadgeTone.Success} icon={<Glyph name="check-circle" />}>
        {ANSWER_TEXTS.done}
      </Badge>
      <span>{ANSWER_TEXTS.doneNote}</span>
    </p>
  );
}
