/**
 * What the values she is setting would do: the warning of a rule that the active people cannot
 * meet, what each case asks of them, and the fields, batches and assignments that would change
 * (frames 793:107601, 795:107553 and 795:108533; UC-37 main.2, E4 and E5, D-945, D-690).
 *
 * The page shows what the core derives and computes no state of a field. A row names its
 * sequence through the sequence's view, and her answers stay hidden until she shows them after a
 * warning (D-744, D-787, D-1018).
 */

import { type ReactNode, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { ConfirmDialog, DialogTone } from '../../components/ConfirmDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { failureText, type NameState } from './calls.ts';
import { fieldName } from './ParameterCard.tsx';
import {
  type Change,
  formatNumber,
  GROUPS,
  percentDown,
  type RuleParameters,
  scaleOf,
} from './rule-view.ts';
import { speciesText } from './SpeciesSection.tsx';
import { CASES, PARAMETERS, TEXTS } from './texts.ts';
import { type Sequences, useSequences } from './use-sequences.ts';

type Schemas = components['schemas'];
type FieldEffect = Schemas['FieldEffect'];
type Preview = Schemas['RulePreview'];
type Warning = Schemas['FeasibilityWarning'];

// The effect of a change may name thousands of fields, and each row on screen reads its
// sequence, so a list opens a few rows at a time (D-1114).
export const ROWS_AT_A_TIME = 5;

/** What the effect shows. */
export interface EffectSectionProps {
  readonly coordinator: PersonId;
  /** Whether she also holds the expert role, which decides how she shows hidden answers. */
  readonly isExpert: boolean;
  readonly preview: Preview;
  readonly warning: Warning | null;
  readonly changes: readonly Change[];
  readonly draft: RuleParameters;
  readonly names: NameState;
  readonly onChangeValue: () => void;
  /** The buttons at the foot of the effect's card, as frame 793:107601 draws them. */
  readonly footer: ReactNode;
}

/**
 * Words one change of her draft.
 *
 * @param change - The change.
 * @param draft - Her parameters.
 * @param names - The names of species and fields.
 * @returns The words, such as «Confianza objetivo 0,95 → 0,975».
 */
export function changeText(change: Change, draft: RuleParameters, names: NameState): string {
  const species = (id: string): string =>
    speciesText(names.kind === 'ready' ? names.value.species.get(id) : undefined);
  switch (change.kind) {
    case 'scalar': {
      const scale = scaleOf(change.name);
      const written = (value: number | boolean): string => {
        if (typeof value === 'boolean') {
          return value ? TEXTS.yes : TEXTS.no;
        }
        return formatNumber(value * scale);
      };
      return `${PARAMETERS[change.name].label} ${written(change.before)} → ${written(draft[change.name])}`;
    }
    case 'species':
      return TEXTS.changeSpecies(
        change.added.map(species).join(', '),
        change.removed.map(species).join(', '),
      );
    case 'categories':
      return TEXTS.changeCategories(species(change.species));
    case 'number':
      return TEXTS.changeNumber(fieldName(names, change.field));
    case 'agreements':
      return TEXTS.changeAgreements(fieldName(names, change.field));
    case 'proposals':
      return TEXTS.changeProposals(change.count);
  }
}

/**
 * Draws the effect.
 *
 * @param props - The preview, the warning, her changes, the names and the handlers.
 * @returns The cards.
 */
export function EffectSection(props: EffectSectionProps): ReactNode {
  const { preview, warning, changes, draft, names, coordinator, onChangeValue, footer } = props;
  const [rows, setRows] = useState({ becoming: ROWS_AT_A_TIME, leaving: ROWS_AT_A_TIME });
  const { effect } = preview;
  const becoming = effect.becoming_final.slice(0, rows.becoming);
  const leaving = effect.leaving_final.slice(0, rows.leaving);
  const sequences = useSequences(coordinator, [
    ...new Set([...becoming, ...leaving].map((row) => row.sequence)),
  ]);
  const table = (
    key: 'becoming' | 'leaving',
    title: string,
    all: readonly FieldEffect[],
    shown: readonly FieldEffect[],
  ): ReactNode => (
    <section className="rule-group" aria-label={title}>
      <h3>{title}</h3>
      {all.length === 0 ? (
        <p className="rule-note">{TEXTS.none}</p>
      ) : (
        <table className="rule-table" aria-label={title}>
          <thead>
            <tr>
              <th scope="col">{TEXTS.columns.field}</th>
              <th scope="col">{TEXTS.columns.value}</th>
              <th scope="col">{TEXTS.columns.now}</th>
              <th scope="col">{TEXTS.columns.then}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row, index) => (
              <EffectRow
                key={`${row.sequence} ${row.field} ${String(index)}`}
                {...props}
                row={row}
                isFinalNow={key === 'leaving'}
                sequences={sequences}
              />
            ))}
          </tbody>
        </table>
      )}
      {all.length > shown.length ? (
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="caret-down" />}
          aria-label={`${TEXTS.more}: ${title}`}
          onClick={() => {
            setRows({ ...rows, [key]: rows[key] + ROWS_AT_A_TIME });
          }}
        >
          {TEXTS.more}
        </Button>
      ) : null}
    </section>
  );
  const list = (title: string, lines: readonly string[]): ReactNode =>
    lines.length === 0 ? null : (
      <>
        <h4>{title}</h4>
        <ul className="rule-lines" aria-label={title}>
          {lines.map((line, index) => (
            <li key={`${String(index)} ${line}`}>{line}</li>
          ))}
        </ul>
      </>
    );
  const removed = changes.flatMap((change) => (change.kind === 'species' ? change.removed : []));
  // A change that could touch a list never reads as «Ninguna» over an empty one (D-1114). The
  // core lists no narrowed number field before version 0.5.0. It does list the boxes and the
  // stations, whose sentence issue #1004 corrects.
  const touchesBoxes = changes.some(
    (change) =>
      !(change.kind === 'scalar' && GROUPS.audit.some((each) => each.name === change.name)),
  );
  const touchesRanges = changes.some((change) => change.kind === 'number');
  const touchesStations = changes.some(
    (change) => change.kind === 'species' || change.kind === 'categories',
  );
  const untouched = (touched: boolean, none: string): string =>
    touched ? TEXTS.notCalculated : none;
  return (
    <>
      <Requirements preview={preview} draft={draft} />
      <section className="rule-card" aria-label={TEXTS.effect}>
        <CardHeader title={TEXTS.effect} icon={<Glyph name="eye" />} />
        <Badge tone={BadgeTone.Info}>{TEXTS.unconfirmed}</Badge>
        <p>
          {changes.length === 0
            ? TEXTS.noChanges
            : TEXTS.changes(
                changes.length,
                changes.map((each) => changeText(each, draft, names)).join(' · '),
              )}
        </p>
        <p className="rule-note">{TEXTS.method}</p>
        {warning === null ? null : (
          <FeasibilityBanner warning={warning} draft={draft} onChange={onChangeValue} />
        )}
        {table(
          'becoming',
          TEXTS.becoming(effect.becoming_final.length),
          effect.becoming_final,
          becoming,
        )}
        {table(
          'leaving',
          TEXTS.leaving(effect.leaving_final.length),
          effect.leaving_final,
          leaving,
        )}
        <section className="rule-group rule-group--card" aria-label={TEXTS.batches}>
          <h3>{TEXTS.batches}</h3>
          {effect.batches_needing_more.length +
            effect.batches_holding_more.length +
            effect.assignments_becoming_complete.length ===
          0 ? (
            <p className="rule-note">{TEXTS.none}</p>
          ) : null}
          {list(
            TEXTS.needing,
            effect.batches_needing_more.map((each) =>
              TEXTS.needingLine(each.batch, each.people_difference),
            ),
          )}
          {list(
            TEXTS.holding,
            effect.batches_holding_more.map((each) =>
              TEXTS.holdingLine(each.batch, -each.people_difference),
            ),
          )}
          {list(
            TEXTS.completing,
            effect.assignments_becoming_complete.map((each) =>
              TEXTS.completingLine(each.person, each.batch),
            ),
          )}
        </section>
        <section className="rule-group" aria-label={TEXTS.boxes}>
          <h3>{TEXTS.boxes}</h3>
          <p className="rule-note">
            {effect.boxes_changing.length > 0
              ? TEXTS.boxCount(effect.boxes_changing.length)
              : untouched(touchesBoxes, TEXTS.noBoxes)}
          </p>
        </section>
        <section
          className="rule-group"
          aria-label={TEXTS.sequences(effect.sequences_done_changing.length)}
        >
          <h3>{TEXTS.sequences(effect.sequences_done_changing.length)}</h3>
          <p className="rule-note">
            {effect.sequences_done_changing.length === 0
              ? TEXTS.noSequences
              : effect.sequences_done_changing
                  .map((each) => TEXTS.sequenceLine(each.becomes_done))
                  .join(' · ')}
          </p>
        </section>
        <section className="rule-group" aria-label={TEXTS.narrowed}>
          <h3>{TEXTS.narrowed}</h3>
          <p className="rule-note">
            {effect.number_fields_leaving_final.length > 0
              ? TEXTS.fieldCount(effect.number_fields_leaving_final.length)
              : touchesRanges
                ? TEXTS.narrowedInLaterVersion
                : TEXTS.noNarrowed}
          </p>
        </section>
        <section className="rule-group rule-group--card" aria-label={TEXTS.stations}>
          <h3>{TEXTS.stations}</h3>
          <p className="rule-note">
            {effect.stations_changing.length > 0
              ? TEXTS.stationCount(effect.stations_changing.length)
              : untouched(touchesStations, TEXTS.noStations)}
          </p>
          {removed.length === 0 ? null : (
            <ul className="rule-lines" aria-label={TEXTS.stations}>
              <li>{TEXTS.protectedStays}</li>
              {removed.map((id) => (
                <li key={id}>
                  {TEXTS.removedSpecies(
                    speciesText(names.kind === 'ready' ? names.value.species.get(id) : undefined),
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
        {footer}
      </section>
    </>
  );
}

function FeasibilityBanner({
  warning,
  draft,
  onChange,
}: {
  readonly warning: Warning;
  readonly draft: RuleParameters;
  readonly onChange: () => void;
}): ReactNode {
  const {
    kind,
    fields_waiting_for_expert: expert,
    fields_waiting_on_coordinators_list: list,
  } = warning;
  return (
    <section aria-label={TEXTS.warningTitle}>
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
        <span className="rule-notice">
          <span>
            <strong>{TEXTS.warningTitle}. </strong>
            {[
              kind === 'AnnotatorsCannotFinishFields'
                ? TEXTS.annotatorsShort
                : TEXTS.sensitiveShort(
                    draft.sensitive_species_experts,
                    draft.annotators_beside_one_expert,
                  ),
              list > 0 ? TEXTS.onList(list) : '',
              expert > 0 ? TEXTS.forExpert(expert) : '',
              kind === 'AnnotatorsCannotFinishFields' ? TEXTS.keepOrChange : '',
            ]
              .filter((part) => part !== '')
              .join(' ')}
          </span>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="arrow-counter-clockwise" />}
            onClick={onChange}
          >
            {TEXTS.changeValue}
          </Button>
        </span>
      </Banner>
    </section>
  );
}

function Requirements({
  preview,
  draft,
}: {
  readonly preview: Preview;
  readonly draft: RuleParameters;
}): ReactNode {
  const against = (each: Schemas['FinalityRequirement']): string => {
    switch (each.case) {
      case 'Blank':
        return TEXTS.againstBlank;
      case 'SensitiveSpeciesSpeciesWithoutExpert':
        return TEXTS.againstAnnotators(each.disagreement);
      case 'OrdinarySpecies':
      case 'SensitiveSpeciesSpeciesWithExpert':
      case 'SensitiveSpeciesCountSexOrLifeStage':
        return each.disagreement === 0
          ? TEXTS.againstAnnotators(0)
          : TEXTS.against(each.disagreement, draft.answers_before_experts);
    }
  };
  return (
    <section className="rule-card" aria-label={TEXTS.requirements}>
      <CardHeader title={TEXTS.requirements} icon={<Glyph name="check-circle" />} />
      <p className="rule-note">{TEXTS.requirementsNote}</p>
      <dl className="rule-vote">
        {preview.requirements.map((each) => (
          <div key={each.case}>
            <dt>{CASES[each.case]}</dt>
            <dd>
              {(each.case === 'Blank' ? TEXTS.needsBlank : TEXTS.needs)(
                each.combinations
                  .map((mix) => TEXTS.mix(mix.experts, mix.annotators, percentDown(mix.confidence)))
                  .join(TEXTS.or),
              )}{' '}
              {against(each)}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function EffectRow({
  row,
  isFinalNow,
  sequences,
  coordinator,
  isExpert,
  names,
}: EffectSectionProps & {
  readonly row: FieldEffect;
  readonly isFinalNow: boolean;
  readonly sequences: Sequences;
}): ReactNode {
  const api = useLocalApi();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const view = sequences.views.get(row.sequence);
  const field =
    view?.kind === 'ready' ? view.value.fields.find((each) => each.field === row.field) : undefined;
  const code = view?.kind === 'ready' ? view.value.code : TEXTS.loadingRow;
  const label = `${code}, ${fieldName(names, row.field)}`;
  const show = async (): Promise<void> => {
    if (field === undefined) {
      return;
    }
    setBusy(true);
    const result = isExpert
      ? await api.call('/annotation/open_field_answers', {
          coordinator,
          fields_of_a_sequence: field.fields_of_a_sequence,
        })
      : await api.call('/annotation/open_sequence_answers', {
          coordinator,
          sequence: row.sequence,
        });
    setBusy(false);
    setAsking(false);
    if (result.outcome === CallOutcome.Done) {
      setFailure(undefined);
      sequences.reread(row.sequence);
    } else {
      setFailure(failureText(result));
    }
  };
  let value: ReactNode = TEXTS.loadingRow;
  if (view?.kind === 'failed') {
    value = TEXTS.unreadRow;
  } else if (field?.answers === null) {
    value = (
      <>
        <span>{TEXTS.hidden}</span>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="eye" />}
          aria-label={TEXTS.show(label)}
          onClick={() => {
            setAsking(true);
          }}
        >
          {TEXTS.showShort}
        </Button>
      </>
    );
  } else if (field?.answers) {
    const counted = new Map<string, number>();
    for (const answer of field.answers.filter((each) => each.counted)) {
      const word = TEXTS.kinds.get(answer.value) ?? answer.value;
      counted.set(word, (counted.get(word) ?? 0) + 1);
    }
    value =
      counted.size === 0
        ? TEXTS.noAnswers
        : [...counted].map(([each, count]) => TEXTS.answered(each, count)).join(' · ');
  }
  const state = (final: boolean): ReactNode => (
    <Badge tone={final ? BadgeTone.Success : BadgeTone.Warning}>
      {final ? TEXTS.isFinal : TEXTS.needsPeople}
    </Badge>
  );
  return (
    <tr>
      <th scope="row">
        {code}
        <span className="rule-note">{fieldName(names, row.field)}</span>
      </th>
      <td data-label={TEXTS.columns.value}>
        {value}
        {failure === undefined ? null : (
          <p className="rule-error" role="alert">
            {failure}
          </p>
        )}
        <ConfirmDialog
          open={asking}
          onOpenChange={setAsking}
          tone={DialogTone.Plain}
          icon={<Glyph name="eye" />}
          title={TEXTS.showTitle}
          description={isExpert ? TEXTS.showExpert : TEXTS.showOwn}
          confirmLabel={TEXTS.showShort}
          confirmIcon={<Glyph name="eye" />}
          busy={busy}
          onConfirm={() => {
            void show();
          }}
        />
      </td>
      <td data-label={TEXTS.columns.now}>{state(isFinalNow)}</td>
      <td data-label={TEXTS.columns.then}>
        {state(!isFinalNow)}
        <span className="rule-note">
          {TEXTS.sure(percentDown(row.sureness), percentDown(row.asked))}
        </span>
      </td>
    </tr>
  );
}
