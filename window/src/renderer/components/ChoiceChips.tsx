/**
 * The choice chips of the design system, the Figma's «Opciones» [72:602]: a row of options of
 * which the person chooses any number, such as the behaviours an animal shows (D-1117).
 *
 * The row is a Radix Primitives toggle group, so Tab enters the row once, the arrow keys move along
 * it, Space chooses, and a screen reader hears the row as a toolbar of buttons, each pressed or
 * released (D-1106).
 */

import { ToggleGroup } from 'radix-ui';
import type { ReactNode } from 'react';

import './choice-chips.css';
import { Glyph } from './icons.tsx';

/** One chip of the row. */
export interface ChoiceOption<Value extends string> {
  /** The value that the row reports when the chip is chosen. */
  readonly value: Value;
  /** The text of the chip, which is also its accessible name. */
  readonly label: string;
}

/** What a row of choice chips shows and does. */
export interface ChoiceChipsProps<Value extends string> {
  /** What the row chooses, such as «Comportamiento»; a screen reader announces it with the row. */
  readonly label: string;
  /** The chips, in the order they are drawn. */
  readonly options: readonly ChoiceOption<Value>[];
  /** The values of the chosen chips. */
  readonly value: readonly Value[];
  /** Called with the values of the chosen chips, in the order of the options. */
  readonly onValueChange: (value: readonly Value[]) => void;
  /** Whether a chosen chip is blue with a tick, as the catalogue's frames draw a characteristic. */
  readonly tick?: boolean | undefined;
}

/**
 * Draws the row; a chosen chip turns dark with white text, or pale with dark text in the dark mode.
 * With `tick`, a chosen chip is blue with a tick instead (frame 959:171354).
 *
 * The Figma draws a chosen chip 30 px high without a line and the others 32 px high with one,
 * so a chip would change height when chosen. Every chip keeps 32 px here, the chosen one with a
 * clear line (D-1117).
 *
 * @param props - The row's name, chips, chosen values and change handler.
 * @returns A toolbar of toggle buttons.
 */
export function ChoiceChips<Value extends string>({
  label,
  options,
  value,
  onValueChange,
  tick = false,
}: ChoiceChipsProps<Value>): ReactNode {
  // Radix reports the chosen values as plain strings in the order they were chosen, so the
  // handler maps them back to the caller's typed values in the order of the options.
  const handleChange = (chosen: string[]): void => {
    onValueChange(options.filter((option) => chosen.includes(option.value)).map((o) => o.value));
  };
  return (
    <ToggleGroup.Root
      type="multiple"
      className={tick ? 'choice-chips choice-chips--tick' : 'choice-chips'}
      aria-label={label}
      value={[...value]}
      onValueChange={handleChange}
    >
      {options.map((option) => (
        <ToggleGroup.Item key={option.value} value={option.value} className="choice-chip">
          {tick && value.includes(option.value) ? (
            <span className="choice-chip__tick" aria-hidden="true">
              <Glyph name="check" />
            </span>
          ) : null}
          {option.label}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}
