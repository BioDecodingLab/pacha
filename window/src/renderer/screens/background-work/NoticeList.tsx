/**
 * The lists of the screen «Avisos»: the notices by day, each as a row of its kind, and the files
 * that do not count, apart from them.
 */

import { type ReactNode, useId } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { WorkGlyph } from './glyphs.tsx';
import { NoticeAct, noticeWords, type NoticeWords, type WordsContext } from './notice-kinds.ts';
import { groupByDay, noticeTitle, type NoticeDay } from './notice-view.ts';
import { refusedFileWords } from './refused-acts.ts';
import { COORDINATOR, NOTICES } from './texts.ts';
import type { Refusals } from './use-refused-acts.ts';

type Notice = components['schemas']['Notice'];
type NoticeFilter = components['schemas']['NoticeFilter'];

/** What the screen knows of the list. */
export type Listing =
  | { readonly state: 'loading' }
  | { readonly state: 'unavailable' }
  | { readonly state: 'ready'; readonly notices: readonly Notice[] };

/**
 * Draws the files that do not count, under a heading that sets them apart from the notices and
 * from the acts that count (UC-10 E18.1, E23.1).
 *
 * @param props - The list and what its words need.
 * @param props.refusals - What the screen knows of the files.
 * @param props.context - The present and the names of people.
 * @returns The section, a band when the core does not answer, or nothing without such a file.
 */
export function RefusedList({
  refusals,
  context,
}: {
  readonly refusals: Refusals;
  readonly context: WordsContext;
}): ReactNode {
  const heading = useId();
  if (refusals.state === 'unavailable') {
    return (
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {COORDINATOR.refusedUnavailable}
      </Banner>
    );
  }
  if (refusals.state === 'loading' || refusals.files.length === 0) {
    return null;
  }
  return (
    <section className="notices__list" aria-labelledby={heading}>
      <h2 className="notices__day" id={heading}>
        {COORDINATOR.refusedHeading}
      </h2>
      <ul className="notices__day-list">
        {refusals.files.map((file) => {
          const words = refusedFileWords(file, context);
          return (
            <li key={file.id} className="notice-row">
              <span className="notice-row__tile notice-row__tile--warning" aria-hidden="true">
                <Glyph name="prohibit" />
              </span>
              <div className="notice-row__texts">
                <p className="notice-row__title">{words.title}</p>
                <p className="notice-row__state">{words.detail}</p>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

interface NoticeListProps {
  readonly member: PersonId | undefined;
  readonly listing: Listing;
  readonly filter: NoticeFilter;
  readonly context: WordsContext;
  readonly onMark: (notice: string) => void;
  readonly onReview: (notice: string) => void;
  /** Whether the person is a coordinator, who alone gets the card that reviews an access. */
  readonly mayReview: boolean;
}

/**
 * Draws the notices by day, or what the screen knows instead of them.
 *
 * @param props - The person, the list, the filter, the words and the acts of a row.
 * @returns The list or a line that says why no list shows.
 */
export function NoticeList({
  member,
  listing,
  filter,
  context,
  onMark,
  onReview,
  mayReview,
}: NoticeListProps): ReactNode {
  if (member === undefined) {
    return <p className="notices__status">{NOTICES.noPerson}</p>;
  }
  if (listing.state === 'loading') {
    return (
      <p className="notices__status" role="status">
        {NOTICES.loading}
      </p>
    );
  }
  if (listing.state === 'unavailable') {
    return (
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {NOTICES.coreUnavailable}
      </Banner>
    );
  }
  if (listing.notices.length === 0) {
    return (
      <p className="notices__status">{filter === 'Unread' ? NOTICES.noneUnread : NOTICES.none}</p>
    );
  }
  return (
    <section className="notices__list" aria-label={NOTICES.listLabel}>
      {groupByDay(listing.notices, context.now).map((day, index) => (
        <NoticeGroup
          key={`${day.label}-${index.toString()}`}
          day={day}
          context={context}
          onMark={onMark}
          onReview={onReview}
          mayReview={mayReview}
        />
      ))}
    </section>
  );
}

/**
 * Draws the notices of one day under its heading, «Hoy», «Ayer» or the date.
 *
 * @param props - The day, the words and the acts of a row.
 * @param props.day - The day's heading and notices.
 * @param props.context - The present and the names of people.
 * @param props.onMark - Marks one notice read.
 * @param props.onReview - Opens one notice's card.
 * @param props.mayReview - Whether the person may open that card.
 * @returns The heading and the day's list.
 */
function NoticeGroup({
  day,
  context,
  onMark,
  onReview,
  mayReview,
}: {
  readonly day: NoticeDay;
  readonly context: WordsContext;
  readonly onMark: (notice: string) => void;
  readonly onReview: (notice: string) => void;
  readonly mayReview: boolean;
}): ReactNode {
  return (
    <>
      <h2 className="notices__day">{day.label}</h2>
      <ul className="notices__day-list">
        {day.notices.map((notice, index) => {
          const key = notice.notice ?? `${day.label}-${index.toString()}`;
          const words = noticeWords(notice, context);
          return words === undefined ? (
            <PlainRow key={key} notice={notice} onMark={onMark} />
          ) : (
            <KindRow
              key={key}
              notice={notice}
              words={words}
              onMark={onMark}
              onReview={onReview}
              mayReview={mayReview}
            />
          );
        })}
      </ul>
    </>
  );
}

// A notice of a kind without a row in the table of notice-kinds.ts shows its text alone.
function PlainRow({
  notice,
  onMark,
}: {
  readonly notice: Notice;
  readonly onMark: (notice: string) => void;
}): ReactNode {
  return (
    <li className="notice-row">
      <span className="notice-row__tile" aria-hidden="true">
        <WorkGlyph name="bell" />
      </span>
      <div className="notice-row__texts">
        <p className="notice-row__title">{noticeTitle(notice)}</p>
        <p className="notice-row__state">{notice.read ? NOTICES.read : NOTICES.unread}</p>
      </div>
      {!notice.read && notice.notice !== null ? (
        <Button
          variant={ButtonVariant.Soft}
          aria-label={`${NOTICES.markOne}: ${noticeTitle(notice)}`}
          onClick={() => {
            onMark(notice.notice ?? '');
          }}
        >
          {NOTICES.markOne}
        </Button>
      ) : null}
      <span
        className={notice.read ? 'notice-row__dot' : 'notice-row__dot notice-row__dot--unread'}
        aria-hidden="true"
      />
    </li>
  );
}

const ACT_LABELS: Readonly<Record<NoticeAct, string>> = {
  Understood: COORDINATOR.understood,
  MarkRead: NOTICES.markOne,
  ReviewAccess: COORDINATOR.reviewAccess,
};

/**
 * Draws a notice of a known kind, with the title, the tile and the act of its frame.
 *
 * The frames tell an unread row by the colour of its dot alone, so the row says «Sin leer» or
 * «Leído» to a screen reader, and a read dot is a ring (D-1106).
 *
 * @param props - The notice, its words and the acts.
 * @param props.notice - The notice.
 * @param props.words - What the table of kinds says of it.
 * @param props.onMark - Marks it read.
 * @param props.onReview - Opens its card.
 * @param props.mayReview - Whether the person may open that card.
 * @returns The row.
 */
function KindRow({
  notice,
  words,
  onMark,
  onReview,
  mayReview,
}: {
  readonly notice: Notice;
  readonly words: NoticeWords;
  readonly onMark: (notice: string) => void;
  readonly onReview: (notice: string) => void;
  readonly mayReview: boolean;
}): ReactNode {
  // The core keeps the access alerts of a person whose coordination ended. No card opens for
  // her, so her row offers the mark of reading instead.
  const act = words.act === NoticeAct.ReviewAccess && !mayReview ? NoticeAct.MarkRead : words.act;
  const identifier = notice.notice;
  // She may review an access whenever she likes, while a mark of reading needs an unread one.
  const offered = act !== null && (act === NoticeAct.ReviewAccess || !notice.read);
  return (
    <li className="notice-row">
      <span className={`notice-row__tile notice-row__tile--${words.tone}`} aria-hidden="true">
        <Glyph name={words.glyph} />
      </span>
      <div className="notice-row__texts">
        <p className="notice-row__title">{words.title}</p>
        <p className="notice-row__state">{words.detail}</p>
        <span className="visually-hidden">{notice.read ? NOTICES.read : NOTICES.unread}</span>
      </div>
      {offered && identifier !== null ? (
        <Button
          variant={ButtonVariant.Soft}
          aria-label={`${ACT_LABELS[act]}: ${words.title}`}
          onClick={() => {
            (act === NoticeAct.ReviewAccess ? onReview : onMark)(identifier);
          }}
        >
          {ACT_LABELS[act]}
        </Button>
      ) : null}
      <span
        className={
          notice.read
            ? 'notice-row__dot notice-row__dot--ring'
            : 'notice-row__dot notice-row__dot--unread'
        }
        aria-hidden="true"
      />
    </li>
  );
}
