/**
 * The three views of the list as the frame draws them: pills, of which exactly one is chosen
 * (frame 975:186454). Radix's radio group gives them the keyboard and screen-reader behaviour of
 * radio buttons, and the chips of the design system give them their look (D-1106, D-1117).
 */

import { RadioGroup } from 'radix-ui';
import type { ReactNode } from 'react';

import '../../components/choice-chips.css';
import { LIST } from './texts.ts';

/** The three views of the list. */
export type Tab = 'all' | 'queue' | 'imports';

const VIEWS: readonly (readonly [Tab, string])[] = [
  ['all', LIST.all],
  ['queue', LIST.queue],
  ['imports', LIST.imports],
];

/**
 * Draws the pills.
 *
 * @param props - The chosen view and what to do when she chooses another.
 * @returns A radio group whose items look like chips.
 */
export function ViewTabs({
  value,
  onValueChange,
}: {
  readonly value: Tab;
  readonly onValueChange: (value: Tab) => void;
}): ReactNode {
  return (
    <RadioGroup.Root
      className="choice-chips"
      aria-label={LIST.tabs}
      orientation="horizontal"
      value={value}
      onValueChange={(chosen) => {
        // Radix reports the value as a plain string, which is one of the three it was given.
        onValueChange(chosen as Tab);
      }}
    >
      {VIEWS.map(([view, label]) => (
        <RadioGroup.Item key={view} value={view} className="choice-chip">
          {label}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  );
}
