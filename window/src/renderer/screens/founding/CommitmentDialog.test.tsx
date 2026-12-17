import { render, screen, waitFor } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { type ReactNode, useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { FakeLocalApi, type RecordedCall } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { ShellList } from '../../../shared/api/shell-lists.ts';
import { CommitmentDialog } from './CommitmentDialog.tsx';
import { COMMITMENT, FOUNDER } from './founding.fixtures.ts';
import { COMMITMENT_TEXTS } from './texts.ts';

const WRITE = '/synchronisation/write_confidentiality_commitment';

type Write = OperationResult<typeof WRITE>;

const SAVED: Write = { outcome: CallOutcome.Done, answer: undefined };
const REFUSED_BY_ROLE: Write = {
  outcome: CallOutcome.Refused,
  refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
};

// A fake core that holds the answer of the command until the test releases it, so a test sees
// the dialog while the core saves.
class HeldWrite implements LocalApi {
  readonly #fake = new FakeLocalApi();
  readonly #held: (() => void)[] = [];
  readonly #answer: Write;

  constructor(answer: Write) {
    this.#answer = answer;
  }

  get calls(): readonly RecordedCall[] {
    return this.#fake.calls;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    this.#fake.answer(WRITE, this.#answer);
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

  release(): void {
    this.#held.shift()?.();
  }
}

function core(answer: Write = SAVED): FakeLocalApi {
  return new FakeLocalApi().answer(WRITE, answer);
}

interface Arranged {
  readonly user: UserEvent;
  readonly onSaved: () => void;
  readonly onClose: () => void;
}

function arrange(
  api: LocalApi,
  options: { readonly person?: typeof FOUNDER | undefined; readonly saved?: boolean } = {},
): Arranged {
  const onSaved = vi.fn<() => void>();
  const onClose = vi.fn<() => void>();
  const person = 'person' in options ? options.person : FOUNDER;
  render(
    <LocalApiProvider api={api}>
      <CommitmentDialog
        person={person}
        saved={options.saved ?? false}
        onSaved={onSaved}
        onClose={onClose}
      />
    </LocalApiProvider>,
  );
  return { user: userEvent.setup({ delay: null }), onSaved, onClose };
}

const field = (): HTMLElement => screen.getByRole('textbox', { name: COMMITMENT_TEXTS.field });
const saveButton = (): HTMLElement => screen.getByRole('button', { name: COMMITMENT_TEXTS.save });

async function write(user: UserEvent, text: string): Promise<void> {
  await user.type(field(), text);
}

describe('CommitmentDialog, an empty text', () => {
  it('names the act, puts the focus in the field and keeps the action off', () => {
    arrange(core());

    expect(screen.getByRole('dialog', { name: COMMITMENT_TEXTS.title })).toBeVisible();
    expect(field()).toHaveFocus();
    expect(saveButton()).toBeDisabled();
  });

  it('keeps the action off for white space alone, so that nothing reaches the core', async () => {
    const api = core();
    const { user } = arrange(api);

    await write(user, ' \n ');
    await user.click(saveButton());

    expect(saveButton()).toBeDisabled();
    expect(api.calls).toEqual([]);
  });

  it('turns the action on with the first character that is not white space', async () => {
    const { user } = arrange(core());

    await write(user, 'a');

    expect(saveButton()).toBeEnabled();
  });
});

describe('CommitmentDialog, a save', () => {
  it('writes the text for the person without the white space around it, and tells the screen', async () => {
    const api = core();
    const { user, onSaved, onClose } = arrange(api);

    await write(user, `  ${COMMITMENT}  `);
    await user.click(saveButton());

    await waitFor(() => {
      expect(onSaved).toHaveBeenCalledTimes(1);
    });
    expect(api.calls).toEqual([{ path: WRITE, input: { coordinator: FOUNDER, text: COMMITMENT } }]);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('saves with the keyboard alone: Tab from the field to the action, then Enter', async () => {
    const api = core();
    const { user, onSaved } = arrange(api);

    await write(user, COMMITMENT);
    await user.tab();
    expect(screen.getByRole('button', { name: COMMITMENT_TEXTS.cancel })).toHaveFocus();
    await user.tab();
    expect(saveButton()).toHaveFocus();
    await user.keyboard('{Enter}');

    await waitFor(() => {
      expect(onSaved).toHaveBeenCalledTimes(1);
    });
    expect(api.calls).toHaveLength(1);
  });

  it('sends the command once when the founder presses the action twice while it runs', async () => {
    const api = new HeldWrite(SAVED);
    const { user, onSaved } = arrange(api);

    await write(user, COMMITMENT);
    await user.click(saveButton());
    await user.click(saveButton());
    api.release();

    await waitFor(() => {
      expect(onSaved).toHaveBeenCalledTimes(1);
    });
    expect(api.calls).toHaveLength(1);
  });

  it('says that a text already saved is replaced for the people who register afterwards', () => {
    arrange(core(), { saved: true });

    expect(screen.getByText(COMMITMENT_TEXTS.rewriteDescription)).toBeVisible();
    expect(screen.queryByText(COMMITMENT_TEXTS.description)).not.toBeInTheDocument();
  });

  it('says that the founder accepts the commitment by saving it, before any text is saved', () => {
    arrange(core());

    expect(screen.getByText(COMMITMENT_TEXTS.description)).toBeVisible();
    expect(screen.queryByText(COMMITMENT_TEXTS.rewriteDescription)).not.toBeInTheDocument();
  });
});

describe('CommitmentDialog, a refusal', () => {
  it('shows the reason inside the dialog, keeps her text and the dialog open, and tells nobody', async () => {
    const api = core(REFUSED_BY_ROLE);
    const { user, onSaved, onClose } = arrange(api);

    await write(user, COMMITMENT);
    await user.click(saveButton());

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(COMMITMENT_TEXTS.failure.role);
    expect(screen.getByRole('dialog')).toContainElement(alert);
    expect(field()).toHaveValue(COMMITMENT);
    expect(saveButton()).toBeEnabled();
    expect(onSaved).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('words a core that does not answer, and lets her save again once it does', async () => {
    const api = new FakeLocalApi();
    const { user, onSaved } = arrange(api);

    await write(user, COMMITMENT);
    await user.click(saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent(COMMITMENT_TEXTS.failure.noCore);

    api.answer(WRITE, SAVED);
    await user.click(saveButton());

    await waitFor(() => {
      expect(onSaved).toHaveBeenCalledTimes(1);
    });
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(api.calls).toHaveLength(2);
  });

  it('drops the reason when she saves again, so that an old reason never stays beside a new try', async () => {
    const api = new HeldWrite(REFUSED_BY_ROLE);
    const { user } = arrange(api);

    await write(user, COMMITMENT);
    await user.click(saveButton());
    api.release();
    await screen.findByRole('alert');
    await user.click(saveButton());

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    api.release();
    expect(await screen.findByRole('alert')).toBeVisible();
  });

  it('says that the core does not know her yet, and sends nothing, when no person is named', async () => {
    const api = core();
    const { user, onSaved } = arrange(api, { person: undefined });

    await write(user, COMMITMENT);
    await user.click(saveButton());

    expect(await screen.findByRole('alert')).toHaveTextContent(COMMITMENT_TEXTS.failure.noPerson);
    expect(api.calls).toEqual([]);
    expect(onSaved).not.toHaveBeenCalled();
  });
});

describe('CommitmentDialog, closing', () => {
  it.each([
    [
      'Cancel',
      (user: UserEvent) =>
        user.click(screen.getByRole('button', { name: COMMITMENT_TEXTS.cancel })),
    ],
    [
      'the close button',
      (user: UserEvent) => user.click(screen.getByRole('button', { name: COMMITMENT_TEXTS.close })),
    ],
    ['Escape', (user: UserEvent) => user.keyboard('{Escape}')],
  ])('closes with %s when nothing runs', async (_way, close) => {
    const { user, onClose } = arrange(core());

    await close(user);

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('stays open while the core saves, so that a refusal reaches her', async () => {
    const api = new HeldWrite(REFUSED_BY_ROLE);
    const { user, onClose } = arrange(api);

    await write(user, COMMITMENT);
    await user.click(saveButton());
    await user.keyboard('{Escape}');
    await user.click(screen.getByRole('button', { name: COMMITMENT_TEXTS.close }));

    expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: COMMITMENT_TEXTS.cancel })).toBeDisabled();
    expect(screen.getByRole('button', { name: COMMITMENT_TEXTS.close })).toBeDisabled();
    api.release();
    expect(await screen.findByRole('alert')).toHaveTextContent(COMMITMENT_TEXTS.failure.role);
    await user.keyboard('{Escape}');
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('gives the focus back to the control that opened it', async () => {
    function Screen(): ReactNode {
      const [open, setOpen] = useState(false);
      return (
        <LocalApiProvider api={core()}>
          <button
            type="button"
            onClick={() => {
              setOpen(true);
            }}
          >
            Abrir
          </button>
          {open ? (
            <CommitmentDialog
              person={FOUNDER}
              saved={false}
              onSaved={() => {
                setOpen(false);
              }}
              onClose={() => {
                setOpen(false);
              }}
            />
          ) : null}
        </LocalApiProvider>
      );
    }
    render(<Screen />);
    const user = userEvent.setup({ delay: null });

    await user.click(screen.getByRole('button', { name: 'Abrir' }));
    await user.click(screen.getByRole('button', { name: COMMITMENT_TEXTS.cancel }));

    expect(screen.getByRole('button', { name: 'Abrir' })).toHaveFocus();
  });
});
