/**
 * The screen «Secuencias» (UC-52): the coordinator lists, filters and opens the sequences, the
 * imports and the review queue. Nothing changes from here, except when she shows on purpose the
 * answers that PACHA hides.
 */

import { type ReactNode, useState } from 'react';

import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { useAddressedSequence } from '../conversation/address.ts';
import { openList, openSequence } from './address.ts';
import { type Names, readNames, readPersonAnswers } from './calls.ts';
import { ListPage } from './ListPage.tsx';
import { SequencePage, type Walk } from './SequencePage.tsx';
import { LIST, PERSON } from './texts.ts';
import { EMPTY_QUERY, type Query } from './view.ts';
import type { Tab } from './ViewTabs.tsx';
import './sequences.css';

/** The screen for the person who uses PACHA, with the current time for the queue's dates. */
export function SequencesScreen(): ReactNode {
  return <Sequences coordinator={useCurrentPerson()} />;
}

// The latest survey by the start of its period, which is the one she works on.
function latestSurvey(names: Names): string | undefined {
  return [...names.surveys].sort((a, b) => b.period.start.localeCompare(a.period.start))[0]?.survey;
}

function Consulting({
  coordinator,
  names,
  now,
}: {
  readonly coordinator: PersonId;
  readonly names: Names;
  readonly now: number;
}): ReactNode {
  const api = useLocalApi();
  const [tab, setTab] = useState<Tab>('all');
  const [query, setQuery] = useState<Query>({ ...EMPTY_QUERY, survey: latestSurvey(names) });
  const [walk, setWalk] = useState<Walk>({ order: [] });
  const [failure, setFailure] = useState<string>();
  const sequence = useAddressedSequence();

  const readPerson = async (person: string): Promise<void> => {
    const read = await readPersonAnswers(api, coordinator, person, query);
    if (read.kind !== 'ready') {
      setFailure(read.kind === 'failed' ? read.message : undefined);
      return;
    }
    const { order, differing } = read.value;
    const first = order[0];
    setFailure(first === undefined ? PERSON.empty : undefined);
    if (first !== undefined) {
      setWalk({ order, reading: { person, differing } });
      openSequence(first);
    }
  };

  if (sequence !== undefined) {
    return (
      <SequencePage
        key={sequence}
        coordinator={coordinator}
        sequence={sequence}
        names={names}
        walk={walk}
        onStopReading={() => {
          setWalk({ order: [] });
          openList();
        }}
      />
    );
  }
  return (
    <>
      {failure === undefined ? null : (
        <p className="seq-warning" role="alert">
          {failure}
        </p>
      )}
      <ListPage
        coordinator={coordinator}
        names={names}
        query={query}
        tab={tab}
        now={now}
        onTab={setTab}
        onQuery={(next) => {
          setFailure(undefined);
          setQuery(next);
        }}
        onOpen={setWalk}
        onReadPerson={(person) => {
          void readPerson(person);
        }}
      />
    </>
  );
}

function Named({
  coordinator,
  now,
}: {
  readonly coordinator: PersonId;
  readonly now: number;
}): ReactNode {
  const api = useLocalApi();
  const names = useLoaded(() => readNames(api, coordinator), coordinator);
  if (names.kind !== 'ready') {
    return (
      <div className="sequences">
        <PageHeader title={LIST.title} />
        <p role="status">{names.kind === 'failed' ? names.message : LIST.loading}</p>
      </div>
    );
  }
  if (names.value.surveys.length === 0) {
    return (
      <div className="sequences">
        <PageHeader title={LIST.title} description={LIST.noSurvey} />
      </div>
    );
  }
  return <Consulting coordinator={coordinator} names={names.value} now={now} />;
}

/**
 * Draws the screen.
 *
 * @param props - The coordinator, or undefined while nobody has signed in, and the time the
 *   review queue counts back from, which tests fix.
 * @returns The screen.
 */
export function Sequences({
  coordinator,
  now,
}: {
  readonly coordinator: PersonId | undefined;
  readonly now?: number | undefined;
}): ReactNode {
  const [opened] = useState(() => now ?? Date.now());
  if (coordinator === undefined) {
    return (
      <div className="sequences">
        <PageHeader title={LIST.title} description={LIST.signIn} />
      </div>
    );
  }
  return <Named coordinator={coordinator} now={opened} />;
}
