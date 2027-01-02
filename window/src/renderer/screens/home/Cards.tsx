/**
 * The cards that the frames of the home share: the next thing, the rows of pending items, the
 * notices, the week, the activity and the running tasks (UC-51 main.2).
 */

import { type ReactNode, useState } from 'react';

import type { SignedInPerson } from '../../api/sign-in.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { ProgressBar } from '../../components/ProgressBar.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { type ScreenId, screenId } from '../../shell/navigation.ts';
import { hashOf } from '../../shell/screen-route.ts';
import { BackgroundWorkDialog } from '../background-work/BackgroundWorkDialog.tsx';
import { WorkGlyph } from '../background-work/glyphs.tsx';
import { noticeWords, peopleNamedIn, type WordsContext } from '../background-work/notice-kinds.ts';
import { noticeTitle } from '../background-work/notice-view.ts';
import { usePeopleNames } from '../background-work/use-people-names.ts';
import { TASK_DOING } from '../background-work/texts.ts';
import { useBackgroundWork } from '../background-work/use-background-work.ts';
import { agoText, detailOf, type PendingItem, screenOfItem, titleOf, verbOf } from './home-view.ts';
import { HOME, HOME_PHRASES } from './texts.ts';

type Notice = components['schemas']['Notice'];
type WeekFigure = components['schemas']['WeekFigure'];
type ActivityLine = components['schemas']['ActivityLine'];

/**
 * Opens a screen of the window (UC-51 V1).
 *
 * @param screen - The screen's identifier.
 */
export function open(screen: ScreenId): void {
  window.location.hash = hashOf(screen);
}

/** The screen «Avisos», which lists and marks the notices (UC-51 V2). */
const NOTICES_ADDRESS = screenId('avisos');

/** A white card with the header of the frames. */
export function Card({
  title,
  subtitle,
  icon,
  tone = TileTone.Info,
  className,
  children,
}: {
  readonly title: string;
  readonly subtitle?: string | undefined;
  readonly icon?: ReactNode;
  readonly tone?: TileTone | undefined;
  readonly className?: string | undefined;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <section
      className={className === undefined ? 'home-card' : `home-card ${className}`}
      aria-label={title}
    >
      <CardHeader
        title={title}
        {...(subtitle === undefined ? {} : { subtitle })}
        {...(icon === undefined ? {} : { icon, iconTone: tone })}
      />
      {children}
    </section>
  );
}

// The count beside an item, amber once the core warns of it (UC-44 E14).
function Count({ item }: { readonly item: PendingItem }): ReactNode {
  return (
    <span className={item.warning === null ? 'home-count' : 'home-count home-count--warning'}>
      {item.count}
    </span>
  );
}

function ItemTexts({ item }: { readonly item: PendingItem }): ReactNode {
  const detail = detailOf(item);
  return (
    <span className="home-row__texts">
      <span className="home-row__title">{titleOf(item.kind, item.count)}</span>
      {detail === '' ? null : (
        <span
          className={
            item.warning === null
              ? 'home-row__detail'
              : 'home-row__detail home-row__detail--warning'
          }
        >
          {detail}
        </span>
      )}
    </span>
  );
}

/**
 * Lists pending items as the coordinator's frame does: the whole row opens the item.
 *
 * @param props - The items, and the code of the batch that «Seguir anotando» opens.
 * @returns The list, or the news that nothing is pending.
 */
export function PendingRows({
  items,
  resumed,
}: {
  readonly items: readonly PendingItem[];
  readonly resumed?: string | undefined;
}): ReactNode {
  if (items.length === 0) {
    return <p className="home-note">{HOME.nothingPending}</p>;
  }
  return (
    <ul className="home-rows">
      {items.map((item, index) => {
        const target = screenOfItem(item, resumed);
        const content = (
          <>
            <Count item={item} />
            <ItemTexts item={item} />
          </>
        );
        return (
          <li key={`${item.kind}:${String(index)}`}>
            {target === null ? (
              <div className="home-row">{content}</div>
            ) : (
              <button
                type="button"
                className="home-row home-row--opens"
                onClick={() => {
                  open(target);
                }}
              >
                {content}
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Lists pending items as «Para ti hoy» does: a button per row names what it does.
 *
 * @param props - The items, the code of the batch that «Seguir anotando» opens, and whether
 *     the card draws one button of its own under the rows instead, as the card of the doubt
 *     answers does (frame 48:1489).
 * @returns The list, or the news that nothing is pending.
 */
export function TodayRows({
  items,
  resumed,
  buttonBelow = false,
}: {
  readonly items: readonly PendingItem[];
  readonly resumed?: string | undefined;
  readonly buttonBelow?: boolean | undefined;
}): ReactNode {
  if (items.length === 0) {
    return <p className="home-note">{HOME.nothingPending}</p>;
  }
  return (
    <ul className="home-rows home-rows--ruled">
      {items.map((item, index) => {
        const target = buttonBelow ? null : screenOfItem(item, resumed);
        const verb = verbOf(item.kind);
        return (
          <li key={`${item.kind}:${String(index)}`} className="home-row">
            <Count item={item} />
            <ItemTexts item={item} />
            {target === null ? null : (
              <Button
                variant={ButtonVariant.Soft}
                aria-label={HOME_PHRASES.itemName(verb, titleOf(item.kind, item.count))}
                onClick={() => {
                  open(target);
                }}
              >
                {verb}
              </Button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

// The icon of a notice in the annotator's frame: the photos that arrived and the field that
// reopened have their own, and any other kind takes the bell.
function noticeIcon(kind: Notice['kind']): ReactNode {
  if (kind === 'Completed') {
    return <Glyph name="image" />;
  }
  return kind === 'FieldReopened' ? (
    <Glyph name="arrow-counter-clockwise" />
  ) : (
    <WorkGlyph name="bell" />
  );
}

/**
 * Places the unread notices, with the way to the screen that marks them (UC-51 V2).
 *
 * The frames draw two notices; the rest stay on the screen «Avisos». Frame 48:1489 gives each
 * one an icon and a dot under a subtitle that counts them, while frame 52:2415 counts them in
 * the title and writes plain lines. A notice that the window words shows those words, and any
 * other keeps the title of `noticeTitle`, as on «Avisos», which can be the core's own text
 * (UC-10 E10, UC-44 E2).
 *
 * @param props - The unread notices, or undefined while the core does not list them; the person
 *     who reads them, whose role of coordinator lets the window name the people in them; the
 *     present; and whether the card draws the notices as the annotator's frame does.
 * @returns The card.
 */
export function NoticesCard({
  unread,
  person,
  now,
  marked = false,
}: {
  readonly unread: readonly Notice[] | undefined;
  readonly person: SignedInPerson;
  readonly now: Date;
  readonly marked?: boolean | undefined;
}): ReactNode {
  const shown = unread?.slice(0, 2) ?? [];
  // Only a coordinator may read a person's name (D-190), and only of the notices that show.
  const coordinator = person.roles.includes('coordinator') ? person.person : undefined;
  const nameOf = usePeopleNames(coordinator, peopleNamedIn(shown));
  // The card shows each notice's title alone, and no title names a link or the cloud, so the card
  // never asks whether the folders sit on a network drive.
  const context: WordsContext = { now, nameOf, onDrive: false };
  const count = unread?.length ?? 0;
  const counted = count === 0 || marked ? HOME.notices : HOME_PHRASES.unreadNotices(count);
  return (
    <Card
      title={counted}
      subtitle={marked && count > 0 ? HOME_PHRASES.unreadFirst(count) : undefined}
      icon={<WorkGlyph name="bell" />}
    >
      {unread === undefined ? <p className="home-note">{HOME.noticesUnavailable}</p> : null}
      {unread?.length === 0 ? <p className="home-note">{HOME.noUnread}</p> : null}
      <ul className="home-lines">
        {shown.map((notice, index) => (
          <li key={notice.notice ?? String(index)} className={marked ? 'home-notice' : undefined}>
            {marked ? (
              <span className="home-notice__icon" aria-hidden="true">
                {noticeIcon(notice.kind)}
              </span>
            ) : null}
            <span>{noticeWords(notice, context)?.title ?? noticeTitle(notice)}</span>
            {marked ? <span className="home-notice__dot" aria-hidden="true" /> : null}
          </li>
        ))}
      </ul>
      <Button
        variant={ButtonVariant.Text}
        icon={<Glyph name="arrow-right" />}
        onClick={() => {
          open(NOTICES_ADDRESS);
        }}
      >
        {HOME.seeNotices}
      </Button>
    </Card>
  );
}

/**
 * Draws the week's figures; no card while the core counts none.
 *
 * @param props - The figures.
 * @returns The card, or nothing.
 */
export function WeekCard({ figures }: { readonly figures: readonly WeekFigure[] }): ReactNode {
  if (figures.length === 0) {
    return null;
  }
  return (
    <Card title={HOME.thisWeek}>
      <ul className="home-week">
        {figures.map((figure) => (
          <li key={figure.measure}>
            <span className="home-week__ring">{figure.count}</span>
            <span>{HOME_PHRASES.answered(figure.count)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/**
 * Draws the recent activity that concerns the person; no card without any.
 *
 * @param props - The lines and the present moment.
 * @returns The card, or nothing.
 */
export function ActivityCard({
  lines,
  now,
}: {
  readonly lines: readonly ActivityLine[];
  readonly now: Date;
}): ReactNode {
  if (lines.length === 0) {
    return null;
  }
  return (
    <Card title={HOME.activity}>
      <ul className="home-activity">
        {lines.map((line) => (
          <li key={`${line.at}:${line.what}:${line.subject}`}>
            <span>{`${line.what} ${line.subject}`}</span>
            <span className="home-row__detail">{agoText(line.at, now)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/**
 * Shows the tasks that run on this computer, with the dialog that lists them all (UC-50).
 *
 * @param props - The present moment, from which the dialog dates its tasks.
 * @returns The card.
 */
export function WorkCard({ now }: { readonly now: Date }): ReactNode {
  const work = useBackgroundWork();
  const [seeing, setSeeing] = useState(false);
  const running = work.tasks.filter((task) => task.state === 'Running');
  return (
    <Card
      title={HOME.working}
      subtitle={HOME.onThisComputer}
      icon={<Glyph name="arrows-clockwise" />}
      tone={TileTone.Violet}
    >
      {running.length === 0 ? <p className="home-note">{HOME.idle}</p> : null}
      <ul className="home-tasks">
        {running.map((task) => (
          <li key={task.task}>
            <span>{TASK_DOING[task.kind]}</span>
            {task.units_done === null || task.units_total === null ? null : (
              <ProgressBar
                label={TASK_DOING[task.kind]}
                done={task.units_done}
                total={task.units_total}
              />
            )}
          </li>
        ))}
      </ul>
      <Button
        variant={ButtonVariant.Text}
        icon={<Glyph name="arrow-right" />}
        onClick={() => {
          setSeeing(true);
        }}
      >
        {HOME.seeAll}
      </Button>
      <BackgroundWorkDialog open={seeing} onOpenChange={setSeeing} work={work} now={now} />
    </Card>
  );
}
