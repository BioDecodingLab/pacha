/**
 * The choice of a specialty among the classes, orders and families of the species list, which the
 * invitation and a person's page share (UC-36 Create, Update and V2). A specialty comes from the
 * list and is never typed, so that a search by specialty finds the person (D-768).
 */

import { type ReactNode, useRef } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ChoiceChips } from '../../components/ChoiceChips.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TEXTS } from './texts.ts';
import type { TaxonomicGroups } from './use-taxonomic-groups.ts';

const RANKS = ['class', 'order', 'family'] as const;

/** The groups to choose from, the chosen ones and what a choice does. */
export interface SpecialtyFieldProps {
  readonly list: TaxonomicGroups;
  /** The chosen groups by identifier, with any that the list does not name. */
  readonly value: readonly string[];
  readonly onValueChange: (value: readonly string[]) => void;
}

/**
 * Draws one row of chips per rank that has groups.
 *
 * A row replaces only its own rank's choices, so a group that the list does not name stays chosen.
 * Dropping it would erase it from her record without anyone seeing it.
 *
 * @param props - The groups, the chosen ones and the change handler.
 * @returns The rows, or the reason why there is nothing to choose.
 */
export function SpecialtyField({ list, value, onValueChange }: SpecialtyFieldProps): ReactNode {
  const field = useRef<HTMLDivElement>(null);
  const { groups, readAgain } = list;
  if (groups.kind === 'loading') {
    return (
      <p className="people__sub" role="status">
        {TEXTS.readingGroups}
      </p>
    );
  }
  // The failure and what a retry brings share this element, so the focus that the retry gives it
  // survives the answer.
  return (
    <div
      className="people__specialty"
      role="group"
      aria-label={TEXTS.specialty}
      ref={field}
      tabIndex={-1}
    >
      {groups.kind === 'failed' && (
        <>
          <p role="alert">{groups.message}</p>
          <Button
            variant={ButtonVariant.Secondary}
            icon={<Glyph name="arrows-clockwise" />}
            onClick={() => {
              // The button leaves with the failure, and the focus would fall to the page (D-1106).
              field.current?.focus();
              readAgain();
            }}
          >
            {TEXTS.retry}
          </Button>
        </>
      )}
      {groups.kind === 'ready' && groups.value.length === 0 && (
        <p className="people__sub">{TEXTS.noGroups}</p>
      )}
      {groups.kind === 'ready' &&
        RANKS.map((rank) => {
          const ofRank = groups.value.filter((one) => one.rank === rank);
          const listed = ofRank.map((one) => one.group);
          return ofRank.length === 0 ? null : (
            <div key={rank}>
              {/* The row of chips already carries the rank as its name, so a reader hears it once. */}
              <p className="people__sub" aria-hidden="true">
                {TEXTS.ranks[rank]}
              </p>
              <ChoiceChips
                label={TEXTS.ranks[rank]}
                options={ofRank.map((one) => ({ value: one.group, label: one.name }))}
                value={value.filter((one) => listed.includes(one))}
                onValueChange={(chosen) => {
                  onValueChange([...value.filter((one) => !listed.includes(one)), ...chosen]);
                }}
              />
            </div>
          );
        })}
    </div>
  );
}
