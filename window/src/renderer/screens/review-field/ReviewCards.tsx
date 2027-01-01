/**
 * The cards of the review panel, tab «Etiquetar»: why the field is here, the field and what it
 * still needs, the earlier answers, what her answer did and her own answer (UC-16 steps 2 to 4;
 * Figma frames 50:1784 and 235:16388).
 *
 * Each card only draws what the screen hands it. A card that would show a hidden fact before she
 * answers is never given it: the blind panel gets the lines of the reasons and the answers still
 * needed, and the doubt, the proposals, the earlier answers and the conversation arrive with her
 * answer (D-735).
 */

import type { ReactNode } from 'react';

import { Avatar } from '../../components/Avatar.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { momentLabel } from '../import-card/format.ts';
import { FLOW_TEXTS } from './flow-texts.ts';
import { CARD_TEXTS } from './review-texts.ts';
import {
  answersNeeded,
  type EarlierRow,
  type FieldOutcome,
  fieldTitle,
  type MessageView,
  type Names,
  outcomeFacts,
  ownAnswerText,
  standingLines,
  stateLine,
} from './review-view.ts';

/**
 * Draws the note «Por qué llegó aquí», a pale blue band.
 *
 * @param props - The lines of the reasons, and whether the hidden facts wait for her answer.
 * @returns The note.
 */
export function WhyNote({
  lines,
  blind,
}: {
  readonly lines: readonly string[];
  readonly blind: boolean;
}): ReactNode {
  return (
    <section className="review-note review-note--why" aria-labelledby="review-why-title">
      <h2 id="review-why-title" className="review-note__title">
        <Glyph name="flag" />
        {CARD_TEXTS.whyTitle}
      </h2>
      {lines.map((line) => (
        <p key={line} className="review-note__text">
          {line}
        </p>
      ))}
      {blind ? (
        <p className="review-note__text review-note__text--strong">
          {CARD_TEXTS.hiddenUntilAnswer}
        </p>
      ) : null}
    </section>
  );
}

/**
 * Draws the note that says her answer saved and what she sees now, a pale green band. Why the
 * answer is locked stands in her locked answer, as frame 928:139659 sets it.
 *
 * @param props - The words of her answer.
 * @returns The note.
 */
export function SavedNote({
  answer,
  lines = [],
}: {
  readonly answer: string;
  /** Her comment, and what follows from an unknown or a coarser rank (UC-16 V2 and V3). */
  readonly lines?: readonly string[];
}): ReactNode {
  return (
    <section className="review-note review-note--saved" role="status">
      <p className="review-note__title">{answer}</p>
      {lines.map((line) => (
        <p key={line} className="review-note__text">
          {line}
        </p>
      ))}
      <p className="review-note__text">{CARD_TEXTS.revealedNote}</p>
    </section>
  );
}

/**
 * Draws the card of the field: its name, who flagged it and, while she answers blind, what
 * would make it Final. After her answer it quotes the doubt in the doubt's own words.
 *
 * @param props - The field's name, who flagged it, the sentence of the answers still needed and
 *   the doubt's words.
 * @returns The card.
 */
export function FieldCard({
  fieldName,
  flaggedBy,
  needed,
  quote,
}: {
  readonly fieldName: string;
  readonly flaggedBy: string | null;
  readonly needed: string | undefined;
  readonly quote: string | undefined;
}): ReactNode {
  return (
    <section className="answer-card answer-card--lifted" aria-label={fieldTitle(fieldName)}>
      <CardHeader
        title={fieldTitle(fieldName)}
        {...(flaggedBy === null ? {} : { subtitle: CARD_TEXTS.markedBy(flaggedBy) })}
        icon={<Glyph name="flag" />}
        iconTone={TileTone.Warning}
      />
      {needed === undefined ? null : (
        <p className="answer-note">
          {needed} {CARD_TEXTS.valueUnnamed}
        </p>
      )}
      {quote === undefined ? null : <p className="review-quote">{CARD_TEXTS.doubtQuote(quote)}</p>}
    </section>
  );
}

/**
 * Draws «Respuestas anteriores»: each person's answer and each model's proposal, with the state
 * of the field in the card's subtitle.
 *
 * @param props - The rows and the outcome.
 * @returns The card.
 */
export function EarlierCard({
  rows,
  outcome,
}: {
  readonly rows: readonly EarlierRow[];
  readonly outcome: FieldOutcome;
}): ReactNode {
  return (
    <section className="answer-card answer-card--lifted" aria-label={CARD_TEXTS.earlierTitle}>
      <CardHeader
        title={CARD_TEXTS.earlierTitle}
        subtitle={stateLine(outcome)}
        icon={<Glyph name="users" />}
        iconTone={TileTone.Info}
      />
      {rows.length === 0 ? (
        <p className="answer-note">{CARD_TEXTS.earlierNone}</p>
      ) : (
        <ul className="review-rows" aria-label={CARD_TEXTS.earlierRows}>
          {rows.map((row) => (
            <li key={row.key} className="review-row">
              {row.tone === undefined ? (
                <span className="review-row__model" aria-hidden="true">
                  <Glyph name="sparkle" />
                </span>
              ) : (
                <Avatar name={row.who} tone={row.tone} size={28} decorative />
              )}
              <span className="review-row__text">
                <span className="review-row__who">{row.who}</span>
                <span className="review-row__detail">{row.detail}</span>
                {row.comment === null ? null : (
                  <span className="review-row__comment">{CARD_TEXTS.doubtQuote(row.comment)}</span>
                )}
              </span>
              <span className="review-row__badges">
                {row.badges.map((badge) => (
                  <Badge key={badge.label} tone={badge.tone}>
                    {badge.label}
                  </Badge>
                ))}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/**
 * Draws «Qué hizo tu respuesta»: the consensus rule in plain words, the value ahead with its lead
 * and the answers still needed (CODING_RULES, section 3, methods and figures).
 *
 * @param props - The outcome and the names of the field's values.
 * @returns The card.
 */
export function OutcomeCard({
  outcome,
  names,
}: {
  readonly outcome: FieldOutcome;
  readonly names: Names;
}): ReactNode {
  const [ahead] = outcome.standing.options;
  const facts = outcomeFacts(outcome);
  return (
    <section className="answer-card answer-card--lifted" aria-label={CARD_TEXTS.outcomeTitle}>
      <CardHeader
        title={CARD_TEXTS.outcomeTitle}
        icon={<Glyph name="list-checks" />}
        iconTone={TileTone.Success}
      />
      <p className="answer-note answer-note--lead">{CARD_TEXTS.method}</p>
      <p className="answer-note">{standingLines(outcome.standing, names).join(' ')}</p>
      {outcome.state === 'Final' ? null : (
        <p className="answer-note">
          {answersNeeded(
            outcome.answers_needed,
            ahead === undefined ? undefined : names.labelOf(ahead.value),
          )}
        </p>
      )}
      {facts.map((fact) => (
        <p key={fact} className="answer-note">
          {fact}
        </p>
      ))}
    </section>
  );
}

/**
 * Draws the box that shows what she saved, as frame 928:139659 draws her locked answer: a field
 * with an amber line, a lock and the value in it.
 *
 * @param props - The words of her choice.
 * @returns The box.
 */
function ChosenBox({ text }: { readonly text: string }): ReactNode {
  return (
    <p className="review-chosen">
      <Glyph name="lock" />
      <span>{text}</span>
    </p>
  );
}

/**
 * Draws her answer once it is locked: the value she saved, the mark «no a ciegas» when the
 * answer carries it (UC-16 E9.3) and the reason she cannot change it.
 *
 * @param props - The outcome of her answer, or her choice when only the save is known, and the
 *   names.
 * @returns The card.
 */
export function LockedAnswer({
  outcome,
  fallback,
  names,
  children,
}: {
  readonly outcome: FieldOutcome | undefined;
  readonly fallback: string;
  readonly names: Names;
  /** Why the answer is locked and what she may still do, under the value. */
  readonly children?: ReactNode;
}): ReactNode {
  return (
    <section className="answer-card answer-card--field" aria-label={CARD_TEXTS.yourAnswerTitle}>
      <CardHeader title={CARD_TEXTS.yourAnswerTitle} />
      {outcome?.answer.not_blind === true ? (
        <Badge tone={BadgeTone.Error}>{FLOW_TEXTS.notBlind}</Badge>
      ) : null}
      <ChosenBox text={outcome === undefined ? fallback : ownAnswerText(outcome.answer, names)} />
      <p className="answer-note">{CARD_TEXTS.locked}</p>
      {children}
    </section>
  );
}

/**
 * Draws the messages of the field's conversation, which show once she answered.
 *
 * @param props - The messages and the address of the sequence's conversation.
 * @returns The list, or the line that says nobody wrote, and the link to the conversation.
 */
export function ConversationList({
  messages,
  href,
}: {
  readonly messages: readonly MessageView[];
  /** Opens the screen where she reads and writes the whole conversation (UC-45). */
  readonly href: string;
}): ReactNode {
  return (
    <section className="answer-card answer-card--lifted" aria-label={CARD_TEXTS.conversationTitle}>
      <CardHeader title={CARD_TEXTS.conversationTitle} />
      {messages.length === 0 ? (
        <p className="answer-note">{CARD_TEXTS.conversationNone}</p>
      ) : (
        <ul className="review-rows">
          {messages.map((message) => (
            <li key={`${message.written_at}/${message.author}`} className="review-row">
              <span className="review-row__text">
                <span className="review-row__who">
                  {message.author} · {momentLabel(message.written_at)}
                </span>
                <span className="review-row__detail">
                  {message.text_erased || message.text === null
                    ? CARD_TEXTS.messageErased
                    : message.text}
                </span>
                {message.waiting_to_be_sent ? (
                  <span className="review-row__comment">{CARD_TEXTS.messageWaiting}</span>
                ) : null}
              </span>
              {message.addressed_to_me ? (
                <span className="review-row__badges">
                  <Badge tone={BadgeTone.Info}>{CARD_TEXTS.messageToYou}</Badge>
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      <a className="review-conversation-link" href={href}>
        {CARD_TEXTS.conversationOpen}
      </a>
    </section>
  );
}
