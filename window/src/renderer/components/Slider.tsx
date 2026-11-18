/**
 * The slider of the design system, the Figma's «Deslizador» [72:620]: a value between two
 * bounds, with its label and its value above the track (D-1117).
 *
 * The slider is a Radix Primitives slider, so the arrow keys move the value by one step, Page Up
 * and Page Down by ten, and Home and End to the bounds (D-1106).
 */

import { Slider as RadixSlider } from 'radix-ui';
import { type ReactNode, useId } from 'react';

import './slider.css';

/** What a slider shows and does. */
export interface SliderProps {
  /** What the value measures, such as «Confianza objetivo»; also the accessible name. */
  readonly label: string;
  /** The value. */
  readonly value: number;
  /** Called with the new value while the person moves the thumb. */
  readonly onValueChange: (value: number) => void;
  /** The lowest value. */
  readonly min: number;
  /** The highest value. */
  readonly max: number;
  /** The distance between two values that the slider can take. */
  readonly step: number;
  /** Writes a value as the screen shows it, such as «0,95» with a decimal comma. */
  readonly formatValue: (value: number) => string;
  /** Whether the slider takes no input. */
  readonly disabled?: boolean | undefined;
}

/**
 * Draws the slider with its label and value above the track.
 *
 * The thumb's centre stands on the value, as the Figma draws it at the end of the amber range.
 * Radix moves a thumb inwards by up to half its width to keep it inside the track, so the thumb
 * element has no size and its drawing is a circle centred on it (D-1117).
 *
 * @param props - The label, the value, the bounds, the step, the format and the handler.
 * @returns The slider's column.
 */
export function Slider({
  label,
  value,
  onValueChange,
  min,
  max,
  step,
  formatValue,
  disabled = false,
}: SliderProps): ReactNode {
  const labelId = useId();
  const shown = formatValue(value);
  // Radix reports a list of values, one per thumb, and this slider has one thumb.
  const handleChange = (values: number[]): void => {
    const [first] = values;
    if (first !== undefined) {
      onValueChange(first);
    }
  };
  return (
    <div className={`slider${disabled ? ' slider--disabled' : ''}`}>
      <div className="slider__head">
        <span className="slider__label" id={labelId}>
          {label}
        </span>
        <span className="slider__value" aria-hidden="true">
          {shown}
        </span>
      </div>
      <RadixSlider.Root
        className="slider__root"
        value={[value]}
        onValueChange={handleChange}
        min={min}
        max={max}
        step={step}
        disabled={disabled}
      >
        <RadixSlider.Track className="slider__track">
          <RadixSlider.Range className="slider__range" />
        </RadixSlider.Track>
        <RadixSlider.Thumb
          className="slider__thumb"
          aria-labelledby={labelId}
          aria-valuetext={shown}
        />
      </RadixSlider.Root>
    </div>
  );
}
