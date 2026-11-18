/**
 * The filter button of a table's bar, the Figma's «filtro Estado» [73:381]: a button with a
 * funnel and a caret that opens a menu of values to keep (D-1117).
 *
 * The menu is a Radix Primitives menu, so Enter or the down arrow opens it, the arrow keys move in
 * it, Space ticks a value, and Escape closes it and gives the focus back to the button (D-1106).
 */

import { DropdownMenu } from 'radix-ui';
import type { ReactNode } from 'react';

import { Glyph } from './icons.tsx';
import './data-table.css';
import './menu.css';

/** One value of the filter. */
export interface FilterOption<Value extends string> {
  /** The value that the filter keeps when the person ticks it. */
  readonly value: Value;
  /** The text of the value. */
  readonly label: string;
}

/** What a filter menu shows and does. */
export interface FilterMenuProps<Value extends string> {
  /** What the filter chooses by, such as «Estado». */
  readonly label: string;
  /** The values, in the order the menu lists them. */
  readonly options: readonly FilterOption<Value>[];
  /** The ticked values; none ticked keeps every row. */
  readonly selected: readonly Value[];
  /** Called with the ticked values, in the order of the options. */
  readonly onSelectedChange: (selected: readonly Value[]) => void;
}

/**
 * Draws the filter button and its menu.
 *
 * The Figma draws the button with no value ticked. Once the person ticks values, the button adds
 * their count, «Estado · 2», so the button names the filter in force in words, since colour never
 * carries a meaning alone (D-1106, D-1117).
 *
 * @param props - The filter's name, values, ticked values and handler.
 * @returns The button, which opens the menu.
 */
export function FilterMenu<Value extends string>({
  label,
  options,
  selected,
  onSelectedChange,
}: FilterMenuProps<Value>): ReactNode {
  const toggle = (value: Value, ticked: boolean): void => {
    onSelectedChange(
      options
        .map((option) => option.value)
        .filter((candidate) => (candidate === value ? ticked : selected.includes(candidate))),
    );
  };
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className="filter-button">
        <span className="filter-button__icon" aria-hidden="true">
          <Glyph name="funnel" />
        </span>
        <span>
          {label}
          {selected.length === 0 ? null : ` · ${String(selected.length)}`}
        </span>
        <span className="filter-button__caret" aria-hidden="true">
          <Glyph name="caret-down" />
        </span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="menu" align="end" sideOffset={6}>
          {options.map((option) => (
            <DropdownMenu.CheckboxItem
              key={option.value}
              className="menu__item"
              checked={selected.includes(option.value)}
              onCheckedChange={(ticked) => {
                toggle(option.value, ticked);
              }}
              // The menu stays open after a tick, so the person can tick several values.
              onSelect={(event) => {
                event.preventDefault();
              }}
            >
              <span className="menu__box" aria-hidden="true">
                <DropdownMenu.ItemIndicator>
                  <Glyph name="check" />
                </DropdownMenu.ItemIndicator>
              </span>
              {option.label}
            </DropdownMenu.CheckboxItem>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
