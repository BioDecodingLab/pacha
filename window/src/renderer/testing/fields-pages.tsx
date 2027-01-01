/**
 * What the component tests of UC-43 share: the two pages on a fake core and the acts on them.
 */

import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, vi } from 'vitest';

import { LocalApiProvider } from '../api/LocalApiContext.tsx';
import type { SignedInPerson } from '../api/sign-in.tsx';
import { COORDINATOR, type FieldsCore } from '../screens/observation-fields/fixtures.ts';
import { ObservationFields } from '../screens/observation-fields/ObservationFields.tsx';
import { SpeciesList } from '../screens/observation-fields/SpeciesList.tsx';
import { EveryPart } from './every-part.tsx';
import { renderWithAnswers } from './render-with-answers.ts';

export const ADD = '/annotation/add_field_values';
export const RESULT = '/annotation/get_value_import_result';
export const UPDATE = '/annotation/update_observation_field';

export async function openFields(
  api: FieldsCore,
  person: SignedInPerson = COORDINATOR,
): Promise<void> {
  await renderWithAnswers(() => {
    render(
      <LocalApiProvider api={api}>
        <ObservationFields person={person} />
      </LocalApiProvider>,
      // The page's tests cover the acts of the mark too, which the window hides until 0.4.0.
      { wrapper: EveryPart },
    );
  });
}

export async function openSpecies(
  api: FieldsCore,
  person: SignedInPerson = COORDINATOR,
): Promise<void> {
  await renderWithAnswers(() => {
    render(
      <LocalApiProvider api={api}>
        <SpeciesList person={person} />
      </LocalApiProvider>,
    );
  });
}

export const sent = (api: FieldsCore, path: string): unknown[] =>
  api.calls.filter((call) => call.path === path).map((call) => call.input);

export async function press(name: string): Promise<void> {
  await userEvent.click(screen.getByRole('button', { name }));
}

export async function type(label: string, text: string): Promise<void> {
  await userEvent.type(screen.getByRole('textbox', { name: label }), text);
}

export const dialog = (): HTMLElement => screen.getByRole('dialog');

export async function confirmInDialog(name: string): Promise<void> {
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name }));
}

// jsdom has no ResizeObserver, which a Radix control of the dialogs reads.
Element.prototype.hasPointerCapture = (): boolean => false;
Element.prototype.scrollIntoView = (): void => undefined;

class SilentResizeObserver {
  observe(): void {
    // jsdom draws nothing, so nothing changes size.
  }
  unobserve(): void {
    // Nothing was observed.
  }
  disconnect(): void {
    // Nothing was observed.
  }
}

/** Stands in for what jsdom lacks, and clears the address after each test. */
export function onEachTest(): void {
  beforeEach(() => {
    vi.stubGlobal('ResizeObserver', SilentResizeObserver);
  });

  afterEach(() => {
    window.location.hash = '';
    vi.unstubAllGlobals();
  });
}

export const fieldRow = (name: RegExp): HTMLElement =>
  within(screen.getByRole('region', { name: 'Campos' })).getByRole('button', { name });
