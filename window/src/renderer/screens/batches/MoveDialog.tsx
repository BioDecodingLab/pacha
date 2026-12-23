/**
 * The dialog that moves sequences to another batch or splits them off (UC-06 V1.1, frame
 * 603:92891).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { useLoaded, type Loaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { failureText } from './calls.ts';
import {
  moveCrosses,
  NO_FILTERS,
  periodLabel,
  type PartitionRequest,
  type ProposedBatch,
  targetsFor,
  toggled,
} from './partition-view.ts';
import { MEDIUM_PROBLEMS, MONTHS, MOVE, TABLE } from './texts.ts';
import type { AdjustOutcome } from './use-partition.ts';

type Schemas = components['schemas'];

/** What the listing knows of one sequence. */
export type SequenceLine = Schemas['SequenceLine'];

/**
 * Reads the code, date, camera and proposal of the sequences of the request, by their
 * identifier.
 *
 * The proposal names sequences by identifier only, so the listing of UC-09 gives the words that
 * tell one from another. It applies the filter of day or night, which no other read gives per
 * sequence (UC-06 V1.1). When the read fails, the screen numbers the sequences instead.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param request - The request, whose level and period narrow the listing.
 * @param time - Day or night to list, or null for every sequence.
 * @returns The lines by sequence.
 */
export async function readLines(
  api: LocalApi,
  coordinator: PersonId,
  request: PartitionRequest,
  time: Schemas['DayOrNight'] | null,
): Promise<Loaded<ReadonlyMap<string, SequenceLine>>> {
  const { scope, period } = request;
  const listed = await api.call('/annotation/get_sequence_listing', {
    coordinator,
    order: 'CameraOrder',
    filters: {
      answered_by: null,
      batch: null,
      card: null,
      code: null,
      where: null,
      partition_filters: { ...NO_FILTERS, day_or_night: time },
    },
    scope: {
      surveys: scope.survey === null ? [] : [scope.survey],
      stations: scope.stations,
      deployments: scope.deployments,
      period_start: period?.start ?? null,
      period_end: period?.end ?? null,
      prioritised_set: scope.prioritised_set,
    },
  });
  if (listed.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(listed) };
  }
  return {
    kind: 'ready',
    value: new Map(listed.answer.lines.map((line) => [line.sequence, line])),
  };
}

type Listing = ReadonlyMap<string, SequenceLine>;

/** What the dialog knows of its sequences. */
interface Narrowed {
  readonly known: Listing;
  /** Those of day and those of night, or undefined when the core could not list either. */
  readonly times: { readonly day: Listing; readonly night: Listing } | undefined;
}

async function readNarrowed(
  api: LocalApi,
  coordinator: PersonId,
  request: PartitionRequest,
): Promise<Loaded<Narrowed>> {
  const [all, day, night] = await Promise.all([
    readLines(api, coordinator, request, null),
    readLines(api, coordinator, request, 'Day'),
    readLines(api, coordinator, request, 'Night'),
  ]);
  return {
    kind: 'ready',
    value: {
      known: all.kind === 'ready' ? all.value : new Map(),
      // A listing that failed would read as a batch with no sequence of that time.
      times:
        day.kind === 'ready' && night.kind === 'ready'
          ? { day: day.value, night: night.value }
          : undefined,
    },
  };
}

// The sequences that the list shows by the time of their capture.
const TimeChoice = { Every: 'every', Day: 'day', Night: 'night' } as const;
type TimeChoice = (typeof TimeChoice)[keyof typeof TimeChoice];

// The choice of the cameras that narrows nothing, beside the identifiers of the two cameras.
const EVERY_CAMERA = 'every';

/**
 * Words the day of a capture, such as «2 jun».
 *
 * @param at - The capture time.
 * @returns The day and the month.
 */
export function dayLabel(at: string): string {
  return `${String(Number(at.slice(8, 10)))} ${MONTHS[Number(at.slice(5, 7)) - 1] ?? ''}`;
}

/** What the list of unverified media shows. */
export function UnverifiedList({
  coordinator,
  request,
  unverified,
}: {
  readonly coordinator: PersonId;
  readonly request: PartitionRequest;
  readonly unverified: readonly Schemas['UnverifiedSequence'][];
}): ReactNode {
  const api = useLocalApi();
  const lines = useLoaded(
    () => readLines(api, coordinator, request, null),
    JSON.stringify(request),
  );
  const known = lines.kind === 'ready' ? lines.value : new Map<string, SequenceLine>();
  return (
    <ul className="unverified-list">
      {unverified.map((item, index) => (
        <li key={`${item.sequence}-${item.medium}`}>
          {`${known.get(item.sequence)?.code ?? MOVE.sequence(index)}: ${
            MEDIUM_PROBLEMS[item.problem]
          }`}
        </li>
      ))}
    </ul>
  );
}

/** What the dialog works on and the change it asks for. */
export interface MoveDialogProps {
  /** A move names a target; a split makes a new batch. */
  readonly split: boolean;
  readonly source: ProposedBatch;
  readonly batches: readonly ProposedBatch[];
  readonly coordinator: PersonId;
  readonly request: PartitionRequest;
  /** The identifiers of the cameras, which name the choice between two. */
  readonly cameras: ReadonlyMap<string, string>;
  readonly onClose: () => void;
  readonly onAdjust: (adjustment: Schemas['ProposalAdjustment']) => Promise<AdjustOutcome>;
}

/**
 * Draws the list of the source's sequences, the target and the warning of crossing days.
 *
 * @param props - The source batch, the other batches and the callbacks.
 * @returns The open dialog.
 */
export function MoveDialog(props: MoveDialogProps): ReactNode {
  const { split, source, batches, onClose } = props;
  const api = useLocalApi();
  const lines = useLoaded(() => readNarrowed(api, props.coordinator, props.request), source.key);
  const known: Listing = lines.kind === 'ready' ? lines.value.known : new Map();
  const times = lines.kind === 'ready' ? lines.value.times : undefined;
  const [time, setTime] = useState<TimeChoice>(TimeChoice.Every);
  const [camera, setCamera] = useState<string>(EVERY_CAMERA);
  const targets = targetsFor(batches, source);
  const [marked, setMarked] = useState<ReadonlySet<string>>(new Set());
  const [anchor, setAnchor] = useState<string>();
  const [target, setTarget] = useState(targets[0]?.key);
  // Set when the core held a move back for her warning.
  const [held, setHeld] = useState(false);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const order = source.sequences;
  const nameOf = (batch: ProposedBatch): string => TABLE.batch(batches.indexOf(batch));
  const reasons = batches
    .filter((batch) => batch.key !== source.key && !targets.includes(batch))
    .map((batch) => {
      if (batch.blind === source.blind) {
        return MOVE.leftOutFields(nameOf(batch));
      }
      return batch.blind ? MOVE.leftOutBlind(nameOf(batch)) : MOVE.leftOutSighted(nameOf(batch));
    });
  const chosenTarget = targets.find((batch) => batch.key === target);
  const days = new Map(
    [...known].map(([sequence, line]) => [sequence, line.captured_at.slice(0, 10)]),
  );
  const crosses =
    !split &&
    marked.size > 0 &&
    chosenTarget !== undefined &&
    (held || moveCrosses(source, chosenTarget, marked, days));
  const every = marked.size === order.length;
  const inDay = order.filter((sequence) => times?.day.has(sequence) === true);
  const inNight = order.filter((sequence) => times?.night.has(sequence) === true);
  const ofTime = { every: order, day: inDay, night: inNight }[time];
  const visible = ofTime.filter(
    (sequence) => camera === EVERY_CAMERA || known.get(sequence)?.camera === camera,
  );
  const shown = visible.filter((sequence) => marked.has(sequence)).length;
  const everyVisible = visible.length > 0 && shown === visible.length;
  const markVisible = (): void => {
    const next = new Set(marked);
    for (const sequence of visible) {
      if (everyVisible) {
        next.delete(sequence);
      } else {
        next.add(sequence);
      }
    }
    setMarked(next);
    setHeld(false);
  };
  const ready = marked.size > 0 && !every && (split || chosenTarget !== undefined) && !busy;
  const card = source.card_or_station ?? TABLE.noCard;
  const summary = MOVE.summary(card, periodLabel(source.period), order.length);

  const apply = async (): Promise<void> => {
    setBusy(true);
    setFailed(false);
    const outcome = await props.onAdjust({
      kind: split ? 'Split' : 'Move',
      batches: split || chosenTarget === undefined ? [source.key] : [source.key, chosenTarget.key],
      sequences: order.filter((sequence) => marked.has(sequence)),
      difficulty: null,
      warning_confirmed: crosses,
    });
    setBusy(false);
    if (outcome === 'changed') {
      onClose();
    } else if (outcome === 'unchanged') {
      setHeld(true);
    } else {
      setFailed(true);
    }
  };

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content className="dialog dialog--plain move-dialog">
            <div className="dialog__head">
              <span className="dialog__icon" aria-hidden="true">
                <Glyph name={split ? 'scissors' : 'shuffle'} />
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">
                  {split ? MOVE.splitTitle(nameOf(source)) : MOVE.moveTitle(nameOf(source))}
                </Dialog.Title>
                <Dialog.Description className="dialog__description">
                  {split ? MOVE.splitText(summary) : MOVE.moveText(summary)}
                </Dialog.Description>
              </div>
              <Dialog.Close className="dialog__close" aria-label={MOVE.close}>
                <Glyph name="close" />
              </Dialog.Close>
            </div>
            {times === undefined ? null : (
              <SegmentedControl
                label={MOVE.narrowTime}
                value={time}
                options={[
                  { value: TimeChoice.Every, label: MOVE.everyTime(order.length) },
                  { value: TimeChoice.Day, label: MOVE.byDay(inDay.length) },
                  { value: TimeChoice.Night, label: MOVE.byNight(inNight.length) },
                ]}
                onValueChange={setTime}
              />
            )}
            {source.cameras.length === 2 ? (
              <SegmentedControl
                label={MOVE.narrowCamera}
                value={camera}
                options={[
                  { value: EVERY_CAMERA, label: MOVE.everyCamera },
                  ...source.cameras.map((id) => ({
                    value: id,
                    label: MOVE.cameraName(props.cameras.get(id) ?? id.slice(0, 8)),
                  })),
                ]}
                onValueChange={setCamera}
              />
            ) : null}
            <div className="move-list">
              <div className="move-list__head">
                <label>
                  <input
                    type="checkbox"
                    checked={everyVisible}
                    ref={(box) => {
                      if (box !== null) {
                        box.indeterminate = shown > 0 && !everyVisible;
                      }
                    }}
                    onChange={markVisible}
                  />
                  {MOVE.all(visible.length)}
                </label>
                <span role="status">{MOVE.marked(marked.size)}</span>
              </div>
              <ul>
                {visible.map((sequence) => {
                  const index = order.indexOf(sequence);
                  const line = known.get(sequence);
                  const night = times?.night.has(sequence) === true;
                  const moment = times?.day.has(sequence) === true ? MOVE.day : undefined;
                  const when = night ? MOVE.night : moment;
                  const best = line?.best_proposal;
                  return (
                    <li key={sequence}>
                      <label>
                        <input
                          type="checkbox"
                          checked={marked.has(sequence)}
                          onChange={() => undefined}
                          onClick={(event) => {
                            setMarked(
                              toggled(
                                marked,
                                visible,
                                sequence,
                                event.shiftKey ? anchor : undefined,
                              ),
                            );
                            setAnchor(sequence);
                            setHeld(false);
                          }}
                        />
                        {when === undefined ? null : (
                          <span className="move-list__time" aria-hidden="true">
                            <Glyph name={night ? 'moon' : 'sun'} />
                          </span>
                        )}
                        <span className="proposal-stack">
                          <span className="data-cell__main">
                            {line?.code ?? MOVE.sequence(index)}
                          </span>
                          <span className="data-cell__sub">
                            {[line === undefined ? undefined : dayLabel(line.captured_at), when]
                              .filter(Boolean)
                              .join(' · ')}
                          </span>
                        </span>
                        <span className="move-list__proposal">
                          {best === null || best === undefined
                            ? MOVE.noProposal
                            : MOVE.proposal(
                                best.value,
                                best.confidence.toFixed(2).replace('.', ','),
                              )}
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            </div>
            <p className="phrase-help">
              <span>
                {MOVE.shiftHint} (<Glyph name="arrow-fat-up" />) {MOVE.shiftHintRest}
              </span>
            </p>
            {crosses ? (
              <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
                <strong>{MOVE.crossTitle}</strong>
                {MOVE.crossText(nameOf(source), nameOf(chosenTarget))}
              </Banner>
            ) : null}
            <p className="phrase-help">{MOVE.neverEmpty(nameOf(source))}</p>
            {split ? null : targets.length === 0 ? (
              <p role="alert">{MOVE.noTarget}</p>
            ) : (
              <>
                <SelectField
                  label={MOVE.to}
                  value={target}
                  options={targets.map((batch) => ({
                    value: batch.key,
                    label: MOVE.option(
                      nameOf(batch),
                      batch.card_or_station ?? TABLE.noCard,
                      periodLabel(batch.period),
                    ),
                  }))}
                  onValueChange={(value) => {
                    setTarget(value);
                    setHeld(false);
                  }}
                />
                <p className="phrase-help">{MOVE.onlyAlike(reasons)}</p>
              </>
            )}
            {failed ? <p role="alert">{MOVE.failed}</p> : null}
            <div className="move-dialog__actions">
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="arrow-left" />}
                onClick={onClose}
              >
                {MOVE.back}
              </Button>
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name={split ? 'scissors' : 'shuffle'} />}
                disabled={!ready}
                busy={busy}
                onClick={() => void apply()}
              >
                {split ? MOVE.split(marked.size) : MOVE.move(marked.size)}
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
