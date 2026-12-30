import { act, render, screen, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import type { ShellList } from '../../../shared/api/shell-lists.ts';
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
import {
  COORDINATOR,
  GOOGLE_GUIDE,
  MICROSOFT_GUIDE,
  NEW_JOIN_CODE,
  pendingWorkOf,
  RENEWAL_ITEM,
  replaceClientApi,
} from './founding.fixtures.ts';
import type { StorageKind } from './founding.ts';
import { ReplaceClient } from './ReplaceClient.tsx';

/** A fake core that the test can read: every call it received, oldest first. */
interface RecordingApi extends LocalApi {
  readonly calls: readonly RecordedCall[];
}

// Today is 2 October 2028 on the coordinator's computer, the day of the Figma's scenario.
const TODAY = new Date(2028, 9, 2, 12);

function arrange(
  api: RecordingApi = replaceClientApi(),
  // A default value would replace an explicit undefined, so «no person» is null.
  person: PersonId | null = COORDINATOR,
): { readonly api: RecordingApi; readonly user: UserEvent; readonly onLeave: () => void } {
  const onLeave = vi.fn<() => void>();
  render(
    <LocalApiProvider api={api}>
      <CurrentPersonProvider person={person ?? undefined}>
        <ReplaceClient onLeave={onLeave} now={() => TODAY} />
      </CurrentPersonProvider>
    </LocalApiProvider>,
  );
  return { api, user: userEvent.setup({ delay: null }), onLeave };
}

const CHECK = '/synchronisation/get_client_check';
const REPLACE = '/synchronisation/replace_storage_client';
const CODE = '/synchronisation/get_join_code';
const GUIDE = '/synchronisation/list_client_guide_steps';
const AUDIENCE_LIST = '/synchronisation/list_client_audiences';
const PENDING = '/desktop_shell/get_pending_work';

// The calls of the card, without the read of the pending work that the card makes on opening.
function paths(api: RecordingApi): readonly string[] {
  return api.calls.map((call) => call.path).filter((path) => path !== PENDING);
}

function callsTo(api: RecordingApi, path: OperationPath): readonly RecordedCall[] {
  return api.calls.filter((call) => call.path === path);
}

const NOTICE_TAIL = 'Crea uno nuevo con la guía y pega lo que da';
const MICROSOFT_ORGANISATION = 'De tu organización, como Microsoft 365';
const WORKSPACE = 'De tu organización, como Google Workspace';
const PUBLISHED = 'Confirmo que publiqué el cliente en la consola.';
const REPLACE_BUTTON = 'Reemplazar';
const GOOGLE_SECRET = 'secreto-de-google';
const SECRET_MISSING = 'Falta. Pega el secreto que da la consola.';

const heading = (name: string): HTMLElement => screen.getByRole('heading', { level: 1, name });

// A fake core that answers one operation with a queue of results before it falls back to the
// answers of the card's normal flow, so a test makes the first call fail and the next succeed.
class QueuedApi implements RecordingApi {
  readonly #fake = replaceClientApi();
  readonly #queued = new Map<OperationPath, unknown[]>();

  get calls(): readonly RecordedCall[] {
    return this.#fake.calls;
  }

  queue<P extends OperationPath>(path: P, ...results: OperationResult<P>[]): this {
    this.#queued.set(path, results);
    return this;
  }

  async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const answered = await this.#fake.call(path, input);
    const queued = this.#queued.get(path)?.shift();
    return (queued ?? answered) as OperationResult<P>;
  }

  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.#fake.onListChanged(listener);
  }

  answer<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#fake.answer(path, result);
    return this;
  }
}

// The guide's answer that the core refuses with a fault, which the card words as a failure.
const GUIDE_FAULT = {
  outcome: CallOutcome.Refused,
  refusal: { status: 500, body: { exception: 'CoreFault' } } as never,
};

// A fake core that holds each answer of the guide until the test releases it, so the test
// decides the order in which the answers arrive. The guide of a storage named in `failing`
// answers with a fault, so a test can make an answer for a choice she left fail late.
class HeldGuideApi implements RecordingApi {
  readonly #fake = replaceClientApi();
  readonly #held: (() => void)[] = [];
  readonly #failing: readonly StorageKind[];

  constructor(...failing: readonly StorageKind[]) {
    this.#failing = failing;
  }

  get calls(): readonly RecordedCall[] {
    return this.#fake.calls;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    if (path !== GUIDE) {
      return this.#fake.call(path, input);
    }
    const asked = (input as OperationInput<typeof GUIDE>).storage;
    this.#fake.answer(
      GUIDE,
      this.#failing.includes(asked)
        ? GUIDE_FAULT
        : {
            outcome: CallOutcome.Done,
            answer: [...(asked === 'GoogleDrive' ? GOOGLE_GUIDE : MICROSOFT_GUIDE)],
          },
    );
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

  /** Lets the held answer of the given call, counted from 0, reach the card. */
  release(index: number): void {
    this.#held[index]?.();
  }
}

async function chooseOneDrive(user: UserEvent, account = MICROSOFT_ORGANISATION): Promise<void> {
  await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
  await user.click(screen.getByRole('radio', { name: account }));
  await screen.findByRole('list', { name: 'Pasos de la guía' });
}

async function chooseGooglePersonal(user: UserEvent): Promise<void> {
  await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
  await user.click(screen.getByRole('radio', { name: 'Personal' }));
  await screen.findByRole('list', { name: 'Pasos de la guía' });
}

const CLIENT_ID = 'app-5e1d-azure';

// Pastes what the Azure portal gives for a new secret of the same client.
async function pasteTheSecret(user: UserEvent, expiry = '2030-10-02'): Promise<void> {
  await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), CLIENT_ID);
  await user.type(screen.getByLabelText('Secreto nuevo del cliente'), 'secreto-nuevo');
  await user.type(screen.getByLabelText('Vence el secreto nuevo'), expiry);
}

async function replaceOnOneDrive(user: UserEvent): Promise<void> {
  await chooseOneDrive(user);
  await pasteTheSecret(user);
  await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
}

// A walk types and clicks through several fields, which under the parallel checks with coverage
// came near the default limit of 5 s, so these tests get 20 s; a walk that hangs still fails.
const WALK = { timeout: 20_000 };

const SIGNED_LEAD =
  'PACHA firmó el registro del nuevo cliente. El registro de fundación no cambia.';

describe('the start of the card', () => {
  it('draws the frame’s title, notice, field and acts, with nothing chosen', () => {
    arrange();

    expect(heading('Reemplazar el cliente de la organización')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Volver' })).toBeVisible();
    expect(screen.getByRole('button', { name: REPLACE_BUTTON })).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toHaveValue('');
  });

  it('draws the brand panel without the founding’s list of stages', () => {
    arrange();

    expect(screen.getByRole('img', { name: 'PACHA' })).toBeVisible();
    expect(screen.queryByRole('list', { name: 'Pasos para fundar la organización' })).toBeNull();
  });

  it('chooses no storage and no kind of account when it opens', () => {
    const { api } = arrange();

    expect(screen.queryAllByRole('radio', { checked: true })).toHaveLength(0);
    expect(paths(api)).toEqual([]);
  });

  it('offers Google Drive and OneDrive, and no network drive, which has no client (E2)', () => {
    arrange();

    const storages = within(screen.getByRole('radiogroup', { name: 'Tu almacenamiento' }));
    expect(storages.getAllByRole('radio').map((radio) => radio.textContent)).toEqual([
      'Google Drive',
      'OneDrive',
    ]);
  });

  it('names the organisation’s kind of account before a storage is chosen', () => {
    arrange();

    expect(screen.getByRole('radio', { name: 'De tu organización' })).toBeVisible();
  });

  it('shows no secret field before a storage is chosen', () => {
    arrange();

    expect(screen.queryByLabelText('Secreto nuevo del cliente')).toBeNull();
    expect(screen.queryByLabelText('Vence el secreto nuevo')).toBeNull();
  });
});

describe('the notice', () => {
  it('opens with the day the secret expires when her items hold the reminder', async () => {
    const { api } = arrange();

    expect(
      await screen.findByText(
        `El secreto del cliente vence el 1 dic 2028. ${NOTICE_TAIL} la consola.`,
      ),
    ).toBeVisible();
    expect(callsTo(api, PENDING).map((call) => call.input)).toEqual([{ member: COORDINATOR }]);
  });

  it('names the Azure portal once she picks OneDrive, and the Google console for Google', async () => {
    const { user } = arrange();
    await screen.findByText(/vence el 1 dic 2028/u);

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    expect(
      screen.getByText(
        `El secreto del cliente vence el 1 dic 2028. ${NOTICE_TAIL} el portal de Azure.`,
      ),
    ).toBeVisible();

    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    expect(
      screen.getByText(
        `El secreto del cliente vence el 1 dic 2028. ${NOTICE_TAIL} Google Cloud Console.`,
      ),
    ).toBeVisible();
  });

  it('shows the UTC day of the time limit, not the day of the computer’s zone', async () => {
    const work = pendingWorkOf('coordinator', [
      { ...RENEWAL_ITEM, time_limit: '2028-11-30T22:00:00-05:00' },
    ]);
    const api = replaceClientApi().answer(PENDING, { outcome: CallOutcome.Done, answer: work });
    arrange(api);

    expect(await screen.findByText(/^El secreto del cliente vence el 1 dic 2028\./u)).toBeVisible();
  });

  it.each([
    ['holds no reminder', pendingWorkOf('coordinator', [])],
    ['holds the reminder under another role', pendingWorkOf('annotator', [RENEWAL_ITEM])],
    [
      'holds a reminder without a time limit',
      pendingWorkOf('coordinator', [{ ...RENEWAL_ITEM, time_limit: null }]),
    ],
  ])('keeps only its second sentence when her work %s', async (_name, work) => {
    const api = replaceClientApi().answer(PENDING, { outcome: CallOutcome.Done, answer: work });
    arrange(api);

    expect(await screen.findByText(`${NOTICE_TAIL} la consola.`)).toBeVisible();
    expect(screen.queryByText(/El secreto del cliente vence/u)).toBeNull();
  });

  it('keeps only its second sentence when the pending work cannot be read', async () => {
    const api = replaceClientApi().answer(PENDING, {
      outcome: CallOutcome.Refused,
      refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
    });
    arrange(api);

    expect(await screen.findByText(`${NOTICE_TAIL} la consola.`)).toBeVisible();
    expect(screen.queryByText(/El secreto del cliente vence/u)).toBeNull();
  });
});

describe('the choice of storage and the guide', () => {
  it('reads the guide for OneDrive with the audience empty, and lists its pages', async () => {
    const { api, user } = arrange();

    await chooseOneDrive(user);

    expect(callsTo(api, GUIDE).map((call) => call.input)).toEqual([
      { storage: 'OneDrive', account_kind: 'Organisation', audience: null },
    ]);
    const pages = within(screen.getByRole('list', { name: 'Pasos de la guía' }));
    expect(pages.getAllByRole('listitem')).toHaveLength(MICROSOFT_GUIDE.length);
    expect(pages.getByRole('link', { name: 'Abrir la página del paso 1' })).toHaveAttribute(
      'href',
      'https://portal.azure.com/',
    );
  });

  it('shows the secret, its day and the confirmation of nothing for OneDrive', async () => {
    const { user } = arrange();

    await chooseOneDrive(user);

    expect(screen.getByLabelText('Secreto nuevo del cliente')).toHaveAttribute('type', 'password');
    expect(screen.getByLabelText('Vence el secreto nuevo')).toHaveAttribute('type', 'date');
    expect(screen.queryByRole('checkbox', { name: PUBLISHED })).toBeNull();
  });

  it('asks Google’s client for its publishing and its secret, and for no day', async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);

    await chooseGooglePersonal(user);

    expect(callsTo(api, GUIDE).map((call) => call.input)).toEqual([
      { storage: 'GoogleDrive', account_kind: 'Personal', audience: null },
    ]);
    expect(screen.getByRole('checkbox', { name: PUBLISHED })).not.toBeChecked();
    expect(screen.getByLabelText('Secreto nuevo del cliente')).toHaveAttribute('type', 'password');
    expect(screen.queryByLabelText('Vence el secreto nuevo')).toBeNull();
  });

  it('asks a Workspace account which client the guide creates, and reads the guide after it (V4)', async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);

    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await user.click(screen.getByRole('radio', { name: WORKSPACE }));

    expect(
      await screen.findByRole('radiogroup', { name: '¿Qué cliente crea la guía?' }),
    ).toBeVisible();
    expect(callsTo(api, AUDIENCE_LIST).map((call) => call.input)).toEqual([
      { storage: 'GoogleDrive', account_kind: 'Organisation' },
    ]);
    expect(callsTo(api, GUIDE)).toHaveLength(0);

    await user.click(screen.getByRole('radio', { name: /^Externo/u }));

    expect(await screen.findByRole('list', { name: 'Pasos de la guía' })).toBeVisible();
    expect(callsTo(api, GUIDE).map((call) => call.input)).toEqual([
      { storage: 'GoogleDrive', account_kind: 'Organisation', audience: 'External' },
    ]);
  });

  it('keeps the audience out of the guide of an account that has none to choose', async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);
    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await user.click(screen.getByRole('radio', { name: WORKSPACE }));
    await user.click(await screen.findByRole('radio', { name: /^Interno/u }));
    await screen.findByRole('list', { name: 'Pasos de la guía' });

    await user.click(screen.getByRole('radio', { name: 'Personal' }));

    expect(screen.queryByRole('radiogroup', { name: '¿Qué cliente crea la guía?' })).toBeNull();
    expect(callsTo(api, GUIDE).at(-1)?.input).toEqual({
      storage: 'GoogleDrive',
      account_kind: 'Personal',
      audience: null,
    });
  });

  it('clears the confirmation of the publishing when she changes her choice', async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);
    await chooseGooglePersonal(user);
    await user.click(screen.getByRole('checkbox', { name: PUBLISHED }));
    expect(screen.getByRole('checkbox', { name: PUBLISHED })).toBeChecked();

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));

    expect(await screen.findByRole('checkbox', { name: PUBLISHED })).not.toBeChecked();
  });

  it('shows only the guide of the choice she holds when an earlier answer arrives late', async () => {
    const api = new HeldGuideApi();
    const { user } = arrange(api);

    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await user.click(screen.getByRole('radio', { name: 'Personal' }));
    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await act(async () => {
      api.release(1);
      await Promise.resolve();
    });
    await act(async () => {
      api.release(0);
      await Promise.resolve();
    });

    expect(
      await screen.findByText('Entra al portal de Azure con tu cuenta de Microsoft.'),
    ).toBeVisible();
    expect(screen.queryByText('Crea un proyecto para PACHA.')).toBeNull();
  });

  it('shows the failure of the guide she waits for', async () => {
    const api = new QueuedApi().queue(GUIDE, GUIDE_FAULT);
    const { user } = arrange(api);

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await user.click(screen.getByRole('radio', { name: MICROSOFT_ORGANISATION }));
    await screen.findByRole('alert');

    expect(screen.getByText('PACHA no pudo hacerlo. No se guardó nada.')).toBeVisible();
  });

  it('says nothing of a late failure of a choice she left', async () => {
    const api = new HeldGuideApi('GoogleDrive');
    const { user } = arrange(api);
    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await user.click(screen.getByRole('radio', { name: 'Personal' }));
    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await act(async () => {
      api.release(1);
      await Promise.resolve();
    });
    await screen.findByText('Entra al portal de Azure con tu cuenta de Microsoft.');

    await act(async () => {
      api.release(0);
      await Promise.resolve();
    });

    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByText('Entra al portal de Azure con tu cuenta de Microsoft.')).toBeVisible();
  });

  it('drops the failure banner when she picks another storage', async () => {
    const api = new QueuedApi().queue(GUIDE, GUIDE_FAULT);
    const { user } = arrange(api);
    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));
    await user.click(screen.getByRole('radio', { name: 'Personal' }));
    await screen.findByRole('alert');

    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await screen.findByRole('list', { name: 'Pasos de la guía' });

    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('«Reemplazar» with a fact missing', () => {
  it('marks the storage, the kind of account and the identifier, and calls nothing', async () => {
    const { api, user } = arrange();

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

    expect(screen.getByText('Elige tu almacenamiento.')).toBeVisible();
    expect(screen.getByText('Elige tu tipo de cuenta.')).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toHaveAttribute(
      'aria-invalid',
      'true',
    );
    expect(paths(api)).toEqual([]);
  });

  it('puts the focus on the first missing choice', async () => {
    const { user } = arrange();

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

    expect(screen.getByRole('radiogroup', { name: 'Tu almacenamiento' })).toHaveAttribute(
      'aria-invalid',
      'true',
    );
    expect(
      within(screen.getByRole('radiogroup', { name: 'Tu almacenamiento' })).getAllByRole(
        'radio',
      )[0],
    ).toHaveFocus();
  });

  it('marks the identifier alone when the choice is made, and sends no check', async () => {
    const { api, user } = arrange();
    await chooseOneDrive(user);

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

    expect(screen.getByText('Falta. Pega el ID que da la consola.')).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toHaveFocus();
    expect(callsTo(api, CHECK)).toHaveLength(0);
  });

  it('treats an identifier of spaces as missing', WALK, async () => {
    const { api, user } = arrange();
    await chooseOneDrive(user);
    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), '   ');

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

    expect(screen.getByText('Falta. Pega el ID que da la consola.')).toBeVisible();
    expect(callsTo(api, CHECK)).toHaveLength(0);
  });

  it.each([
    { pasted: 'nothing', secret: '' },
    { pasted: 'spaces only', secret: '   ' },
  ])(
    'marks the secret of a Google client, focuses it and checks nothing when she pasted $pasted',
    WALK,
    async (row) => {
      const api = replaceClientApi().answer(GUIDE, {
        outcome: CallOutcome.Done,
        answer: [...GOOGLE_GUIDE],
      });
      const { user } = arrange(api);
      await chooseGooglePersonal(user);
      await user.click(screen.getByRole('checkbox', { name: PUBLISHED }));
      await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), CLIENT_ID);
      const secret = screen.getByLabelText('Secreto nuevo del cliente');
      if (row.secret !== '') {
        await user.type(secret, row.secret);
      }

      await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

      expect(screen.getByText(SECRET_MISSING)).toBeVisible();
      expect(secret).toHaveFocus();
      expect(callsTo(api, CHECK)).toHaveLength(0);
    },
  );

  it('drops the mark of the secret as soon as she types one', WALK, async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);
    await chooseGooglePersonal(user);
    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
    expect(screen.getByText(SECRET_MISSING)).toBeVisible();

    await user.type(screen.getByLabelText('Secreto nuevo del cliente'), 'a');

    expect(screen.queryByText(SECRET_MISSING)).toBeNull();
  });

  it('drops the mark of the secret when she picks another storage', WALK, async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);
    await chooseGooglePersonal(user);
    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
    expect(screen.getByText(SECRET_MISSING)).toBeVisible();

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));

    expect(screen.queryByText(SECRET_MISSING)).toBeNull();
  });

  it('marks the audience of a Workspace account that chose no client', async () => {
    const { api, user } = arrange();
    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await user.click(screen.getByRole('radio', { name: WORKSPACE }));
    await screen.findByRole('radiogroup', { name: '¿Qué cliente crea la guía?' });

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

    expect(screen.getByText('Elige qué cliente crea la guía.')).toBeVisible();
    expect(callsTo(api, CHECK)).toHaveLength(0);
  });

  it(
    'marks the confirmation of the publishing for a Google client, and sends no check',
    WALK,
    async () => {
      const api = replaceClientApi().answer(GUIDE, {
        outcome: CallOutcome.Done,
        answer: [...GOOGLE_GUIDE],
      });
      const { user } = arrange(api);
      await chooseGooglePersonal(user);
      await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'abcd.apps.example');
      await user.type(screen.getByLabelText('Secreto nuevo del cliente'), GOOGLE_SECRET);

      await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

      expect(
        screen.getByText('Falta. Publica el cliente en la consola y confírmalo aquí.'),
      ).toBeVisible();
      expect(screen.getByRole('checkbox', { name: PUBLISHED })).toHaveAttribute(
        'aria-invalid',
        'true',
      );
      expect(callsTo(api, CHECK)).toHaveLength(0);
    },
  );

  it('drops the mark of the publishing as soon as she confirms it', WALK, async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);
    await chooseGooglePersonal(user);
    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'abcd.apps.example');
    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
    const published = screen.getByRole('checkbox', { name: PUBLISHED });

    await user.click(published);

    expect(
      screen.queryByText('Falta. Publica el cliente en la consola y confírmalo aquí.'),
    ).toBeNull();
    expect(published).not.toHaveAttribute('aria-invalid', 'true');
  });

  it('drops the mark of the storage as soon as she picks one', async () => {
    const { user } = arrange();
    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
    expect(screen.getByText('Elige tu almacenamiento.')).toBeVisible();

    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));

    expect(screen.queryByText('Elige tu almacenamiento.')).toBeNull();
    expect(screen.getByRole('radiogroup', { name: 'Tu almacenamiento' })).not.toHaveAttribute(
      'aria-invalid',
      'true',
    );
  });

  it('drops a mark as soon as she gives the fact', async () => {
    const { user } = arrange();
    await chooseOneDrive(user);
    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'a');

    expect(screen.queryByText('Falta. Pega el ID que da la consola.')).toBeNull();
  });

  it(
    'reads a guide that failed to arrive again, and sends no check until she confirms it',
    WALK,
    async () => {
      const api = new QueuedApi().queue(GUIDE, {
        outcome: CallOutcome.CoreUnavailable,
      });
      api.answer(GUIDE, { outcome: CallOutcome.Done, answer: [...GOOGLE_GUIDE] });
      const { user } = arrange(api);
      await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
      await user.click(screen.getByRole('radio', { name: 'Personal' }));
      expect(await screen.findByRole('alert')).toHaveTextContent('PACHA todavía no responde');
      await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), 'abcd.apps.example');
      await user.type(screen.getByLabelText('Secreto nuevo del cliente'), GOOGLE_SECRET);

      await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

      expect(await screen.findByRole('checkbox', { name: PUBLISHED })).toBeVisible();
      expect(callsTo(api, GUIDE)).toHaveLength(2);
      expect(callsTo(api, CHECK)).toHaveLength(0);
    },
  );

  it('reads the clients of a Workspace account again when their list failed to arrive', async () => {
    const api = new QueuedApi().queue(AUDIENCE_LIST, { outcome: CallOutcome.CoreUnavailable });
    const { user } = arrange(api);
    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    await user.click(screen.getByRole('radio', { name: WORKSPACE }));
    await screen.findByRole('alert');

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

    expect(
      await screen.findByRole('radiogroup', { name: '¿Qué cliente crea la guía?' }),
    ).toBeVisible();
    expect(callsTo(api, AUDIENCE_LIST)).toHaveLength(2);
    expect(callsTo(api, CHECK)).toHaveLength(0);
  });
});

describe('the line on the new expiry', () => {
  it('counts the whole months from today to the day she gave, as the Figma does', async () => {
    const { user } = arrange();
    await chooseOneDrive(user);

    await user.type(screen.getByLabelText('Vence el secreto nuevo'), '2030-10-02');

    expect(screen.getByText('El secreto nuevo vence el 2 oct 2030, en 24 meses.')).toBeVisible();
  });

  it('shows no line until she gives a day', async () => {
    const { user } = arrange();
    await chooseOneDrive(user);

    expect(screen.queryByText(/El secreto nuevo vence/u)).toBeNull();
  });

  it('shows no day and no line for Google, which gives its secret none', async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);
    await chooseGooglePersonal(user);

    expect(screen.queryByLabelText('Vence el secreto nuevo')).toBeNull();
    expect(screen.queryByText(/El secreto nuevo vence/u)).toBeNull();
  });
});

describe('the replacement', () => {
  it(
    'checks the client, sends the command with the same client and reads the new code, in order',
    WALK,
    async () => {
      const { api, user } = arrange();

      await replaceOnOneDrive(user);
      await screen.findByText(NEW_JOIN_CODE);

      expect(paths(api)).toEqual([GUIDE, CHECK, REPLACE, CODE]);
      const client = {
        client_id: CLIENT_ID,
        secret: 'secreto-nuevo',
        secret_expiry: '2030-10-02',
        audience: null,
        published_confirmed: true,
      };
      expect(callsTo(api, CHECK)[0]?.input).toEqual({ storage: 'OneDrive', client });
      expect(callsTo(api, REPLACE)[0]?.input).toEqual({ coordinator: COORDINATOR, client });
      expect(callsTo(api, CODE)[0]?.input).toEqual({ coordinator: COORDINATOR });
    },
  );

  it(
    'sends the secret of a Google client without its spaces and with no day, with its audience',
    WALK,
    async () => {
      const api = replaceClientApi().answer(GUIDE, {
        outcome: CallOutcome.Done,
        answer: [...GOOGLE_GUIDE],
      });
      const { user } = arrange(api);
      await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
      await user.click(screen.getByRole('radio', { name: WORKSPACE }));
      await user.click(await screen.findByRole('radio', { name: /^Externo/u }));
      await screen.findByRole('checkbox', { name: PUBLISHED });
      await user.click(screen.getByRole('checkbox', { name: PUBLISHED }));
      await user.type(
        screen.getByRole('textbox', { name: 'ID del cliente' }),
        '  abcd.apps.example  ',
      );
      await user.type(screen.getByLabelText('Secreto nuevo del cliente'), `  ${GOOGLE_SECRET} `);

      await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
      await screen.findByText(NEW_JOIN_CODE);

      const client = {
        client_id: 'abcd.apps.example',
        secret: GOOGLE_SECRET,
        secret_expiry: null,
        audience: 'External',
        published_confirmed: true,
      };
      expect(callsTo(api, CHECK)[0]?.input).toEqual({ storage: 'GoogleDrive', client });
      expect(callsTo(api, REPLACE)[0]?.input).toEqual({ coordinator: COORDINATOR, client });
    },
  );

  it('sends no secret and no day when she leaves both empty for OneDrive', WALK, async () => {
    const { api, user } = arrange();
    await chooseOneDrive(user);
    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), CLIENT_ID);

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
    await screen.findByText(NEW_JOIN_CODE);

    expect(callsTo(api, REPLACE)[0]?.input).toMatchObject({
      client: { secret: null, secret_expiry: null },
    });
  });

  it('empties the secret and its day when she picks another storage', WALK, async () => {
    const { user } = arrange();
    await chooseOneDrive(user, 'Personal');
    await pasteTheSecret(user);

    await user.click(screen.getByRole('radio', { name: 'Google Drive' }));
    expect(screen.getByLabelText('Secreto nuevo del cliente')).toHaveValue('');
    await user.click(screen.getByRole('radio', { name: 'OneDrive' }));

    expect(screen.getByLabelText('Secreto nuevo del cliente')).toHaveValue('');
    expect(screen.getByLabelText('Vence el secreto nuevo')).toHaveValue('');
  });

  it('keeps the secret when she picks another kind of account', WALK, async () => {
    const { user } = arrange();
    await chooseOneDrive(user, 'Personal');
    await pasteTheSecret(user);

    await user.click(screen.getByRole('radio', { name: MICROSOFT_ORGANISATION }));

    expect(screen.getByLabelText('Secreto nuevo del cliente')).toHaveValue('secreto-nuevo');
    expect(screen.getByLabelText('Vence el secreto nuevo')).toHaveValue('2030-10-02');
  });

  it(
    'shows the block that the frame draws, with the code, «Copiar el código» and the closing text',
    WALK,
    async () => {
      const { user } = arrange();

      await replaceOnOneDrive(user);

      const block = await screen.findByRole('group', {
        name: `${SIGNED_LEAD} Este es el nuevo código para unirse:`,
      });
      expect(within(block).getByText(NEW_JOIN_CODE)).toBeVisible();
      expect(within(block).getByRole('button', { name: 'Copiar el código' })).toBeVisible();
      expect(
        within(block).getByText(
          /Si el cliente conserva su identificador, nadie vuelve a entrar\./u,
        ),
      ).toBeVisible();
      expect(
        within(block).getByText(
          /Si tiene otro identificador, cada persona entra de nuevo en su próximo inicio\./u,
        ),
      ).toBeVisible();
      expect(
        within(block).getByText(
          /Si la computadora de alguien ya fue rechazada, pega el código nuevo\./u,
        ),
      ).toBeVisible();
      expect(within(block).queryByText(/secreto anterior/u)).toBeNull();
    },
  );

  it('says on Google Drive that the old secret works until she disables it', WALK, async () => {
    const api = replaceClientApi().answer(GUIDE, {
      outcome: CallOutcome.Done,
      answer: [...GOOGLE_GUIDE],
    });
    const { user } = arrange(api);
    await chooseGooglePersonal(user);
    await user.click(screen.getByRole('checkbox', { name: PUBLISHED }));
    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), CLIENT_ID);
    await user.type(screen.getByLabelText('Secreto nuevo del cliente'), GOOGLE_SECRET);

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
    const block = await screen.findByRole('group', { name: /^PACHA firmó el registro/u });

    expect(
      within(block).getByText(
        /Si el cliente conserva su identificador, nadie vuelve a entrar mientras el secreto anterior siga activo en la consola\. Cuando lo desactives, cada persona entra otra vez con el código nuevo\./u,
      ),
    ).toBeVisible();
    expect(within(block).queryByText(/nadie vuelve a entrar\./u)).toBeNull();
  });

  it(
    'puts the focus on the block, offers no second «Reemplazar» and locks the form',
    WALK,
    async () => {
      const { user } = arrange();

      await replaceOnOneDrive(user);
      const block = await screen.findByRole('group', { name: /^PACHA firmó el registro/u });

      expect(block).toHaveFocus();
      expect(screen.queryByRole('button', { name: REPLACE_BUTTON })).toBeNull();
      expect(screen.getByRole('button', { name: 'Volver' })).toBeVisible();
      expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toBeDisabled();
      expect(screen.getByRole('radio', { name: 'Google Drive' })).toBeDisabled();
    },
  );

  it('copies the new join code and says so', WALK, async () => {
    const { user } = arrange();
    await replaceOnOneDrive(user);
    await user.click(await screen.findByRole('button', { name: 'Copiar el código' }));

    await expect(navigator.clipboard.readText()).resolves.toBe(NEW_JOIN_CODE);
    expect(
      await within(screen.getByRole('region', { name: 'Avisos breves (F8)' })).findByText(
        'Código copiado.',
      ),
    ).toBeInTheDocument();
  });

  it('asks her to copy the code by hand when the system refuses the copy', WALK, async () => {
    const { user } = arrange();
    await replaceOnOneDrive(user);
    await screen.findByRole('button', { name: 'Copiar el código' });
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

  it(
    'locks the form while the check runs, so the client cannot change under it',
    WALK,
    async () => {
      let release: () => void = () => undefined;
      const held = new Promise<void>((resolve) => {
        release = resolve;
      });
      const fake = replaceClientApi();
      const api: RecordingApi = {
        get calls() {
          return fake.calls;
        },
        call: async (path, input) => {
          const answered = fake.call(path, input);
          if (path === CHECK) {
            await held;
          }
          return answered;
        },
        onListChanged: (listener) => fake.onListChanged(listener),
      };
      const { user } = arrange(api);
      await chooseOneDrive(user);
      await pasteTheSecret(user);

      await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));

      expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toBeDisabled();
      await act(async () => {
        release();
        await held;
      });
      await screen.findByText(NEW_JOIN_CODE);
    },
  );

  it('leaves for the start screen with «Volver»', async () => {
    const { user, onLeave } = arrange();

    await user.click(screen.getByRole('button', { name: 'Volver' }));

    expect(onLeave).toHaveBeenCalledTimes(1);
  });
});

describe('a check that finds problems (E11)', WALK, () => {
  const PROBLEMS = {
    outcome: CallOutcome.Done,
    answer: {
      problems: ['ClientNotPublished' as const],
      page_to_open: 'https://console.cloud.google.com/apis/credentials/consent',
    },
  };

  it('lists them, links the console page and sends no command', async () => {
    const api = replaceClientApi().answer(CHECK, PROBLEMS);
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    expect(await screen.findByText('El cliente no está publicado.')).toBeVisible();
    expect(screen.getByRole('link', { name: 'Abrir esa página de la consola' })).toHaveAttribute(
      'href',
      'https://console.cloud.google.com/apis/credentials/consent',
    );
    expect(screen.getByText('No se guarda nada hasta que pase la comprobación.')).toBeVisible();
    expect(paths(api)).toEqual([GUIDE, CHECK]);
    expect(screen.getByRole('button', { name: REPLACE_BUTTON })).toBeVisible();
  });

  it('keeps the pasted client, drops the problems on an edit and checks the edited client again', async () => {
    const api = new QueuedApi().queue(CHECK, PROBLEMS);
    const { user } = arrange(api);
    await replaceOnOneDrive(user);
    await screen.findByText('El cliente no está publicado.');
    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toHaveValue(CLIENT_ID);

    await user.type(screen.getByRole('textbox', { name: 'ID del cliente' }), '-2');

    expect(screen.queryByText('El cliente no está publicado.')).toBeNull();
    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
    await screen.findByText(NEW_JOIN_CODE);
    const sent = callsTo(api, CHECK).map((call) => call.input);
    expect(sent).toHaveLength(2);
    expect(sent[1]).toMatchObject({ client: { client_id: `${CLIENT_ID}-2` } });
    expect(callsTo(api, REPLACE)[0]?.input).toMatchObject({
      client: { client_id: `${CLIENT_ID}-2` },
    });
  });

  it.each([['Secreto nuevo del cliente'], ['Vence el secreto nuevo']])(
    'drops the problems when she edits the field «%s»',
    async (label) => {
      const api = new QueuedApi().queue(CHECK, PROBLEMS);
      const { user } = arrange(api);
      await replaceOnOneDrive(user);
      await screen.findByText('El cliente no está publicado.');

      await user.clear(screen.getByLabelText(label));

      expect(screen.queryByText('El cliente no está publicado.')).toBeNull();
      expect(screen.queryByRole('link', { name: 'Abrir esa página de la consola' })).toBeNull();
    },
  );

  it('shows a problem without a console page and no link', async () => {
    const api = replaceClientApi().answer(CHECK, {
      outcome: CallOutcome.Done,
      answer: { problems: ['ProgramInterfaceNotSwitchedOn'], page_to_open: null },
    });
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    expect(
      await screen.findByText(/La interfaz de Drive para programas no está activada/u),
    ).toBeVisible();
    expect(screen.queryByRole('link', { name: 'Abrir esa página de la consola' })).toBeNull();
    expect(callsTo(api, REPLACE)).toHaveLength(0);
  });
});

describe('a join code that cannot be read after the replacement', WALK, () => {
  const CODE_FAILS = { outcome: CallOutcome.CoreUnavailable } as const;

  it('says the record is signed, offers to read the code again and never says nothing was recorded', async () => {
    const api = new QueuedApi().queue(CODE, CODE_FAILS);
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    const block = await screen.findByRole('group', {
      name: `${SIGNED_LEAD} PACHA no pudo leer el código nuevo para unirse.`,
    });
    expect(within(block).getByRole('button', { name: 'Leer el código otra vez' })).toBeVisible();
    expect(screen.queryByText(/No se guardó nada/u)).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.queryByRole('button', { name: REPLACE_BUTTON })).toBeNull();
  });

  it('sends the command once, however often she reads the code again', async () => {
    const api = new QueuedApi().queue(CODE, CODE_FAILS, CODE_FAILS);
    const { user } = arrange(api);
    await replaceOnOneDrive(user);

    await user.click(await screen.findByRole('button', { name: 'Leer el código otra vez' }));
    await user.click(await screen.findByRole('button', { name: 'Leer el código otra vez' }));
    expect(await screen.findByText(NEW_JOIN_CODE)).toBeVisible();

    expect(callsTo(api, REPLACE)).toHaveLength(1);
    expect(callsTo(api, CHECK)).toHaveLength(1);
    expect(callsTo(api, CODE)).toHaveLength(3);
    expect(callsTo(api, CODE).map((call) => call.input)).toEqual([
      { coordinator: COORDINATOR },
      { coordinator: COORDINATOR },
      { coordinator: COORDINATOR },
    ]);
  });

  it('treats a refused read of the code, a 503 of the store included, as a read that failed', async () => {
    const api = new QueuedApi().queue(CODE, {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    });
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    expect(await screen.findByRole('button', { name: 'Leer el código otra vez' })).toBeVisible();
    expect(screen.queryByText(/No se pudo llegar|No se puede llegar/u)).toBeNull();
  });

  it('treats an empty code as a read that failed', async () => {
    const api = replaceClientApi().answer(CODE, { outcome: CallOutcome.Done, answer: '' });
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    expect(await screen.findByRole('button', { name: 'Leer el código otra vez' })).toBeVisible();
  });

  it('puts the focus on the block again once the code is read', async () => {
    const api = new QueuedApi().queue(CODE, CODE_FAILS);
    const { user } = arrange(api);
    await replaceOnOneDrive(user);
    await user.click(await screen.findByRole('button', { name: 'Leer el código otra vez' }));

    const block = await screen.findByRole('group', {
      name: /Este es el nuevo código para unirse/u,
    });

    expect(block).toHaveFocus();
  });
});

describe('a cloud store that does not answer (B1)', WALK, () => {
  const UNAVAILABLE = {
    outcome: CallOutcome.Refused,
    refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
  } as const;

  it('says so and that nothing was recorded when the command meets it', async () => {
    const api = new QueuedApi().queue(REPLACE, UNAVAILABLE);
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se puede llegar a OneDrive. No se guardó nada.',
    );
    expect(callsTo(api, CODE)).toHaveLength(0);
    expect(screen.getByRole('button', { name: REPLACE_BUTTON })).toBeEnabled();
    expect(screen.getByRole('textbox', { name: 'ID del cliente' })).toBeEnabled();
  });

  it('says so when the check meets it, and sends no command', async () => {
    const api = new QueuedApi().queue(CHECK, UNAVAILABLE);
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    expect(await screen.findByRole('alert')).toHaveTextContent('No se puede llegar a OneDrive.');
    expect(callsTo(api, REPLACE)).toHaveLength(0);
  });

  it('checks the client again before it sends the command on a second try', async () => {
    const api = new QueuedApi().queue(REPLACE, UNAVAILABLE);
    const { user } = arrange(api);
    await replaceOnOneDrive(user);
    await screen.findByRole('alert');

    await user.click(screen.getByRole('button', { name: REPLACE_BUTTON }));
    await screen.findByText(NEW_JOIN_CODE);

    expect(paths(api)).toEqual([GUIDE, CHECK, REPLACE, CHECK, REPLACE, CODE]);
    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('other refusals', WALK, () => {
  it('says that PACHA could not do it and kept nothing when the role refuses the command', async () => {
    const api = new QueuedApi().queue(REPLACE, {
      outcome: CallOutcome.Refused,
      refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
    });
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo hacerlo. No se guardó nada.',
    );
    expect(callsTo(api, CODE)).toHaveLength(0);
  });

  it('says that PACHA could not do it, and names no store, when the secure store refuses', async () => {
    const api = new QueuedApi().queue(REPLACE, {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'SecureStoreUnavailable' } },
    });
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('PACHA no pudo hacerlo. No se guardó nada.');
    expect(alert).not.toHaveTextContent('No se puede llegar');
    expect(callsTo(api, CODE)).toHaveLength(0);
  });

  it('says that the core does not answer, without claiming that nothing was recorded', async () => {
    const api = new QueuedApi().queue(CHECK, { outcome: CallOutcome.CoreUnavailable });
    const { user } = arrange(api);

    await replaceOnOneDrive(user);

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('PACHA todavía no responde en esta computadora.');
    expect(alert).not.toHaveTextContent('No se guardó nada');
  });
});

describe('a window without a person', () => {
  it('says that PACHA does not know who she is, and offers no act on the client', () => {
    const { api } = arrange(replaceClientApi(), null);

    expect(heading('Reemplazar el cliente de la organización')).toBeVisible();
    expect(screen.getByRole('heading', { level: 2, name: 'Falta saber quién eres' })).toBeVisible();
    expect(screen.getByText(/no puede reemplazar el cliente/u)).toBeVisible();
    expect(screen.queryByRole('button', { name: REPLACE_BUTTON })).toBeNull();
    expect(screen.queryByRole('radio')).toBeNull();
    expect(screen.queryByRole('textbox')).toBeNull();
    expect(api.calls).toEqual([]);
  });

  it('still lets her leave', async () => {
    const { user, onLeave } = arrange(replaceClientApi(), null);

    await user.click(screen.getByRole('button', { name: 'Volver' }));

    expect(onLeave).toHaveBeenCalledTimes(1);
  });
});
