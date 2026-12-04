/**
 * The values of one field as she chooses them: chips for a short list and rows for a list whose
 * values carry a definition, with the keyboard and screen-reader behaviour of Radix Primitives
 * (D-1106).
 *
 * A field of one value is a radio group, and a field of several values is a group of toggle
 * buttons, so Tab enters the group once and the arrow keys move along it. Each value reads
 * pressed on every selected animal, on some of them («mixed») or on none.
 */

import { RadioGroup, ToggleGroup } from 'radix-ui';
import { type ReactNode, useId } from 'react';

import type { Mark } from './answer-draft.ts';

import '../../components/choice-chips.css';

/** One value that she may choose. */
export interface ChoiceItem {
  /** What the group reports when she chooses the value. */
  readonly value: string;
  /** The value's name, which is also the control's accessible name. */
  readonly name: string;
  /** What the control draws before the name, such as a clock on a recent answer. */
  readonly lead?: ReactNode;
  /** What the control draws under the name, such as the scientific name of a species. */
  readonly detail?: ReactNode;
  /** What the control draws at its end, such as the rank of a species. */
  readonly trail?: ReactNode;
  /** The one-line definition of the value, which a row shows under its name (D-808). */
  readonly definition?: string | undefined;
  /** The key that chooses the value while the focus is in the card, when it has one. */
  readonly shortcut?: string | undefined;
}

/** How the values are drawn. */
export type ChoiceLayout = 'chips' | 'rows';

/** What a group of values shows and does. */
export interface ChoiceGroupProps {
  /** The ID of the text that names the group, such as the field's label. */
  readonly labelledBy: string;
  /** The values, in the order they are drawn. */
  readonly items: readonly ChoiceItem[];
  /** Chips in a wrapping row, or rows with the definition under each name. */
  readonly layout: ChoiceLayout;
  /** Whether the field takes several values. */
  readonly several: boolean;
  /** Says how each value is marked on the selected animals. */
  readonly markOf: (value: string) => Mark;
  /** Called with the value that she chose; a field of several values toggles it. */
  readonly onChoose: (value: string) => void;
  /** Whether no animal is selected, so no value can be chosen. */
  readonly disabled: boolean;
  /** The ID of a note that describes the group, such as «No se ve» counts as an answer. */
  readonly describedBy?: string | undefined;
}

/**
 * Draws the values of one field.
 *
 * @param props - The group's label, values, layout, marks and handler.
 * @returns A radio group, or a group of toggle buttons for a field of several values.
 */
export function ChoiceGroup({
  labelledBy,
  items,
  layout,
  several,
  markOf,
  onChoose,
  disabled,
  describedBy,
}: ChoiceGroupProps): ReactNode {
  const className = layout === 'chips' ? 'choice-chips' : 'answer-rows';
  const on = items.filter((item) => markOf(item.value) === 'on').map((item) => item.value);
  if (several) {
    return (
      <ToggleGroup.Root
        type="multiple"
        className={className}
        aria-labelledby={labelledBy}
        aria-describedby={describedBy}
        value={on}
        disabled={disabled}
        onValueChange={(next) => {
          for (const item of items) {
            if (next.includes(item.value) !== on.includes(item.value)) {
              onChoose(item.value);
            }
          }
        }}
      >
        {items.map((item) => (
          <ChoiceOption key={item.value} item={item} layout={layout} mark={markOf(item.value)}>
            {(props) => <ToggleGroup.Item {...props} value={item.value} />}
          </ChoiceOption>
        ))}
      </ToggleGroup.Root>
    );
  }
  return (
    <RadioGroup.Root
      className={className}
      aria-labelledby={labelledBy}
      aria-describedby={describedBy}
      orientation={layout === 'chips' ? 'horizontal' : 'vertical'}
      value={on[0] ?? ''}
      disabled={disabled}
      onValueChange={onChoose}
    >
      {items.map((item) => (
        <ChoiceOption key={item.value} item={item} layout={layout} mark={markOf(item.value)}>
          {(props) => <RadioGroup.Item {...props} value={item.value} />}
        </ChoiceOption>
      ))}
    </RadioGroup.Root>
  );
}

interface ChoiceOptionProps {
  readonly item: ChoiceItem;
  readonly layout: ChoiceLayout;
  readonly mark: Mark;
  /** Draws the Radix item with the attributes that both kinds of group share. */
  readonly children: (props: {
    readonly className: string;
    readonly 'aria-describedby': string | undefined;
    readonly 'aria-keyshortcuts': string | undefined;
    readonly 'data-mixed': true | undefined;
    readonly children: ReactNode;
  }) => ReactNode;
}

// A chip is the item itself, and a row wraps the item with its definition so the definition
// stays outside the control's name and a screen reader reads it as the control's description.
function ChoiceOption({ item, layout, mark, children }: ChoiceOptionProps): ReactNode {
  const definitionId = useId();
  // The spaces between the parts keep the control's name readable where the styles lay the parts
  // out in columns: «Tapir de montaña Tapirus pinchaque especie».
  const name = (
    <>
      {item.lead === undefined ? null : (
        <span className="answer-choice__lead" aria-hidden="true">
          {item.lead}
        </span>
      )}
      <span className="answer-choice__text">
        <span className="answer-choice__name">{item.name}</span>
        {item.detail === undefined ? null : (
          <>
            {' '}
            <span className="answer-choice__detail">{item.detail}</span>
          </>
        )}
      </span>
      {item.trail === undefined ? null : (
        <>
          {' '}
          <span className="answer-choice__trail">{item.trail}</span>
        </>
      )}
    </>
  );
  const shared = {
    'aria-keyshortcuts': item.shortcut,
    'data-mixed': mark === 'mixed' ? (true as const) : undefined,
  };
  if (layout === 'chips') {
    return children({
      ...shared,
      className: 'choice-chip',
      'aria-describedby': undefined,
      children: name,
    });
  }
  return (
    <div className="answer-row">
      {children({
        ...shared,
        className: 'answer-row__button',
        'aria-describedby': item.definition === undefined ? undefined : definitionId,
        children: name,
      })}
      {item.definition === undefined ? null : (
        <span id={definitionId} className="answer-row__definition">
          {item.definition}
        </span>
      )}
    </div>
  );
}
