/**
 * The cards beside the fields of one sequence: its deployment, the models' proposals, the batches
 * that hold or held it, its doubts with their conversation, its history and, while she reads one
 * person's answers, that person's answers beside the others' (UC-52 step 4 and V6 to V9).
 */

import { type ReactNode, useState } from 'react';

import { useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Avatar, AvatarTone } from '../../components/Avatar.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { screenId } from '../../shell/navigation.ts';
import { hashOf } from '../../shell/screen-route.ts';
import { conversationHash } from '../conversation/address.ts';
import { ROLE_NAMES } from '../conversation/texts.ts';
import { type Names, readConversation, type Sequence } from './calls.ts';
import { nameWithRole, type Reader } from './FieldsCard.tsx';
import {
  BATCHES,
  DOUBTS,
  HISTORY,
  LIST,
  NO_PROPOSALS,
  PERSON,
  SEQUENCE,
  UNNAMED,
} from './texts.ts';
import {
  peopleWords,
  cameraDay,
  confidenceWords,
  dayOf,
  millisecondsOf,
  notCountedWords,
  reasonInSentence,
  type Schemas,
} from './view.ts';

function Card({
  title,
  badge,
  children,
}: {
  readonly title: string;
  readonly badge?: ReactNode;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <section className="seq-card" aria-label={title}>
      <div className="seq-field__head">
        <h2 className="seq-card__title">{title}</h2>
        {badge}
      </div>
      {children}
    </section>
  );
}

function Pair({ name, value }: { readonly name: string; readonly value: string }): ReactNode {
  return (
    <>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </>
  );
}

/** Writes the camera of a sequence, or «Cámara» when the window could not read its name. */
export function cameraName(names: Names, camera: string): string {
  return names.cameras.get(camera) ?? UNNAMED.camera;
}

/** Writes the station of a sequence, or «Estación» when the window could not read its code. */
export function stationCode(names: Names, station: string): string {
  return names.stations.get(station) ?? UNNAMED.station;
}

function coordinates(position: Schemas['Position']): string {
  const part = (value: number, positive: string, negative: string): string =>
    `${Math.abs(value).toFixed(4).replace('.', ',')}° ${value < 0 ? negative : positive}`;
  return `${part(position.latitude, 'N', 'S')} · ${part(position.longitude, 'E', 'O')}`;
}

/** The place of the deployment, with the exact coordinates of the coordinators' folder. */
export function DeploymentCard({
  view,
  names,
}: {
  readonly view: Schemas['SequenceView'];
  readonly names: Names;
}): ReactNode {
  const { deployment } = view;
  const card = names.deployments.get(deployment.deployment) ?? '';
  return (
    <Card title={SEQUENCE.deployment}>
      <dl className="seq-pairs">
        <Pair
          name={SEQUENCE.station}
          value={`${stationCode(names, deployment.station)} · ${deployment.locality_name}`}
        />
        <Pair name={SEQUENCE.habitat} value={deployment.habitat_name} />
        {deployment.height === null ? null : (
          <Pair name={SEQUENCE.height} value={SEQUENCE.metres(deployment.height)} />
        )}
        {deployment.coordinates === null ? null : (
          <Pair name={SEQUENCE.coordinates} value={coordinates(deployment.coordinates)} />
        )}
        <Pair
          name={SEQUENCE.camera}
          value={[cameraName(names, deployment.camera), card === '' ? '' : SEQUENCE.card(card)]
            .filter(Boolean)
            .join(' · ')}
        />
      </dl>
      <p className="seq-note">{SEQUENCE.exactPlace}</p>
    </Card>
  );
}

/** The proposals of the models, or why there is none (UC-52 V9). */
export function ProposalsCard({ view }: { readonly view: Schemas['SequenceView'] }): ReactNode {
  return (
    <Card title={SEQUENCE.proposals}>
      {view.proposals.length === 0 ? (
        <>
          <p className="seq-strong">{SEQUENCE.noProposals}</p>
          {view.no_proposals_reason === null ? null : (
            <p>{NO_PROPOSALS[view.no_proposals_reason]}</p>
          )}
          <p>{SEQUENCE.whoRuns}</p>
        </>
      ) : (
        <ul className="seq-list">
          {view.proposals.map((proposal, index) => (
            <li key={`${proposal.model}-${proposal.value}-${String(index)}`}>
              {SEQUENCE.proposal(proposal.value, confidenceWords(proposal.confidence))}
            </li>
          ))}
        </ul>
      )}
      {view.current_model_untested ? <p className="seq-note">{SEQUENCE.untestedModel}</p> : null}
    </Card>
  );
}

// The words and the count, since the sentence's verb follows the number of holders.
function holdersOf(
  names: Names,
  batch: Schemas['BatchSummary'],
): { readonly words: string; readonly count: number } {
  const holders = batch.holders.map(
    (person) => names.people.get(person)?.full_name ?? UNNAMED.person,
  );
  return { words: peopleWords(holders), count: holders.length };
}

/** The batches that hold or held the sequence, each with the way to it in «Lotes» (UC-52 V6). */
export function BatchesCard({
  sequence,
  names,
}: {
  readonly sequence: Sequence;
  readonly names: Names;
}): ReactNode {
  const holding = sequence.view.batches;
  const line = (batch: string, when: string): ReactNode => {
    const summary = sequence.batches.get(batch);
    if (summary === undefined) {
      return (
        <li key={batch}>
          {when}: {BATCHES.unnamed}
        </li>
      );
    }
    const kind = summary.kind === 'Review' ? BATCHES.review : BATCHES.annotation;
    return (
      <li key={batch}>
        <p>
          {when}:{' '}
          {BATCHES.line(summary.code, kind, holdersOf(names, summary), summary.share_complete)}
        </p>
        <a
          className="seq-link"
          href={`${hashOf(screenId('lotes'))}/${batch}`}
          aria-label={BATCHES.seeBatch(summary.code)}
        >
          {BATCHES.see}
        </a>
      </li>
    );
  };
  const now = holding.filter((each) => each.holds_now);
  const before = holding.filter((each) => !each.holds_now);
  let past: ReactNode = null;
  if (before.length === 0) {
    past = <p className="seq-note">{now.length === 0 ? BATCHES.none : BATCHES.noOther}</p>;
  }
  return (
    <Card title={BATCHES.title}>
      {now.length === 0 ? <p>{BATCHES.noOpen}</p> : null}
      <ul className="seq-list">
        {now.map((each) => line(each.batch, BATCHES.now))}
        {before.map((each) => line(each.batch, BATCHES.before))}
      </ul>
      {past}
    </Card>
  );
}

function Messages({
  sequence,
  rows,
  names,
  reader,
}: {
  readonly sequence: string;
  readonly rows: readonly string[];
  readonly names: Names;
  readonly reader: Reader;
}): ReactNode {
  const api = useLocalApi();
  const loaded = useLoaded(() => readConversation(api, reader.person, rows), rows.join(' '));
  if (loaded.kind !== 'ready') {
    return <p role="status">{loaded.kind === 'failed' ? loaded.message : LIST.loading}</p>;
  }
  return (
    <>
      {loaded.value.length === 0 ? <p>{DOUBTS.nobody}</p> : null}
      <ol className="seq-list">
        {loaded.value.map((message, index) => (
          <li key={`${message.sent_at}-${String(index)}`} className="seq-message">
            <p className="seq-answer">
              <Avatar
                name={names.people.get(message.author)?.full_name ?? UNNAMED.person}
                tone={AvatarTone.Leaf}
                size={22}
                decorative
              />
              {/* The role she wrote under, which she may no longer hold (UC-52 V7). */}
              <span className="seq-answer__who">
                {DOUBTS.author(
                  names.people.get(message.author)?.full_name ?? UNNAMED.person,
                  ROLE_NAMES[message.role],
                )}
              </span>
              <span className="seq-answer__when">
                {[
                  dayOf(message.sent_at),
                  names.fields.get(message.field) ?? UNNAMED.field,
                  message.instant === null
                    ? ''
                    : DOUBTS.instant(Math.round(millisecondsOf(message.instant) / 1000)),
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </span>
            </p>
            <p>{message.erased ? DOUBTS.erased : message.text}</p>
            {message.escalated_from === null || message.holder === null ? null : (
              <p className="seq-note">
                {DOUBTS.escalated(
                  nameWithRole(names, message.escalated_from),
                  nameWithRole(names, message.holder),
                )}
              </p>
            )}
          </li>
        ))}
      </ol>
      <p className="seq-note">{DOUBTS.write}</p>
      <a className="seq-link" href={conversationHash(sequence)}>
        {DOUBTS.openConversations}
      </a>
    </>
  );
}

/** The doubtful fields with their reasons and, on request, their conversation (UC-52 V7). */
export function DoubtsCard({
  view,
  names,
  reader,
  closed,
}: {
  readonly view: Schemas['SequenceView'];
  readonly names: Names;
  readonly reader: Reader;
  /** The fields whose answers the screen keeps closed. */
  readonly closed: ReadonlySet<string>;
}): ReactNode {
  const [reading, setReading] = useState<string>();
  const nameOf = (field: string): string => names.fields.get(field) ?? UNNAMED.field;
  const chosen = view.fields.find((field) => field.field === reading);
  return (
    <>
      <Card
        title={DOUBTS.title}
        badge={
          view.doubtful_fields.length === 0 ? null : (
            <Badge tone={BadgeTone.Warning}>{DOUBTS.waiting(view.doubtful_fields.length)}</Badge>
          )
        }
      >
        {view.doubtful_fields.length === 0 ? <p>{DOUBTS.none}</p> : null}
        <ul className="seq-list">
          {view.doubtful_fields.map((doubt, index) => (
            <li key={`${doubt.field}-${String(index)}`} className="seq-doubt">
              <p>{DOUBTS.line(nameOf(doubt.field), reasonInSentence(doubt.reason))}</p>
              <Button
                variant={ButtonVariant.Text}
                icon={<Glyph name="chat" />}
                aria-label={DOUBTS.readOf(nameOf(doubt.field))}
                onClick={() => {
                  setReading(doubt.field);
                }}
              >
                {DOUBTS.read}
              </Button>
            </li>
          ))}
        </ul>
      </Card>
      {chosen === undefined ? null : (
        <Card title={DOUBTS.conversation(nameOf(chosen.field))}>
          {/* A conversation would tell who answered what, so it waits with the answers
              (UC-45 V8, D-744, D-717). */}
          {chosen.answers === null || closed.has(chosen.field) ? (
            <p>{DOUBTS.hidden}</p>
          ) : (
            <Messages
              sequence={view.sequence}
              rows={chosen.fields_of_a_sequence}
              names={names}
              reader={reader}
            />
          )}
        </Card>
      )}
    </>
  );
}

function historyText(entry: Schemas['HistoryEntry'], sequence: Sequence, names: Names): string {
  const person = entry.person === null ? undefined : nameWithRole(names, entry.person);
  switch (entry.event) {
    case 'CameraTookIt':
      return HISTORY.camera(sequence.view.media.length);
    case 'CardImported': {
      const card = names.deployments.get(sequence.view.deployment.deployment) ?? '';
      return person === undefined ? HISTORY.importedUnnamed(card) : HISTORY.imported(person, card);
    }
    case 'ModelRan':
      return HISTORY.model;
    case 'EnteredBatch': {
      // A batch that was split or merged since keeps no summary that the screen can read.
      const code = sequence.batches.get(entry.batch ?? '')?.code;
      return code === undefined ? HISTORY.enteredUnnamed : HISTORY.entered(code);
    }
    case 'AnswerArrived':
      return HISTORY.answered(person ?? UNNAMED.person);
    case 'AnnotatorOpenedReply':
      return HISTORY.opened(person ?? UNNAMED.person);
  }
}

/** Every record of the sequence, with why an answer does not count (IFR-5). */
export function HistoryCard({
  sequence,
  names,
}: {
  readonly sequence: Sequence;
  readonly names: Names;
}): ReactNode {
  return (
    <Card title={HISTORY.title}>
      <ol className="seq-history">
        {sequence.view.history.map((entry, index) => (
          <li key={`${entry.at}-${entry.event}-${String(index)}`}>
            {/* The shot is on the camera's clock, and every other event is an act. */}
            <span className="seq-note">
              {entry.event === 'CameraTookIt' ? cameraDay(entry.at) : dayOf(entry.at)}
            </span>
            <span>
              {historyText(entry, sequence, names)}
              {entry.not_counted_reason === null
                ? ''
                : ` ${notCountedWords(entry.not_counted_reason)}`}
            </span>
          </li>
        ))}
      </ol>
    </Card>
  );
}

function Box({ name, value }: { readonly name: string; readonly value: string }): ReactNode {
  return (
    <div className="seq-compare__value">
      <Pair name={name} value={value} />
    </div>
  );
}

/** One person's answers on the sequence beside the others' leading answer (UC-52 V8, D-549). */
export function ComparisonCard({
  view,
  names,
  person,
  comparisons,
  closed,
}: {
  readonly view: Schemas['SequenceView'];
  readonly names: Names;
  readonly person: string;
  readonly comparisons: readonly Schemas['AnswerComparison'][];
  /** The fields whose answers the screen keeps closed, so their comparison waits too (D-782). */
  readonly closed: ReadonlySet<string>;
}): ReactNode {
  const name = names.people.get(person)?.full_name ?? UNNAMED.person;
  const here = view.fields.flatMap((field) =>
    comparisons
      .filter((each) => field.fields_of_a_sequence.includes(each.sequence_field))
      .map((each) => ({ field, each })),
  );
  return (
    <Card title={PERSON.title(name)}>
      {here.length === 0 ? <p>{PERSON.hidden}</p> : null}
      {here.map(({ field, each }) => (
        <div key={each.answer} className="seq-compare">
          <p className="seq-field__head">
            <span className="seq-field__name">
              {names.fields.get(field.field) ?? UNNAMED.field}
            </span>
            {/* Without a leading answer there is nothing to agree or differ with. */}
            {closed.has(field.field) || each.leading_answer === null ? null : (
              <Badge tone={each.differs ? BadgeTone.Warning : BadgeTone.Success}>
                {each.differs ? PERSON.differs : PERSON.agrees}
              </Badge>
            )}
          </p>
          {closed.has(field.field) ? (
            <p className="seq-note">{PERSON.hidden}</p>
          ) : (
            <dl className="seq-compare__values">
              <Box name={name} value={each.answer_value} />
              <Box name={PERSON.leading} value={each.leading_answer ?? PERSON.noLeading} />
              <Box name={PERSON.final} value={each.final_value ?? PERSON.notFinal} />
            </dl>
          )}
        </div>
      ))}
    </Card>
  );
}
