/**
 * A row of chips of which the person picks exactly one, such as the storage of the founding.
 *
 * The chips take the look of the design system's choice chips (Figma «Opciones» [72:602]), and
 * Radix's radio group gives them the keyboard and screen-reader behaviour of radio buttons:
 * Tab reaches the chosen chip and the arrow keys move the choice (D-1106).
 */

import { RadioGroup } from 'radix-ui';
import { type ReactNode, useId } from 'react';

import type { ChoiceOption } from '../../components/ChoiceChips.tsx';
import '../../components/choice-chips.css';

/** What the row shows. */
export interface RadioChipsProps<Value extends string> {
  /** The label above the row, which names the group. */
  readonly label: string;
  /** The chips, in the order the row shows them. */
  readonly options: readonly ChoiceOption<Value>[];
  /** The chosen value; undefined while the person has chosen none. */
  readonly value: Value | undefined;
  /** The text that marks the row as missing, once the person asked to go on without a choice. */
  readonly missing?: string | undefined;
  /** Called with the value of the chip that the person picks. */
  readonly onValueChange: (value: Value) => void;
}

/**
 * Draws the label and the chips.
 *
 * @param props - The label, the chips, the chosen value and the change handler.
 * @returns A radio group whose items look like chips.
 */
export function RadioChips<Value extends string>({
  label,
  options,
  value,
  missing,
  onValueChange,
}: RadioChipsProps<Value>): ReactNode {
  const labelId = useId();
  const missingId = useId();
  // Radix reports the value as a plain string, so the handler maps it back to the caller's
  // typed value through the options.
  const handleChange = (chosen: string): void => {
    const option = options.find((candidate) => candidate.value === chosen);
    if (option !== undefined) {
      onValueChange(option.value);
    }
  };
  return (
    <div className="founding__choice">
      <p id={labelId} className="founding__label">
        {label}
      </p>
      <RadioGroup.Root
        className="choice-chips"
        aria-labelledby={labelId}
        aria-describedby={missing === undefined ? undefined : missingId}
        aria-invalid={missing === undefined ? undefined : true}
        orientation="horizontal"
        value={value ?? ''}
        onValueChange={handleChange}
      >
        {options.map((option) => (
          <RadioGroup.Item key={option.value} value={option.value} className="choice-chip">
            {option.label}
          </RadioGroup.Item>
        ))}
      </RadioGroup.Root>
      {missing === undefined ? null : (
        <p id={missingId} className="founding__error" role="alert">
          {missing}
        </p>
      )}
    </div>
  );
}
