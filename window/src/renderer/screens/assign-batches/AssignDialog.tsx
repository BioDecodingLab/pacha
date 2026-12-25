/**
 * The dialog «Asignar personas», where she names people on the chosen batches and confirms
 * (frames 739:100936, 740:101253 and 740:101773; UC-07 main.1 to main.4, V3, V4).
 *
 * PACHA proposes no distribution, so every name starts unchecked (UC-07 main.2). The dialog
 * says who gets each batch before she confirms, which is the only confirmation (D-540).
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useLoaded } from '../../api/loaded.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { type BatchRow, daysOf, namesOf } from '../batches/follow-view.ts';
import { hourOf } from '../batches/locks.ts';
import { minutesOf } from '../batches/partition-view.ts';
import { listWords, TABLE } from '../batches/texts.ts';
import type { FollowData } from '../batches/use-follow.ts';
import { ROLE_NAMES } from '../people/texts.ts';
import { roomWords, sizeWords } from '../take-a-batch/take-flow.ts';
import {
  actFailureText,
  type Checks,
  type Distribution,
  readChecks,
  readDistribution,
} from './reads.ts';
import { ASSIGN, EXCLUDED, EXCLUSIONS, REFUSALS, STATES } from './texts.ts';
import {
  dayWord,
  isBadLimit,
  type Limits,
  type Named,
  namingsOf,
  needGroups,
  pairKey,
  unfinishable,
} from './view.ts';
import './assign.css';

type Schemas = components['schemas'];

/** What the dialog takes. */
export interface AssignDialogProps {
  readonly coordinator: PersonId;
  /** The batches she chose in the table. */
  readonly rows: readonly BatchRow[];
  readonly data: FollowData;
  /** Closes the dialog with the batches that PACHA gave out: none unless she confirmed. */
  readonly onClose: (givenOut: readonly string[]) => void;
}

interface Issued {
  readonly assignments: readonly Schemas['AssignmentSummary'][];
  /** Whether the core lists fewer assignments than she named, which arrive later. */
  readonly pending: boolean;
}

/**
 * Draws the dialog.
 *
 * @param props - The coordinator, the chosen batches, the names and the dismissal.
 * @returns The open dialog.
 */
export function AssignDialog({ coordinator, rows, data, onClose }: AssignDialogProps): ReactNode {
  const api = useLocalApi();
  const [named, setNamed] = useState<Named>({});
  const [limits, setLimits] = useState<Limits>({});
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();
  const [issued, setIssued] = useState<Issued>();
  // A ref, so that leaving while PACHA still lists the assignments gives these batches too.
  const givenOut = useRef<readonly string[]>([]);
  const close = (): void => {
    onClose(givenOut.current);
  };
  const batches = rows.map(({ summary }) => ({
    batch: summary.batch,
    kind: summary.kind,
    holders: summary.holders,
  }));
  const read = useLoaded(
    () => readDistribution(api, coordinator, batches),
    `${batches.map((each) => each.batch).join(' ')} ${String(attempt)}`,
  );
  const distribution = read.kind === 'ready' ? read.value : undefined;
  const namings = namingsOf(named, limits).filter(
    (naming) => !distribution?.excluded.has(naming.batch),
  );
  const key = JSON.stringify(namings);
  const checked = useLoaded(
    () =>
      readChecks(
        api,
        coordinator,
        namings,
        new Set(batches.filter((each) => each.kind === 'Review').map((each) => each.batch)),
      ),
    `${key} ${String(attempt)}`,
  );
  // useLoaded keeps the last answer while a new one loads, so only the answer of the namings on
  // the screen counts, or she could confirm people whom the core never checked.
  const checks = checked.kind === 'ready' && checked.value.key === key ? checked.value : undefined;
  const badLimit = namings.some((naming) =>
    naming.people.some((each) => isBadLimit(limits[pairKey(naming.batch, each.person)] ?? '')),
  );
  const ready = namings.length > 0 && checks?.refused.length === 0 && !badLimit;
  // The people whom each chosen batch would gain: a person whom the core refuses gets no
  // assignment, so that person counts neither as a receiver nor against the places (UC-07 E7).
  const receiving = namings
    .map((naming) => ({
      batch: naming.batch,
      people: naming.people
        .map((each) => each.person)
        .filter(
          (person) =>
            !checks?.refused.some((each) => each.batch === naming.batch && each.person === person),
        ),
    }))
    .filter((naming) => naming.people.length > 0);

  const confirm = async (): Promise<undefined> => {
    setBusy(true);
    setFailure(undefined);
    const done = await api.call('/annotation/assign_batch', {
      coordinator,
      namings,
    });
    if (done.outcome !== CallOutcome.Done) {
      setBusy(false);
      setFailure(actFailureText(done));
      setAttempt(attempt + 1);
      return;
    }
    givenOut.current = namings.map((naming) => naming.batch);
    const listed = await api.call('/annotation/list_issued_assignments', {
      coordinator,
      batches: namings.map((naming) => naming.batch),
    });
    const wanted = namings.flatMap((naming) =>
      naming.people.map((each) => pairKey(naming.batch, each.person)),
    );
    const found =
      listed.outcome === CallOutcome.Done
        ? listed.answer.filter((each) => wanted.includes(pairKey(each.batch, each.holder ?? '')))
        : [];
    setBusy(false);
    setIssued({ assignments: found, pending: found.length < wanted.length });
  };

  const toggle = (batch: string, person: string): void => {
    const before = named[batch] ?? [];
    setNamed({
      ...named,
      [batch]: before.includes(person)
        ? before.filter((each) => each !== person)
        : [...before, person],
    });
    setFailure(undefined);
  };

  // Both steps share one dialog, so that leaving either gives the focus back to «Asignar
  // personas».
  const frame = (content: ReactNode): ReactNode => (
    <FrameDialog
      onClose={close}
      title={issued === undefined ? ASSIGN.title : ASSIGN.issuedTitle}
      description={issued === undefined ? ASSIGN.description : ASSIGN.issuedNote}
      width={issued === undefined ? 'wide' : 'narrow'}
    >
      {content}
    </FrameDialog>
  );

  if (issued !== undefined) {
    return frame(<IssuedStep issued={issued} rows={rows} data={data} onClose={close} />);
  }
  return frame(
    <div className="assign-body">
      <span className="assign-level">
        <Badge tone={BadgeTone.Violet} icon={<Glyph name="stack" />}>
          {ASSIGN.level}
        </Badge>
      </span>
      {read.kind === 'loading' ? <p role="status">{ASSIGN.loading}</p> : null}
      {read.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {read.message}
        </Banner>
      ) : null}
      {distribution === undefined
        ? null
        : rows.map((row) => (
            <BatchSection
              key={row.summary.batch}
              row={row}
              data={data}
              distribution={distribution}
              checks={checks}
              named={named[row.summary.batch] ?? []}
              limits={limits}
              onToggle={(person) => {
                toggle(row.summary.batch, person);
              }}
              onLimit={(person, days) => {
                setLimits({
                  ...limits,
                  [pairKey(row.summary.batch, person)]: days,
                });
              }}
            />
          ))}
      {distribution === undefined ? null : (
        <section className="assign-before" aria-label={ASSIGN.beforeTitle}>
          <h3>{ASSIGN.beforeTitle}</h3>
          {receiving.length === 0 ? (
            <p>{ASSIGN.nobodyNamed}</p>
          ) : (
            <ul>
              {receiving.map((naming) => {
                const row = rows.find((each) => each.summary.batch === naming.batch);
                const review = row?.summary.kind === 'Review';
                const allowed = distribution.needs.get(naming.batch)?.more_people_allowed ?? 0;
                const more = allowed - naming.people.length;
                const offer =
                  row !== undefined && row.figures.held_off !== null
                    ? ASSIGN.staysHeld
                    : more > 0
                      ? ASSIGN.staysOnOffer(review, more)
                      : ASSIGN.leavesOffer(review);
                return (
                  <li key={naming.batch}>
                    {ASSIGN.beforeRow(
                      row?.summary.code ?? '',
                      namesOf(naming.people, data.people),
                      naming.people.length,
                      offer,
                    )}
                  </li>
                );
              })}
              <li>{ASSIGN.told}</li>
              <li>{ASSIGN.frozen}</li>
              <li>{ASSIGN.earlier}</li>
            </ul>
          )}
        </section>
      )}
      {checked.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {checked.message}
        </Banner>
      ) : null}
      {failure === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {failure}
        </Banner>
      )}
      <div className="assign-actions assign-actions--split">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={close}>
          {ASSIGN.abandon}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="check-circle" />}
          disabled={!ready || busy}
          onClick={() => {
            void confirm();
          }}
        >
          {ASSIGN.confirm}
        </Button>
      </div>
    </div>,
  );
}

// Step 4: the assignments that now exist, each with its batch, person and sequences.
function IssuedStep({
  issued,
  rows,
  data,
  onClose,
}: {
  readonly issued: Issued;
  readonly rows: readonly BatchRow[];
  readonly data: FollowData;
  readonly onClose: () => void;
}): ReactNode {
  const close = useRef<HTMLDivElement>(null);
  // The button that confirmed leaves with the first step, so the focus moves to this one.
  useEffect(() => {
    close.current?.querySelector('button')?.focus();
  }, []);
  return (
    <div className="assign-body">
      <ul className="assign-issued">
        {issued.assignments.map((each) => (
          <li key={each.assignment}>
            {ASSIGN.issuedRow(
              rows.find((row) => row.summary.batch === each.batch)?.summary.code ?? '',
              namesOf([each.holder ?? ''], data.people),
              ASSIGN.sequences(each.sequence_count ?? 0),
            )}
          </li>
        ))}
      </ul>
      {issued.pending ? (
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {ASSIGN.issuedPending}
        </Banner>
      ) : null}
      <div className="assign-actions" ref={close}>
        <Button variant={ButtonVariant.Soft} onClick={onClose}>
          {ASSIGN.close}
        </Button>
      </div>
    </div>
  );
}

// One batch of the distribution: its needs, the people with their load, and the warnings.
function BatchSection({
  row,
  data,
  distribution,
  checks,
  named,
  limits,
  onToggle,
  onLimit,
}: {
  readonly row: BatchRow;
  readonly data: FollowData;
  readonly distribution: Distribution;
  readonly checks: Checks | undefined;
  readonly named: readonly string[];
  readonly limits: Limits;
  readonly onToggle: (person: string) => void;
  readonly onLimit: (person: string, days: string) => void;
}): ReactNode {
  const { summary, figures } = row;
  const { batch, code } = summary;
  const excluded = distribution.excluded.get(batch);
  if (excluded !== undefined) {
    const { reason, changed_by: who, since } = excluded;
    // A lock lasts minutes, so its hour says how long ago; a deletion is told by its day.
    const when =
      since === null
        ? ''
        : reason === 'BatchBeingChanged'
          ? EXCLUDED.sinceHour(hourOf(since))
          : EXCLUDED.onDay(dayWord(since));
    return (
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
        {EXCLUDED.line(
          code,
          EXCLUSIONS[reason],
          who === null ? '' : (data.people.get(who) ?? ''),
          when,
        )}
      </Banner>
    );
  }
  const review = summary.kind === 'Review';
  // As the page of the created batches does: the group of a review batch, and words for a batch
  // whose sequences come from several cards or stations.
  const source = review
    ? (summary.species_group ?? data.surveys.get(summary.survey) ?? TABLE.noCard)
    : (summary.card_or_station ?? TABLE.noCard);
  const candidates = distribution.assignable.get(summary.kind) ?? null;
  const needs = distribution.needs.get(batch);
  const fieldNeeds = distribution.fieldNeeds.get(batch) ?? [];
  const groups = needGroups(fieldNeeds);
  const open = distribution.openFields.get(batch);
  const nameOf = (person: string): string => namesOf([person], data.people);
  const refusals = checks?.refused.filter((each) => each.batch === batch) ?? [];
  const finality = checks?.finality.get(batch) ?? [];
  // Those who would work the batch: every holder, and the people she names that the core admits.
  // A holder whom she names again still works the batch, although the core refuses that name (E3).
  const admitted = named.filter((person) => !refusals.some((each) => each.person === person));
  const working = [...new Set([...summary.holders, ...admitted])];
  const missing = unfinishable(fieldNeeds, working.length);
  // A field that not even everyone offered can make Final waits for another expert (D-941).
  const offered = (candidates ?? []).map((each) => each.person);
  const waiting = unfinishable(fieldNeeds, new Set([...summary.holders, ...offered]).size);
  return (
    <section className="assign-batch" aria-label={code}>
      <h3>
        {code} · {review ? ASSIGN.review : ASSIGN.annotation} · {source}
      </h3>
      <p>
        {ASSIGN.needs(
          needs?.answers_needed ?? summary.answers_still_needed,
          needs?.more_people_allowed ?? 0,
          minutesOf(figures.expected_minutes),
        )}
      </p>
      {summary.holders.length > 0 ? (
        <p>
          {ASSIGN.holders(
            listWords(
              summary.holders.map((holder) => {
                const state = distribution.holderStates.get(pairKey(batch, holder));
                return state === undefined
                  ? nameOf(holder)
                  : `${nameOf(holder)} (${STATES[state].toLowerCase()})`;
              }),
            ),
            summary.holders.length === 1,
          )}
        </p>
      ) : null}
      {figures.held_off === null ? null : (
        <p>{ASSIGN.heldOff(nameOf(figures.held_off.person), figures.held_off.note)}</p>
      )}
      {open === undefined ? null : <p>{ASSIGN.openFields(open.open_fields.length)}</p>}
      {groups.length > 0 ? (
        <ul className="assign-needs">
          {groups.map((group) => (
            <li key={group.answers}>{ASSIGN.needsFields(group.fields, group.answers)}</li>
          ))}
        </ul>
      ) : null}
      {candidates === null ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {ASSIGN.nobody}
        </Banner>
      ) : null}
      <fieldset className="assign-people">
        <legend className="visually-hidden">{ASSIGN.people(code)}</legend>
        {(candidates ?? []).map((candidate) => {
          const { person } = candidate;
          const isNamed = named.includes(person);
          const refusal = refusals.find((each) => each.person === person);
          const limit = candidate.time_limit === null ? undefined : daysOf(candidate.time_limit);
          const specialist = candidate.roles.includes('specialist');
          const details = [
            ASSIGN.load(candidate.open_load),
            ...(candidate.specialties.length > 0
              ? [ASSIGN.specialty(candidate.specialties.join(', '))]
              : []),
            ...(candidate.access_end === null
              ? []
              : [ASSIGN.accessEnd(dayWord(candidate.access_end))]),
            ...(limit === undefined ? [] : [ASSIGN.ownLimit(limit)]),
          ];
          const roles = candidate.roles.map((role) => ROLE_NAMES[role].toLowerCase()).join(', ');
          return (
            <div
              key={person}
              className={isNamed ? 'assign-person assign-person--named' : 'assign-person'}
            >
              <label>
                <input
                  type="checkbox"
                  checked={isNamed}
                  onChange={() => {
                    onToggle(person);
                  }}
                />
                <span>
                  <strong>{nameOf(person)}</strong> · {roles}
                </span>
              </label>
              <span className="assign-person__details">{details.join(' · ')}</span>
              {isNamed && review && specialist ? (
                <label className="assign-person__limit">
                  <span>{ASSIGN.limit(nameOf(person))}</span>
                  {/* A number field would give an empty text for «-», so the limit would pass
                      without its message. */}
                  <input
                    type="text"
                    inputMode="numeric"
                    value={limits[pairKey(batch, person)] ?? ''}
                    onChange={(event) => {
                      onLimit(person, event.target.value);
                    }}
                  />
                  <span className="assign-person__details">{ASSIGN.limitHint}</span>
                </label>
              ) : null}
              {isNamed && isBadLimit(limits[pairKey(batch, person)] ?? '') ? (
                <p className="assign-person__refusal" role="alert">
                  {ASSIGN.badLimit}
                </p>
              ) : null}
              {refusal === undefined ? null : (
                <p className="assign-person__refusal" role="alert">
                  {REFUSALS[refusal.reason](
                    nameOf(person),
                    data.fields.get(refusal.restricted_field ?? '') ?? '',
                    listWords(working.map(nameOf)),
                  )}
                </p>
              )}
            </div>
          );
        })}
      </fieldset>
      {review && named.length > 0 && missing > 0 ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          {ASSIGN.unfinishable(missing)}
          {waiting > 0 ? ` ${ASSIGN.noOtherExpert(waiting)}` : ''}
        </Banner>
      ) : null}
      {finality.length > 0 ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          {ASSIGN.finality(
            finality.length,
            finality.filter((each) => each.waits_on_coordinators_list).length,
          )}
        </Banner>
      ) : null}
      {checks?.room
        .filter((each) => each.batch === batch)
        .map((each) => (
          <Banner key={each.person} tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
            {ASSIGN.room(
              nameOf(each.person),
              roomWords(each.room_above_floor),
              sizeWords(each.media_size),
            )}
          </Banner>
        ))}
    </section>
  );
}
