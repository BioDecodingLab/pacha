/** The sign-up flows of UC-44 against a fake core. */

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { type ReactNode, useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { useTimeOnScreen } from '../annotate-sequence/use-time-on-screen.ts';
import { FollowUps } from './FollowUps.tsx';
import {
  ACCOUNT,
  AZURE_CLIENT,
  done,
  GOOGLE_CLIENT,
  invitedApi,
  joinCode,
  NUBE,
  PARAMO,
  refused,
} from './sign-up.fixtures.ts';
import { SignUp } from './SignUp.tsx';
import { SIGN_UP_TEXTS } from './texts.ts';
import { EveryPart } from '../../testing/every-part.tsx';
import { tabStops } from '../../testing/tab-stops.ts';

const P = '/synchronisation/';

// Answers one operation in its own way and every other as the fake does.
function answering(
  api: FakeLocalApi,
  operation: string,
  answer: (count: number) => Promise<unknown>,
): void {
  const call = api.call.bind(api);
  let count = 0;
  vi.spyOn(api, 'call').mockImplementation((path, input) => {
    const set = call(path, input);
    if (path !== `${P}${operation}`) {
      return set;
    }
    count += 1;
    return answer(count) as typeof set;
  });
}

// Radix's switch measures its hidden input with ResizeObserver, which jsdom lacks.
class SilentResizeObserver {
  observe(): void {
    // jsdom draws no layout, so the observer has no size to report.
  }
  unobserve(): void {
    // Nothing was observed.
  }
  disconnect(): void {
    // Nothing was observed.
  }
}

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
});

// A test that fails must not leave a spy, such as a frozen clock, to the tests after it
// (C18 of D-1066).
afterEach(() => {
  vi.restoreAllMocks();
});

interface Drawn {
  readonly user: UserEvent;
  readonly onRegistered: ReturnType<typeof vi.fn<() => void>>;
  readonly onDone: ReturnType<typeof vi.fn<() => void>>;
  readonly onFound: ReturnType<typeof vi.fn<() => void>>;
}

function draw(api: FakeLocalApi, { everyPart = true } = {}): Drawn {
  const onDone = vi.fn<() => void>();
  const onFound = vi.fn<() => void>();
  const onRegistered = vi.fn<() => void>();
  render(
    <LocalApiProvider api={api}>
      <SignUp onDone={onDone} onFoundInstead={onFound} onRegistered={onRegistered} />
    </LocalApiProvider>,
    everyPart ? { wrapper: EveryPart } : undefined,
  );
  return { user: userEvent.setup(), onDone, onFound, onRegistered };
}

const press = async (user: UserEvent, name: RegExp | string): Promise<void> => {
  await user.click(screen.getByRole('button', { name }));
};

const type = async (user: UserEvent, label: string, text: string): Promise<void> => {
  await user.type(screen.getByLabelText(label), text);
};

// The title shows before the card's effect moves the focus to the heading, and on a loaded
// machine a test can go on in between. `see` therefore waits for the focus too (D-1106, D-1119).
const see = async (title: string): Promise<void> => {
  const heading = await screen.findByRole('heading', { level: 1, name: title });
  await waitFor(() => {
    expect(heading).toHaveFocus();
  });
};

async function signIn(user: UserEvent, code: string = joinCode()): Promise<void> {
  await type(user, 'Código para unirse', code);
  await press(user, /^Entrar con/u);
}

async function toDetails(user: UserEvent): Promise<void> {
  await signIn(user);
  await see('Confirma tu organización');
  await press(user, 'Unirme');
  await see('¿Cómo te verán los demás?');
}

async function fillAndEnter(user: UserEvent, name = 'Sara O.'): Promise<void> {
  await type(user, 'Nombre visible', name);
  await user.click(screen.getByRole('checkbox'));
  await press(user, 'Entrar a PACHA');
}

const paths = (api: FakeLocalApi): string[] => api.calls.map((call) => call.path.replace(P, ''));

const inputOf = (api: FakeLocalApi, operation: string): unknown =>
  api.calls.find((call) => call.path === `${P}${operation}`)?.input;

const inputsOf = (api: FakeLocalApi, operation: string): unknown[] =>
  api.calls.filter((call) => call.path === `${P}${operation}`).map((call) => call.input);

// The stage that the brand panel marks, which a screen reader hears as the current step.
const currentStage = (): string | null =>
  screen.getByRole('listitem', { current: 'step' }).textContent;

async function fillDrive(user: UserEvent, folder = '/unidad/PACHA'): Promise<void> {
  await press(user, SIGN_UP_TEXTS.join.networkDrive);
  await type(user, 'Carpeta', folder);
  await type(user, 'Usuario', ' jparedes ');
  await type(user, 'Contraseña', 'clave-inventada');
  await press(user, 'Abrir la carpeta');
}

async function driveDetails(user: UserEvent): Promise<void> {
  await fillDrive(user);
  await screen.findByText(SIGN_UP_TEXTS.network.signed);
  await press(user, 'Seguir');
  await see('¿Cómo te verán los demás?');
}

const LOGIN = { user_name: 'jparedes', password: 'clave-inventada' };

const folder = { folder: 'PACHA · Fundación Páramo Vivo', shared_by: 'Mateo Lara' };

// Most tests of this file walk the sign-up: they type a code and names and press through its
// cards. The node's parallel checks cut the longest walk, which takes about 1.5 s alone. Rule 10
// of docs/testing.md gives a longer limit to a walk of 0.8 s or more alone, because the checks can
// slow it past vitest's default of 5 s. Each test of this file may therefore run for up to 20 s,
// so the file's next walk has the limit too. The waits keep testing-library's 1 s, and a walk that
// hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('the sign-up of an invited person', WALK, () => {
  it('signs in with her code, confirms, writes her names and reads what PACHA did (main)', async () => {
    const api = invitedApi();
    const { user, onDone } = draw(api);

    expect(screen.getByText(SIGN_UP_TEXTS.join.log)).toBeVisible();
    // The first card leaves the focus where the window put it.
    expect(screen.getByRole('heading', { level: 1 })).not.toHaveFocus();
    await toDetails(user);
    const fullName = screen.getByLabelText('Tu nombre completo');
    expect(screen.getByText(SIGN_UP_TEXTS.details.fullNameFilled)).toBeVisible();
    expect(currentStage()).toContain('Tu nombre visible');
    await fillAndEnter(user);
    await see('Tu registro está listo');
    expect(currentStage()).toContain('Listo');
    expect(screen.getByText(SIGN_UP_TEXTS.ready.readable)).toBeVisible();
    expect(fullName).not.toBeInTheDocument();
    await press(user, 'Ir al inicio');

    expect(inputOf(api, 'sign_up')).toEqual({
      storage_account: ACCOUNT,
      request: {
        organisation: PARAMO.organisation,
        full_name: 'Sara Ortiz',
        display_name: 'Sara O.',
        commitment_accepted: true,
        language: 'Spanish',
        credentials: null,
      },
    });
    expect(inputOf(api, 'get_disk_lock_advice')).toEqual({ this_computer: 'llave-inventada' });
    expect(
      screen.getByText('Sara O. · anotador · tu cuenta coincide con tu registro'),
    ).toBeVisible();
    expect(screen.getByText('Disco bloqueado.')).toBeVisible();
    expect(screen.getByText(SIGN_UP_TEXTS.ready.key(PARAMO.name))).toBeVisible();
    expect(screen.getByText(SIGN_UP_TEXTS.ready.folders.shared)).toBeVisible();
    expect(onDone).toHaveBeenCalledOnce();
    expect(inputOf(api, 'get_sign_up_result')).toEqual({
      organisation: PARAMO.organisation,
      storage_account: ACCOUNT,
    });
  });

  it('records nothing when she withdraws or does not accept the commitment (V2)', async () => {
    const api = invitedApi();
    const { user } = draw(api);

    await toDetails(user);
    await type(user, 'Nombre visible', 'Sara');
    await press(user, 'Entrar a PACHA');
    const asked = screen.getByText(SIGN_UP_TEXTS.details.commitmentMissing);
    await user.click(screen.getByRole('switch'));
    await user.click(screen.getByRole('checkbox'));
    await press(user, 'Entrar a PACHA');
    const computer = screen.getByText(SIGN_UP_TEXTS.details.computerMissing);
    expect(screen.getByRole('switch')).toHaveAccessibleDescription(
      SIGN_UP_TEXTS.details.computerMissing,
    );
    await press(user, 'Cancelar');

    expect(asked).not.toBeInTheDocument();
    expect(computer).not.toBeInTheDocument();
    await see(SIGN_UP_TEXTS.join.title);
    expect(screen.getAllByText('No se guardó nada.')[0]).toBeInTheDocument();
    expect(paths(api)).not.toContain('sign_up');
    expect(paths(api)).not.toContain('register_computer_key');
  });

  it('offers the founding from the start and once after a sign-in without a code (V3)', async () => {
    const api = invitedApi();
    const { user, onFound } = draw(api);
    const offer = (): HTMLElement[] =>
      screen.getAllByRole('button', { name: 'Fundar una organización' });

    // A newcomer cannot guess that a sign-in with an empty field would offer it.
    expect(offer()).toHaveLength(1);
    expect(offer()[0]).toHaveAccessibleDescription(
      'Si tu organización todavía no usa PACHA, fúndala aquí.',
    );
    await press(user, 'Entrar con Google');
    // A screen reader reads the message at once, so it stands as an alert.
    expect(screen.getByRole('alert')).toHaveTextContent(SIGN_UP_TEXTS.join.missingCode);
    expect(offer()).toHaveLength(1);
    await press(user, 'Fundar una organización');

    expect(onFound).toHaveBeenCalledOnce();
    expect(api.calls).toEqual([]);
  });

  it('refuses a cut code before any call and marks its field (E11)', async () => {
    const api = invitedApi();
    const { user } = draw(api);

    await signIn(user, joinCode().slice(0, -4));

    expect(screen.getByLabelText('Código para unirse')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Código para unirse')).toHaveFocus();
    expect(screen.getByText(SIGN_UP_TEXTS.join.invalidCode)).toBeVisible();
    expect(api.calls).toEqual([]);
  });

  it.each(['ClientNotRecognised', 'ProgramInterfaceNotSwitchedOn'])(
    'marks the code whose client the storage refuses with %s (E11)',
    async (exception) => {
      const api = invitedApi().answer(`${P}get_storage_account`, refused(503, exception));
      const { user } = draw(api);

      await signIn(user);

      expect(await screen.findByText(SIGN_UP_TEXTS.join.refusedClient)).toBeVisible();
      const code = screen.getByLabelText('Código para unirse');
      expect(code).toHaveAttribute('aria-invalid', 'true');
      await waitFor(() => {
        expect(code).toHaveFocus();
      });
      expect(paths(api)).toEqual(['get_storage_account']);
    },
  );

  it('signs in again with the new code that replaces the refused one (E11)', async () => {
    const api = invitedApi().answer(`${P}get_storage_account`, refused(503, 'ClientNotRecognised'));
    const { user } = draw(api);
    await signIn(user);
    await screen.findByText(SIGN_UP_TEXTS.join.refusedClient);

    await user.clear(screen.getByLabelText('Código para unirse'));
    expect(screen.queryByText(SIGN_UP_TEXTS.join.refusedClient)).not.toBeInTheDocument();
    api.answer(`${P}get_storage_account`, done(ACCOUNT));
    await signIn(user, joinCode(AZURE_CLIENT));
    await see('Confirma tu organización');

    expect(inputsOf(api, 'get_storage_account')).toMatchObject([
      { client: { client_id: GOOGLE_CLIENT } },
      { client: { client_id: AZURE_CLIENT } },
    ]);
  });

  it('marks the second code when the storage refuses the client of the second (E11, V5)', async () => {
    const api = invitedApi();
    answering(api, 'get_storage_account', (count) =>
      Promise.resolve(count === 1 ? done(ACCOUNT) : refused(503, 'ClientNotRecognised')),
    );
    const { user } = draw(api);

    await press(user, SIGN_UP_TEXTS.join.addCode);
    await type(user, 'Código para unirse 2', joinCode(AZURE_CLIENT));
    await signIn(user);

    await screen.findByText(SIGN_UP_TEXTS.join.refusedClient);
    expect(screen.getByLabelText('Código para unirse 2')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Código para unirse')).not.toHaveAttribute('aria-invalid');
    expect(paths(api)).toEqual(['get_storage_account', 'get_storage_account']);
  });

  it('marks the field of the refused code when an earlier field is empty (E11, V5)', async () => {
    const api = invitedApi().answer(`${P}get_storage_account`, refused(503, 'ClientNotRecognised'));
    const { user } = draw(api);

    await press(user, SIGN_UP_TEXTS.join.addCode);
    await type(user, 'Código para unirse 2', joinCode());
    await press(user, /^Entrar con/u);

    await screen.findByText(SIGN_UP_TEXTS.join.refusedClient);
    expect(screen.getByLabelText('Código para unirse 2')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Código para unirse')).not.toHaveAttribute('aria-invalid');
  });

  it('signs in to Microsoft with the code of an Azure client', async () => {
    const api = invitedApi();
    const { user } = draw(api);

    await signIn(user, joinCode(AZURE_CLIENT));
    await see('Confirma tu organización');

    expect(inputOf(api, 'get_storage_account')).toMatchObject({
      storage: 'OneDrive',
      client: { client_id: AZURE_CLIENT },
    });
    expect(screen.getByText(/Entraste con tu cuenta de Microsoft/u)).toBeVisible();
  });

  it('says what the refused access reaches, and that an administrator blocks it (E10)', async () => {
    const api = invitedApi()
      .answer(`${P}get_storage_account`, refused(500))
      .answer(
        `${P}get_access_reach`,
        done({
          wording: 'Los archivos que usas con PACHA',
          blocked_by_administrator: true,
          client_may_be_full: false,
        }),
      );
    const { user } = draw(api);

    await signIn(user);

    expect(await screen.findByText('Los archivos que usas con PACHA')).toBeVisible();
    expect(screen.getByText(SIGN_UP_TEXTS.declined.blocked)).toBeVisible();
    expect(paths(api)).not.toContain('list_organisations_found');
  });

  it('draws the card of a full client, which asks for the new code (E14)', async () => {
    const api = invitedApi()
      .answer(`${P}get_storage_account`, refused(500))
      .answer(
        `${P}get_access_reach`,
        done({ wording: 'Tu Drive', blocked_by_administrator: false, client_may_be_full: true }),
      );
    const { user } = draw(api);

    await signIn(user);

    const told = await screen.findByRole('alert');
    expect(within(told).getByText(SIGN_UP_TEXTS.mayBeFull.message)).toBeVisible();
    expect(within(told).getByText(SIGN_UP_TEXTS.mayBeFull.wait)).toBeVisible();
    // The words of a person who refused the access herself would blame the wrong cause (E10).
    expect(
      screen.queryByText(SIGN_UP_TEXTS.declined.message('Google Drive')),
    ).not.toBeInTheDocument();
    expect(screen.queryByText('Tu Drive')).not.toBeInTheDocument();
    // Her code stays, because she may only have left Google's page open.
    const code = screen.getByRole('textbox', { name: 'Código para unirse' });
    expect(code).toHaveValue(joinCode());
    expect(code).toHaveAttribute('placeholder', SIGN_UP_TEXTS.mayBeFull.codePlaceholder);
    await press(user, SIGN_UP_TEXTS.join.addCode);
    expect(screen.getByRole('textbox', { name: 'Código para unirse 2' })).toHaveAttribute(
      'placeholder',
      SIGN_UP_TEXTS.join.codePlaceholder,
    );
  });

  it('stops at a computer login that another account uses (E7)', async () => {
    const api = invitedApi().answer(`${P}get_storage_account`, refused(409, 'ComputerLoginInUse'));
    const { user } = draw(api);

    await signIn(user);
    await see(SIGN_UP_TEXTS.loginInUse.title);
    await press(user, 'Entendido');

    await see(SIGN_UP_TEXTS.join.title);
  });

  it.each([
    [
      'a founding record without a valid signature (E5)',
      [folder],
      [],
      'unsigned',
      'Pegar otro código',
    ],
    ['folders that match no code (E12)', [], [folder], 'mismatch', 'Entendido'],
    ['no folder at all (E4)', [], [], 'noOrganisation', 'Entrar con otra cuenta'],
  ] as const)('says why nothing opens: %s', async (_, forged, others, card, back) => {
    const api = invitedApi()
      .answer(`${P}list_organisations_found`, done([]))
      .answer(`${P}list_folders_failing_check`, done([...forged]))
      .answer(`${P}list_folders_with_founding_record`, done([...others]));
    const { user } = draw(api);

    await signIn(user);

    await see(SIGN_UP_TEXTS[card].title);
    expect(paths(api)).not.toContain('sign_up');
    expect(screen.queryByText(new RegExp(ACCOUNT, 'u')) !== null).toBe(card === 'noOrganisation');
    expect(screen.queryByText(/Mateo Lara/u) !== null).toBe(card !== 'noOrganisation');
    expect(inputOf(api, 'list_folders_failing_check')).toEqual({
      join_codes: [joinCode()],
      storage_account: ACCOUNT,
    });
    expect(inputsOf(api, 'list_folders_with_founding_record')).toEqual(
      card === 'unsigned' ? [] : [{ storage_account: ACCOUNT }],
    );
    await press(user, back);
    await see(SIGN_UP_TEXTS.join.title);
  });

  it('names the organisation where the storage names no sharer, on each card of its folder', async () => {
    const api = invitedApi().answer(
      `${P}list_organisations_found`,
      done([{ ...PARAMO, shared_by: '' }]),
    );
    const { user } = draw(api);

    await signIn(user);
    await see('Confirma tu organización');
    expect(screen.getByRole('checkbox', { name: PARAMO.name })).toBeChecked();
    expect(screen.queryByText(/compartió/u)).toBeNull();
    expect(screen.getByText('FP')).toBeInTheDocument();
    await press(user, 'Unirme');

    await see('¿Cómo te verán los demás?');
    expect(screen.queryByText(/compartió/u)).toBeNull();
    expect(screen.getByText('FP')).toBeInTheDocument();
  });

  it.each([
    ['unsigned', [{ ...folder, shared_by: '' }], [], ['En tu Google Drive']],
    ['mismatch', [], [{ ...folder, shared_by: '' }], ['No coincide con tu código', 'FP']],
  ] as const)(
    'leaves the sharer out of the card «%s» where the storage names nobody (E5, E12)',
    async (card, forged, others, shown) => {
      const api = invitedApi()
        .answer(`${P}list_organisations_found`, done([]))
        .answer(`${P}list_folders_failing_check`, done([...forged]))
        .answer(`${P}list_folders_with_founding_record`, done([...others]));
      const { user } = draw(api);

      await signIn(user);

      await see(SIGN_UP_TEXTS[card].title);
      expect(screen.getByText(folder.folder)).toBeVisible();
      expect(screen.queryByText(/compartió/u)).toBeNull();
      for (const text of shown) {
        expect(screen.getByText(text)).toBeVisible();
      }
    },
  );

  it('shows an organisation and the copy of its founding record in two rows (E12)', async () => {
    const complaint = vi.spyOn(console, 'error');
    const copy = { ...PARAMO, shared_by: 'Mateo Lara' };
    const api = invitedApi().answer(`${P}list_organisations_found`, done([PARAMO, copy]));
    const { user } = draw(api);

    await signIn(user);

    await see('Confirma tus organizaciones');
    // Each avatar shows the sharer's initials beside the organisation's name (frame 959:174336).
    for (const [sharer, initials] of [
      [PARAMO.shared_by, 'NS'],
      [copy.shared_by, 'ML'],
    ] as const) {
      expect(screen.getByText(SIGN_UP_TEXTS.confirm.sharedBy(sharer))).toBeVisible();
      expect(screen.getByText(initials)).toBeVisible();
    }
    // React complains of two rows with one key, since it may then draw one of them twice.
    expect(complaint).not.toHaveBeenCalled();
  });

  it.each([
    [
      'unsigned',
      'list_folders_failing_check',
      ['«Compartidos conmigo», en tu Google Drive', 'En tu Google Drive'],
    ],
    ['mismatch', 'list_folders_with_founding_record', ['ML', 'FP']],
  ] as const)(
    'shows a shared folder and one of the same name without a sharer in two rows of «%s» (E5, E12)',
    async (card, query, shown) => {
      const complaint = vi.spyOn(console, 'error');
      const api = invitedApi()
        .answer(`${P}list_organisations_found`, done([]))
        .answer(`${P}list_folders_failing_check`, done([]))
        .answer(`${P}${query}`, done([folder, { ...folder, shared_by: '' }]));
      const { user } = draw(api);

      await signIn(user);

      await see(SIGN_UP_TEXTS[card].title);
      expect(screen.getAllByText(folder.folder)).toHaveLength(2);
      for (const text of shown) {
        expect(screen.getByText(text)).toBeVisible();
      }
      expect(complaint).not.toHaveBeenCalled();
    },
  );

  it('takes a person with no folder to the founding (E4)', async () => {
    const api = invitedApi()
      .answer(`${P}list_organisations_found`, done([]))
      .answer(`${P}list_folders_failing_check`, done([]))
      .answer(`${P}list_folders_with_founding_record`, done([]));
    const { user, onFound } = draw(api);

    await signIn(user);
    await see(SIGN_UP_TEXTS.noOrganisation.title);
    await press(user, 'Fundar una organización');

    expect(onFound).toHaveBeenCalledOnce();
  });

  it('keeps her on the form for an empty or a taken display name (E6)', async () => {
    const api = invitedApi().answer(`${P}sign_up`, refused(409, 'DisplayNameInUse'));
    const { user } = draw(api);

    await toDetails(user);
    await user.clear(screen.getByLabelText('Tu nombre completo'));
    await press(user, 'Entrar a PACHA');
    expect(screen.getByLabelText('Tu nombre completo')).toHaveFocus();
    expect(screen.getByText(SIGN_UP_TEXTS.details.displayNameMissing)).toBeVisible();
    const lacks = screen.getByText(SIGN_UP_TEXTS.details.fullNameMissing);
    const sent = paths(api).includes('sign_up');
    await press(user, 'Entrar a PACHA');
    expect(screen.getByLabelText('Tu nombre completo')).toHaveFocus();
    await type(user, 'Tu nombre completo', 'Sara Ortiz');
    // Each error leaves as soon as she fills its field.
    expect(lacks).not.toBeInTheDocument();
    await fillAndEnter(user, 'Noa');

    expect(sent).toBe(false);
    expect(await screen.findByText(SIGN_UP_TEXTS.details.displayNameInUse)).toBeVisible();
    expect(screen.getByLabelText('Nombre visible')).toHaveValue('Noa');
  });

  it('registers this computer for a member without asking her names again (V4)', async () => {
    const api = invitedApi().answer(
      `${P}get_sign_up_result`,
      done({
        organisation: PARAMO.name,
        roles: ['expert'],
        account: ACCOUNT,
        computer_key: 'llave-nueva',
      }),
    );
    const { user, onRegistered } = draw(api);

    await toDetails(user);
    await press(user, SIGN_UP_TEXTS.details.already);
    await see('Agregaste esta computadora');
    expect(onRegistered).toHaveBeenCalledOnce();
    expect(screen.getByText(SIGN_UP_TEXTS.ready.keyAdded(PARAMO.name))).toBeVisible();
    // The avatar shows her initials, not those of the person who shared the folder.
    expect(screen.getByText('SO')).toBeInTheDocument();

    expect(inputOf(api, 'register_computer_key')).toEqual({
      organisation: PARAMO.organisation,
      storage_account: ACCOUNT,
      credentials: null,
    });
    expect(paths(api)).not.toContain('sign_up');
    expect(screen.getByText('experto · PACHA reconoció tu cuenta')).toBeVisible();
    expect(screen.getByText(SIGN_UP_TEXTS.ready.folders.restricted)).toBeVisible();
    expect(screen.queryByText(SIGN_UP_TEXTS.ready.coordinatorLock)).not.toBeInTheDocument();
    expect(screen.getByText(SIGN_UP_TEXTS.ready.told)).toBeVisible();
    expect(screen.getByText(SIGN_UP_TEXTS.ready.arrives)).toBeVisible();
  });

  it('asks for the form when no record matches the added computer', async () => {
    const api = invitedApi().answer(`${P}register_computer_key`, refused(404, 'UnknownIdentifier'));
    const { user } = draw(api);

    await toDetails(user);
    await press(user, SIGN_UP_TEXTS.details.already);

    expect(await screen.findByText(SIGN_UP_TEXTS.details.notRegistered)).toBeVisible();
  });

  it('offers no other computer to a person nobody recorded (E2)', async () => {
    const api = invitedApi()
      .answer(
        `${P}get_sign_up_prefill`,
        done({ suggested_full_name: null, recorded_by_coordinator: false, commitment_text: 'c.' }),
      )
      .answer(
        `${P}get_sign_up_result`,
        done({ organisation: PARAMO.name, roles: [], account: ACCOUNT, computer_key: 'k' }),
      );
    const { user } = draw(api);

    await toDetails(user);
    expect(
      screen.queryByRole('button', { name: SIGN_UP_TEXTS.details.already }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(new RegExp(SIGN_UP_TEXTS.details.matched, 'u'))).toBeNull();
    expect(screen.getByText(SIGN_UP_TEXTS.details.fullNameHint)).toBeVisible();
    await type(user, 'Tu nombre completo', 'Bruno Vera');
    await fillAndEnter(user, 'Bruno');
    await see('Tu registro está listo');

    expect(screen.getByText(SIGN_UP_TEXTS.ready.awaiting)).toBeVisible();
    expect(screen.queryByText(SIGN_UP_TEXTS.ready.told)).not.toBeInTheDocument();
    expect(screen.queryByText(SIGN_UP_TEXTS.ready.arrives)).not.toBeInTheDocument();
    expect(screen.getByText('Bruno · miembro esperando un rol')).toBeVisible();
  });

  it('warns of an unlocked disk without stopping, and names a coordinator’s folders (V7, V8)', async () => {
    const api = invitedApi()
      .answer(`${P}get_disk_lock_advice`, done('DeviceEncryption'))
      .answer(
        `${P}get_sign_up_result`,
        done({
          organisation: PARAMO.name,
          roles: ['coordinator'],
          account: ACCOUNT,
          computer_key: 'k',
        }),
      );
    const { user } = draw(api);

    await toDetails(user);
    await fillAndEnter(user);
    await see('Tu registro está listo');

    expect(screen.getByRole('alert')).toHaveTextContent('activa «Cifrado de dispositivo».');
    expect(screen.getByText(SIGN_UP_TEXTS.ready.unlockedRecheck)).toBeVisible();
    expect(
      screen.getByText('Disco sin bloquear: «Cifrado de dispositivo» está apagado.'),
    ).toBeVisible();
    expect(screen.queryByText('Disco bloqueado.')).not.toBeInTheDocument();
    expect(screen.getByText(SIGN_UP_TEXTS.ready.folders.coordinator)).toBeVisible();
    expect(screen.getByText(SIGN_UP_TEXTS.ready.coordinatorLock)).toBeVisible();
  });

  it('says that it could not check the disk, and never that it is locked (V7)', async () => {
    const api = invitedApi().answer(`${P}get_disk_lock_advice`, refused(500, 'CoreFault'));
    const { user } = draw(api);

    await toDetails(user);
    await fillAndEnter(user);
    await see('Tu registro está listo');

    expect(screen.getByText(SIGN_UP_TEXTS.ready.diskUnread)).toBeVisible();
    expect(screen.queryByText('Disco bloqueado.')).not.toBeInTheDocument();
    expect(screen.queryByText(SIGN_UP_TEXTS.ready.coordinatorLock)).not.toBeInTheDocument();
  });

  it('reads the summary again when the first reading fails', async () => {
    const api = invitedApi().answer(`${P}get_sign_up_result`, refused(503, 'CoreNotStarted'));
    const { user } = draw(api);

    await toDetails(user);
    await fillAndEnter(user);
    await see(SIGN_UP_TEXTS.ready.unreadTitle);
    api.answer(
      `${P}get_sign_up_result`,
      done({ organisation: PARAMO.name, roles: [], account: ACCOUNT, computer_key: 'k' }),
    );
    await press(user, SIGN_UP_TEXTS.ready.readAgain);

    await see('Tu registro está listo');
    expect(paths(api).filter((path) => path === 'sign_up')).toHaveLength(1);
  });

  it('leaves a summary that the core keeps refusing for the start screen', async () => {
    const api = invitedApi().answer(`${P}get_sign_up_result`, refused(404, 'UnknownIdentifier'));
    const { user, onDone } = draw(api);

    await toDetails(user);
    await fillAndEnter(user);
    await see(SIGN_UP_TEXTS.ready.unreadTitle);
    await press(user, 'Ir al inicio');

    expect(onDone).toHaveBeenCalledOnce();
  });

  it('gives a way to the start screen when the core refuses the next organisation (V5)', async () => {
    const third = {
      ...NUBE,
      organisation: '00000000-0000-4000-8000-000000000003',
      name: 'Red Alta',
    };
    const api = invitedApi().answer(`${P}list_organisations_found`, done([PARAMO, NUBE, third]));
    const prefill = await api.call('/synchronisation/get_sign_up_prefill', {
      organisation: PARAMO.organisation,
      storage_account: ACCOUNT,
    });
    // The core opens the first form and, at a second try, the one of the second organisation.
    answering(api, 'get_sign_up_prefill', (count) =>
      Promise.resolve(count === 1 || count === 3 ? prefill : refused(404, 'UnknownIdentifier')),
    );
    const { user, onDone } = draw(api);
    const wayOut = (): HTMLElement | null => screen.queryByRole('button', { name: 'Ir al inicio' });

    await signIn(user);
    await see('Confirma tus organizaciones');
    await press(user, 'Unirme a las 3');
    await see('¿Cómo te verán los demás?');
    await fillAndEnter(user);
    await see('Tu registro está listo');
    expect(wayOut()).not.toBeInTheDocument();
    await press(user, `Seguir con ${NUBE.name}`);
    await screen.findByText(SIGN_UP_TEXTS.failure.fault);
    expect(wayOut()).toBeVisible();
    await press(user, `Seguir con ${NUBE.name}`);
    await see('¿Cómo te verán los demás?');
    await press(user, 'Cancelar');
    await see(`No te uniste a ${NUBE.name}`);
    expect(wayOut()).not.toBeInTheDocument();
    await press(user, 'Seguir con Red Alta');
    await screen.findByText(SIGN_UP_TEXTS.failure.fault);
    await press(user, 'Ir al inicio');

    expect(onDone).toHaveBeenCalledOnce();
  });

  const { nothingSaved, unconfirmed } = SIGN_UP_TEXTS.details;
  const already = (user: UserEvent): Promise<void> => press(user, SIGN_UP_TEXTS.details.already);
  const silent = { outcome: 'core-unavailable' };

  it.each([
    ['sign_up', silent, fillAndEnter, unconfirmed],
    ['sign_up', refused(500), fillAndEnter, unconfirmed],
    ['sign_up', refused(404, 'UnknownIdentifier'), fillAndEnter, unconfirmed],
    ['sign_up', refused(503, 'CloudStoreUnavailable'), fillAndEnter, nothingSaved],
    ['register_computer_key', silent, already, unconfirmed],
  ])(
    'says on «Cancelar» what it knows after %s answers %o',
    async (operation, answer, walk, text) => {
      const api = invitedApi();
      api.answer(`${P}${operation}` as `${typeof P}sign_up`, answer as never);
      const { user } = draw(api);

      await toDetails(user);
      await walk(user);
      await screen.findByRole('alert');
      await press(user, 'Cancelar');

      await see(SIGN_UP_TEXTS.join.title);
      expect(screen.getAllByText(text)[0]).toBeInTheDocument();
      const other = text === unconfirmed ? nothingSaved : unconfirmed;
      expect(screen.queryByText(other)).not.toBeInTheDocument();
    },
  );

  it('claims nothing of a second organisation after an unconfirmed act there (V5)', async () => {
    const api = invitedApi().answer(`${P}list_organisations_found`, done([PARAMO, NUBE]));
    const { user } = draw(api);
    const { notJoined } = SIGN_UP_TEXTS;

    await signIn(user);
    await see('Confirma tus organizaciones');
    await press(user, 'Unirme a las dos');
    await see('¿Cómo te verán los demás?');
    await fillAndEnter(user);
    await see('Tu registro está listo');
    await press(user, `Seguir con ${NUBE.name}`);
    await see('¿Cómo te verán los demás?');
    api.answer(`${P}sign_up`, { outcome: 'core-unavailable' });
    await fillAndEnter(user);
    await screen.findByText(SIGN_UP_TEXTS.failure.fault);
    await press(user, 'Cancelar');

    await see(notJoined.unconfirmedTitle(NUBE.name));
    expect(screen.getByText(notJoined.unconfirmedMessage(NUBE.name, PARAMO.name))).toBeVisible();
    expect(screen.queryByText(notJoined.message(NUBE.name, PARAMO.name))).not.toBeInTheDocument();
  });

  it('says that nothing was saved of the second organisation when only the first was unconfirmed (V5)', async () => {
    const api = invitedApi().answer(`${P}list_organisations_found`, done([PARAMO, NUBE]));
    const { user } = draw(api);

    await signIn(user);
    await see('Confirma tus organizaciones');
    await press(user, 'Unirme a las dos');
    await see('¿Cómo te verán los demás?');
    api.answer(`${P}sign_up`, { outcome: 'core-unavailable' });
    await fillAndEnter(user);
    await screen.findByText(SIGN_UP_TEXTS.failure.fault);
    api.answer(`${P}sign_up`, done(undefined));
    await press(user, 'Entrar a PACHA');
    await see('Tu registro está listo');
    await press(user, `Seguir con ${NUBE.name}`);
    await see('¿Cómo te verán los demás?');
    await press(user, 'Cancelar');

    await see(`No te uniste a ${NUBE.name}`);
    expect(screen.getByText(SIGN_UP_TEXTS.notJoined.message(NUBE.name, PARAMO.name))).toBeVisible();
  });

  it('remembers for each organisation whether it could not confirm an act (V2)', async () => {
    const third = {
      ...NUBE,
      organisation: '00000000-0000-4000-8000-000000000003',
      name: 'Red Alta',
    };
    const api = invitedApi().answer(`${P}sign_up`, { outcome: 'core-unavailable' });
    const { user } = draw(api);
    // Each visit signs in again, finds one organisation and leaves its form.
    const visit = async (
      organisation: typeof PARAMO,
      before?: (user: UserEvent) => Promise<void>,
    ): Promise<void> => {
      api.answer(`${P}list_organisations_found`, done([organisation]));
      await press(user, /^Entrar con/u);
      await see('Confirma tu organización');
      await press(user, 'Unirme');
      await see('¿Cómo te verán los demás?');
      await before?.(user);
      await press(user, 'Cancelar');
      await see(SIGN_UP_TEXTS.join.title);
    };
    const lose = async (): Promise<void> => {
      await fillAndEnter(user);
      await screen.findByText(SIGN_UP_TEXTS.failure.fault);
    };
    await type(user, 'Código para unirse', joinCode());

    await visit(PARAMO, lose);
    await visit(NUBE, lose);
    await visit(PARAMO);
    // The first organisation is still unconfirmed after the second one failed too.
    expect(screen.queryByText(nothingSaved)).not.toBeInTheDocument();

    await visit(third);
    // PACHA sent no act for the third one, whatever happened at the others.
    expect(screen.getAllByText(nothingSaved)[0]).toBeInTheDocument();
  });

  it('joins the organisations of two codes, one after the other (V5)', async () => {
    const api = invitedApi().answer(`${P}list_organisations_found`, done([PARAMO, NUBE]));
    const { user, onDone } = draw(api);
    const second = joinCode(AZURE_CLIENT, 'cd'.repeat(32));

    await press(user, SIGN_UP_TEXTS.join.addCode);
    await type(user, 'Código para unirse 2', second);
    await signIn(user);
    await see('Confirma tus organizaciones');
    await press(user, 'Unirme a las dos');
    await see('¿Cómo te verán los demás?');
    await press(user, 'Entrar a PACHA');
    await fillAndEnter(user);
    await see('Tu registro está listo');
    await press(user, `Seguir con ${NUBE.name}`);
    await see('¿Cómo te verán los demás?');
    expect(screen.getByLabelText('Nombre visible')).toHaveValue('');
    expect(screen.queryByText(SIGN_UP_TEXTS.details.displayNameMissing)).not.toBeInTheDocument();
    await fillAndEnter(user);
    await see('Tu registro está listo');
    await press(user, 'Ir al inicio');

    expect(inputsOf(api, 'get_storage_account')).toMatchObject([
      { storage: 'GoogleDrive', client: { client_id: GOOGLE_CLIENT } },
      { storage: 'OneDrive', client: { client_id: AZURE_CLIENT } },
    ]);
    expect(inputsOf(api, 'get_sign_up_result')).toMatchObject([
      { organisation: PARAMO.organisation },
      { organisation: NUBE.organisation },
    ]);
    expect(inputOf(api, 'list_organisations_found')).toEqual({
      join_codes: [joinCode(), second],
      storage_account: ACCOUNT,
    });
    expect(
      api.calls
        .filter((call) => call.path === `${P}sign_up`)
        .map((call) => (call.input as { request: { organisation: string } }).request.organisation),
    ).toEqual([PARAMO.organisation, NUBE.organisation]);
    expect(onDone).toHaveBeenCalledOnce();
  });

  it('joins only the organisation she keeps chosen, and asks for at least one (V5)', async () => {
    const api = invitedApi().answer(`${P}list_organisations_found`, done([PARAMO, NUBE]));
    const { user } = draw(api);

    await signIn(user);
    await see('Confirma tus organizaciones');
    for (const box of screen.getAllByRole('checkbox')) {
      await user.click(box);
    }
    await press(user, 'Unirme');
    const asked = screen.getByText(SIGN_UP_TEXTS.confirm.none);
    await user.click(screen.getByRole('checkbox', { name: /Grupo Nube/u }));
    expect(asked).not.toBeInTheDocument();
    await press(user, 'Unirme');
    await see('¿Cómo te verán los demás?');

    expect(inputOf(api, 'get_sign_up_prefill')).toEqual({
      organisation: NUBE.organisation,
      storage_account: ACCOUNT,
    });
  });

  it('names the organisation she leaves after joining another, and goes on (V5, V2)', async () => {
    const third = {
      ...NUBE,
      organisation: '00000000-0000-4000-8000-000000000003',
      name: 'Red Alta',
    };
    const api = invitedApi().answer(`${P}list_organisations_found`, done([PARAMO, NUBE, third]));
    const { user, onDone } = draw(api);

    await signIn(user);
    await see('Confirma tus organizaciones');
    await press(user, 'Unirme a las 3');
    await see('¿Cómo te verán los demás?');
    await fillAndEnter(user);
    await see('Tu registro está listo');
    await press(user, `Seguir con ${NUBE.name}`);
    await see('¿Cómo te verán los demás?');
    api.answer(`${P}sign_up`, refused(409, 'DisplayNameInUse'));
    await fillAndEnter(user);
    await screen.findByText(SIGN_UP_TEXTS.details.displayNameInUse);
    await press(user, 'Cancelar');
    await see(`No te uniste a ${NUBE.name}`);
    expect(currentStage()).toContain('Listo');
    expect(screen.getByText(SIGN_UP_TEXTS.notJoined.message(NUBE.name, PARAMO.name))).toBeVisible();
    expect(screen.queryByText(SIGN_UP_TEXTS.details.nothingSaved)).not.toBeInTheDocument();
    await press(user, 'Seguir con Red Alta');
    await see('¿Cómo te verán los demás?');
    expect(screen.queryByText(SIGN_UP_TEXTS.details.displayNameInUse)).not.toBeInTheDocument();
    await press(user, 'Cancelar');
    await see('No te uniste a Red Alta');
    expect(
      screen.getByText(SIGN_UP_TEXTS.notJoined.message('Red Alta', PARAMO.name)),
    ).toBeVisible();
    await press(user, 'Ir al inicio');

    expect(onDone).toHaveBeenCalledOnce();
    expect(inputsOf(api, 'sign_up')).toHaveLength(2);
    expect(inputsOf(api, 'get_sign_up_prefill')).toMatchObject([
      { organisation: PARAMO.organisation },
      { organisation: NUBE.organisation },
      { organisation: third.organisation },
    ]);
  });

  it('marks the second code when the second is the broken one (E11)', async () => {
    const api = invitedApi();
    const { user } = draw(api);

    await press(user, SIGN_UP_TEXTS.join.addCode);
    await type(user, 'Código para unirse 2', 'cortado');
    await signIn(user);

    expect(screen.getByLabelText('Código para unirse 2')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Código para unirse')).not.toHaveAttribute('aria-invalid');
  });

  it('asks a member of a network drive for her own login and no code (E3)', async () => {
    const api = invitedApi()
      .answer(`${P}get_organisation_in_folder`, done(PARAMO))
      .answer(
        `${P}get_sign_up_result`,
        done({ organisation: PARAMO.name, roles: [], account: null, computer_key: 'k' }),
      );
    const { user } = draw(api);

    // An account of an earlier sign-in must not go with the drive's sign-up.
    await signIn(user);
    await see('Confirma tu organización');
    await press(user, 'Volver');
    await fillDrive(user, ' /unidad/PACHA ');
    await screen.findByText(SIGN_UP_TEXTS.network.signed);
    // The drive's organisation shows its own initials.
    expect(screen.getByText('FP')).toBeInTheDocument();
    expect(screen.getByLabelText('Carpeta')).toHaveAccessibleDescription(
      SIGN_UP_TEXTS.network.folderRead,
    );
    await press(user, 'Seguir');
    await see('¿Cómo te verán los demás?');
    await fillAndEnter(user);
    await see('Tu registro está listo');

    expect(inputOf(api, 'get_organisation_in_folder')).toEqual({ drive_folder: '/unidad/PACHA' });
    expect(inputsOf(api, 'get_sign_up_prefill').at(-1)).toMatchObject({ storage_account: null });
    expect(inputOf(api, 'sign_up')).toMatchObject({
      storage_account: null,
      request: { credentials: LOGIN },
    });
    expect(screen.getByText(new RegExp(SIGN_UP_TEXTS.ready.awaitingDrive, 'u'))).toBeVisible();
  });

  it.each(['Carpeta', 'Usuario', 'Contraseña'])(
    'sends no call from a network drive while «%s» is missing (E3)',
    async (label) => {
      const api = invitedApi();
      const { user } = draw(api);

      await press(user, SIGN_UP_TEXTS.join.networkDrive);
      for (const [field, text] of [
        ['Carpeta', '/unidad/PACHA'],
        ['Usuario', 'jparedes'],
        ['Contraseña', 'clave-inventada'],
      ] as const) {
        if (field !== label) {
          await type(user, field, text);
        } else if (field !== 'Contraseña') {
          // White space is no folder and no user name.
          await type(user, field, '  ');
        }
      }
      await press(user, 'Abrir la carpeta');
      expect(screen.getByLabelText(label)).toHaveFocus();
      // A second press moves the focus back to the field.
      await press(user, 'Abrir la carpeta');

      expect(screen.getByLabelText(label)).toHaveAttribute('aria-invalid', 'true');
      expect(screen.getByLabelText(label)).toHaveFocus();
      expect(api.calls).toEqual([]);
    },
  );

  it('offers a member of a network drive her added computer, without the form (V4)', async () => {
    const api = invitedApi()
      .answer(`${P}get_organisation_in_folder`, done(PARAMO))
      .answer(
        `${P}get_sign_up_prefill`,
        done({ suggested_full_name: null, recorded_by_coordinator: false, commitment_text: 'c.' }),
      )
      .answer(`${P}register_computer_key`, refused(404, 'UnknownIdentifier'));
    const { user } = draw(api);

    await driveDetails(user);
    await press(user, SIGN_UP_TEXTS.details.already);

    expect(await screen.findByText(SIGN_UP_TEXTS.network.cannotAdd)).toBeVisible();
    expect(screen.queryByText(SIGN_UP_TEXTS.details.notRegistered)).not.toBeInTheDocument();
    expect(inputOf(api, 'register_computer_key')).toEqual({
      organisation: PARAMO.organisation,
      storage_account: null,
      credentials: LOGIN,
    });
  });

  it('opens no folder without a signed founding record and offers the founding', async () => {
    const api = invitedApi().answer(`${P}get_organisation_in_folder`, done(null));
    const { user, onFound } = draw(api);

    await press(user, SIGN_UP_TEXTS.join.networkDrive);
    // The card offers the founding only once the folder proved to hold no organisation.
    expect(screen.queryByRole('button', { name: 'Fundar una organización' })).toBeNull();
    await press(user, 'Volver');
    await fillDrive(user, '/unidad/otra');

    expect(await screen.findByText(SIGN_UP_TEXTS.network.noOrganisation)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Seguir' })).not.toBeInTheDocument();
    await press(user, 'Fundar una organización');
    expect(onFound).toHaveBeenCalledOnce();
  });

  it('offers no founding after a fault, since the folder may hold her organisation (V3)', async () => {
    const api = invitedApi().answer(`${P}get_organisation_in_folder`, refused(500));
    const { user } = draw(api);

    await fillDrive(user);

    expect(await screen.findByText(SIGN_UP_TEXTS.failure.fault)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Fundar una organización' })).toBeNull();
  });
});

describe('what the flow keeps, forgets and sends once', WALK, () => {
  it('moves the focus to each new card and sends her names without spaces around them', async () => {
    const api = invitedApi();
    const { user, onRegistered } = draw(api);

    await signIn(user);
    await see('Confirma tu organización');
    const focused = screen.getByRole('heading', { level: 1 }) === document.activeElement;
    await press(user, 'Unirme');
    await see('¿Cómo te verán los demás?');
    await type(user, 'Tu nombre completo', '  ');
    await fillAndEnter(user, ' Sara O. ');
    await see('Tu registro está listo');

    expect(focused).toBe(true);
    expect(onRegistered).toHaveBeenCalledOnce();
    expect(inputOf(api, 'sign_up')).toMatchObject({
      request: { full_name: 'Sara Ortiz', display_name: 'Sara O.' },
    });
  });

  it('sends one sign-in while the first one runs', async () => {
    const api = invitedApi();
    answering(api, 'get_storage_account', () => new Promise(() => undefined));
    const { user } = draw(api);

    await type(user, 'Código para unirse', joinCode());
    await user.keyboard('{Enter}{Enter}');

    expect(paths(api)).toEqual(['get_storage_account']);
  });

  it('registers this computer once for two presses', async () => {
    const api = invitedApi();
    answering(api, 'register_computer_key', () => new Promise(() => undefined));
    const { user } = draw(api);

    await toDetails(user);
    await user.dblClick(screen.getByRole('button', { name: SIGN_UP_TEXTS.details.already }));

    expect(paths(api).filter((path) => path === 'register_computer_key')).toHaveLength(1);
  });

  it('forgets what was wrong once she changes the field', async () => {
    const api = invitedApi()
      .answer(`${P}get_storage_account`, refused(500))
      .answer(`${P}sign_up`, refused(409, 'DisplayNameInUse'));
    const { user } = draw(api);

    await signIn(user);
    const declined = await screen.findByText(SIGN_UP_TEXTS.declined.message('Google Drive'));
    await type(user, 'Código para unirse', 'x');
    await press(user, /^Entrar con/u);
    const invalid = screen.getByText(SIGN_UP_TEXTS.join.invalidCode);
    expect(declined).not.toBeInTheDocument();
    await type(user, 'Código para unirse', '{Backspace}');

    expect(invalid).not.toBeInTheDocument();

    api.answer(`${P}get_storage_account`, done(ACCOUNT));
    await press(user, /^Entrar con/u);
    await see('Confirma tu organización');
    await press(user, 'Unirme');
    await see('¿Cómo te verán los demás?');
    await fillAndEnter(user, 'Noa');
    const taken = await screen.findByText(SIGN_UP_TEXTS.details.displayNameInUse);
    await type(user, 'Nombre visible', 'n');

    expect(taken).not.toBeInTheDocument();
  });

  it('keeps out an empty second code, and refuses codes that sign in to two accounts', async () => {
    const api = invitedApi();
    const { user } = draw(api);

    await press(user, SIGN_UP_TEXTS.join.addCode);
    await signIn(user);
    await see('Confirma tu organización');
    const sent = inputOf(api, 'list_organisations_found');
    await press(user, 'Volver');
    await type(user, 'Código para unirse 2', joinCode(AZURE_CLIENT));
    answering(api, 'get_storage_account', (count) =>
      Promise.resolve(done(`cuenta-${String(count)}@example.org`)),
    );
    await press(user, /^Entrar con/u);

    expect(sent).toEqual({ join_codes: [joinCode()], storage_account: ACCOUNT });
    expect(await screen.findByText(SIGN_UP_TEXTS.join.mixedAccounts)).toBeVisible();
    expect(paths(api).filter((path) => path === 'list_organisations_found')).toHaveLength(1);
  });

  it('empties the codes after a forged folder, for the code of her organisation (E5)', async () => {
    const api = invitedApi()
      .answer(`${P}list_organisations_found`, done([]))
      .answer(
        `${P}list_folders_failing_check`,
        done([{ folder: 'PACHA', shared_by: 'Mateo Lara' }]),
      );
    const { user } = draw(api);

    await signIn(user);
    await see(SIGN_UP_TEXTS.unsigned.title);
    await press(user, SIGN_UP_TEXTS.unsigned.otherCode);

    expect(screen.getByLabelText('Código para unirse')).toHaveValue('');
  });

  it('warns of Google’s notice only for a Google client', async () => {
    const api = invitedApi();
    const { user } = draw(api);

    expect(screen.getByText(SIGN_UP_TEXTS.join.googleWarning)).toBeVisible();
    await type(user, 'Código para unirse', joinCode(AZURE_CLIENT));

    expect(screen.queryByText(SIGN_UP_TEXTS.join.googleWarning)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Entrar con Microsoft' })).toBeVisible();
  });

  it('names no administrator and no full client without their marks, and no rule for one organisation', async () => {
    const api = invitedApi()
      .answer(`${P}get_storage_account`, refused(500))
      .answer(
        `${P}get_access_reach`,
        done({
          wording: 'Tu Drive',
          blocked_by_administrator: false,
          client_may_be_full: false,
        }),
      );
    const { user } = draw(api);

    await signIn(user);
    await screen.findByText('Tu Drive');
    expect(screen.queryByText(SIGN_UP_TEXTS.declined.blocked)).not.toBeInTheDocument();
    expect(screen.queryByText(SIGN_UP_TEXTS.mayBeFull.message)).not.toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Código para unirse' })).toHaveAttribute(
      'placeholder',
      SIGN_UP_TEXTS.join.codePlaceholder,
    );
    api.answer(`${P}get_storage_account`, done(ACCOUNT));
    await press(user, /^Entrar con/u);
    await see('Confirma tu organización');

    expect(screen.queryByText(SIGN_UP_TEXTS.confirm.apart)).not.toBeInTheDocument();
  });

  it('forgets the folder’s organisation when the folder or the card changes (E3)', async () => {
    const api = invitedApi().answer(`${P}get_organisation_in_folder`, done(PARAMO));
    const { user } = draw(api);
    const found = (): unknown => screen.queryByText(SIGN_UP_TEXTS.network.signed);

    await fillDrive(user);
    await screen.findByText(SIGN_UP_TEXTS.network.signed);
    // A password that she empties after the reading keeps her on the card.
    await user.clear(screen.getByLabelText('Contraseña'));
    await press(user, 'Seguir');
    expect(screen.getByLabelText('Contraseña')).toHaveAttribute('aria-invalid', 'true');
    await type(user, 'Carpeta', '2');
    expect(found()).toBeNull();

    await type(user, 'Contraseña', 'clave-inventada');
    await press(user, 'Abrir la carpeta');
    await screen.findByText(SIGN_UP_TEXTS.network.signed);
    await press(user, 'Volver');
    await press(user, SIGN_UP_TEXTS.join.networkDrive);

    expect(found()).toBeNull();
    await user.clear(screen.getByLabelText('Carpeta'));
    await press(user, 'Abrir la carpeta');
    await press(user, 'Volver');
    await press(user, SIGN_UP_TEXTS.join.networkDrive);
    expect(screen.getByLabelText('Carpeta')).not.toHaveAttribute('aria-invalid');
    expect(paths(api)).not.toContain('get_sign_up_prefill');
  });
});

// Each row walks to the card that makes the call, refuses it and reads what the card says.
describe('a refused call says why on the card that made it', WALK, () => {
  const nothingOpens = (api: FakeLocalApi): FakeLocalApi =>
    api
      .answer(`${P}list_organisations_found`, done([]))
      .answer(`${P}list_folders_failing_check`, done([]));
  const onDrive = async (user: UserEvent): Promise<void> => {
    await fillDrive(user);
  };
  const enter = async (user: UserEvent): Promise<void> => {
    await toDetails(user);
    await fillAndEnter(user);
  };
  const join = async (user: UserEvent): Promise<void> => {
    await signIn(user);
    await see('Confirma tu organización');
    await press(user, 'Unirme');
  };
  const { fault, noStore, noCore } = SIGN_UP_TEXTS.failure;
  const store = refused(503, 'CloudStoreUnavailable');

  it.each([
    ['list_organisations_found', store, signIn, noStore, SIGN_UP_TEXTS.join.title],
    ['list_folders_failing_check', store, signIn, noStore, SIGN_UP_TEXTS.join.title],
    ['list_folders_with_founding_record', store, signIn, noStore, SIGN_UP_TEXTS.join.title],
    ['get_sign_up_prefill', store, join, noStore, 'Confirma tu organización'],
    ['get_organisation_in_folder', refused(500), onDrive, fault, SIGN_UP_TEXTS.network.title],
    ['sign_up', store, enter, noStore, SIGN_UP_TEXTS.details.title],
    ['sign_up', refused(404, 'UnknownIdentifier'), enter, fault, SIGN_UP_TEXTS.details.title],
    ['sign_up', refused(500), enter, fault, SIGN_UP_TEXTS.details.title],
    ['sign_up', { outcome: 'core-unavailable' }, enter, fault, SIGN_UP_TEXTS.details.title],
    ['sign_up', { outcome: 'not-sent' }, enter, noCore, SIGN_UP_TEXTS.details.title],
  ])('%s answering %o', async (operation, answer, walk, text, title) => {
    const api = invitedApi();
    if (operation.startsWith('list_folders')) {
      nothingOpens(api);
    }
    api.answer(`${P}${operation}` as `${typeof P}sign_up`, answer as never);
    const { user } = draw(api);

    await walk(user);

    expect(await screen.findByText(text)).toBeVisible();
    expect(screen.getByRole('heading', { level: 1, name: title })).toBeVisible();
    expect(paths(api)).not.toContain('get_access_reach');
  });

  it.each([
    [refused(409, 'ComputerLoginInUse'), SIGN_UP_TEXTS.loginInUse.message],
    [{ outcome: 'core-unavailable' }, fault],
  ])('register_computer_key answering %o', async (answer, text) => {
    const api = invitedApi().answer(`${P}register_computer_key`, answer as never);
    const { user } = draw(api);

    await toDetails(user);
    await press(user, SIGN_UP_TEXTS.details.already);

    expect(await screen.findByText(text)).toBeVisible();
  });

  it('keeps a message only until the next act and the next card', async () => {
    const api = invitedApi().answer(`${P}get_sign_up_prefill`, store);
    const { user } = draw(api);

    await join(user);
    await screen.findByText(noStore);
    await press(user, 'Volver');
    expect(screen.queryByText(noStore)).not.toBeInTheDocument();
    await press(user, /^Entrar con/u);
    await see('Confirma tu organización');
    await press(user, 'Unirme');
    const again = await screen.findByText(noStore);
    answering(api, 'get_sign_up_prefill', () => new Promise(() => undefined));
    await press(user, 'Unirme');

    expect(again).not.toBeInTheDocument();
  });

  it('reads a refused access at the reading of the organisations too (E10)', async () => {
    const api = invitedApi().answer(`${P}list_organisations_found`, refused(500));
    const { user } = draw(api);

    await signIn(user);

    expect(await screen.findByText(SIGN_UP_TEXTS.declined.message('Google Drive'))).toBeVisible();
  });

  it('names Microsoft and OneDrive for an Azure client that is refused (E10, E5)', async () => {
    const api = invitedApi()
      .answer(`${P}get_storage_account`, refused(500))
      .answer(
        `${P}get_access_reach`,
        done({
          wording: 'Tus archivos',
          blocked_by_administrator: false,
          client_may_be_full: false,
        }),
      );
    const { user } = draw(api);

    await signIn(user, joinCode(AZURE_CLIENT));
    await screen.findByText('Tus archivos');
    expect(screen.getByText(SIGN_UP_TEXTS.declined.message('OneDrive'))).toBeVisible();
    expect(screen.getByText(SIGN_UP_TEXTS.declined.reachLabel('Microsoft'))).toBeVisible();
    expect(inputOf(api, 'get_access_reach')).toEqual({ storage: 'OneDrive' });

    api
      .answer(`${P}get_storage_account`, done(ACCOUNT))
      .answer(`${P}list_organisations_found`, done([]))
      .answer(`${P}list_folders_failing_check`, done([folder]));
    await press(user, /^Entrar con/u);
    await see(SIGN_UP_TEXTS.unsigned.title);

    expect(screen.getByText(SIGN_UP_TEXTS.unsigned.place('OneDrive'))).toBeVisible();
  });
});

describe('what PACHA asks a member at its start', WALK, () => {
  const person = 'b7d2b1c4-0000-4000-8000-000000000009' as PersonId;
  const member = {
    person,
    organisation: PARAMO.organisation,
    organisationName: PARAMO.name,
    displayName: 'Pilar',
    roles: ['annotator' as const],
    thisComputer: 'llave-inventada',
  };

  const note = (
    <>
      <label>
        Nota
        <input />
      </label>
      <p>La ventana</p>
    </>
  );

  // Keeps the answer to the offer above the questions, as the window does.
  function Questions(props: {
    readonly who: typeof member | undefined;
    readonly onChanged: () => void;
    readonly children: ReactNode;
  }): ReactNode {
    const [offerAnswered, setOfferAnswered] = useState(false);
    return (
      <FollowUps
        member={props.who}
        onChanged={props.onChanged}
        onFoundInstead={vi.fn()}
        offerAnswered={offerAnswered}
        onOfferAnswered={() => {
          setOfferAnswered(true);
        }}
      >
        {props.children}
      </FollowUps>
    );
  }

  function start(
    api: FakeLocalApi,
    behind: ReactNode = note,
    { everyPart = true } = {},
  ): {
    user: UserEvent;
    onChanged: () => void;
    read: (now: typeof member | undefined) => void;
  } {
    const onChanged = vi.fn<() => void>();
    const drawn = (who: typeof member | undefined): ReactNode => (
      <LocalApiProvider api={api}>
        <Questions who={who} onChanged={onChanged}>
          {behind}
        </Questions>
      </LocalApiProvider>
    );
    const { rerender } = render(drawn(member), everyPart ? { wrapper: EveryPart } : undefined);
    const read = (now: typeof member | undefined): void => {
      rerender(drawn(now));
    };
    return { user: userEvent.setup(), onChanged, read };
  }

  // Answers one operation only once the test lets it, as a slow storage does.
  function held(api: FakeLocalApi, operation: string, answer: unknown): () => void {
    let release = (): void => undefined;
    const waiting = new Promise((resolve) => {
      release = () => {
        resolve(answer);
      };
    });
    // The fake hands every call the set result, so a promise set there holds each of them.
    api.answer(`${P}${operation}` as `${typeof P}sign_up`, waiting as never);
    return () => {
      release();
    };
  }

  it('keeps what she typed behind a question that arrives late, and gives it the focus', async () => {
    const api = invitedApi();
    const arrive = held(api, 'list_organisations_offered', done([NUBE]));
    const { user } = start(api);

    await type(user, 'Nota', 'dos osos');
    arrive();
    await see(SIGN_UP_TEXTS.offered.title);
    const hidden = screen.getByText('La ventana');
    expect(hidden).not.toBeVisible();
    expect(screen.getByRole('heading', { name: SIGN_UP_TEXTS.offered.title })).toHaveFocus();
    await press(user, 'No unirme');

    expect(screen.getByLabelText('Nota')).toHaveValue('dos osos');
    expect(screen.getByLabelText('Nota')).toHaveFocus();
    expect(hidden).toBeVisible();
  });

  it('counts no time of an open answer while a card covers the window (D-455)', async () => {
    let now = 0;
    vi.spyOn(performance, 'now').mockImplementation(() => now);
    const readings: number[] = [];
    function OpenAnswer(): ReactNode {
      const timeOnScreen = useTimeOnScreen();
      return (
        <button
          type="button"
          onClick={() => {
            readings.push(timeOnScreen());
          }}
        >
          Leer el tiempo
        </button>
      );
    }
    const api = invitedApi();
    const arrive = held(api, 'list_organisations_offered', done([NUBE]));
    const { user } = start(api, <OpenAnswer />);

    now = 4000;
    arrive();
    await see(SIGN_UP_TEXTS.offered.title);
    // Another window in front and back again starts no count while the card is up.
    document.dispatchEvent(new Event('visibilitychange'));
    now = 304000;
    await press(user, 'No unirme');
    now = 306000;
    await press(user, 'Leer el tiempo');

    expect(readings).toEqual([6000]);
  });

  it('drops the answers that were asked for an earlier person', async () => {
    const api = invitedApi();
    const arriveName = held(api, 'get_display_name_conflict', done('Pilar'));
    const arriveOffer = held(api, 'list_organisations_offered', done([NUBE]));
    const { read } = start(api);

    read(undefined);
    arriveName();
    arriveOffer();
    await act(async () => {
      await Promise.resolve();
    });
    read(member);

    expect(screen.getByText('La ventana')).toBeVisible();
  });

  it('asks for the name before the offer, and then offers (E13, V6)', async () => {
    const api = invitedApi()
      .answer(`${P}get_display_name_conflict`, done('Pilar'))
      .answer(`${P}list_organisations_offered`, done([NUBE]))
      .answer(`${P}change_display_name`, done(undefined));
    const { user } = start(api);

    await see(SIGN_UP_TEXTS.clash.title);
    expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
    await type(user, 'Nombre visible', 'Pilar M.');
    await press(user, 'Guardar');

    await see(SIGN_UP_TEXTS.offered.title);
  });

  it('keeps the offer that she reads when a late name question arrives', async () => {
    const api = invitedApi().answer(`${P}list_organisations_offered`, done([NUBE]));
    const arrive = held(api, 'get_display_name_conflict', done('Pilar'));
    const { user } = start(api);

    await see(SIGN_UP_TEXTS.offered.title);
    arrive();
    // The held answer reaches the screen before the next line reads it.
    await act(async () => {
      await Promise.resolve();
    });
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      SIGN_UP_TEXTS.offered.title,
    );
    await press(user, 'No unirme');

    await see(SIGN_UP_TEXTS.clash.title);
  });

  it('keeps the joined organisation’s result while the window reads her anew (V6)', async () => {
    const api = invitedApi()
      .answer(`${P}list_organisations_offered`, done([NUBE]))
      .answer(`${P}list_organisations_found`, done([NUBE]));
    const { user, onChanged, read } = start(api);

    await see(SIGN_UP_TEXTS.offered.title);
    await type(user, 'Código para unirse', joinCode());
    await press(user, 'Unirme');
    await see('Confirma tu organización');
    await press(user, 'Unirme');
    await see('¿Cómo te verán los demás?');
    await fillAndEnter(user);
    await see('Tu registro está listo');
    expect(onChanged).toHaveBeenCalledOnce();
    api.answer(`${P}list_organisations_offered`, done([]));
    read({ ...member, person: 'b7d2b1c4-0000-4000-8000-000000000010' as PersonId });
    // The new reading answers that nothing waits, and the card stays.
    await act(async () => {
      await Promise.resolve();
    });
    read(undefined);
    await see('Tu registro está listo');
    read(member);
    await press(user, 'Ir al inicio');

    expect(screen.getByText('La ventana')).toBeVisible();
  });

  it('shows the window while nothing waits', async () => {
    const api = invitedApi()
      .answer(`${P}get_display_name_conflict`, done(null))
      .answer(`${P}list_organisations_offered`, done([]));

    start(api);
    await waitFor(() => {
      expect(api.calls).toHaveLength(2);
    });

    expect(screen.getByText('La ventana')).toBeVisible();
  });

  it('asks for another name when an earlier member took hers, until the core takes one (E13)', async () => {
    const api = invitedApi()
      .answer(`${P}get_display_name_conflict`, done('Pilar'))
      .answer(`${P}change_display_name`, refused(409, 'DisplayNameInUse'));
    const { user, onChanged } = start(api);

    await see(SIGN_UP_TEXTS.clash.title);
    expect(currentStage()).toContain('Tu nombre visible');
    expect(screen.getByText('Pilar · anotador')).toBeVisible();
    await press(user, 'Guardar');
    const empty = screen.getByText(SIGN_UP_TEXTS.details.displayNameMissing);
    await type(user, 'Nombre visible', ' Pilar M. ');
    await press(user, 'Guardar');
    const taken = await screen.findByText(SIGN_UP_TEXTS.details.displayNameInUse);
    api.answer(`${P}change_display_name`, { outcome: 'core-unavailable' });
    await press(user, 'Guardar');
    const silent = await screen.findByText(SIGN_UP_TEXTS.failure.fault);
    api.answer(`${P}change_display_name`, refused(409, 'DisplayNameInUse'));
    await press(user, 'Guardar');
    expect(silent).not.toBeInTheDocument();
    api.answer(`${P}change_display_name`, refused(404, 'UnknownIdentifier'));
    await press(user, 'Guardar');
    expect(await screen.findByText(SIGN_UP_TEXTS.failure.fault)).toBeVisible();
    api.answer(`${P}change_display_name`, refused(503, 'CloudStoreUnavailable'));
    await press(user, 'Guardar');
    expect(await screen.findByText(SIGN_UP_TEXTS.failure.noStore)).toBeVisible();
    api.answer(`${P}change_display_name`, done(undefined));
    await press(user, 'Guardar');

    expect(await screen.findByText('La ventana')).toBeVisible();
    expect(empty).not.toBeInTheDocument();
    expect(taken).not.toBeInTheDocument();
    expect(inputOf(api, 'change_display_name')).toEqual({ person, display_name: 'Pilar M.' });
    expect(onChanged).toHaveBeenCalledOnce();
  });

  it('offers no other organisation and asks the core for none until version 1.0.0', async () => {
    const api = invitedApi().answer(`${P}list_organisations_offered`, done([NUBE]));
    const { user } = start(api, note, { everyPart: false });

    await waitFor(() => {
      expect(api.calls.map(({ path }) => path)).toContain(`${P}get_display_name_conflict`);
    });
    await act(async () => {
      await Promise.resolve();
    });

    expect(api.calls.map(({ path }) => path)).not.toContain(`${P}list_organisations_offered`);
    expect(screen.queryByRole('heading', { name: SIGN_UP_TEXTS.offered.title })).toBeNull();
    const stops = await tabStops(user);
    expect(stops).not.toContain(SIGN_UP_TEXTS.offered.join);
  });

  it('offers another organisation, and leaves it when she does not join (V6)', async () => {
    const api = invitedApi().answer(`${P}list_organisations_offered`, done([NUBE]));
    const { user } = start(api);

    await see(SIGN_UP_TEXTS.offered.title);
    expect(
      screen.queryByRole('button', { name: SIGN_UP_TEXTS.join.addCode }),
    ).not.toBeInTheDocument();
    await press(user, 'Unirme');
    expect(screen.getByText(SIGN_UP_TEXTS.join.missingCode)).toBeVisible();
    expect(
      screen.queryByRole('button', { name: SIGN_UP_TEXTS.join.found }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: SIGN_UP_TEXTS.join.networkDrive }),
    ).not.toBeInTheDocument();
    await press(user, 'No unirme');

    expect(screen.getByText('La ventana')).toBeVisible();
    expect(paths(api)).not.toContain('get_storage_account');
  });
});

describe('a computer that holds one organisation until version 1.0.0', () => {
  it('draws no button that adds a second code, and no keyboard stop for one', async () => {
    const { user } = draw(invitedApi(), { everyPart: false });

    await screen.findByRole('heading', { name: SIGN_UP_TEXTS.join.title });

    expect(screen.queryByRole('button', { name: SIGN_UP_TEXTS.join.addCode })).toBeNull();
    const stops = await tabStops(user);
    expect(stops).toContain(SIGN_UP_TEXTS.join.signIn('Google'));
    expect(stops).not.toContain(SIGN_UP_TEXTS.join.addCode);
  });
});
