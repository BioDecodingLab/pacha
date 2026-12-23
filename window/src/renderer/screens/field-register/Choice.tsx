/**
 * One choice among a few, drawn as the Figma's chips and built on native radio buttons, so
 * that the keyboard and a screen reader work without extra code (D-1106).
 */

import { type ReactNode, useId } from 'react';

/** One option of a choice. */
export interface ChoiceOption {
  readonly value: string;
  readonly label: string;
}

export interface ChoiceProps {
  /** What the person chooses, read by a screen reader before the options. */
  readonly label: string;
  readonly options: readonly ChoiceOption[];
  /** The chosen value, or undefined while she has not chosen. */
  readonly value: string | undefined;
  readonly onChange: (value: string) => void;
}

/**
 * Draws the options of one choice.
 *
 * @param props - The label, the options, the chosen value and what a change does.
 * @returns The group of chips.
 */
export function Choice({ label, options, value, onChange }: ChoiceProps): ReactNode {
  const name = useId();
  return (
    <fieldset className="register-choice">
      <legend className="visually-hidden">{label}</legend>
      {options.map((option) => (
        <label key={option.value} className="register-choice__chip">
          <input
            type="radio"
            name={name}
            checked={value === option.value}
            onChange={() => {
              onChange(option.value);
            }}
          />
          <span>{option.label}</span>
        </label>
      ))}
    </fieldset>
  );
}
