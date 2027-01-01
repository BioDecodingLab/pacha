/**
 * How the review screen saves her answer on a doubtful field and shows what follows (UC-16 steps
 * 3 and 4, V5 and E5).
 *
 * The save runs in the order of the contract: the check of the consistency rules first, since
 * record_answer checks none (P5 of the contract), then record_answer, then the read that reveals
 * the earlier answers. An error-level rule blocks the save, and a warning asks for a second look.
 * Her answer on the field is locked once she has seen the earlier answers (D-737). The hook only
 * refuses a call while another one runs: the panel keeps the lock, since it offers the move to the
 * next field in place of the save once the reveal shows, and a save after a finished one would
 * call record_answer again and meet the core's refusal.
 */

import { useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { SecondLookTexts } from '../annotate-sequence/answer-checks.ts';
import { answerFailure, asideFailure, checkFailure } from './review-failure.ts';
import { ANSWER_FAILURE_TEXTS } from './review-texts.ts';
import {
  type Answer,
  type AnsweredFieldView,
  answerOf,
  blockedText,
  checkOf,
  type Choice,
  type FieldOutcome,
  secondLookOf,
} from './review-view.ts';
import type { TrackEdit } from './use-review-boxes.ts';

/** What the screen knows after her answer saved. */
export type Reveal =
  /** The earlier answers, the proposals and the conversation, with the outcome. */
  | { readonly kind: 'full'; readonly view: AnsweredFieldView }
  /** The outcome alone, because the read of the earlier answers failed. */
  | { readonly kind: 'outcome'; readonly outcome: FieldOutcome }
  /** Neither read answered: only the save is known. */
  | { readonly kind: 'saved' };

/** What the save shows now. */
export type SaveState =
  | { readonly kind: 'idle' }
  | { readonly kind: 'saving' }
  /** A call failed or the core refused, and nothing saved. */
  | { readonly kind: 'failed'; readonly message: string }
  /** The answer breaks a rule at the level Error, or no value is chosen: nothing saved. */
  | { readonly kind: 'blocked'; readonly message: string }
  /** A warning asks for a second look before the answer saves. */
  | { readonly kind: 'second-look'; readonly texts: SecondLookTexts; readonly answer: Answer };

/** What the hook needs. */
export interface ReviewAnswerArgs {
  /** The person who reviews. */
  readonly member: string;
  /** The field of the sequence that she answers. */
  readonly field: string;
  /** The observation field behind it, which a broken rule names as its part (UC-16 E5.1). */
  readonly observationField: string;
  /** The field's name, for the sentence that says what is missing. */
  readonly fieldName: string | undefined;
  /** How many tracks the sequence holds, for the second look of a count. */
  readonly trackCount: number;
  /** The reveal of a field that she already answered, or undefined while she has not. */
  readonly initial: AnsweredFieldView | undefined;
  /**
   * What she chose and what the core showed on this field before she looked at another doubt of
   * the sequence (UC-16 V4).
   */
  readonly remembered: Remembered | undefined;
  /** Her boxes, which travel with her answer and with her set-aside work (UC-16 V1). */
  readonly tracks: TrackEdit[];
}

/** What the screen keeps of a field while she answers another field of the same sequence. */
export interface Remembered {
  readonly choice: Choice | null;
  /** The comment that she wrote and has not saved, or null while she opened none. */
  readonly comment: string | null;
  readonly reveal: Reveal | undefined;
  /** Set while a save runs, when a new box would not travel with the answer. */
  readonly saving: boolean;
}

/** The state of her answer and the acts on it. */
export interface ReviewAnswer {
  /** What she chose and has not saved, or null. */
  readonly choice: Choice | null;
  /** Changes what she chose and clears a message about the last save. */
  readonly choose: (choice: Choice | null) => void;
  /** The comment that travels with her answer, or null while she opened none (D-280). */
  readonly comment: string | null;
  readonly write: (comment: string) => void;
  /** What the save shows. */
  readonly save: SaveState;
  /** What the core showed after the save, or undefined while the field is blind. */
  readonly reveal: Reveal | undefined;
  /** Checks and saves her answer. */
  readonly submit: () => void;
  /** Saves the answer after the second look. */
  readonly keep: () => void;
  /** Closes the second look and leaves the answer to change. */
  readonly review: () => void;
  /**
   * Sets the field aside with her unsaved choice and tells whether the core kept it; on a refusal
   * the save state holds why.
   */
  readonly setAside: () => Promise<boolean>;
}

/**
 * Keeps her choice, saves it and reads what her answer did.
 *
 * @param args - The person, the field and what the screen already knows.
 * @returns The state and the acts.
 */
export function useReviewAnswer(args: ReviewAnswerArgs): ReviewAnswer {
  const { member, field, observationField, fieldName, initial, remembered } = args;
  const { trackCount, tracks } = args;
  const api = useLocalApi();
  const [choice, setChoice] = useState<Choice | null>(remembered?.choice ?? null);
  const [comment, setComment] = useState<string | null>(remembered?.comment ?? null);
  const [save, setSave] = useState<SaveState>({ kind: 'idle' });
  const [reveal, setReveal] = useState<Reveal | undefined>(
    initial === undefined ? remembered?.reveal : { kind: 'full', view: initial },
  );
  const busy = useRef(false);
  const identity = { member, field_of_a_sequence: field };

  const record = async (answer: Answer): Promise<void> => {
    const saved = await api.call('/annotation/record_answer', { ...identity, answer });
    if (saved.outcome !== CallOutcome.Done) {
      setSave({ kind: 'failed', message: answerFailure(saved) });
      return;
    }
    // Her answer is saved, so what follows only shows. The read of the earlier answers may fail,
    // and then the outcome alone says what her answer did.
    const view = await api.call('/annotation/get_answered_field', identity);
    if (view.outcome === CallOutcome.Done) {
      setReveal({ kind: 'full', view: view.answer });
    } else {
      const outcome = await api.call('/annotation/get_field_outcome', identity);
      setReveal(
        outcome.outcome === CallOutcome.Done
          ? { kind: 'outcome', outcome: outcome.answer }
          : { kind: 'saved' },
      );
    }
    setSave({ kind: 'idle' });
  };

  const run = (work: () => Promise<void>): void => {
    if (busy.current) {
      return;
    }
    busy.current = true;
    setSave({ kind: 'saving' });
    void work().finally(() => {
      busy.current = false;
    });
  };

  return {
    choice,
    choose: (next) => {
      setChoice(next);
      setSave({ kind: 'idle' });
    },
    comment,
    write: setComment,
    save,
    reveal,
    submit: () => {
      if (choice === null) {
        setSave({
          kind: 'blocked',
          message: ANSWER_FAILURE_TEXTS.missing(fieldName ?? ''),
        });
        return;
      }
      run(async () => {
        const words = comment?.trim() ?? '';
        const answer = { ...answerOf(choice), comment: words === '' ? null : words, tracks };
        const rules = await api.call('/annotation/list_broken_consistency_rules', {
          ...identity,
          answer,
        });
        if (rules.outcome !== CallOutcome.Done) {
          setSave({ kind: 'failed', message: checkFailure(rules) });
          return;
        }
        const { errors, warnings } = checkOf(rules.answer);
        if (errors.length > 0) {
          setSave({ kind: 'blocked', message: blockedText(errors, observationField, fieldName) });
          return;
        }
        if (warnings.length > 0) {
          setSave({
            kind: 'second-look',
            texts: secondLookOf(warnings, answer, trackCount),
            answer,
          });
          return;
        }
        await record(answer);
      });
    },
    keep: () => {
      if (save.kind === 'second-look') {
        const { answer } = save;
        run(() => record(answer));
      }
    },
    review: () => {
      setSave({ kind: 'idle' });
    },
    setAside: async () => {
      const result = await api.call('/annotation/set_aside_field', {
        ...identity,
        work: {
          chosen_value: choice?.kind === 'value' ? choice.value : null,
          track_answers: [],
          tracks,
        },
      });
      if (result.outcome === CallOutcome.Done) {
        return true;
      }
      setSave({ kind: 'failed', message: asideFailure(result) });
      return false;
    },
  };
}
