/**
 * How the review screen asks for the doubtful field that she sees: the next one of her work, the
 * one before or after the field on screen, or a field that she answered, when she goes back to look
 * at her answers (UC-16 main.1, V5.2, V6.2 and V11.1).
 *
 * The screen shows one field at a time. A read keeps only the latest request, so a field that
 * arrives after she asked for another never replaces it. A field that she already answered
 * shows with her answer's reveal, since the core lists answered fields among the neighbours
 * (V11.1) and gives no answers of them until she has answered (D-735).
 *
 * The next read names the batch of the session, so that it gives the batch's next field and, at
 * its end, the question whether she ends it. A field that an expert escalated to her belongs to no
 * batch, so it gives the session none.
 */

import { useEffect, useEffectEvent, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { failure, readFailure } from './review-failure.ts';
import type { AnsweredFieldView, DoubtfulField, SequenceUnderReview } from './review-view.ts';

/** The doubtful field on screen, with her answer's reveal when she already answered it. */
export interface ShownField {
  /** The sequence with its media, place, tracks and place in the batch. */
  readonly under: SequenceUnderReview;
  /** The field that she answers. */
  readonly field: DoubtfulField;
  /** What the core shows of a field that she already answered, or undefined while she has not. */
  readonly answered: AnsweredFieldView | undefined;
}

/** What the screen shows of the read. */
export type ReviewStage =
  | { readonly kind: 'loading' }
  | { readonly kind: 'failed'; readonly message: string }
  | { readonly kind: 'nothing' }
  | { readonly kind: 'field'; readonly shown: ShownField };

/** The state of the reads and the ways to ask for another field. */
export interface ReviewFlow {
  /** What the screen shows now. */
  readonly stage: ReviewStage;
  /**
   * The assignment of the batch of the session: that of the last field of a batch she saw, or the
   * one the screen was given; none while she saw only escalated fields.
   */
  readonly assignment: string | undefined;
  /** Asks for the next doubtful field that she has not answered. */
  readonly next: () => void;
  /** Asks for the field before or after the one on screen. */
  readonly move: (direction: 'Previous' | 'Next') => void;
  /**
   * Shows a field that she answered once more, with the reveal that the core gives for it, so that
   * she goes back to look at her answers (UC-16 V6.2). A read that fails shows why, with a retry.
   */
  readonly look: (shown: ShownField) => void;
  /** Asks again for what the last request asked, after a failure. */
  readonly again: () => void;
}

type Direction = 'Previous' | 'Next';

// Each request holds everything that its read needs, so the read never depends on what the
// screen shows by the time the core answers.
type Request = { readonly id: number; readonly assignment: string | undefined } & (
  | { readonly kind: 'next' }
  | { readonly kind: 'move'; readonly direction: Direction; readonly from: string }
  | { readonly kind: 'look'; readonly shown: ShownField }
);

interface Read {
  readonly key: string;
  readonly stage: ReviewStage;
  readonly assignment: string | undefined;
}

const LOADING: ReviewStage = { kind: 'loading' };

// An escalated field's assignment is the escalation, which holds no batch: a read that named it
// would give only that escalation's fields, and ending it would fail because the core has no batch
// to summarise. She sees such a field only while the session has no batch, since escalated fields
// come first (UC-16 step 1) and a read that names a batch gives only that batch's fields.
function sessionOf(under: SequenceUnderReview): string | undefined {
  return under.batch === null ? undefined : under.assignment;
}

/**
 * Reads the doubtful fields of her review work, from the first one on.
 *
 * @param member - The person who reviews.
 * @param given - The assignment to review, or undefined to take her review work as a whole.
 * @returns The stage and the ways to move.
 */
export function useReviewFlow(member: string, given: string | undefined): ReviewFlow {
  const api = useLocalApi();
  const [request, setRequest] = useState<Request>({ id: 0, kind: 'next', assignment: given });
  const [read, setRead] = useState<Read | undefined>(undefined);
  const key = `${member}/${String(request.id)}`;
  const load = useEffectEvent(async (asked: Request): Promise<Omit<Read, 'key'>> => {
    if (asked.kind === 'look') {
      const { shown } = asked;
      const reveal = await api.call('/annotation/get_answered_field', {
        member,
        field_of_a_sequence: shown.field.field,
      });
      if (reveal.outcome !== CallOutcome.Done) {
        return {
          stage: { kind: 'failed', message: failure(reveal) },
          assignment: asked.assignment,
        };
      }
      return {
        stage: { kind: 'field', shown: { ...shown, answered: reveal.answer } },
        assignment: asked.assignment,
      };
    }
    const result =
      asked.kind === 'next'
        ? await api.call('/annotation/get_next_doubtful_field', {
            member,
            assignment: asked.assignment ?? null,
            local_media_only: false,
          })
        : await api.call('/annotation/get_adjacent_doubtful_field', {
            member,
            field_of_a_sequence: asked.from,
            direction: asked.direction,
          });
    if (result.outcome !== CallOutcome.Done) {
      return {
        stage: { kind: 'failed', message: readFailure(result) },
        assignment: asked.assignment,
      };
    }
    const under = result.answer;
    const [field] = under?.fields ?? [];
    if (under === null || field === undefined) {
      return { stage: { kind: 'nothing' }, assignment: asked.assignment };
    }
    // The core lists answered fields among the neighbours, so a moved-to field is asked for its
    // reveal: it answers only when she saved her own answer on it (D-735, UC-16 V11).
    let answered: AnsweredFieldView | undefined;
    if (asked.kind === 'move') {
      const reveal = await api.call('/annotation/get_answered_field', {
        member,
        field_of_a_sequence: field.field,
      });
      answered = reveal.outcome === CallOutcome.Done ? reveal.answer : undefined;
    }
    return {
      stage: { kind: 'field', shown: { under, field, answered } },
      assignment: sessionOf(under),
    };
  });
  useEffect(() => {
    let current = true;
    void load(request).then((done) => {
      if (current) {
        setRead({ key, ...done });
      }
    });
    return () => {
      current = false;
    };
  }, [key, request]);
  const stage = read?.key === key ? read.stage : LOADING;
  const assignment = read?.assignment ?? given;
  const fieldOnScreen = stage.kind === 'field' ? stage.shown.field.field : undefined;
  return {
    stage,
    assignment,
    next: () => {
      setRequest((before) => ({ id: before.id + 1, kind: 'next', assignment }));
    },
    move: (direction) => {
      if (fieldOnScreen !== undefined) {
        setRequest((before) => ({
          id: before.id + 1,
          kind: 'move',
          direction,
          from: fieldOnScreen,
          assignment,
        }));
      }
    },
    look: (shown) => {
      setRequest((before) => ({
        id: before.id + 1,
        kind: 'look',
        shown,
        assignment,
      }));
    },
    again: () => {
      setRequest((before) => ({ ...before, id: before.id + 1 }));
    },
  };
}
