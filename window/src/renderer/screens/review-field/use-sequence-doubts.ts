/**
 * Which doubtful field of the sequence the panel shows, and what she did on each (UC-16 V4).
 *
 * The core gives every doubtful field of the sequence together. The panel answers one at a time,
 * so this hook keeps her choice and the reveal of each while she looks at another.
 */

import { useCallback, useMemo, useState } from 'react';

import type { DoubtsCardProps } from './FlowCards.tsx';
import { Blindness, blindnessOf, nextUnanswered } from './flow-rules.ts';
import type { DoubtfulField } from './review-view.ts';
import type { Remembered } from './use-review-answer.ts';
import type { ShownField } from './use-review-flow.ts';

/** The field that the panel shows and the other doubts of its sequence. */
export interface SequenceDoubts {
  /** The read of the sequence, with the field that she picked as its field. */
  readonly shown: ShownField | undefined;
  readonly remembered: (field: string) => Remembered | undefined;
  readonly remember: (field: string, remembered: Remembered) => void;
  /**
   * The doubtful fields of the sequence that she has not answered, those that left her work
   * among them: what their earlier answers tell stays hidden from her (D-735). A shown field
   * that waits for another expert is not one of them (UC-16 E9).
   */
  readonly unanswered: readonly DoubtfulField[];
  /** Shows the next field of the sequence that waits for her; false when none does. */
  readonly pickNext: () => boolean;
  /**
   * The list of the doubts of the sequence that are still in her work, or undefined when it has
   * nothing to tell apart: one doubt in a sequence of one track, or one doubt about no single
   * animal.
   */
  readonly list: (member: string) => DoubtsCardProps | undefined;
}

interface Picked {
  /** The read in which she picked it: a later read chooses its own field again. */
  readonly of: ShownField | undefined;
  readonly field: string;
}

interface Kept {
  readonly sequence: string;
  readonly picked: Picked | undefined;
  readonly fields: ReadonlyMap<string, Remembered>;
}

/**
 * Keeps the field that she picked and her work on each field of the sequence on screen.
 *
 * @param read - The sequence that the core gave, or undefined while none shows.
 * @returns The field to show and the ways to move between doubts.
 */
export function useSequenceDoubts(read: ShownField | undefined): SequenceDoubts {
  const sequence = read?.under.sequence ?? '';
  const [state, setState] = useState<Kept>({ sequence, picked: undefined, fields: new Map() });
  const kept: Kept =
    state.sequence === sequence ? state : { sequence, picked: undefined, fields: new Map() };
  const mine = kept.picked?.of === read ? kept.picked : undefined;
  const picked = read?.under.fields.find((one) => one.field === mine?.field) ?? read?.field;
  // The same object while the pick stands: the panel reports an answered field in an effect that
  // depends on it, and a new object on each render would report it without end.
  const shown = useMemo(
    () =>
      read === undefined || picked === undefined || picked === read.field
        ? read
        : { ...read, field: picked, answered: read.views.get(picked.field) },
    [read, picked],
  );
  const answered = new Set(
    (read?.under.fields ?? [])
      .map((one) => one.field)
      .filter(
        (field) =>
          (read?.views.has(field) ?? false) || kept.fields.get(field)?.reveal !== undefined,
      ),
  );
  // A shown field that waits for another expert takes no answer, so nothing waits on it and the
  // footer never goes to it: two of them would otherwise hand her back and forth (UC-16 E9).
  const hers = (shown?.under.fields ?? []).filter(
    (one) => blindnessOf(one.not_blind, shown?.offered ?? false) !== Blindness.Refused,
  );
  const unanswered = hers.filter((one) => !answered.has(one.field));
  // A field that left her work is neither listed nor reached by the footer.
  const isInWork = (one: DoubtfulField): boolean => !(shown?.left.has(one.field) ?? false);
  const inWork = shown?.under.fields.filter(isInWork) ?? [];
  // The list names each doubt with its animal. One doubt about one animal of several needs that
  // name too, since the photo alone does not say which animal the field asks about (UC-16 V4).
  const listed =
    shown !== undefined &&
    (inWork.length > 1 || (shown.field.animal !== null && shown.under.tracks.length > 1));
  const change = (next: (before: Kept) => Kept): void => {
    setState((before) =>
      next(before.sequence === sequence ? before : { ...kept, fields: new Map() }),
    );
  };
  const remember = useCallback(
    (field: string, remembered: Remembered): void => {
      setState((before) => {
        const mine =
          before.sequence === sequence
            ? before
            : { sequence, picked: undefined, fields: new Map<string, Remembered>() };
        const old = mine.fields.get(field);
        if (
          old?.choice === remembered.choice &&
          old.comment === remembered.comment &&
          old.reveal === remembered.reveal &&
          old.saving === remembered.saving
        ) {
          return before;
        }
        return { ...mine, fields: new Map(mine.fields).set(field, remembered) };
      });
    },
    [sequence],
  );
  const pick = (field: string): void => {
    change((before) => ({ ...before, picked: { of: read, field } }));
  };
  return {
    shown,
    remembered: (field) => kept.fields.get(field),
    remember,
    unanswered,
    pickNext: () => {
      const next =
        shown === undefined
          ? undefined
          : nextUnanswered(hers.filter(isInWork), answered, shown.field.field);
      if (next !== undefined) {
        pick(next);
      }
      return next !== undefined;
    },
    list: (member) =>
      !listed
        ? undefined
        : {
            member,
            fields: inWork,
            tracks: new Map(shown.under.tracks.map((track) => [track.track, track])),
            answered,
            current: shown.field.field,
            onPick: pick,
            takeFocus: mine !== undefined,
          },
  };
}
