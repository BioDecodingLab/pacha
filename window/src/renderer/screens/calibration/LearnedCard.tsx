/**
 * The card «Confiabilidad aprendida» of the consensus rule page (frame 53:3750): what the
 * expert-confirmed answers teach, in two tables kept apart (D-723), and what would follow.
 */

import type { ReactNode, Ref } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import type { Loaded } from '../../api/loaded.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { Glyph } from '../../components/icons.tsx';
import { AuditList } from './AuditList.tsx';
import {
  dayText,
  figure,
  fieldRows,
  groupRows,
  type LearnedRow,
  percent,
  tail,
  weightText,
} from './calibration-view.ts';
import type { CalibrationNames, Counted } from './calls.ts';
import { ChangeList } from './ChangeList.tsx';
import { TEXTS } from './texts.ts';
import { TEXTS as RULE_TEXTS } from '../consensus-rule/texts.ts';
import { percentDown } from '../consensus-rule/rule-view.ts';

type Preview = components['schemas']['CalibrationPreview'];
type Change = components['schemas']['FieldChange'];

// The words of the rule's preview, rounded down so that no field below its target shows the
// target (UC-47 main.2).
const sure = (change: Change): string =>
  RULE_TEXTS.sure(percentDown(change.sureness), percentDown(change.asked));

/**
 * Draws the card.
 *
 * @param props - The person who reads, the values she reviews if any, the calibration counted,
 *   the names, the audit line of the rule in force and the acts of the card.
 * @returns The card.
 */
export function LearnedCard({
  coordinator,
  preview,
  counted,
  names,
  line,
  onDecide,
  onReport,
  reportRef,
}: {
  readonly coordinator: PersonId;
  readonly preview: Preview | undefined;
  readonly counted: Loaded<Counted>;
  readonly names: CalibrationNames;
  readonly line: number;
  /** Opens the dialog of the values she reviews; none when nothing waits for her. */
  readonly onDecide: (() => void) | undefined;
  readonly onReport: () => void;
  readonly reportRef: Ref<HTMLButtonElement>;
}): ReactNode {
  const subtitle = preview === undefined ? countedText(counted) : TEXTS.card.reviewed;
  return (
    <section className="rule-card calibration-card" aria-label={TEXTS.card.title}>
      <CardHeader
        title={TEXTS.card.title}
        {...(subtitle === undefined ? {} : { subtitle })}
        icon={<Glyph name="users" />}
        iconTone={TileTone.Violet}
      />
      {preview === undefined ? (
        <p className="calibration-note">{TEXTS.card.intro}</p>
      ) : (
        <Learned coordinator={coordinator} preview={preview} names={names} line={line} />
      )}
      {onDecide === undefined ? null : (
        <Button variant={ButtonVariant.Text} icon={<Glyph name="sliders" />} onClick={onDecide}>
          {TEXTS.card.decide}
        </Button>
      )}
      <Button
        ref={reportRef}
        variant={ButtonVariant.Text}
        icon={<Glyph name="arrow-right" />}
        onClick={onReport}
      >
        {TEXTS.card.report}
      </Button>
    </section>
  );
}

function countedText(counted: Loaded<Counted>): string | undefined {
  if (counted.kind === 'loading') {
    return undefined;
  }
  if (counted.kind === 'failed') {
    return counted.message;
  }
  const entry = counted.value;
  return entry === null
    ? TEXTS.card.startingValues
    : TEXTS.card.calibrated(dayText(entry.saved_at), entry.saved_by);
}

function Learned({
  coordinator,
  preview,
  names,
  line,
}: {
  readonly coordinator: PersonId;
  readonly preview: Preview;
  readonly names: CalibrationNames;
  readonly line: number;
}): ReactNode {
  return (
    <>
      <Rows
        title={TEXTS.card.byGroup}
        empty={TEXTS.card.nothingByGroup}
        rows={groupRows(preview)}
        names={names}
        target={names.group}
      />
      <Rows
        title={TEXTS.card.byField}
        empty={TEXTS.card.nothingByField}
        rows={fieldRows(preview)}
        names={names}
        target={names.field}
        ruled
      />
      {preview.flagged_annotators.length === 0 ? null : (
        <Section title={TEXTS.card.flagged}>
          <ul className="calibration-list">
            {preview.flagged_annotators.map((person) => (
              <li key={person}>
                <span className="calibration-list__title">{names.person(person)}</span>
              </li>
            ))}
          </ul>
          <p className="calibration-note">{TEXTS.card.flaggedNote}</p>
        </Section>
      )}
      {preview.drawing_weights.length === 0 ? null : (
        <Section title={TEXTS.card.weights}>
          <ul className="calibration-list">
            {preview.drawing_weights.map((weights) => (
              <li key={weights.person}>
                <span className="calibration-list__title">{names.person(weights.person)}</span>
                <span className="calibration-list__sub">
                  {TEXTS.card.weight(
                    weightText(weights.box_weight),
                    weightText(weights.span_weight),
                  )}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}
      {preview.model_precisions.length === 0 ? null : (
        <Section title={TEXTS.card.precision}>
          <ul className="calibration-list calibration-list--figures">
            {preview.model_precisions.map((each) => (
              <li key={`${each.model}/${each.category}`}>
                <span className="calibration-list__title">
                  {TEXTS.names.model(tail(each.model))} · {names.value(each.category)}
                </span>
                <span className="calibration-list__title">{percent(each.precision)}</span>
              </li>
            ))}
          </ul>
          <p className="calibration-note">{TEXTS.card.precisionNote}</p>
        </Section>
      )}
      {preview.become_final.length + preview.stop_being_final.length === 0 ? (
        <p className="calibration-note">{TEXTS.card.noChanges}</p>
      ) : null}
      {preview.become_final.length === 0 ? null : (
        <Section title={TEXTS.card.becomes}>
          <ChangeList
            changes={preview.become_final}
            words={(change) => TEXTS.change.becomes(sure(change))}
          />
        </Section>
      )}
      {preview.stop_being_final.length === 0 ? null : (
        <Section title={TEXTS.card.stops}>
          <ChangeList
            changes={preview.stop_being_final}
            words={(change) => TEXTS.change.stops(sure(change))}
          />
        </Section>
      )}
      {preview.audit.length === 0 ? null : (
        <Section title={TEXTS.card.audit}>
          <AuditList coordinator={coordinator} findings={preview.audit} names={names} line={line} />
        </Section>
      )}
    </>
  );
}

function Section({
  title,
  ruled = false,
  children,
}: {
  readonly title: string;
  /** Whether a line parts it from the section above, as between the two tables. */
  readonly ruled?: boolean;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <div className={`calibration-section${ruled ? ' calibration-section--ruled' : ''}`}>
      <h3 className="calibration-section__title">{title}</h3>
      {children}
    </div>
  );
}

function Rows({
  title,
  empty,
  rows,
  names,
  target,
  ruled = false,
}: {
  readonly title: string;
  readonly empty: string;
  readonly rows: readonly LearnedRow[];
  readonly names: CalibrationNames;
  readonly target: (id: string) => string;
  readonly ruled?: boolean;
}): ReactNode {
  return (
    <Section title={title} ruled={ruled}>
      {rows.length === 0 ? (
        <p className="calibration-note">{empty}</p>
      ) : (
        <ul className="calibration-rows">
          {rows.map((row) => (
            <li key={`${row.person}/${row.target}`}>
              <span className="calibration-rows__text">
                <span className="calibration-list__title">{names.person(row.person)}</span>
                <span className="calibration-list__sub">{details(row, target(row.target))}</span>
                {row.atBound ? (
                  <>
                    <Badge tone={BadgeTone.Error}>{TEXTS.card.atBound}</Badge>
                    <span className="calibration-list__sub">
                      {TEXTS.card.boundNote(figure(row.reliability))}
                    </span>
                  </>
                ) : null}
              </span>
              <span className="calibration-rows__bar" aria-hidden="true">
                <span
                  data-falls={row.reliability < row.inUse || undefined}
                  style={{ inlineSize: `${String(row.reliability * 100)}%` }}
                />
              </span>
              <span className="calibration-rows__figure">{figure(row.reliability)}</span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function details(row: LearnedRow, target: string): string {
  return [
    target,
    TEXTS.card.record(percent(row.record)),
    TEXTS.card.scores(figure(row.easy), figure(row.hard)),
    TEXTS.card.inUse(figure(row.inUse)),
  ].join(' · ');
}
