import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider, type PersonId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { COMMITMENT_STEP } from './commitment.ts';
import { COMMITMENT, foundingApi, FOUNDER, SHARED_DRIVE, SUMMARY } from './founding.fixtures.ts';
import { ReadyStep } from './ReadyStep.tsx';
import { CHECKLIST_STEPS, COMMITMENT_TEXTS } from './texts.ts';

const WRITE = '/synchronisation/write_confidentiality_commitment';

const FIRST = CHECKLIST_STEPS[COMMITMENT_STEP] ?? '';

function arrange(
  api: FakeLocalApi = foundingApi(),
  person: PersonId | null = FOUNDER,
): { readonly api: FakeLocalApi; readonly user: UserEvent } {
  const element: ReactNode = (
    <LocalApiProvider api={api}>
      <CurrentPersonProvider person={person ?? undefined}>
        <ReadyStep
          summary={SUMMARY}
          storage="GoogleDrive"
          placeName={SHARED_DRIVE.name}
          founderName="Valeria Montes"
          onCopyCode={vi.fn()}
          onGoHome={vi.fn()}
        />
      </CurrentPersonProvider>
    </LocalApiProvider>
  );
  render(element);
  return { api, user: userEvent.setup({ delay: null }) };
}

const checklist = (): HTMLElement => screen.getByRole('list', { name: /Lo que falta/u });
// The steps still pending; each row ends with its state for a screen reader, as «, pendiente».
const pending = (): HTMLElement[] => screen.getAllByText(/, pendiente$/u);
const openStep = (): HTMLElement => screen.getByRole('button', { name: `${FIRST}, pendiente` });

function step(name: string): HTMLElement {
  const found = within(checklist())
    .getAllByRole('listitem')
    .find((item) => item.textContent.startsWith(name));
  if (found === undefined) {
    throw new Error(`The checklist holds no step «${name}».`);
  }
  return found;
}

async function saveTheCommitment(user: UserEvent): Promise<void> {
  await user.click(openStep());
  await user.type(screen.getByRole('textbox', { name: COMMITMENT_TEXTS.field }), COMMITMENT);
  await user.click(screen.getByRole('button', { name: COMMITMENT_TEXTS.save }));
}

describe('ReadyStep, the recovery code on paper (UC-46 main.4)', () => {
  it('opens the print dialog on request, and no sentence claims a print', async () => {
    const print = vi.spyOn(window, 'print').mockImplementation(() => undefined);
    const { user } = arrange();

    expect(print).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Imprimir el código' }));

    expect(print).toHaveBeenCalledOnce();
    expect(
      screen.getByText(/Imprime su código de recuperación y guárdalo en papel\./u),
    ).toBeVisible();
    expect(screen.queryByText(/la imprimió/u)).toBeNull();
    print.mockRestore();
  });

  it('offers no print once the core has given the code', () => {
    render(
      <LocalApiProvider api={foundingApi()}>
        <ReadyStep
          summary={{ ...SUMMARY, recovery_code: '' }}
          storage="GoogleDrive"
          placeName={SHARED_DRIVE.name}
          founderName="Valeria Montes"
          onCopyCode={vi.fn()}
          onGoHome={vi.fn()}
        />
      </LocalApiProvider>,
    );

    expect(screen.queryByRole('button', { name: 'Imprimir el código' })).toBeNull();
  });
});

describe('ReadyStep, what the storage says of «editores pueden compartir» (UC-46 main.4)', () => {
  const GOOGLE_NOTICE =
    'Google no permite apagar «editores pueden compartir» en las carpetas de una unidad compartida: se aplican los ajustes de «Fauna», y la comprobación de acceso avisa de cualquier acceso extra.';
  const ONE_DRIVE_NOTICE =
    'PACHA no puede apagar «editores pueden compartir» en OneDrive: se aplican los ajustes de «Fauna», y la comprobación de acceso avisa de cualquier acceso extra.';
  const NETWORK_NOTICE =
    'PACHA no puede apagar «editores pueden compartir» en la unidad de red: se aplican los ajustes de «Fauna», y la comprobación de acceso avisa de cualquier acceso extra.';
  const ON_NOTICE =
    '«Editores pueden compartir» está activado en las carpetas de la organización: quien puede editarlas puede compartirlas con cualquier persona. Desactívalo en los ajustes de compartir de cada carpeta.';

  it.each([
    ['GoogleDrive', 'NotAllowed', GOOGLE_NOTICE],
    ['OneDrive', 'NotAllowed', ONE_DRIVE_NOTICE],
    ['NetworkDrive', 'NotAllowed', NETWORK_NOTICE],
    ['GoogleDrive', 'On', ON_NOTICE],
    ['GoogleDrive', 'Off', undefined],
  ] as const)('on %s, where the setting is %s', (storage, sharing, notice) => {
    render(
      <LocalApiProvider api={foundingApi()}>
        <ReadyStep
          summary={{ ...SUMMARY, sharing_lock: sharing }}
          storage={storage}
          placeName="Fauna"
          founderName="Valeria Montes"
          onCopyCode={vi.fn()}
          onGoHome={vi.fn()}
        />
      </LocalApiProvider>,
    );

    const shown = screen.queryAllByText(/editores pueden compartir/iu);
    expect(shown.map((element) => element.textContent)).toEqual(
      notice === undefined ? [] : [notice],
    );
  });
});

describe('ReadyStep, the checklist of the ready organisation', () => {
  it('offers the commitment as a button, and keeps the six other steps as plain text', () => {
    arrange();

    expect(within(checklist()).getAllByRole('button')).toEqual([openStep()]);
    expect(within(checklist()).getAllByRole('listitem')).toHaveLength(7);
    expect(step('Invitar personas')).toHaveTextContent('Invitar personas, pendiente');
  });

  it('opens the dialog from the first step, with every step still pending', async () => {
    const { user } = arrange();

    await user.click(openStep());

    expect(screen.getByRole('dialog', { name: COMMITMENT_TEXTS.title })).toBeVisible();
    expect(pending()).toHaveLength(7);
  });

  it('marks the step once the core saved the commitment for the founder, and no other', async () => {
    const { api, user } = arrange();

    await saveTheCommitment(user);

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
    expect(api.calls.filter((call) => call.path === WRITE)).toEqual([
      { path: WRITE, input: { coordinator: FOUNDER, text: COMMITMENT } },
    ]);
    expect(step(FIRST)).toHaveTextContent(`${FIRST}, hecho`);
    expect(step(FIRST)).toHaveClass('founding__item--marked');
    expect(pending()).toHaveLength(6);
    expect(step('Invitar personas')).not.toHaveClass('founding__item--marked');
  });

  it('gives the focus back to the step, so that the keyboard stays where it was', async () => {
    const { user } = arrange();

    await saveTheCommitment(user);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: `${FIRST}, hecho` })).toHaveFocus();
    });
  });

  it('leaves the step pending when the founder cancels', async () => {
    const { api, user } = arrange();

    await user.click(openStep());
    await user.click(screen.getByRole('button', { name: COMMITMENT_TEXTS.cancel }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(openStep()).toBeVisible();
    expect(api.calls).toEqual([]);
  });

  it('leaves the step pending, and the dialog open with its reason, when the core refuses', async () => {
    const api = foundingApi().answer(WRITE, {
      outcome: CallOutcome.Refused,
      refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
    });
    const { user } = arrange(api);

    await saveTheCommitment(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(COMMITMENT_TEXTS.failure.role);
    expect(screen.getByRole('dialog')).toBeVisible();
    expect(pending()).toHaveLength(7);
  });

  it('says that a second text replaces the first, once the step is marked', async () => {
    const { user } = arrange();

    await saveTheCommitment(user);
    await user.click(await screen.findByRole('button', { name: `${FIRST}, hecho` }));

    expect(screen.getByText(COMMITMENT_TEXTS.rewriteDescription)).toBeVisible();
  });

  it('does not say that a text is saved before the founder saves one', async () => {
    const { user } = arrange();

    await user.click(openStep());

    expect(screen.queryByText(COMMITMENT_TEXTS.rewriteDescription)).not.toBeInTheDocument();
  });

  it('writes for the person that the window names, and says so when it names nobody', async () => {
    const { api, user } = arrange(foundingApi(), null);

    await saveTheCommitment(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(COMMITMENT_TEXTS.failure.noPerson);
    expect(api.calls).toEqual([]);
    expect(pending()).toHaveLength(7);
  });

  it('saves once the window names the person, when the founder pressed the action a moment too soon', async () => {
    const api = foundingApi();
    const user = userEvent.setup({ delay: null });
    const screenWith = (person: PersonId | undefined): ReactNode => (
      <LocalApiProvider api={api}>
        <CurrentPersonProvider person={person}>
          <ReadyStep
            summary={SUMMARY}
            storage="GoogleDrive"
            placeName={SHARED_DRIVE.name}
            founderName="Valeria Montes"
            onCopyCode={vi.fn()}
            onGoHome={vi.fn()}
          />
        </CurrentPersonProvider>
      </LocalApiProvider>
    );
    const { rerender } = render(screenWith(undefined));

    await saveTheCommitment(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(COMMITMENT_TEXTS.failure.noPerson);
    rerender(screenWith(FOUNDER));
    await user.click(screen.getByRole('button', { name: COMMITMENT_TEXTS.save }));

    expect(await screen.findByRole('button', { name: `${FIRST}, hecho` })).toBeVisible();
    expect(api.calls.map((call) => call.input)).toEqual([
      { coordinator: FOUNDER, text: COMMITMENT },
    ]);
  });

  it('shows a step that the core marked as done, and then says that a new text replaces it', async () => {
    const marked = {
      ...SUMMARY,
      checklist: SUMMARY.checklist.map((item) => ({
        ...item,
        marked: item.step === COMMITMENT_STEP,
      })),
    };
    render(
      <LocalApiProvider api={foundingApi()}>
        <ReadyStep
          summary={marked}
          storage="GoogleDrive"
          placeName="Fauna"
          founderName="Valeria Montes"
          onCopyCode={vi.fn()}
          onGoHome={vi.fn()}
        />
      </LocalApiProvider>,
    );

    await userEvent
      .setup({ delay: null })
      .click(screen.getByRole('button', { name: `${FIRST}, hecho` }));

    expect(screen.getByText(COMMITMENT_TEXTS.rewriteDescription)).toBeVisible();
  });

  it('keeps the commitment pending when the core marked another step only', async () => {
    const other = {
      ...SUMMARY,
      checklist: SUMMARY.checklist.map((item) => ({
        ...item,
        marked: item.step === 'InvitePeople',
      })),
    };
    render(
      <LocalApiProvider api={foundingApi()}>
        <ReadyStep
          summary={other}
          storage="GoogleDrive"
          placeName="Fauna"
          founderName="Valeria Montes"
          onCopyCode={vi.fn()}
          onGoHome={vi.fn()}
        />
      </LocalApiProvider>,
    );

    await userEvent
      .setup({ delay: null })
      .click(screen.getByRole('button', { name: `${FIRST}, pendiente` }));

    expect(screen.getByText(COMMITMENT_TEXTS.description)).toBeVisible();
    expect(screen.queryByText(COMMITMENT_TEXTS.rewriteDescription)).not.toBeInTheDocument();
  });
});
