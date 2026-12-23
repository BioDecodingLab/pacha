/**
 * What the dialogs of the acts share: their properties, what they report and how they word a
 * refusal.
 *
 * Every dialog asks the core and words its answer. None of them decides whether a date or a state
 * is allowed (C15 of D-1066).
 */

import type { ReactNode, SyntheticEvent } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import type { FailedCall } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import { exceptionOf } from '../cameras/calls.ts';
import { CHANGE_TEXTS, REFUSALS } from './act-texts.ts';
import type { ShownWarnings } from './change-refusal.ts';
import type { DeploymentDetail } from './deployment-view.ts';
import { failureText } from './failure.ts';

/** What an act changed, for the banner above the list. */
export interface ActResult {
  readonly title: string;
  readonly lines: readonly string[];
  /** The restored deployment whose restore can still be undone, or nothing. */
  readonly undo?: { readonly deployment: string; readonly name: string } | undefined;
}

/** What a finished act tells the screen. */
export interface ActDone {
  /** A short notice, for an act whose result the page itself shows. */
  readonly notice?: string | undefined;
  readonly result?: ActResult | undefined;
  /** The deployment to show next: `null` for the first of the list. */
  readonly select?: string | null | undefined;
}

/** What every dialog of an act on one deployment takes. */
export interface ActDialogProps {
  readonly member: PersonId;
  readonly detail: DeploymentDetail;
  /** The deployment's name as the person reads it, such as «ST04 · RIV 201». */
  readonly name: string;
  /** The camera's identifier. */
  readonly camera: string;
  /** Said when another person changed the deployment, so that she repeats her change. */
  readonly stale?: string | undefined;
  readonly onClose: () => void;
  readonly onDone: (done: ActDone) => void;
  /** Reads the deployment again after the core refused a change to an older version. */
  readonly onStale: () => void;
}

/**
 * Words a refused or failed act.
 *
 * @param result - The failed call.
 * @returns The sentence of the refusal that the operation names, or the shared failure text.
 */
export function refusalText(result: FailedCall): string {
  const exception = exceptionOf(result);
  return exception !== undefined && Object.hasOwn(REFUSALS, exception)
    ? REFUSALS[exception as keyof typeof REFUSALS]
    : failureText(result);
}

/**
 * Submits a dialog's form without leaving the page.
 *
 * @param send - The act.
 * @returns The handler of the form's submission.
 */
export function submitted(send: () => Promise<void>): (event: SyntheticEvent) => void {
  return (event) => {
    event.preventDefault();
    void send();
  };
}

/**
 * Writes a control's name above it, for a control that only names itself to a screen reader.
 *
 * The frames draw these names, and the segmented control of the design system draws none. The
 * copy is hidden from a screen reader, which already reads the control's own name.
 *
 * @param props - The name and the control.
 * @returns The name over the control.
 */
export function Labelled({
  label,
  wide = false,
  children,
}: {
  readonly label: string;
  /** Whether the control takes the whole width of the dialog, as its frame draws it. */
  readonly wide?: boolean;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <div className={`deployments__labelled${wide ? ' deployments__labelled--wide' : ''}`}>
      <span aria-hidden="true">{label}</span>
      {children}
    </div>
  );
}

/**
 * Lists what each warning of a change says, and asks her to confirm it.
 *
 * @param props - The warnings that the person reads.
 * @returns The banner.
 */
export function WarningBanner({ warnings }: { readonly warnings: ShownWarnings }): ReactNode {
  return (
    <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
      <ul className="deployments__lines">
        {warnings.lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      <p>{CHANGE_TEXTS.confirmWarning}</p>
    </Banner>
  );
}
