/**
 * The switch of the design system, the Figma's «Interruptores» [72:574]: a setting that is on or
 * off, with its label beside it (D-1117).
 *
 * The switch is a Radix Primitives switch, so Space toggles it and a screen reader hears its label
 * and whether it is on (D-1106).
 */

import { Switch as RadixSwitch } from 'radix-ui';
import { type ReactNode, useId } from 'react';

import './switch.css';

/** What a switch shows and does. */
export interface SwitchProps {
  /** What the switch turns on, such as «Mostrar las cajas»; also its accessible name. */
  readonly label: string;
  /** Whether the setting is on. */
  readonly checked: boolean;
  /** Called with the new state when the person toggles the switch. */
  readonly onCheckedChange: (checked: boolean) => void;
  /** Whether the switch takes no input. */
  readonly disabled?: boolean | undefined;
  /** The ID of a sentence that describes the switch, such as why it must stay on. */
  readonly describedBy?: string | undefined;
}

/**
 * Draws a switch with its label to the right; a click on the label toggles it too.
 *
 * The thumb moves to the right when the setting is on, and the track turns green. The Figma's
 * white thumb stands 1.5:1 from the grey track of the off state, under the 3:1 that WCAG 2.2
 * asks of the visual cue of a state, so the off thumb carries a ring (D-1106, D-1117).
 *
 * @param props - The label, the state, the change handler and the disabled flag.
 * @returns The switch and its label.
 */
export function Switch({
  label,
  checked,
  onCheckedChange,
  disabled = false,
  describedBy,
}: SwitchProps): ReactNode {
  const id = useId();
  return (
    <div className={`switch${disabled ? ' switch--disabled' : ''}`}>
      <RadixSwitch.Root
        id={id}
        className="switch__track"
        checked={checked}
        onCheckedChange={onCheckedChange}
        disabled={disabled}
        aria-describedby={describedBy}
      >
        <RadixSwitch.Thumb className="switch__thumb" />
      </RadixSwitch.Root>
      <label className="switch__label" htmlFor={id}>
        {label}
      </label>
    </div>
  );
}
