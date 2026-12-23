/**
 * The screen «Elige tu próximo lote» (UC-01 main flow, V1, V3, E1 to E9): the person sees the
 * batches she can take with the one PACHA recommends, takes one and sees her new assignment, from
 * which she starts to work. A person who already holds a batch goes to it from the dialog of E1.
 * An annotator takes annotation batches; an expert takes review batches (V1), listed without a
 * recommendation or chips, and the take, the exceptions and the waits follow the same rules.
 *
 * The screen keeps one stage at a time. Each exception of the use case ends in a stage or a
 * banner of its own, and the person never has to guess whether her take counted: while the cloud
 * store has not confirmed it, the list stays under a banner that says so, and the screen reads
 * again by itself (E9).
 */

import { type ReactNode, useEffect, useEffectEvent, useMemo, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useCurrentPerson, type PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { ProgressBar, ProgressTone } from '../../components/ProgressBar.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { FilterChips, OfferList } from './OfferList.tsx';
import { OfferDetail } from './OfferDetail.tsx';
import { ReviewDetail, ReviewList } from './ReviewOffers.tsx';
import { DialogTile, TakeDialog } from './TakeDialog.tsx';
import { TakenBatch } from './TakenBatch.tsx';
import { TakenReview } from './TakenReview.tsx';
import {
  NO_NAMES,
  type Names,
  Problem,
  problemOf,
  readNames,
  readOffers,
  readReviewOffers,
  readTake,
} from './reading.ts';
import {
  type BatchFilter,
  type BatchOffer,
  type ChipCounts,
  type ReviewOffer,
  roomWords,
  selectedOf,
  selectedReview,
  type Shortage,
  shortageOf,
  sizeWords,
  type TakeKind,
  type TakeTarget,
  targetOfAnnotation,
  targetOfReview,
} from './take-flow.ts';
import {
  anotherTakeText,
  type BannerText,
  EXCEPTIONS,
  filteredLine,
  filterRule,
  leftOfferText,
  LOADING,
  nothingLeftText,
  openReviewText,
  openText,
  PAGE_TITLE,
  type Piece,
  plainBanner,
  PROBLEM_TEXTS,
  REVIEW,
  reviewSubtitle,
  roomBackText,
  roomCaption,
  roomChip,
  roomNoneText,
  roomSmallerText,
  subtitle,
  TRAIL_CRUMB,
  waitingText,
} from './texts.ts';
import './take-a-batch.css';

type Schemas = components['schemas'];

/** How long the screen waits after a take before it reads the cloud store again (UC-01 main.4). */
export const SETTLE_MS = 3_000;

/** How long the screen waits between two reads while the cloud store has not confirmed (E9). */
export const RETRY_MS = 10_000;

/** The annotation batches on offer, with the chips that filter them (UC-01 V3). */
interface AnnotationListing {
  readonly kind: 'annotation';
  readonly offers: readonly BatchOffer[];
  readonly counts: ChipCounts | undefined;
  readonly filter: BatchFilter;
}

/** The review batches on offer, those that nobody holds first (UC-01 V1.2). */
interface ReviewListing {
  readonly kind: 'review';
  readonly offers: readonly ReviewOffer[];
}

/** The batches on offer, with what the screen shows of them. */
interface Offering {
  readonly kind: 'offering';
  readonly listing: AnnotationListing | ReviewListing;
  readonly chosen: string | undefined;
  readonly names: Names;
  /** A banner above the list: an exception that returned the person to step 1, or a failed take. */
  readonly notice: BannerText | undefined;
  /** E5: the batch that did not fit and what the check of the room says the computer lacks. */
  readonly roomDialog: { readonly code: string; readonly shortage: Shortage } | undefined;
  /** Whether a take is under way. */
  readonly busy: boolean;
}

/** The batch that the person took, whose result the screen reads, with the offer it came from. */
type Taken =
  | { readonly kind: 'annotation'; readonly offer: BatchOffer }
  | { readonly kind: 'review'; readonly offer: ReviewOffer };

function targetOf(taken: Taken): TakeTarget {
  return taken.kind === 'annotation'
    ? targetOfAnnotation(taken.offer)
    : targetOfReview(taken.offer);
}

/**
 * A take that the cloud store has not confirmed (E9). Each read that finds it unconfirmed gives a
 * new object with one more read, which is what sets the next read.
 */
interface Waiting {
  readonly taken: Taken;
  readonly reads: number;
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
  | {
      readonly kind: 'taken';
      readonly offer: BatchOffer;
      readonly assignment: Schemas['AssignmentSummary'] | undefined;
    }
  | {
      readonly kind: 'taken-review';
      readonly offer: ReviewOffer;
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

// What `show` takes in place of a batch to keep the one she has chosen when the list arrives, so a
// row that she presses while the read runs stays chosen.
const HER_CHOICE: unique symbol = Symbol('her choice');

function chosenOn(stage: Stage): string | undefined {
  return stage.kind === 'offering' ? stage.chosen : undefined;
}

function titleOf(kind: TakeKind): string {
  return kind === 'review' ? REVIEW.title : PAGE_TITLE;
}

// The code of the batch that she took, which the trail adds after «Tomar un lote».
function takenCode(stage: Stage): string | undefined {
  switch (stage.kind) {
    case 'taken':
      return stage.offer.code;
    case 'taken-review':
      return targetOfReview(stage.offer).code;
    default:
      return undefined;
  }
}

// Frames 48:1817 and 48:2109 draw the trail «Anotar › Tomar un lote» on the list and add the
// batch's code on «Lote tomado». The route gives the first crumb, so the screen adds the rest.
function useTrail(code: string | undefined): void {
  const bar = useMemo(() => {
    const own = { label: TRAIL_CRUMB };
    return { crumbs: code === undefined ? [own] : [own, { label: code }] };
  }, [code]);
  useScreenBar(bar);
}

function pause(milliseconds: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, milliseconds);
  });
}

/** What the screen takes besides the core. */
export interface TakeABatchProps {
  /**
   * The kind of batch the person takes: an annotator takes annotation batches, and an expert
   * takes review batches (UC-01 V1). The row «Revisar» gives the review kind; the default is the
   * annotation kind.
   */
  readonly kind?: TakeKind;
  /** How long to wait after a take before reading the cloud store again; tests give 0. */
  readonly settleMs?: number;
  /** How long to wait between two reads while the take is unconfirmed; tests give 0. */
  readonly retryMs?: number;
  /**
   * Called with her assignment when the person starts to work: «Empezar a anotar» or «Empezar a
   * revisar» on her new assignment, and «Ir a mi lote» on the batch that she already holds (E1).
   * Each shows only when a screen of UC-02 or UC-16 can start the work, so none shows while the
   * window has none, and not while the core could not read the assignment to start it on.
   */
  readonly onStart?: ((assignment: Schemas['AssignmentSummary']) => void) | undefined;
  /**
   * Whether the title takes the focus once the list shows, because the control that held the
   * focus left with the screen before (WCAG 2.2, criterion 2.4.3).
   */
  readonly takeFocus?: boolean | undefined;
}

/**
 * Draws the screen for the person who uses PACHA on this computer.
 *
 * @param props - The kind of batch, the waits and the optional start handler.
 * @returns The screen, or the empty state that asks who the person is.
 */
export function TakeABatch(props: TakeABatchProps): ReactNode {
  const person = useCurrentPerson();
  if (person === undefined) {
    return (
      <div className="take-screen">
        <PageHeader title={titleOf(props.kind ?? 'annotation')} />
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
  kind = 'annotation',
  settleMs = SETTLE_MS,
  retryMs = RETRY_MS,
  onStart,
  takeFocus = false,
}: TakeFlowProps): ReactNode {
  const api = useLocalApi();
  const [stage, setStage] = useState<Stage>({ kind: 'loading' });
  const [rooms, setRooms] = useState<ReadonlyMap<string, Schemas['RoomCheck']>>(new Map());
  // E9 lives beside the stage, because the list stays on screen under its banner while the screen
  // waits, and a choice or a banner that changes the stage must not restart the wait.
  const [waiting, setWaiting] = useState<Waiting | undefined>(undefined);
  const screen = useRef<HTMLDivElement>(null);
  // The names and the filter are read by calls that end after a render, so they live outside the
  // state, where each call reads the latest value.
  const known = useRef<Names>(NO_NAMES);
  const filterNow = useRef<BatchFilter>('All');
  const latest = useRef(0);

  useTrail(takenCode(stage));

  // Reads the offers under a filter and shows them, or the stage that the reading names. A read
  // that ends after a newer one began is dropped, so a slow answer never replaces a newer one.
  // The review list has no filter, so the review kind ignores it.
  async function show(
    filter: BatchFilter,
    notice?: BannerText,
    chosen?: string | typeof HER_CHOICE,
  ): Promise<void> {
    latest.current += 1;
    const mine = latest.current;
    filterNow.current = filter;
    const reading =
      kind === 'review'
        ? await readReviewOffers(api, person)
        : await readOffers(api, person, filter);
    if (reading.kind === 'offers' || reading.kind === 'review-offers') {
      known.current = await readNames(api, person, reading.offers, known.current);
    }
    if (mine !== latest.current) {
      return;
    }
    switch (reading.kind) {
      case 'offers':
      case 'review-offers': {
        const listing: AnnotationListing | ReviewListing =
          reading.kind === 'offers'
            ? { kind: 'annotation', offers: reading.offers, counts: reading.counts, filter }
            : { kind: 'review', offers: reading.offers };
        setStage((before) => ({
          kind: 'offering',
          listing,
          chosen: chosen === HER_CHOICE ? chosenOn(before) : chosen,
          names: known.current,
          notice,
          roomDialog: undefined,
          busy: false,
        }));
        return;
      }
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
  // it; a new list that keeps the same batch chosen reads nothing. The review pane shows no room:
  // the dialog of E5 reads it when a take is refused.
  const chosen =
    stage.kind === 'offering' && stage.listing.kind === 'annotation'
      ? selectedOf(stage.listing.offers, stage.chosen)
      : undefined;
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
  // The list takes it too when it replaces a screen that she was using.
  const headingFocus =
    focusOf(stage) ?? (takeFocus && stage.kind === 'offering' ? stage.kind : undefined);
  useEffect(() => {
    const heading = screen.current?.querySelector('h1');
    if (headingFocus !== undefined && heading !== null && heading !== undefined) {
      heading.tabIndex = -1;
      heading.focus();
    }
  }, [headingFocus]);

  async function settle(taken: Taken): Promise<void> {
    const target = targetOf(taken);
    const read = await readTake(api, person, target.batch, taken.kind);
    switch (read.kind) {
      case 'counted':
        setStage(
          taken.kind === 'annotation'
            ? { kind: 'taken', offer: taken.offer, assignment: read.assignment }
            : { kind: 'taken-review', offer: taken.offer, assignment: read.assignment },
        );
        return;
      case 'another':
        setWaiting(undefined);
        await show(filterNow.current, anotherTakeText(target.code));
        return;
      case 'waiting':
        // A new object each time, so the effect below sets the next read.
        setWaiting((before) => ({ taken, reads: (before?.reads ?? 0) + 1 }));
    }
  }

  // While the cloud store has not confirmed the take, the screen reads again every few seconds.
  const recheck = useEffectEvent(settle);
  useEffect(() => {
    if (waiting === undefined) {
      return undefined;
    }
    const timer = setTimeout(() => {
      void recheck(waiting.taken);
    }, retryMs);
    return () => {
      clearTimeout(timer);
    };
  }, [waiting, retryMs]);

  function closeRoom(): void {
    setStage((before) =>
      before.kind === 'offering' ? { ...before, roomDialog: undefined } : before,
    );
  }

  function setBusy(busy: boolean, notice?: BannerText): void {
    setStage((before) => (before.kind === 'offering' ? { ...before, busy, notice } : before));
  }

  async function take(taken: Taken): Promise<void> {
    const target = targetOf(taken);
    setBusy(true);
    const result = await api.call('/annotation/take_batch', {
      holder: person,
      batch: target.batch,
    });
    if (result.outcome === CallOutcome.Done) {
      await pause(settleMs);
      await settle(taken);
      return;
    }
    if (result.outcome === CallOutcome.Refused && result.refusal.status === 404) {
      await show(filterNow.current, leftOfferText(target.code));
      return;
    }
    if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
      switch (result.refusal.body.exception) {
        case 'BatchNothingLeftForHolder':
          await show(filterNow.current, nothingLeftText(target.code));
          return;
        case 'BatchNoLongerOnOffer':
          await show(filterNow.current, leftOfferText(target.code));
          return;
        case 'HolderMayNotTake':
          setStage({ kind: 'problem', problem: Problem.Role });
          return;
        case 'NoRoomForBatchMedia': {
          const room = await api.call('/annotation/get_room_check', {
            annotator: person,
            batch: target.batch,
          });
          if (room.outcome === CallOutcome.Done) {
            // The chip and the pane show the room that the dialog states, not an older figure.
            setRooms((before) => new Map(before).set(target.batch, room.answer));
            const shortage = shortageOf(room.answer);
            if (shortage === undefined) {
              // Room came free between the refusal and this check, so no figure is short.
              await show(filterNow.current, roomBackText(target.code), target.batch);
              return;
            }
            setStage((before) =>
              before.kind === 'offering'
                ? { ...before, busy: false, roomDialog: { code: target.code, shortage } }
                : before,
            );
            return;
          }
          const problem = PROBLEM_TEXTS[problemOf(room)];
          setBusy(false, plainBanner(`${problem.title}. ${problem.text}`));
          return;
        }
      }
    }
    const problem = PROBLEM_TEXTS[problemOf(result)];
    setBusy(false, plainBanner(`${problem.title}. ${problem.text}`));
  }

  return (
    <div className="take-screen" ref={screen}>
      <StageView
        person={person}
        kind={kind}
        stage={stage}
        waiting={waiting}
        rooms={rooms}
        onFilter={(filter) => {
          void show(filter, undefined, HER_CHOICE);
        }}
        onChoose={(batch) => {
          setStage((before) =>
            before.kind === 'offering' ? { ...before, chosen: batch } : before,
          );
        }}
        onTake={(taken) => {
          void take(taken);
        }}
        onDismiss={() => {
          setStage((before) =>
            before.kind === 'offering' ? { ...before, notice: undefined } : before,
          );
        }}
        onCloseRoom={closeRoom}
        onSeeSmaller={() => {
          // Step 2 of E5 returns her to step 1, so the list is read again under her chip.
          closeRoom();
          void show(filterNow.current, undefined, HER_CHOICE);
        }}
        onCloseOpen={() => {
          setStage((before) => (before.kind === 'open' ? { ...before, dialog: false } : before));
        }}
        onReload={() => {
          void show(filterNow.current);
        }}
        onStart={onStart}
      />
    </div>
  );
}

interface StageViewProps {
  readonly person: PersonId;
  readonly kind: TakeKind;
  readonly stage: Stage;
  readonly waiting: Waiting | undefined;
  readonly rooms: ReadonlyMap<string, Schemas['RoomCheck']>;
  readonly onFilter: (filter: BatchFilter) => void;
  readonly onChoose: (batch: string) => void;
  readonly onTake: (taken: Taken) => void;
  readonly onDismiss: () => void;
  readonly onCloseRoom: () => void;
  readonly onSeeSmaller: () => void;
  readonly onCloseOpen: () => void;
  readonly onReload: () => void;
  readonly onStart: ((assignment: Schemas['AssignmentSummary']) => void) | undefined;
}

// Draws the page of the stage that the flow is in.
function StageView({
  person,
  kind,
  stage,
  waiting,
  rooms,
  onFilter,
  onChoose,
  onTake,
  onDismiss,
  onCloseRoom,
  onSeeSmaller,
  onCloseOpen,
  onReload,
  onStart,
}: StageViewProps): ReactNode {
  switch (stage.kind) {
    case 'loading':
      return (
        <>
          <PageHeader title={titleOf(kind)} />
          <p className="take-quiet" role="status">
            {LOADING}
          </p>
        </>
      );
    case 'offering':
      return (
        <OfferingView
          stage={stage}
          waiting={waiting}
          rooms={rooms}
          onFilter={onFilter}
          onChoose={onChoose}
          onTake={onTake}
          onDismiss={onDismiss}
          onCloseRoom={onCloseRoom}
          onSeeSmaller={onSeeSmaller}
        />
      );
    case 'open': {
      const { assignment } = stage;
      const text =
        kind === 'review'
          ? openReviewText(assignment?.code ?? null)
          : openText(assignment?.sequences_left ?? null, assignment?.code ?? null);
      // The assignment is what «Ir a mi lote» opens, so the action waits for the core to read it.
      const goToMine =
        onStart === undefined || assignment === undefined
          ? undefined
          : () => {
              onStart(assignment);
            };
      return (
        <>
          <PageHeader title={titleOf(kind)} />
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
              mark={{ tile: DialogTile.Amber, icon: <Glyph name="stack" /> }}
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
          <PageHeader title={titleOf(kind)} />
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
    case 'taken':
      return (
        <TakenBatch
          person={person}
          offer={stage.offer}
          assignment={stage.assignment}
          onStart={onStart}
        />
      );
    case 'taken-review':
      return <TakenReview offer={stage.offer} assignment={stage.assignment} onStart={onStart} />;
  }
}

interface BannerProps {
  readonly text: BannerText;
  /** Closes the banner; none for a banner that states what is true until the screen reads again. */
  readonly onDismiss?: (() => void) | undefined;
}

// A warning above the list, drawn as the frames' «aviso» (728:99369, 730:100216, 908:120023 and
// 908:120510): a lead that names the batch in bold, then the rest of the sentence in regular
// weight, and «Entendido» as the soft button when the banner can close (D-1117).
function Banner({ text, onDismiss }: BannerProps): ReactNode {
  return (
    <div className="take-banner">
      <Notice
        kind={NoticeKind.Warning}
        icon={<Glyph name="warning" />}
        role="status"
        action={
          onDismiss === undefined ? undefined : (
            <Button variant={ButtonVariant.Soft} onClick={onDismiss}>
              {EXCEPTIONS.understood}
            </Button>
          )
        }
      >
        {text.lead === undefined ? (
          text.rest
        ) : (
          <>
            <strong className="take-notice__lead">{text.lead}</strong> {text.rest}
          </>
        )}
      </Notice>
    </div>
  );
}

interface OfferingViewProps {
  readonly stage: Offering;
  readonly waiting: Waiting | undefined;
  readonly rooms: ReadonlyMap<string, Schemas['RoomCheck']>;
  readonly onFilter: (filter: BatchFilter) => void;
  readonly onChoose: (batch: string) => void;
  readonly onTake: (taken: Taken) => void;
  readonly onDismiss: () => void;
  readonly onCloseRoom: () => void;
  readonly onSeeSmaller: () => void;
}

// The line under the title: how many batches the person can take, or what her chip keeps
// (frames 48:1817 and 237:16733).
function descriptionOf(listing: AnnotationListing | ReviewListing): string {
  if (listing.kind === 'review') {
    return reviewSubtitle(listing.offers.length);
  }
  return listing.filter === 'All'
    ? subtitle(listing.counts?.All ?? listing.offers.length)
    : filteredLine(listing.offers.length, listing.counts?.All);
}

// Draws the list and the detail of the batches on offer, with the banner and the dialog of E5.
// While a take waits for the cloud store (E9), the banner says so, and the chips and the button
// that takes a batch stay off, since no step of E9 names an act and a second take would break E1.
// `take()` sets `busy` and nothing resets it until the wait ends, so `busy` keeps the button off
// and `waits` keeps the chips off.
function OfferingView({
  stage,
  waiting,
  rooms,
  onFilter,
  onChoose,
  onTake,
  onDismiss,
  onCloseRoom,
  onSeeSmaller,
}: OfferingViewProps): ReactNode {
  const { listing, names, notice, roomDialog, busy } = stage;
  const waits = waiting !== undefined;
  // A chip that keeps nothing leaves the chips on screen. When the core counts no batch at all,
  // every batch left the offer while she read the list, which is E3.
  const none =
    listing.offers.length === 0 &&
    (listing.kind === 'review' || listing.filter === 'All' || listing.counts?.All === 0);
  const banner =
    waiting !== undefined ? (
      <Banner text={waitingText(targetOf(waiting.taken).code)} />
    ) : notice === undefined ? null : (
      <Banner text={notice} onDismiss={onDismiss} />
    );
  return (
    <>
      <PageHeader
        title={titleOf(listing.kind)}
        {...(none ? {} : { description: descriptionOf(listing) })}
      />
      {banner}
      {none ? (
        <EmptyState icon={<Glyph name="stack" />} title={EXCEPTIONS.noneTitle} headingLevel={2}>
          {listing.kind === 'review' ? REVIEW.noneText : EXCEPTIONS.noneText}
        </EmptyState>
      ) : listing.kind === 'review' ? (
        <ReviewOffering
          offers={listing.offers}
          names={names}
          chosen={stage.chosen}
          busy={busy}
          onChoose={onChoose}
          onTake={onTake}
        />
      ) : (
        <AnnotationOffering
          listing={listing}
          names={names}
          chosen={stage.chosen}
          rooms={rooms}
          busy={busy}
          disabled={waits}
          onFilter={onFilter}
          onChoose={onChoose}
          onTake={onTake}
        />
      )}
      {roomDialog === undefined ? null : (
        <RoomDialog {...roomDialog} onClose={onCloseRoom} onSeeSmaller={onSeeSmaller} />
      )}
    </>
  );
}

interface ReviewOfferingProps {
  readonly offers: readonly ReviewOffer[];
  readonly names: Names;
  readonly chosen: string | undefined;
  readonly busy: boolean;
  readonly onChoose: (batch: string) => void;
  readonly onTake: (taken: Taken) => void;
}

// The review list and the pane of the batch that the expert chose.
function ReviewOffering({
  offers,
  names,
  chosen,
  busy,
  onChoose,
  onTake,
}: ReviewOfferingProps): ReactNode {
  const selected = selectedReview(offers, chosen);
  return (
    <div className="take-grid">
      <ReviewList offers={offers} names={names} selected={selected?.batch} onSelect={onChoose} />
      {selected === undefined ? null : (
        <ReviewDetail
          offer={selected}
          names={names}
          busy={busy}
          onTake={() => {
            onTake({ kind: 'review', offer: selected });
          }}
        />
      )}
    </div>
  );
}

interface AnnotationOfferingProps {
  readonly listing: AnnotationListing;
  readonly names: Names;
  readonly chosen: string | undefined;
  readonly rooms: ReadonlyMap<string, Schemas['RoomCheck']>;
  readonly busy: boolean;
  readonly disabled: boolean;
  readonly onFilter: (filter: BatchFilter) => void;
  readonly onChoose: (batch: string) => void;
  readonly onTake: (taken: Taken) => void;
}

// The chips, the list and the detail of the annotation batches, with the room chip.
function AnnotationOffering({
  listing,
  names,
  chosen: chosenBatch,
  rooms,
  busy,
  disabled,
  onFilter,
  onChoose,
  onTake,
}: AnnotationOfferingProps): ReactNode {
  const { offers, counts, filter } = listing;
  const chosen = selectedOf(offers, chosenBatch);
  const total = counts?.All ?? offers.length;
  const room = chosen === undefined ? undefined : rooms.get(chosen.batch);
  return (
    <>
      <div className="take-filters">
        <FilterChips filter={filter} counts={counts} disabled={disabled} onFilter={onFilter} />
        {room === undefined ? null : (
          <span className="take-room-chip">
            <span className="take-room-chip__icon" aria-hidden="true">
              <Glyph name="hard-drives" />
            </span>
            {roomChip(roomWords(room.free_above_floor))}
          </span>
        )}
      </div>
      {/* Under a chip, the line of V3 stands under the title instead (frame 237:16733). */}
      {filter === 'All' ? <p className="take-rule">{filterRule(offers.length, total)}</p> : null}
      <div className="take-grid">
        <OfferList offers={offers} names={names} selected={chosen?.batch} onSelect={onChoose} />
        {chosen === undefined ? null : (
          <OfferDetail
            offer={chosen}
            names={names}
            room={room}
            busy={busy}
            onTake={() => {
              onTake({ kind: 'annotation', offer: chosen });
            }}
          />
        )}
      </div>
    </>
  );
}

interface RoomDialogProps {
  readonly code: string;
  readonly shortage: Shortage;
  readonly onClose: () => void;
  readonly onSeeSmaller: () => void;
}

// E5: with no room above the floor she must free room first (frame 51:2767); with some room she
// reads the figures and may look for a batch that fits (frame 907:120709).
function RoomDialog({ code, shortage, onClose, onSeeSmaller }: RoomDialogProps): ReactNode {
  const needs = sizeWords(shortage.needs);
  if (shortage.kind === 'some-room') {
    const pieces = roomSmallerText({
      code,
      needs,
      free: roomWords(shortage.free),
      above: roomWords(shortage.above),
      short: sizeWords(shortage.short),
    });
    return (
      <TakeDialog
        title={EXCEPTIONS.roomSmallerTitle}
        description={<RoomNotice pieces={pieces} />}
        exit={{ label: EXCEPTIONS.understood, onPress: onClose }}
        actionLabel={EXCEPTIONS.seeSmaller}
        onAction={onSeeSmaller}
        onClose={onClose}
      />
    );
  }
  return (
    <TakeDialog
      mark={{ tile: DialogTile.Red, icon: <Glyph name="hard-drives" /> }}
      title={EXCEPTIONS.roomTitle}
      description={roomNoneText(needs)}
      actionLabel={EXCEPTIONS.understood}
      actionGlyph="check"
      onAction={onClose}
      onClose={onClose}
    >
      <div className="take-room">
        {/* This dialog shows only when no room is free, so the bar of room stays empty. */}
        <ProgressBar
          label={EXCEPTIONS.roomBar}
          done={0}
          total={Math.max(shortage.needs, 1)}
          tone={ProgressTone.Error}
        />
        <p className="take-room__caption">{roomCaption(sizeWords(0), needs)}</p>
      </div>
    </TakeDialog>
  );
}

// The amber box of frame 907:120709. It is the dialog's description, so it holds only phrasing
// content, which a paragraph may hold.
function RoomNotice({ pieces }: { readonly pieces: readonly Piece[] }): ReactNode {
  return (
    <span className="take-room-notice">
      <span className="take-room-notice__icon" aria-hidden="true">
        <Glyph name="hard-drives" />
      </span>
      <span>
        {pieces.map(({ words, strong }, index) =>
          // Two figures may read alike, so the place in the sentence is part of the key.
          strong === true ? <strong key={`${String(index)}-${words}`}>{words}</strong> : words,
        )}
      </span>
    </span>
  );
}
