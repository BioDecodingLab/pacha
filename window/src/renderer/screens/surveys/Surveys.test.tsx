import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { OperationInput, OperationPath, OperationResult } from '../../api/local-api.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { CampaignsScreen } from '../deployments/CampaignsScreen.tsx';
import {
  ADDITION_CHANGE,
  conflict,
  DELETED,
  done,
  EXPERT_SURVEY,
  MEMBER,
  PEOPLE,
  READER_SURVEY,
  REMOVAL_CHANGE,
  SURVEY,
  surveysApi,
  TO_ADD,
  TODAY,
} from './fixtures.ts';
import { Surveys, type SurveysProps } from './Surveys.tsx';
import { SurveyAccess } from './survey-view.ts';
import { FAILURE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

// Radix's select asks the browser for pointer capture and scrolls its options into view, and its
// radio group measures itself with ResizeObserver; jsdom lacks all four, so the stand-ins exist
// only while these tests run.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
class StillObserver {
  observe(): void {
    // jsdom draws nothing, so no size ever changes.
  }
  unobserve(): void {
    // Nothing is observed.
  }
  disconnect(): void {
    // Nothing is observed.
  }
}
beforeAll(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  Object.defineProperty(globalThis, 'ResizeObserver', { value: StillObserver, configurable: true });
});
afterAll(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  Reflect.deleteProperty(globalThis, 'ResizeObserver');
});

function show(
  api: FakeLocalApi,
  props: Partial<SurveysProps> = {},
): { readonly user: ReturnType<typeof userEvent.setup> } {
  // No pause between keys, so a form of several fields types in a few milliseconds.
  const user = userEvent.setup({ delay: null });
  render(
    <LocalApiProvider api={api}>
      <Surveys member={MEMBER} access={SurveyAccess.Coordinator} today={TODAY} {...props} />
    </LocalApiProvider>,
  );
  return { user };
}

// RIV20-2001, the deployment that the scenario of UC-35 E3 removes.
const REMOVED = SURVEY.deployments?.[6] ?? {
  deployment: '',
  code: 'RIV20-2001',
  state: 'Archived' as const,
  nights_counted: 12,
};

function calls(api: FakeLocalApi, path: string): readonly unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

function updates(api: FakeLocalApi): readonly OperationInput<'/field_register/update_survey'>[] {
  return calls(
    api,
    '/field_register/update_survey',
  ) as OperationInput<'/field_register/update_survey'>[];
}

// Changes the fake core when the screen first calls an operation, as another computer changes
// the survey between two reads of a dialog.
function onFirstCall(api: FakeLocalApi, path: OperationPath, change: () => void): void {
  const call = api.call.bind(api);
  let pending = true;
  api.call = <Q extends OperationPath>(
    target: Q,
    input: OperationInput<Q>,
  ): Promise<OperationResult<Q>> => {
    if (pending && target === path) {
      pending = false;
      change();
    }
    return call(target, input);
  };
}

async function notice(text: string | RegExp): Promise<void> {
  const region = await screen.findByRole('region', { name: /Avisos breves/ });
  expect(await within(region).findByText(text)).toBeInTheDocument();
}

type User = ReturnType<typeof userEvent.setup>;

// One change that the person makes in an open dialog.
type Change = (user: User, dialog: HTMLElement) => Promise<void>;

function retype(label: string, date: string): Change {
  return async (user, dialog) => {
    await user.clear(within(dialog).getByLabelText(label));
    await user.type(within(dialog).getByLabelText(label), date);
  };
}

function choose(label: string, option: string): Change {
  return async (user, dialog) => {
    await user.click(within(dialog).getByRole('combobox', { name: label }));
    await user.click(await screen.findByRole('option', { name: option }));
  };
}

describe('the list of surveys', () => {
  it('shows each survey with its period, its deployments and its state', async () => {
    show(surveysApi());

    const row = (await screen.findByRole('button', { name: 'Monitoreo 2026' })).closest('tr');
    expect(row).not.toBeNull();
    expect(within(row as HTMLElement).getByText('12 ene 2026 – 15 dic 2026')).toBeInTheDocument();
    expect(within(row as HTMLElement).getByText('en curso')).toBeInTheDocument();
    expect(screen.getByText('terminada')).toBeInTheDocument();
    expect(screen.getByText('por empezar')).toBeInTheDocument();
    expect(screen.getByText('3 campañas')).toBeInTheDocument();
  });

  it('shows the deleted surveys only when asked, each with its restore', async () => {
    const api = surveysApi();
    const { user } = show(api);
    await screen.findByRole('button', { name: 'Monitoreo 2026' });
    expect(calls(api, '/field_register/list_deleted_surveys')).toHaveLength(0);

    await user.click(screen.getByRole('switch', { name: 'Mostrar las borradas' }));

    expect(await screen.findByText('necesita un arreglo')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Restaurar Piloto 2024' })).toBeInTheDocument();
  });

  it('offers a new survey from the empty list', async () => {
    show(surveysApi().answer('/field_register/list_surveys', done([])));

    expect(await screen.findByText('Todavía no hay campañas')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Nueva campaña' }).length).toBeGreaterThan(0);
  });

  it('reads again after the core failed to answer', async () => {
    const api = surveysApi().answer('/field_register/list_surveys', {
      outcome: 'core-unavailable',
    });
    const { user } = show(api);
    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.noCore);

    api.answer('/field_register/list_surveys', done([]));
    await user.click(screen.getByRole('button', { name: 'Volver a intentarlo' }));

    expect(await screen.findByText('Todavía no hay campañas')).toBeInTheDocument();
  });

  it('asks the person to enter before it reads anything', () => {
    const api = surveysApi();
    show(api, { member: undefined });

    expect(screen.getByText('Entra con tu cuenta para ver las campañas.')).toBeInTheDocument();
    expect(api.calls).toHaveLength(0);
  });
});

// The route draws the surveys inside «Campañas y despliegues», which reads the person's roles.
describe('the surveys of «Campañas y despliegues»', () => {
  // The core gives the survey's members to a coordinator alone.
  function enter(roles: Schemas['Role'][]): FakeLocalApi {
    const api = surveysApi(roles.includes('coordinator') ? SURVEY : EXPERT_SURVEY).answer(
      '/synchronisation/get_signed_in_person',
      done({
        person: MEMBER,
        organisation: '7d2e41c8-5b3a-4f19-a6c0-91e8d4b25f37',
        organisation_name: 'Grupo Bosque Nublado',
        display_name: 'Nora Salcedo',
        roles,
        this_computer: 'b3c1f0a7d94e2685',
      }),
    );
    render(
      <LocalApiProvider api={api}>
        <SignInProvider api={api}>
          <CurrentPersonProvider person={MEMBER}>
            <CampaignsScreen />
          </CurrentPersonProvider>
        </SignInProvider>
      </LocalApiProvider>,
    );
    return api;
  }

  it.each([
    ['a coordinator', ['expert', 'coordinator'], ['Nueva campaña'], ['Editar', 'Añadir']],
    ['an expert', ['expert', 'annotator'], [], ['Editar el diseño']],
    ['a specialist', ['specialist'], [], []],
  ] as const)('offers %s the acts of her role (D-606)', async (_who, roles, onList, onSurvey) => {
    const api = enter([...roles]);
    const user = userEvent.setup({ delay: null });
    const opener = await screen.findByRole('button', { name: 'Monitoreo 2025' });
    const acts = (names: readonly string[]) =>
      names.filter((name) => screen.queryByRole('button', { name }) !== null);

    // The read of the roles may end after the read of the list.
    await waitFor(() => {
      expect(acts(['Nueva campaña'])).toEqual(onList);
    });
    expect(calls(api, '/field_register/list_surveys')[0]).toEqual({ member: MEMBER });
    await user.click(opener);
    await screen.findByRole('heading', { name: 'Monitoreo 2025' });

    await waitFor(() => {
      expect(acts(['Editar', 'Editar el diseño', 'Añadir'])).toEqual(onSurvey);
    });
  });
});

describe('one survey', () => {
  it('opens from the list with its facts, deployments and species', async () => {
    const { user } = show(surveysApi());

    await user.click(await screen.findByRole('button', { name: 'Monitoreo 2025' }));

    expect(await screen.findByRole('heading', { name: 'Monitoreo 2025' })).toBeInTheDocument();
    expect(screen.getByText('2 055 noches-cámara')).toBeInTheDocument();
    expect(
      screen.getByText(/^en 7 despliegues: solo lo que cae dentro del periodo/),
    ).toBeInTheDocument();
    expect(screen.getByText(/lugares exactos/)).toBeInTheDocument();
    expect(screen.getByText(/Fermín Olaizola/)).toBeInTheDocument();
    expect(screen.getByText('(cuenta de PACHA)')).toBeInTheDocument();
    expect(screen.getByText('RIV20-2001')).toBeInTheDocument();
    expect(screen.getByText('Oso andino')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Todas las campañas' }));
    expect(await screen.findByRole('button', { name: 'Monitoreo 2026' })).toBeInTheDocument();
  });

  it('lets an expert change only the design', async () => {
    show(surveysApi(EXPERT_SURVEY), { access: SurveyAccess.Expert, openSurvey: SURVEY.survey });

    expect(await screen.findByRole('button', { name: 'Editar el diseño' })).toBeInTheDocument();
    expect(screen.getByText('Tienes el rol de experto:')).toBeInTheDocument();
    expect(screen.getByText(/a unos 1 km/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Borrar la campaña' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Añadir despliegues' })).toBeNull();
  });

  it('shows an annotator no area and no deployments', async () => {
    show(surveysApi(READER_SURVEY), { access: SurveyAccess.Reader, openSurvey: SURVEY.survey });

    expect(await screen.findByRole('heading', { name: 'Monitoreo 2025' })).toBeInTheDocument();
    expect(screen.queryByText('Área')).toBeNull();
    expect(screen.queryByText('RIV20-2001')).toBeNull();
    expect(screen.queryByRole('button', { name: /Editar/ })).toBeNull();
  });

  it('says plainly when the core refuses to read it', async () => {
    show(
      surveysApi().answer('/field_register/get_survey', {
        outcome: 'refused',
        refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
      }),
      { openSurvey: SURVEY.survey },
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unknown);
  });
});

// The full suite runs on shared cores, where typing a whole form can pass five seconds.
describe('creating a survey', { timeout: 20_000 }, () => {
  async function fillForm(user: ReturnType<typeof userEvent.setup>, end = '2027-12-15') {
    const dialog = await screen.findByRole('dialog', { name: 'Nueva campaña' });
    await user.type(within(dialog).getByLabelText('Nombre'), 'Monitoreo 2027');
    await user.type(within(dialog).getByLabelText('Desde'), '2027-02-01');
    await user.type(within(dialog).getByLabelText('Hasta'), end);
    await user.click(within(dialog).getByRole('combobox', { name: 'Diseño' }));
    await user.click(await screen.findByRole('option', { name: 'Aleatorio sistemático' }));
    return dialog;
  }

  it('creates it with the contributors she gives and opens it', async () => {
    const api = surveysApi();
    const { user } = show(api, { dialog: { kind: 'create' } });
    const dialog = await fillForm(user);
    await user.type(nameField(dialog), 'nora');
    await user.keyboard('{ArrowDown}{Enter}');
    await user.type(within(dialog).getByLabelText('Rol'), 'Investigadora principal');
    await user.click(within(dialog).getByRole('button', { name: 'Añadir' }));
    await user.type(nameField(dialog), ' Instituto Andino ');
    await user.click(within(dialog).getByRole('radio', { name: 'Institución' }));
    await user.type(within(dialog).getByLabelText(/Rol/), 'Socio');
    await user.click(within(dialog).getByRole('button', { name: 'Añadir' }));

    await user.click(within(dialog).getByRole('button', { name: 'Crear la campaña' }));

    await notice('Monitoreo 2025 quedó creada como MON25.');
    expect(calls(api, '/field_register/create_survey')).toEqual([
      {
        coordinator: MEMBER,
        survey: {
          name: 'Monitoreo 2027',
          period: { start: '2027-02-01', end: '2027-12-15' },
          design: 'systematicRandom',
          contributors: [
            { member: MEMBER, typed_name: null, typed_kind: null, role: 'Investigadora principal' },
            {
              member: null,
              typed_name: 'Instituto Andino',
              typed_kind: 'institution',
              role: 'Socio',
            },
          ],
        },
      },
    ]);
    expect(await screen.findByRole('heading', { name: 'Monitoreo 2025' })).toBeInTheDocument();
  });

  function nameField(dialog: HTMLElement): HTMLElement {
    return within(dialog).getByRole('combobox', { name: 'Persona o institución' });
  }

  function offered(): readonly string[] {
    return screen.queryAllByRole('option').map((option) => option.textContent);
  }

  async function openForm(api = surveysApi()) {
    const { user } = show(api, { dialog: { kind: 'create' } });
    const dialog = await screen.findByRole('dialog', { name: 'Nueva campaña' });
    return { api, user, dialog };
  }

  function chips(dialog: HTMLElement): readonly string[] {
    return within(dialog)
      .getAllByRole('listitem')
      .map((chip) => chip.textContent);
  }

  // Adds what the name field holds, with a role, and gives what the chips read then.
  async function addWithRole(user: User, dialog: HTMLElement): Promise<readonly string[]> {
    await user.type(within(dialog).getByLabelText('Rol'), ' Socia ');
    await user.click(within(dialog).getByRole('button', { name: 'Añadir' }));
    return chips(dialog);
  }

  it('asks for the members once, with no role and no status', async () => {
    const { api, user, dialog } = await openForm();

    await user.type(nameField(dialog), 'nor');

    expect(offered()).toEqual(['Nora Salcedo', 'Norberto Quiroga']);
    expect(calls(api, '/synchronisation/get_people_listing')).toEqual([
      { coordinator: MEMBER, role: null, status: null },
    ]);
  });

  it('offers an inactive member too', async () => {
    const { user, dialog } = await openForm();

    await user.type(nameField(dialog), 'clara');

    expect(offered()).toEqual(['Clara Benítez']);
  });

  it('names the list and tells how many members match to a screen reader', async () => {
    const { user, dialog } = await openForm();

    await user.type(nameField(dialog), 'nor');

    const list = screen.getByRole('listbox', { name: 'Miembros de la organización' });
    expect(list).toBeVisible();
    expect(nameField(dialog)).toHaveAttribute('aria-expanded', 'true');
    expect(nameField(dialog)).toHaveAttribute('aria-controls', list.id);
    expect(nameField(dialog)).toHaveAttribute('aria-autocomplete', 'list');
    // The browser's own list of past entries would cover the members.
    expect(nameField(dialog)).toHaveAttribute('autocomplete', 'off');
    expect(
      within(dialog).getByText('2 miembros coinciden. Elige uno con las flechas e Intro.'),
    ).toHaveAttribute('role', 'status');
  });

  it('shows no list for a name that matches nobody', async () => {
    const { user, dialog } = await openForm();

    await user.type(nameField(dialog), 'Ramiro');

    expect(screen.queryByRole('listbox')).toBeNull();
    expect(nameField(dialog)).toHaveAttribute('aria-expanded', 'false');
    expect(nameField(dialog)).not.toHaveAttribute('aria-controls');
  });

  it('moves over the suggestions with the arrows, past one end to the other', async () => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'nor');
    const highlighted = (): string | null | undefined =>
      document.getElementById(nameField(dialog).getAttribute('aria-activedescendant') ?? '')
        ?.textContent;

    expect(highlighted()).toBeUndefined();
    await user.keyboard('{ArrowUp}');
    expect(highlighted()).toBe('Norberto Quiroga');
    await user.keyboard('{ArrowDown}');
    expect(highlighted()).toBe('Nora Salcedo');
    await user.keyboard('{ArrowUp}');
    expect(highlighted()).toBe('Norberto Quiroga');
    // A screen reader hears the selection, and the eye sees the fill of the highlight.
    const reached = screen.getByRole('option', { name: 'Norberto Quiroga' });
    expect(reached).toHaveAttribute('aria-selected', 'true');
    expect(reached).toHaveAttribute('data-highlighted');
    const other = screen.getByRole('option', { name: 'Nora Salcedo' });
    expect(other).toHaveAttribute('aria-selected', 'false');
    expect(other).not.toHaveAttribute('data-highlighted');
    // The arrows belong to the list, so they leave the caret of the text where it is.
    expect(fireEvent.keyDown(nameField(dialog), { key: 'ArrowDown' })).toBe(false);
  });

  it('brings the highlighted suggestion into view', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'nor');

    await user.keyboard('{ArrowUp}');

    expect(scroll).toHaveBeenLastCalledWith({ block: 'nearest' });
    expect(scroll.mock.contexts.at(-1)).toBe(
      screen.getByRole('option', { name: 'Norberto Quiroga' }),
    );
    scroll.mockRestore();
  });

  it('drops the highlight when she types on, so Enter picks nobody', async () => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'nor');
    await user.keyboard('{ArrowDown}');

    await user.type(nameField(dialog), 'b');
    await user.keyboard('{Enter}');

    expect(nameField(dialog)).toHaveValue('norb');
  });

  it('picks a member with a press and gives her chip the mark of an account', async () => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'clara');

    await user.click(screen.getByRole('option', { name: 'Clara Benítez' }));

    expect(nameField(dialog)).toHaveValue('Clara Benítez');
    // The press leaves the focus in the text, where she goes on by the keyboard.
    expect(nameField(dialog)).toHaveFocus();
    expect(screen.queryByRole('listbox')).toBeNull();
    expect(within(dialog).queryByRole('radiogroup', { name: 'Es' })).toBeNull();
    expect(within(dialog).getByText('Clara Benítez: cuenta de PACHA elegida.')).toBeInTheDocument();
    expect(within(dialog).getByText('cuenta de PACHA')).toBeVisible();
    expect(await addWithRole(user, dialog)).toEqual(['Clara Benítez · Socia (cuenta de PACHA)']);
    // The icon that the legend explains marks the chip, and «Es» is back for the next name.
    expect(
      within(dialog).getByRole('listitem').querySelector('.surveys__chip-icon'),
    ).not.toBeNull();
    expect(within(dialog).getByRole('radiogroup', { name: 'Es' })).toBeInTheDocument();
  });

  it.each<[string, (user: User) => Promise<void>]>([
    ['a press', (user) => user.click(screen.getByRole('option', { name: 'Norberto Quiroga' }))],
    ['the arrows and Enter', (user) => user.keyboard('{ArrowDown}{ArrowDown}{Enter}')],
  ])('picks the member of the second row with %s', async (_, pick) => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'nor');

    await pick(user);

    expect(await addWithRole(user, dialog)).toEqual(['Norberto Quiroga · Socia (cuenta de PACHA)']);
  });

  it('keeps a name that she types without picking an account as a typed name', async () => {
    const { user, dialog } = await openForm();

    await user.type(nameField(dialog), 'Clara Benítez');

    expect(await addWithRole(user, dialog)).toEqual(['Clara Benítez · Socia · Persona']);
    expect(within(dialog).getByRole('listitem').querySelector('.surveys__chip-icon')).toBeNull();
  });

  it('drops the pick once she changes the name', async () => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'clara');
    await user.keyboard('{ArrowDown}{Enter}');

    await user.type(nameField(dialog), ' de Paz');

    expect(await addWithRole(user, dialog)).toEqual(['Clara Benítez de Paz · Socia · Persona']);
  });

  it('marks the next typed name as a person’s again after an institution', async () => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'Instituto Andino');
    await user.click(within(dialog).getByRole('radio', { name: 'Institución' }));
    await addWithRole(user, dialog);

    await user.type(nameField(dialog), 'Ramiro Paz');

    expect(await addWithRole(user, dialog)).toEqual([
      'Instituto Andino · Socia · Institución',
      'Ramiro Paz · Socia · Persona',
    ]);
  });

  it('offers no member twice, and offers her again once she is taken off', async () => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'nora');
    await user.keyboard('{ArrowDown}{Enter}');
    await addWithRole(user, dialog);
    expect(nameField(dialog)).toHaveFocus();
    await user.type(nameField(dialog), 'nor');
    expect(offered()).toEqual(['Norberto Quiroga']);

    await user.click(within(dialog).getByRole('button', { name: 'Quitar a Nora Salcedo' }));

    expect(nameField(dialog)).toHaveFocus();
    expect(within(dialog).queryByRole('listitem')).toBeNull();
    await user.keyboard('{ArrowDown}');
    expect(offered()).toEqual(['Nora Salcedo', 'Norberto Quiroga']);
  });

  it('lets her leave the contributors out, which the name field says', async () => {
    const { user } = show(surveysApi());
    await user.click(await screen.findByRole('button', { name: 'Nueva campaña' }));

    const group = await screen.findByRole('group', { name: 'Colaboradores' });

    expect(within(group).getByText('opcional')).toBeInTheDocument();
  });

  it('keeps two chips apart when she adds the same contributor twice', async () => {
    const errors = vi.spyOn(console, 'error');
    const { user } = show(surveysApi());
    await user.click(await screen.findByRole('button', { name: 'Nueva campaña' }));
    const group = await screen.findByRole('group', { name: 'Colaboradores' });

    for (const role of ['Socio', 'Socio']) {
      await user.type(within(group).getByRole('combobox'), 'Reserva Alisos');
      await user.type(within(group).getByLabelText('Rol'), `${role}{Enter}`);
    }

    expect(within(group).getAllByRole('listitem')).toHaveLength(2);
    // React reports two children of a list that share a key.
    expect(errors).not.toHaveBeenCalled();
    errors.mockRestore();
  });

  it('takes off the contributor that she presses, and keeps the others', async () => {
    const { user, dialog } = await openForm();
    const add = async (name: string, role: string): Promise<void> => {
      await user.type(nameField(dialog), name);
      await user.type(within(dialog).getByLabelText('Rol'), `${role}{Enter}`);
    };
    await add('Instituto Andino', 'Socio');
    await add('Ramiro Paz', 'Guía');
    await add('Ramiro Paz', 'Cocinero');

    // The middle chip, which shares its name with the last one.
    const sameName = within(dialog).getAllByRole('button', { name: 'Quitar a Ramiro Paz' });
    await user.click(sameName[0] ?? dialog);

    expect(chips(dialog)).toEqual([
      'Instituto Andino · Socio · Persona',
      'Ramiro Paz · Cocinero · Persona',
    ]);
  });

  it('closes the suggestions alone with Escape, and the form stays', async () => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'nor');

    await user.keyboard('{ArrowDown}{Escape}');

    expect(screen.queryByRole('listbox')).toBeNull();
    expect(nameField(dialog)).not.toHaveAttribute('aria-activedescendant');
    expect(screen.getByRole('dialog', { name: 'Nueva campaña' })).toBeInTheDocument();
    expect(nameField(dialog)).toHaveValue('nor');
    // An arrow then opens the list again and starts at its first member.
    await user.keyboard('{ArrowDown}');
    expect(screen.getByRole('option', { name: 'Nora Salcedo' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
  });

  it('closes the suggestions when the focus leaves the name', async () => {
    const { user, dialog } = await openForm();
    await user.type(nameField(dialog), 'nor');

    await user.tab();

    expect(screen.queryByRole('listbox')).toBeNull();
  });

  it('never creates the survey with Enter in the name field', async () => {
    const api = surveysApi();
    const { user } = show(api, { dialog: { kind: 'create' } });
    const dialog = await fillForm(user);
    await user.type(nameField(dialog), 'nor');

    // The first Enter closes the list, and the second finds it closed.
    await user.keyboard('{Enter}{Enter}');

    expect(screen.queryByRole('listbox')).toBeNull();
    expect(calls(api, '/field_register/create_survey')).toHaveLength(0);
  });

  it('never creates the survey with a press on a suggestion', async () => {
    const api = surveysApi();
    const { user } = show(api, { dialog: { kind: 'create' } });
    const dialog = await fillForm(user);
    await user.type(nameField(dialog), 'nor');

    await user.click(screen.getByRole('option', { name: 'Nora Salcedo' }));

    expect(nameField(dialog)).toHaveValue('Nora Salcedo');
    expect(calls(api, '/field_register/create_survey')).toHaveLength(0);
  });

  it('says that «Añadir» needs a role, and never that the role is optional', async () => {
    const { dialog } = await openForm();

    const role = within(dialog).getByRole('textbox', { name: 'Rol' });

    expect(role).toHaveAccessibleDescription('necesario para añadir');
    expect(role.closest('.field')).not.toHaveTextContent('opcional');
    // The browser would refuse to create a survey over an empty required input.
    expect(role).not.toBeRequired();
  });

  it('takes a typed name while the members are still being read', async () => {
    const api = surveysApi();
    const answered = api.call.bind(api);
    // The core never answers the listing, so the read stays under way.
    api.call = (path, input) =>
      path === '/synchronisation/get_people_listing'
        ? new Promise<never>(() => undefined)
        : answered(path, input);
    const { user, dialog } = await openForm(api);

    await user.type(nameField(dialog), 'Ramiro Paz');

    expect(await addWithRole(user, dialog)).toEqual(['Ramiro Paz · Socia · Persona']);
  });

  it('adds the contributor with Enter in «Rol», and never creates the survey there', async () => {
    const api = surveysApi();
    const { user } = show(api, { dialog: { kind: 'create' } });
    const dialog = await fillForm(user);
    const role = within(dialog).getByRole('textbox', { name: 'Rol' });
    await user.type(nameField(dialog), 'nora');
    await user.keyboard('{ArrowDown}{Enter}');

    // A role of spaces alone is no role, so «Añadir» stays off and Enter adds nobody.
    await user.type(role, '   {Enter}');
    expect(within(dialog).getByRole('button', { name: 'Añadir' })).toBeDisabled();
    expect(within(dialog).queryByRole('listitem')).toBeNull();
    await user.type(role, 'Socia{Enter}');

    expect(within(dialog).getByRole('listitem')).toHaveTextContent('Nora Salcedo · Socia');
    expect(nameField(dialog)).toHaveFocus();
    // A name of spaces alone is no name either.
    await user.type(nameField(dialog), '   ');
    await user.type(role, 'Socio{Enter}');
    expect(within(dialog).getByRole('button', { name: 'Añadir' })).toBeDisabled();
    expect(within(dialog).getAllByRole('listitem')).toHaveLength(1);
    expect(calls(api, '/field_register/create_survey')).toHaveLength(0);
  });

  it('says why the members were not read and reads them again', async () => {
    const api = surveysApi().answer('/synchronisation/get_people_listing', {
      outcome: 'core-unavailable',
    });
    const { user, dialog } = await openForm(api);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      `No se pudo leer la lista de miembros. ${FAILURE_TEXTS.noCore}`,
    );
    // The members are not read, and a typed name still becomes a contributor.
    await user.type(nameField(dialog), 'Ramiro Paz');
    expect(await addWithRole(user, dialog)).toEqual(['Ramiro Paz · Socia · Persona']);
    api.answer(
      '/synchronisation/get_people_listing',
      done({ people: [...PEOPLE], coordinators_folder_holders: 1, only_active_coordinator: true }),
    );

    await user.click(within(dialog).getByRole('button', { name: 'Volver a intentarlo' }));

    await waitFor(() => {
      expect(within(dialog).queryByRole('alert')).toBeNull();
    });
    // The button left the page, so the focus stands in the name field.
    expect(nameField(dialog)).toHaveFocus();
    await user.type(nameField(dialog), 'clara');
    expect(offered()).toEqual(['Clara Benítez']);
    expect(
      within(dialog).getByText('1 miembro coincide. Elígelo con las flechas e Intro.'),
    ).toHaveAttribute('role', 'status');
  });

  it('says which survey holds the name already (UC-35 E1)', async () => {
    const api = surveysApi().answer('/field_register/create_survey', conflict('SurveyNameInUse'));
    const { user } = show(api, { dialog: { kind: 'create' } });
    const dialog = await fillForm(user);

    await user.click(within(dialog).getByRole('button', { name: 'Crear la campaña' }));

    expect(
      await within(dialog).findByText(
        'La campaña MON25 ya se llama Monitoreo 2025. Elige otro nombre.',
      ),
    ).toBeInTheDocument();
  });

  it('says which dates conflict when the end precedes the start (UC-35 E4)', async () => {
    const api = surveysApi().answer(
      '/field_register/create_survey',
      conflict('PeriodEndsBeforeStart'),
    );
    const { user } = show(api, { dialog: { kind: 'create' } });
    const dialog = await fillForm(user, '2027-01-15');

    await user.click(within(dialog).getByRole('button', { name: 'Crear la campaña' }));

    expect(
      await within(dialog).findByText('El final, 15 ene 2027, va antes del inicio, 1 feb 2027.'),
    ).toBeInTheDocument();
  });

  it('discards what she typed when she withdraws (UC-35 V1)', async () => {
    const api = surveysApi();
    const { user } = show(api, { dialog: { kind: 'create' } });
    const dialog = await screen.findByRole('dialog', { name: 'Nueva campaña' });
    await user.type(within(dialog).getByLabelText('Nombre'), 'Monitoreo invierno');

    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(calls(api, '/field_register/create_survey')).toHaveLength(0);
  });
});

describe('changing a survey', { timeout: 20_000 }, () => {
  it('warns once before a new period changes its trap-nights (UC-35 E3)', async () => {
    const api = surveysApi().answer(
      '/field_register/get_trap_nights_change',
      done({ before: 2163, after: 2171 }),
    );
    const { user } = show(api, { openSurvey: SURVEY.survey });
    await user.click(await screen.findByRole('button', { name: 'Editar' }));
    const dialog = await screen.findByRole('dialog', { name: 'Editar Monitoreo 2025' });
    await user.clear(within(dialog).getByLabelText('Hasta'));
    await user.type(within(dialog).getByLabelText('Hasta'), '2025-12-20');

    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));
    expect(
      await within(dialog).findByText('Monitoreo 2025 pasa de 2 163 a 2 171 noches-cámara.'),
    ).toBeInTheDocument();
    expect(calls(api, '/field_register/update_survey')).toHaveLength(0);
    await user.click(within(dialog).getByRole('button', { name: 'Guardar de todos modos' }));

    await notice('Monitoreo 2025 quedó guardada.');
    expect(calls(api, '/field_register/update_survey')).toEqual([
      {
        member: MEMBER,
        survey: SURVEY.survey,
        changes: {
          name: null,
          period: { start: '2025-03-03', end: '2025-12-20' },
          design: null,
          contributors: null,
          deployments_to_add: [],
          deployments_to_remove: [],
        },
        warning_confirmed: true,
      },
    ]);
  });

  // A warning confirms only the period whose figures she saw, so a date typed after it makes
  // the form ask the core again (UC-35 E3, update_survey's WarningNotConfirmed).
  it.each([
    ['Desde', '2025-03-10', { start: '2025-03-10', end: '2025-12-20' }],
    ['Hasta', '2025-12-31', { start: '2025-03-03', end: '2025-12-31' }],
  ])(
    'reads the trap-nights again when «%s» changes after the warning (UC-35 E3)',
    async (field, date, period) => {
      const api = surveysApi().answer(
        '/field_register/get_trap_nights_change',
        done({ before: 2163, after: 2171 }),
      );
      const { user } = show(api, {
        openSurvey: SURVEY.survey,
        dialog: { kind: 'edit', survey: SURVEY },
      });
      const dialog = await screen.findByRole('dialog', { name: 'Editar Monitoreo 2025' });
      await user.clear(within(dialog).getByLabelText('Hasta'));
      await user.type(within(dialog).getByLabelText('Hasta'), '2025-12-20');
      await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));
      await within(dialog).findByText('Monitoreo 2025 pasa de 2 163 a 2 171 noches-cámara.');
      api.answer('/field_register/get_trap_nights_change', done({ before: 2163, after: 2175 }));

      await retype(field, date)(user, dialog);
      await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));

      expect(
        await within(dialog).findByText('Monitoreo 2025 pasa de 2 163 a 2 175 noches-cámara.'),
      ).toBeInTheDocument();
      const asked = calls(
        api,
        '/field_register/get_trap_nights_change',
      ) as readonly OperationInput<'/field_register/get_trap_nights_change'>[];
      expect(asked.map((input) => input.changes.period)).toEqual([
        { start: '2025-03-03', end: '2025-12-20' },
        period,
      ]);
      expect(updates(api)).toEqual([]);
    },
  );

  it('shows the survey as it is now when someone changed it meanwhile (UC-35 E5)', async () => {
    const api = surveysApi().answer(
      '/field_register/update_survey',
      conflict('SurveyEditedMeanwhile'),
    );
    const { user } = show(api, { openSurvey: SURVEY.survey });
    await user.click(await screen.findByRole('button', { name: 'Editar' }));
    const dialog = await screen.findByRole('dialog', { name: 'Editar Monitoreo 2025' });
    const reads = calls(api, '/field_register/get_survey').length;
    api.answer('/field_register/get_survey', done({ ...SURVEY, design: 'targeted' }));
    await user.type(within(dialog).getByLabelText('Nombre'), ' bis');

    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    expect(await within(dialog).findByText(/Otra persona cambió esta campaña/)).toBeInTheDocument();
    expect(within(dialog).getByLabelText('Nombre')).toHaveValue('Monitoreo 2025');
    expect(within(dialog).getByRole('combobox', { name: 'Diseño' })).toHaveTextContent('Dirigido');
    // The form and the page behind it both read the survey as it is now, so the page shows the
    // new design once she closes the form.
    await waitFor(() => {
      expect(calls(api, '/field_register/get_survey').length).toBeGreaterThanOrEqual(reads + 2);
    });
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(await screen.findByText('Dirigido')).toBeInTheDocument();
  });

  it('warns with the trap-nights of now when they changed after it read them (UC-35 E3.1)', async () => {
    const api = surveysApi()
      .answer('/field_register/get_trap_nights_change', done({ before: 0, after: 8 }))
      .answer('/field_register/update_survey', conflict('WarningNotConfirmed'));
    onFirstCall(api, '/field_register/update_survey', () => {
      api.answer('/field_register/get_trap_nights_change', done({ before: 2163, after: 2171 }));
    });
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'edit', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', { name: 'Editar Monitoreo 2025' });
    await user.clear(within(dialog).getByLabelText('Hasta'));
    await user.type(within(dialog).getByLabelText('Hasta'), '2025-12-20');

    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    expect(
      await within(dialog).findByText(/Las noches-cámara de la campaña cambiaron mientras tanto/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText('Monitoreo 2025 pasa de 2 163 a 2 171 noches-cámara.'),
    ).toBeInTheDocument();
    expect(calls(api, '/field_register/get_trap_nights_change')).toHaveLength(2);
    expect(updates(api).map((saved) => saved.warning_confirmed)).toEqual([false]);
    expect(within(dialog).getByRole('button', { name: 'Guardar de todos modos' })).toBeEnabled();
  });

  it('lets an expert save the design alone', async () => {
    const api = surveysApi(EXPERT_SURVEY);
    const { user } = show(api, {
      access: SurveyAccess.Expert,
      openSurvey: SURVEY.survey,
      dialog: { kind: 'design', survey: EXPERT_SURVEY },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Cambiar el diseño de Monitoreo 2025',
    });
    expect(within(dialog).getByLabelText('Nombre')).toBeDisabled();
    await user.click(within(dialog).getByRole('combobox', { name: 'Diseño' }));
    await user.click(await screen.findByRole('option', { name: 'Oportunista' }));

    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    await notice('Monitoreo 2025 quedó guardada.');
    expect(calls(api, '/field_register/get_trap_nights_change')).toHaveLength(0);
    const [saved] = updates(api);
    expect(saved?.changes).toMatchObject({ name: null, period: null, design: 'opportunistic' });
    expect(saved?.warning_confirmed).toBe(false);
  });

  it('words a refusal of the role', async () => {
    const api = surveysApi().answer('/field_register/update_survey', {
      outcome: 'refused',
      refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
    });
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'edit', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', { name: 'Editar Monitoreo 2025' });

    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.role);
  });
});

describe('adding and removing deployments', { timeout: 20_000 }, () => {
  it('adds the deployments of a date range after the warning (UC-35 V3, E3)', async () => {
    const api = surveysApi();
    const { user } = show(api, { openSurvey: SURVEY.survey });
    await user.click(await screen.findByRole('button', { name: 'Añadir despliegues' }));
    const dialog = await screen.findByRole('dialog', {
      name: 'Añadir despliegues a Monitoreo 2025',
    });

    expect(
      await within(dialog).findByText('3 despliegues se cruzan con estas fechas'),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/aquí contarían 192 noches-cámara/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Añadir los 3 despliegues' }));
    expect(
      await within(dialog).findByText('Monitoreo 2025 pasa de 2 055 a 2 247 noches-cámara.'),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Añadir de todos modos' }));

    await notice('3 despliegues cuentan ahora en Monitoreo 2025.');
    expect(calls(api, '/field_register/list_deployments_to_add')[0]).toEqual({
      coordinator: MEMBER,
      survey: SURVEY.survey,
      filter: {
        period: SURVEY.period,
        survey: null,
        camera: null,
        state: null,
        purposes: [],
      },
    });
    const [saved] = updates(api);
    expect(saved?.changes.deployments_to_add).toEqual(TO_ADD.map((row) => row.deployment));
    expect(saved?.warning_confirmed).toBe(true);
  });

  it('adds the deployments she ticks, without a warning when none was counted', async () => {
    const api = surveysApi().answer(
      '/field_register/get_trap_nights_change',
      done({ before: 0, after: 8 }),
    );
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'add', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Añadir despliegues a Monitoreo 2025',
    });
    await user.click(within(dialog).getByRole('radio', { name: 'Elegir de la lista' }));
    await user.click(await within(dialog).findByRole('checkbox', { name: 'Elegir RIV20-2002' }));
    await user.click(within(dialog).getByRole('combobox', { name: 'Estado' }));
    await user.click(await screen.findByRole('option', { name: 'Activo' }));
    await user.click(await within(dialog).findByRole('checkbox', { name: 'Elegir RIV20-2002' }));

    await user.click(within(dialog).getByRole('button', { name: 'Añadir los elegidos (1)' }));

    await notice('1 despliegue cuenta ahora en Monitoreo 2025.');
    expect(calls(api, '/field_register/list_deployments_to_add').at(-1)).toMatchObject({
      filter: { period: null, state: 'Active' },
    });
    expect(calls(api, '/field_register/update_survey')).toEqual([
      expect.objectContaining({ warning_confirmed: false }),
    ]);
  });

  it('narrows the list to the deployments that stand within a period (UC-35 V3.1)', async () => {
    const api = surveysApi();
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'add', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Añadir despliegues a Monitoreo 2025',
    });
    await user.click(within(dialog).getByRole('radio', { name: 'Elegir de la lista' }));
    await within(dialog).findByRole('checkbox', { name: 'Elegir RIV20-2002' });
    expect(calls(api, '/field_register/list_deployments_to_add').at(-1)).toMatchObject({
      filter: { period: null },
    });

    await user.click(within(dialog).getByRole('combobox', { name: 'Periodo' }));
    await user.click(await screen.findByRole('option', { name: 'Entre dos fechas' }));
    await user.clear(within(dialog).getByLabelText('Desde'));
    await user.type(within(dialog).getByLabelText('Desde'), '2025-04-01');
    await user.clear(within(dialog).getByLabelText('Hasta'));
    await user.type(within(dialog).getByLabelText('Hasta'), '2025-06-30');

    await waitFor(() => {
      expect(calls(api, '/field_register/list_deployments_to_add').at(-1)).toMatchObject({
        filter: {
          period: { start: '2025-04-01', end: '2025-06-30' },
          survey: null,
          state: null,
        },
      });
    });
  });

  it('asks for no list while the period ends before it starts', async () => {
    const api = surveysApi();
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'add', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Añadir despliegues a Monitoreo 2025',
    });
    await user.click(within(dialog).getByRole('radio', { name: 'Elegir de la lista' }));
    await user.click(within(dialog).getByRole('combobox', { name: 'Periodo' }));
    await user.click(await screen.findByRole('option', { name: 'Entre dos fechas' }));
    await user.clear(within(dialog).getByLabelText('Hasta'));

    await user.type(within(dialog).getByLabelText('Hasta'), '2025-01-15');

    expect(
      await within(dialog).findByText('El final, 15 ene 2025, va antes del inicio, 3 mar 2025.'),
    ).toBeInTheDocument();
    const periods = calls(api, '/field_register/list_deployments_to_add').map(
      (input) => (input as OperationInput<'/field_register/list_deployments_to_add'>).filter.period,
    );
    expect(periods).not.toContainEqual({ start: '2025-03-03', end: '2025-01-15' });
    expect(within(dialog).queryByRole('checkbox')).toBeNull();
  });

  // A warning confirms only the deployments whose figures she saw, so any change of the dialog
  // after it drops the warning, and the next click asks the core again (UC-35 E3).
  it.each<[string, Change]>([
    ['its start', retype('Desde', '2025-04-01')],
    ['its end', retype('Hasta', '2025-09-30')],
    [
      'the way to add, there and back',
      async (user, dialog) => {
        await user.click(within(dialog).getByRole('radio', { name: 'Elegir de la lista' }));
        await user.click(within(dialog).getByRole('radio', { name: 'Por fechas' }));
      },
    ],
  ])('reads the trap-nights again when she changes %s after the warning', async (_, change) => {
    const api = surveysApi();
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'add', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Añadir despliegues a Monitoreo 2025',
    });
    await user.click(
      await within(dialog).findByRole('button', { name: 'Añadir los 3 despliegues' }),
    );
    await within(dialog).findByText('Monitoreo 2025 pasa de 2 055 a 2 247 noches-cámara.');
    api.answer('/field_register/get_trap_nights_change', done({ before: 2055, after: 2239 }));

    await change(user, dialog);
    await user.click(
      await within(dialog).findByRole('button', { name: 'Añadir los 3 despliegues' }),
    );

    expect(
      await within(dialog).findByText('Monitoreo 2025 pasa de 2 055 a 2 239 noches-cámara.'),
    ).toBeInTheDocument();
    expect(calls(api, '/field_register/get_trap_nights_change')).toHaveLength(2);
    expect(updates(api)).toEqual([]);
  });

  it.each<[string, Change, number]>([
    ['the survey', choose('Campaña', 'Monitoreo 2026'), 0],
    ['the state', choose('Estado', 'Activo'), 0],
    ['the period', choose('Periodo', 'Cualquiera'), 0],
    ['the start of the period', retype('Desde', '2025-04-01'), 0],
    ['the end of the period', retype('Hasta', '2025-09-30'), 0],
    [
      'the ticked deployments',
      async (user, dialog) => {
        await user.click(within(dialog).getByRole('checkbox', { name: 'Elegir RIV03-0302' }));
      },
      2,
    ],
  ])('drops the warning when she then changes %s of the list', async (_, change, picked) => {
    const api = surveysApi();
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'add', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Añadir despliegues a Monitoreo 2025',
    });
    await user.click(within(dialog).getByRole('radio', { name: 'Elegir de la lista' }));
    await choose('Periodo', 'Entre dos fechas')(user, dialog);
    await user.click(await within(dialog).findByRole('checkbox', { name: 'Elegir RIV20-2002' }));
    await user.click(within(dialog).getByRole('button', { name: 'Añadir los elegidos (1)' }));
    await within(dialog).findByText('Monitoreo 2025 pasa de 2 055 a 2 247 noches-cámara.');

    await change(user, dialog);

    expect(
      within(dialog).queryByText('Monitoreo 2025 pasa de 2 055 a 2 247 noches-cámara.'),
    ).toBeNull();
    expect(
      within(dialog).getByRole('button', { name: `Añadir los elegidos (${String(picked)})` }),
    ).toBeInTheDocument();
    expect(updates(api)).toEqual([]);
  });

  it('removes a deployment after the warning of its trap-nights (UC-35 E3)', async () => {
    const api = surveysApi().answer(
      '/field_register/get_trap_nights_change',
      done({ ...REMOVAL_CHANGE }),
    );
    const { user } = show(api, { openSurvey: SURVEY.survey });
    await user.click(
      await screen.findByRole('button', { name: 'Quitar de la campaña RIV20-2001' }),
    );
    const dialog = await screen.findByRole('dialog', {
      name: 'Quitar RIV20-2001 de Monitoreo 2025',
    });

    expect(
      await within(dialog).findByText('Monitoreo 2025 pasa de 2 055 a 2 043 noches-cámara.'),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Quitar de todos modos' }));

    await notice('RIV20-2001 ya no cuenta en Monitoreo 2025.');
    const [saved] = updates(api);
    expect(saved?.changes.deployments_to_remove).toEqual([SURVEY.deployments?.[6]?.deployment]);
    expect(saved?.warning_confirmed).toBe(true);
  });

  async function openRemoval(api: FakeLocalApi) {
    const shown = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'remove', survey: SURVEY, deployment: REMOVED },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Quitar RIV20-2001 de Monitoreo 2025',
    });
    return { ...shown, dialog };
  }

  it('removes without a warning when the trap-nights stay the same', async () => {
    const api = surveysApi().answer(
      '/field_register/get_trap_nights_change',
      done({ before: 2055, after: 2055 }),
    );
    const { user, dialog } = await openRemoval(api);
    const remove = within(dialog).getByRole('button', { name: 'Quitar de la campaña' });
    await waitFor(() => {
      expect(remove).toBeEnabled();
    });
    expect(within(dialog).queryByText(/pasa de/)).toBeNull();

    await user.click(remove);

    await notice('RIV20-2001 ya no cuenta en Monitoreo 2025.');
    expect(updates(api).map((saved) => saved.warning_confirmed)).toEqual([false]);
  });

  it('warns with the figures of now when a removal meets a change of the trap-nights (UC-35 E3.1)', async () => {
    const api = surveysApi().answer(
      '/field_register/get_trap_nights_change',
      done({ before: 0, after: 0 }),
    );
    const { user, dialog } = await openRemoval(api);
    const remove = within(dialog).getByRole('button', { name: 'Quitar de la campaña' });
    await waitFor(() => {
      expect(remove).toBeEnabled();
    });
    api
      .answer('/field_register/get_trap_nights_change', done({ ...REMOVAL_CHANGE }))
      .answer('/field_register/update_survey', conflict('WarningNotConfirmed'));

    await user.click(remove);

    expect(
      await within(dialog).findByText('Monitoreo 2025 pasa de 2 055 a 2 043 noches-cámara.'),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/cambiaron mientras tanto/)).toBeInTheDocument();
    expect(within(dialog).queryByText(FAILURE_TEXTS.fault)).toBeNull();
    api.answer('/field_register/update_survey', done(undefined));
    await user.click(within(dialog).getByRole('button', { name: 'Quitar de todos modos' }));

    await notice('RIV20-2001 ya no cuenta en Monitoreo 2025.');
    expect(updates(api).map((saved) => saved.warning_confirmed)).toEqual([false, true]);
  });

  it('shows the survey as it is now when someone else removed the deployment (UC-35 E5)', async () => {
    const api = surveysApi()
      .answer('/field_register/get_trap_nights_change', done({ ...REMOVAL_CHANGE }))
      .answer('/field_register/update_survey', conflict('SurveyEditedMeanwhile'));
    const { user, dialog } = await openRemoval(api);
    const remove = await within(dialog).findByRole('button', { name: 'Quitar de todos modos' });
    const reads = calls(api, '/field_register/get_survey').length;
    api.answer(
      '/field_register/get_survey',
      done({ ...SURVEY, deployments: (SURVEY.deployments ?? []).slice(0, 6) }),
    );

    await user.click(remove);

    expect(await within(dialog).findByText(/Otra persona cambió esta campaña/)).toBeInTheDocument();
    expect(
      within(dialog).getByText('RIV20-2001 ya no está en Monitoreo 2025.'),
    ).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: /Quitar/ })).toBeDisabled();
    expect(within(dialog).queryByText(FAILURE_TEXTS.fault)).toBeNull();
    // The dialog and the page behind it both read the survey as it is now.
    await waitFor(() => {
      expect(calls(api, '/field_register/get_survey').length).toBeGreaterThanOrEqual(reads + 2);
    });
  });

  it('words the removal with the nights of now when someone changed the survey (UC-35 E5)', async () => {
    const api = surveysApi()
      .answer('/field_register/get_trap_nights_change', done({ ...REMOVAL_CHANGE }))
      .answer('/field_register/update_survey', conflict('SurveyEditedMeanwhile'));
    const { user, dialog } = await openRemoval(api);
    expect(dialog).toHaveAccessibleDescription('Archivado');
    expect(
      await within(dialog).findByText(/^Deja de contar en Monitoreo 2025: 12 noches-cámara\./),
    ).toBeInTheDocument();
    const remove = await within(dialog).findByRole('button', { name: 'Quitar de todos modos' });
    // Another computer moved the deployment's end, so the survey read again counts 40 of its
    // nights and the trap-nights change with them.
    api
      .answer(
        '/field_register/get_survey',
        done({
          ...SURVEY,
          deployments: (SURVEY.deployments ?? []).map((item) =>
            item.deployment === REMOVED.deployment
              ? { ...item, state: 'Active' as const, nights_counted: 40 }
              : item,
          ),
        }),
      )
      .answer('/field_register/get_trap_nights_change', done({ before: 2083, after: 2043 }));

    await user.click(remove);

    expect(
      await within(dialog).findByText('Monitoreo 2025 pasa de 2 083 a 2 043 noches-cámara.'),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(/^Deja de contar en Monitoreo 2025: 40 noches-cámara\./),
    ).toBeInTheDocument();
    expect(within(dialog).queryByText(/12 noches-cámara/)).toBeNull();
    expect(dialog).toHaveAccessibleDescription('Activo');
  });

  it('warns with the figures of now when an addition meets a change of the trap-nights (UC-35 E3.1)', async () => {
    const api = surveysApi()
      .answer('/field_register/get_trap_nights_change', done({ before: 0, after: 192 }))
      .answer('/field_register/update_survey', conflict('WarningNotConfirmed'));
    onFirstCall(api, '/field_register/update_survey', () => {
      api.answer('/field_register/get_trap_nights_change', done({ before: 8, after: 200 }));
    });
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'add', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Añadir despliegues a Monitoreo 2025',
    });

    await user.click(
      await within(dialog).findByRole('button', { name: 'Añadir los 3 despliegues' }),
    );

    expect(
      await within(dialog).findByText('Monitoreo 2025 pasa de 8 a 200 noches-cámara.'),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/cambiaron mientras tanto/)).toBeInTheDocument();
    expect(within(dialog).queryByText(FAILURE_TEXTS.fault)).toBeNull();
    api.answer('/field_register/update_survey', done(undefined));
    await user.click(within(dialog).getByRole('button', { name: 'Añadir de todos modos' }));

    await notice('3 despliegues cuentan ahora en Monitoreo 2025.');
    expect(updates(api).map((saved) => saved.warning_confirmed)).toEqual([false, true]);
  });

  it('shows the survey as it is now when someone changed it during an addition (UC-35 E5)', async () => {
    const api = surveysApi()
      .answer('/field_register/get_trap_nights_change', done({ ...ADDITION_CHANGE }))
      .answer('/field_register/update_survey', conflict('SurveyEditedMeanwhile'));
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'add', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', {
      name: 'Añadir despliegues a Monitoreo 2025',
    });
    await user.click(
      await within(dialog).findByRole('button', { name: 'Añadir los 3 despliegues' }),
    );
    const anyway = await within(dialog).findByRole('button', { name: 'Añadir de todos modos' });
    const reads = calls(api, '/field_register/get_survey').length;
    api.answer(
      '/field_register/get_survey',
      done({ ...SURVEY, period: { start: '2025-04-01', end: '2025-10-31' } }),
    );

    await user.click(anyway);

    expect(await within(dialog).findByText(/Otra persona cambió esta campaña/)).toBeInTheDocument();
    expect(within(dialog).getByText(/^1 abr 2025 – 31 oct 2025\./)).toBeInTheDocument();
    expect(within(dialog).queryByText(/pasa de/)).toBeNull();
    expect(within(dialog).queryByText(FAILURE_TEXTS.fault)).toBeNull();
    await waitFor(() => {
      expect(calls(api, '/field_register/list_deployments_to_add').at(-1)).toMatchObject({
        filter: { period: { start: '2025-04-01', end: '2025-10-31' } },
      });
    });
    await waitFor(() => {
      expect(calls(api, '/field_register/get_survey').length).toBeGreaterThanOrEqual(reads + 2);
    });
  });
});

describe('deleting and restoring a survey', { timeout: 20_000 }, () => {
  it('warns how many deployments the survey groups, then deletes it (UC-35 E2)', async () => {
    const api = surveysApi();
    const { user } = show(api, { openSurvey: SURVEY.survey });
    await user.click(await screen.findByRole('button', { name: 'Borrar la campaña' }));
    const dialog = await screen.findByRole('dialog', { name: 'Borrar Monitoreo 2025' });

    expect(
      await within(dialog).findByText(/Esta campaña agrupa 7 despliegues/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(
        /sus 2 055 noches-cámara dejan de contar a través de esta campaña; .* RIV20-2001 sigue en Monitoreo 2026, con 8 noches\. Todo queda en el historial/,
      ),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Borrar de todos modos' }));

    await notice(/Monitoreo 2025 se borró/);
    expect(calls(api, '/field_register/delete_survey')).toEqual([
      { coordinator: MEMBER, survey: SURVEY.survey, warning_confirmed: true },
    ]);
    expect(calls(api, '/field_register/get_survey_state')).toHaveLength(1);
    expect(await screen.findByRole('button', { name: 'Monitoreo 2026' })).toBeInTheDocument();
  });

  it('deletes a survey that groups nothing without a warning', async () => {
    const api = surveysApi().answer(
      '/field_register/get_survey_deletion_warning',
      done({ deployments: 0, counted_elsewhere: [] }),
    );
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'delete', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', { name: 'Borrar Monitoreo 2025' });

    expect(await within(dialog).findByText(/no agrupa ningún despliegue/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Borrar la campaña' }));

    await notice(/Monitoreo 2025 se borró/);
    expect(calls(api, '/field_register/delete_survey')).toEqual([
      { coordinator: MEMBER, survey: SURVEY.survey, warning_confirmed: false },
    ]);
  });

  it('shows the warning when the survey gained deployments after the dialog read none (UC-35 E2.1)', async () => {
    const api = surveysApi().answer(
      '/field_register/get_survey_deletion_warning',
      done({ deployments: 0, counted_elsewhere: [] }),
    );
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'delete', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', { name: 'Borrar Monitoreo 2025' });
    await within(dialog).findByText(/no agrupa ningún despliegue/);
    const reads = calls(api, '/field_register/get_survey').length;
    api
      .answer(
        '/field_register/get_survey_deletion_warning',
        done({ deployments: 1, counted_elsewhere: [] }),
      )
      .answer('/field_register/delete_survey', conflict('WarningNotConfirmed'))
      .answer(
        '/field_register/get_survey',
        done({ ...SURVEY, trap_nights: 192, deployments: (SURVEY.deployments ?? []).slice(0, 1) }),
      );

    await user.click(within(dialog).getByRole('button', { name: 'Borrar la campaña' }));

    expect(
      await within(dialog).findByText('Esta campaña agrupa 1 despliegue.'),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/PACHA no la borró/)).toBeInTheDocument();
    expect(within(dialog).getByText(/sus 192 noches-cámara dejan de contar/)).toBeInTheDocument();
    // The dialog and the page behind it both read the survey as it is now, so the page no longer
    // lists the deployments that the refusal proved stale.
    await waitFor(() => {
      expect(calls(api, '/field_register/get_survey').length).toBeGreaterThanOrEqual(reads + 2);
    });
    expect(
      await screen.findByRole('heading', { name: '1 despliegue', hidden: true }),
    ).toBeInTheDocument();
    api.answer('/field_register/delete_survey', done(undefined));
    await user.click(within(dialog).getByRole('button', { name: 'Borrar de todos modos' }));

    await notice(/Monitoreo 2025 se borró/);
    expect(
      calls(api, '/field_register/delete_survey').map(
        (input) => (input as { readonly warning_confirmed: boolean }).warning_confirmed,
      ),
    ).toEqual([false, true]);
  });

  it('keeps the survey on show when the core does not hold it deleted', async () => {
    const api = surveysApi().answer('/field_register/get_survey_state', done('Live'));
    const { user } = show(api, {
      openSurvey: SURVEY.survey,
      dialog: { kind: 'delete', survey: SURVEY },
    });
    const dialog = await screen.findByRole('dialog', { name: 'Borrar Monitoreo 2025' });

    await user.click(await within(dialog).findByRole('button', { name: 'Borrar de todos modos' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Monitoreo 2025 sigue en las listas: PACHA no la tiene como borrada.',
    );
    expect(screen.queryByText(/se borró/)).toBeNull();
  });

  it('restores a survey under the name she confirms, then undoes the restore (UC-35 V2)', async () => {
    const api = surveysApi();
    const { user } = show(api, { showDeleted: true });
    await user.click(await screen.findByRole('button', { name: 'Restaurar Piloto 2024' }));
    const dialog = await screen.findByRole('dialog', { name: 'Restaurar Piloto 2024 (PIL24)' });
    const name = await within(dialog).findByLabelText('Nombre');
    expect(name).toHaveValue('Piloto 2024 (restaurada)');
    await user.clear(name);
    await user.type(name, 'Piloto 2024 bis');

    await user.click(within(dialog).getByRole('button', { name: 'Restaurar' }));

    expect(calls(api, '/field_register/restore_survey')).toEqual([
      {
        coordinator: MEMBER,
        survey: DELETED.survey,
        fixes: [{ kind: 'NameTaken', survey_name: 'Piloto 2024 bis' }],
      },
    ]);
    await notice('Piloto 2024 bis vuelve a las listas.');
    // The notice refuses the pointer for a render or two. Radix's notice region keeps
    // `pointer-events: none` until the notice counts itself in an effect, and the closing
    // dialog's layer gives the same style to the layers below it until the dialog leaves. The
    // wait reads the button's own computed style, which user-event checks before it clicks.
    const undoButton = screen.getByRole('button', { name: 'Deshacer' });
    await waitFor(() => {
      expect(getComputedStyle(undoButton).pointerEvents).not.toBe('none');
    });
    await user.click(undoButton);
    const undo = await screen.findByRole('dialog', { name: 'Deshacer la restauración de PIL24' });
    expect(
      await within(undo).findByText('Recupera su nombre de antes, Piloto 2024.'),
    ).toBeInTheDocument();
    await user.click(within(undo).getByRole('button', { name: 'Confirmar' }));

    await notice('Piloto 2024 bis vuelve a estar borrada.');
    expect(calls(api, '/field_register/undo_survey_restore')).toEqual([
      { coordinator: MEMBER, survey: DELETED.survey },
    ]);
  });

  it('refuses a restore that no fix resolves', async () => {
    const api = surveysApi().answer(
      '/field_register/list_survey_restore_conflicts',
      done([{ kind: 'NameTaken', proposed_name: null, resolvable: false }]),
    );
    show(api, { dialog: { kind: 'restore', deleted: DELETED } });
    const dialog = await screen.findByRole('dialog', { name: 'Restaurar Piloto 2024 (PIL24)' });

    expect(await within(dialog).findByText(/ningún arreglo resuelve/)).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Restaurar' })).toBeDisabled();
  });

  it('reads the conflicts again when one appeared after the dialog read them', async () => {
    const api = surveysApi().answer(
      '/field_register/restore_survey',
      conflict('RestoreConflictUnresolved'),
    );
    const { user } = show(api, { dialog: { kind: 'restore', deleted: DELETED } });
    const dialog = await screen.findByRole('dialog', { name: 'Restaurar Piloto 2024 (PIL24)' });
    await within(dialog).findByLabelText('Nombre');
    api.answer(
      '/field_register/list_survey_restore_conflicts',
      done([{ kind: 'NameTaken', proposed_name: null, resolvable: false }]),
    );

    await user.click(within(dialog).getByRole('button', { name: 'Restaurar' }));

    expect(await within(dialog).findByText(/ningún arreglo resuelve/)).toBeInTheDocument();
    expect(calls(api, '/field_register/list_survey_restore_conflicts')).toHaveLength(2);
  });

  it('names the act that blocks the undo', async () => {
    const api = surveysApi().answer(
      '/field_register/get_survey_restore_undo_preview',
      done({ changes: [], blocked_by: 'deployment_added:RIV20-2002' }),
    );
    show(api, {
      dialog: {
        kind: 'undo',
        restored: { survey: DELETED.survey, code: 'PIL24', name: 'Piloto 2024' },
      },
    });
    const dialog = await screen.findByRole('dialog', { name: 'Deshacer la restauración de PIL24' });

    expect(
      await within(dialog).findByText(
        'No se puede deshacer: alguien añadió el despliegue RIV20-2002 a la campaña.',
      ),
    ).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Confirmar' })).toBeDisabled();
  });

  it('names the act that blocked the undo after the dialog read its preview (UC-35 V2.4)', async () => {
    const api = surveysApi().answer(
      '/field_register/undo_survey_restore',
      conflict('RestoreUndoBlocked'),
    );
    onFirstCall(api, '/field_register/undo_survey_restore', () => {
      api.answer(
        '/field_register/get_survey_restore_undo_preview',
        done({ changes: [], blocked_by: 'deployment_added:RIV20-2002' }),
      );
    });
    const { user } = show(api, {
      dialog: {
        kind: 'undo',
        restored: { survey: DELETED.survey, code: 'PIL24', name: 'Piloto 2024' },
      },
    });
    const dialog = await screen.findByRole('dialog', { name: 'Deshacer la restauración de PIL24' });
    await within(dialog).findByText('Recupera su nombre de antes, Piloto 2024.');

    await user.click(within(dialog).getByRole('button', { name: 'Confirmar' }));

    expect(
      await within(dialog).findByText(
        'No se puede deshacer: alguien añadió el despliegue RIV20-2002 a la campaña.',
      ),
    ).toBeInTheDocument();
    expect(calls(api, '/field_register/get_survey_restore_undo_preview')).toHaveLength(2);
    expect(calls(api, '/field_register/undo_survey_restore')).toHaveLength(1);
    expect(within(dialog).getByRole('button', { name: 'Confirmar' })).toBeDisabled();
  });
});

describe('the card «Colaboradores» of a survey', { timeout: 20_000 }, () => {
  // The three contributors of MON25 as a change must send them back: the account by its member,
  // and each typed name with its mark.
  const KEPT = [
    {
      member: null,
      typed_name: 'Fermín Olaizola',
      typed_kind: 'person',
      role: 'Técnico de campo',
    },
    {
      member: null,
      typed_name: 'Instituto Andino de Fauna',
      typed_kind: 'institution',
      role: 'Socio',
    },
    { member: MEMBER, typed_name: null, typed_kind: null, role: 'Investigadora principal' },
  ] as const;
  const BY_NAME = [...SURVEY.contributors].sort((left, right) =>
    left.name.localeCompare(right.name, 'es'),
  );
  const ORDERED: typeof SURVEY = { ...SURVEY, contributors: BY_NAME };
  const NORBERTO = PEOPLE[1]?.person ?? '';

  async function openCard(api = surveysApi(ORDERED)) {
    const { user } = show(api, { openSurvey: SURVEY.survey });
    const card = await screen.findByRole('group', { name: 'Colaboradores' });
    return { api, user, card };
  }

  function name(card: HTMLElement): HTMLElement {
    return within(card).getByRole('combobox', { name: 'Persona o institución' });
  }

  function chips(card: HTMLElement): readonly string[] {
    return within(card)
      .queryAllByRole('listitem')
      .map((chip) => chip.textContent);
  }

  async function addTyped(user: User, card: HTMLElement, typed: string): Promise<void> {
    await user.type(name(card), typed);
    await user.type(within(card).getByLabelText('Rol'), 'Socio');
    await user.click(within(card).getByRole('button', { name: 'Añadir' }));
  }

  // Keeps every call to an operation open until the test lets them end, all or the nth alone.
  function hold(api: FakeLocalApi, path: OperationPath): (nth?: number) => void {
    const call = api.call.bind(api);
    const opened: (() => void)[] = [];
    api.call = <Q extends OperationPath>(
      target: Q,
      input: OperationInput<Q>,
    ): Promise<OperationResult<Q>> => {
      const result = call(target, input);
      return target === path
        ? new Promise((resolve) => {
            opened.push(() => {
              resolve(result);
            });
          })
        : result;
    };
    return (nth) => {
      act(() => {
        const ended = nth === undefined ? opened.splice(0) : opened.splice(nth, 1);
        ended.forEach((open) => {
          open();
        });
      });
    };
  }

  it('saves the kept list and the member she picks at once, then reads the survey again', async () => {
    const { api, user, card } = await openCard();
    const reads = calls(api, '/field_register/get_survey').length;

    await user.type(name(card), 'norb');
    await user.keyboard('{ArrowDown}{Enter}');
    await user.type(within(card).getByLabelText('Rol'), ' Fotógrafo ');
    await user.click(within(card).getByRole('button', { name: 'Añadir' }));

    await notice('Norberto Quiroga quedó entre los colaboradores de Monitoreo 2025.');
    expect(updates(api)).toEqual([
      {
        member: MEMBER,
        survey: SURVEY.survey,
        warning_confirmed: false,
        changes: {
          name: null,
          period: null,
          design: null,
          contributors: [
            ...KEPT,
            { member: NORBERTO, typed_name: null, typed_kind: null, role: 'Fotógrafo' },
          ],
          deployments_to_add: [],
          deployments_to_remove: [],
        },
      },
    ]);
    expect(calls(api, '/field_register/get_survey')).toHaveLength(reads + 1);
    expect(name(card)).toHaveValue('');
    expect(name(card)).toHaveFocus();
  });

  it('sends a typed name with its mark and role after the kept ones', async () => {
    const { api, user, card } = await openCard();

    await user.type(name(card), ' Reserva Alisos ');
    await user.click(within(card).getByRole('radio', { name: 'Institución' }));
    await user.type(within(card).getByLabelText('Rol'), 'Anfitriona');
    await user.click(within(card).getByRole('button', { name: 'Añadir' }));

    await waitFor(() => {
      expect(updates(api)).toHaveLength(1);
    });
    expect(updates(api)[0]?.changes.contributors).toEqual([
      ...KEPT,
      {
        member: null,
        typed_name: 'Reserva Alisos',
        typed_kind: 'institution',
        role: 'Anfitriona',
      },
    ]);
  });

  it('saves the list without the contributor whose «Quitar» she presses', async () => {
    const { api, user, card } = await openCard();

    await user.click(
      within(card).getByRole('button', { name: 'Quitar a Instituto Andino de Fauna' }),
    );

    await notice('Instituto Andino de Fauna ya no está entre los colaboradores de Monitoreo 2025.');
    expect(updates(api)[0]?.changes.contributors).toEqual([KEPT[0], KEPT[2]]);
    expect(name(card)).toHaveFocus();
  });

  it('keeps what she typed and says why when the save fails', async () => {
    const api = surveysApi(ORDERED).answer('/field_register/update_survey', {
      outcome: 'core-unavailable',
    });
    const { user, card } = await openCard(api);

    await addTyped(user, card, 'Reserva Alisos');

    expect(await screen.findByText(FAILURE_TEXTS.noCore)).toBeInTheDocument();
    expect(name(card)).toHaveValue('Reserva Alisos');
    expect(within(card).getByLabelText('Rol')).toHaveValue('Socio');
    api.answer('/field_register/update_survey', done(undefined));
    await user.click(within(card).getByRole('button', { name: 'Añadir' }));
    await notice(/Reserva Alisos quedó entre los colaboradores/);
    expect(screen.queryByText(FAILURE_TEXTS.noCore)).toBeNull();
  });

  it('says that a survey credits nobody, and still offers the field', async () => {
    const { card } = await openCard(surveysApi({ ...SURVEY, contributors: [] }));

    expect(within(card).getByText('Sin colaboradores.')).toBeInTheDocument();
    expect(name(card)).toBeInTheDocument();
    // «Añadir» waits for a name, so the field cannot read as one she may skip.
    expect(within(card).queryByText('opcional')).toBeNull();
    expect(name(card)).not.toBeRequired();
  });

  it('shows the survey as it is now when someone changed it meanwhile (UC-35 E5)', async () => {
    const api = surveysApi(ORDERED).answer(
      '/field_register/update_survey',
      conflict('SurveyEditedMeanwhile'),
    );
    const { user, card } = await openCard(api);
    api.answer(
      '/field_register/get_survey',
      done({ ...ORDERED, contributors: BY_NAME.slice(0, 1) }),
    );

    await addTyped(user, card, 'Reserva Alisos');

    expect(await screen.findByText(/Otra persona cambió esta campaña/)).toBeInTheDocument();
    await waitFor(() => {
      expect(chips(card)).toEqual(['Fermín Olaizola · Técnico de campo · Persona']);
    });
    expect(updates(api)).toHaveLength(1);
    expect(screen.queryByRole('region', { name: /Avisos breves/ })?.textContent ?? '').not.toMatch(
      /quedó entre/,
    );
    api.answer('/field_register/update_survey', done(undefined));
    await user.click(within(card).getByRole('button', { name: 'Añadir' }));
    await notice(/Reserva Alisos quedó entre los colaboradores/);
    expect(screen.queryByText(/Otra persona cambió esta campaña/)).toBeNull();
  });

  it('refuses a second act while the save is in progress', async () => {
    const api = surveysApi(ORDERED);
    const release = hold(api, '/field_register/update_survey');
    const { user, card } = await openCard(api);

    await addTyped(user, card, 'Reserva Alisos');

    expect(screen.getByText('Guardando los colaboradores…')).toHaveAttribute('role', 'status');
    expect(within(card).getByRole('button', { name: 'Quitar a Fermín Olaizola' })).toHaveAttribute(
      'aria-disabled',
      'true',
    );
    expect(name(card)).toHaveAttribute('readonly');
    expect(within(card).getByLabelText('Rol')).toHaveAttribute('readonly');
    expect(within(card).getByRole('button', { name: 'Añadir' })).toHaveAttribute('aria-busy');
    await user.click(within(card).getByRole('button', { name: 'Añadir' }));
    await user.type(within(card).getByLabelText('Rol'), '{Enter}');
    await user.click(within(card).getByRole('button', { name: 'Quitar a Fermín Olaizola' }));
    expect(updates(api)).toHaveLength(1);
    release();
    await notice(/quedó entre los colaboradores/);
  });

  it('waits for the survey as it is now before another act', async () => {
    const api = surveysApi(ORDERED);
    const { user, card } = await openCard(api);
    api.answer('/field_register/get_survey', done({ ...ORDERED, contributors: BY_NAME.slice(1) }));
    const release = hold(api, '/field_register/get_survey');

    await user.click(within(card).getByRole('button', { name: 'Quitar a Fermín Olaizola' }));
    await notice(/Fermín Olaizola ya no está/);

    // The card still draws the list that she read before her save, which a second save would
    // send back whole.
    await user.click(within(card).getByRole('button', { name: 'Quitar a Nora Salcedo' }));
    expect(updates(api)).toHaveLength(1);
    release();
    await waitFor(() => {
      expect(chips(card)).toHaveLength(2);
    });
    await user.click(within(card).getByRole('button', { name: 'Quitar a Nora Salcedo' }));
    expect(updates(api)).toHaveLength(2);
  });

  it('removes one of two contributors who share a name', async () => {
    const guide = {
      name: 'Fermín Olaizola',
      kind: 'person',
      is_account: false,
      role: 'Guía',
      member: null,
    } as const;
    const api = surveysApi({ ...ORDERED, contributors: [...BY_NAME, guide] });
    const { user, card } = await openCard(api);

    const [, second] = within(card).getAllByRole('button', { name: 'Quitar a Fermín Olaizola' });
    await user.click(second ?? card);

    await notice(/Fermín Olaizola ya no está/);
    expect(updates(api)[0]?.changes.contributors).toEqual(KEPT);
  });

  it('moves the focus to the name when the pressed contributor is gone (UC-35 E5)', async () => {
    const api = surveysApi(ORDERED).answer(
      '/field_register/update_survey',
      conflict('SurveyEditedMeanwhile'),
    );
    const { user, card } = await openCard(api);
    api.answer(
      '/field_register/get_survey',
      done({ ...ORDERED, contributors: BY_NAME.slice(0, 2) }),
    );

    await user.click(within(card).getByRole('button', { name: 'Quitar a Nora Salcedo' }));

    await waitFor(() => {
      expect(chips(card)).toHaveLength(2);
    });
    expect(name(card)).toHaveFocus();
  });

  it('keeps the focus on a «Quitar» while contributors before it leave the list', async () => {
    const api = surveysApi(ORDERED);
    const { user, card } = await openCard(api);
    api.answer('/field_register/get_survey', done({ ...ORDERED, contributors: BY_NAME.slice(2) }));
    const release = hold(api, '/field_register/get_survey');
    await user.click(within(card).getByRole('button', { name: 'Quitar a Fermín Olaizola' }));
    await notice(/Fermín Olaizola ya no está/);
    const kept = within(card).getByRole('button', { name: 'Quitar a Nora Salcedo' });
    kept.focus();

    release();

    await waitFor(() => {
      expect(chips(card)).toHaveLength(1);
    });
    expect(kept).toHaveFocus();
  });

  it('names an account without a name by its role', async () => {
    const unnamed = BY_NAME.map((each) => (each.is_account ? { ...each, name: '' } : each));
    const api = surveysApi({ ...ORDERED, contributors: unnamed });
    const { user, card } = await openCard(api);

    expect(chips(card)[2]).toContain('Cuenta sin nombre · Investigadora principal');
    await user.click(
      within(card).getByRole('button', {
        name: 'Quitar a Cuenta sin nombre, Investigadora principal',
      }),
    );

    await notice(/Cuenta sin nombre ya no está/);
    expect(updates(api)[0]?.changes.contributors).toEqual(KEPT.slice(0, 2));
  });

  // Each save asks for its own read, whichever of the two ends first.
  it.each([
    ['the card', 0],
    ['the dialog', 1],
  ])('reads the survey after each of two saves when %s ends first', async (_first, nth) => {
    const api = surveysApi(ORDERED);
    const release = hold(api, '/field_register/update_survey');
    const { user, card } = await openCard(api);
    const reads = calls(api, '/field_register/get_survey').length;
    await user.click(within(card).getByRole('button', { name: 'Quitar a Fermín Olaizola' }));
    await user.click(screen.getByRole('button', { name: 'Editar' }));
    const dialog = await screen.findByRole('dialog', { name: 'Editar Monitoreo 2025' });
    await user.type(within(dialog).getByLabelText('Nombre'), ' norte');
    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));
    await waitFor(() => {
      expect(updates(api)).toHaveLength(2);
    });

    release(nth);
    await waitFor(() => {
      expect(calls(api, '/field_register/get_survey')).toHaveLength(reads + 1);
    });
    release();

    await waitFor(() => {
      expect(calls(api, '/field_register/get_survey')).toHaveLength(reads + 2);
    });
  });

  const FAILURES = [
    ['a refusal of E5', conflict('SurveyEditedMeanwhile'), /Otra persona cambió esta campaña/],
    ['a failed save', { outcome: 'core-unavailable' } as const, FAILURE_TEXTS.noCore],
  ] as const;

  it.each(FAILURES)('forgets %s once «Editar» saves the survey', async (_case, result, said) => {
    const api = surveysApi(ORDERED).answer('/field_register/update_survey', result);
    const { user, card } = await openCard(api);
    await addTyped(user, card, 'Reserva Alisos');
    expect(await screen.findByText(said)).toBeInTheDocument();
    api.answer('/field_register/update_survey', done(undefined));

    await user.click(screen.getByRole('button', { name: 'Editar' }));
    const dialog = await screen.findByRole('dialog', { name: 'Editar Monitoreo 2025' });
    await user.type(within(dialog).getByLabelText('Nombre'), ' norte');
    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    await notice(/quedó guardada/);
    expect(screen.queryByText(said)).toBeNull();
  });

  it.each(FAILURES)('tells her of %s after she left the page', async (_case, result, said) => {
    const api = surveysApi(ORDERED).answer('/field_register/update_survey', result);
    const release = hold(api, '/field_register/update_survey');
    const { user, card } = await openCard(api);
    await addTyped(user, card, 'Reserva Alisos');
    await user.click(screen.getByRole('button', { name: 'Todas las campañas' }));

    release();

    await notice(/No se guardaron los colaboradores de Monitoreo 2025\./);
    expect(screen.getByRole('region', { name: /Avisos breves/ })).toHaveTextContent(said);
  });

  it('offers no member who is already a contributor', async () => {
    const { user, card } = await openCard();

    await user.type(name(card), 'nor');

    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Norberto Quiroga',
    ]);
  });

  it('holds back a picked member who became a contributor meanwhile (UC-35 E5)', async () => {
    const api = surveysApi(ORDERED).answer(
      '/field_register/update_survey',
      conflict('SurveyEditedMeanwhile'),
    );
    const { user, card } = await openCard(api);
    api.answer(
      '/field_register/get_survey',
      done({
        ...ORDERED,
        contributors: [
          ...BY_NAME,
          {
            name: 'Norberto Quiroga',
            kind: 'person',
            is_account: true,
            role: 'Fotógrafo',
            member: NORBERTO,
          },
        ],
      }),
    );
    await user.type(name(card), 'norb');
    await user.keyboard('{ArrowDown}{Enter}');
    await user.type(within(card).getByLabelText('Rol'), 'Fotógrafo');

    await user.click(within(card).getByRole('button', { name: 'Añadir' }));

    await waitFor(() => {
      expect(chips(card)).toHaveLength(4);
    });
    expect(within(card).getByRole('button', { name: 'Añadir' })).toBeDisabled();
    expect(name(card)).toHaveFocus();
    expect(
      within(card).getByText('Norberto Quiroga ya está entre los colaboradores.'),
    ).toHaveAttribute('role', 'status');
  });

  it('discards what she typed and did not add when she leaves the page (UC-35 V1)', async () => {
    const { api, user, card } = await openCard();
    await user.type(name(card), 'Reserva Alisos');

    await user.click(screen.getByRole('button', { name: 'Todas las campañas' }));
    await user.click(await screen.findByRole('button', { name: 'Monitoreo 2025' }));

    const again = await screen.findByRole('group', { name: 'Colaboradores' });
    expect(name(again)).toHaveValue('');
    expect(updates(api)).toHaveLength(0);
  });

  // The last row is a window that still takes her for a coordinator while the core does not:
  // a save from that list would send an account as a typed name.
  it.each([
    ['an expert', SurveyAccess.Expert],
    ['an annotator', SurveyAccess.Reader],
    ['a coordinator whom the core takes for an expert', SurveyAccess.Coordinator],
  ])('shows %s the chips alone, and reads no members (D-606)', async (_role, access) => {
    const api = surveysApi(EXPERT_SURVEY);
    show(api, { access, openSurvey: SURVEY.survey });

    expect(await screen.findByText('Instituto Andino de Fauna · Socio')).toBeInTheDocument();
    expect(screen.getByText('(cuenta de PACHA)')).toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: 'Persona o institución' })).toBeNull();
    expect(screen.queryByRole('button', { name: /^Quitar a/ })).toBeNull();
    expect(calls(api, '/synchronisation/get_people_listing')).toEqual([]);
  });
});
