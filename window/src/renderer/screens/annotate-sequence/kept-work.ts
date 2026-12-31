/**
 * The rules of the work that PACHA keeps on a sequence that she has not saved (UC-02 V11 and E2):
 * what the screen sends to keep, and whether a sequence that opens carries work of that kind.
 */

import type { AnswerDraft, FieldToAnswer, TrackView } from './answer-draft.ts';
import type { BehaviourSpans } from './behaviour-spans.ts';
import type { AcceptedValues } from './proposals.ts';
import type { RaisedCounts } from './raised-counts.ts';
import { answerOfDraft, blankAnswer, type SequenceAnswer } from './save-answer.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

/** What she marked on the sequence on the canvas, from which her kept work is written. */
export interface Marks {
  readonly fields: readonly FieldToAnswer[];
  readonly draft: AnswerDraft;
  readonly raised: RaisedCounts;
  readonly accepted: AcceptedValues;
  readonly spans: BehaviourSpans;
  readonly comment: string | null;
  readonly cameraSetup: boolean;
}

/**
 * Writes the answer so far, as `keep_partial_answer` and `set_aside_sequence` take it.
 *
 * @param sequence - The sequence on the canvas.
 * @param marks - What she marked on it.
 * @param timeOnScreen - How long it was on her screen, in milliseconds.
 * @returns The answer so far. A sequence with no animal gives one with no track, which is no
 *   blank of hers.
 */
export function workOfSequence(
  sequence: SequenceToAnswer,
  marks: Marks,
  timeOnScreen: number,
): SequenceAnswer {
  const answer = answerOfDraft(
    sequence,
    marks.fields,
    marks.draft,
    timeOnScreen,
    marks.raised,
    marks.accepted,
    marks.spans,
  ) ?? { ...blankAnswer(sequence, timeOnScreen), blank: false };
  return { ...answer, comment: marks.comment, marked_camera_setup: marks.cameraSetup };
}

/**
 * Puts on the tracks the answers and stretches that the sequence opened with, when PACHA kept her
 * work. A later `list_tracks` gives her saved answers alone, so it would drop the kept ones that
 * she has not changed (UC-02 V11.2 and E2.1).
 *
 * @param tracks - The tracks as the latest read gave them.
 * @param opened - The sequence as `get_next_sequence` gave it, or undefined while none is read.
 * @returns The tracks, each with her kept marks where the sequence opened with it and with her
 *   kept work.
 */
export function withOpeningMarks(
  tracks: readonly TrackView[],
  opened: Pick<SequenceToAnswer, 'tracks' | 'kept'> | undefined,
): readonly TrackView[] {
  if ((opened?.kept ?? undefined) === undefined) {
    return tracks;
  }
  return tracks.map((track) => {
    const hers = opened?.tracks.find((one) => one.track === track.track);
    return hers === undefined
      ? track
      : { ...track, field_answers: hers.field_answers, behaviour_spans: hers.behaviour_spans };
  });
}

/** What the sequence brought, and what she marked beside its tracks. */
export interface BroughtMarks {
  readonly tracks: readonly TrackView[];
  readonly raised: RaisedCounts;
  readonly comment: string | null;
  readonly cameraSetup: boolean;
}

/**
 * Writes the work that a sequence brought, for a «Luego» before her fields are read, as on a
 * sequence in preparation (UC-02 E7). The core replaces the kept work with what arrives, so an
 * answer with no track would erase her marks.
 *
 * @param sequence - The sequence on the canvas.
 * @param marks - The tracks with her marks, and her raised counts, comment and camera setup mark.
 * @param timeOnScreen - How long it was on her screen, in milliseconds.
 * @returns The answer so far, with each track that carries a mark of hers.
 */
export function workAsBrought(
  sequence: SequenceToAnswer,
  marks: BroughtMarks,
  timeOnScreen: number,
): SequenceAnswer {
  return {
    ...blankAnswer(sequence, timeOnScreen),
    blank: false,
    comment: marks.comment,
    marked_camera_setup: marks.cameraSetup,
    raised_counts: Object.entries(marks.raised).map(([species, count]) => ({ species, count })),
    track_answers: marks.tracks
      .filter((one) => one.field_answers.length > 0)
      .map(({ track, field_answers, behaviour_spans }) => ({
        track,
        field_answers,
        behaviour_spans,
      })),
  };
}

// Each value and each stretch of behaviour of one track as a line that two answers can compare.
// The origin of a value stays out, since it names the same answer.
function linesOfTracks(
  tracks: readonly Pick<TrackView, 'track' | 'field_answers' | 'behaviour_spans'>[],
): readonly string[] {
  return tracks.flatMap(({ track, field_answers, behaviour_spans }) => [
    ...field_answers.map((one) =>
      JSON.stringify([track, one.field, one.kind, one.value, one.doubt]),
    ),
    ...behaviour_spans.map((one) => JSON.stringify([track, one.behaviour, one.start, one.end])),
  ]);
}

/**
 * Says whether a sequence carries work of hers that no save recorded (UC-02 E2).
 *
 * @param sequence - The sequence as `get_next_sequence` gave it, with her work in its tracks.
 * @param saved - Her saved answer as `get_current_answer` gives it, or null without one.
 * @returns Whether an answer, a stretch of behaviour, her comment, her camera setup mark or a
 *   raised count differs from what she saved, or PACHA kept work on a sequence that she never
 *   saved and that holds a box of a person.
 */
export function carriesUnsavedWork(
  sequence: SequenceToAnswer,
  saved: SequenceAnswer | null,
): boolean {
  const recorded = new Set(saved === null ? [] : linesOfTracks(saved.track_answers));
  if (linesOfTracks(sequence.tracks).some((line) => !recorded.has(line))) {
    return true;
  }
  const kept = sequence.kept ?? undefined;
  if (kept === undefined) {
    return false;
  }
  // The core records her boxes apart from the kept work, which then may hold no mark at all.
  const boxed = sequence.tracks.some((track) =>
    track.boxes.some((box) => box.origin === 'PlacedByPerson'),
  );
  if (saved === null && boxed) {
    return true;
  }
  const raised = (counts: SequenceAnswer['raised_counts']): string =>
    JSON.stringify(counts.map((one) => [one.species, one.count]));
  return (
    (kept.comment !== null && kept.comment !== saved?.comment) ||
    kept.marked_camera_setup ||
    (kept.raised_counts.length > 0 &&
      raised(kept.raised_counts) !== raised(saved?.raised_counts ?? []))
  );
}
