/**
 * The acts of the proposals card and of «Luego»: an acceptance, the removal of an animal and
 * setting the sequence aside (UC-02 V5 and E7). They are kept apart from the drawing of the answer
 * area, since a removal and «Luego» hold the panel until the core answers, and each press of the
 * card takes its button away with the focus.
 */

import { type RefObject, useEffect, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { FieldToAnswer } from './answer-draft.ts';
import { failure } from './failure.ts';
import { PREPARING_TEXTS } from './proposal-texts.ts';
import {
  type AcceptedDraft,
  acceptedBy,
  type ProposalAcceptance,
  proposalCells,
} from './proposals.ts';
import type { SequenceAnswer } from './save-answer.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import type { WorkKeeping } from './use-keep-work.ts';

/** What the acts need of the answer area. */
export interface CardActsContext {
  /** The person who annotates. */
  readonly annotator: string;
  /** Her assignment on the batch. */
  readonly assignment: string;
  /** The sequence on the canvas. */
  readonly sequence: SequenceToAnswer;
  /** The fields that she answers, once they are read. */
  readonly fields: readonly FieldToAnswer[] | undefined;
  /** Her marks of this moment, on which an acceptance writes. */
  readonly latest: RefObject<AcceptedDraft>;
  /** Writes her marks as one act that undo reverses. */
  readonly write: (marks: AcceptedDraft) => void;
  /** The panel, which takes the focus once a pressed button goes. */
  readonly panel: RefObject<HTMLElement | null>;
  /** Removes an animal with its track; gives why the core refused. */
  readonly onRemoveAnimal: ((track: string) => Promise<string | undefined>) | undefined;
  /** Shows the next sequence. */
  readonly onNext: () => void;
  /** The keeping of her work, which stops before «Luego» ends it (UC-02 E2). */
  readonly keeping: Pick<WorkKeeping, 'settle' | 'resume'>;
}

/** What the hook gives. */
export interface CardActs {
  /** Whether an act is waiting for the core. */
  readonly waiting: boolean;
  /** Why the last act failed; none while none has failed. */
  readonly problem: string | undefined;
  /** Writes what the press accepts into her draft, as one act (UC-02 V5.3). */
  readonly accept: (acceptances: readonly ProposalAcceptance[]) => void;
  /** Removes an animal with its track (UC-02 V5). */
  readonly remove: (track: string) => Promise<void>;
  /** Sets the sequence aside with what she marked and shows the next one (UC-02 V11, E7.2). */
  readonly setAside: (partialAnswer: SequenceAnswer) => Promise<void>;
}

/**
 * Gives the acts, one at a time: while one waits for the core, the others do nothing.
 *
 * @param context - The sequence, her marks and the acts of the screen.
 * @returns The acts, with whether one is waiting and why the last one failed.
 */
export function useCardActs({
  annotator,
  assignment,
  sequence,
  fields,
  latest,
  write,
  panel,
  onRemoveAnimal,
  onNext,
  keeping,
}: CardActsContext): CardActs {
  const api = useLocalApi();
  const [waiting, setWaiting] = useState(false);
  const [problem, setProblem] = useState<string | undefined>(undefined);
  // The button that she pressed in the card goes once the core answers, so the browser drops the
  // focus to the page, where no key of the screen works. The focus then returns to the panel
  // (WCAG 2.2, 2.4.3; D-1106).
  const fromPanel = useRef(false);
  // An acceptance waits for nothing, so this count tells the effect below that she pressed.
  const [presses, setPresses] = useState(0);
  const rememberFocus = (): void => {
    fromPanel.current = panel.current?.contains(document.activeElement) === true;
  };
  useEffect(() => {
    if (!waiting && fromPanel.current) {
      fromPanel.current = false;
      if (document.activeElement === document.body) {
        panel.current?.focus();
      }
    }
  }, [waiting, presses, panel]);

  const accept = (acceptances: readonly ProposalAcceptance[]): void => {
    if (fields === undefined || waiting) {
      return;
    }
    rememberFocus();
    setPresses((earlier) => earlier + 1);
    setProblem(undefined);
    const marks = latest.current;
    const cells = proposalCells(sequence.proposals);
    const accepted = acceptedBy(marks, acceptances, cells, fields, sequence.fields);
    // A press that only meets her own answers changes nothing (UC-02 V5.4).
    if (accepted !== marks) {
      write(accepted);
    }
  };

  // The card's bin is disabled while an act waits, so a removal needs no check of its own.
  const remove = async (track: string): Promise<void> => {
    rememberFocus();
    // The panel takes the focus before the card goes, or the canvas would take it for the band
    // of the removal (WCAG 2.2, 2.4.3; D-1106).
    if (fromPanel.current) {
      panel.current?.focus();
    }
    setWaiting(true);
    setProblem(await onRemoveAnimal?.(track));
    setWaiting(false);
  };

  // «Luego» is disabled while an act waits, so it too needs no check of its own.
  const setAside = async (partialAnswer: SequenceAnswer): Promise<void> => {
    setWaiting(true);
    // A keep that arrived after this command would mark the sequence as left open, and it would
    // then come first instead of at the end of the batch (UC-02 V11.2).
    await keeping.settle();
    const result = await api.call('/annotation/set_aside_sequence', {
      annotator,
      assignment,
      sequence: sequence.sequence,
      partial_answer: partialAnswer,
    });
    if (result.outcome === CallOutcome.Done) {
      onNext();
    } else {
      keeping.resume();
      setProblem(`${PREPARING_TEXTS.laterFailed} ${failure(result)}`);
    }
    setWaiting(false);
  };

  return { waiting, problem, accept, remove, setAside };
}
