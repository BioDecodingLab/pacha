/**
 * The last card of the founding with the confidentiality commitment's dialog: the first step of
 * the checklist opens it, and saving marks the step (UC-46 main.4, D-813, D-992).
 *
 * The card only draws, and the dialog only writes the text, so this component joins them. It
 * marks the step from the core's answer to the command, and never from a second read of
 * `get_founding_summary`, because the core shows the recovery code once and a second read would
 * hide it (D-1004).
 */

import { type ReactNode, useState } from 'react';

import { useCurrentPerson } from '../../api/current-person.tsx';
import { COMMITMENT_STEP } from './commitment.ts';
import { CommitmentDialog } from './CommitmentDialog.tsx';
import { ReadyCard, type ReadyCardProps } from './FoundingCards.tsx';

/**
 * Draws «Tu organización está lista» with its checklist's first step at work.
 *
 * @param props - What the card shows and reports; the step's act is this component's own.
 * @returns The card, and the dialog while the founder writes the commitment.
 */
export function ReadyStep({ summary, ...card }: Omit<ReadyCardProps, 'stepActions'>): ReactNode {
  const person = useCurrentPerson();
  const [writing, setWriting] = useState(false);
  const [saved, setSaved] = useState(false);
  // A text saved here marks the step beside the marks that the summary already carries.
  const checklist = summary.checklist.map((item) =>
    item.step === COMMITMENT_STEP && saved ? { ...item, marked: true } : item,
  );
  const committed = checklist.some((item) => item.step === COMMITMENT_STEP && item.marked);
  return (
    <>
      <ReadyCard
        {...card}
        summary={{ ...summary, checklist }}
        stepActions={{
          [COMMITMENT_STEP]: () => {
            setWriting(true);
          },
        }}
      />
      {writing ? (
        <CommitmentDialog
          person={person}
          saved={committed}
          onSaved={() => {
            setSaved(true);
            setWriting(false);
          }}
          onClose={() => {
            setWriting(false);
          }}
        />
      ) : null}
    </>
  );
}
