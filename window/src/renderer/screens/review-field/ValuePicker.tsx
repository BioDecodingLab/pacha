/**
 * The control that takes her answer on the field: a search over the values of a species field, the
 * rows of a list field, or a box for a number (UC-16 step 3, V3; Figma frame 50:1784, card «Tu
 * respuesta como experta»).
 *
 * The control only holds what she chose. Saving it is the screen's act, and the choice stays out
 * of reach once the answer is locked (D-737). A species field draws one search box, which holds
 * her choice under a 2 px amber line, and lists the values while she has none, is typing or has
 * the focus in the list, so the arrow keys can still browse the rows. Once the focus leaves, the
 * list goes and the box stands alone, as frame 50:1784 draws it.
 */

import { type ReactNode, useEffect, useId, useRef, useState } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { ChoiceGroup, type ChoiceItem } from '../annotate-sequence/ChoiceGroup.tsx';
import { choiceName } from '../annotate-sequence/answer-draft.ts';
import { firstChoices, RESULT_LIMIT, searchChoices } from '../annotate-sequence/species-search.ts';
import { CARD_TEXTS } from './review-texts.ts';
import { type Choice, type FieldInfo, valueLabel } from './review-view.ts';

/** What the control needs. */
export interface ValuePickerProps {
  /** The field and the values that she may choose. */
  readonly info: FieldInfo;
  /** What she chose and has not saved, or null. */
  readonly choice: Choice | null;
  /** Whether the answer is locked or a save is under way. */
  readonly disabled: boolean;
  /** Called with what she chose, or null when she clears a number. */
  readonly onChoose: (choice: Choice | null) => void;
}

function rowOf(info: FieldInfo, value: string): ChoiceItem | undefined {
  const known = info.choices.find((choice) => choice.value === value);
  return known === undefined
    ? undefined
    : { value, name: choiceName(known), detail: known.scientific_name ?? undefined };
}

function rowsOf(info: FieldInfo, values: readonly string[]): readonly ChoiceItem[] {
  return values.flatMap((value) => rowOf(info, value) ?? []);
}

/**
 * Draws the control that fits the field's kind.
 *
 * @param props - The field, what she chose and the handler.
 * @returns The species search, the rows of a list, the number box, or a note for an individual.
 */
export function ValuePicker(props: ValuePickerProps): ReactNode {
  const { info } = props;
  if (info.kind === 'individual') {
    return <p className="answer-note">{CARD_TEXTS.individualField}</p>;
  }
  if (info.kind === 'number') {
    return <NumberBox {...props} />;
  }
  return <Values {...props} search={info.kind === 'species'} />;
}

function Values({
  info,
  choice,
  disabled,
  onChoose,
  search,
}: ValuePickerProps & { readonly search: boolean }): ReactNode {
  // The text she typed, or null while the box shows her choice. The box keeps what she typed until
  // she picks a row, so a Tab from the box reaches the rows that her words found.
  const [query, setQuery] = useState<string | null>(null);
  const labelId = useId();
  // Whether the focus sits in the search box or the list. An arrow key chooses the row that it
  // moves to, so the list must stay while she browses it with the keyboard.
  const [inside, setInside] = useState(false);
  const region = useRef<HTMLDivElement>(null);
  // Native focus events: the wrapper is no control, so it takes no handler of its own in the JSX.
  useEffect(() => {
    const element = region.current;
    if (element === null) {
      return undefined;
    }
    const enter = (): void => {
      setInside(true);
    };
    const leave = (event: FocusEvent): void => {
      if (!(event.relatedTarget instanceof Node && element.contains(event.relatedTarget))) {
        setInside(false);
      }
    };
    element.addEventListener('focusin', enter);
    element.addEventListener('focusout', leave);
    return () => {
      element.removeEventListener('focusin', enter);
      element.removeEventListener('focusout', leave);
    };
  }, []);
  const chosen = choice?.kind === 'value' ? choice.value : undefined;
  // Only the search box sets a query, so a list field never types.
  const typing = query !== null;
  const searching = typing && query.trim() !== '';
  // A species field lists its values while she has chosen none, is typing or holds the focus in
  // them; a list field always lists them, since its rows are the control.
  const listed = !search || chosen === undefined || typing || inside;
  const found = searchChoices(info.choices, searching ? query : '');
  const first = firstChoices(info.choices);
  const start = first.length > 0 ? first : info.choices.slice(0, RESULT_LIMIT);
  const shown = rowsOf(
    info,
    (searching ? found.shown : start).map((one) => one.value),
  );
  const chosenValue = info.values.find((one) => one.value === chosen);
  const boxText = query ?? (chosenValue === undefined ? '' : valueLabel(chosenValue));
  // While the box shows her choice, a click or a Tab into it selects the text, so her first key
  // replaces the choice in place of adding to its words.
  const selectChoice = (event: { readonly currentTarget: HTMLInputElement }): void => {
    if (query === null) {
      event.currentTarget.select();
    }
  };
  return (
    <div ref={region} className="review-values">
      {search ? (
        <>
          <div
            className={
              chosen !== undefined && !typing
                ? 'review-search review-search--chosen'
                : 'review-search'
            }
          >
            <SearchField
              label={CARD_TEXTS.searchLabel}
              value={boxText}
              disabled={disabled}
              onFocus={selectChoice}
              onClick={selectChoice}
              onChange={(event) => {
                setQuery(event.target.value);
              }}
            />
          </div>
          <p className="answer-note">{CARD_TEXTS.rankHint}</p>
        </>
      ) : null}
      {listed ? (
        <div className="answer-group">
          <p id={labelId} className="answer-group__label">
            {searching ? CARD_TEXTS.results : CARD_TEXTS.valuesLabel}
          </p>
          {searching && found.total === 0 ? (
            <p className="answer-note" role="status">
              {CARD_TEXTS.noResults}
            </p>
          ) : (
            <ChoiceGroup
              labelledBy={labelId}
              items={shown}
              layout="rows"
              several={false}
              markOf={(value) => (value === chosen ? 'on' : 'off')}
              onChoose={(value) => {
                onChoose({ kind: 'value', value });
                setQuery(null);
              }}
              disabled={disabled}
            />
          )}
        </div>
      ) : null}
    </div>
  );
}

function NumberBox({ info, disabled, onChoose }: ValuePickerProps): ReactNode {
  const id = useId();
  const hintId = useId();
  // The panel starts again for each field, so the box starts empty and keeps what she types.
  const [text, setText] = useState('');
  const { range } = info;
  return (
    <div className="answer-field">
      <label className="answer-field__label" htmlFor={id}>
        {CARD_TEXTS.numberLabel(info.name, info.unit)}
      </label>
      <div className="field__box">
        <span className="field__icon" aria-hidden="true">
          <Glyph name="pencil" />
        </span>
        <input
          id={id}
          className="field__input"
          type="number"
          inputMode="numeric"
          step={1}
          min={range?.lowest}
          max={range?.highest}
          value={text}
          disabled={disabled}
          aria-describedby={range === null ? undefined : hintId}
          onChange={(event) => {
            setText(event.target.value);
            const count = Number(event.target.value);
            onChoose(
              event.target.value.trim() === '' || !Number.isInteger(count)
                ? null
                : { kind: 'number', count },
            );
          }}
        />
      </div>
      {range === null ? null : (
        <p id={hintId} className="answer-note">
          {CARD_TEXTS.numberRange(String(range.lowest), String(range.highest))}
        </p>
      )}
    </div>
  );
}
