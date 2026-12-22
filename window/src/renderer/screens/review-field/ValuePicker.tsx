/**
 * The control that takes her answer on the field: a search over the values of a species field, the
 * rows of a list field, or a box for a number (UC-16 step 3, V3; Figma frame 50:1784, card «Tu
 * respuesta como experta»).
 *
 * The control only holds what she chose. Saving it is the screen's act, and the choice stays out
 * of reach once the answer is locked (D-737). A species field draws one search box, which holds
 * her choice under a 2 px amber line. It lists values while she has none, and while the focus is
 * in the box or a row, so the arrow keys can browse the rows. After a pick the rows stay as her
 * words found them, until she types again, presses «Tampoco sé» or leaves the control. Once the
 * focus leaves, a box that holds a choice stands alone, as frame 50:1784 draws it. Typing in the box drops what she chose, since the box then shows her
 * words, and a save must never lock an answer that the screen no longer shows (D-737). A list
 * field lists every value, those that the coordination shows first ahead (UC-43 V4).
 */

import { type ReactNode, useEffect, useId, useRef, useState } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { ChoiceGroup, type ChoiceItem } from '../annotate-sequence/ChoiceGroup.tsx';
import { choiceName, type ChoiceView } from '../annotate-sequence/answer-draft.ts';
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
  /** Called with what she chose, or null when she types a search or clears a number. */
  readonly onChoose: (choice: Choice | null) => void;
  /** What the control draws last, such as «Tampoco sé», whose focus keeps a species field's rows. */
  readonly children: ReactNode;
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

// The values before any search. A species field has a search box, so it starts from the values
// marked shown first, or from the first RESULT_LIMIT when none is marked. The rows of a list field
// are its only control, so it lists every value, the marked ones ahead (UC-43 V4).
function startOf(choices: readonly ChoiceView[], search: boolean): readonly ChoiceView[] {
  const marked = firstChoices(choices);
  if (!search) {
    return [...marked, ...choices.filter((choice) => !choice.shown_first)];
  }
  return marked.length > 0 ? marked : choices.slice(0, RESULT_LIMIT);
}

/**
 * Draws the control that fits the field's kind.
 *
 * @param props - The field, what she chose, the handler and what follows the values.
 * @returns The species search, the rows of a list, the number box, or a note for an individual,
 *   each followed by the children.
 */
export function ValuePicker(props: ValuePickerProps): ReactNode {
  const { info, children } = props;
  if (info.kind === 'individual') {
    return (
      <>
        <p className="answer-note">{CARD_TEXTS.individualField}</p>
        {children}
      </>
    );
  }
  if (info.kind === 'number') {
    return (
      <>
        <NumberBox {...props} />
        {children}
      </>
    );
  }
  return <Values {...props} search={info.kind === 'species'} />;
}

function Values({
  info,
  choice,
  disabled,
  onChoose,
  search,
  children,
}: ValuePickerProps & { readonly search: boolean }): ReactNode {
  // The text she typed, or null while the box shows her choice. The box keeps what she typed until
  // she picks a row, so a Tab from the box reaches the rows that her words found.
  const [query, setQuery] = useState<string | null>(null);
  // The words that found the row that she picked. The rows stay as those words found them, so the
  // picked row keeps the focus and the arrow keys reach the others.
  const [keptWords, setKeptWords] = useState<string | null>(null);
  const labelId = useId();
  // Whether the focus came to the search box or a row and has not left the control since. An arrow
  // key chooses the row that it moves to, so the rows must stay while she browses them.
  const [inside, setInside] = useState(false);
  const whole = useRef<HTMLDivElement>(null);
  const values = useRef<HTMLDivElement>(null);
  // Native focus events: the wrappers are no controls, so they take no handler in the JSX. Only a
  // focus on the box or a row shows the rows. Rows that appeared as she pressed «Tampoco sé» would
  // move it from under the pointer, and the click would be lost.
  useEffect(() => {
    const control = whole.current;
    const browsed = values.current;
    if (control === null || browsed === null) {
      return undefined;
    }
    const enter = (): void => {
      setInside(true);
    };
    const leave = (event: FocusEvent): void => {
      // A switch to another window blurs the row that has the focus, which stays the active
      // element. The rows stay, or she would come back to a row that is gone.
      if (event.target === document.activeElement) {
        return;
      }
      if (!(event.relatedTarget instanceof Node && control.contains(event.relatedTarget))) {
        setInside(false);
        setKeptWords(null);
      }
    };
    browsed.addEventListener('focusin', enter);
    control.addEventListener('focusout', leave);
    return () => {
      browsed.removeEventListener('focusin', enter);
      control.removeEventListener('focusout', leave);
    };
  }, []);
  // «Tampoco sé» takes the place of her words too, so the box empties and the rows start over.
  if (choice?.kind === 'unknown' && (query !== null || keptWords !== null)) {
    setQuery(null);
    setKeptWords(null);
  }
  const chosen = choice?.kind === 'value' ? choice.value : undefined;
  // The words behind the rows. Only the search box sets them, so a list field never searches.
  const words = query ?? keptWords;
  const searching = words !== null && words.trim() !== '';
  // A species field lists values while none is chosen, which includes while she types, and while
  // the focus is in the box or a row, or moved on from them to «Tampoco sé». A list field always
  // lists them, since its rows are the control.
  const listed = !search || chosen === undefined || inside;
  const found = searchChoices(info.choices, searching ? words : '');
  const shown = rowsOf(
    info,
    (searching ? found.shown : startOf(info.choices, search)).map((one) => one.value),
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
    <div ref={whole} className="review-values">
      <div ref={values} className="review-values">
        {search ? (
          <>
            <div
              className={
                chosen === undefined ? 'review-search' : 'review-search review-search--chosen'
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
                  // Her words take the place of her choice in the box, so the choice goes too. A
                  // save would otherwise lock an answer that the screen no longer shows (D-737).
                  onChoose(null);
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
                  setKeptWords(words);
                  setQuery(null);
                }}
                disabled={disabled}
              />
            )}
          </div>
        ) : null}
      </div>
      {children}
    </div>
  );
}

function NumberBox({ info, choice, disabled, onChoose }: ValuePickerProps): ReactNode {
  const id = useId();
  const hintId = useId();
  // The panel starts again for each field, so the box starts empty and keeps what she types.
  const [text, setText] = useState('');
  const { range } = info;
  // «Tampoco sé» takes the place of her number, so the box lets go of it. A box that kept the
  // number would still show it once she releases the chip, with no number to save.
  if (choice?.kind === 'unknown' && text !== '') {
    setText('');
  }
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
