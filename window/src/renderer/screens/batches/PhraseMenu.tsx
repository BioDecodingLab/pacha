/** One choice inside the sentence: a button that shows the answer and opens its options. */

import { Popover } from 'radix-ui';
import type { ReactNode } from 'react';

import { Glyph } from '../../components/icons.tsx';

/** What the choice shows and holds. */
export interface PhraseMenuProps {
  /** The name of the choice, which assistive tools read before the answer. */
  readonly label: string;
  /** The answer that the sentence shows. */
  readonly answer: string;
  /** The look: a word of the sentence, or a filter chip that may be added. */
  readonly variant?: 'word' | 'chip' | undefined;
  /** Whether the answer is wrong, such as a size that does not fit, which a word of red shows. */
  readonly invalid?: boolean | undefined;
  /** Whether the options show, when another control may ask for them; else the word decides. */
  readonly open?: boolean | undefined;
  readonly onOpenChange?: ((open: boolean) => void) | undefined;
  readonly children: ReactNode;
}

/**
 * Draws a choice of the sentence and its options.
 *
 * @param props - The name, the answer, the look and the options.
 * @returns The button, with the options in a popover that holds the focus.
 */
export function PhraseMenu({
  label,
  answer,
  variant = 'word',
  invalid = false,
  open,
  onOpenChange,
  children,
}: PhraseMenuProps): ReactNode {
  return (
    <Popover.Root
      {...(open === undefined ? {} : { open })}
      {...(onOpenChange === undefined ? {} : { onOpenChange })}
    >
      <Popover.Trigger
        className={
          variant === 'chip'
            ? 'phrase-chip'
            : invalid
              ? 'phrase-word phrase-word--error'
              : 'phrase-word'
        }
        aria-label={`${label}: ${answer}`}
      >
        {answer}
        {variant === 'word' ? <Glyph name="caret-down" /> : null}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className="phrase-popover" align="start" sideOffset={4} aria-label={label}>
          {children}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/** One option of a list. */
export interface PhraseOption {
  readonly value: string;
  readonly label: string;
  /** Such as who reserved the level, after the name. */
  readonly note?: string | undefined;
}

/** The options of a choice with one answer, or several. */
export interface PhraseOptionsProps {
  readonly legend: string;
  readonly options: readonly PhraseOption[];
  readonly chosen: readonly string[];
  readonly several?: boolean | undefined;
  readonly onChoose: (chosen: readonly string[]) => void;
}

/**
 * Draws the options as native radio buttons or check boxes, which every assistive tool knows.
 *
 * @param props - The legend, the options, the chosen ones, and the callback.
 * @returns The group.
 */
export function PhraseOptions({
  legend,
  options,
  chosen,
  several = false,
  onChoose,
}: PhraseOptionsProps): ReactNode {
  return (
    <fieldset className="phrase-options">
      <legend>{legend}</legend>
      {options.map((option) => (
        <label key={option.value} className="phrase-option">
          <input
            type={several ? 'checkbox' : 'radio'}
            name={legend}
            checked={chosen.includes(option.value)}
            onChange={() => {
              if (!several) {
                onChoose([option.value]);
              } else if (chosen.includes(option.value)) {
                onChoose(chosen.filter((value) => value !== option.value));
              } else {
                onChoose([...chosen, option.value]);
              }
            }}
          />
          <span>{option.label}</span>
          {option.note === undefined ? null : (
            <span className="phrase-option__note">{option.note}</span>
          )}
        </label>
      ))}
    </fieldset>
  );
}
