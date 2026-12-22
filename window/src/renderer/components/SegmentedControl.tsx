/**
 * The segmented control: a short row of options of which exactly one is chosen, as the Figma
 * component «Contenido/Segmentado» [395:700] draws it (D-1117).
 *
 * It is a radio group built on Radix Primitives, so the arrow keys move the choice, Tab enters
 * and leaves the group once, and a screen reader hears «1 of 3» (D-1106).
 */

import { RadioGroup } from 'radix-ui';
import type { ReactNode } from 'react';

import './segmented-control.css';

/** One option of a segmented control. */
export interface SegmentOption<Value extends string> {
  /** The value that the control reports when the person chooses this option. */
  readonly value: Value;
  /** The text of the option, which is also its accessible name. */
  readonly label: string;
  /**
   * Whether the option is out of reach for now: the Figma draws it at 40% opacity, the arrow keys
   * skip it, and a screen reader says it is unavailable.
   */
  readonly disabled?: boolean | undefined;
}

/** How the options share the track. */
export const SegmentLayout = {
  /** Each option is as wide as its label, and the track is as wide as its options. */
  Hug: 'hug',
  /**
   * The track takes the width that its container gives it, and each option keeps the width of
   * its label, packed at the start, as the Figma's «Panel de anotación», «Abiertas y resueltas»
   * and «Panel de anotación (compacto)» draw it. The annotation screen places the panel's set
   * this way in its column.
   */
  Fill: 'fill',
  /**
   * The options share the width of the track equally, so the track takes the width that its
   * container gives it, as the Figma's «Fuente (corta)», «Qué hay en la caja» and «Origen de la
   * tarjeta» draw it.
   */
  Equal: 'equal',
} as const;

/** One of the three layouts of the options. */
export type SegmentLayout = (typeof SegmentLayout)[keyof typeof SegmentLayout];

/** The two sizes of the control. */
export const SegmentSize = {
  /** Options 30 px high with 13 px text: the size of every set except the compact panel. */
  Regular: 'regular',
  /**
   * Options 28 px high with 8 px at the sides and 12 px text, for the compact annotation panel
   * [462:745] only; the regular annotation panel [368:43706] takes the regular size.
   */
  Compact: 'compact',
} as const;

/** One of the two sizes of the control. */
export type SegmentSize = (typeof SegmentSize)[keyof typeof SegmentSize];

/** What a segmented control shows and does. */
export interface SegmentedControlProps<Value extends string> {
  /** What the group chooses, such as «Vista»; a screen reader announces it with the group. */
  readonly label: string;
  /** The options, from two to five, in the order they are drawn. */
  readonly options: readonly SegmentOption<Value>[];
  /** The value of the chosen option. */
  readonly value: Value;
  /** Called with the value of the option that the person chooses. */
  readonly onValueChange: (value: Value) => void;
  /**
   * How the options share the track; the track hugs its options unless the screen's column
   * gives it a width: the fill layout keeps each option as wide as its label, and the equal
   * layout gives every option the same share. In the equal layout the container must be wide
   * enough for the longest label.
   */
  readonly layout?: SegmentLayout | undefined;
  /** The size of the control; regular unless the screen is the compact annotation panel. */
  readonly size?: SegmentSize | undefined;
}

/**
 * Draws the control with one option chosen.
 *
 * The chosen option stands out by its white fill and shadow, which the Figma draws, and by a
 * thin ring in «Neutros/tinta 2», which the Figma lacks. The fill stands 1.16:1 from the track,
 * under the 3:1 that WCAG 2.2 asks of the visual cue of a state, and the ring reaches 6:1
 * (D-1106, D-1117).
 *
 * @param props - The group's name, options, chosen value, change handler, layout and size.
 * @returns A radio group.
 */
export function SegmentedControl<Value extends string>({
  label,
  options,
  value,
  onValueChange,
  layout = SegmentLayout.Hug,
  size = SegmentSize.Regular,
}: SegmentedControlProps<Value>): ReactNode {
  // Radix reports every choice as a plain string, so the handler finds the option again and
  // hands the caller its own typed value.
  const handleChange = (chosen: string): void => {
    const option = options.find((candidate) => candidate.value === chosen);
    if (option !== undefined) {
      onValueChange(option.value);
    }
  };
  return (
    <RadioGroup.Root
      className={`segmented segmented--${layout} segmented--${size}`}
      aria-label={label}
      value={value}
      onValueChange={handleChange}
      orientation="horizontal"
    >
      {options.map((option) => (
        <RadioGroup.Item
          key={option.value}
          className="segmented__option"
          value={option.value}
          disabled={option.disabled}
        >
          {option.label}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  );
}
