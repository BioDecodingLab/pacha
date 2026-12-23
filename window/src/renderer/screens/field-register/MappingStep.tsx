/**
 * The step that matches each question of the form or file with a datum of PACHA (UC-13 V6, V8,
 * E8, frame 128:12929).
 */

import { type ReactNode, useState } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { MEANING_LABELS, TEXTS } from './texts.ts';
import { type Changed, type Match, matchesToSave, type Meaning, missingMeanings } from './view.ts';
import { SelectField } from '../../components/SelectField.tsx';

// Radix Select takes no empty value, so «Sin emparejar» has a value of its own.
const UNMATCHED = 'none';

// The coordinates and the altitude stay in the coordinators' folder, apart from what every
// person reads (D-650, D-874).
const FOR_COORDINATORS: ReadonlySet<Meaning> = new Set(['StationName', 'Altitude', 'GpsReading']);

interface State {
  readonly tone: BadgeTone;
  readonly icon: 'check-circle' | 'warning' | 'arrows-clockwise' | 'lock' | 'info';
  readonly label: string;
}

const MATCHED: State = {
  tone: BadgeTone.Success,
  icon: 'check-circle',
  label: TEXTS.mapping.matched,
};
const WAITS_CARD: State = {
  tone: BadgeTone.Warning,
  icon: 'warning',
  label: TEXTS.mapping.waitsCard,
};
const GROUPED: State = {
  tone: BadgeTone.Info,
  icon: 'arrows-clockwise',
  label: TEXTS.mapping.grouped,
};
const FOR_CLOCK: State = { tone: BadgeTone.Info, icon: 'info', label: TEXTS.mapping.forClock };
const PRIVATE: State = {
  tone: BadgeTone.Warning,
  icon: 'lock',
  label: TEXTS.mapping.forCoordinators,
};

// What the frame says of an answer beyond its being matched (frame 128:12929).
const STATES: Partial<Record<Meaning, State>> = {
  CardTakenOut: WAITS_CARD,
  CardPutIn: WAITS_CARD,
  Camera: GROUPED,
  CameraBrought: GROUPED,
  ControlPhoto: FOR_CLOCK,
  ClockFoundWrong: FOR_CLOCK,
  CameraTimeBeforeCorrection: FOR_CLOCK,
};

export interface MappingStepProps {
  /** The questions of the form or file to match. */
  readonly questions: readonly string[];
  /** The current matches, which fill the choices and keep the hidden ones. */
  readonly known: readonly Match[];
  readonly changed: readonly Changed[];
  /** Whether a save would drop matches that this computer never saw, so it is refused. */
  readonly blind: boolean;
  /** The file or project whose questions these are, and how PACHA reads it. */
  readonly sourceTitle: string;
  readonly sourceLine: string;
  /** A sentence about why she is here, such as a needed question that is missing. */
  readonly note?: string | undefined;
  readonly saveLabel: string;
  readonly busy: boolean;
  readonly onBack: () => void;
  readonly onSave: (matches: Match[]) => void;
}

function stateBadge(meaning: Meaning | undefined): ReactNode {
  if (meaning === undefined) {
    return <Badge tone={BadgeTone.Neutral}>{TEXTS.mapping.keptAsWritten}</Badge>;
  }
  const state = FOR_COORDINATORS.has(meaning) ? PRIVATE : (STATES[meaning] ?? MATCHED);
  return (
    <Badge tone={state.tone} icon={<Glyph name={state.icon} />}>
      {state.label}
    </Badge>
  );
}

/**
 * Draws the table of questions and saves the matches she chose.
 *
 * @param props - The questions, what is known of the mapping and what saving does.
 * @returns The step.
 */
export function MappingStep({
  questions,
  known,
  changed,
  blind,
  sourceTitle,
  sourceLine,
  note,
  saveLabel,
  busy,
  onBack,
  onSave,
}: MappingStepProps): ReactNode {
  const [chosen, setChosen] = useState<ReadonlyMap<string, Meaning>>(
    () => new Map(known.map((match) => [match.question, match.meaning])),
  );
  const matches = matchesToSave(known, questions, chosen, changed);
  const missing = missingMeanings(matches);
  const options = [
    { value: UNMATCHED, label: TEXTS.mapping.none },
    ...Object.entries(MEANING_LABELS).map(([value, label]) => ({ value, label })),
  ];
  const choose = (question: string, value: string): void => {
    const next = new Map(chosen);
    if (value === UNMATCHED) {
      next.delete(question);
    } else {
      next.set(question, value as Meaning);
    }
    setChosen(next);
  };
  return (
    <div className="register-mapping">
      <PageHeader
        title={TEXTS.mapping.title}
        description={TEXTS.mapping.description}
        actions={
          <>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-left" />}
              onClick={onBack}
            >
              {TEXTS.mapping.back}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="upload" />}
              disabled={missing.length > 0 || blind}
              busy={busy}
              onClick={() => {
                onSave(matches);
              }}
            >
              {saveLabel}
            </Button>
          </>
        }
      />
      <ol className="register-steps">
        {TEXTS.mapping.steps.map((step, index) => (
          <li key={step} aria-current={index === 1 ? 'step' : undefined}>
            {/* The file is uploaded by now, so the first step shows done (frame 128:12929). */}
            <span className="register-steps__mark">
              {index === 0 ? <Glyph name="check" /> : index + 1}
            </span>
            {index === 0 ? <span className="visually-hidden">{TEXTS.mapping.done}</span> : null}
            {step}
          </li>
        ))}
      </ol>
      {note === undefined ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
          {note}
        </Banner>
      )}
      <p>{TEXTS.mapping.replaces}</p>
      <div className="register-mapping__layout">
        <div className="register-card">
          <CardHeader
            title={sourceTitle}
            subtitle={sourceLine}
            icon={<Glyph name="image" />}
            iconTone={TileTone.Success}
          />
          <table className="register-table">
            <thead>
              <tr>
                <th scope="col">{TEXTS.mapping.question}</th>
                <th scope="col">{TEXTS.mapping.data}</th>
                <th scope="col">{TEXTS.mapping.state}</th>
              </tr>
            </thead>
            <tbody>
              {questions.map((question) => (
                <tr key={question}>
                  <th scope="row">{question}</th>
                  <td data-label={TEXTS.mapping.data} className="register-mapping__data">
                    <Glyph name="arrow-right" />
                    <SelectField
                      label={`${TEXTS.mapping.data}: ${question}`}
                      labelHidden
                      optional
                      options={options}
                      value={chosen.get(question) ?? UNMATCHED}
                      onValueChange={(value) => {
                        choose(question, value);
                      }}
                    />
                  </td>
                  <td data-label={TEXTS.mapping.state}>{stateBadge(chosen.get(question))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <aside className="register-mapping__aside">
          <section className="register-card">
            <CardHeader
              title={TEXTS.mapping.coordinatesTitle}
              icon={<Glyph name="lock" />}
              iconTone={TileTone.Warning}
            />
            <p>{TEXTS.mapping.coordinates}</p>
          </section>
          <section className="register-card">
            <CardHeader
              title={TEXTS.mapping.changesTitle}
              icon={<Glyph name="arrows-clockwise" />}
              iconTone={TileTone.Info}
            />
            <p>{TEXTS.mapping.changes}</p>
          </section>
        </aside>
      </div>
      {blind || missing.length > 0 ? (
        <p role="status">
          {blind
            ? TEXTS.mapping.forbidden
            : TEXTS.mapping.needed(missing.map((meaning) => MEANING_LABELS[meaning]).join(', '))}
        </p>
      ) : null}
    </div>
  );
}
