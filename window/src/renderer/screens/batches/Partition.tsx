/**
 * The page «Partir en lotes»: the sentence, the proposal and its changes, and the acceptance
 * (UC-06 main, V1, V3, V7 and E1 to E6).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import {
  type Choices,
  readChoices,
  readCounts,
  readFieldChoices,
  readLeftOut,
  readPlaces,
  readSizeLimit,
} from './calls.ts';
import { CreatedBatches } from './CreatedBatches.tsx';
import { HeldDialog } from './HeldDialog.tsx';
import { MoveDialog, UnverifiedList } from './MoveDialog.tsx';
import {
  EMPTY_DRAFT,
  NO_FILTERS,
  type PartitionDraft,
  type PartitionProposal,
  requestOf,
  ScopeChoice,
  scopeOf,
  sizeProblem,
} from './partition-view.ts';
import { LockedBanner, NoticeBanner } from './LockBanners.tsx';
import { PhraseCard } from './PhraseCard.tsx';
import { ProposalTable } from './ProposalTable.tsx';
import { BAD_SIZE, FAILURES, LANDING, NOTHING, NOTHING_REVIEW, PHRASE, TABLE } from './texts.ts';
import { type LockTiming, usePartition, useOtherLocks } from './use-partition.ts';

/** Who partitions, how the lock is kept, and where the page leads. */
export interface PartitionProps {
  readonly coordinator: PersonId;
  readonly timing: LockTiming;
  /** The sentence at the start, which the stories fill. */
  readonly draft?: PartitionDraft | undefined;
  /** The doubtful fields that the reminder of UC-06 V5 counted, when she came from it. */
  readonly reminded?: number | undefined;
  /** Back to the page «Lotes». */
  readonly onDone: () => void;
}

/**
 * Reads what the sentence offers, then draws the page.
 *
 * @param props - The coordinator, the lock's timing, the first sentence and the way back.
 * @returns The page.
 */
export function Partition(props: PartitionProps): ReactNode {
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  const choices = useLoaded(
    () => readChoices(api, props.coordinator),
    `${props.coordinator} ${String(attempt)}`,
  );
  if (choices.kind === 'loading') {
    return <PageHeader title={PHRASE.title} description={LANDING.loading} />;
  }
  if (choices.kind === 'failed') {
    return (
      <>
        <PageHeader title={PHRASE.title} />
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {choices.message}
        </Banner>
        <Button
          variant={ButtonVariant.Soft}
          onClick={() => {
            setAttempt(attempt + 1);
          }}
        >
          {LANDING.retry}
        </Button>
      </>
    );
  }
  return <PartitionForm {...props} choices={choices.value} />;
}

// The move or split that she asked for: the batch by its key, in the proposal of one turn,
// since the core sends new objects with every reply.
type Change =
  { readonly split: boolean; readonly batch: string; readonly turn: number } | undefined;

function PartitionForm({
  coordinator,
  timing,
  draft: first = EMPTY_DRAFT,
  reminded,
  onDone,
  choices,
}: PartitionProps & { readonly choices: Choices }): ReactNode {
  const api = useLocalApi();
  const [draft, setDraft] = useState<PartitionDraft>(() => ({
    ...first,
    size:
      first.size === ''
        ? String(first.kind === 'Review' ? choices.lastReviewSize : choices.lastSize)
        : first.size,
    survey: first.survey ?? (choices.surveys.length === 1 ? choices.surveys[0]?.survey : undefined),
  }));
  const [change, setChange] = useState<Change>();
  const [scopeOpen, setScopeOpen] = useState(false);
  // The held batches that she has already dismissed, so the dialog shows once for each set.
  const [seen, setSeen] = useState('');
  const places = useLoaded(() => readPlaces(api, coordinator, draft.survey), draft.survey ?? '');
  const scope = scopeOf(draft);
  const fields = useLoaded(
    () => readFieldChoices(api, coordinator, scope, choices.fields),
    JSON.stringify(scope ?? null),
  );
  const offered = fields.kind === 'ready' ? fields.value.fields : [];
  // A level that offers no field never gets a proposal, so its counts are read apart (UC-06 E1).
  const isShut = fields.kind === 'ready' && fields.value.shut;
  const shut = isShut ? draft : undefined;
  const leftOut = useLoaded(
    () => readLeftOut(api, coordinator, shut, choices.fields),
    JSON.stringify(shut ?? null),
  );
  // A field that the new scope refuses, such as one Final everywhere, is no longer asked. A
  // review request keeps a field that is Final everywhere, which may still hold doubts.
  const review = draft.kind === 'Review';
  const refused = new Set(
    offered
      .filter((f) => (review ? f.refusal === 'Restricted' : f.refusal !== null))
      .map((f) => f.field),
  );
  const level = JSON.stringify(scope ?? null);
  const limit = useLoaded(() => readSizeLimit(api, coordinator, scope), level);
  // While the core has not answered for this level, the limit of the level before does not count.
  const largest = limit.kind === 'ready' && limit.value.level === level ? limit.value : undefined;
  const sizeError =
    largest?.max === undefined ? undefined : sizeProblem(draft.size, largest.max, draft.kind);
  const asked = { ...draft, fields: draft.fields.filter((field) => !refused.has(field)) };
  // A size out of range asks for nothing, so no level is reserved for it (UC-06 E4).
  const request = largest === undefined || sizeError !== undefined ? undefined : requestOf(asked);
  const partition = usePartition(coordinator, request, timing);
  const otherLocks = useOtherLocks(coordinator, draft.survey, draft.kind, timing.heartbeatMs);
  const { state } = partition;
  // A size out of range and a level that another holds have no proposal, so what stays out of
  // them is counted apart (UC-06 E3 and E4).
  const unproposed = sizeError !== undefined || state.kind === 'locked-out' ? asked : undefined;
  const apart = useLoaded(
    () => readCounts(api, coordinator, unproposed),
    JSON.stringify(unproposed ?? null),
  );
  const known = places.kind === 'ready' ? places.value : { stations: [], deployments: [] };

  if (state.kind === 'created') {
    return (
      <CreatedBatches
        coordinator={coordinator}
        result={state.result}
        batches={state.batches}
        surveys={new Map(choices.surveys.map((item) => [item.survey, item.name]))}
        fields={new Map(choices.fields.map((field) => [field.field, field.name]))}
        cameras={choices.cameras}
        people={choices.people}
        onDone={onDone}
        onAgain={() => {
          setDraft({ ...draft, fields: [] });
        }}
      />
    );
  }

  const proposed = state.kind === 'proposed' ? state : undefined;
  // A proposal that PACHA made again numbers its batches anew, so the dialog of the one before
  // closes (UC-06 E6).
  const source =
    change?.turn === proposed?.turn
      ? proposed?.proposal.batches.find((batch) => batch.key === change?.batch)
      : undefined;
  const held = proposed?.held;
  const heldKey = held === undefined ? '' : held.batches.map((batch) => batch.batch).join(' ');
  const unverified = new Set(proposed?.unverified.map((item) => item.sequence));
  // The counts of a request that has no proposal: a level that is shut or that another
  // coordinator holds, or a size too large.
  const uncounted = (
    entering: number,
    groups: PartitionProposal['left_out'],
  ): PartitionProposal => ({
    batches: [],
    sequences_entering: entering,
    left_out: groups,
    model_unproven: false,
  });
  let figures = proposed?.proposal;
  if (shut !== undefined && leftOut.kind === 'ready' && leftOut.value.length > 0) {
    figures = uncounted(0, [...leftOut.value]);
  }
  const counts = apart.kind === 'ready' ? apart.value : undefined;
  if (unproposed !== undefined && counts !== undefined && largest?.max !== undefined) {
    const out = counts.reduce((total, group) => total + group.count, 0);
    figures = uncounted(largest.max - out, [...counts]);
  }
  const nothingEnters = isShut || proposed?.proposal.sequences_entering === 0;
  // The reason and the field of the doubt are the filters of a review request (UC-06 V5.2).
  const filtered =
    Object.values(draft.filters).some((value) => value !== null) ||
    (review && (draft.reasons.length > 0 || draft.fields.length > 0));
  const nothing = review ? NOTHING_REVIEW : NOTHING;
  const adjust = (kind: 'Merge' | 'OverrideDifficulty', keys: string[], share: number | null) =>
    void partition.adjust({
      kind,
      batches: keys,
      sequences: [],
      difficulty: share,
      warning_confirmed: false,
    });

  return (
    <>
      <PageHeader title={PHRASE.title} description={PHRASE.subtitle} />
      {places.kind === 'failed' ? <p role="alert">{places.message}</p> : null}
      <PhraseCard
        draft={draft}
        onDraft={setDraft}
        choices={choices}
        places={known}
        fields={offered}
        fieldsProblem={
          fields.kind === 'failed' ? fields.message : isShut ? FAILURES.nothingEnters : undefined
        }
        state={state}
        otherLocks={otherLocks}
        sizeError={sizeError}
        figures={figures}
        scopeOpen={scopeOpen}
        onScopeOpen={setScopeOpen}
        reminded={reminded}
      />
      {/* While another holds her level, the banner of that lock speaks for a lapsed one, unless
          the core could not say whose lock it is. */}
      {partition.notice === undefined ||
      (partition.notice.kind === 'lapsed' &&
        state.kind === 'locked-out' &&
        state.conflict !== undefined) ? null : (
        <NoticeBanner notice={partition.notice} places={known} />
      )}
      {state.kind === 'failed' ? (
        <>
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {state.message}
          </Banner>
          <div>
            <Button variant={ButtonVariant.Soft} onClick={partition.retry}>
              {LANDING.retry}
            </Button>
          </div>
        </>
      ) : null}
      {state.kind === 'locked-out' && scope !== undefined ? (
        <LockedBanner
          scope={scope}
          conflict={state.conflict}
          locks={otherLocks}
          places={known}
          people={choices.people}
          lapsed={partition.notice?.kind === 'lapsed' ? partition.notice : undefined}
          onNarrow={(deployments) => {
            setDraft({ ...draft, choice: ScopeChoice.Deployments, stations: [], deployments });
          }}
          onRetry={partition.retry}
          onChangeScope={() => {
            setScopeOpen(true);
          }}
        />
      ) : null}
      {proposed?.heldUnread === true ? <p role="status">{FAILURES.heldUnread}</p> : null}
      {proposed?.unverifiedUnread === true ? (
        <p role="status">{FAILURES.unverifiedUnread}</p>
      ) : null}
      {sizeError === undefined ? null : (
        <div className="batches-card">
          <span className="batches-card__disc">
            <Glyph name="pencil" />
          </span>
          <p>{BAD_SIZE}</p>
        </div>
      )}
      {nothingEnters ? (
        <div className="batches-card">
          <span className="batches-card__disc">
            <Glyph name="funnel" />
          </span>
          <h2>{nothing.title}</h2>
          <p>{nothing.text}</p>
          {filtered ? (
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="close" />}
              onClick={() => {
                setDraft({
                  ...draft,
                  filters: NO_FILTERS,
                  ...(review ? { reasons: [], fields: [] } : {}),
                });
              }}
            >
              {nothing.clear}
            </Button>
          ) : null}
        </div>
      ) : null}
      {proposed === undefined || proposed.proposal.batches.length === 0 ? null : (
        <ProposalTable
          proposal={proposed.proposal}
          request={proposed.request}
          places={known}
          cameras={choices.cameras}
          survey={choices.surveys.find((item) => item.survey === draft.survey)?.name ?? ''}
          fields={new Map(choices.fields.map((field) => [field.field, field.name]))}
          markedAt={partition.markedAt}
          clock={timing.clock}
          onMove={(batch) => {
            setChange({ split: false, batch: batch.key, turn: proposed.turn });
          }}
          onSplit={(batch) => {
            setChange({ split: true, batch: batch.key, turn: proposed.turn });
          }}
          onMerge={(batches) => {
            adjust(
              'Merge',
              batches.map((batch) => batch.key),
              null,
            );
          }}
          onDifficulty={(batch, share) => {
            adjust('OverrideDifficulty', [batch.key], share);
          }}
          onBlind={(batch, blind) => {
            partition.setBlind(batch.key, blind);
          }}
        />
      )}
      <div className="batches-footer">
        {proposed === undefined || unverified.size === 0 ? (
          <span />
        ) : (
          <div className="batches-footer__unverified">
            <p role="status">
              <Glyph name="info" />
              {TABLE.unverified(unverified.size)} <a href="#/tarjetas">{TABLE.repair}</a>.
            </p>
            <details>
              <summary>{TABLE.showUnverified}</summary>
              <UnverifiedList
                coordinator={coordinator}
                request={proposed.request}
                unverified={proposed.unverified}
              />
            </details>
          </div>
        )}
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onDone}>
          {TABLE.abandon}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          size={ButtonSize.Large}
          icon={<Glyph name="check-circle" />}
          busy={partition.accepting}
          disabled={proposed === undefined || proposed.proposal.batches.length === 0}
          onClick={() => void partition.accept()}
        >
          {TABLE.accept}
        </Button>
      </div>
      {change === undefined || proposed === undefined || source === undefined ? null : (
        <MoveDialog
          split={change.split}
          source={source}
          batches={proposed.proposal.batches}
          coordinator={coordinator}
          request={proposed.request}
          cameras={choices.cameras}
          onClose={() => {
            setChange(undefined);
          }}
          onAdjust={partition.adjust}
        />
      )}
      {held === undefined || heldKey === seen ? null : (
        <HeldDialog
          held={held}
          people={choices.people}
          onClose={() => {
            setSeen(heldKey);
          }}
        />
      )}
    </>
  );
}
