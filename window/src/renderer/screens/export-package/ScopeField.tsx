/**
 * The field «Alcance» of frame 58:5368: a closed field that opens a list of the organisation's
 * surveys, each ticked or not, so a package holds one survey, several or all (UC-11 main step 1).
 *
 * The list is a Radix Primitives menu, so the arrow keys move in it, Space ticks a survey and
 * Escape closes it and gives the focus back to the field (D-1106). The Figma draws the closed
 * field with its caret only, so the open list takes the look of the design system's menus
 * (D-1117).
 */

import { DropdownMenu } from 'radix-ui';
import { type ReactNode, useId } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { type FieldCheck, FieldFrame } from '../../components/TextField.tsx';
import { type SurveyId, surveyId, type SurveyItem } from './export-form.ts';
import { scopeValue, surveyLabel, tickAll, tickSurvey } from './scope-view.ts';
import { TEXTS } from './texts.ts';

import '../../components/field.css';
import '../../components/menu.css';

/** What the field shows and does. */
export interface ScopeFieldProps {
  /** Every survey of the organisation, in the order that the list shows them. */
  readonly surveys: readonly SurveyItem[];
  /** The surveys now chosen. */
  readonly chosen: readonly SurveyId[];
  /** Called with the chosen surveys, in the order of the list. */
  readonly onChange: (chosen: readonly SurveyId[]) => void;
  /** The error of the field, if a check found one. */
  readonly check?: FieldCheck | undefined;
}

/**
 * Draws the scope's field and its list.
 *
 * @param props - The surveys, the chosen ones, the change handler and the check.
 * @returns The field's column.
 */
export function ScopeField({ surveys, chosen, onChange, check }: ScopeFieldProps): ReactNode {
  const controlId = useId();
  const messageId = useId();
  const hintId = useId();
  const valueId = useId();
  const value = scopeValue(chosen, surveys);
  const every = surveys.length > 0 && chosen.length === surveys.length;
  // The value reaches a screen reader as a description of the button, because the label names it
  // and a native label outranks the button's own text.
  const descriptions = [
    value === undefined ? undefined : valueId,
    hintId,
    check === undefined ? undefined : messageId,
  ].filter((id) => id !== undefined);
  return (
    <FieldFrame
      label={TEXTS.scope}
      controlId={controlId}
      messageId={messageId}
      hint={TEXTS.scopeHint}
      hintId={hintId}
      check={check}
    >
      <DropdownMenu.Root>
        <DropdownMenu.Trigger
          id={controlId}
          className={`field__box field__box--select${check === undefined ? '' : ` field__box--${check.kind}`}`}
          data-placeholder={value === undefined ? '' : undefined}
          aria-invalid={check?.kind === 'error' || undefined}
          aria-describedby={descriptions.join(' ')}
        >
          <span className="field__value" id={valueId}>
            {value ?? TEXTS.scopePlaceholder}
          </span>
          <span className="field__caret" aria-hidden="true">
            <Glyph name="caret-down" />
          </span>
          {check === undefined ? null : (
            <span className={`field__state field__state--${check.kind}`} aria-hidden="true">
              <Glyph name={check.kind === 'error' ? 'warning-circle' : 'check-circle'} />
            </span>
          )}
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content className="menu" align="start" sideOffset={6}>
            <DropdownMenu.CheckboxItem
              className="menu__item"
              checked={every}
              onCheckedChange={(ticked) => {
                onChange(tickAll(surveys, ticked));
              }}
              // The list stays open after a tick, so the person can tick several surveys.
              onSelect={(event) => {
                event.preventDefault();
              }}
            >
              <span className="menu__box" aria-hidden="true">
                <DropdownMenu.ItemIndicator>
                  <Glyph name="check" />
                </DropdownMenu.ItemIndicator>
              </span>
              {TEXTS.scopeAll}
            </DropdownMenu.CheckboxItem>
            {surveys.map((survey) => {
              const id = surveyId(survey.survey);
              return (
                <DropdownMenu.CheckboxItem
                  key={survey.survey}
                  className="menu__item"
                  checked={chosen.includes(id)}
                  onCheckedChange={(ticked) => {
                    onChange(tickSurvey(surveys, chosen, id, ticked));
                  }}
                  onSelect={(event) => {
                    event.preventDefault();
                  }}
                >
                  <span className="menu__box" aria-hidden="true">
                    <DropdownMenu.ItemIndicator>
                      <Glyph name="check" />
                    </DropdownMenu.ItemIndicator>
                  </span>
                  {surveyLabel(survey)}
                </DropdownMenu.CheckboxItem>
              );
            })}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
    </FieldFrame>
  );
}
