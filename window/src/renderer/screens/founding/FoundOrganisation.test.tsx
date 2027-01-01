import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider, type PersonId } from '../../api/current-person.tsx';
import type { RecordedCall } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { ShellList } from '../../../shared/api/shell-lists.ts';
import {
  ACCOUNT,
  AUDIENCES,
  COMMITMENT,
  DRIVE_REACH,
  foundingApi,
  FOUNDER,
  MICROSOFT_ACCOUNT,
  NETWORK_FOLDER,
  oneDriveApi,
  ORGANISATION,
  OWN_DRIVE_WARNINGS,
  SHARED_DRIVE_WARNINGS,
  SUMMARY,
} from './founding.fixtures.ts';
import { FoundOrganisation } from './FoundOrganisation.tsx';
import { CLIENT_PROBLEMS } from './texts.ts';

/** A fake core that the test can read: every call it received, oldest first. */
interface RecordingApi extends LocalApi {
  readonly calls: readonly RecordedCall[];
}

function arrange(
  api: RecordingApi = foundingApi(),
  person?: PersonId,
): {
  readonly api: RecordingApi;
  readonly user: UserEvent;
  readonly onDone: () => void;
  readonly onFounded: () => void;
} {
  const onDone = vi.fn<() => void>();
  const onFounded = vi.fn<() => void>();
  render(
    <LocalApiProvider api={api}>
      <CurrentPersonProvider person={person}>
        <FoundOrganisation onDone={onDone} onFounded={onFounded} />
      </CurrentPersonProvider>
    </LocalApiProvider>,
  );
  // No timer runs between two keys, which halves a walk, since the screen reads no typing speed.
  return { api, user: userEvent.setup({ delay: null }), onDone, onFounded };
}

function paths(api: RecordingApi): readonly string[] {
  return api.calls.map((call) => call.path);
}

function inputOf(api: RecordingApi, path: OperationPath): unknown {
  return api.calls.find((call) => call.path === path)?.input;
}

// The secret and its day in each call that carries the client, oldest first. A call takes the
// client itself, or an access or a founder that holds it.
function clientsSent(api: RecordingApi): readonly (readonly unknown[])[] {
  type Client = OperationInput<'/synchronisation/get_client_check'>['client'];
  interface Holder {
    readonly client?: Client | null;
  }
  return api.calls.flatMap((call) => {
    const input = call.input as Holder & { readonly access?: Holder; readonly founder?: Holder };
    const client = input.client ?? input.access?.client ?? input.founder?.client;
    return client === undefined || client === null
      ? []
      : [[call.path, client.secret, client.secret_expiry]];
  });
}

const heading = (name: string): HTMLElement => screen.getByRole('heading', { level: 1, name });

// A test that walks the founding types and clicks through up to seven cards, about 1.5 s alone
// with the first test's start. Under the parallel checks with coverage, that walk came near the
// default limit of 5 s, so these tests get 20 s; a walk that hangs still fails.
const WALK = { timeout: 20_000 };

const PUBLISHED = 'Confirmo que publiqué el cliente en la consola.';
const SECRET = 'secreto-de-google-inventado';

// Presses «Crear el cliente con la guía» and waits for the guide. The screen opens the guide only
// after the core answers list_client_guide_steps, which can take longer than the click, so the
// test waits for the guide's first field and never asks for the card at once (D-1119).
async function openTheGuide(user: UserEvent): Promise<void> {
  await user.click(screen.getByRole('button', { name: 'Crear el cliente con la guía' }));
  await screen.findByRole('textbox', { name: 'ID del cliente' });
}

// Fills the open Google guide as a founder who did every step: she ticks the publishing, pastes
// the client's identifier and its secret, and asks for the check.
async function fillTheGuide(user: UserEvent, clientId: string): Promise<void> {
  await user.click(await screen.findByRole('checkbox', { name: PUBLISHED }));
  await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), clientId);
  await user.type(screen.getByLabelText('Secreto del cliente'), SECRET);
  await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));
}

async function passTheGuide(user: UserEvent, clientId = 'id'): Promise<void> {
  await openTheGuide(user);
  await fillTheGuide(user, clientId);
}

// Walks the OneDrive guide as a founder who did every step; a Microsoft client needs no
// publishing, but it needs its secret and the secret's expiry (D-781).
async function passTheMicrosoftGuide(user: UserEvent): Promise<void> {
  await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
  await openTheGuide(user);
  await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'app-5e1d-azure');
  await user.type(screen.getByLabelText('Secreto del cliente'), 'secreto-inventado');
  await user.type(screen.getByLabelText('Vence el secreto'), '2027-05-31');
  await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));
}

async function reachThePlace(user: UserEvent): Promise<void> {
  await passTheGuide(user, '1234-abcd.apps.example');
  await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));
  await screen.findByRole('heading', { name: 'Elige dónde va la carpeta de la organización' });
}

async function foundOnTheSharedDrive(user: UserEvent): Promise<void> {
  await reachTheForm(user);
  await fillTheForm(user);
  await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));
  await screen.findByRole('heading', { name: 'Tu organización está lista' });
}

// A fake core that holds each answer of one operation until the test releases it, so the test
// decides when an answer reaches the screen and in which order the answers arrive. The optional
// prepare sets the fake's answer from the call's input, for an operation whose answer depends
// on it.
class HeldApi implements RecordingApi {
  readonly #fake = foundingApi();
  readonly #held: (() => void)[] = [];
  readonly #path: OperationPath;
  readonly #prepare: ((fake: ReturnType<typeof foundingApi>, input: unknown) => void) | undefined;

  constructor(
    path: OperationPath,
    prepare?: (fake: ReturnType<typeof foundingApi>, input: unknown) => void,
  ) {
    this.#path = path;
    this.#prepare = prepare;
  }

  get calls(): readonly RecordedCall[] {
    return this.#fake.calls;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    if (path !== this.#path) {
      return this.#fake.call(path, input);
    }
    this.#prepare?.(this.#fake, input);
    const answered = this.#fake.call(path, input);
    return new Promise((resolve) => {
      this.#held.push(() => {
        resolve(answered);
      });
    });
  }

  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.#fake.onListChanged(listener);
  }

  /** Lets the held answer of the given call, counted from 0, reach the screen. */
  release(index: number): void {
    this.#held[index]?.();
  }
}

// Releases a held answer and returns once the screen has handled it. A test that expects neither
// a card nor a failure sees nothing to wait for, and another call that answers meanwhile can end
// the button's busy state first. React's act returns after the promises that the answer wakes
// have run and the screen has drawn the result.
async function deliver(api: HeldApi, index: number): Promise<void> {
  await act(async () => {
    api.release(index);
    await Promise.resolve();
  });
}

// The core answers the place's advice by the kind of place, so the fake takes the warnings of
// the kind asked.
function heldAdvice(): HeldApi {
  return new HeldApi('/synchronisation/get_place_advice', (fake, input) => {
    const kind = (input as OperationInput<'/synchronisation/get_place_advice'>).place_kind;
    const warnings = kind === 'OwnDrive' ? OWN_DRIVE_WARNINGS : SHARED_DRIVE_WARNINGS;
    fake.answer('/synchronisation/get_place_advice', {
      outcome: CallOutcome.Done,
      answer: { kind, warnings: [...warnings] },
    });
  });
}

async function reachTheForm(user: UserEvent): Promise<void> {
  await reachThePlace(user);
  await user.click(screen.getByRole('radio', { name: /Fauna/u }));
  await user.click(screen.getByRole('button', { name: 'Usar este lugar' }));
  await screen.findByRole('heading', { name: 'Funda tu organización' });
}

async function fillTheForm(user: UserEvent): Promise<void> {
  await user.type(screen.getByRole('textbox', { name: 'Nombre de la organización' }), ORGANISATION);
  await user.type(screen.getByRole('textbox', { name: 'Nombre completo' }), 'Valeria Montes');
  await user.type(screen.getByRole('textbox', { name: 'Tu nombre visible' }), 'Valeria');
  await user.type(screen.getByRole('textbox', { name: 'Cómo contactarte' }), ACCOUNT);
}

describe('FoundOrganisation, main flow', WALK, () => {
  it('guides the founder from her storage to the ready organisation and records only at the end', async () => {
    const { api, user, onDone } = arrange();

    await reachTheForm(user);
    expect(paths(api)).not.toContain('/synchronisation/found_organisation');
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    expect(
      await screen.findByRole('heading', { name: 'Tu organización está lista' }),
    ).toHaveFocus();
    expect(paths(api)).toEqual([
      '/synchronisation/list_client_guide_steps',
      '/synchronisation/get_client_check',
      '/synchronisation/get_storage_facts',
      '/synchronisation/get_storage_account',
      '/synchronisation/list_storage_places',
      '/synchronisation/get_place_advice',
      '/synchronisation/get_folder_check',
      '/synchronisation/found_organisation',
      '/synchronisation/get_founding_summary',
    ]);
    // The signed-in account goes with every later call, as P1 of list_storage_places asks.
    const founder = {
      storage: 'GoogleDrive',
      client: {
        client_id: '1234-abcd.apps.example',
        secret: SECRET,
        secret_expiry: null,
        audience: null,
        published_confirmed: true,
      },
      account: ACCOUNT,
      login: null,
    };
    const folder = { founder, place: 'drive-fauna', organisation_name: ORGANISATION };
    expect(inputOf(api, '/synchronisation/list_storage_places')).toEqual({ access: founder });
    expect(inputOf(api, '/synchronisation/get_place_advice')).toEqual({
      place_kind: 'SharedDrive',
    });
    expect(inputOf(api, '/synchronisation/get_folder_check')).toEqual(folder);
    expect(inputOf(api, '/synchronisation/found_organisation')).toEqual({
      founder,
      place: 'drive-fauna',
      details: {
        organisation_name: ORGANISATION,
        full_name: 'Valeria Montes',
        display_name: 'Valeria',
        contact: ACCOUNT,
      },
    });
    expect(inputOf(api, '/synchronisation/get_founding_summary')).toEqual(folder);
    expect(screen.getByText(SUMMARY.join_code ?? '')).toBeVisible();
    expect(screen.getByText(SUMMARY.recovery_code)).toBeVisible();
    // The printed page names the founder as she typed her full name.
    expect(screen.getByText('Valeria Montes')).toBeInTheDocument();
    expect(screen.getByText(/se aplican los ajustes de «Fauna»/u)).toBeVisible();
    // A locked disk needs no warning (UC-46 main.4).
    expect(screen.queryByText(/no está cifrado/u)).toBeNull();
    expect(
      within(
        screen.getByRole('list', { name: 'Lo que falta para preparar la organización' }),
      ).getAllByRole('listitem'),
    ).toHaveLength(7);

    await user.click(screen.getByRole('button', { name: 'Ir al inicio' }));
    expect(onDone).toHaveBeenCalledOnce();
  });

  it('sends the pasted secret without its spaces, and no day of expiry, in each call that carries the client (UC-46 main.1)', async () => {
    const { api, user } = arrange();

    await openTheGuide(user);
    await user.click(screen.getByRole('checkbox', { name: PUBLISHED }));
    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), '1234-abcd');
    await user.type(screen.getByLabelText('Secreto del cliente'), `  ${SECRET}  `);
    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));
    await user.click(await screen.findByRole('radio', { name: /Fauna/u }));
    await user.click(screen.getByRole('button', { name: 'Usar este lugar' }));
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));
    await screen.findByRole('heading', { name: 'Tu organización está lista' });

    const sent = [SECRET, null];
    expect(clientsSent(api)).toEqual([
      ['/synchronisation/get_client_check', ...sent],
      ['/synchronisation/get_storage_account', ...sent],
      ['/synchronisation/list_storage_places', ...sent],
      ['/synchronisation/get_folder_check', ...sent],
      ['/synchronisation/found_organisation', ...sent],
      ['/synchronisation/get_founding_summary', ...sent],
    ]);
  });

  it('tells the window that the organisation exists only once the core wrote it', async () => {
    const { user, onFounded } = arrange();

    await reachTheForm(user);
    await fillTheForm(user);
    expect(onFounded).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    await screen.findByRole('heading', { name: 'Tu organización está lista' });
    expect(onFounded).toHaveBeenCalledOnce();
  });

  it('tells the window that the organisation exists before the summary arrives, so that the founder is known when the card opens', async () => {
    const api = new HeldApi('/synchronisation/get_founding_summary');
    const { user, onFounded } = arrange(api);

    await reachTheForm(user);
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    await waitFor(() => {
      expect(count(api, '/synchronisation/get_founding_summary')).toBe(1);
    });
    expect(onFounded).toHaveBeenCalledOnce();
    expect(screen.queryByRole('heading', { name: 'Tu organización está lista' })).toBeNull();
    act(() => {
      api.release(0);
    });
    await screen.findByRole('heading', { name: 'Tu organización está lista' });
  });

  it('writes the commitment for the person that the window names, and marks the step without reading the summary again', async () => {
    const { api, user } = arrange(foundingApi(), FOUNDER);

    await foundOnTheSharedDrive(user);
    const first = 'Escribir el compromiso de confidencialidad';
    await user.click(screen.getByRole('button', { name: `${first}, pendiente` }));
    await user.type(screen.getByRole('textbox', { name: 'Texto del compromiso' }), COMMITMENT);
    await user.click(screen.getByRole('button', { name: 'Guardar el compromiso' }));

    expect(await screen.findByRole('button', { name: `${first}, hecho` })).toHaveFocus();
    expect(inputOf(api, '/synchronisation/write_confidentiality_commitment')).toEqual({
      coordinator: FOUNDER,
      text: COMMITMENT,
    });
    // The core shows the recovery code once, so a second read would hide it (D-1004).
    expect(count(api, '/synchronisation/get_founding_summary')).toBe(1);
    expect(screen.getByText(SUMMARY.recovery_code)).toBeVisible();
  });

  it('tells the founder what her personal Google account means before she signs in (D-781)', async () => {
    const { user } = arrange();

    await passTheGuide(user);

    expect(
      await screen.findByRole('heading', { name: 'Antes de fundar: tu cuenta personal de Google' }),
    ).toHaveFocus();
    expect(
      screen.getByText(
        'El cliente de la organización está listo. Esto es lo que significa fundar con una cuenta personal de Google:',
      ),
    ).toBeVisible();
    expect(screen.getByText('Tu cuenta tiene 15 GB, compartidos con Gmail y Fotos.')).toBeVisible();
    expect(screen.getByText(/al llegar al 80 %: 400 000 elementos/u)).toBeVisible();
  });

  it('checks no client whose publishing the founder did not confirm (P1 of get_client_check)', async () => {
    const { api, user } = arrange();

    await openTheGuide(user);
    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'id');
    await user.type(screen.getByLabelText('Secreto del cliente'), SECRET);
    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));

    const confirmation = screen.getByRole('checkbox', { name: PUBLISHED });
    expect(confirmation).toBeInvalid();
    expect(confirmation).toHaveAccessibleDescription(
      'Falta. Publica el cliente en la consola y confírmalo aquí. El archivo del cliente no dice si está publicado, así que lo confirmas tú.',
    );
    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).not.toHaveAttribute(
      'aria-invalid',
    );
    expect(paths(api)).not.toContain('/synchronisation/get_client_check');

    await user.click(confirmation);
    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));

    expect(inputOf(api, '/synchronisation/get_client_check')).toMatchObject({
      client: { published_confirmed: true },
    });
  });

  it('starts the guide again when the founder changes her storage after a passed check', async () => {
    const { user } = arrange();

    await passTheGuide(user);
    await screen.findByRole('heading', { name: 'Antes de fundar: tu cuenta personal de Google' });
    await user.click(screen.getByRole('button', { name: 'Volver' }));
    expect(screen.getByRole('button', { name: 'Entrar con Google' })).toBeEnabled();
    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));

    expect(screen.getByRole('button', { name: 'Entrar con Microsoft' })).toBeDisabled();
  });

  it('starts the guide again when the founder changes her kind of account after a passed check', async () => {
    const { user } = arrange();

    await passTheGuide(user);
    await screen.findByRole('heading', { name: 'Antes de fundar: tu cuenta personal de Google' });
    await user.click(screen.getByRole('button', { name: 'Volver' }));
    expect(screen.getByRole('button', { name: 'Entrar con Google' })).toBeEnabled();
    await user.click(
      screen.getByRole('radio', { name: 'De tu organización, como Google Workspace' }),
    );

    expect(screen.getByRole('button', { name: 'Entrar con Google' })).toBeDisabled();
  });

  // The founder passes the check, goes back to the guide, changes one part of the client and
  // returns to the first card. A check passed for one client must not open the sign-in for
  // another (UC-46 E11, P1 of get_storage_account).
  const id = (): HTMLElement => screen.getByRole('textbox', { name: 'ID del cliente' });
  it.each([
    {
      change: 'clears the identifier',
      onOneDrive: false,
      edit: (user: UserEvent) => user.clear(id()),
    },
    {
      change: 'pastes another identifier',
      onOneDrive: false,
      edit: (user: UserEvent) => user.type(id(), '-otro'),
    },
    {
      change: 'unticks the publishing',
      onOneDrive: false,
      edit: (user: UserEvent) => user.click(screen.getByRole('checkbox', { name: PUBLISHED })),
    },
    {
      change: 'changes the secret',
      onOneDrive: true,
      edit: (user: UserEvent) => user.type(screen.getByLabelText('Secreto del cliente'), '-2'),
    },
    {
      change: 'clears the secret’s expiry',
      onOneDrive: true,
      edit: (user: UserEvent) => user.clear(screen.getByLabelText('Vence el secreto')),
    },
  ])('asks for a new check when the founder $change after a passed check', async (row) => {
    const { api, user } = arrange(row.onOneDrive ? oneDriveApi() : foundingApi());
    const signIn = row.onOneDrive ? 'Entrar con Microsoft' : 'Entrar con Google';

    await (row.onOneDrive ? passTheMicrosoftGuide(user) : passTheGuide(user, 'checked-id'));
    await screen.findByRole('heading', { name: /^Antes de fundar/u });
    await user.click(screen.getByRole('button', { name: 'Volver' }));
    expect(screen.getByRole('button', { name: signIn })).toBeEnabled();
    await openTheGuide(user);
    await row.edit(user);
    await user.click(screen.getByRole('button', { name: 'Volver' }));

    expect(screen.getByRole('button', { name: signIn })).toBeDisabled();
    expect(paths(api)).not.toContain('/synchronisation/get_storage_account');
  });

  it('asks for the client identifier before it checks the client', async () => {
    const { api, user } = arrange();

    await openTheGuide(user);
    await user.click(screen.getByRole('checkbox', { name: PUBLISHED }));
    await user.type(screen.getByLabelText('Secreto del cliente'), SECRET);
    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));

    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toHaveAttribute(
      'aria-invalid',
      'true',
    );
    expect(paths(api)).not.toContain('/synchronisation/get_client_check');
  });

  it.each([
    { pasted: 'nothing', secret: '' },
    { pasted: 'spaces only', secret: '   ' },
  ])(
    'marks the secret of a Google client and checks nothing when she pasted $pasted (UC-46 main.1)',
    async (row) => {
      const { api, user } = arrange();
      await openTheGuide(user);
      await user.click(screen.getByRole('checkbox', { name: PUBLISHED }));
      await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'id');
      const secret = screen.getByLabelText('Secreto del cliente');
      if (row.secret !== '') {
        await user.type(secret, row.secret);
      }

      await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));

      expect(secret).toHaveAttribute('aria-invalid', 'true');
      expect(secret).toHaveAccessibleDescription(
        'Si ya no tienes el secreto, abre el cliente en la consola y agrega uno nuevo. Falta. Pega el secreto que da la consola.',
      );
      expect(paths(api)).not.toContain('/synchronisation/get_client_check');
    },
  );

  it('checks a Microsoft client that has no secret, which nobody knows it needs (D-899)', async () => {
    const { api, user } = arrange(oneDriveApi());
    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await openTheGuide(user);
    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'app-5e1d-azure');
    expect(screen.queryByText(/abre el cliente en la consola/u)).toBeNull();

    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));

    expect(inputOf(api, '/synchronisation/get_client_check')).toMatchObject({
      client: { secret: null, secret_expiry: null },
    });
  });

  it('drops the mark of the secret when the founder picks another storage', async () => {
    const { user } = arrange();
    await openTheGuide(user);
    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));
    expect(screen.getByText('Falta. Pega el secreto que da la consola.')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Volver' }));

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await openTheGuide(user);

    expect(screen.queryByText('Falta. Pega el secreto que da la consola.')).toBeNull();
  });

  it('empties the secret and its day when the founder picks another storage', async () => {
    const { user } = arrange();
    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await openTheGuide(user);
    await user.type(screen.getByLabelText('Secreto del cliente'), 'secreto-de-azure');
    await user.type(screen.getByLabelText('Vence el secreto'), '2027-05-31');
    await user.click(screen.getByRole('button', { name: 'Volver' }));

    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await openTheGuide(user);
    expect(screen.getByLabelText('Secreto del cliente')).toHaveValue('');
    await user.click(screen.getByRole('button', { name: 'Volver' }));

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await openTheGuide(user);
    expect(screen.getByLabelText('Vence el secreto')).toHaveValue('');
  });

  it('opens each page of the guide in the browser, never inside the window', async () => {
    const { user } = arrange();

    await user.click(screen.getByRole('button', { name: 'Crear el cliente con la guía' }));

    const first = await screen.findByRole('link', { name: 'Abrir la página del paso 1' });
    expect(first).toHaveAttribute('href', 'https://console.cloud.google.com/projectcreate');
    expect(first).toHaveAttribute('target', '_blank');
  });

  it('asks for a place before it opens the form', async () => {
    const { user } = arrange();

    await reachThePlace(user);
    await user.click(screen.getByRole('button', { name: 'Usar este lugar' }));

    expect(screen.getByText('Elige un lugar para la carpeta.')).toBeVisible();
    expect(heading('Elige dónde va la carpeta de la organización')).toBeVisible();
  });

  it('words the advice of the shared drive with the drive’s name (D-955)', async () => {
    const { user } = arrange();

    await reachThePlace(user);
    await user.click(screen.getByRole('radio', { name: /Fauna/u }));

    expect(
      await screen.findByText(/Los miembros de «Fauna» deben ser solo coordinadoras\./u),
    ).toBeVisible();
  });

  it('shows the advice of the place still chosen when an earlier answer arrives last (D-779)', async () => {
    const api = heldAdvice();
    const { user } = arrange(api);

    await reachThePlace(user);
    await user.click(screen.getByRole('radio', { name: /Fauna/u }));
    await user.click(screen.getByRole('radio', { name: /Mi unidad/u }));
    await act(async () => {
      api.release(1);
      api.release(0);
      await Promise.resolve();
    });

    expect(await screen.findByText(/serás la dueña de las carpetas/u)).toBeVisible();
    expect(screen.queryByText(/Los miembros de una unidad/u)).toBeNull();
  });

  it('copies the join code and says so (UC-46 main.4)', async () => {
    const { user } = arrange();

    await foundOnTheSharedDrive(user);
    await user.click(screen.getByRole('button', { name: 'Copiar el código' }));

    await expect(navigator.clipboard.readText()).resolves.toBe(SUMMARY.join_code);
    expect(
      await within(screen.getByRole('region', { name: 'Avisos breves (F8)' })).findByText(
        'Código copiado.',
      ),
    ).toBeInTheDocument();
  });

  it('asks the founder to copy the join code by hand when the system refuses the copy', async () => {
    const { user } = arrange();

    await foundOnTheSharedDrive(user);
    const writeText = vi
      .spyOn(navigator.clipboard, 'writeText')
      .mockRejectedValueOnce(new Error('refused'));
    await user.click(screen.getByRole('button', { name: 'Copiar el código' }));

    expect(
      await within(screen.getByRole('region', { name: 'Avisos breves (F8)' })).findByText(
        'No se pudo copiar el código; selecciónalo y cópialo a mano.',
      ),
    ).toBeInTheDocument();
    writeText.mockRestore();
  });

  it('warns about a disk that is not locked, and founding still ends (D-959)', async () => {
    const api = foundingApi().answer('/synchronisation/get_founding_summary', {
      outcome: CallOutcome.Done,
      answer: { ...SUMMARY, disk_lock: 'NotLocked', sharing_lock: 'Off' },
    });
    const { user } = arrange(api);

    await reachTheForm(user);
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    expect(await screen.findByText(/no está cifrado/u)).toBeVisible();
    expect(screen.queryByText(/editores pueden compartir/u)).toBeNull();
  });
});

describe('FoundOrganisation, main flow on OneDrive', WALK, () => {
  it('sends the Microsoft client with its secret and its expiry, and asks for no publishing (D-781)', async () => {
    const { api, user } = arrange(oneDriveApi());

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await openTheGuide(user);
    expect(screen.queryByRole('checkbox', { name: PUBLISHED })).toBeNull();
    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'app-5e1d-azure');
    await user.type(screen.getByLabelText('Secreto del cliente'), 'secreto-inventado');
    await user.type(screen.getByLabelText('Vence el secreto'), '2027-05-31');
    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));
    expect(
      await screen.findByRole('heading', { name: 'Antes de fundar: tu cuenta de Microsoft' }),
    ).toBeVisible();
    expect(
      screen.getByText(
        'El cliente de la organización está listo. Esto es lo que significa fundar con una cuenta de Microsoft:',
      ),
    ).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Entrar con Microsoft' }));
    await user.click(await screen.findByRole('radio', { name: /Mi unidad/u }));
    expect(await screen.findByText(/serás la dueña de las carpetas/u)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Usar este lugar' }));
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));
    await screen.findByRole('heading', { name: 'Tu organización está lista' });
    expect(
      screen.getByText(
        /^PACHA no puede apagar «editores pueden compartir» en OneDrive: se aplican los ajustes de «Mi unidad»/u,
      ),
    ).toBeVisible();

    const client = {
      client_id: 'app-5e1d-azure',
      secret: 'secreto-inventado',
      secret_expiry: '2027-05-31',
      audience: null,
      published_confirmed: true,
    };
    expect(inputOf(api, '/synchronisation/list_client_guide_steps')).toEqual({
      storage: 'OneDrive',
      account_kind: 'Personal',
      audience: null,
    });
    expect(inputOf(api, '/synchronisation/get_client_check')).toEqual({
      storage: 'OneDrive',
      client,
    });
    expect(inputOf(api, '/synchronisation/get_storage_account')).toEqual({
      storage: 'OneDrive',
      client,
    });
    expect(inputOf(api, '/synchronisation/found_organisation')).toMatchObject({
      founder: { storage: 'OneDrive', client, account: MICROSOFT_ACCOUNT, login: null },
      place: 'onedrive-own',
    });
  });
});

describe('FoundOrganisation, V1: the folder already holds an organisation', WALK, () => {
  it('shows the organisation and its founder and records nothing', async () => {
    const api = foundingApi().answer('/synchronisation/get_folder_check', {
      outcome: CallOutcome.Done,
      answer: {
        state: 'OrganisationExists',
        existing: { organisation_name: ORGANISATION, founder: 'Elisa Paz' },
      },
    });
    const { user } = arrange(api);

    await reachTheForm(user);
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    expect(
      await screen.findByRole('heading', { name: 'La carpeta ya tiene organización' }),
    ).toHaveFocus();
    expect(screen.getByText(/fundada por Elisa Paz/u)).toBeVisible();
    expect(paths(api)).not.toContain('/synchronisation/found_organisation');

    await user.click(screen.getByRole('button', { name: 'Usar otro nombre' }));
    expect(screen.getByRole('textbox', { name: 'Nombre de la organización' })).toHaveValue(
      ORGANISATION,
    );
  });
});

describe('FoundOrganisation, V2: the founder withdraws', WALK, () => {
  it('goes back from the form, says that nothing was saved and records nothing', async () => {
    const { api, user } = arrange();

    await reachTheForm(user);
    await user.type(
      screen.getByRole('textbox', { name: 'Nombre de la organización' }),
      ORGANISATION,
    );
    await user.click(screen.getByRole('button', { name: 'Volver' }));

    expect(heading('Elige dónde va la carpeta de la organización')).toHaveFocus();
    expect(
      within(screen.getByRole('region', { name: 'Avisos breves (F8)' })).getByText(
        'No se fundó la organización: no se guardó nada.',
      ),
    ).toBeInTheDocument();
    expect(paths(api)).not.toContain('/synchronisation/get_folder_check');
    expect(paths(api)).not.toContain('/synchronisation/found_organisation');
  });
});

describe('FoundOrganisation, E2: a network drive without accounts', WALK, () => {
  it('skips the guide, takes a user name and a password, and shows no join code', async () => {
    const api = foundingApi()
      .answer('/synchronisation/list_storage_places', {
        outcome: CallOutcome.Done,
        answer: [NETWORK_FOLDER],
      })
      .answer('/synchronisation/get_place_advice', {
        outcome: CallOutcome.Done,
        answer: {
          kind: 'NetworkDriveFolder',
          warnings: [
            'NetworkDrivePermissionsKeepCoordinatorsClosed',
            'NetworkDriveAccessCheckReadsPermissions',
          ],
        },
      })
      .answer('/synchronisation/get_founding_summary', {
        outcome: CallOutcome.Done,
        answer: { ...SUMMARY, join_code: null, sharing_lock: 'Off' },
      });
    const { user } = arrange(api);

    await user.click(screen.getByRole('radio', { name: 'Una unidad de red' }));
    expect(screen.getByText(/no necesita cliente: PACHA se salta la guía/u)).toBeVisible();
    expect(
      screen.getByText(
        'PACHA guarda todo en la carpeta de tu organización. Una unidad de red no necesita cliente.',
      ),
    ).toBeVisible();
    expect(screen.queryByText(/creas el cliente/u)).toBeNull();
    expect(screen.queryByRole('radiogroup', { name: 'Tu cuenta' })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Seguir' }));
    await user.click(screen.getByRole('button', { name: 'Seguir' }));
    expect(screen.getByRole('textbox', { name: 'Usuario' })).toBeInvalid();
    await user.type(screen.getByRole('textbox', { name: 'Usuario' }), 'epaz');
    await user.type(screen.getByLabelText('Contraseña'), 'clave-inventada');
    await user.click(screen.getByRole('button', { name: 'Seguir' }));
    await user.click(await screen.findByRole('radio', { name: /Proyectos/u }));
    expect(await screen.findByText(/la comprobación de acceso lee esos permisos/iu)).toBeVisible();
    // A network drive has no facts card, so «Volver» returns to the login, which keeps her
    // user name.
    await user.click(screen.getByRole('button', { name: 'Volver' }));
    expect(heading('Tu unidad de red')).toHaveFocus();
    expect(screen.getByRole('textbox', { name: 'Usuario' })).toHaveValue('epaz');
    await user.click(screen.getByRole('button', { name: 'Seguir' }));
    await user.click(await screen.findByRole('radio', { name: /Proyectos/u }));
    await user.click(screen.getByRole('button', { name: 'Usar este lugar' }));
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    await screen.findByRole('heading', { name: 'Tu organización está lista' });
    expect(paths(api)).not.toContain('/synchronisation/list_client_guide_steps');
    expect(paths(api)).not.toContain('/synchronisation/get_storage_account');
    expect(screen.queryByText('Código para unirse')).toBeNull();
    const founder = {
      storage: 'NetworkDrive',
      client: null,
      account: null,
      login: { user_name: 'epaz', password: 'clave-inventada' },
    };
    expect(inputOf(api, '/synchronisation/list_storage_places')).toEqual({ access: founder });
    expect(inputOf(api, '/synchronisation/get_place_advice')).toEqual({
      place_kind: 'NetworkDriveFolder',
    });
    expect(inputOf(api, '/synchronisation/found_organisation')).toMatchObject({
      founder,
      place: NETWORK_FOLDER.place,
    });
  });

  it('asks for the password too before it reads the drive’s folders', async () => {
    const { api, user } = arrange();

    await user.click(screen.getByRole('radio', { name: 'Una unidad de red' }));
    await user.click(screen.getByRole('button', { name: 'Seguir' }));
    await user.type(screen.getByRole('textbox', { name: 'Usuario' }), 'epaz');
    await user.click(screen.getByRole('button', { name: 'Seguir' }));

    // Each field is required, so its own validity alone would call it invalid; the mark is
    // the aria-invalid that the card sets with its message.
    expect(screen.getByLabelText('Contraseña')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Contraseña')).toHaveAccessibleDescription(
      'PACHA la guarda de forma protegida. Falta.',
    );
    expect(screen.getByRole('textbox', { name: 'Usuario' })).not.toHaveAttribute('aria-invalid');
    expect(heading('Tu unidad de red')).toBeVisible();
    expect(paths(api)).not.toContain('/synchronisation/list_storage_places');
  });
});

describe('FoundOrganisation, E3: the cloud storage cannot be reached', WALK, () => {
  it('shows the connection state, stays on the card and records nothing', async () => {
    const api = foundingApi().answer('/synchronisation/get_storage_account', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    });
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('No se puede llegar a Google Drive. No se guardó nada.');
    expect(within(alert).getByText('La red responde.')).toBeVisible();
    expect(within(alert).getByText('Google Drive no responde.')).toBeVisible();
    expect(heading('Antes de fundar: tu cuenta personal de Google')).toBeVisible();
    // The state names the storage that the founder chose (UC-46 E3.1).
    expect(inputOf(api, '/synchronisation/get_connection_state')).toEqual({
      storage: 'GoogleDrive',
    });
    expect(paths(api)).not.toContain('/synchronisation/list_storage_places');
  });

  it('reads the connection state of OneDrive when OneDrive cannot be reached (E3.1)', async () => {
    const api = oneDriveApi().answer('/synchronisation/get_storage_account', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    });
    const { user } = arrange(api);

    await passTheMicrosoftGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Microsoft' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se puede llegar a OneDrive. No se guardó nada.',
    );
    expect(inputOf(api, '/synchronisation/get_connection_state')).toEqual({
      storage: 'OneDrive',
    });
  });

  it.each([
    {
      connection: { network_answers: false, storage_answers: false },
      network: 'La red no responde.',
      storage: 'Google Drive no responde.',
    },
    {
      connection: { network_answers: true, storage_answers: true },
      network: 'La red responde.',
      storage: 'Google Drive responde.',
    },
  ])('says «$network» and «$storage» as the connection state reads (E3.1)', async (row) => {
    const api = foundingApi()
      .answer('/synchronisation/get_storage_account', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      })
      .answer('/synchronisation/get_connection_state', {
        outcome: CallOutcome.Done,
        answer: row.connection,
      });
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    const states = within(await screen.findByRole('alert')).getByRole('list', {
      name: 'Estado de la conexión',
    });
    expect(
      within(states)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([row.network, row.storage]);
  });

  it('says that no core answers when the window runs without one', async () => {
    const api = foundingApi().answer('/synchronisation/list_client_guide_steps', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const { user } = arrange(api);

    await user.click(screen.getByRole('button', { name: 'Crear el cliente con la guía' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA todavía no responde');
    expect(heading('Empieza con PACHA')).toBeVisible();
  });
});

describe('FoundOrganisation, E10: a name is missing', WALK, () => {
  it('says what is missing, keeps what the founder wrote and sends nothing', async () => {
    const { api, user } = arrange();

    await reachTheForm(user);
    await user.type(screen.getByRole('textbox', { name: 'Tu nombre visible' }), 'Valeria');
    await user.type(screen.getByRole('textbox', { name: 'Cómo contactarte' }), ACCOUNT);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Faltan el nombre de la organización y tu nombre completo.',
    );
    expect(screen.getByRole('textbox', { name: 'Nombre de la organización' })).toHaveFocus();
    expect(screen.getByRole('textbox', { name: 'Nombre completo' })).toHaveAccessibleDescription(
      'Falta. Con un nombre y un apellido basta.',
    );
    expect(screen.getByRole('textbox', { name: 'Tu nombre visible' })).toHaveValue('Valeria');
    expect(paths(api)).not.toContain('/synchronisation/get_folder_check');

    await user.type(
      screen.getByRole('textbox', { name: 'Nombre de la organización' }),
      ORGANISATION,
    );
    await user.type(screen.getByRole('textbox', { name: 'Nombre completo' }), 'Valeria Montes');
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    expect(
      await screen.findByRole('heading', { name: 'Tu organización está lista' }),
    ).toBeVisible();
  });
});

const WORKSPACE = 'De tu organización, como Google Workspace';
const DRIVE_PAGE = 'https://console.cloud.google.com/apis/library/drive.googleapis.com';

function count(api: RecordingApi, path: OperationPath): number {
  return api.calls.filter((call) => call.path === path).length;
}

describe('FoundOrganisation, V4: a Google Workspace account chooses its client', WALK, () => {
  it('reads the two clients and says what Google shows and whom each admits (V4.1)', async () => {
    const { api, user } = arrange();

    await user.click(screen.getByRole('radio', { name: WORKSPACE }));

    expect(inputOf(api, '/synchronisation/list_client_audiences')).toEqual({
      storage: 'GoogleDrive',
      account_kind: 'Organisation',
    });
    const clients = await screen.findByRole('radiogroup', { name: '¿Qué cliente crea la guía?' });
    // The group shows while the clients load, so the test waits for its options too.
    expect(
      (await within(clients).findAllByRole('radio')).map((option) => option.textContent),
    ).toEqual([
      'InternoNo muestra la advertencia de Google y no tiene el límite de 100 personas, pero solo admite las cuentas de tu Workspace.',
      'ExternoAdmite cualquier cuenta de Google, con la advertencia y el límite de 100 personas.',
    ]);
    expect(screen.getByRole('button', { name: 'Continuar' })).toBeVisible();
  });

  it('asks which client the guide creates before it lists the guide (V4.2)', async () => {
    const { api, user } = arrange();

    await user.click(screen.getByRole('radio', { name: WORKSPACE }));
    // «Continuar» shows while the clients load and ignores a click until they arrive, so the
    // test waits for the clients first.
    await screen.findByRole('radio', { name: /^Interno/u });
    await user.click(screen.getByRole('button', { name: 'Continuar' }));

    expect(screen.getByRole('alert')).toHaveTextContent('Elige qué cliente crea la guía.');
    expect(paths(api)).not.toContain('/synchronisation/list_client_guide_steps');
  });

  it.each([
    { pick: 'Interno', audience: 'Internal' },
    { pick: 'Externo', audience: 'External' },
  ])('carries the client «$pick» into the guide, the check and the sign-in (V4.3)', async (row) => {
    const { api, user } = arrange();

    await user.click(screen.getByRole('radio', { name: WORKSPACE }));
    await user.click(await screen.findByRole('radio', { name: new RegExp(`^${row.pick}`, 'u') }));
    await user.click(screen.getByRole('button', { name: 'Continuar' }));
    await fillTheGuide(user, 'id');
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));
    await screen.findByRole('heading', { name: 'Elige dónde va la carpeta de la organización' });

    expect(inputOf(api, '/synchronisation/list_client_guide_steps')).toEqual({
      storage: 'GoogleDrive',
      account_kind: 'Organisation',
      audience: row.audience,
    });
    expect(inputOf(api, '/synchronisation/get_client_check')).toMatchObject({
      client: { audience: row.audience },
    });
    expect(inputOf(api, '/synchronisation/get_storage_account')).toMatchObject({
      client: { audience: row.audience },
    });
  });

  it('reads no clients for a personal account or for OneDrive (P1 of list_client_audiences)', async () => {
    const { api, user } = arrange();

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await user.click(screen.getByRole('radio', { name: 'De tu organización, como Microsoft 365' }));
    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await screen.findByRole('radiogroup', { name: '¿Qué cliente crea la guía?' });
    await user.click(screen.getByRole('radio', { name: 'Personal' }));

    expect(
      api.calls.filter((call) => call.path === '/synchronisation/list_client_audiences'),
    ).toEqual([
      {
        path: '/synchronisation/list_client_audiences',
        input: { storage: 'GoogleDrive', account_kind: 'Organisation' },
      },
    ]);
    expect(screen.queryByRole('radiogroup', { name: '¿Qué cliente crea la guía?' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Crear el cliente con la guía' })).toBeVisible();
  });

  it('asks for a new check when the founder picks another client after a passed check', async () => {
    const { user } = arrange();

    await user.click(screen.getByRole('radio', { name: WORKSPACE }));
    await user.click(await screen.findByRole('radio', { name: /^Externo/u }));
    await user.click(screen.getByRole('button', { name: 'Continuar' }));
    await fillTheGuide(user, 'id');
    await screen.findByRole('heading', { name: /^Antes de fundar/u });
    await user.click(screen.getByRole('button', { name: 'Volver' }));
    expect(screen.getByRole('button', { name: 'Entrar con Google' })).toBeEnabled();

    await user.click(screen.getByRole('radio', { name: /^Interno/u }));

    expect(screen.getByRole('button', { name: 'Entrar con Google' })).toBeDisabled();
  });

  it('reads the clients again when their first read failed and she presses «Continuar»', async () => {
    const api = foundingApi().answer('/synchronisation/list_client_audiences', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const { user } = arrange(api);
    await user.click(screen.getByRole('radio', { name: WORKSPACE }));
    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA todavía no responde');

    api.answer('/synchronisation/list_client_audiences', {
      outcome: CallOutcome.Done,
      answer: [...AUDIENCES],
    });
    await user.click(screen.getByRole('button', { name: 'Continuar' }));

    expect(await screen.findByRole('radio', { name: /^Interno/u })).toBeVisible();
    expect(count(api, '/synchronisation/list_client_audiences')).toBe(2);
    expect(paths(api)).not.toContain('/synchronisation/list_client_guide_steps');
  });

  it.each([
    {
      left: 'Personal',
      api: foundingApi,
      leave: async (user: UserEvent) => {
        await user.click(screen.getByRole('radio', { name: 'Personal' }));
        await passTheGuide(user);
      },
      signIn: 'Entrar con Google',
      guide: { storage: 'GoogleDrive', account_kind: 'Personal', audience: null },
    },
    {
      left: 'OneDrive',
      api: oneDriveApi,
      leave: passTheMicrosoftGuide,
      signIn: 'Entrar con Microsoft',
      guide: { storage: 'OneDrive', account_kind: 'Organisation', audience: null },
    },
  ])(
    'sends no audience after she picks «Interno» and leaves the Workspace account for $left (V4.2)',
    async (row) => {
      const { api, user } = arrange(row.api());
      await user.click(screen.getByRole('radio', { name: WORKSPACE }));
      await user.click(await screen.findByRole('radio', { name: /^Interno/u }));

      await row.leave(user);
      await user.click(await screen.findByRole('button', { name: row.signIn }));
      await screen.findByRole('heading', { name: 'Elige dónde va la carpeta de la organización' });

      // P1 of list_client_guide_steps gives an audience only for a Google Workspace account.
      expect(inputOf(api, '/synchronisation/list_client_guide_steps')).toEqual(row.guide);
      expect(inputOf(api, '/synchronisation/get_client_check')).toMatchObject({
        client: { audience: null },
      });
      expect(inputOf(api, '/synchronisation/get_storage_account')).toMatchObject({
        client: { audience: null },
      });
    },
  );
});

describe('FoundOrganisation, E11: the client fails PACHA’s check', WALK, () => {
  const failing = (): ReturnType<typeof foundingApi> =>
    foundingApi().answer('/synchronisation/get_client_check', {
      outcome: CallOutcome.Done,
      answer: { problems: ['ProgramInterfaceNotSwitchedOn'], page_to_open: DRIVE_PAGE },
    });

  it('says what the check found, opens its console page and records nothing (E11.1)', async () => {
    const api = failing();
    const { user } = arrange(api);

    await passTheGuide(user);

    // The guide and the card of the problems share one title, so the title shows before the
    // answer arrives. The test waits for the sentence that only the card of the problems holds.
    await screen.findByText('PACHA comprobó el cliente que pegaste.');
    expect(
      screen.getByRole('heading', { name: 'Crea el cliente de la organización' }),
    ).toHaveFocus();
    expect(screen.getByText('PACHA comprobó el cliente que pegaste.')).toBeVisible();
    expect(screen.getByRole('alert')).toHaveTextContent(
      'La interfaz de Drive para programas no está activada en tu proyecto. Drive rechaza las llamadas del cliente.',
    );
    const page = screen.getByRole('link', { name: 'Abrir esa página de la consola' });
    expect(page).toHaveAttribute('href', DRIVE_PAGE);
    expect(page).toHaveAttribute('target', '_blank');
    expect(screen.getByRole('button', { name: 'Entrar con Google' })).toBeDisabled();
    expect(paths(api)).not.toContain('/synchronisation/get_storage_facts');
  });

  it('returns to the guide with the pasted client, and a check that passes goes on (E11.2)', async () => {
    const api = failing();
    const { user } = arrange(api);
    await passTheGuide(user, 'cliente-pegado');
    await screen.findByText('PACHA comprobó el cliente que pegaste.');

    await user.click(screen.getByRole('button', { name: 'Volver a la guía' }));
    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toHaveValue('cliente-pegado');
    api.answer('/synchronisation/get_client_check', {
      outcome: CallOutcome.Done,
      answer: { problems: [], page_to_open: null },
    });
    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));

    expect(
      await screen.findByRole('heading', { name: 'Antes de fundar: tu cuenta personal de Google' }),
    ).toBeVisible();
    expect(count(api, '/synchronisation/get_client_check')).toBe(2);
  });

  it('shows no page to open when the check names none', async () => {
    const api = foundingApi().answer('/synchronisation/get_client_check', {
      outcome: CallOutcome.Done,
      answer: { problems: ['ClientNotPublished'], page_to_open: null },
    });
    const { user } = arrange(api);

    await passTheGuide(user);

    expect(await screen.findByRole('alert')).toHaveTextContent('El cliente no está publicado.');
    expect(screen.queryByRole('link', { name: 'Abrir esa página de la consola' })).toBeNull();
  });
});

describe('FoundOrganisation, E11: the storage refuses the client at the sign-in', WALK, () => {
  const refusing = (
    exception: 'ClientNotRecognised' | 'ProgramInterfaceNotSwitchedOn',
  ): ReturnType<typeof foundingApi> =>
    foundingApi().answer('/synchronisation/get_storage_account', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception } },
    });

  it.each([
    ['ClientNotRecognised', 'https://console.developers.google.com/auth/clients'],
    ['ProgramInterfaceNotSwitchedOn', DRIVE_PAGE],
  ] as const)('words %s and opens the page that mends it (E11.1)', async (problem, page) => {
    const api = refusing(problem);
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    expect(await screen.findByText(CLIENT_PROBLEMS[problem])).toBeVisible();
    expect(
      screen.getByRole('heading', { name: 'Crea el cliente de la organización' }),
    ).toHaveFocus();
    expect(screen.getByRole('link', { name: 'Abrir esa página de la consola' })).toHaveAttribute(
      'href',
      page,
    );
    // The storage answered, so the connection has no part in the refusal (E3).
    expect(paths(api)).not.toContain('/synchronisation/get_connection_state');
  });

  it('checks the client again before the next sign-in (E11.2)', async () => {
    const api = refusing('ProgramInterfaceNotSwitchedOn');
    const { user } = arrange(api);
    await passTheGuide(user, 'cliente-pegado');
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));
    await screen.findByText(CLIENT_PROBLEMS.ProgramInterfaceNotSwitchedOn);

    await user.click(screen.getByRole('button', { name: 'Volver a la guía' }));
    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toHaveValue('cliente-pegado');
    await user.click(screen.getByRole('button', { name: 'Volver' }));
    expect(screen.getByRole('button', { name: 'Entrar con Google' })).toBeDisabled();
    await openTheGuide(user);
    await user.click(screen.getByRole('button', { name: 'Comprobar el cliente' }));
    await screen.findByRole('button', { name: 'Entrar con Google' });

    expect(count(api, '/synchronisation/get_client_check')).toBe(2);
  });
});

describe('FoundOrganisation, E9: she declines the access or it is blocked', WALK, () => {
  // The local API names no refusal for a declined sign-in, so the core's server answers 500
  // with its own plain text. The generated type gives a 500 only the body of CoreFault, so the
  // reply that the bridge hands the screen is built through unknown.
  const serverError: unknown = {
    outcome: CallOutcome.Refused,
    refusal: { status: 500, body: 'Internal Server Error' },
  };
  const declined = (): ReturnType<typeof foundingApi> =>
    foundingApi().answer(
      '/synchronisation/get_storage_account',
      serverError as OperationResult<'/synchronisation/get_storage_account'>,
    );

  it('says that PACHA needs the access, what it reaches and that nothing was recorded (E9.1)', async () => {
    const api = declined();
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    expect(
      await screen.findByRole('heading', { name: 'PACHA necesita acceso a tu Drive' }),
    ).toHaveFocus();
    expect(screen.getByText('Rechazaste en Google el acceso que PACHA pide.')).toBeVisible();
    expect(screen.getByRole('alert')).toHaveTextContent(
      `PACHA necesita este acceso para crear las carpetas de la organización. Alcanza, como lo describe Google: «${DRIVE_REACH.wording}». No se guardó nada.`,
    );
    expect(inputOf(api, '/synchronisation/get_access_reach')).toEqual({ storage: 'GoogleDrive' });
    expect(paths(api)).not.toContain('/synchronisation/list_storage_places');
  });

  it('says that an administrator blocks the access when the storage reports it (E9.1)', async () => {
    const api = declined().answer('/synchronisation/get_access_reach', {
      outcome: CallOutcome.Done,
      answer: { ...DRIVE_REACH, blocked_by_administrator: true },
    });
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    expect(
      await screen.findByText('El administrador de tu organización bloquea este acceso.'),
    ).toBeVisible();
    expect(screen.queryByText(/Rechazaste/u)).toBeNull();
  });

  it('names no reach and no cause when the storage does not say what the access reaches', async () => {
    const api = declined().answer('/synchronisation/get_access_reach', {
      outcome: CallOutcome.Refused,
      refusal: { status: 501, body: { exception: 'OperationNotBuilt' } },
    });
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    expect(await screen.findByText('Google no dio a PACHA el acceso que pide.')).toBeVisible();
    expect(screen.getByRole('alert')).toHaveTextContent(
      'PACHA necesita este acceso para crear las carpetas de la organización. No se guardó nada.',
    );
  });

  it('signs in again with the client she pasted and opens no console page (E9.2)', async () => {
    const api = declined();
    const { user } = arrange(api);
    await passTheGuide(user, 'cliente-pegado');
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));
    await screen.findByRole('heading', { name: 'PACHA necesita acceso a tu Drive' });
    expect(screen.queryByRole('link')).toBeNull();

    api.answer('/synchronisation/get_storage_account', {
      outcome: CallOutcome.Done,
      answer: ACCOUNT,
    });
    await user.click(screen.getByRole('button', { name: 'Entrar otra vez' }));

    await screen.findByRole('heading', { name: 'Elige dónde va la carpeta de la organización' });
    const signIns = api.calls.filter(
      (call) => call.path === '/synchronisation/get_storage_account',
    );
    expect(
      signIns.map(
        (call) =>
          (call.input as OperationInput<'/synchronisation/get_storage_account'>).client.client_id,
      ),
    ).toEqual(['cliente-pegado', 'cliente-pegado']);
    expect(count(api, '/synchronisation/list_client_guide_steps')).toBe(1);
  });

  it('keeps a fault of the core, whose 500 names CoreFault, apart from a declined access', async () => {
    const api = foundingApi().answer('/synchronisation/get_storage_account', {
      outcome: CallOutcome.Refused,
      refusal: { status: 500, body: { exception: 'CoreFault' } },
    });
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo hacerlo. No se guardó nada.',
    );
    expect(paths(api)).not.toContain('/synchronisation/get_access_reach');
  });
});

describe('FoundOrganisation, E13: her computer login already holds an account', WALK, () => {
  it('says that a login holds one storage account, records nothing and ends (E13)', async () => {
    const api = foundingApi().answer('/synchronisation/get_storage_account', {
      outcome: CallOutcome.Refused,
      refusal: { status: 409, body: { exception: 'ComputerLoginInUse' } },
    });
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    expect(await screen.findByRole('heading', { name: 'Empieza con PACHA' })).toHaveFocus();
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Cada persona necesita su propio usuario de la computadora, y cada usuario tiene una sola cuenta de almacenamiento. No se guardó nada.',
    );
    // The founding ends here, so the card offers neither the guide nor the sign-in (E13.2).
    expect(screen.queryByRole('button', { name: 'Crear el cliente con la guía' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Entrar con Google' })).toBeNull();
    expect(paths(api)).not.toContain('/synchronisation/list_storage_places');

    await user.click(screen.getByRole('button', { name: 'Entendido' }));
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByRole('button', { name: 'Crear el cliente con la guía' })).toBeVisible();
  });

  it('says on the same card that a network drive needs no client (E2)', async () => {
    const api = foundingApi().answer('/synchronisation/get_storage_account', {
      outcome: CallOutcome.Refused,
      refusal: { status: 409, body: { exception: 'ComputerLoginInUse' } },
    });
    const { user } = arrange(api);

    await passTheGuide(user);
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));
    await user.click(await screen.findByRole('radio', { name: 'Una unidad de red' }));

    expect(screen.getByText(/Una unidad de red no necesita cliente\./u)).toBeVisible();
    expect(screen.queryByText(/creas el cliente/u)).toBeNull();
  });
});

describe('FoundOrganisation, E4: a write is refused or the connection drops', WALK, () => {
  it('says that a write was refused or the connection lost, and that PACHA keeps nothing', async () => {
    const api = foundingApi().answer('/synchronisation/found_organisation', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    });
    const { user } = arrange(api);

    await reachTheForm(user);
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo terminar la fundación: Google Drive rechazó una escritura o se perdió la conexión. PACHA no guardó nada y quita las carpetas que creó, ahora o apenas Google Drive responda.',
    );
    expect(heading('Funda tu organización')).toBeVisible();
    expect(screen.queryByText('Código para unirse')).toBeNull();
    expect(paths(api)).not.toContain('/synchronisation/get_founding_summary');
    expect(paths(api)).not.toContain('/synchronisation/get_connection_state');
  });

  it('never tells the window that the organisation exists after a refused write', async () => {
    const api = foundingApi().answer('/synchronisation/found_organisation', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    });
    const { user, onFounded } = arrange(api);

    await reachTheForm(user);
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));
    await screen.findByRole('alert');

    expect(onFounded).not.toHaveBeenCalled();
  });

  it('words another refusal of the founding as a refusal that saved nothing', async () => {
    const api = foundingApi().answer('/synchronisation/found_organisation', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'SecureStoreUnavailable' } },
    });
    const { user } = arrange(api);

    await reachTheForm(user);
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo hacerlo. No se guardó nada.',
    );
  });
});

describe('FoundOrganisation, E12: the folder holds no valid founding record', WALK, () => {
  async function reachTheFolder(user: UserEvent): Promise<void> {
    await reachTheForm(user);
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));
    await screen.findByRole('heading', { name: 'Elige dónde va la carpeta de la organización' });
  }

  const invalid = (): ReturnType<typeof foundingApi> =>
    foundingApi().answer('/synchronisation/get_folder_check', {
      outcome: CallOutcome.Done,
      answer: { state: 'NoValidFoundingRecord', existing: null },
    });

  it('shows the folder under the place she picked and writes nothing into it (E12.1)', async () => {
    const api = invalid();
    const { user } = arrange(api);

    await reachTheFolder(user);

    expect(heading('Elige dónde va la carpeta de la organización')).toHaveFocus();
    const rows = within(screen.getByRole('list', { name: 'Lugares para la carpeta' }))
      .getAllByRole('listitem')
      .map((row) => row.textContent);
    expect(rows).toEqual([
      `Mi unidad${ACCOUNT}`,
      'Unidades compartidas',
      'Faunaunidad compartida',
      `PACHA · ${ORGANISATION}sin registro de fundación`,
      'Archivo 2026unidad compartida',
    ]);
    expect(screen.getByRole('alert')).toHaveTextContent(
      'La carpeta no tiene un registro de fundación válido, así que PACHA no puede saber a qué organización pertenece. No se escribió nada en ella.',
    );
    expect(paths(api)).not.toContain('/synchronisation/found_organisation');
  });

  it('opens the form with the name kept, or the places, as she chooses (E12.2)', async () => {
    const { user } = arrange(invalid());
    await reachTheFolder(user);

    await user.click(screen.getByRole('button', { name: 'Usar otro nombre' }));
    expect(screen.getByRole('textbox', { name: 'Nombre de la organización' })).toHaveValue(
      ORGANISATION,
    );
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));
    await user.click(await screen.findByRole('button', { name: 'Elegir otro lugar' }));

    expect(screen.getByRole('radiogroup', { name: 'Lugares para la carpeta' })).toBeVisible();
  });
});

describe('FoundOrganisation, a summary that the core could not read', WALK, () => {
  it('keeps the founding and reads only the summary again until it arrives', async () => {
    const api = foundingApi().answer('/synchronisation/get_founding_summary', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    });
    const { user, onFounded } = arrange(api);
    await reachTheForm(user);
    await fillTheForm(user);
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    expect(
      await screen.findByRole('heading', { name: 'Tu organización está fundada' }),
    ).toHaveFocus();
    // The organisation exists although its summary failed, so the window already learns who the
    // founder is, once.
    expect(onFounded).toHaveBeenCalledOnce();
    expect(screen.getByRole('alert')).toHaveTextContent(
      'PACHA no pudo leer el resumen. Vuelve a intentarlo en unos segundos.',
    );
    // The organisation exists, so no text may say that nothing was recorded.
    expect(screen.queryByText(/No se guardó nada/u)).toBeNull();
    const firstFailure = screen.getByRole('alert');
    await user.click(screen.getByRole('button', { name: 'Leer el resumen otra vez' }));
    // The card looks the same after a second failure, and its button ignores a click while the
    // read lasts. The card draws a new alert for each failed read (a screen reader announces it
    // again), so the new alert shows that the read ended.
    await waitFor(() => {
      expect(screen.getByRole('alert')).not.toBe(firstFailure);
    });
    expect(await screen.findByRole('alert')).toBeVisible();
    expect(heading('Tu organización está fundada')).toBeVisible();

    api.answer('/synchronisation/get_founding_summary', {
      outcome: CallOutcome.Done,
      answer: SUMMARY,
    });
    await user.click(screen.getByRole('button', { name: 'Leer el resumen otra vez' }));

    expect(await screen.findByText(SUMMARY.recovery_code)).toBeVisible();
    expect(count(api, '/synchronisation/get_founding_summary')).toBe(3);
    expect(count(api, '/synchronisation/get_folder_check')).toBe(1);
    expect(count(api, '/synchronisation/found_organisation')).toBe(1);
    expect(onFounded).toHaveBeenCalledOnce();
    expect(
      api.calls
        .filter((call) => call.path === '/synchronisation/get_founding_summary')
        .every(
          (call) =>
            (call.input as { organisation_name: string }).organisation_name === ORGANISATION,
        ),
    ).toBe(true);
  });
});

describe('FoundOrganisation, the contact', WALK, () => {
  it('lets the founder leave «Cómo contactarte» empty, as E10 and P3 allow', async () => {
    const { api, user } = arrange();
    await reachTheForm(user);

    const contact = screen.getByRole('textbox', { name: 'Cómo contactarte' });
    expect(contact).not.toBeRequired();
    expect(screen.getByText('opcional')).toBeVisible();
    await user.type(
      screen.getByRole('textbox', { name: 'Nombre de la organización' }),
      ORGANISATION,
    );
    await user.type(screen.getByRole('textbox', { name: 'Nombre completo' }), 'Valeria Montes');
    await user.type(screen.getByRole('textbox', { name: 'Tu nombre visible' }), 'Valeria');
    await user.click(screen.getByRole('button', { name: 'Fundar la organización' }));

    await screen.findByRole('heading', { name: 'Tu organización está lista' });
    expect(inputOf(api, '/synchronisation/found_organisation')).toMatchObject({
      details: { contact: '' },
    });
  });
});

describe('FoundOrganisation, an answer of the core that arrives late', WALK, () => {
  it('opens no guide before the core lists its steps, and the walk goes on after the answer', async () => {
    const api = new HeldApi('/synchronisation/list_client_guide_steps');
    const { user } = arrange(api);

    await user.click(screen.getByRole('button', { name: 'Crear el cliente con la guía' }));

    // The core has not answered, so the first card stays, and its button asks for no second call.
    expect(heading('Empieza con PACHA')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Crear el cliente con la guía' })).toHaveAttribute(
      'aria-busy',
      'true',
    );
    expect(screen.queryByRole('textbox', { name: 'ID del cliente' })).toBeNull();
    expect(screen.queryByRole('checkbox', { name: PUBLISHED })).toBeNull();

    api.release(0);
    await fillTheGuide(user, '1234-abcd.apps.example');
    await user.click(await screen.findByRole('button', { name: 'Entrar con Google' }));

    expect(
      await screen.findByRole('heading', { name: 'Elige dónde va la carpeta de la organización' }),
    ).toBeVisible();
    expect(count(api, '/synchronisation/list_client_guide_steps')).toBe(1);
  });

  it('shows the two clients only when the core lists them, and «Continuar» waits meanwhile (V4.1)', async () => {
    const api = new HeldApi('/synchronisation/list_client_audiences');
    const { user } = arrange(api);

    await user.click(screen.getByRole('radio', { name: WORKSPACE }));

    // The group of clients shows while the core has not answered, with none to choose.
    const clients = screen.getByRole('radiogroup', { name: '¿Qué cliente crea la guía?' });
    expect(within(clients).queryAllByRole('radio')).toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Continuar' })).toHaveAttribute('aria-busy', 'true');

    api.release(0);

    expect(await within(clients).findAllByRole('radio')).toHaveLength(2);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Continuar' })).not.toHaveAttribute('aria-busy');
    });
  });

  it.each([
    { answers: 'lists the steps', prepare: undefined },
    {
      answers: 'fails',
      prepare: (fake: ReturnType<typeof foundingApi>) => {
        fake.answer('/synchronisation/list_client_guide_steps', {
          outcome: CallOutcome.CoreUnavailable,
        });
      },
    },
  ])(
    'opens no guide and shows no failure when the core $answers for a storage that she left',
    async ({ prepare }) => {
      const api = new HeldApi('/synchronisation/list_client_guide_steps', prepare);
      const { user } = arrange(api);

      await user.click(screen.getByRole('button', { name: 'Crear el cliente con la guía' }));
      await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
      await deliver(api, 0);

      expect(heading('Empieza con PACHA')).toBeVisible();
      expect(screen.getByRole('radio', { name: 'OneDrive' })).toBeChecked();
      expect(screen.queryByRole('textbox', { name: 'ID del cliente' })).toBeNull();
      expect(screen.queryByRole('alert')).toBeNull();
    },
  );

  it.each([
    {
      changed: 'kind of account',
      // No audience is chosen on either side, so the kind of account alone differs.
      choose: () => Promise.resolve(),
      ask: 'Crear el cliente con la guía',
      change: WORKSPACE,
    },
    {
      changed: 'audience of a Workspace account',
      choose: async (user: UserEvent) => {
        await user.click(screen.getByRole('radio', { name: WORKSPACE }));
        await user.click(await screen.findByRole('radio', { name: /^Externo/u }));
      },
      ask: 'Continuar',
      change: /^Interno/u,
    },
  ])(
    'opens no guide when the core answers for the $changed that she left',
    async ({ choose, ask, change }) => {
      const api = new HeldApi('/synchronisation/list_client_guide_steps');
      const { user } = arrange(api);
      await choose(user);

      await user.click(screen.getByRole('button', { name: ask }));
      await user.click(screen.getByRole('radio', { name: change }));
      await deliver(api, 0);

      expect(heading('Empieza con PACHA')).toBeVisible();
      expect(screen.getByRole('radio', { name: change })).toBeChecked();
      expect(screen.queryByRole('textbox', { name: 'ID del cliente' })).toBeNull();
    },
  );

  it('opens the guide when she picks the storage of the request again before the answer', async () => {
    const api = new HeldApi('/synchronisation/list_client_guide_steps');
    const { user } = arrange(api);

    await user.click(screen.getByRole('button', { name: 'Crear el cliente con la guía' }));
    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    api.release(0);

    expect(await screen.findByRole('textbox', { name: 'ID del cliente' })).toBeVisible();
  });
});
