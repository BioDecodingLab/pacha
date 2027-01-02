/** The species identified individually on the species list (D-284). */

import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import type { SignedInPerson } from '../../api/sign-in.tsx';
import {
  confirmInDialog,
  dialog,
  onEachTest,
  openFields,
  openSpecies,
  press,
  sent,
  UPDATE,
} from '../../testing/fields-pages.tsx';
import { answered, COORDINATOR, FieldsCore, refused, SPECIES } from './fixtures.ts';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';

onEachTest();

const KEPT = '/annotation/list_individuals';
const BEAR = 'Tremarctos ornatus';
const TAPIR = 'Tapirus pinchaque';

const saving = (): FieldsCore => new FieldsCore().answer(UPDATE, answered(undefined));

const keeping = (count: number): FieldsCore =>
  saving().answer(KEPT, answered(Array.from({ length: count }, () => ({}))));

const openEntry = async (scientific: string): Promise<void> => {
  await userEvent.click(screen.getByRole('button', { name: new RegExp(`^${scientific}`, 'u') }));
};

const toggle = (): HTMLElement => within(dialog()).getByRole('switch', { name: TEXTS.identified });

const nameInput = (): HTMLElement => within(dialog()).getByRole('textbox', { name: TEXTS.name });

// The changes that the calls of the update carried, which name only what the switch changed.
const changes = (api: FieldsCore): unknown[] =>
  sent(api, UPDATE).map((input) => (input as { readonly changes: unknown }).changes);

async function openListed(
  api: FieldsCore,
  scientific: string = BEAR,
  person: SignedInPerson = COORDINATOR,
): Promise<void> {
  await openSpecies(api, person);
  await openEntry(scientific);
}

describe('the species identified individually (D-284)', () => {
  it('marks the row of a listed species and no other', async () => {
    await openSpecies(new FieldsCore());

    const marks = screen.getAllByRole('img', { name: TEXTS.identified });

    expect(marks).toHaveLength(1);
    expect(marks[0]?.closest('li')?.textContent).toContain(BEAR);
  });

  it('puts a species on the list at once with the keyboard', async () => {
    const api = saving();
    await openListed(api, TAPIR);
    expect(toggle()).not.toBeChecked();

    toggle().focus();
    await userEvent.keyboard(' ');

    expect(changes(api)).toEqual([
      expect.objectContaining({ species_joining_list: ['s-tapir'], species_leaving_list: [] }),
    ]);
  });

  it('asks before a species with individuals leaves the list, and gives their number', async () => {
    const api = keeping(4);
    await openListed(api);
    expect(toggle()).toBeChecked();

    await userEvent.click(toggle());

    expect(within(dialog()).getByText(TEXTS.leaveCounted(4))).toBeVisible();
    expect(changes(api)).toEqual([]);
    await confirmInDialog(TEXTS.leaveConfirm);
    expect(changes(api)).toEqual([
      expect.objectContaining({ species_joining_list: [], species_leaving_list: ['s-oso'] }),
    ]);
  });

  it('keeps the species on the list when she cancels, with the focus on the switch', async () => {
    const api = keeping(1);
    await openListed(api);
    toggle().focus();
    await userEvent.keyboard(' ');

    await userEvent.keyboard('{Escape}');

    await waitFor(() => {
      expect(toggle()).toHaveFocus();
    });
    expect(changes(api)).toEqual([]);
  });

  it('asks the catalogue for every individual of the species', async () => {
    const api = keeping(4);
    await openListed(api);

    await userEvent.click(toggle());

    expect(sent(api, KEPT)).toEqual([
      { expert: COORDINATOR.person, species: 's-oso', characteristics: [] },
    ]);
  });

  it.each([
    [
      1,
      'El catálogo guarda 1 individuo de esta especie. Dejará de verse hasta que la especie vuelva a la lista.',
    ],
    [
      4,
      'El catálogo guarda 4 individuos de esta especie. Dejarán de verse hasta que la especie vuelva a la lista.',
    ],
  ])('words the confirmation for a count of %i', async (count, sentence) => {
    await openListed(keeping(count));

    await userEvent.click(toggle());

    expect(within(dialog()).getByText(sentence)).toBeVisible();
  });

  it('saves the name that she typed together with the switch', async () => {
    const api = saving();
    await openListed(api, TAPIR);
    await userEvent.clear(nameInput());
    await userEvent.type(nameInput(), 'Danta de montaña');

    await userEvent.click(toggle());

    expect(changes(api)).toEqual([
      expect.objectContaining({
        species_joining_list: ['s-tapir'],
        text_changes: [expect.objectContaining({ purpose: 'name', text: 'Danta de montaña' })],
      }),
    ]);
  });

  it('keeps the name that she typed through a cancel and sends it when she confirms', async () => {
    const api = keeping(4);
    await openListed(api);
    await userEvent.clear(nameInput());
    await userEvent.type(nameInput(), 'Ukumari');
    await userEvent.click(toggle());
    await userEvent.keyboard('{Escape}');
    expect(nameInput()).toHaveValue('Ukumari');

    await userEvent.click(toggle());
    await confirmInDialog(TEXTS.leaveConfirm);

    expect(changes(api)).toEqual([
      expect.objectContaining({
        species_leaving_list: ['s-oso'],
        text_changes: [expect.objectContaining({ purpose: 'name', text: 'Ukumari' })],
      }),
    ]);
  });

  it('names the holder of a name that she typed before she turned the switch', async () => {
    const api = new FieldsCore()
      .answer(UPDATE, refused('NameAlreadyHeld'))
      .answer(
        '/annotation/get_name_holder',
        answered({ field: 'Especie', value: 'Oso andino', retired: false }),
      );
    await openListed(api, TAPIR);
    await userEvent.clear(nameInput());
    await userEvent.type(nameInput(), 'Oso andino');

    await userEvent.click(toggle());

    const holder = TEXTS.nameHeldValue('Oso andino', 'Oso andino', 'Especie');
    expect(await within(dialog()).findByText(holder)).toBeVisible();
  });

  it('takes a species without individuals off the list at once', async () => {
    const api = keeping(0);
    await openListed(api);

    await userEvent.click(toggle());

    expect(changes(api)).toEqual([expect.objectContaining({ species_leaving_list: ['s-oso'] })]);
  });

  it('asks without the number, and reads no catalogue, when she is no expert', async () => {
    const api = saving();
    await openListed(api, BEAR, { ...COORDINATOR, roles: ['coordinator'] });

    await userEvent.click(toggle());

    expect(within(dialog()).getByText(TEXTS.leaveUncounted)).toBeVisible();
    expect(sent(api, KEPT)).toEqual([]);
    expect(changes(api)).toEqual([]);
  });

  it('says why when the individuals cannot be read for another reason', async () => {
    const api = saving().answer(KEPT, refused('StoreUnavailable', 503));
    await openListed(api);

    await userEvent.click(toggle());

    expect(await within(dialog()).findByText(TEXTS.failures.unavailable)).toBeVisible();
    expect(changes(api)).toEqual([]);
  });

  it('lets the core answer for a species that someone else took off the list', async () => {
    const api = new FieldsCore()
      .answer(KEPT, refused('UnknownIdentifier', 404))
      .answer(UPDATE, refused('FieldChangedMeanwhile'));
    await openListed(api);

    await userEvent.click(toggle());

    expect(await screen.findByText(TEXTS.changedMeanwhile)).toBeVisible();
    expect(changes(api)).toEqual([expect.objectContaining({ species_leaving_list: ['s-oso'] })]);
  });

  it('says why a species did not leave after she confirmed', async () => {
    const api = keeping(4).answer(UPDATE, refused('StoreUnavailable', 503));
    await openListed(api);
    await userEvent.click(toggle());

    await confirmInDialog(TEXTS.leaveConfirm);

    expect(await screen.findByText(TEXTS.failures.unavailable)).toBeVisible();
  });

  it('says that another field holds the name of the individual field', async () => {
    const api = new FieldsCore().answer(UPDATE, refused('NameAlreadyHeld'));
    await openListed(api, TAPIR);

    await userEvent.click(toggle());

    expect(await within(dialog()).findByText(TEXTS.individualNameHeld)).toBeVisible();
  });

  it('offers no switch for a value of a list field', async () => {
    await openFields(new FieldsCore());

    await press('Cambiar «Come»');

    expect(within(dialog()).queryByRole('switch')).not.toBeInTheDocument();
  });

  it('offers no switch to turn on a field that PACHA keeps fixed', async () => {
    await openSpecies(new FieldsCore([{ ...SPECIES, fixed: true }]));

    await openEntry(TAPIR);

    expect(toggle()).toBeDisabled();
  });

  it('lets a retired species leave the list and keeps it from joining', async () => {
    const retired = SPECIES.values.map((each) => ({ ...each, status: 'Retired' as const }));
    await openSpecies(new FieldsCore([{ ...SPECIES, values: retired }]));

    await openEntry(TAPIR);
    expect(toggle()).toBeDisabled();
    await press(TEXTS.cancel);
    await openEntry(BEAR);
    expect(toggle()).toBeEnabled();
  });
});
