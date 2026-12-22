/**
 * The card «Parámetros» of the rule page: every parameter of UC-37 main.1 in the groups of frame
 * 793:106668, the settings of the organisation's fields and the species section (D-692).
 */

import { Fragment, type ReactNode, useState } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Switch } from '../../components/Switch.tsx';
import type { NameState, RuleData } from './calls.ts';
import { Help, Marks, NumberInput, ParameterRow } from './ParameterRow.tsx';
import {
  formatNumber,
  GROUPS,
  type NumberLimits,
  rangeEnds,
  type ScalarName,
  type ScalarShape,
  scaleOf,
} from './rule-view.ts';
import { SpeciesSection, type SpeciesSectionProps } from './SpeciesSection.tsx';
import { GROUP_TITLES, PARAMETERS, TEXTS } from './texts.ts';

// One agreeing answer makes a restricted field Final unless she asks for more (D-955).
const RECOMMENDED_AGREEMENTS = 1;

/** What the card shows and does. */
export interface ParameterCardProps extends Omit<SpeciesSectionProps, 'names'> {
  /** Says which version's values the card shows. */
  readonly subtitle: string;
  /** The values that the marks «antes …» compare hers with. */
  readonly compared: RuleData['version']['parameters'];
  /** Counts the times that every input took its value again. */
  readonly edition: number;
  /** Called when every input must take its value again, over a text that is no number. */
  readonly onRetake: () => void;
  readonly infos: RuleData['infos'];
  readonly names: NameState;
  /** What the core says is wrong, by the name of the parameter. */
  readonly errors: ReadonlyMap<string, string>;
  /** Called when a text starts or stops being a number. */
  readonly onBroken: (name: string, broken: boolean) => void;
  /** The buttons at the foot of the card, as frame 793:106668 draws them. */
  readonly footer: ReactNode;
}

/**
 * Names a field as the organisation does, or plainly while the core gives no name.
 *
 * @param names - The names.
 * @param field - The field's identifier.
 * @returns The name.
 */
export function fieldName(names: NameState, field: string): string {
  return (names.kind === 'ready' ? names.value.fields.get(field) : undefined) ?? TEXTS.aField;
}

/**
 * Draws the card of the parameters.
 *
 * @param props - The values, the ranges, the errors, the names and the handlers.
 * @returns The card.
 */
export function ParameterCard(props: ParameterCardProps): ReactNode {
  const { subtitle, infos, base, draft, onDraft, errors, onBroken, names, footer } = props;
  const { compared, edition, onRetake } = props;
  const info = new Map(infos.map((each) => [each.parameter, each]));
  const recommendedOf = (name: ScalarName): number => info.get(name)?.default ?? Number(base[name]);
  const apart = [...Object.values(GROUPS).flat(), { name: 'individual_needs_expert' } as const]
    .map((each) => each.name)
    .filter((name) => Number(draft[name]) !== recommendedOf(name));
  const agreementsApart = draft.restricted_field_agreements.filter(
    (each) => each.agreeing_answers !== RECOMMENDED_AGREEMENTS,
  ).length;
  const count = apart.length + agreementsApart;
  const restoreAll = (): void => {
    onRetake();
    onDraft({
      ...draft,
      ...Object.fromEntries(
        apart.map((name) => [
          name,
          name === 'individual_needs_expert' ? recommendedOf(name) === 1 : recommendedOf(name),
        ]),
      ),
      restricted_field_agreements: draft.restricted_field_agreements.map((each) => ({
        ...each,
        agreeing_answers: RECOMMENDED_AGREEMENTS,
      })),
    });
  };
  const rows = (shapes: readonly ScalarShape[]): ReactNode =>
    shapes.map((shape) => (
      <ParameterRow
        key={shape.name}
        shape={shape}
        value={Number(draft[shape.name])}
        recommended={recommendedOf(shape.name)}
        before={
          draft[shape.name] === compared[shape.name] ? undefined : Number(compared[shape.name])
        }
        range={info.get(shape.name)?.range}
        error={errors.get(shape.name)}
        onValue={(value) => {
          onDraft({ ...draft, [shape.name]: value });
        }}
        onBroken={(broken) => {
          onBroken(shape.name, broken);
        }}
      />
    ));
  const group = (key: keyof typeof GROUPS, ...parts: ReactNode[]): ReactNode => (
    <section className="rule-group" aria-labelledby={`rule-${key}`}>
      <h3 id={`rule-${key}`}>{GROUP_TITLES[key]}</h3>
      {parts.length === 0 ? rows(GROUPS[key]) : parts}
    </section>
  );
  const individual = PARAMETERS.individual_needs_expert;
  const recommendedIndividual = recommendedOf('individual_needs_expert') === 1;
  const heldIndividual = compared.individual_needs_expert;
  const [afterAnswers, ...expertRows] = GROUPS.experts;
  return (
    <section className="rule-card" aria-label={TEXTS.parameters}>
      <CardHeader title={TEXTS.parameters} subtitle={subtitle} icon={<Glyph name="sliders" />} />
      <p className="rule-note">{TEXTS.intro}</p>
      <div className="rule-param__marks rule-param__marks--spread">
        <span>{count === 0 ? TEXTS.allRecommended : TEXTS.apart(count)}</span>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="arrow-counter-clockwise" />}
          onClick={restoreAll}
        >
          {TEXTS.restoreAll}
        </Button>
      </div>
      {/* A new edition remounts the values alone, so the button above that asked for it keeps
          the focus. */}
      <Fragment key={edition}>
        {group('confidence')}
        {group('people')}
        {group('weights')}
        {group(
          'experts',
          <Fragment key="answers">{rows([afterAnswers])}</Fragment>,
          <div
            key="individual"
            className={`rule-param${draft.individual_needs_expert === heldIndividual ? '' : ' rule-param--changed'}`}
          >
            <span className="rule-param__label">
              <Switch
                label={individual.label}
                checked={draft.individual_needs_expert}
                onCheckedChange={(checked) => {
                  onDraft({ ...draft, individual_needs_expert: checked });
                }}
              />
              <Help label={individual.label} definition={individual.definition} />
            </span>
            <p className="rule-note">{individual.effect}</p>
            <Marks
              label={individual.label}
              isRecommended={draft.individual_needs_expert === recommendedIndividual}
              recommended={recommendedIndividual ? TEXTS.yes : TEXTS.no}
              before={
                draft.individual_needs_expert === heldIndividual
                  ? undefined
                  : heldIndividual
                    ? TEXTS.yes
                    : TEXTS.no
              }
              onRestore={() => {
                onDraft({ ...draft, individual_needs_expert: recommendedIndividual });
              }}
            />
          </div>,
          <Fragment key="rows">{rows(expertRows)}</Fragment>,
          <h4 key="flag">{TEXTS.flagTitle}</h4>,
          <p key="flag-note" className="rule-note">
            {TEXTS.flag}
          </p>,
          <p key="waiver" className="rule-note">
            {TEXTS.waiver}
          </p>,
        )}
        {group(
          'count',
          <Fragment key="rows">{rows(GROUPS.count)}</Fragment>,
          <Restricted key="restricted" {...props} />,
        )}
        <NumberFields {...props} />
        {group('audit')}
        <SpeciesSection {...props} names={names} />
        {group(
          'boxes',
          <p key="note" className="rule-note">
            {TEXTS.boxesNote}
          </p>,
          <Fragment key="rows">{rows(GROUPS.boxes)}</Fragment>,
          <h4 key="weight">{TEXTS.boxWeightTitle}</h4>,
          <p key="weight-note" className="rule-note">
            {TEXTS.boxWeight}
          </p>,
          <h4 key="presence">{TEXTS.boxPresenceTitle}</h4>,
          <p key="presence-note" className="rule-note">
            {TEXTS.boxPresence}
          </p>,
          <p key="median" className="rule-note">
            {TEXTS.boxMedian}
          </p>,
        )}
      </Fragment>
      {footer}
    </section>
  );
}

function Restricted({
  compared,
  draft,
  onDraft,
  names,
  errors,
  onBroken,
}: ParameterCardProps): ReactNode {
  if (draft.restricted_field_agreements.length === 0) {
    return <p className="rule-note">{TEXTS.noRestricted}</p>;
  }
  return (
    <>
      <h4>{TEXTS.restricted}</h4>
      {names.kind === 'notBuilt' ? <p className="rule-note">{TEXTS.notBuilt}</p> : null}
      {draft.restricted_field_agreements.map((each) => {
        const label = TEXTS.agreements(fieldName(names, each.field));
        const key = `restricted_field_agreements[${each.field}].agreeing_answers`;
        const held = compared.restricted_field_agreements.find(
          (other) => other.field === each.field,
        );
        const changed = held !== undefined && held.agreeing_answers !== each.agreeing_answers;
        const set = (value: number): void => {
          onDraft({
            ...draft,
            restricted_field_agreements: draft.restricted_field_agreements.map((other) =>
              other.field === each.field ? { ...other, agreeing_answers: value } : other,
            ),
          });
        };
        return (
          <div key={each.field} className={`rule-param${changed ? ' rule-param--changed' : ''}`}>
            <NumberRow
              help={<Help label={label} definition={TEXTS.agreementsDefinition} />}
              label={label}
              value={each.agreeing_answers}
              error={errors.get(key)}
              onBroken={(broken) => {
                onBroken(key, broken);
              }}
              onValue={set}
            />
            <p className="rule-note">{TEXTS.agreementsEffect}</p>
            <Marks
              label={label}
              isRecommended={each.agreeing_answers === RECOMMENDED_AGREEMENTS}
              recommended={String(RECOMMENDED_AGREEMENTS)}
              before={changed ? String(held.agreeing_answers) : undefined}
              onRestore={() => {
                set(RECOMMENDED_AGREEMENTS);
              }}
            />
          </div>
        );
      })}
    </>
  );
}

function NumberRow({
  label,
  value,
  error,
  decimals,
  onValue,
  onBroken,
  short,
  help,
  before,
}: {
  readonly label: string;
  readonly value: number | null;
  readonly error: string | undefined;
  readonly decimals?: number | undefined;
  readonly onValue: (value: number) => void;
  readonly onBroken: (broken: boolean) => void;
  readonly short?: string | undefined;
  /** The question mark beside the label. */
  readonly help?: ReactNode;
  /** The replaced value as the page writes it, which also marks the input as changed. */
  readonly before?: string | undefined;
}): ReactNode {
  const [broken, setBroken] = useState(false);
  const message = broken ? TEXTS.notANumber : error;
  const errorId = `rule-error-${label.replaceAll(/\W/g, '-')}`;
  return (
    <div className={`rule-number${before === undefined ? '' : ' rule-param--changed'}`}>
      <span className="rule-param__label">
        <span aria-hidden="true">{short ?? label}</span>
        {help}
      </span>
      <NumberInput
        label={label}
        value={value}
        decimals={decimals}
        errorId={message === undefined ? undefined : errorId}
        onValue={onValue}
        onBroken={(next) => {
          setBroken(next);
          onBroken(next);
        }}
      />
      {message === undefined ? null : (
        <p className="rule-error" id={errorId}>
          <Glyph name="warning-circle" />
          {message}
        </p>
      )}
      {before === undefined ? null : <Badge tone={BadgeTone.Warning}>{TEXTS.before(before)}</Badge>}
    </div>
  );
}

function NumberFields({
  base,
  compared,
  draft,
  onDraft,
  names,
  errors,
  onBroken,
}: ParameterCardProps): ReactNode {
  const set = (field: string, change: Partial<NumberLimits>): void => {
    onDraft({
      ...draft,
      number_field_limits: draft.number_field_limits.map((each) =>
        each.field === field ? { ...each, ...change } : each,
      ),
    });
  };
  const written = (limits: NumberLimits): string => {
    const unit = names.kind === 'ready' ? names.value.units.get(limits.field) : undefined;
    return TEXTS.fieldRange(
      formatNumber(limits.range_low),
      Number.isFinite(limits.range_high) ? formatNumber(limits.range_high) : '∞',
      unit === undefined ? '' : ` ${unit}`,
      formatNumber(limits.tolerance),
    );
  };
  return (
    <section className="rule-group" aria-labelledby="rule-numbers">
      <h3 id="rule-numbers">{TEXTS.numberFields}</h3>
      {draft.number_field_limits.length === 0 ? (
        <p className="rule-note">{TEXTS.noNumberFields}</p>
      ) : (
        <p className="rule-note">{TEXTS.numberNote}</p>
      )}
      {names.kind === 'notBuilt' && draft.number_field_limits.length > 0 ? (
        <p className="rule-note">{TEXTS.notBuilt}</p>
      ) : null}
      {draft.number_field_limits.map((limits) => {
        const name = fieldName(names, limits.field);
        const held = base.number_field_limits.find((each) => each.field === limits.field);
        const old = compared.number_field_limits.find((each) => each.field === limits.field);
        // An end with no maximum reaches the window as an empty value.
        const replaced = (part: 'range_low' | 'range_high' | 'tolerance'): string | undefined => {
          if (old === undefined || old[part] === limits[part]) {
            return undefined;
          }
          return Number.isFinite(old[part]) ? formatNumber(old[part]) : TEXTS.noMaximum;
        };
        const parts = [
          ['range_low', TEXTS.lowest(name), TEXTS.lowestShort],
          ['range_high', TEXTS.highest(name), TEXTS.highestShort],
          ['tolerance', TEXTS.tolerance(name), TEXTS.toleranceShort],
        ] as const;
        return (
          <div key={limits.field} className="rule-param">
            <h4>{name}</h4>
            {held === undefined ? null : <p className="rule-note">{written(held)}</p>}
            <div className="rule-pair">
              {parts.map(([part, label, short]) => {
                const key = `number_field_limits[${limits.field}].${part}`;
                return (
                  <NumberRow
                    key={part}
                    label={label}
                    short={short}
                    value={Number.isFinite(limits[part]) ? limits[part] : null}
                    decimals={0}
                    error={errors.get(key)}
                    before={replaced(part)}
                    onValue={(value) => {
                      set(limits.field, { [part]: value });
                    }}
                    onBroken={(broken) => {
                      onBroken(key, broken);
                    }}
                  />
                );
              })}
            </div>
          </div>
        );
      })}
    </section>
  );
}

/**
 * Names a parameter as the core writes it, a field's setting included, such as
 * number_field_limits[<field>].tolerance.
 *
 * @param parameter - The parameter.
 * @param names - The names of the organisation's fields.
 * @returns The label that the page gives it.
 */
export function parameterLabel(parameter: string, names: NameState): string {
  const [, kind, field = '', part = ''] =
    /^(number_field_limits|restricted_field_agreements)\[([^\]]+)\]\.(\w+)$/.exec(parameter) ?? [];
  if (kind === undefined) {
    return parameter in PARAMETERS ? PARAMETERS[parameter as ScalarName].label : parameter;
  }
  const name = fieldName(names, field);
  const texts: Record<string, string> = {
    range_low: TEXTS.lowest(name),
    range_high: TEXTS.highest(name),
    tolerance: TEXTS.tolerance(name),
    agreeing_answers: TEXTS.agreements(name),
  };
  return texts[part] ?? name;
}

/**
 * Words the range of a violation that the core reports, in the unit of its input.
 *
 * @param violation - The violation of the core.
 * @param names - The names of the organisation's fields.
 * @returns The sentence that names the parameter and its range, and the parameter it depends on.
 */
export function violationText(
  violation: { parameter: string; range: string; dependent_on: string | null },
  names: NameState,
): string {
  const written = (value: number): string => formatNumber(value * scaleOf(violation.parameter));
  const label = parameterLabel(violation.parameter, names);
  const ends = rangeEnds(violation.range);
  const below = /^any value below (-?[\d.]+)$/.exec(violation.range)?.[1];
  const sentence =
    ends !== undefined
      ? TEXTS.between(label, written(ends[0]), written(ends[1]))
      : below === undefined
        ? `${label}: ${violation.range}.`
        : TEXTS.below(label, written(Number(below)));
  return violation.dependent_on === null
    ? sentence
    : `${sentence} ${TEXTS.dependsOn(parameterLabel(violation.dependent_on, names))}`;
}
