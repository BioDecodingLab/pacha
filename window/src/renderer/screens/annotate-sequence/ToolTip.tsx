/**
 * The tooltip that says what a tool of the annotation screen does, on hover and on keyboard focus
 * alike, since a title attribute never shows to a person who moves with the keyboard (UC-02
 * step 2, D-435). It needs a Radix Primitives tooltip provider around it (D-1106).
 */

import { Tooltip } from 'radix-ui';
import type { ReactNode } from 'react';

/**
 * Wraps one button with the sentence about it.
 *
 * @returns The button, with its tooltip.
 */
export function ToolTip({
  text,
  side,
  children,
}: {
  readonly text: string;
  readonly side: 'top' | 'right';
  readonly children: ReactNode;
}): ReactNode {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content className="tooltip annotate-tools__tip" side={side} sideOffset={8}>
          {text}
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}
