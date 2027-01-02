/**
 * The question that the page of a waiting sign-up asks on a network drive: which of the people
 * whom a coordinator recorded she is, if any (UC-44 E2 and E3, UC-36 V7 and V11).
 *
 * No frame of the Figma draws this question. The card takes its parts from frame 53:3183, and
 * `docs/screens/people.md` records the refinement with its reason (D-1117).
 */

import { type ReactNode, type RefObject, useEffect, useId, useRef } from 'react';

import type { Loaded } from '../../api/loaded.ts';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { Glyph } from '../../components/icons.tsx';
import {
  hasSameName,
  type PersonDetail,
  rolesStatusAndContact,
  sameNameFirst,
  shownName,
} from './people-view.ts';
import { TEXTS } from './texts.ts';

/** The answer that the sign-up is none of the people whom a coordinator recorded. */
export const ANOTHER_PERSON = 'another person';

/** What the card asks, and what it does with the answer. */
export interface EntryQuestionProps {
  /** The sign-up's name, as the page shows it. */
  readonly name: string;
  /** The full name that she wrote, which may be empty until an exchange reads her file. */
  readonly fullName: string;
  readonly entries: Loaded<readonly PersonDetail[]>;
  /** The chosen entry's identifier, `ANOTHER_PERSON`, or null while nobody has answered. */
  readonly answer: string | null;
  readonly onAnswer: (answer: string) => void;
  readonly onReadAgain: () => void;
  /** The card under the question, which takes the keyboard focus when the question leaves. */
  readonly below: RefObject<HTMLElement | null>;
}

/**
 * Draws the question, or nothing where there is no entry to ask about.
 *
 * @param props - The sign-up, the entries, the answer so far and what a new answer does.
 * @returns The card, or null.
 */
export function EntryQuestion({
  name,
  fullName,
  entries,
  answer,
  onAnswer,
  onReadAgain,
  below,
}: EntryQuestionProps): ReactNode {
  const group = useId();
  const card = useRef<HTMLElement>(null);
  const asks = entries.kind === 'failed' || (entries.kind === 'ready' && entries.value.length > 0);
  useEffect(() => {
    if (!asks) {
      return undefined;
    }
    const next = below.current;
    return () => {
      // A retry may find nothing to ask. The card then leaves with the focus, which would fall to
      // the page (D-1106).
      if (document.activeElement === document.body) {
        next?.focus();
      }
    };
  }, [asks, below]);
  if (!asks) {
    return null;
  }
  const option = (value: string, label: string, facts: string): ReactNode => (
    <label key={value} className="people__entry">
      <input
        type="radio"
        name={group}
        // No option starts chosen, because an equal name proves nothing (UC-44 E3).
        checked={answer === value}
        onChange={() => {
          onAnswer(value);
        }}
      />
      <span className="people__role-name">{label}</span>
      <span className="people__sub">{facts}</span>
    </label>
  );
  // The failure and the entries that a retry brings share this card, so the focus that the retry
  // gives it survives the answer.
  return (
    <section className="people__card" aria-label={TEXTS.entryTitle} ref={card} tabIndex={-1}>
      <CardHeader
        title={TEXTS.entryTitle}
        subtitle={TEXTS.entrySubtitle}
        icon={<Glyph name="user" />}
        iconTone={TileTone.Warning}
      />
      {entries.kind === 'failed' ? (
        <>
          <p role="alert">{entries.message}</p>
          <div>
            <Button
              variant={ButtonVariant.Secondary}
              onClick={() => {
                // The button leaves with the failure, and the focus would fall to the page (D-1106).
                card.current?.focus();
                onReadAgain();
              }}
            >
              {TEXTS.retry}
            </Button>
          </div>
        </>
      ) : (
        <>
          <p>{TEXTS.entryAsk(name)}</p>
          <fieldset className="people__entries">
            <legend className="people__role-name">{TEXTS.entryLegend}</legend>
            {sameNameFirst(entries.value, fullName).map((entry) =>
              option(entry.person, shownName(entry), factsOf(entry, fullName)),
            )}
            {option(ANOTHER_PERSON, TEXTS.otherPerson, TEXTS.entryOtherHint)}
          </fieldset>
          {answer !== null && answer !== ANOTHER_PERSON && (
            <p className="people__sub" role="status">
              {TEXTS.entryEffect}
            </p>
          )}
        </>
      )}
    </section>
  );
}

// Her roles, status and contact tell two entries apart (UC-36 V7), and the equal name marks the
// one that PACHA proposes.
function factsOf(entry: PersonDetail, fullName: string): string {
  const facts = rolesStatusAndContact(entry);
  return hasSameName(entry, fullName) ? `${TEXTS.entrySameName} · ${facts}` : facts;
}
