/**
 * The assignments of one batch. From those at work she replaces or cancels a person, and from the
 * Complete ones she discards a person's answers. A held batch goes back on the offer from here too
 * (UC-07 V1, V2, V5, V8, V9 and E8).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { failureText } from '../batches/calls.ts';
import type { BatchRow } from '../batches/follow-view.ts';
import { roomWords, sizeWords } from '../take-a-batch/take-flow.ts';
import { type Act, type ActedAssignment, PersonActDialog } from './PersonActDialog.tsx';
import { actFailureText, type Person, readAtWork, readPeople } from './reads.ts';
import { ASSIGN, PEOPLE, STATES } from './texts.ts';
import { dayWord } from './view.ts';
import './assign.css';

type Schemas = components['schemas'];

interface Holdings {
  /** The assignments Issued or Being worked. */
  readonly assignments: readonly Schemas['AssignmentSummary'][];
  /** The Complete assignments whose answers she can discard. */
  readonly complete: readonly Schemas['AssignmentRow'][];
  readonly figures: Schemas['BatchToDistribute'];
  readonly openFieldCount: number;
  readonly shortfalls: readonly Schemas['MediaShortfall'][];
  readonly people: ReadonlyMap<string, Person>;
}

async function readHoldings(
  api: LocalApi,
  coordinator: PersonId,
  batch: string,
): Promise<Loaded<Holdings>> {
  const figures = await api.call('/annotation/get_batch_to_distribute', { coordinator, batch });
  if (figures.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(figures) };
  }
  const [atWork, complete, open, shortfalls, people] = await Promise.all([
    readAtWork(api, coordinator, figures.answer.holders),
    api.call('/annotation/list_assignments', {
      coordinator,
      filter: { batch, person: null, state: 'Complete', period: null, read_by: 'Batch' },
    }),
    api.call('/annotation/list_batches_with_open_fields', { coordinator }),
    api.call('/media/list_media_shortfalls', { coordinator }),
    readPeople(api, coordinator),
  ]);
  if (atWork.kind !== 'ready') {
    return atWork;
  }
  // Without this read, the list would leave out who has finished without saying so.
  if (complete.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(complete) };
  }
  return {
    kind: 'ready',
    value: {
      assignments: atWork.value.filter((each) => each.batch === batch),
      // No batch asks the fields of an escalation, and the core discards only fields that a batch
      // asks (P3 of discard_assignment_answers).
      complete: complete.answer.filter((each) => each.kind !== 'escalation'),
      figures: figures.answer,
      openFieldCount:
        open.outcome === CallOutcome.Done
          ? (open.answer.find((each) => each.batch === batch)?.open_fields.length ?? 0)
          : 0,
      shortfalls:
        shortfalls.outcome === CallOutcome.Done
          ? shortfalls.answer.filter((each) => each.batch === batch)
          : [],
      people,
    },
  };
}

/** What the dialog takes. */
export interface PeopleDialogProps {
  readonly coordinator: PersonId;
  readonly row: BatchRow;
  readonly onClose: () => void;
  /** The row's menu button, which gets the focus back when the dialog closes. */
  readonly opener: HTMLElement | null;
  /** Reads the list of batches again, after an act changed who holds one. */
  readonly onChanged: () => void;
  /** The assignment to replace at once, which the band of a silent assignment names. */
  readonly replacing?: ActedAssignment | undefined;
}

interface Chosen {
  readonly act: Act;
  readonly assignment: ActedAssignment;
}

/**
 * Draws the dialog, or the dialog of the act she chose.
 *
 * @param props - The coordinator, the batch's row, the dismissal, the opener, the news of a change
 *   and the replacement to open first.
 * @returns The open dialog.
 */
export function PeopleDialog({
  coordinator,
  row,
  onClose,
  opener,
  onChanged,
  replacing,
}: PeopleDialogProps): ReactNode {
  const api = useLocalApi();
  const [chosen, setChosen] = useState<Chosen | undefined>(
    replacing === undefined ? undefined : { act: 'replace', assignment: replacing },
  );
  const [revision, setRevision] = useState(0);
  const [released, setReleased] = useState(false);
  // The act that PACHA last saved, whose effect the list shows only once its record arrives.
  const [recorded, setRecorded] = useState<Act>();
  const [releasing, setReleasing] = useState(false);
  const [failure, setFailure] = useState<string>();
  const { batch, code } = row.summary;
  const read = useLoaded(
    () => readHoldings(api, coordinator, batch),
    `${batch} ${String(revision)}`,
  );
  const changed = (): void => {
    setRevision(revision + 1);
    onChanged();
  };
  const holdings = read.kind === 'ready' ? read.value : undefined;
  const nameOf = (person: string): string =>
    holdings?.people.get(person)?.full_name ?? person.slice(0, 8);

  if (chosen !== undefined && holdings !== undefined) {
    return (
      <PersonActDialog
        coordinator={coordinator}
        batch={row.summary}
        act={chosen.act}
        assignment={chosen.assignment}
        people={holdings.people}
        holders={holdings.figures.holders}
        onBack={() => {
          setChosen(undefined);
        }}
        onDone={() => {
          setChosen(undefined);
          // The act counts when its record arrives, so the list may still show the old
          // assignment (D-370).
          setRecorded(chosen.act);
          changed();
        }}
      />
    );
  }

  const release = async (): Promise<undefined> => {
    setReleasing(true);
    setFailure(undefined);
    const done = await api.call('/annotation/release_batch', {
      coordinator,
      batch,
    });
    setReleasing(false);
    if (done.outcome !== CallOutcome.Done) {
      setFailure(actFailureText(done));
      return;
    }
    setReleased(true);
    changed();
  };

  const actButton = (
    act: Act,
    assignment: ActedAssignment,
    text: string,
    label: string,
  ): ReactNode => (
    <Button
      variant={ButtonVariant.Soft}
      aria-label={label}
      onClick={() => {
        setChosen({ act, assignment });
      }}
    >
      {text}
    </Button>
  );

  return (
    <FrameDialog
      onClose={onClose}
      title={PEOPLE.title(code)}
      description={PEOPLE.description}
      width="table"
      opener={opener}
    >
      <div className="assign-body">
        {read.kind === 'failed' ? (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {read.message}
          </Banner>
        ) : null}
        {recorded === undefined ? null : (
          <Banner tone={BannerTone.Success} icon={<Glyph name="check" />}>
            {recorded === 'discard' ? PEOPLE.discardRecorded : PEOPLE.recorded}
          </Banner>
        )}
        {holdings === undefined ? null : (
          <>
            {holdings.figures.held_off === null ? (
              released ? (
                <Banner tone={BannerTone.Success} icon={<Glyph name="check" />}>
                  {PEOPLE.released}
                </Banner>
              ) : null
            ) : (
              <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
                <div className="assign-release">
                  <span>
                    {released ? `${PEOPLE.stillHeld} ` : ''}
                    {ASSIGN.heldOff(
                      nameOf(holdings.figures.held_off.person),
                      holdings.figures.held_off.note,
                    )}
                  </span>
                  <Button
                    variant={ButtonVariant.Soft}
                    disabled={releasing}
                    onClick={() => {
                      void release();
                    }}
                  >
                    {PEOPLE.release}
                  </Button>
                </div>
              </Banner>
            )}
            {holdings.openFieldCount > 0 ? (
              <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
                {ASSIGN.openFields(holdings.openFieldCount)}
              </Banner>
            ) : null}
            {holdings.shortfalls.map((each) => (
              <Banner key={each.person} tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
                {PEOPLE.shortfall(
                  nameOf(each.person),
                  each.sequences_waiting,
                  sizeWords(each.room_needed),
                  roomWords(each.room_free_above_floor),
                )}
              </Banner>
            ))}
            {holdings.assignments.length + holdings.complete.length === 0 ? (
              <p>{PEOPLE.none}</p>
            ) : null}
            <ul className="assign-holdings">
              {holdings.assignments.map((assignment) => {
                const name = nameOf(assignment.holder ?? '');
                const silent = holdings.figures.silent_assignments.find(
                  (each) => each.assignment === assignment.assignment,
                );
                return (
                  <li key={assignment.assignment}>
                    <span className="assign-holdings__who">
                      <strong>{name}</strong>
                      <span>
                        {STATES[assignment.state]}
                        {assignment.sequences_left === null
                          ? ''
                          : ` · ${PEOPLE.left(assignment.sequences_left)}`}
                        {silent === undefined ? '' : ` · ${PEOPLE.silent(dayWord(silent.since))}`}
                      </span>
                    </span>
                    <span className="assign-holdings__acts">
                      {actButton('replace', assignment, PEOPLE.replaceShort, PEOPLE.replace(name))}
                      {actButton('cancel', assignment, PEOPLE.cancelShort, PEOPLE.cancel(name))}
                    </span>
                  </li>
                );
              })}
              {holdings.complete.map((each) => (
                <li key={each.assignment}>
                  <span className="assign-holdings__who">
                    <strong>{each.person}</strong>
                    <span>{STATES[each.state]}</span>
                  </span>
                  <span className="assign-holdings__acts">
                    {actButton('discard', each, PEOPLE.discardShort, PEOPLE.discard(each.person))}
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
        {failure === undefined ? null : (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {failure}
          </Banner>
        )}
        <div className="assign-actions">
          <Button variant={ButtonVariant.Soft} onClick={onClose}>
            {PEOPLE.close}
          </Button>
        </div>
      </div>
    </FrameDialog>
  );
}
