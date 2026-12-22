/**
 * How the component tests of the import drive the dialog: open it, choose a model, send and read
 * what left the window.
 */

import { render, screen, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterAll, beforeAll, vi } from 'vitest';

import { LocalApiProvider } from '../api/LocalApiContext.tsx';
import type { FakeLocalApi } from '../api/fake-local-api.ts';
import { MEMBER } from '../screens/models/fixtures.ts';
import { importApi } from '../screens/models/import-fixtures.ts';
import type { ModelImportDeclaration } from '../screens/models/import-model.ts';
import { IMPORT_TEXTS } from '../screens/models/import-texts.ts';
import { Models } from '../screens/models/Models.tsx';

// Radix's select asks the browser for pointer capture and scrolling, and its radio group measures
// each option with a ResizeObserver; jsdom lacks them, so the stand-ins exist only while the
// tests run.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
class SilentResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}
/**
 * Gives jsdom the pointer capture, scrolling and ResizeObserver that Radix asks for, while the
 * tests of the file that calls it run.
 */
export function installBrowserStandIns(): void {
  beforeAll(() => {
    for (const name of POINTER) {
      Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
    }
    vi.stubGlobal('ResizeObserver', SilentResizeObserver);
  });
  afterAll(() => {
    for (const name of POINTER) {
      Reflect.deleteProperty(Element.prototype, name);
    }
    vi.unstubAllGlobals();
  });
}

/** The option of the public detector. */
export const MEGA_OPTION = 'Microsoft AI for Good · MegaDetector v6 · compacto';
/** The option of a public classifier. */
export const SPECIES_OPTION = 'Google · SpeciesNet v4 · estándar';

/** Draws the models screen on a fake core. */
export function arrange(api: FakeLocalApi = importApi()): { api: FakeLocalApi; user: UserEvent } {
  render(
    <LocalApiProvider api={api}>
      <Models member={MEMBER} />
    </LocalApiProvider>,
  );
  return { api, user: userEvent.setup() };
}

/** Opens the dialog from the header button. */
export async function openDialog(user: UserEvent): Promise<HTMLElement> {
  await user.click(await screen.findByRole('button', { name: IMPORT_TEXTS.openHeader }));
  return screen.findByRole('dialog', { name: IMPORT_TEXTS.title });
}

/** Chooses an option of a select of the dialog. */
export async function pick(
  user: UserEvent,
  dialog: HTMLElement,
  label: string | RegExp,
  option: string | RegExp,
): Promise<void> {
  await user.click(within(dialog).getByRole('combobox', { name: label }));
  await user.click(await screen.findByRole('option', { name: option }));
}

/** Chooses the public detector and types its licence, which leaves the dialog complete. */
export async function fillPublicDetector(
  user: UserEvent,
  dialog: HTMLElement,
  licence = 'MIT',
): Promise<void> {
  await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);
  await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }), licence);
  await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
}

/** Presses the button that sends, whose label names what it confirms. */
export async function send(
  user: UserEvent,
  dialog: HTMLElement,
  label: string = IMPORT_TEXTS.submit,
): Promise<void> {
  await user.click(within(dialog).getByRole('button', { name: label }));
}

/** The declarations that the dialog sent to the import, oldest first. */
export function declarationsSent(api: FakeLocalApi): ModelImportDeclaration[] {
  return api.calls
    .filter((call) => call.path === '/models/import_external_model')
    .map((call) => (call.input as { declaration: ModelImportDeclaration }).declaration);
}

/**
 * Keeps the answer of one read back until the returned function runs, for the inputs that
 * `matches` names, so a test sees the dialog while that read is still open.
 */
export function holdRead(
  api: FakeLocalApi,
  path: string,
  matches: (input: unknown) => boolean,
): () => void {
  let release: () => void = () => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  const call = api.call.bind(api);
  api.call = (async (called: string, input: unknown) => {
    if (called === path && matches(input)) {
      await gate;
    }
    return call(called as never, input as never);
  }) as typeof api.call;
  return release;
}

/** The inputs of every call of one operation, oldest first. */
export function callsOf(api: FakeLocalApi, path: string): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}
