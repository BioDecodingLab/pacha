/**
 * A filter of the table that keeps one value and names it on its button once chosen, as the
 * frame 934:152601 draws the person, the state and the month (UC-42 E1).
 */

import { DropdownMenu } from 'radix-ui';
import type { ReactNode } from 'react';

import { FilterFace, type FilterOption } from '../../components/FilterMenu.tsx';
import { Glyph } from '../../components/icons.tsx';

/** What the filter takes. */
export interface ChoiceFilterProps {
  /** What it chooses by, such as «Estado». */
  readonly label: string;
  /** The words of the choice that keeps everything. */
  readonly anyLabel: string;
  readonly options: readonly FilterOption<string>[];
  /** The chosen value, or null for everything. */
  readonly value: string | null;
  readonly onValueChange: (value: string | null) => void;
}

/**
 * Draws the button and its menu of one choice.
 *
 * @param props - The words, the options, the choice and its change.
 * @returns The filter.
 */
export function ChoiceFilter({
  label,
  anyLabel,
  options,
  value,
  onValueChange,
}: ChoiceFilterProps): ReactNode {
  const chosen = options.find((option) => option.value === value);
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger className="filter-button" data-set={value === null ? undefined : true}>
        <FilterFace>
          {chosen === undefined ? label : <span className="visually-hidden">{`${label}: `}</span>}
          {chosen?.label}
        </FilterFace>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="menu report-menu" align="end" sideOffset={6}>
          <DropdownMenu.RadioGroup
            value={value ?? ''}
            onValueChange={(picked) => {
              onValueChange(picked === '' ? null : picked);
            }}
          >
            {[{ value: '', label: anyLabel }, ...options].map((option) => (
              <DropdownMenu.RadioItem
                key={option.value}
                value={option.value}
                className="menu__item"
              >
                <span className="menu__box" aria-hidden="true">
                  <DropdownMenu.ItemIndicator>
                    <Glyph name="check" />
                  </DropdownMenu.ItemIndicator>
                </span>
                {option.label}
              </DropdownMenu.RadioItem>
            ))}
          </DropdownMenu.RadioGroup>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
