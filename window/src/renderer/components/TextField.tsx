/**
 * The text field of the design system, as the Figma frame «Sistema de diseño · Formularios»
 * [72:510] draws it: the label above the field, an example of the format as its placeholder,
 * and an error that says what happened and how to fix it (D-1117).
 *
 * `FieldFrame` holds the label, the optional mark and the message, so the select of
 * `SelectField.tsx` shares them with the text field.
 */

import { type ComponentPropsWithoutRef, type ReactNode, useId } from 'react';

import { Glyph } from './icons.tsx';
import './field.css';

/** The outcome of a check of the field's value, which the screen runs. */
export type FieldCheck =
  /** The value is wrong: a red line, a warning icon and the message under the field. */
  | { readonly kind: 'error'; readonly message: string }
  /**
   * The value is right: a green line and a tick. The message reaches only a screen reader,
   * because the Figma draws no text under a correct field.
   */
  | { readonly kind: 'valid'; readonly message: string }
  /**
   * The value is allowed and has a consequence: an amber line, a warning icon and the message
   * under the field. The field stays valid for assistive tools.
   */
  | { readonly kind: 'warning'; readonly message: string };

// The icon of each outcome, so the state never rests on the colour of the line (D-1106).
const STATE_GLYPHS = {
  error: 'warning-circle',
  valid: 'check-circle',
  warning: 'warning',
} as const;

/**
 * Draws the icon of a check at the end of a field's box, the same one in every control, hidden
 * from assistive tools because the message says it (D-1106).
 *
 * @param props - The outcome of the screen's check, if it ran.
 * @returns The icon, or nothing before a check.
 */
export function FieldState({ check }: { readonly check: FieldCheck | undefined }): ReactNode {
  return check === undefined ? null : (
    <span className={`field__state field__state--${check.kind}`} aria-hidden="true">
      <Glyph name={STATE_GLYPHS[check.kind]} />
    </span>
  );
}

/** What the frame around a control shows. */
export interface FieldFrameProps {
  /** The label above the control, which is also its accessible name. */
  readonly label: string;
  /** The ID of the control, which the label points at. */
  readonly controlId: string;
  /** The ID of the message, which the control names as its description. */
  readonly messageId: string;
  /** Whether the person may leave the field empty; the label then carries «opcional». */
  readonly optional?: boolean | undefined;
  /**
   * Whether the label stays out of sight and reaches only assistive tools. A screen that
   * draws a column header over a column of fields, such as the table of categories of the model
   * import, names each field for a screen reader and leaves the header to show the meaning.
   */
  readonly labelHidden?: boolean | undefined;
  /**
   * A few words after the label that say what the field takes, as «carpeta o unidad» does; the
   * frames set them in the label's row. The control names `hintId` as a description.
   */
  readonly hint?: string | undefined;
  /** The ID of the hint, which the control names as its description. */
  readonly hintId?: string | undefined;
  /** The outcome of the screen's check of the value, if it ran. */
  readonly check?: FieldCheck | undefined;
  /** The control. */
  readonly children: ReactNode;
}

/**
 * Draws the label, the control and the message of one field, 6 px apart.
 *
 * @param props - The label, the IDs that tie the parts together, the check and the control; the
 *     label may stay hidden.
 * @returns A column with the field's parts.
 */
export function FieldFrame({
  label,
  controlId,
  messageId,
  optional = false,
  hint,
  hintId,
  labelHidden = false,
  check,
  children,
}: FieldFrameProps): ReactNode {
  const aside =
    hint === undefined ? null : (
      <span className="field__optional" id={hintId}>
        {hint}
      </span>
    );
  return (
    <div className="field">
      <div className={labelHidden ? 'visually-hidden' : 'field__label-row'}>
        <label className="field__label" htmlFor={controlId}>
          {label}
        </label>
        {optional ? <span className="field__optional">opcional</span> : null}
        {labelHidden ? null : aside}
      </div>
      {children}
      {/* A hidden label leaves its hint in sight, under the control that it describes. */}
      {labelHidden ? aside : null}
      {check?.kind === 'warning' ? (
        <p className="field__message field__message--warning" id={messageId}>
          {check.message}
        </p>
      ) : null}
      {check?.kind === 'error' ? (
        <p className="field__message" id={messageId}>
          {check.message}
        </p>
      ) : null}
      {check?.kind === 'valid' ? (
        <p className="visually-hidden" id={messageId}>
          {check.message}
        </p>
      ) : null}
    </div>
  );
}

/** What a text field shows; every other attribute of an input passes through. */
export interface TextFieldProps extends Omit<
  ComponentPropsWithoutRef<'input'>,
  'className' | 'style' | 'children' | 'id'
> {
  /** The label above the field, which is also its accessible name. */
  readonly label: string;
  /**
   * Whether the person may leave the field empty; the label then carries «opcional», and the
   * browser does not require the input. A field that only a part of its form asks for passes
   * `required={false}` instead, so the browser saves the form and the label stays bare.
   */
  readonly optional?: boolean | undefined;
  /** A few words after the label that say what the field takes, as «carpeta o unidad» does. */
  readonly hint?: string | undefined;
  /** The icon before the value, such as a folder for a path; the label carries the meaning. */
  readonly icon?: ReactNode;
  /** The outcome of the screen's check of the value, if it ran. */
  readonly check?: FieldCheck | undefined;
  /**
   * The ID of the check's message, which a control outside the field names as its description,
   * such as a button that the field holds back. The field makes one when the screen gives none.
   */
  readonly messageId?: string | undefined;
}

/**
 * Draws a text field with its label above it.
 *
 * An error marks the input as invalid and ties the message to it, so a screen reader reads the
 * message with the field; the red line and the icon repeat it for the eye, and the text never
 * rests on colour alone (D-1106).
 *
 * @param props - The label, the optional mark, the icon, the check and the input's attributes.
 * @returns The field's column.
 */
export function TextField({
  label,
  optional = false,
  hint,
  icon,
  check,
  disabled,
  required = !optional,
  'aria-describedby': describedBy,
  messageId: givenMessageId,
  ...rest
}: TextFieldProps): ReactNode {
  const controlId = useId();
  const ownMessageId = useId();
  const messageId = givenMessageId ?? ownMessageId;
  const hintId = useId();
  const state = check?.kind ?? 'plain';
  // A screen may describe the field with a note of its own, such as «Con un nombre y un apellido
  // basta.», and the hint and the check's message join it, so a screen reader reads all of them
  // with the field.
  const descriptions = [
    describedBy,
    hint === undefined ? undefined : hintId,
    check === undefined ? undefined : messageId,
  ].filter((id) => id !== undefined && id !== '');
  return (
    <FieldFrame
      label={label}
      controlId={controlId}
      messageId={messageId}
      optional={optional}
      hint={hint}
      hintId={hintId}
      check={check}
    >
      <div
        className={`field__box field__box--${state}${disabled === true ? ' field__box--disabled' : ''}`}
      >
        {icon === undefined ? null : (
          <span className="field__icon" aria-hidden="true">
            {icon}
          </span>
        )}
        <input
          {...rest}
          id={controlId}
          className="field__input"
          disabled={disabled}
          required={required}
          aria-invalid={check?.kind === 'error' || undefined}
          aria-describedby={descriptions.length === 0 ? undefined : descriptions.join(' ')}
        />
        <FieldState check={check} />
      </div>
    </FieldFrame>
  );
}

/** What a search field shows; every other attribute of an input passes through. */
export interface SearchFieldProps extends Omit<
  ComponentPropsWithoutRef<'input'>,
  'className' | 'style' | 'children' | 'type' | 'placeholder'
> {
  /** What the field searches, such as «Buscar lote»: its example text and accessible name. */
  readonly label: string;
}

/**
 * Draws the search field of a table's bar, the Figma's «campo» [73:375]: a box 240 px wide with a
 * magnifying glass and no label above it.
 *
 * The example text shows the field's purpose to the eye, and the same words name it for a screen
 * reader, which a placeholder alone would not do.
 *
 * @param props - The label and the input's attributes.
 * @returns A search box.
 */
export function SearchField({ label, ...rest }: SearchFieldProps): ReactNode {
  return (
    <div className="field__box search-field">
      <span className="field__icon" aria-hidden="true">
        <Glyph name="search" />
      </span>
      <input
        {...rest}
        type="search"
        className="field__input"
        placeholder={label}
        aria-label={label}
      />
    </div>
  );
}
