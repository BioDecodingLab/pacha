/**
 * The select of the design system, the Figma's «Lista desplegable» [72:546]: a closed field with
 * a caret, which opens the list of its options (D-1117).
 *
 * The field is a Radix Primitives select, so the arrow keys, Home, End and typing a letter move
 * through the options, and a screen reader hears it as a combobox with its label (D-1106).
 */

import { Select } from 'radix-ui';
import { type ReactNode, useId } from 'react';

import { Glyph } from './icons.tsx';
import { type FieldCheck, FieldFrame, FieldState } from './TextField.tsx';
import './field.css';
import './menu.css';

/** One option of a select. */
export interface SelectOption<Value extends string> {
  /** The value that the select reports when the person chooses the option. */
  readonly value: Value;
  /** The text of the option. */
  readonly label: string;
}

/** What a select shows and does. */
export interface SelectFieldProps<Value extends string> {
  /** The label above the field, which is also its accessible name. */
  readonly label: string;
  /** The options, in the order the list shows them. */
  readonly options: readonly SelectOption<Value>[];
  /** The chosen value, or undefined while the person has chosen none. */
  readonly value: Value | undefined;
  /** Called with the value of the option that the person chooses. */
  readonly onValueChange: (value: Value) => void;
  /** The text of the closed field while no option is chosen, such as «Elige una campaña». */
  readonly placeholder?: string | undefined;
  /** Whether the person may leave the field empty. */
  readonly optional?: boolean | undefined;
  /** A few words after the label that say what the field takes, as «se fija en la campaña» does. */
  readonly hint?: string | undefined;
  /** An icon before the value, such as a map pin, which is decorative: the label names the field. */
  readonly icon?: ReactNode;
  /** The outcome of the screen's check of the choice, if it ran. */
  readonly check?: FieldCheck | undefined;
  /** Whether the label stays out of sight and reaches only assistive tools. */
  readonly labelHidden?: boolean | undefined;
  /** Whether the field takes no input. */
  readonly disabled?: boolean | undefined;
}

/**
 * Draws a select with its label above it.
 *
 * The Figma draws the closed field only, so the open list takes the look of the design system's
 * cards: white, a line, a 12 px radius and the shadow of a pop-up (D-1117).
 *
 * @param props - The label, the options, the chosen value and the change handler.
 * @returns The field's column.
 */
export function SelectField<Value extends string>({
  label,
  options,
  value,
  onValueChange,
  placeholder,
  optional = false,
  hint,
  icon,
  check,
  labelHidden = false,
  disabled = false,
}: SelectFieldProps<Value>): ReactNode {
  const controlId = useId();
  const messageId = useId();
  const hintId = useId();
  const descriptions = [
    hint === undefined ? undefined : hintId,
    check === undefined ? undefined : messageId,
  ].filter((id) => id !== undefined);
  // Radix reports every choice as a plain string, so the handler finds the option again and
  // hands the caller its own typed value.
  const handleChange = (chosen: string): void => {
    const option = options.find((candidate) => candidate.value === chosen);
    if (option !== undefined) {
      onValueChange(option.value);
    }
  };
  return (
    <FieldFrame
      label={label}
      controlId={controlId}
      messageId={messageId}
      optional={optional}
      hint={hint}
      hintId={hintId}
      check={check}
      labelHidden={labelHidden}
    >
      <Select.Root
        value={value ?? ''}
        onValueChange={handleChange}
        disabled={disabled}
        required={!optional}
      >
        <Select.Trigger
          id={controlId}
          className={`field__box field__box--select${check === undefined ? '' : ` field__box--${check.kind}`}${disabled ? ' field__box--disabled' : ''}`}
          aria-invalid={check?.kind === 'error' || undefined}
          aria-describedby={descriptions.length === 0 ? undefined : descriptions.join(' ')}
        >
          {icon === undefined ? null : (
            <span className="field__icon" aria-hidden="true">
              {icon}
            </span>
          )}
          <span className="field__value">
            <Select.Value placeholder={placeholder} />
          </span>
          <Select.Icon className="field__caret">
            <Glyph name="caret-down" />
          </Select.Icon>
          <FieldState check={check} />
        </Select.Trigger>
        <Select.Portal>
          <Select.Content className="menu" position="popper" sideOffset={6}>
            <Select.Viewport>
              {options.map((option) => (
                <Select.Item key={option.value} value={option.value} className="menu__item">
                  <Select.ItemText>{option.label}</Select.ItemText>
                  <Select.ItemIndicator className="menu__check">
                    <Glyph name="check" />
                  </Select.ItemIndicator>
                </Select.Item>
              ))}
            </Select.Viewport>
          </Select.Content>
        </Select.Portal>
      </Select.Root>
    </FieldFrame>
  );
}
