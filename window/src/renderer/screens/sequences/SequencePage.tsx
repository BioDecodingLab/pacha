/**
 * The page of one sequence (frame 976:187118): its media, deployment, proposals, fields, batches,
 * doubts and history, with the way to the previous and next sequence of the list (UC-52 V5).
 */

import { type ReactNode, useMemo, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { openList, openSequence } from './address.ts';
import { type Names, readComparisons, readSequence, type Sequence } from './calls.ts';
import { FieldsCard, type Reader } from './FieldsCard.tsx';
import { MediaCard } from './MediaCard.tsx';
import {
  BatchesCard,
  cameraName,
  ComparisonCard,
  DeploymentCard,
  DoubtsCard,
  HistoryCard,
  ProposalsCard,
  stationCode,
} from './SidePanels.tsx';
import { LIST, PERSON, SEQUENCE, UNNAMED } from './texts.ts';
import {
  cameraDay,
  cameraTime,
  confidenceWords,
  keptClosed,
  mayStillAnswer,
  mediumFace,
  peopleWords,
} from './view.ts';

/** The person whose answers she reads one by one (UC-52 V8). */
export interface ReadPerson {
  readonly person: string;
  readonly differing: number;
}

/** The sequences she walks through with «Anterior» and «Siguiente», and why. */
export interface Walk {
  readonly order: readonly string[];
  /** The field she opened from the review queue, in the sequence she opened (UC-52 V2). */
  readonly marked?: { readonly sequence: string; readonly field: string } | undefined;
  readonly reading?: ReadPerson | undefined;
}

function Header({
  sequence,
  names,
  walk,
  differing,
}: {
  readonly sequence: Sequence;
  readonly names: Names;
  readonly walk: Walk;
  /** The fields, in lower case, in which the person she reads differs from the others. */
  readonly differing: readonly string[];
}): ReactNode {
  const { view } = sequence;
  const place = walk.order.indexOf(view.sequence);
  const best = view.proposals[0];
  const faces = view.media.map((record) =>
    mediumFace(record, sequence.files.get(record.media), sequence.away.has(record.media)),
  );
  const taken = view.history.find((entry) => entry.event === 'CameraTookIt')?.at;
  const unreadable = faces.filter((face) => face === 'unreadable').length;
  const parts = [
    stationCode(names, view.deployment.station),
    view.deployment.locality_name,
    cameraName(names, view.deployment.camera),
    taken === undefined ? '' : `${cameraDay(taken)}, ${cameraTime(taken)}`,
  ];
  const step = (to: number): void => {
    const next = walk.order[to];
    if (next !== undefined) {
      openSequence(next);
    }
  };
  return (
    <header className="seq-head">
      <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />} onClick={openList}>
        {SEQUENCE.back}
      </Button>
      <div className="seq-head__texts">
        <div className="seq-head__line">
          <h1 className="seq-head__code">{view.code}</h1>
          {best === undefined ? (
            <Badge tone={BadgeTone.Neutral}>{SEQUENCE.noProposalBadge}</Badge>
          ) : (
            <Badge tone={BadgeTone.Warning}>{confidenceWords(best.confidence)}</Badge>
          )}
          {view.doubtful_fields.length === 0 ? null : (
            <Badge tone={BadgeTone.Warning}>{SEQUENCE.doubts(view.doubtful_fields.length)}</Badge>
          )}
          {unreadable === 0 ? null : (
            <Badge tone={BadgeTone.Warning}>{SEQUENCE.unreadableBadge(unreadable)}</Badge>
          )}
          {differing.length === 0 ? null : (
            <Badge tone={BadgeTone.Warning}>{PERSON.differsIn(peopleWords(differing))}</Badge>
          )}
          {faces.includes('away') ? (
            <Badge tone={BadgeTone.Warning}>{SEQUENCE.awayBadge}</Badge>
          ) : null}
        </div>
        <p className="seq-note">{parts.filter(Boolean).join(' · ')}</p>
      </div>
      {place < 0 ? null : (
        <nav className="seq-walk" aria-label={LIST.title}>
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="arrow-left" />}
            disabled={place === 0}
            onClick={() => {
              step(place - 1);
            }}
          >
            {SEQUENCE.previous}
          </Button>
          <span>{SEQUENCE.place(place + 1, walk.order.length)}</span>
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="arrow-right" />}
            disabled={place === walk.order.length - 1}
            onClick={() => {
              step(place + 1);
            }}
          >
            {SEQUENCE.next}
          </Button>
        </nav>
      )}
    </header>
  );
}

/**
 * Draws one sequence. The screen gives it a key of the sequence, so that nothing read for one
 * sequence shows on the next.
 *
 * @param props - The coordinator, the sequence, the names, the list she walks and what to do
 *   when she stops reading a person's answers.
 * @returns The page.
 */
export function SequencePage({
  coordinator,
  sequence,
  names,
  walk,
  onStopReading,
}: {
  readonly coordinator: PersonId;
  readonly sequence: string;
  readonly names: Names;
  readonly walk: Walk;
  readonly onStopReading: () => void;
}): ReactNode {
  const api = useLocalApi();
  // Each act that shows answers reads the sequence again.
  const [shown, setShown] = useState(0);
  // The fields whose answers she showed on this page, which the comparison and the conversation
  // of those fields wait for too (D-782).
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set<string>());
  const loaded = useLoaded(
    () => readSequence(api, coordinator, sequence),
    `${sequence} ${String(shown)}`,
  );
  // Showing hidden answers adds to what she may compare, so the comparison is read again then.
  const compared = useLoaded(
    () => readComparisons(api, coordinator, walk.reading?.person),
    `${walk.reading?.person ?? ''} ${String(shown)}`,
  );
  const code = loaded.kind === 'ready' ? loaded.value.view.code : undefined;
  const bar = useMemo<ScreenBar | undefined>(
    () => (code === undefined ? undefined : { crumbs: [{ label: code }] }),
    [code],
  );
  useScreenBar(bar);
  if (loaded.kind !== 'ready') {
    return (
      <div className="sequences">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />} onClick={openList}>
          {SEQUENCE.back}
        </Button>
        <p role="status">{loaded.kind === 'failed' ? loaded.message : LIST.loading}</p>
      </div>
    );
  }
  const read = loaded.value;
  const { view } = read;
  const reader: Reader = {
    person: coordinator,
    isExpert: names.people.get(coordinator)?.roles.includes('expert') === true,
    holdsNow: mayStillAnswer(view.batches, read.batches, coordinator),
  };
  const { reading } = walk;
  const closed = new Set(
    view.fields
      .filter((field) => keptClosed(field, reader.isExpert, opened))
      .map((field) => field.field),
  );
  const comparisons = reading === undefined || compared.kind !== 'ready' ? [] : compared.value;
  const differing = view.fields
    .filter(
      (field) =>
        !closed.has(field.field) &&
        comparisons.some(
          (each) => each.differs && field.fields_of_a_sequence.includes(each.sequence_field),
        ),
    )
    .map((field) => (names.fields.get(field.field) ?? UNNAMED.field).toLocaleLowerCase('es'));
  return (
    <div className="sequences">
      <Header sequence={read} names={names} walk={walk} differing={differing} />
      {reading === undefined ? null : (
        <div className="seq-reading">
          <p>
            {PERSON.banner(names.people.get(reading.person)?.full_name ?? '', reading.differing)}
          </p>
          <Button variant={ButtonVariant.Soft} onClick={onStopReading}>
            {PERSON.leave}
          </Button>
        </div>
      )}
      <div className="seq-columns">
        <div className="seq-column">
          <MediaCard sequence={read} />
          <div className="seq-pairs-row">
            <DeploymentCard view={view} names={names} />
            <ProposalsCard view={view} />
          </div>
        </div>
        <div className="seq-column">
          {reading === undefined || compared.kind !== 'ready' ? null : (
            <ComparisonCard
              view={view}
              names={names}
              person={reading.person}
              comparisons={compared.value}
              closed={closed}
            />
          )}
          {compared.kind === 'failed' ? <p role="alert">{compared.message}</p> : null}
          <FieldsCard
            view={view}
            names={names}
            reader={reader}
            marked={walk.marked?.sequence === view.sequence ? walk.marked.field : undefined}
            closed={closed}
            onShown={(field) => {
              setOpened((before) => new Set([...before, field]));
              setShown((times) => times + 1);
            }}
          />
          <BatchesCard sequence={read} names={names} />
          <DoubtsCard view={view} names={names} reader={reader} closed={closed} />
          <HistoryCard sequence={read} names={names} />
        </div>
      </div>
    </div>
  );
}
