/**
 * The home, «Inicio»: what awaits the person in each of their roles, drawn by the frame of their
 * role (UC-51; frames 52:2415, 48:1489, 191:16621, 191:16740, 191:16815 and 961:187317).
 *
 * The home is the first screen of the sidebar, so a volunteer sees the next step with no click
 * or search (QA-1). It calls only reads, except the yearly line and the confidentiality commitment
 * that a coordinator signs and the hand-back that an annotator asks for (UC-05).
 */

import { type ReactNode, type Ref, useEffect, useRef, useState } from 'react';

import { type SignedInPerson, useSignedInPerson } from '../../api/sign-in.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { StatCard } from '../../components/StatCard.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { screenId } from '../../shell/navigation.ts';
import { CONVERSATIONS_SCREEN } from '../conversation/address.ts';
import { COMMITMENT_STEP } from '../founding/commitment.ts';
import { CommitmentDialog } from '../founding/CommitmentDialog.tsx';
import { HandBackDialog } from '../hand-back/HandBackDialog.tsx';
import { RESUME_SCREEN } from '../start-to-annotate/address.ts';
import {
  ActivityCard,
  Card,
  NoticesCard,
  open,
  PendingRows,
  TodayRows,
  WeekCard,
  WorkCard,
} from './Cards.tsx';
import { HomeGlyph } from './glyphs.tsx';
import {
  type Act,
  actOf,
  actOfStep,
  beyondCards,
  countedDays,
  estimateText,
  firstNameOf,
  gatheredAssignments,
  helloOf,
  HomeLayout,
  itemsOfKind,
  lastSynchronisedText,
  layoutOf,
  limitText,
  listedItems,
  namedOf,
  type NextCard,
  nextCards,
  nothingAwaits,
  resumedRoles,
  type RoleWork,
  targetOf,
  titleOf,
  todayText,
  verbOf,
} from './home-view.ts';
import './home.css';
import { RegisterLine } from './RegisterLine.tsx';
import { HOME, HOME_PHRASES, OPEN, ROLE_LABEL, STAGE_NAME } from './texts.ts';
import {
  type HeldAssignment,
  type HomeReads,
  useHeldAssignment,
  useHomeReads,
  useWhatToStart,
} from './use-home.ts';

type PendingWork = components['schemas']['PendingWork'];

// «1.240», as the frame writes its counts; Spanish leaves four digits together by default.
const COUNT = new Intl.NumberFormat('es', { useGrouping: 'always' });
const ANNOTATE = screenId('anotar');
const REVIEW = screenId('revisar');
const BATCHES = screenId('lotes');
const CARDS = screenId('tarjetas');
const MODELS = screenId('modelos');

/** What a test or a story fixes of the home. */
export interface HomeScreenProps {
  /** The present moment, which a test or a story fixes; the computer's clock by default. */
  readonly now?: Date | undefined;
}

/**
 * Draws the home of the person who uses PACHA.
 *
 * @param props - The present moment.
 * @returns The frame of their role, or the card of a member who awaits a role.
 */
export function HomeScreen({ now }: HomeScreenProps): ReactNode {
  const person = useSignedInPerson();
  // Each draw reads the clock, so a home left open dates a later notice or activity rightly.
  const moment = now ?? new Date();
  if (person === undefined) {
    return (
      <EmptyState headingLevel={1} title={HOME.noPerson} icon={<Glyph name="user" />}>
        {HOME.noPersonDetail}
      </EmptyState>
    );
  }
  const layout = layoutOf(person.roles);
  return layout === HomeLayout.AwaitingRole ? (
    <AwaitingRole person={person} now={moment} />
  ) : (
    <MemberHome person={person} layout={layout} now={moment} />
  );
}

// A member without a role sees none of the organisation's work, so the home reads nothing of it
// (UC-51 V5; D-933).
function AwaitingRole({
  person,
  now,
}: {
  readonly person: SignedInPerson;
  readonly now: Date;
}): ReactNode {
  return (
    <div className="home">
      <Greeting
        date={todayText(now)}
        title={HOME_PHRASES.greeting(helloOf(now), firstNameOf(person.displayName))}
        summary={person.organisationName}
      />
      <section className="home-card home-awaiting">
        <span className="home-awaiting__icon" aria-hidden="true">
          <Glyph name="user" />
        </span>
        <h2>{HOME.awaitingTitle}</h2>
        <p>{HOME.awaitingText}</p>
        <p className="home-note">{HOME.awaitingNote}</p>
      </section>
    </div>
  );
}

function Greeting({
  date,
  title,
  summary,
  actions,
  titleRef,
}: {
  readonly date?: string | undefined;
  readonly title: string;
  readonly summary: string;
  readonly actions?: ReactNode;
  /** The title, which a frame focuses once the control that held the focus has left. */
  readonly titleRef?: Ref<HTMLHeadingElement> | undefined;
}): ReactNode {
  return (
    <header className="home-greeting">
      <div>
        {date === undefined ? null : <p className="home-greeting__date">{date}</p>}
        <h1 ref={titleRef} tabIndex={-1}>
          {title}
        </h1>
        <p className="home-greeting__summary">{summary}</p>
      </div>
      {actions === undefined ? null : <div className="home-greeting__actions">{actions}</div>}
    </header>
  );
}

interface FrameProps {
  readonly person: SignedInPerson;
  readonly now: Date;
  readonly reads: HomeReads;
  /** The pending work, or undefined while the core does not show it. */
  readonly work: PendingWork | undefined;
  /** The assignment that «Seguir anotando» opens, or undefined until the core names it. */
  readonly held: HeldAssignment | undefined;
}

function MemberHome({
  person,
  layout,
  now,
}: {
  readonly person: SignedInPerson;
  readonly layout: Exclude<HomeLayout, typeof HomeLayout.AwaitingRole>;
  readonly now: Date;
}): ReactNode {
  const reads = useHomeReads(person.person);
  const { work, synchronisation } = reads;
  const held = useHeldAssignment(
    person.person,
    itemsOfKind(work.kind === 'ready' ? work.value.roles : [], 'BatchSequencesLeft')
      .map((item) => `${item.subject ?? ''}:${String(item.count)}`)
      .join(),
  );
  if (work.kind === 'loading') {
    return (
      <p className="home home-note" role="status">
        {HOME.loading}
      </p>
    );
  }
  const Frame = FRAMES[layout];
  return (
    <div className="home">
      {synchronisation?.figures_may_be_out_of_date === true ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="wifi-slash" />} role="status">
          <strong>{HOME.offlineTitle}. </strong>
          {HOME_PHRASES.offline(lastSynchronisedText(synchronisation.last_synchronised_at, now))}
        </Banner>
      ) : null}
      {work.kind === 'failed' ? (
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {work.message}
        </Banner>
      ) : null}
      <Frame
        person={person}
        now={now}
        reads={reads}
        work={
          work.kind === 'ready'
            ? { ...work.value, roles: [...countedDays(resumedRoles(work.value.roles, held), now)] }
            : undefined
        }
        held={held}
      />
    </div>
  );
}

// The way to start what the person may start when nothing awaits them, with the batches on offer
// (UC-51 V4; D-414). An annotator takes a batch to annotate, and an expert a review batch, which
// «Revisar» offers when no doubtful field waits (UC-01 V1).
function NothingAwaits({ person }: { readonly person: SignedInPerson }): ReactNode {
  const annotator = person.roles.includes('annotator');
  const expert = person.roles.includes('expert');
  const start = useWhatToStart(person.person, annotator || expert);
  return (
    <section className="home-card home-nothing">
      <h2>{HOME.nothingTitle}</h2>
      {start === undefined ? null : (
        <p>
          {start.batches_on_offer === 0
            ? HOME.nothingOffered
            : HOME_PHRASES.onOffer(start.batches_on_offer, start.recommended !== null)}
        </p>
      )}
      {annotator ? (
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="stack" />}
          onClick={() => {
            open(ANNOTATE);
          }}
        >
          {HOME.takeBatch}
        </Button>
      ) : null}
      {expert ? (
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="eye" />}
          onClick={() => {
            open(REVIEW);
          }}
        >
          {HOME.review}
        </Button>
      ) : null}
    </section>
  );
}

function CoordinatorFrame({ person, now, reads, work }: FrameProps): ReactNode {
  const roles = work?.roles ?? [];
  // The strip draws no figure without its name, so a stage that the window has no name for stays
  // out.
  const stages = itemsOfKind(roles, 'WorkByStage').flatMap((item) => {
    const name = STAGE_NAME[item.subject ?? ''];
    return name === undefined ? [] : [{ stage: item.subject, name, count: item.count }];
  });
  const cards = nextCards(roles);
  const steps = itemsOfKind(roles, 'FoundingStepsLeft');
  const idle = work !== undefined && nothingAwaits(roles);
  const resumed = resumedBatchOf(roles);
  const [writing, setWriting] = useState(false);
  const savedHere = useRef(false);
  const stepsTitle = useRef<HTMLHeadingElement>(null);
  const greetingTitle = useRef<HTMLHeadingElement>(null);
  const commitmentLeft = steps.some((step) => step.subject === COMMITMENT_STEP);
  // The read after a save drops the step's button, and this effect runs once the step has left the
  // list. A browser leaves the focus of a removed button on the page's body, where a keyboard user
  // would start again from the top (D-1106).
  useEffect(() => {
    if (savedHere.current && document.activeElement === document.body) {
      (stepsTitle.current ?? greetingTitle.current)?.focus();
    }
  }, [commitmentLeft]);
  const run = (act: Act): void => {
    if (act.kind === 'screen') {
      open(act.screen);
    } else {
      setWriting(true);
    }
  };
  return (
    <>
      <Greeting
        titleRef={greetingTitle}
        title={HOME_PHRASES.greeting(HOME.coordinatorHello, firstNameOf(person.displayName))}
        summary={HOME.coordinatorSummary}
        actions={
          <>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="upload" />}
              onClick={() => {
                open(CARDS);
              }}
            >
              {HOME.importCard}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="plus" />}
              onClick={() => {
                open(BATCHES);
              }}
            >
              {HOME.splitBatches}
            </Button>
          </>
        }
      />
      {stages.length === 0 ? null : (
        <ul className="home-card home-stages" aria-label={HOME.stages}>
          {stages.map((stage) => (
            <li key={stage.stage} data-stage={stage.stage}>
              <span className="home-stages__name">{stage.name}</span>
              <span className="home-stages__count">{COUNT.format(stage.count)}</span>
            </li>
          ))}
        </ul>
      )}
      {steps.length === 0 ? null : (
        <section className="home-card home-steps" aria-label={HOME.prepare}>
          <div>
            <h2 ref={stepsTitle} tabIndex={-1}>
              {HOME.prepare}
            </h2>
            <p className="home-note">
              {HOME_PHRASES.stepsLeft(steps.reduce((total, step) => total + step.count, 0))}
            </p>
          </div>
          <ul>
            {steps.map((step, index) => (
              <li key={step.subject ?? index}>
                <FoundingStep
                  name={namedOf(step.kind, step.subject ?? '')}
                  act={actOfStep(step.subject ?? '')}
                  onAct={run}
                />
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="home-columns">
        <div className="home-column">
          {idle ? <NothingAwaits person={person} /> : <NextByRole cards={cards} onAct={run} />}
          <NoticesCard unread={reads.unread} person={person} now={now} />
        </div>
        <div className="home-column">
          {work === undefined ? null : (
            <Card title={HOME.pending} icon={<Glyph name="list-checks" />}>
              <PendingRows items={beyondCards(coordinatorRows(roles), cards)} resumed={resumed} />
              <RegisterLine
                coordinator={person.person}
                signer={person.displayName}
                now={now}
                asked={itemsOfKind(roles, 'RegisterNotesYearlyLine').length > 0}
                onAnswered={reads.reread}
              />
            </Card>
          )}
          <WeekCard figures={work?.week_figures ?? []} />
          <ActivityCard lines={work?.recent_activity ?? []} now={now} />
        </div>
      </div>
      {writing ? (
        <CommitmentDialog
          person={person.person}
          saved={false}
          onSaved={() => {
            setWriting(false);
            savedHere.current = true;
            reads.reread();
          }}
          onClose={() => {
            setWriting(false);
          }}
        />
      ) : null}
    </>
  );
}

// One step left of the founding (UC-46 step 4). A step whose key the window does not know is text
// alone, so that no control leads nowhere.
function FoundingStep({
  name,
  act,
  onAct,
}: {
  readonly name: string;
  readonly act: Act | null;
  readonly onAct: (act: Act) => void;
}): ReactNode {
  if (act === null) {
    return (
      <span className="home-step">
        <Glyph name="circle-dashed" />
        {name}
      </span>
    );
  }
  return (
    <button
      type="button"
      className="home-step"
      onClick={() => {
        onAct(act);
      }}
    >
      <Glyph name="circle-dashed" />
      {name}
      <Glyph name="arrow-right" />
    </button>
  );
}

// The batch of the annotator's next thing, which «Seguir anotando» opens.
function resumedBatchOf(roles: readonly RoleWork[]): string | undefined {
  return roles.find((work) => work.next_thing?.kind === 'BatchSequencesLeft')?.next_thing?.subject;
}

// The coordinator's frame has no band for the monthly reminder of an untested model (D-937) nor
// for the end of a specialist's access, so a coordinator who also holds such a role reads them
// in their list.
function coordinatorRows(roles: readonly RoleWork[]): ReturnType<typeof listedItems> {
  return [
    ...gatheredAssignments(listedItems(roles)),
    ...itemsOfKind(roles, 'UntestedModelReminder'),
    ...itemsOfKind(roles, 'AccessEnding'),
  ];
}

function NextByRole({
  cards,
  onAct,
}: {
  readonly cards: readonly NextCard[];
  readonly onAct: (act: Act) => void;
}): ReactNode {
  if (cards.length === 0) {
    return null;
  }
  return (
    <Card title={HOME.nextByRole} icon={<Glyph name="arrow-right" />}>
      <ul className="home-next">
        {cards.map((card) => {
          const act = actOf(card.kind, card.subject);
          return (
            <li key={card.role}>
              <div>
                <p className="home-chip">{ROLE_LABEL[card.role]}</p>
                <p className="home-row__title">{card.title}</p>
                <p className="home-row__detail">{card.reason}</p>
              </div>
              {act === null ? null : (
                <Button
                  variant={ButtonVariant.Soft}
                  icon={<Glyph name="arrow-right" />}
                  aria-label={HOME_PHRASES.itemName(OPEN, card.title)}
                  onClick={() => {
                    onAct(act);
                  }}
                >
                  {OPEN}
                </Button>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

// What the greeting of an annotator says of the next thing, whatever its kind: what is left of
// the held batch, or else the item that the core ranks first (UC-51 main.2). With nothing pending
// it must not announce work above the card «No te espera nada» (V4).
function annotatorSummaryOf(next: RoleWork['next_thing'], idle: boolean): string {
  if (next === null) {
    return idle ? HOME.annotatorIdleSummary : HOME.annotatorSummary;
  }
  if (next.kind !== 'BatchSequencesLeft') {
    return HOME_PHRASES.annotatorNextItem(titleOf(next.kind, next.remaining ?? 1), next.subject);
  }
  if (next.remaining === null) {
    return HOME_PHRASES.annotatorNext(next.subject);
  }
  const estimate = estimateText(next.estimated_time);
  const time = estimate === undefined ? '' : `: ${estimate}`;
  return `${HOME_PHRASES.annotatorLeft(next.remaining, next.subject)}${time}.`;
}

function AnnotatorFrame({ person, now, reads, work, held }: FrameProps): ReactNode {
  const roles = work?.roles ?? [];
  const next = roles.find((role) => role.next_thing !== null)?.next_thing ?? null;
  const batch = next?.kind === 'BatchSequencesLeft' ? next : undefined;
  const answers = itemsOfKind(roles, 'AnswerToDoubt');
  // The card draws one held batch. Any other one waits in the list, where no button opens it.
  const others = listedItems(roles).filter(
    (item) =>
      item.kind !== 'AnswerToDoubt' &&
      !(item.kind === 'BatchSequencesLeft' && item.subject === batch?.subject),
  );
  const estimate = batch === undefined ? undefined : estimateText(batch.estimated_time);
  const left = batch?.remaining ?? undefined;
  // While the core does not show their work, the home cannot tell whether they hold a batch, so
  // the button keeps the frame's words.
  const holds = work === undefined || batch !== undefined;
  const idle = work !== undefined && nothingAwaits(roles);
  const week = work?.week_figures[0];
  // The dialog of UC-05 stands outside the card of the batch: a new read of the pending work
  // drops the card once the batch is handed back, and must not take the result from the person.
  const [handingBack, setHandingBack] = useState<HeldAssignment | undefined>(undefined);
  return (
    <>
      <Greeting
        title={HOME_PHRASES.greeting(helloOf(now), firstNameOf(person.displayName))}
        summary={annotatorSummaryOf(next, idle)}
        actions={
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrow-right" />}
            onClick={() => {
              open(holds ? RESUME_SCREEN : ANNOTATE);
            }}
          >
            {holds ? HOME.keepAnnotating : HOME.takeBatch}
          </Button>
        }
      />
      {idle ? <NothingAwaits person={person} /> : null}
      <div className="home-columns home-columns--hero">
        {batch === undefined ? null : (
          <section className="home-batch" aria-label={HOME.yourBatch}>
            <p className="home-chip">
              <Glyph name="paw" />
              {HOME.yourBatch}
            </p>
            <h2>{HOME_PHRASES.batchTitle(batch.subject)}</h2>
            {left === undefined ? null : (
              <p>{[HOME_PHRASES.left(left), estimate ?? ''].filter(Boolean).join(' · ')}</p>
            )}
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                open(RESUME_SCREEN);
              }}
            >
              {HOME.keepAnnotating}
            </Button>
            {held === undefined ? null : (
              <Button
                variant={ButtonVariant.Text}
                icon={<Glyph name="arrow-u-up-left" />}
                onClick={() => {
                  setHandingBack(held);
                }}
              >
                {HOME.handBack}
              </Button>
            )}
          </section>
        )}
        {/* The added activity stands beside the batch, where the frame has room, so that the
            last row keeps the frame's three cards (D-1117). */}
        <div className="home-column">
          {week === undefined ? null : (
            <StatCard
              label={HOME.answersThisWeek}
              icon={<Glyph name="check-circle" />}
              tone={TileTone.Success}
              value={String(week.count)}
            />
          )}
          <ActivityCard lines={work?.recent_activity ?? []} now={now} />
        </div>
      </div>
      <div className="home-cards">
        {answers.length === 0 ? null : (
          <Card
            title={HOME.doubtAnswers}
            subtitle={HOME.expertsAnswered}
            icon={<HomeGlyph name="chat" />}
          >
            <TodayRows items={answers} buttonBelow />
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                open(CONVERSATIONS_SCREEN);
              }}
            >
              {verbOf('AnswerToDoubt')}
            </Button>
            <p className="home-note">{HOME.doubtFootnote}</p>
          </Card>
        )}
        {others.length === 0 ? null : (
          <Card title={HOME.pending} icon={<Glyph name="list-checks" />}>
            <TodayRows items={others} />
          </Card>
        )}
        <NoticesCard unread={reads.unread} person={person} now={now} marked />
        <WorkCard now={now} />
      </div>
      {handingBack === undefined ? null : (
        <HandBackDialog
          holder={person.person}
          assignment={handingBack.assignment}
          code={handingBack.code ?? undefined}
          kind="annotation"
          open={{ kind: 'none' }}
          onWithdraw={() => {
            setHandingBack(undefined);
          }}
          onLeave={() => {
            open(ANNOTATE);
          }}
        />
      )}
    </>
  );
}

const SUMMARY_OF = {
  expert: HOME.expertSummary,
  specialist: HOME.specialistSummary,
  'ML practitioner': HOME.practitionerSummary,
} as const;

function reviewerSummary(person: SignedInPerson): string {
  const role = (['expert', 'specialist', 'ML practitioner'] as const).find((one) =>
    person.roles.includes(one),
  );
  return SUMMARY_OF[role ?? 'expert'];
}

// The escalated sequences come as one item each (UC-19 main.2), so the card counts the items of
// the role.
function escalatedTo(role: RoleWork | undefined): number {
  return itemsOfKind(role === undefined ? [] : [role], 'EscalatedSequence').length;
}

// The dark card of «Lo siguiente»; only the first takes the amber button, the one primary
// action of the screen (CODING_RULES, section 3).
function Hero({
  card,
  work,
  first,
}: {
  readonly card: NextCard;
  readonly work: PendingWork;
  readonly first: boolean;
}): ReactNode {
  const role = work.roles.find((one) => one.role === card.role);
  const next = role?.next_thing;
  const count = next?.remaining ?? 1;
  const target = targetOf(card.kind);
  let title = card.title;
  let detail = titleOf(card.kind, count);
  let action = verbOf(card.kind);
  let icon = <Glyph name="arrow-right" />;
  if (card.kind === 'ReviewBatchDoubts') {
    [title, detail] = [HOME_PHRASES.doubtsWaiting(count), card.title];
    icon = <Glyph name="search" />;
  } else if (card.kind === 'EscalatedSequence') {
    [title, detail] = [HOME_PHRASES.escalated(escalatedTo(role)), card.title];
    action = HOME.openFirst;
    icon = <Glyph name="paw" />;
  } else if (card.kind === 'BatchSequencesLeft') {
    detail = HOME_PHRASES.left(count);
  } else if (card.kind === 'RunInProgress') {
    action = HOME.followRun;
    icon = <HomeGlyph name="flask" />;
  }
  const estimate = estimateText(next?.estimated_time ?? null);
  detail = [detail, estimate ?? ''].filter(Boolean).join(' · ');
  return (
    <section className="home-hero" aria-label={`${HOME.next}: ${ROLE_LABEL[card.role]}`}>
      <span className="home-hero__icon" aria-hidden="true">
        {icon}
      </span>
      <div>
        <p className="home-hero__label">{HOME.next}</p>
        <h2>{title}</h2>
        <p>{detail}</p>
      </div>
      {target === null ? null : (
        <Button
          variant={first ? ButtonVariant.Primary : ButtonVariant.Soft}
          icon={<Glyph name="arrow-right" />}
          onClick={() => {
            open(target);
          }}
        >
          {action}
        </Button>
      )}
    </section>
  );
}

function ReviewerFrame({ person, now, reads, work }: FrameProps): ReactNode {
  const roles = work?.roles ?? [];
  const access = itemsOfKind(roles, 'AccessEnding')[0];
  const reminders = itemsOfKind(roles, 'UntestedModelReminder');
  const cards = nextCards(roles);
  const today = beyondCards(listedItems(roles), cards);
  const resumed = resumedBatchOf(roles);
  return (
    <>
      <Greeting
        date={todayText(now)}
        title={HOME_PHRASES.greeting(helloOf(now), firstNameOf(person.displayName))}
        summary={reviewerSummary(person)}
        actions={
          work !== undefined ? undefined : (
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                open(person.roles.every((role) => role === 'ML practitioner') ? MODELS : REVIEW);
              }}
            >
              {person.roles.every((role) => role === 'ML practitioner')
                ? HOME.seeModels
                : HOME.review}
            </Button>
          )
        }
      />
      <div className="home-columns home-columns--aside">
        <div className="home-column">
          {work !== undefined && nothingAwaits(roles) ? (
            <NothingAwaits person={person} />
          ) : (
            cards.map((card, index) =>
              work === undefined ? null : (
                <Hero key={card.role} card={card} work={work} first={index === 0} />
              ),
            )
          )}
          {work === undefined || nothingAwaits(roles) ? null : (
            <Card title={HOME.forYouToday} className="home-today">
              <TodayRows items={today} resumed={resumed} />
            </Card>
          )}
          {reminders.map((item) => (
            <Banner key={item.subject} tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
              {HOME_PHRASES.untested(item.subject ?? '', item.count)}
            </Banner>
          ))}
        </div>
        <div className="home-column">
          {access === undefined || access.time_limit === null ? null : (
            <section className="home-access">
              <h2>{`${HOME.accessTitle} ${limitText(access.kind, access.time_limit)}`}</h2>
              <p>{HOME.accessText}</p>
            </section>
          )}
          <WeekCard figures={work?.week_figures ?? []} />
          <ActivityCard lines={work?.recent_activity ?? []} now={now} />
          {reads.unread === undefined || reads.unread.length === 0 ? null : (
            <NoticesCard unread={reads.unread} person={person} now={now} />
          )}
        </div>
      </div>
    </>
  );
}

const FRAMES: Readonly<
  Record<Exclude<HomeLayout, typeof HomeLayout.AwaitingRole>, (props: FrameProps) => ReactNode>
> = {
  [HomeLayout.Coordinator]: CoordinatorFrame,
  [HomeLayout.Annotator]: AnnotatorFrame,
  [HomeLayout.Reviewer]: ReviewerFrame,
};
