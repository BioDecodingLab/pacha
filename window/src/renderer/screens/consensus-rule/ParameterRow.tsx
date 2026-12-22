/**
 * One parameter of the rule with one value: its label and help, its number input and slider, the
 * line that says what it changes and whether it is the recommended value (frame 793:106668,
 * UC-37 main.1, D-692).
 */

import { Popover } from 'radix-ui';
import { type ReactNode, useEffect, useEffectEvent, useId, useState } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Slider } from '../../components/Slider.tsx';
import { formatNumber, parseNumber, pointsOf, rangeEnds, type ScalarShape } from './rule-view.ts';
import { PARAMETERS, TEXTS, UNITS } from './texts.ts';

/** What a number input shows and reports. */
export interface NumberInputProps {
  /** The accessible name of the input. */
  readonly label: string;
  /** The value, in the unit that the input shows; null shows an empty input. */
  readonly value: number | null;
  /** Called with each number that she types. */
  readonly onValue: (value: number) => void;
  /** Called when the text starts or stops being a number. */
  readonly onBroken: (broken: boolean) => void;
  readonly decimals?: number | undefined;
  readonly errorId?: string | undefined;
}

/**
 * Draws an input that keeps what she types while it is not yet a number.
 *
 * @param props - The label, the value, the handlers and the identifier of its error.
 * @returns The input.
 */
export function NumberInput({
  label,
  value,
  onValue,
  onBroken,
  decimals = 0,
  errorId,
}: NumberInputProps): ReactNode {
  const shown = (of: number | null): string => (of === null ? '' : formatNumber(of, decimals));
  const [text, setText] = useState(() => shown(value));
  const [seen, setSeen] = useState(value);
  // React's pattern for state that follows a prop: a value that changed elsewhere, such as
  // «Volver al recomendado», replaces the text, and her own typing does not.
  if (seen !== value) {
    setSeen(value);
    setText(shown(value));
  }
  const broken = parseNumber(text) === undefined && !(value === null && text === '');
  // The page keeps the set of broken inputs, which an input may change only after it renders.
  const report = useEffectEvent(onBroken);
  useEffect(() => {
    report(broken);
  }, [broken]);
  return (
    <input
      className="rule-input"
      type="text"
      inputMode="decimal"
      aria-label={label}
      aria-invalid={broken || errorId !== undefined || undefined}
      aria-describedby={errorId}
      value={text}
      onChange={(event) => {
        setText(event.target.value);
        const next = parseNumber(event.target.value);
        if (next !== undefined) {
          setSeen(next);
          onValue(next);
        }
      }}
    />
  );
}

/**
 * Draws the question mark that opens what a parameter is and its range.
 *
 * @param props - The parameter's label, its definition and its range.
 * @returns The button and its popover.
 */
export function Help({
  label,
  definition,
  range,
}: {
  readonly label: string;
  readonly definition: string;
  readonly range?: string | undefined;
}): ReactNode {
  return (
    <Popover.Root>
      <Popover.Trigger className="rule-help" aria-label={TEXTS.about(label)}>
        <Glyph name="question" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className="rule-help__content" sideOffset={4} aria-label={label}>
          <p>{definition}</p>
          {range === undefined ? null : <p>{range}</p>}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/** What one parameter's row shows. */
export interface ParameterRowProps {
  readonly shape: ScalarShape;
  /** Her value, as the core holds it. */
  readonly value: number;
  /** The value that PACHA recommends. */
  readonly recommended: number;
  /** The value of the version in force, when hers differs from it. */
  readonly before: number | undefined;
  /** The range as the core writes it for the version in force. */
  readonly range: string | undefined;
  /** What the core says is wrong with her value. */
  readonly error: string | undefined;
  readonly onValue: (value: number) => void;
  readonly onBroken: (broken: boolean) => void;
}

/**
 * Draws one parameter.
 *
 * @param props - The parameter's shape, values, range, error and handlers.
 * @returns The row.
 */
export function ParameterRow({
  shape,
  value,
  recommended,
  before,
  range,
  error,
  onValue,
  onBroken,
}: ParameterRowProps): ReactNode {
  const { label, definition, effect } = PARAMETERS[shape.name];
  const errorId = useId();
  const [broken, setBroken] = useState(false);
  const { scale, decimals } = shape;
  const written = (of: number): string => formatNumber(of * scale, decimals);
  // A scaled share such as 0.07 × 100 carries a binary remainder, which six decimals drop.
  const shown = Number((value * scale).toFixed(6));
  const set = (next: number): void => {
    onValue(Number((next / scale).toFixed(8)));
  };
  const ends = range === undefined ? undefined : rangeEnds(range);
  const points = shape.points === undefined ? undefined : pointsOf(value);
  const unit = UNITS[shape.name];
  const message = broken ? TEXTS.notANumber : error;
  return (
    <div className={`rule-param${before === undefined ? '' : ' rule-param--changed'}`}>
      <div className="rule-param__head">
        <span className="rule-param__label">
          {label}
          <Help
            label={label}
            definition={definition}
            range={ends === undefined ? undefined : TEXTS.range(written(ends[0]), written(ends[1]))}
          />
        </span>
        <span className="rule-param__value">
          <NumberInput
            label={label}
            value={shown}
            decimals={decimals}
            errorId={message === undefined ? undefined : errorId}
            onValue={set}
            onBroken={(next) => {
              setBroken(next);
              onBroken(next);
            }}
          />
          {unit === undefined ? null : <span className="rule-unit">{unit}</span>}
        </span>
      </div>
      {ends === undefined ? null : (
        <div className="rule-param__slider">
          <Slider
            label={label}
            value={shown}
            min={ends[0] * scale}
            max={ends[1] * scale}
            step={shape.step}
            formatValue={(of) => formatNumber(of, decimals)}
            onValueChange={set}
          />
        </div>
      )}
      {message === undefined ? null : (
        <p className="rule-error" id={errorId}>
          <Glyph name="warning-circle" />
          {message}
        </p>
      )}
      <p className="rule-note">
        {points === undefined
          ? ''
          : `${shape.points === 'lead' ? TEXTS.lead(points) : TEXTS.perAnswer(points)} · `}
        {effect}
      </p>
      <Marks
        label={label}
        isRecommended={value === recommended}
        recommended={written(recommended)}
        before={before === undefined ? undefined : written(before)}
        onRestore={() => {
          onValue(recommended);
        }}
      />
    </div>
  );
}

/** What the marks under one parameter show. */
export interface MarksProps {
  /** The parameter's label. */
  readonly label: string;
  /** Whether her value is the recommended one. */
  readonly isRecommended: boolean;
  /** The recommended value as the page writes it. */
  readonly recommended: string;
  /** The value of the version in force as the page writes it, when hers differs from it. */
  readonly before: string | undefined;
  readonly onRestore: () => void;
}

/**
 * Draws whether a value is the recommended one, the button that restores it and the value of
 * the version in force (UC-37 main.1, D-692).
 *
 * @param props - The label, the two values and the handler.
 * @returns The marks.
 */
export function Marks({
  label,
  isRecommended,
  recommended,
  before,
  onRestore,
}: MarksProps): ReactNode {
  return (
    <div className="rule-param__marks">
      {isRecommended ? (
        <Badge tone={BadgeTone.Success} icon={<Glyph name="check" />}>
          {TEXTS.recommended}
        </Badge>
      ) : (
        <>
          <Badge tone={BadgeTone.Warning}>{TEXTS.recommendedIs(recommended)}</Badge>
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="arrow-counter-clockwise" />}
            aria-label={TEXTS.restore(label)}
            onClick={onRestore}
          >
            {TEXTS.restoreShort}
          </Button>
        </>
      )}
      {before === undefined ? null : <Badge tone={BadgeTone.Warning}>{TEXTS.before(before)}</Badge>}
    </div>
  );
}
