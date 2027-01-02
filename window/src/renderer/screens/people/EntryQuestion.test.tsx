/**
 * The question of a waiting sign-up's page: which of the people whom a coordinator recorded she
 * is (UC-44 E2 and E3, UC-36 V7 and V11).
 */

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { beforeAll, describe, expect, it, vi } from 'vitest';

import type { OperationPath } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { SignInProvider } from '../../api/sign-in.tsx';
import {
  COORDINATOR,
  ELISA,
  ENTRY,
  JOIN_CODE,
  MAMMALIA,
  MATEO,
  OTHER_ENTRY,
  type PeopleApi,
  peopleApi,
  done,
  NOW,
  refused,
  SIGN_UP,
  withAnonymised,
  withSignUp,
} from './fixtures.ts';
import { People } from './People.tsx';
import type { PersonDetail } from './people-view.ts';
import { TEXTS } from './texts.ts';

const UPDATE = '/synchronisation/update_person';
const JOIN_CODE_READ = '/synchronisation/get_join_code';
const LISTING = '/synchronisation/get_people_listing';

// jsdom lays nothing out, so the screen finds no way to scroll to the person's page.
beforeAll(() => {
  Element.prototype.scrollIntoView = vi.fn<Element['scrollIntoView']>();
});

interface Opened {
  readonly api: PeopleApi;
  readonly user: UserEvent;
}

/** Opens a person's page; the operation in `lost` fails from the moment the list shows. */
async function openPerson(name: string, api: PeopleApi, lost?: OperationPath): Promise<Opened> {
  render(
    <SignInProvider api={api}>
      <LocalApiProvider api={api}>
        <People now={NOW} />
      </LocalApiProvider>
    </SignInProvider>,
  );
  const user = userEvent.setup();
  const row = await screen.findByRole('button', { name });
  if (lost !== undefined) {
    api.answer(lost, refused(500, 'Unread'));
  }
  await user.click(row);
  await screen.findByRole('heading', { level: 1, name });
  return { api, user };
}

const openSignUp = async (api = withSignUp(peopleApi()), lost?: OperationPath): Promise<Opened> =>
  openPerson('Lidia Cárdenas', api, lost);

/** Changes what the core holds of a person, which the page shows at its next reading. */
function change(api: PeopleApi, person: string, facts: Partial<PersonDetail>): void {
  const before = api.details.get(person);
  if (before === undefined) {
    throw new Error(`The fake core holds no person ${person}.`);
  }
  api.details.set(person, { ...before, ...facts });
}

/** Removes the entry of the same name, as another coordinator does, and leaves the other one. */
function removeEntry(api: PeopleApi): void {
  api.details.delete(ENTRY);
  const left = [SIGN_UP, OTHER_ENTRY].map((person) => ({
    person,
    full_name: api.details.get(person)?.full_name ?? '',
    roles: [],
    status: 'Active' as const,
    open_load: 0,
  }));
  api.answer(
    LISTING,
    done({ people: left, coordinators_folder_holders: 1, only_active_coordinator: true }),
  );
}

const question = (): HTMLElement | null => screen.queryByRole('region', { name: TEXTS.entryTitle });

const radio = async (name: RegExp): Promise<HTMLElement> => screen.findByRole('radio', { name });

// The button ignores a click until the page has read the entries.
async function save(user: UserEvent): Promise<void> {
  const button = screen.getByRole('button', { name: TEXTS.save });
  await waitFor(() => {
    expect(button).not.toHaveAttribute('aria-busy');
  });
  await user.click(button);
}

const changesSent = (api: PeopleApi): unknown[] =>
  api.calls.filter((call) => call.path === UPDATE).map((call) => call.input);

const isOn = (role: string): boolean =>
  screen.getByRole('switch', { name: role }).ariaChecked === 'true';

describe('the question of a waiting sign-up', () => {
  it('offers the entries alone, the same full name first, and starts with no answer', async () => {
    await openSignUp(withSignUp(withAnonymised(peopleApi())));

    const card = await screen.findByRole('region', { name: TEXTS.entryTitle });
    const options = within(card).getAllByRole('radio');

    expect(options.map((one) => one.closest('label')?.textContent)).toEqual([
      expect.stringMatching(/^Lidia CardenasMismo nombre completo · .*lidia.cardenas@/u),
      expect.stringMatching(/^Jaime SolísExperto · activo · jaime.solis@/u),
      expect.stringMatching(/^Es otra persona/u),
    ]);
    for (const option of options) {
      expect(option).not.toBeChecked();
    }
    expect(card).toHaveTextContent(TEXTS.entryAsk('Lidia Cárdenas'));
  });

  it('offers an inactive entry too, and says what this computer knows of her', async () => {
    const api = withSignUp(peopleApi());
    change(api, OTHER_ENTRY, { roles: [], status: 'Inactive', contact: null });
    await openSignUp(api);

    const other = await radio(/Jaime Solís/u);

    expect(other.closest('label')).toHaveTextContent(/^Jaime SolísEspera un rol · inactivo$/u);
  });

  it('marks no entry by the display name while the full name has not arrived', async () => {
    const api = withSignUp(peopleApi());
    change(api, SIGN_UP, { full_name: '', display_name: 'Lidia Cárdenas' });
    await openSignUp(api);

    await radio(/Lidia Cardenas/u);

    expect(question()).not.toHaveTextContent(TEXTS.entrySameName);
  });

  it('reads only the other people, so PACHA still refuses a save over an unseen change', async () => {
    const { api } = await openSignUp();
    await radio(/Lidia Cardenas/u);

    const asked = api.calls.findIndex((call) => call.path === JOIN_CODE_READ);
    const forEntries = api.calls
      .slice(asked)
      .filter((call) => call.path === '/synchronisation/get_person')
      .map((call) => call.input);

    expect(forEntries).toContainEqual({ coordinator: COORDINATOR, person: ENTRY });
    expect(forEntries).not.toContainEqual({ coordinator: COORDINATOR, person: SIGN_UP });
  });

  it('saves nothing until the coordinator answers, whatever roles she chose', async () => {
    const { api, user } = await openSignUp();
    await radio(/Lidia Cardenas/u);
    await user.click(screen.getByRole('switch', { name: 'Anotador' }));

    await save(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.entryUnanswered);
    expect(changesSent(api)).toEqual([]);

    await user.click(await radio(/Lidia Cardenas/u));
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('fills the form in from the chosen entry and joins the two', async () => {
    const { api, user } = await openSignUp();

    await user.click(await radio(/Lidia Cardenas/u));
    expect(screen.getByLabelText(TEXTS.endsOn)).toHaveValue('2027-03-31');
    expect(screen.getByText(TEXTS.entryEffect)).toBeVisible();
    await save(user);

    await waitFor(() => {
      expect(changesSent(api)).toHaveLength(1);
    });
    const granted = {
      ends_on: null,
      escalation_days: null,
      review_batch_days: null,
      specialty: [],
    };
    const limits = { ends_on: '2027-03-31', escalation_days: 5, review_batch_days: 10 };
    expect(changesSent(api)).toEqual([
      {
        coordinator: COORDINATOR,
        person: SIGN_UP,
        changes: {
          roles_to_grant: [
            { ...granted, role: 'annotator' },
            { ...granted, ...limits, role: 'specialist' },
          ],
          roles_to_remove: [],
          specialty: [MAMMALIA.group],
          status: null,
          recorded_as: ENTRY,
        },
      },
    ]);
    expect(await screen.findByText(TEXTS.entryJoined('Lidia Cárdenas'))).toBeVisible();
  });

  it('asks nothing more once the join gave her a role, and the focus stays on the button', async () => {
    const { api, user } = await openSignUp();
    await user.click(await radio(/Lidia Cardenas/u));
    change(api, SIGN_UP, { roles: api.details.get(ENTRY)?.roles ?? [] });

    await save(user);

    await waitFor(() => {
      expect(question()).toBeNull();
    });
    expect(screen.getByRole('button', { name: TEXTS.save })).toHaveFocus();
  });

  it('sends the roles that the coordinator changed after choosing the entry', async () => {
    const { api, user } = await openSignUp();

    await user.click(await radio(/Lidia Cardenas/u));
    await user.click(screen.getByRole('switch', { name: 'Especialista' }));
    await save(user);

    await waitFor(() => {
      expect(changesSent(api)).toHaveLength(1);
    });
    expect(changesSent(api)).toEqual([
      expect.objectContaining({
        changes: expect.objectContaining({
          roles_to_grant: [expect.objectContaining({ role: 'annotator' })],
          specialty: null,
          recorded_as: ENTRY,
        }) as unknown,
      }),
    ]);
  });

  it('confirms the sign-up alone when she is another person', async () => {
    const { api, user } = await openSignUp();
    await radio(/Lidia Cardenas/u);
    await user.click(screen.getByRole('switch', { name: 'Anotador' }));

    await user.click(await radio(/Es otra persona/u));
    await save(user);

    await waitFor(() => {
      expect(changesSent(api)).toHaveLength(1);
    });
    expect(changesSent(api)).toEqual([
      {
        coordinator: COORDINATOR,
        person: SIGN_UP,
        changes: {
          roles_to_grant: [expect.objectContaining({ role: 'annotator' })],
          roles_to_remove: [],
          specialty: null,
          status: null,
        },
      },
    ]);
    expect(await screen.findByText(TEXTS.saved)).toBeVisible();
  });

  it('starts the form again after an entry, without her roles or the changes by hand', async () => {
    const { api, user } = await openSignUp();

    await user.click(await radio(/Jaime Solís/u));
    expect(isOn('Experto')).toBe(true);
    await user.click(screen.getByRole('switch', { name: 'Coordinador' }));
    await user.click(await radio(/Es otra persona/u));

    expect(screen.queryByText(TEXTS.entryEffect)).toBeNull();
    expect(isOn('Experto')).toBe(false);
    expect(isOn('Coordinador')).toBe(false);
    await save(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.rolesMissing);
    expect(changesSent(api)).toEqual([]);
  });

  it('is answered with the keyboard alone', async () => {
    const { api, user } = await openSignUp();
    const first = await radio(/Lidia Cardenas/u);
    for (let presses = 0; presses < 20 && document.activeElement !== first; presses += 1) {
      await user.tab();
    }
    expect(first).toHaveFocus();

    await user.keyboard('{ArrowDown}');
    expect(await radio(/Jaime Solís/u)).toBeChecked();
    const button = screen.getByRole('button', { name: TEXTS.save });
    for (let presses = 0; presses < 20 && document.activeElement !== button; presses += 1) {
      await user.tab({ shift: true });
    }
    await user.keyboard('{Enter}');

    await waitFor(() => {
      expect(changesSent(api)).toEqual([
        expect.objectContaining({
          changes: expect.objectContaining({ recorded_as: OTHER_ENTRY }) as unknown,
        }),
      ]);
    });
  });

  it.each([
    ['PersonHoldsRecords', TEXTS.entryHoldsRecords('Lidia Cardenas')],
    ['PersonHoldsOpenAssignment', TEXTS.entryHoldsAssignment('Lidia Cardenas')],
    ['AnonymisedStaysInactive', TEXTS.entryAnonymised],
  ])('says that %s is about the entry, and reads the entries again', async (refusal, words) => {
    const api = withSignUp(peopleApi()).answer(UPDATE, refused(409, refusal));
    const { user } = await openSignUp(api);
    await user.click(await radio(/Lidia Cardenas/u));
    removeEntry(api);

    await save(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(words);
    expect(screen.queryByRole('dialog')).toBeNull();
    await waitFor(() => {
      expect(screen.queryByRole('radio', { name: /Lidia Cardenas/u })).toBeNull();
    });
  });

  it('asks again when the chosen entry went and another one stays', async () => {
    const api = withSignUp(peopleApi()).answer(UPDATE, refused(409, 'PersonHoldsRecords'));
    const { user } = await openSignUp(api);
    await user.click(await radio(/Lidia Cardenas/u));
    removeEntry(api);
    await save(user);
    await waitFor(() => {
      expect(screen.queryByRole('radio', { name: /Lidia Cardenas/u })).toBeNull();
    });

    await save(user);

    expect(await screen.findByText(TEXTS.entryUnanswered)).toBeVisible();
    // Only the refused join went out, and no change that confirms the sign-up alone.
    expect(changesSent(api)).toHaveLength(1);
  });

  it('holds the save back while it reads the entries', async () => {
    const api = withSignUp(peopleApi());
    api.pending.add(JOIN_CODE_READ);

    await openSignUp(api);

    expect(screen.getByRole('button', { name: TEXTS.save })).toHaveAttribute('aria-busy', 'true');
  });

  it('holds the save back from the moment an open page shows that she waits again', async () => {
    const api = withSignUp(peopleApi());
    change(api, ELISA, { roles: api.details.get(MATEO)?.roles ?? [] });
    const { user } = await openPerson('Elisa Cordero', api);
    api.pending.add(JOIN_CODE_READ);
    await user.click(screen.getByRole('switch', { name: 'Anotador' }));
    change(api, ELISA, { roles: [] });

    await save(user);

    await screen.findByText(/^Espera un rol/u);
    expect(screen.getByRole('button', { name: TEXTS.save })).toHaveAttribute('aria-busy', 'true');
  });

  it('asks again when a new reading shows that somebody changed the sign-up', async () => {
    const api = withSignUp(peopleApi()).answer(UPDATE, refused(409, 'PersonChangedMeanwhile'));
    const { user } = await openSignUp(api);
    await user.click(await radio(/Jaime Solís/u));
    change(api, SIGN_UP, { status: 'Inactive' });

    await save(user);

    await screen.findByText(/inactivo/u);
    expect(await radio(/Jaime Solís/u)).not.toBeChecked();
    expect(isOn('Experto')).toBe(false);
  });

  it('reads the entries again after one person could not be read', async () => {
    const api = withSignUp(peopleApi());
    const unread = api.details.get(OTHER_ENTRY);
    api.details.delete(OTHER_ENTRY);
    const { user } = await openSignUp(api);
    const card = await screen.findByRole('region', { name: TEXTS.entryTitle });
    expect(within(card).queryByRole('radio')).toBeNull();

    if (unread !== undefined) {
      api.details.set(OTHER_ENTRY, unread);
    }
    await user.click(within(card).getByRole('button', { name: TEXTS.retry }));

    expect(await radio(/Jaime Solís/u)).toBeVisible();
  });

  it.each([JOIN_CODE_READ, LISTING] as const)(
    'holds the save back while %s fails, and reads it again',
    async (lost) => {
      const { api, user } = await openSignUp(withSignUp(peopleApi()), lost);
      await screen.findByText(TEXTS.readFailed);
      await user.click(screen.getByRole('switch', { name: 'Anotador' }));
      await save(user);
      expect(await screen.findByText(TEXTS.entryUnanswered)).toBeVisible();
      expect(changesSent(api)).toEqual([]);

      withSignUp(api);
      await user.click(screen.getByRole('button', { name: TEXTS.retry }));

      expect(await radio(/Lidia Cardenas/u)).toBeVisible();
    },
  );

  it('keeps the keyboard focus in the question after «Reintentar»', async () => {
    const { api, user } = await openSignUp(withSignUp(peopleApi()), JOIN_CODE_READ);
    (await screen.findByRole('button', { name: TEXTS.retry })).focus();
    withSignUp(api);

    await user.keyboard('{Enter}');

    await radio(/Lidia Cardenas/u);
    expect(question()).toHaveFocus();
  });

  it('gives the focus to her data when «Reintentar» finds nothing to ask', async () => {
    const { api, user } = await openSignUp(withSignUp(peopleApi()), JOIN_CODE_READ);
    (await screen.findByRole('button', { name: TEXTS.retry })).focus();
    api.answer(JOIN_CODE_READ, done(JOIN_CODE));

    await user.keyboard('{Enter}');

    await waitFor(() => {
      expect(screen.getByRole('region', { name: TEXTS.dataTitle })).toHaveFocus();
    });
    expect(question()).toBeNull();
  });

  it('asks nothing of an organisation on a web storage', async () => {
    const api = withSignUp(peopleApi()).answer(JOIN_CODE_READ, done(JOIN_CODE));
    const { user } = await openSignUp(api);

    await user.click(screen.getByRole('switch', { name: 'Anotador' }));
    await save(user);

    await waitFor(() => {
      expect(changesSent(api)).toHaveLength(1);
    });
    expect(question()).toBeNull();
  });

  it('asks nothing about a person who already has a role', async () => {
    const { api } = await openPerson('Mateo Ibarra', withSignUp(peopleApi()));

    expect(api.calls.some((call) => call.path === JOIN_CODE_READ)).toBe(false);
    expect(question()).toBeNull();
  });
});
