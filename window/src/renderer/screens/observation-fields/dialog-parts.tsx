/** What the dialogs of the fields and the restricted mark share: refusals, buttons and radios. */

import { type ReactNode, useId } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';

/**
 * Shows why the core refused an act, beside the form that she can correct and send again.
 *
 * @param props - The refusal, or none.
 * @returns The alert.
 */
export function Failure({ message }: { readonly message: string | undefined }): ReactNode {
  return message === undefined ? null : (
    <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
      {message}
    </Banner>
  );
}

/**
 * Draws «Cancelar» and the button that sends the form.
 *
 * @param props - What closes the dialog, the sending button's words and glyph, and whether it
 *     waits or is off.
 * @returns The bar of a dialog.
 */
export function DialogFooter({
  onClose,
  confirm,
  icon = 'check',
  busy = false,
  disabled = false,
}: {
  readonly onClose: () => void;
  readonly confirm: string;
  readonly icon?: 'check' | 'lock';
  readonly busy?: boolean;
  readonly disabled?: boolean;
}): ReactNode {
  return (
    <ActionBar placement={ActionBarPlacement.Dialog}>
      <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
        {TEXTS.cancel}
      </Button>
      <Button
        variant={ButtonVariant.Primary}
        icon={<Glyph name={icon} />}
        type="submit"
        busy={busy}
        disabled={disabled}
      >
        {confirm}
      </Button>
    </ActionBar>
  );
}

/**
 * Draws a group of radio buttons, as frames 925:144851 and 237:74670 do.
 *
 * @param props - The visible question, the options and the chosen one.
 * @returns The group.
 */
export function Radios<Choice extends string>({
  legend,
  options,
  value,
  onValueChange,
}: {
  readonly legend: string;
  readonly options: readonly {
    readonly value: Choice;
    readonly label: string;
    readonly note?: string;
    readonly disabled?: boolean;
  }[];
  readonly value: Choice;
  readonly onValueChange: (value: Choice) => void;
}): ReactNode {
  const name = useId();
  return (
    <fieldset className="fields-radios">
      <legend className="fields-label">{legend}</legend>
      {options.map((option) => (
        <label key={option.value}>
          <input
            type="radio"
            name={name}
            checked={value === option.value}
            disabled={option.disabled}
            onChange={() => {
              onValueChange(option.value);
            }}
          />
          <span>
            <span className="fields-value-name">{option.label}</span>
            {option.note === undefined ? null : ` ${option.note}`}
          </span>
        </label>
      ))}
    </fieldset>
  );
}
