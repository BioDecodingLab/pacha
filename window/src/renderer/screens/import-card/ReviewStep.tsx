/**
 * Step 2 of the import, «Revisar lo que leyó»: what PACHA read on the card before it copies.
 *
 * The cards follow Figma frames 791:107161 (the main flow) and 791:106029 (UC-14 E4), and the
 * card of the files outside the period follows 894:118775 (UC-14 E2). Each card shows one thing
 * the coordinator must see or decide before she confirms (UC-14 main.2 and main.3).
 */

import { type ReactNode, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField, type SelectOption } from '../../components/SelectField.tsx';
import { type FieldCheck, TextField } from '../../components/TextField.tsx';
import { countLabel, durationSeconds, momentLabel } from './format.ts';
import { type ImportChoices, realTimeOf, typedNumber } from './import-flow.ts';
import { IntervalChart } from './IntervalChart.tsx';
import { chartPoints, sequencesAt, widestFlatStretch } from './interval-chart.ts';
import { CLOCK, INTERVAL, OUTSIDE, READ, VISIT } from './texts.ts';

type Schemas = components['schemas'];

/** The card's name: the last part of its folder's path, such as `ST03_R1`. */
export function cardName(folder: string): string {
  return (
    folder
      .split(/[\\/]/)
      .filter((part) => part !== '')
      .at(-1) ?? folder
  );
}

/** One figure of the card «Lo que PACHA leyó». */
function Figure({
  icon,
  label,
  value,
  note,
}: {
  readonly icon: ReactNode;
  readonly label: string;
  readonly value: string;
  readonly note: string;
}): ReactNode {
  return (
    <div className="import-figure">
      <dt className="import-figure__label">
        <span aria-hidden="true">{icon}</span>
        {label}
      </dt>
      <dd className="import-figure__value">{value}</dd>
      <dd className="import-figure__note">{note}</dd>
    </div>
  );
}

/** What the card «Lo que PACHA leyó» shows. */
export interface ReadCardProps {
  /** What the core read on the card. */
  readonly preview: Schemas['CardImportPreview'];
}

/**
 * Shows the files, the period, the files outside it and those already imported (UC-14 main.2).
 *
 * @param props - The preview.
 * @returns The card.
 */
export function ReadCard({ preview }: ReadCardProps): ReactNode {
  const name = cardName(preview.card_label);
  return (
    <section className="import-card" aria-labelledby="import-read-title">
      <header className="import-card__head">
        <div>
          <p className="import-card__eyebrow">{READ.eyebrow(name, preview.visit.station)}</p>
          <h2 id="import-read-title" className="import-card__title">
            {READ.title}
          </h2>
          <p className="import-card__subtitle">{READ.subtitle}</p>
        </div>
        <span className="import-chip import-chip--success">{READ.done}</span>
      </header>
      <dl className="import-figures">
        <Figure
          icon={<Glyph name="stack" />}
          label={READ.files}
          value={countLabel(preview.file_count)}
          note={READ.filesNote(preview.total_size)}
        />
        <Figure
          icon={<Glyph name="calendar" />}
          label={READ.period}
          value={momentLabel(preview.span.first)}
          note={READ.periodUntil(preview.span.last)}
        />
        <Figure
          icon={<Glyph name="warning" />}
          label={READ.outside}
          value={countLabel(preview.files_outside_period)}
          note={READ.outsideNote(preview.files_outside_period)}
        />
        <Figure
          icon={<Glyph name="check" />}
          label={READ.already}
          value={countLabel(preview.files_already_imported)}
          note={READ.alreadyNote(preview.files_already_imported)}
        />
      </dl>
    </section>
  );
}

/** What the card «Visita de la tarjeta» shows and offers. */
export interface VisitCardProps {
  /** What the core read on the card. */
  readonly preview: Schemas['CardImportPreview'];
  /** The visits that may have taken the card out, the one PACHA found first. */
  readonly visits: readonly Schemas['CardVisit'][];
  /** The visit that takes the card: the one she chose, else the one PACHA found. */
  readonly chosen: Schemas['CardVisit'];
  /** Takes another visit for the card (UC-14 main.3). */
  readonly onChooseVisit: (visit: Schemas['CardVisit']) => void;
  /** Whether a reading is under way, which disables the choice. */
  readonly busy: boolean;
}

/**
 * Shows the visit that takes the card, how PACHA found it, and the others she may choose.
 *
 * The visits are tiles, as in Figma frame 791:106029, and the chosen tile is pressed
 * (UC-14 main.2 and main.3, D-683).
 *
 * @param props - The preview, the visits and the choice of another visit.
 * @returns The card.
 */
export function VisitCard({
  preview,
  visits,
  chosen,
  onChooseVisit,
  busy,
}: VisitCardProps): ReactNode {
  // Only the card of a retrieval makes the deployment Ingested (D-679).
  const retrieval = chosen.action === 'retrieval';
  const found = visits[0] ?? preview.visit;
  return (
    <section className="import-card" aria-labelledby="import-visit-title">
      <h2 id="import-visit-title" className="import-card__title">
        {VISIT.title}
      </h2>
      <Banner
        tone={retrieval ? BannerTone.Success : BannerTone.Info}
        icon={<Glyph name={retrieval ? 'flag' : 'arrows-clockwise'} />}
      >
        <strong>{VISIT.found(chosen.moment, chosen.action)}</strong>{' '}
        {retrieval
          ? VISIT.ingested(chosen.station)
          : VISIT.stays(chosen.station, chosen.deployment_state)}
      </Banner>
      {visits.length < 2 ? null : (
        <fieldset className="import-visits">
          <legend className="visually-hidden">{VISIT.others}</legend>
          {visits.map((visit) => {
            const isChosen = visit.visit === chosen.visit;
            return (
              <button
                key={visit.visit}
                type="button"
                className="import-visits__visit"
                aria-pressed={isChosen}
                disabled={busy}
                onClick={() => {
                  if (!isChosen) {
                    onChooseVisit(visit);
                  }
                }}
              >
                <span className="import-visits__name">{VISIT.tile(visit.moment)}</span>{' '}
                <span>{VISIT.action(visit.action)}</span>{' '}
                <span className="import-visits__note">
                  {isChosen ? VISIT.chosen : VISIT.choose}
                </span>
              </button>
            );
          })}
        </fieldset>
      )}
      <p className="import-card__note">{VISIT.how(found.station, preview.span.first)}</p>
    </section>
  );
}

/** What the card of the files outside the period shows and offers. */
export interface OutsideCardProps {
  /** The files outside the deployment's period, with confirmed times (UC-14 E2.1). */
  readonly files: readonly Schemas['FileView'][];
  /** The count that the preview gave, which the list may not reach yet. */
  readonly count: number;
  /** Whether she placed them in this deployment. */
  readonly here: boolean;
  /** Places them in this deployment or takes the answer back. */
  readonly onHere: (here: boolean) => void;
  /** The other deployment where she placed them, if she did. */
  readonly elsewhere: string | undefined;
  /** The deployments where the files may go, or undefined until they are read. */
  readonly others: readonly SelectOption<string>[] | undefined;
  /** Reads the deployments when she asks for another one. */
  readonly onOther: () => void;
  /** Places the files in another deployment (UC-14 E2.2). */
  readonly onElsewhere: (deployment: string) => void;
}

/**
 * Lists the files outside the deployment's period and asks where they belong (UC-14 E2, D-685).
 *
 * @param props - The files and her answer.
 * @returns The card.
 */
export function OutsideCard({
  files,
  count,
  here,
  onHere,
  elsewhere,
  others,
  onOther,
  onElsewhere,
}: OutsideCardProps): ReactNode {
  const [asking, setAsking] = useState(elsewhere !== undefined);
  const times = files.flatMap(({ time }) => (time === null ? [] : [time])).toSorted();
  const [first, last] = [times[0], times.at(-1)];
  return (
    <section className="import-card import-card--warning" aria-labelledby="import-outside-title">
      <h2 id="import-outside-title" className="import-card__title">
        <span className="import-card__title-icon" aria-hidden="true">
          <Glyph name="warning" />
        </span>
        {OUTSIDE.title(count)}
      </h2>
      <p className="import-card__subtitle">
        {OUTSIDE.subtitle}
        {first === undefined || last === undefined ? null : ` ${OUTSIDE.span(first, last)}`}
      </p>
      <div className="import-question">
        <p className="import-question__text">{OUTSIDE.question}</p>
        <Button
          variant={ButtonVariant.Soft}
          size={ButtonSize.Medium}
          icon={here ? <Glyph name="check" /> : undefined}
          aria-pressed={here}
          onClick={() => {
            setAsking(false);
            onHere(!here);
          }}
        >
          {OUTSIDE.here}
        </Button>
        <Button
          variant={ButtonVariant.Soft}
          size={ButtonSize.Medium}
          icon={elsewhere === undefined ? undefined : <Glyph name="check" />}
          aria-pressed={asking}
          onClick={() => {
            // The two answers exclude each other, so the first one is taken back (UC-14 E2.2).
            if (here) {
              onHere(false);
            }
            setAsking(true);
            onOther();
          }}
        >
          {OUTSIDE.other}
        </Button>
      </div>
      {asking && others !== undefined && others.length > 0 ? (
        <SelectField
          label={OUTSIDE.otherField}
          placeholder={OUTSIDE.otherPlaceholder}
          options={others}
          value={elsewhere}
          onValueChange={onElsewhere}
        />
      ) : null}
      {asking && others?.length === 0 ? (
        <p className="import-card__note" role="status">
          {OUTSIDE.noOther}
        </p>
      ) : null}
      {here || elsewhere !== undefined ? (
        <p className="import-card__note" role="status">
          {here ? OUTSIDE.hereChosen : OUTSIDE.otherChosen}
        </p>
      ) : null}
      <p className="import-card__note">{OUTSIDE.note}</p>
    </section>
  );
}

/** What the card «Falló el reloj de la cámara» shows and offers. */
export interface ClockCardProps {
  /** Where the times jump and which control photos PACHA offers (UC-14 E4.1). */
  readonly clock: Schemas['ClockCheck'];
  /** The card's file count, which closes the last stretch. */
  readonly fileCount: number;
  /** What the coordinator chose. */
  readonly choices: ImportChoices;
  /** Reads the card again with the real times she gave (UC-14 E4.2 to E4.4). */
  readonly onCorrect: (times: ReadonlyMap<string, string | null>) => void;
  /** Whether a reading is under way. */
  readonly busy: boolean;
}

// The stretches between jumps: the first runs from the card's first file to the first jump.
function stretches(clock: Schemas['ClockCheck'], fileCount: number): readonly number[] {
  const ends = clock.jumps.map((jump) => jump.file_count);
  const bounds = [0, ...ends, fileCount];
  return bounds.slice(1).map((end, index) => end - (bounds[index] ?? 0));
}

/**
 * Shows where the camera's clock jumped and asks the real time of each control photo (UC-14 E4).
 *
 * @param props - The clock check, her answers and the correction.
 * @returns The card.
 */
export function ClockCard({
  clock,
  fileCount,
  choices,
  onCorrect,
  busy,
}: ClockCardProps): ReactNode {
  const [typed, setTyped] = useState<ReadonlyMap<string, string>>(new Map());
  const [unknown, setUnknown] = useState<ReadonlySet<string>>(new Set());
  const parts = stretches(clock, fileCount);
  const answers = new Map<string, string | null>(
    clock.control_photo_offers.flatMap((offer): [string, string | null][] => {
      const photo = offer.control_photo;
      if (unknown.has(photo)) {
        return [[photo, null]];
      }
      const real = realTimeOf(typed.get(photo) ?? '', offer.time_shown);
      return real === undefined ? [] : [[photo, real]];
    }),
  );
  return (
    <section className="import-card import-card--attention" aria-labelledby="import-clock-title">
      <h2 id="import-clock-title" className="import-card__title">
        <span className="import-card__title-icon" aria-hidden="true">
          <Glyph name="clock" />
        </span>
        {CLOCK.title}
      </h2>
      <p className="import-card__subtitle">{CLOCK.subtitle}</p>
      <h3 className="import-card__label">{CLOCK.where}</h3>
      <ol className="import-stretches">
        {parts.map((files, index) => (
          <li
            key={`${String(index)}-${String(files)}`}
            className={`import-stretches__part import-stretches__part--${String(index % 3)}`}
            style={{ flexGrow: Math.max(files, 1) }}
          >
            <span className="import-stretches__name">{CLOCK.stretchName(index + 1)}</span>
            <span>{CLOCK.stretchFiles(files)}</span>
          </li>
        ))}
      </ol>
      <ul className="import-warnings">
        {clock.jumps.map((jump) => (
          <li key={`${String(jump.file_count)}-${jump.first_time_after_jump}`}>
            <span aria-hidden="true">
              <Glyph name="warning" />
            </span>
            {CLOCK.jump(jump.file_count, jump.first_time_after_jump)}
            {jump.leaves_period ? ` ${CLOCK.leaves}` : ''}
          </li>
        ))}
      </ul>
      <h3 className="import-card__label">{CLOCK.photos}</h3>
      <ul className="import-photos">
        {clock.control_photo_offers.map((offer) => {
          const photo = offer.control_photo;
          const isUnknown = unknown.has(photo);
          return (
            <li key={photo} className="import-photo">
              <div className="import-photo__frame" aria-hidden="true">
                <Glyph name="camera" />
                <span>{CLOCK.photo}</span>
                <span className="import-photo__time">{momentLabel(offer.time_shown)}</span>
              </div>
              <p className="import-photo__name">{cardName(photo)}</p>
              <p className="import-photo__source">{CLOCK.source(offer.source)}</p>
              <p className="import-photo__shown">
                {CLOCK.shown}: <strong>{momentLabel(offer.time_shown)}</strong>
              </p>
              <TextField
                label={`${CLOCK.real}, ${cardName(photo)}`}
                type="datetime-local"
                value={typed.get(photo) ?? ''}
                disabled={isUnknown || busy}
                onChange={(event) => {
                  const value = event.currentTarget.value;
                  setTyped((before) => new Map(before).set(photo, value));
                }}
              />
              <Button
                variant={ButtonVariant.Soft}
                size={ButtonSize.Medium}
                aria-pressed={isUnknown}
                disabled={busy}
                onClick={() => {
                  setUnknown((before) => {
                    const after = new Set(before);
                    if (!after.delete(photo)) {
                      after.add(photo);
                    }
                    return after;
                  });
                }}
              >
                {CLOCK.unknown}
              </Button>
            </li>
          );
        })}
      </ul>
      {choices.clockCorrected ? (
        <Banner tone={BannerTone.Success} icon={<Glyph name="check" />} role="status">
          {CLOCK.corrected}
        </Banner>
      ) : null}
      <div>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="clock" />}
          busy={busy}
          disabled={busy || answers.size === 0}
          onClick={() => {
            onCorrect(answers);
          }}
        >
          {CLOCK.correct}
        </Button>
      </div>
    </section>
  );
}

/** What the card «Secuencias según el intervalo» shows and offers. */
export interface IntervalCardProps {
  /** What the core read on the card. */
  readonly preview: Schemas['CardImportPreview'];
  /** What the coordinator chose. */
  readonly choices: ImportChoices;
  /** Reads the card again with another interval (UC-14 main.3, V8). */
  readonly onInterval: (seconds: number) => void;
  /** Whether a reading is under way. */
  readonly busy: boolean;
  /** Gives what the core says is wrong with a number of seconds of zero or less (UC-14 E9.1). */
  readonly onCheck: (seconds: number) => Promise<string | undefined>;
  /**
   * What the field shows, which the screen holds because its button waits for this value
   * (UC-14 E9).
   */
  readonly text: string;
  /** Takes what she types in the field. */
  readonly onText: (text: string) => void;
  /** What the field says of a value that holds the import back. */
  readonly check: FieldCheck | undefined;
  /** The ID of that message, which the screen's button names as its description. */
  readonly messageId: string;
}

/**
 * Shows the sequences each interval makes, and the interval PACHA suggests (UC-14 main.2, D-260).
 *
 * @param props - The preview, her interval, the field's text and check, and the change of interval.
 * @returns The card, or the note of time-lapse photos (UC-14 V4).
 */
export function IntervalCard({
  preview,
  choices,
  onInterval,
  onCheck,
  busy,
  text,
  onText,
  check,
  messageId,
}: IntervalCardProps): ReactNode {
  // The core's answer on a text she committed, which holds only while the field keeps that text.
  const [refused, setRefused] = useState<{ readonly text: string; readonly message: string }>();
  if (choices.timeLapse) {
    return (
      <section className="import-card" aria-labelledby="import-interval-title">
        <h2 id="import-interval-title" className="import-card__title">
          {INTERVAL.timeLapseTitle}
        </h2>
        <p className="import-card__subtitle">{INTERVAL.timeLapse(preview.file_count)}</p>
      </section>
    );
  }
  const points = chartPoints(preview.interval_chart);
  const stretch = widestFlatStretch(points);
  const suggested =
    preview.suggested_interval === null ? undefined : durationSeconds(preview.suggested_interval);
  // A reading disables the field, whose blur then fires while the choices still hold the old
  // interval. Without this guard, Enter and that blur would read the card twice for one interval
  // (UC-14 main.2).
  const commit = (): void => {
    const number = typedNumber(text);
    if (busy || number === undefined) {
      return;
    }
    // The core words what is wrong with zero and a negative number (UC-14 E9.1).
    if (number <= 0) {
      void onCheck(number).then((message) => {
        setRefused(message === undefined ? undefined : { text, message });
      });
    } else if (number !== choices.intervalSeconds) {
      onInterval(number);
    }
  };
  // The core words a refused value it was asked about, and the screen words every other hold
  // (UC-14 E9.1).
  const shown: FieldCheck | undefined =
    refused?.text === text ? { kind: 'error', message: refused.message } : check;
  return (
    <section className="import-card" aria-labelledby="import-interval-title">
      <h2 id="import-interval-title" className="import-card__title">
        {INTERVAL.title}
      </h2>
      <p className="import-card__subtitle">{INTERVAL.method}</p>
      <div className="import-interval">
        <IntervalChart
          points={points}
          chosen={choices.intervalSeconds}
          suggested={suggested}
          stretch={stretch}
        />
        <div className="import-interval__side">
          <form
            onSubmit={(event) => {
              event.preventDefault();
              commit();
            }}
          >
            <TextField
              label={INTERVAL.field}
              inputMode="decimal"
              value={text}
              disabled={busy}
              check={shown}
              messageId={messageId}
              onChange={(event) => {
                onText(event.currentTarget.value);
              }}
              onBlur={commit}
            />
          </form>
          {shown?.kind === 'error' ? <p className="import-card__note">{INTERVAL.another}</p> : null}
          <p className="import-interval__count" role="status">
            <strong>{countLabel(preview.sequence_count)}</strong>{' '}
            {INTERVAL.countTail(choices.intervalSeconds)}
          </p>
          {suggested === undefined ? null : (
            <div className="import-suggestion">
              <p className="import-card__eyebrow">{INTERVAL.suggests}</p>
              <p className="import-suggestion__value">
                {INTERVAL.suggestion(
                  suggested,
                  sequencesAt(points, suggested) ?? preview.sequence_count,
                )}
              </p>
              {stretch === undefined ? null : (
                <p className="import-card__note">
                  {INTERVAL.stretch(stretch.from, stretch.to, suggested)}
                </p>
              )}
              <div>
                <Button
                  variant={ButtonVariant.Soft}
                  size={ButtonSize.Medium}
                  disabled={busy || suggested === choices.intervalSeconds}
                  onClick={() => {
                    onText(String(suggested));
                    onInterval(suggested);
                  }}
                >
                  {INTERVAL.apply(suggested)}
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
