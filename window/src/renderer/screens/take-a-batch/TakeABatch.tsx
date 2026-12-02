/**
 * The screen «Elige tu próximo lote» (UC-01 main flow, V3, E1 to E9): the person sees the batches
 * she can take with the one PACHA recommends, takes one and sees her new assignment, from which
 * she starts to annotate. A person who already holds a batch goes to it from the dialog of E1.
 *
 * The screen keeps one stage at a time. Each exception of the use case ends in a stage or a
 * banner of its own, and the person never has to guess whether her take counted: while the cloud
 * store has not confirmed it, the screen says so and reads again by itself (E9).
 */

import { type ReactNode, useEffect, useEffectEvent, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useCurrentPerson, type PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant, ChipButton, ChipTone } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { ProgressBar, ProgressTone } from '../../components/ProgressBar.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { FilterChips, OfferList } from './OfferList.tsx';
import { OfferDetail } from './OfferDetail.tsx';
import { DialogTile, TakeDialog } from './TakeDialog.tsx';
import { TakenBatch } from './TakenBatch.tsx';
import {
  NO_NAMES,
  type Names,
  Problem,
  problemOf,
  readNames,
  readOffers,
  readTake,
} from './reading.ts';
import {
  type BatchFilter,
  type BatchOffer,
  type ChipCounts,
  selectedOf,
  sizeWords,
} from './take-flow.ts';
import {
  anotherTakeText,
  EXCEPTIONS,
  filterRule,
  leftOfferText,
  LOADING,
  nothingLeftText,
  openText,
  PAGE_TITLE,
  PROBLEM_TEXTS,
  roomCaption,
  roomChip,
  roomNoneText,
  roomSomeText,
  subtitle,
  waitingText,
} from './texts.ts';
import './take-a-batch.css';

type Schemas = components['schemas'];

/** How long the screen waits after a take before it reads the cloud store again (UC-01 main.4). */
export const SETTLE_MS = 3_000;

/** How long the screen waits between two reads while the cloud store has not confirmed (E9). */
export const RETRY_MS = 10_000;

/** The batches on offer, with what the screen shows of them. */
interface Offering {
  readonly kind: 'offering';
  readonly offers: readonly BatchOffer[];
  readonly counts: ChipCounts | undefined;
  readonly filter: BatchFilter;
  readonly chosen: string | undefined;
  readonly names: Names;
  /** A banner above the list: an exception that returned the person to step 1, or a failed take. */
  readonly notice: string | undefined;
  /** E5: the batch that did not fit and the room that its check found. */
  readonly roomDialog:
    { readonly offer: BatchOffer; readonly room: Schemas['RoomCheck'] } | undefined;
  /** Whether a take is under way. */
  readonly busy: boolean;
}

type Stage =
  | { readonly kind: 'loading' }
  | Offering
  | {
      readonly kind: 'open';
      readonly assignment: Schemas['AssignmentSummary'] | undefined;
      readonly dialog: boolean;
    }
  | { readonly kind: 'problem'; readonly problem: Problem }
  | { readonly kind: 'waiting'; readonly offer: BatchOffer }
  | {
      readonly kind: 'taken';
      readonly offer: BatchOffer;
      readonly assignment: Schemas['AssignmentSummary'] | undefined;
    };

// The stage that moves the focus to the heading, or none when the focus stays where it is: the list
// keeps it on the control the person used, and the dialog of an open assignment takes it first.
function focusOf(stage: Stage): string | undefined {
  switch (stage.kind) {
    case 'loading':
    case 'offering':
      return undefined;
    case 'open':
      return stage.dialog ? undefined : 'open';
    default:
      return stage.kind;
  }
}

function pause(milliseconds: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, milliseconds);
  });
}

/** What the screen takes besides the core. */
export interface TakeABatchProps {
  /** How long to wait after a take before reading the cloud store again; tests give 0. */
  readonly settleMs?: number;
  /** How long to wait between two reads while the take is unconfirmed; tests give 0. */
  readonly retryMs?: number;
  /**
   * Called with her assignment when the person starts to annotate: «Empezar a anotar» on her new
   * assignment, and «Ir a mi lote» on the batch that she already holds (E1). Both show only when
   * a screen of UC-02 can start the work, so none shows while the window has none, and not while
   * the core could not read the assignment to start it on.
   */
  readonly onStart?: ((assignment: Schemas['AssignmentSummary']) => void) | undefined;
}

/**
 * Draws the screen for the person who uses PACHA on this computer.
 *
 * @param props - The waits and the optional start handler.
 * @returns The screen, or the empty state that asks who the person is.
 */
export function TakeABatch(props: TakeABatchProps): ReactNode {
  const person = useCurrentPerson();
  if (person === undefined) {
    return (
      <div className="take-screen">
        <PageHeader title={PAGE_TITLE} />
        <EmptyState icon={<Glyph name="user" />} title={EXCEPTIONS.noPersonTitle} headingLevel={2}>
          {EXCEPTIONS.noPersonText}
        </EmptyState>
      </div>
    );
  }
  return <TakeFlow person={person} {...props} />;
}

interface TakeFlowProps extends TakeABatchProps {
  readonly person: PersonId;
}

function TakeFlow({
  person,
  settleMs = SETTLE_MS,
  retryMs = RETRY_MS,
  onStart,
}: TakeFlowProps): ReactNode {
  const api = useLocalApi();
  const [stage, setStage] = useState<Stage>({ kind: 'loading' });
  const [rooms, setRooms] = useState<ReadonlyMap<string, Schemas['RoomCheck']>>(new Map());
  const screen = useRef<HTMLDivElement>(null);
  // The names and the filter are read by calls that end after a render, so they live outside the
  // state, where each call reads the latest value.
  const known = useRef<Names>(NO_NAMES);
  const filterNow = useRef<BatchFilter>('All');
  const latest = useRef(0);

  // Reads the offers under a filter and shows them, or the stage that the reading names. A read
  // that ends after a newer one began is dropped, so a slow answer never replaces a newer one.
  async function show(filter: BatchFilter, notice?: string, chosen?: string): Promise<void> {
    latest.current += 1;
    const mine = latest.current;
    filterNow.current = filter;
    const reading = await readOffers(api, person, filter);
    if (reading.kind === 'offers') {
      known.current = await readNames(api, person, reading.offers, known.current);
    }
    if (mine !== latest.current) {
      return;
    }
    switch (reading.kind) {
      case 'offers':
        setStage({
          kind: 'offering',
          offers: reading.offers,
          counts: reading.counts,
          filter,
          chosen,
          names: known.current,
          notice,
          roomDialog: undefined,
          busy: false,
        });
        return;
      case 'open':
        setStage({ kind: 'open', assignment: reading.assignment, dialog: true });
        return;
      case 'problem':
        setStage({ kind: 'problem', problem: reading.problem });
    }
  }

  const start = useEffectEvent(() => show('All'));
  useEffect(() => {
    void start();
  }, []);

  // The room above the floor of the chosen batch fills its pane and the chip. Each choice of a
  // batch reads its room again, because free space changes as media arrive and leave. `rooms`
  // keeps the last answer per batch, so a batch chosen again shows it until the new read replaces
  // it; a new list that keeps the same batch chosen reads nothing.
  const chosen = stage.kind === 'offering' ? selectedOf(stage.offers, stage.chosen) : undefined;
  const chosenBatch = chosen?.batch;
  useEffect(() => {
    if (chosenBatch === undefined) {
      return undefined;
    }
    let current = true;
    void api
      .call('/annotation/get_room_check', { annotator: person, batch: chosenBatch })
      .then((read) => {
        if (current && read.outcome === CallOutcome.Done) {
          setRooms((before) => new Map(before).set(chosenBatch, read.answer));
        }
      });
    return () => {
      current = false;
    };
  }, [api, person, chosenBatch]);

  // Each stage that replaces the page moves the focus to the heading, so a screen reader
  // announces where the person stands (WCAG 2.2, criterion 2.4.3; D-1106). The dialog of an open
  // assignment takes the focus first, and the heading takes it back when the dialog closes.
  const headingFocus = focusOf(stage);
  useEffect(() => {
    const heading = screen.current?.querySelector('h1');
    if (headingFocus !== undefined && heading !== null && heading !== undefined) {
      heading.tabIndex = -1;
      heading.focus();
    }
  }, [headingFocus]);

  async function settle(offer: BatchOffer): Promise<void> {
    const read = await readTake(api, person, offer.batch);
    switch (read.kind) {
      case 'counted':
        setStage({ kind: 'taken', offer, assignment: read.assignment });
        return;
      case 'another':
        await show(filterNow.current, anotherTakeText(offer.code));
        return;
      case 'waiting':
        // A new stage object each time, so the effect below sets the next read.
        setStage({ kind: 'waiting', offer });
    }
  }

  // While the cloud store has not confirmed the take, the screen reads again every few seconds.
  const recheck = useEffectEvent(settle);
  useEffect(() => {
    if (stage.kind !== 'waiting') {
      return undefined;
    }
    const { offer } = stage;
    const timer = setTimeout(() => {
      void recheck(offer);
    }, retryMs);
    return () => {
      clearTimeout(timer);
    };
  }, [stage, retryMs]);

  function setBusy(busy: boolean, notice?: string): void {
    setStage((before) => (before.kind === 'offering' ? { ...before, busy, notice } : before));
  }

  async function take(offer: BatchOffer): Promise<void> {
    setBusy(true);
    const result = await api.call('/annotation/take_batch', { holder: person, batch: offer.batch });
    if (result.outcome === CallOutcome.Done) {
      await pause(settleMs);
      await settle(offer);
      return;
    }
    if (result.outcome === CallOutcome.Refused && result.refusal.status === 404) {
      await show(filterNow.current, leftOfferText(offer.code));
      return;
    }
    if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
      switch (result.refusal.body.exception) {
        case 'BatchNothingLeftForHolder':
          await show(filterNow.current, nothingLeftText(offer.code));
          return;
        case 'BatchNoLongerOnOffer':
          await show(filterNow.current, leftOfferText(offer.code));
          return;
        case 'HolderMayNotTake':
          setStage({ kind: 'problem', problem: Problem.Role });
          return;
        case 'NoRoomForBatchMedia': {
          const room = await api.call('/annotation/get_room_check', {
            annotator: person,
            batch: offer.batch,
          });
          if (room.outcome === CallOutcome.Done) {
            setStage((before) =>
              before.kind === 'offering'
                ? { ...before, busy: false, roomDialog: { offer, room: room.answer } }
                : before,
            );
            return;
          }
          const problem = PROBLEM_TEXTS[problemOf(room)];
          setBusy(false, `${problem.title}. ${problem.text}`);
          return;
        }
      }
    }
    const problem = PROBLEM_TEXTS[problemOf(result)];
    setBusy(false, `${problem.title}. ${problem.text}`);
  }

  return (
    <div className="take-screen" ref={screen}>
      <StageView
        person={person}
        stage={stage}
        rooms={rooms}
        onFilter={(filter) => {
          void show(filter, undefined, stage.kind === 'offering' ? stage.chosen : undefined);
        }}
        onChoose={(batch) => {
          setStage((before) =>
            before.kind === 'offering' ? { ...before, chosen: batch } : before,
          );
        }}
        onTake={(offer) => {
          void take(offer);
        }}
        onDismiss={() => {
          setStage((before) =>
            before.kind === 'offering' ? { ...before, notice: undefined } : before,
          );
        }}
        onCloseRoom={() => {
          setStage((before) =>
            before.kind === 'offering' ? { ...before, roomDialog: undefined } : before,
          );
        }}
        onCloseOpen={() => {
          setStage((before) => (before.kind === 'open' ? { ...before, dialog: false } : before));
        }}
        onReload={() => {
          void show(filterNow.current);
        }}
        onCheckNow={(offer) => {
          void settle(offer);
        }}
        onStart={onStart}
      />
    </div>
  );
}

interface StageViewProps {
  readonly person: PersonId;
  readonly stage: Stage;
  readonly rooms: ReadonlyMap<string, Schemas['RoomCheck']>;
  readonly onFilter: (filter: BatchFilter) => void;
  readonly onChoose: (batch: string) => void;
  readonly onTake: (offer: BatchOffer) => void;
  readonly onDismiss: () => void;
  readonly onCloseRoom: () => void;
  readonly onCloseOpen: () => void;
  readonly onReload: () => void;
  readonly onCheckNow: (offer: BatchOffer) => void;
  readonly onStart: ((assignment: Schemas['AssignmentSummary']) => void) | undefined;
}

// Draws the page of the stage that the flow is in.
function StageView({
  person,
  stage,
  rooms,
  onFilter,
  onChoose,
  onTake,
  onDismiss,
  onCloseRoom,
  onCloseOpen,
  onReload,
  onCheckNow,
  onStart,
}: StageViewProps): ReactNode {
  switch (stage.kind) {
    case 'loading':
      return (
        <>
          <PageHeader title={PAGE_TITLE} />
          <p className="take-quiet" role="status">
            {LOADING}
          </p>
        </>
      );
    case 'offering':
      return (
        <OfferingView
          stage={stage}
          rooms={rooms}
          onFilter={onFilter}
          onChoose={onChoose}
          onTake={onTake}
          onDismiss={onDismiss}
          onCloseRoom={onCloseRoom}
        />
      );
    case 'open': {
      const { assignment } = stage;
      const text = openText(assignment?.sequences_left ?? null, assignment?.code ?? null);
      // The assignment is what «Ir a mi lote» opens, so the action waits for the core to read it.
      const goToMine =
        onStart === undefined || assignment === undefined
          ? undefined
          : () => {
              onStart(assignment);
            };
      return (
        <>
          <PageHeader title={PAGE_TITLE} />
          <EmptyState
            icon={<Glyph name="stack" />}
            title={EXCEPTIONS.openTitle}
            headingLevel={2}
            action={
              goToMine === undefined ? undefined : (
                <Button
                  variant={ButtonVariant.Primary}
                  icon={<Glyph name="arrow-right" />}
                  onClick={goToMine}
                >
                  {EXCEPTIONS.goToMine}
                </Button>
              )
            }
          >
            {text}
          </EmptyState>
          {stage.dialog ? (
            <TakeDialog
              tile={DialogTile.Amber}
              icon={<Glyph name="stack" />}
              title={EXCEPTIONS.openTitle}
              description={text}
              actionLabel={goToMine === undefined ? EXCEPTIONS.understood : EXCEPTIONS.goToMine}
              actionGlyph={goToMine === undefined ? 'check' : 'arrow-right'}
              onAction={goToMine ?? onCloseOpen}
              onClose={onCloseOpen}
            />
          ) : null}
        </>
      );
    }
    case 'problem': {
      const problem = PROBLEM_TEXTS[stage.problem];
      return (
        <>
          <PageHeader title={PAGE_TITLE} />
          <EmptyState
            icon={<Glyph name={stage.problem === Problem.Cloud ? 'wifi-slash' : 'warning'} />}
            title={problem.title}
            headingLevel={2}
            action={
              stage.problem === Problem.Role ? undefined : (
                <Button
                  variant={ButtonVariant.Primary}
                  icon={<Glyph name="arrows-clockwise" />}
                  onClick={onReload}
                >
                  {EXCEPTIONS.retry}
                </Button>
              )
            }
          >
            {problem.text}
          </EmptyState>
        </>
      );
    }
    case 'waiting':
      return (
        <>
          <PageHeader title={EXCEPTIONS.waitingTitle} />
          <p className="take-quiet" role="status">
            {waitingText(stage.offer.code)}
          </p>
          <div className="take-actions">
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrows-clockwise" />}
              onClick={() => {
                onCheckNow(stage.offer);
              }}
            >
              {EXCEPTIONS.checkNow}
            </Button>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-left" />}
              onClick={onReload}
            >
              {EXCEPTIONS.backToList}
            </Button>
          </div>
        </>
      );
    case 'taken':
      return (
        <TakenBatch
          person={person}
          offer={stage.offer}
          assignment={stage.assignment}
          onStart={onStart}
        />
      );
  }
}

interface OfferingViewProps {
  readonly stage: Offering;
  readonly rooms: ReadonlyMap<string, Schemas['RoomCheck']>;
  readonly onFilter: (filter: BatchFilter) => void;
  readonly onChoose: (batch: string) => void;
  readonly onTake: (offer: BatchOffer) => void;
  readonly onDismiss: () => void;
  readonly onCloseRoom: () => void;
}

// Draws the list and the detail of the batches on offer, with the banner and the dialog of E5.
function OfferingView({
  stage,
  rooms,
  onFilter,
  onChoose,
  onTake,
  onDismiss,
  onCloseRoom,
}: OfferingViewProps): ReactNode {
  const { offers, counts, filter, names, notice, roomDialog, busy } = stage;
  const chosen = selectedOf(offers, stage.chosen);
  const total = counts?.All ?? offers.length;
  const room = chosen === undefined ? undefined : rooms.get(chosen.batch);
  const none = offers.length === 0 && filter === 'All';
  return (
    <>
      <PageHeader title={PAGE_TITLE} {...(none ? {} : { description: subtitle(total) })} />
      {notice === undefined ? null : (
        <Notice
          kind={NoticeKind.Warning}
          icon={<Glyph name="warning" />}
          role="status"
          action={
            <ChipButton tone={ChipTone.Warning} onClick={onDismiss}>
              {EXCEPTIONS.understood}
            </ChipButton>
          }
        >
          {notice}
        </Notice>
      )}
      {none ? (
        <EmptyState icon={<Glyph name="stack" />} title={EXCEPTIONS.noneTitle} headingLevel={2}>
          {EXCEPTIONS.noneText}
        </EmptyState>
      ) : (
        <>
          <div className="take-filters">
            <FilterChips filter={filter} counts={counts} onFilter={onFilter} />
            {room === undefined ? null : (
              <span className="take-room-chip">
                <span className="take-room-chip__icon" aria-hidden="true">
                  <Glyph name="hard-drives" />
                </span>
                {roomChip(sizeWords(room.free_above_floor))}
              </span>
            )}
          </div>
          <p className="take-rule">{filterRule(offers.length, total)}</p>
          <div className="take-grid">
            <OfferList offers={offers} names={names} selected={chosen?.batch} onSelect={onChoose} />
            {chosen === undefined ? null : (
              <OfferDetail
                offer={chosen}
                names={names}
                room={room}
                busy={busy}
                onTake={() => {
                  onTake(chosen);
                }}
              />
            )}
          </div>
        </>
      )}
      {roomDialog === undefined ? null : (
        <RoomDialog room={roomDialog.room} onClose={onCloseRoom} />
      )}
    </>
  );
}

interface RoomDialogProps {
  readonly room: Schemas['RoomCheck'];
  readonly onClose: () => void;
}

// E5: how much room the batch needs, and how much the computer has above the 2 GB it keeps free.
function RoomDialog({ room, onClose }: RoomDialogProps): ReactNode {
  const needs = sizeWords(room.media_size);
  const free = sizeWords(room.free_above_floor);
  const text = room.free_above_floor > 0 ? roomSomeText(needs, free) : roomNoneText(needs);
  return (
    <TakeDialog
      tile={DialogTile.Red}
      icon={<Glyph name="hard-drives" />}
      title={EXCEPTIONS.roomTitle}
      description={text}
      actionLabel={EXCEPTIONS.understood}
      actionGlyph="check"
      onAction={onClose}
      onClose={onClose}
    >
      <div className="take-room">
        <ProgressBar
          label={EXCEPTIONS.roomBar}
          done={room.free_above_floor}
          total={Math.max(room.media_size, 1)}
          tone={ProgressTone.Error}
        />
        <p className="take-room__caption">{roomCaption(free, needs)}</p>
      </div>
    </TakeDialog>
  );
}
