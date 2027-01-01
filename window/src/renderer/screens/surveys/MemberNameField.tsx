/**
 * The field «Persona o institución» of a survey's contributors: a text field that offers the
 * members of the organisation while she types (UC-35 main-create and main-update, step 1).
 *
 * The field follows the combobox pattern of WAI-ARIA: the focus stays in the text, and the arrow
 * keys move over the suggestions (D-1106). Radix Popover holds the list: Escape closes the list
 * alone and leaves the dialog around it open, and so does a focus that leaves for another
 * control. No suggestion starts highlighted, so a name that she types without picking one stays
 * a typed name (I-83).
 */

import { Popover } from 'radix-ui';
import { type KeyboardEvent, type ReactNode, type Ref, useEffect, useId, useState } from 'react';

import { TextField } from '../../components/TextField.tsx';
import '../../components/menu.css';
import { TEXTS } from './texts.ts';
import type { PersonListItem } from './use-members.ts';

/** What the field shows. */
export interface MemberNameFieldProps {
  /** What the field holds. */
  readonly value: string;
  /** The members that match what the field holds. */
  readonly suggestions: readonly PersonListItem[];
  /** Whether the field holds the full name of a member that she picked. */
  readonly picked: boolean;
  /** Whether the field takes no typing, while the survey's page saves a change. */
  readonly readOnly?: boolean;
  /** Whether the label reads «opcional». */
  readonly optional?: boolean;
  /** Receives what she types, which drops any pick. */
  readonly onType: (text: string) => void;
  /** Receives the member that she picks. */
  readonly onPick: (member: PersonListItem) => void;
  /** The box around the field, so the form can give the text the focus again. */
  readonly ref?: Ref<HTMLDivElement> | undefined;
}

// The place that an arrow key reaches among `count` suggestions; past one end comes the other.
function stepped(active: number | undefined, step: 1 | -1, count: number): number {
  if (active === undefined) {
    return step === 1 ? 0 : count - 1;
  }
  return (active + step + count) % count;
}

/**
 * Draws the text field with its list of suggestions.
 *
 * Enter never sends a form from this field: a survey saved at that moment would leave out the
 * contributor that the field still holds.
 *
 * @param props - The value, the suggestions, the mark of a pick and the two handlers.
 * @returns The field, its list and the line that a screen reader hears.
 */
export function MemberNameField({
  value,
  suggestions,
  picked,
  readOnly = false,
  optional = false,
  onType,
  onPick,
  ref,
}: MemberNameFieldProps): ReactNode {
  const listId = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState<number | undefined>(undefined);
  const expanded = open && suggestions.length > 0;
  const highlighted = expanded && active !== undefined ? suggestions[active] : undefined;
  const optionId = (member: PersonListItem): string => `${listId}-${member.person}`;
  const highlightedId = highlighted === undefined ? undefined : optionId(highlighted);
  useEffect(() => {
    // A long list scrolls, so the suggestion that the arrows reach comes into view.
    if (highlightedId !== undefined) {
      document.getElementById(highlightedId)?.scrollIntoView({ block: 'nearest' });
    }
  }, [highlightedId]);

  const pick = (member: PersonListItem): void => {
    setOpen(false);
    onPick(member);
  };
  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      setActive(stepped(expanded ? active : undefined, step, suggestions.length));
      setOpen(true);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      if (highlighted === undefined) {
        setOpen(false);
      } else {
        pick(highlighted);
      }
    }
  };
  let heard = '';
  if (picked) {
    heard = TEXTS.memberPicked(value);
  } else if (expanded) {
    heard = TEXTS.membersFound(suggestions.length);
  }
  return (
    <Popover.Root open={expanded} onOpenChange={setOpen}>
      <Popover.Anchor asChild>
        <div ref={ref}>
          <TextField
            label={TEXTS.contributorName}
            value={value}
            optional={optional}
            // The browser must not require a name, because a survey may credit nobody and the
            // card's field stays empty after each act.
            required={false}
            readOnly={readOnly}
            role="combobox"
            autoComplete="off"
            aria-autocomplete="list"
            aria-expanded={expanded}
            aria-controls={expanded ? listId : undefined}
            aria-activedescendant={highlightedId}
            onChange={(event) => {
              setOpen(true);
              setActive(undefined);
              onType(event.target.value);
            }}
            onKeyDown={handleKeyDown}
          />
        </div>
      </Popover.Anchor>
      <p className="visually-hidden" role="status">
        {heard}
      </p>
      <Popover.Content
        className="menu survey-members"
        role="presentation"
        align="start"
        sideOffset={4}
        onOpenAutoFocus={(event) => {
          event.preventDefault();
        }}
      >
        <div
          id={listId}
          role="listbox"
          tabIndex={-1}
          aria-label={TEXTS.membersListLabel}
          // A press on the list would take the focus from the text, where she goes on writing.
          onMouseDown={(event) => {
            event.preventDefault();
          }}
        >
          {suggestions.map((member) => (
            // The Tab key skips the rows, and the arrows move over them from the text.
            <button
              key={member.person}
              type="button"
              id={optionId(member)}
              role="option"
              tabIndex={-1}
              className="menu__item survey-members__option"
              aria-selected={member === highlighted}
              data-highlighted={member === highlighted ? '' : undefined}
              onClick={() => {
                pick(member);
              }}
            >
              {member.full_name}
            </button>
          ))}
        </div>
      </Popover.Content>
    </Popover.Root>
  );
}
