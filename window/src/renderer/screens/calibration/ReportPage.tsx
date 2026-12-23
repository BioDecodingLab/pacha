/**
 * The page «Informe de validación» of UC-47 V2 (frame 895:119685): how each of the four methods
 * decides the sequences that experts checked at random, and how much the experts agree.
 */

import { type ReactNode, useEffect, useRef } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { failureText } from '../consensus-rule/calls.ts';
import { formatNumber } from '../consensus-rule/rule-view.ts';
import { monthName, percent } from './calibration-view.ts';
import type { CalibrationNames } from './calls.ts';
import { METHODS, TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type Report = Schemas['ValidationReport'];

/** What the report needs beside its own figures. */
export interface ReportContext {
  readonly names: CalibrationNames;
  /** Writes a species that the report names by its scientific name. */
  readonly species: (scientificName: string) => string;
}

/** The report, with the points that the detector's «nada» has in the rule in force. */
interface ReportData {
  readonly figures: Report;
  readonly detectorPoints: number;
}

/**
 * Reads the report and draws it.
 *
 * @param props - The person who reads, what the report needs and the way back.
 * @returns The page, which takes the focus when it appears.
 */
export function ReportPage({
  coordinator,
  context,
  onBack,
}: {
  readonly coordinator: PersonId;
  readonly context: ReportContext;
  readonly onBack: () => void;
}): ReactNode {
  const api = useLocalApi();
  const page = useRef<HTMLDivElement>(null);
  useEffect(() => {
    page.current?.focus();
  }, []);
  const read = useLoaded<ReportData>(async () => {
    // The core computes the report under the rule in force, which may be newer than the one on
    // the page, and the report names no version. So the detector's points are read with it.
    const [report, rule] = await Promise.all([
      api.call('/annotation/get_validation_report', { coordinator }),
      api.call('/annotation/get_consensus_rule', { coordinator }),
    ]);
    if (report.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(report) };
    }
    if (rule.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(rule) };
    }
    const detectorPoints = rule.answer.parameters.detector_blank_weight;
    return { kind: 'ready', value: { figures: report.answer, detectorPoints } };
  }, coordinator);
  const { report } = TEXTS;
  return (
    <div className="calibration-page" ref={page} tabIndex={-1}>
      <PageHeader
        title={report.title}
        {...(read.kind === 'ready' && read.value.figures.sequences > 0
          ? { description: report.description(read.value.figures.sequences) }
          : {})}
        actions={
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="arrow-u-up-left" />}
            onClick={onBack}
          >
            {report.back}
          </Button>
        }
      />
      {read.kind === 'loading' ? (
        <p className="calibration-note" role="status">
          {report.loading}
        </p>
      ) : null}
      {read.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {read.message}
        </Banner>
      ) : null}
      {read.kind === 'ready' ? (
        <div className="calibration-columns">
          <Accuracy figures={read.value.figures} context={context} />
          <Experts
            figures={read.value.figures}
            context={context}
            detectorPoints={read.value.detectorPoints}
          />
        </div>
      ) : null}
    </div>
  );
}

function Accuracy({
  figures,
  context,
}: {
  readonly figures: Report;
  readonly context: ReportContext;
}): ReactNode {
  const { report } = TEXTS;
  return (
    <section className="rule-card" aria-label={report.accuracy}>
      <CardHeader
        title={report.accuracy}
        subtitle={report.accuracyNote(figures.sequences)}
        icon={<Glyph name="chart-bar" />}
        iconTone={TileTone.Success}
      />
      {figures.sequences === 0 ? (
        <p className="calibration-note">{report.nothingChecked}</p>
      ) : (
        <Methods figures={figures} context={context} />
      )}
    </section>
  );
}

// Each method's figures over the whole period, then month by month and species by species
// (UC-47 V2, D-724, D-740).
function Methods({
  figures,
  context,
}: {
  readonly figures: Report;
  readonly context: ReportContext;
}): ReactNode {
  const { report } = TEXTS;
  const { accepted_proposal: accepted, chosen_by_people: chosen } = figures.confirmation_by_kind;
  const months = [...new Set(figures.months.map((each) => each.month))].toSorted().map((month) => ({
    title: monthName(month),
    rows: figures.months
      .filter((each) => each.month === month)
      .map(({ method, accuracy }) => ({ method, measure: accuracy })),
  }));
  const species = [
    ...new Set(
      figures.methods.flatMap((each) => each.recall_per_species.map((one) => one.species)),
    ),
  ]
    .toSorted()
    .map((name) => ({
      title: context.species(name),
      rows: figures.methods.flatMap((each) =>
        each.recall_per_species
          .filter((one) => one.species === name)
          .map((one) => ({ method: each.method, measure: one.recall })),
      ),
    }));
  return (
    <>
      <table className="calibration-table">
        <thead>
          <tr>
            <th scope="col">{report.method}</th>
            <th scope="col">{report.hit}</th>
            <th scope="col">{report.interval}</th>
          </tr>
        </thead>
        <tbody>
          {figures.methods.map((each) => (
            <tr key={each.method}>
              <th scope="row">
                {METHODS[each.method].name}
                {METHODS[each.method].note === '' ? null : (
                  <span className="calibration-list__sub">{METHODS[each.method].note}</span>
                )}
              </th>
              <td>{percent(each.accuracy.value)}</td>
              <td>{between(each.accuracy)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <table className="calibration-table">
        <caption>{report.others}</caption>
        <thead>
          <tr>
            <th scope="col">{report.method}</th>
            <th scope="col">{report.missed}</th>
            <th scope="col">{report.answers}</th>
            <th scope="col">{report.confidence}</th>
          </tr>
        </thead>
        <tbody>
          {figures.methods.map((each) => (
            <tr key={each.method}>
              <th scope="row">{METHODS[each.method].name}</th>
              <td>{each.missed_animals}</td>
              <td>{each.answers_per_final_field}</td>
              <td>
                {each.confidence_fit === null ? report.noConfidence : percent(each.confidence_fit)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Grouped caption={report.monthly} share={report.hit} groups={months} />
      <p className="calibration-note">
        {accepted === null
          ? report.confirmed.noAccepted
          : report.confirmed.accepted(...shares(accepted))}
      </p>
      <p className="calibration-note">
        {chosen === null ? report.confirmed.noChosen : report.confirmed.chosen(...shares(chosen))}
      </p>
      {species.length === 0 ? null : (
        <Grouped caption={report.recall} share={report.recallShare} groups={species} />
      )}
    </>
  );
}

// A measure's value and the two ends of its 95 % interval, as the sentences take them (D-740).
function shares(measure: Schemas['IntervalMeasure']): [string, string, string] {
  return [percent(measure.value), percent(measure.low), percent(measure.high)];
}

function between(measure: Schemas['IntervalMeasure']): string {
  return TEXTS.report.between(percent(measure.low), percent(measure.high));
}

/** One share of each method, in groups such as the months or the species. */
function Grouped({
  caption,
  share,
  groups,
}: {
  readonly caption: string;
  readonly share: string;
  readonly groups: readonly {
    readonly title: string;
    readonly rows: readonly {
      readonly method: Schemas['ValidationMethod'];
      readonly measure: Schemas['IntervalMeasure'];
    }[];
  }[];
}): ReactNode {
  const { report } = TEXTS;
  return (
    <table className="calibration-table">
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">{report.method}</th>
          <th scope="col">{share}</th>
          <th scope="col">{report.interval}</th>
        </tr>
      </thead>
      {groups.map((group) => (
        <tbody key={group.title}>
          <tr>
            <th scope="rowgroup" colSpan={3}>
              {group.title}
            </th>
          </tr>
          {group.rows.map((row) => (
            <tr key={row.method}>
              <th scope="row">{METHODS[row.method].name}</th>
              <td>{percent(row.measure.value)}</td>
              <td>{between(row.measure)}</td>
            </tr>
          ))}
        </tbody>
      ))}
    </table>
  );
}

function Experts({
  figures,
  context,
  detectorPoints,
}: {
  readonly figures: Report;
  readonly context: ReportContext;
  readonly detectorPoints: number;
}): ReactNode {
  const { report } = TEXTS;
  const { detector_misses: misses, expert_agreement: experts } = figures;
  return (
    <section className="rule-card" aria-label={report.experts}>
      <CardHeader
        title={report.experts}
        {...(experts.length === 0 ? {} : { subtitle: report.expertsNote })}
        icon={<Glyph name="users" />}
        iconTone={TileTone.Violet}
      />
      {experts.length === 0 ? (
        <p className="calibration-note">{report.noExperts}</p>
      ) : (
        <>
          <p className="calibration-note">{report.expertsCompared}</p>
          <ul className="calibration-list calibration-list--figures">
            {experts.map((each) => (
              <li key={each.expert}>
                <span className="calibration-list__title">{context.names.person(each.expert)}</span>
                <span className="calibration-list__figure">
                  <span className="calibration-list__title">
                    {report.agreed(each.agreed, each.compared)}
                  </span>
                  <span className="calibration-list__sub">
                    {report.agreement(...shares(each.agreement))}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      {experts.length === 2 ? <p className="calibration-note">{report.twoExperts}</p> : null}
      {figures.sequences === 0 ? null : (
        <>
          <p className="calibration-note">
            {report.detector(
              formatNumber(misses.threshold),
              misses.by_day.missed,
              misses.by_day.animal_sequences,
              misses.at_night.missed,
              misses.at_night.animal_sequences,
            )}{' '}
            {report.detectorVote(formatNumber(detectorPoints, 2))}
          </p>
          <p className="calibration-note">{report.strict(figures.strict_rule_fields)}</p>
        </>
      )}
      {figures.below_validation_size ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          {report.small(figures.sequences)}
        </Banner>
      ) : null}
    </section>
  );
}
