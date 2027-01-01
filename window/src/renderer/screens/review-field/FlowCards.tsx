/**
 * The cards of the panel for the kinds of answer in a review: the doubts of the sequence, her
 * boxes, her comment, the people and vehicles, a reopened field and a locked answer (UC-16 V1,
 * V2, V4, V8, V10 and V12; Figma frames 237:39036 to 237:42277 and 928:139659).
 */

import { type ReactNode, useEffect, useEffectEvent, useRef, useState } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { SegmentedControl, SegmentLayout } from '../../components/SegmentedControl.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import type { Loaded } from '../../api/loaded.ts';
import { Tool } from '../annotate-sequence/use-track-editing.ts';
import { FIELD_WORD } from '../escalation/texts.ts';
import { BOX_TEXTS, FLOW_TEXTS } from './flow-texts.ts';
import { REVIEW_TEXTS } from './review-texts.ts';
import { type DoubtfulField, whyLines } from './review-view.ts';
import { useFieldInfo } from './use-field-info.ts';
import type { AnswerLockView, PeopleAndVehicles } from './use-flow-reads.ts';
import type { ReviewBoxes, TrackKind } from './use-review-boxes.ts';

import '../annotate-sequence/changes.css';
import './review.css';

const KINDS: readonly TrackKind[] = ['animal', 'person', 'vehicle'];

/** What the list of the sequence's doubts needs. */
export interface DoubtsCardProps {
  readonly member: string;
  readonly fields: readonly DoubtfulField[];
  /** The kind and the number of each track of the sequence, by its identifier. */
  readonly tracks: ReadonlyMap<string, { readonly kind: TrackKind; readonly number: number }>;
  readonly answered: ReadonlySet<string>;
  readonly current: string;
  readonly onPick: (field: string) => void;
  /**
   * Set once she moved between doubts: the panel starts again for each, so the list takes the
   * focus back to the doubt on screen (WCAG 2.2, criterion 2.4.3).
   */
  readonly takeFocus: boolean;
}

/**
 * Lists each doubtful field of the sequence with why it is there and, for a flag, who set it
 * (UC-16 V4), so that she answers each one.
 *
 * @returns The card.
 */
export function DoubtsCard(
  props: DoubtsCardProps & {
    /** Set while her answer saves, since its reveal would be lost on another doubt. */
    readonly disabled: boolean;
  },
): ReactNode {
  return (
    <section className="answer-card answer-card--lifted" aria-label={FLOW_TEXTS.doubtsTitle}>
      <CardHeader title={FLOW_TEXTS.doubtsTitle} />
      <ul className="review-doubts">
        {props.fields.map((field) => (
          <DoubtItem key={field.field} field={field} {...props} />
        ))}
      </ul>
    </section>
  );
}

function DoubtItem({
  member,
  field,
  tracks,
  answered,
  current,
  onPick,
  takeFocus,
  disabled,
}: DoubtsCardProps & {
  readonly field: DoubtfulField;
  readonly disabled: boolean;
}): ReactNode {
  const button = useRef<HTMLButtonElement | null>(null);
  const onMount = useEffectEvent(() => {
    if (takeFocus && field.field === current) {
      button.current?.focus();
    }
  });
  useEffect(() => {
    onMount();
  }, []);
  const { read } = useFieldInfo(member, field.observation_field);
  // A specialist reads no field's name (UC-16 V9), so a failed read leaves the words «El campo».
  const nameless = read.kind === 'failed' ? FIELD_WORD : undefined;
  const name = read.kind === 'ready' ? read.value.info.name : nameless;
  const track = field.animal === null ? undefined : tracks.get(field.animal);
  const title =
    name === undefined
      ? FLOW_TEXTS.doubtReading
      : track === undefined
        ? name
        : FLOW_TEXTS.doubtOfTrack(
            name,
            FLOW_TEXTS.ofTrack[track.kind],
            BOX_TEXTS.track(track.kind, track.number),
          );
  const done = answered.has(field.field);
  return (
    <li>
      <button
        ref={button}
        type="button"
        className="review-doubts__item"
        aria-current={field.field === current ? 'true' : undefined}
        disabled={disabled}
        onClick={() => {
          onPick(field.field);
        }}
      >
        <span className="review-row__who">{title}</span>
        {name === undefined
          ? null
          : whyLines(field, nameless === undefined ? name : name.toLowerCase()).map((line) => (
              <span key={line} className="review-row__detail">
                {line}
              </span>
            ))}
        <Badge tone={done ? BadgeTone.Success : BadgeTone.Warning}>
          {done ? FLOW_TEXTS.doubtAnswered : FLOW_TEXTS.doubtWaits}
        </Badge>
      </button>
    </li>
  );
}

/**
 * Offers the kind of the next box and drops her boxes, while her answer is not saved (UC-16 V1,
 * V8). The boxes themselves are drawn on the photo with the tools of the canvas, so the card shows
 * only while she draws or holds a box that is not saved.
 *
 * @param props - Her work on the boxes.
 * @returns The card, or nothing.
 */
export function BoxesCard({ boxes }: { readonly boxes: ReviewBoxes }): ReactNode {
  const count = boxes.edits.reduce((total, edit) => total + edit.boxes.length, 0);
  if (count === 0 && boxes.tool !== Tool.Draw) {
    return null;
  }
  return (
    <section className="answer-card answer-card--field" aria-label={BOX_TEXTS.title}>
      <CardHeader title={BOX_TEXTS.title} />
      <p className="answer-note">{BOX_TEXTS.hint}</p>
      <SegmentedControl
        label={BOX_TEXTS.kindLabel}
        options={KINDS.map((kind) => ({ value: kind, label: BOX_TEXTS.kinds[kind] }))}
        value={boxes.kind}
        onValueChange={boxes.setKind}
        layout={SegmentLayout.Fill}
      />
      {count === 0 ? null : (
        <>
          <p className="answer-note" role="status">
            {BOX_TEXTS.pending(count)}
          </p>
          <Button variant={ButtonVariant.Text} onClick={boxes.discard}>
            {BOX_TEXTS.discard}
          </Button>
        </>
      )}
    </section>
  );
}

/**
 * Shows the people and vehicles that the tracks of the sequence hold and how many media stay not
 * public (UC-16 V8.2).
 *
 * @param props - The read of get_people_and_vehicles and the retry.
 * @returns The card, or nothing while the sequence shows no person or vehicle.
 */
export function PeopleCard({
  read,
  onRetry,
}: {
  readonly read: Loaded<PeopleAndVehicles>;
  readonly onRetry: () => void;
}): ReactNode {
  if (read.kind === 'loading') {
    return null;
  }
  if (read.kind === 'failed') {
    return (
      <div className="review-failed">
        <p className="answer-note" role="alert">
          {FLOW_TEXTS.peopleUnread} {read.message}
        </p>
        <Button variant={ButtonVariant.Text} onClick={onRetry}>
          {REVIEW_TEXTS.retry}
        </Button>
      </div>
    );
  }
  const { people, vehicles, media_not_public: hidden } = read.value;
  if (people === 0 && vehicles === 0 && hidden.length === 0) {
    return null;
  }
  return (
    <section className="answer-card answer-card--lifted" aria-label={FLOW_TEXTS.peopleTitle}>
      <CardHeader
        title={FLOW_TEXTS.peopleTitle}
        icon={<Glyph name="users" />}
        iconTone={TileTone.Info}
      />
      <p className="answer-note">{FLOW_TEXTS.people(people, vehicles)}</p>
      <p className="answer-note">{FLOW_TEXTS.notPublic(hidden.length)}</p>
      <p className="answer-note">{FLOW_TEXTS.peopleMethod}</p>
    </section>
  );
}

/**
 * Takes the comment that travels with her answer (UC-16 V1 and V2, D-280). No preview shows,
 * since the core gives the preview of a comment to annotators only.
 *
 * @param props - What she wrote, or null while she opened no box, and how to change it.
 * @returns The button that opens the box, or the box.
 */
export function AnswerComment({
  comment,
  disabled,
  onWrite,
}: {
  readonly comment: string | null;
  readonly disabled: boolean;
  readonly onWrite: (comment: string) => void;
}): ReactNode {
  // Set only by her press, so a box that comes back with another doubt takes no focus.
  const [opened, setOpened] = useState(false);
  if (comment === null) {
    return (
      <Button
        variant={ButtonVariant.Text}
        icon={<Glyph name="chat" />}
        disabled={disabled}
        onClick={() => {
          setOpened(true);
          onWrite('');
        }}
      >
        {FLOW_TEXTS.addComment}
      </Button>
    );
  }
  return (
    <label className="change-words">
      {FLOW_TEXTS.commentLabel}
      <textarea
        rows={2}
        // eslint-disable-next-line jsx-a11y-x/no-autofocus -- she opened the box by her own press, so the focus belongs in it (WCAG 2.2 criterion 2.4.3).
        autoFocus={opened}
        disabled={disabled}
        value={comment}
        onChange={(event) => {
          onWrite(event.target.value);
        }}
      />
    </label>
  );
}

/**
 * Draws a note that she must notice: an icon beside its sentences, in the warning tone, as
 * frames 237:42277, 928:139659 and 929:145482 draw it.
 *
 * @param props - The icon, whether the note announces itself, and its sentences.
 * @returns The note.
 */
export function WarningNote({
  icon,
  role,
  lines,
}: {
  readonly icon: GlyphName;
  readonly role: 'note' | 'status';
  readonly lines: readonly string[];
}): ReactNode {
  return (
    <section className="review-note review-note--warning" role={role}>
      <Glyph name={icon} />
      <div className="review-note__body">
        {lines.map((line) => (
          <p key={line} className="review-note__text review-note__text--strong">
            {line}
          </p>
        ))}
      </div>
    </section>
  );
}

/**
 * Says that her answer reopened a Final field and what follows (UC-16 V10).
 *
 * @param props - The sentences of the reopening.
 * @returns The note.
 */
export function ReopenedNote({ lines }: { readonly lines: readonly string[] }): ReactNode {
  return <WarningNote icon="arrows-clockwise" role="status" lines={lines} />;
}

/**
 * Says why her answer is locked and offers what the core still lets her do with it: a comment,
 * and the escalation of a field that is not Final (UC-16 V12, D-737).
 *
 * @param props - The read of get_answer_lock, the field's name, the conversation and the act.
 * @returns The note and its acts, or nothing until the core says the answer is locked.
 */
export function LockNote({
  lock,
  fieldName,
  conversation,
  onEscalate,
  onRetry,
}: {
  readonly lock: Loaded<AnswerLockView>;
  readonly fieldName: string;
  readonly conversation: string;
  /** Opens the escalation, which the core offers to nobody but an expert. */
  readonly onEscalate: () => void;
  readonly onRetry: () => void;
}): ReactNode {
  if (lock.kind === 'loading') {
    return null;
  }
  if (lock.kind === 'failed') {
    return (
      <div className="review-failed">
        <p className="answer-note" role="alert">
          {FLOW_TEXTS.lockUnread} {lock.message}
        </p>
        <Button variant={ButtonVariant.Text} onClick={onRetry}>
          {REVIEW_TEXTS.retry}
        </Button>
      </div>
    );
  }
  const { locked, may_add_comment: comments, may_escalate: may } = lock.value;
  if (!locked) {
    return null;
  }
  const offer = may ? FLOW_TEXTS.offerBoth : FLOW_TEXTS.offerComment;
  const why = FLOW_TEXTS.lockedIn(fieldName);
  return (
    <>
      <WarningNote icon="lock" role="note" lines={[comments ? `${why} ${offer}` : why]} />
      {comments ? (
        <a className="button button--text button--medium" href={conversation}>
          {/* The wrappers of a button give the icon its size; without them it fills the card. */}
          <span className="button__icon" aria-hidden="true">
            <Glyph name="chat" />
          </span>
          <span className="button__label">{FLOW_TEXTS.addComment}</span>
        </a>
      ) : null}
      {may ? (
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="arrow-right" />}
          onClick={onEscalate}
        >
          {FLOW_TEXTS.escalateAgain}
        </Button>
      ) : null}
    </>
  );
}
