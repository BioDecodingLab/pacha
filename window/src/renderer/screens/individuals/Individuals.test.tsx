import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { OperationPath } from '../../api/local-api.ts';
import { ScreenBarHost } from '../../shell/screen-bar.tsx';
import {
  ANNOTATOR,
  BEAR,
  EXPERT,
  EXPERT_COORDINATOR,
  FAKE_TOOLS,
  FakeCatalogue,
  TAPIR,
} from './fixtures.ts';
import type { PhotoTools } from './photo-tools.ts';
import { Individuals, type IndividualsProps } from './Individuals.tsx';
import { FAILURE_TEXTS, TEXTS } from './texts.ts';

// Radix's select asks the browser for pointer capture and scrolls its options into view; jsdom
// lacks them, and jsdom makes no object addresses, so the stand-ins exist only for these tests.
const STAND_INS = {
  hasPointerCapture: () => false,
  releasePointerCapture: () => undefined,
  scrollIntoView: () => undefined,
};

beforeAll(() => {
  Object.assign(window.HTMLElement.prototype, STAND_INS);
  URL.createObjectURL = () => 'blob:medium';
  URL.revokeObjectURL = () => undefined;
});

afterAll(() => {
  for (const name of Object.keys(STAND_INS)) {
    Reflect.deleteProperty(window.HTMLElement.prototype, name);
  }
  Reflect.deleteProperty(URL, 'createObjectURL');
  Reflect.deleteProperty(URL, 'revokeObjectURL');
});

function open(api = new FakeCatalogue(), props: Partial<IndividualsProps> = {}) {
  render(
    <LocalApiProvider api={api}>
      <Individuals person={EXPERT} tools={FAKE_TOOLS} {...props} />
    </LocalApiProvider>,
  );
  return { api, user: userEvent.setup() };
}

const sent = (api: FakeCatalogue, path: OperationPath): unknown[] =>
  api.calls.filter((call) => call.path === path).map((call) => call.input);

const file = (name: string): File => new File(['x'], name, { type: 'image/jpeg' });

const card = (code: string) => screen.findByRole('button', { name: code });

const openCard = async (
  code: string,
  api = new FakeCatalogue(),
  props: Partial<IndividualsProps> = {},
) => {
  const opened = open(api, props);
  await opened.user.click(await card(code));
  await screen.findByRole('heading', { level: 1, name: code });
  return opened;
};

const startNew = async (api = new FakeCatalogue(), props: Partial<IndividualsProps> = {}) => {
  const opened = open(api, props);
  await opened.user.click(await screen.findByRole('button', { name: TEXTS.create }));
  return opened;
};

const chooseSpecies = async (user: ReturnType<typeof userEvent.setup>, name: string) => {
  await user.click(screen.getByRole('combobox', { name: TEXTS.species }));
  await user.click(await screen.findByRole('option', { name }));
};

const codeField = () => screen.getByRole('textbox', { name: TEXTS.code });

// The dialog of a new bear, once PACHA proposed its code.
const startBear = async (api = new FakeCatalogue(), props: Partial<IndividualsProps> = {}) => {
  const opened = await startNew(api, props);
  await chooseSpecies(opened.user, 'Oso andino');
  await waitFor(() => {
    expect(codeField()).toHaveValue('Oso andino 4');
  });
  return { ...opened, code: codeField() };
};

const uploaded = (flank: 'left' | 'right') => screen.getByLabelText(TEXTS.chooseFile(flank));

const save = () => screen.getByRole('button', { name: TEXTS.save });

const draftsSent = (api: FakeCatalogue) =>
  sent(api, '/annotation/create_individual').map(
    (input) => (input as { draft: Record<string, unknown> }).draft,
  );

// Decodings that a test ends by hand, one per file in the order she chose them.
const heldDecodings = () => {
  const ends: ((readable: boolean) => void)[] = [];
  const tools: PhotoTools = {
    ...FAKE_TOOLS,
    decodes: () => new Promise((resolve) => ends.push(resolve)),
  };
  return { ends, tools };
};

describe('the catalogue list', () => {
  it('lists only the species identified individually, with each individual', async () => {
    open();

    expect(
      await screen.findByRole('heading', { name: /Oso andino · 3 individuos/u }),
    ).toBeVisible();
    expect(screen.getByRole('heading', { name: /Tapir de montaña · 1 individuo/u })).toBeVisible();
    expect(screen.queryByRole('heading', { name: /Venado/u })).toBeNull();
    expect(screen.getByText('4 avistamientos')).toBeVisible();
    const unmarked = (await card('Oso andino 3')).closest('li');
    expect(unmarked).toHaveTextContent(TEXTS.noCharacteristics);
  });

  it.each([
    ['mancha en la oreja', 'char-ear', 'Oso andino 2', /Tapir/u],
    ['cicatriz en el lomo', 'char-scar', 'Tapir 1', /Oso andino/u],
  ])(
    'narrows by «%s» and hides the species that have none of it',
    async (wording, characteristic, kept, hidden) => {
      const { api, user } = open();

      await user.click(await screen.findByRole('button', { name: wording }));

      await waitFor(() => {
        expect(screen.queryByRole('button', { name: 'Oso andino 1' })).toBeNull();
      });
      expect(screen.getByRole('button', { name: kept })).toBeVisible();
      expect(screen.queryByRole('heading', { name: hidden })).toBeNull();
      expect(sent(api, '/annotation/list_individuals')).toContainEqual(
        expect.objectContaining({ characteristics: [characteristic] }),
      );
    },
  );

  it('calls nothing for a person who is not an expert', () => {
    const { api } = open(new FakeCatalogue(), { person: ANNOTATOR });

    expect(screen.getByText(TEXTS.expertOnly)).toBeVisible();
    expect(api.calls).toEqual([]);
  });

  it('says that the part is not built while the core lacks the species field', async () => {
    const api = new FakeCatalogue();
    api.notBuilt = true;

    open(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.notBuilt);
  });
});

describe('a new individual', () => {
  it('saves the draft with its characteristics and photos, and opens the individual', async () => {
    const { api, user } = await startBear();

    await user.click(await screen.findByRole('button', { name: 'mancha en la oreja' }));
    await user.type(screen.getByRole('textbox', { name: /Descripción/u }), 'Banda pálida.');
    await user.upload(screen.getByLabelText(TEXTS.chooseFile('left')), file('izquierdo.jpg'));
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(await screen.findByRole('heading', { level: 1, name: 'Oso andino 4' })).toBeVisible();
    expect(screen.getByText(TEXTS.created('Oso andino 4'))).toBeVisible();
    // The list is read again, so it holds the new individual when she goes back.
    await user.click(screen.getByRole('button', { name: TEXTS.back }));
    expect(await card('Oso andino 4')).toBeVisible();
    expect(sent(api, '/annotation/create_individual')).toEqual([
      {
        expert: EXPERT.person,
        draft: {
          species: BEAR,
          code: 'Oso andino 4',
          characteristics: ['char-ear'],
          description: 'Banda pálida.',
          photos: [{ file: '/discos/antiguo/izquierdo.jpg', flank: 'left' }],
        },
      },
    ]);
  });

  it('proposes the next code when the typed one is taken (E1)', async () => {
    const { api, user, code } = await startBear();

    await user.clear(code);
    await user.type(code, 'Oso andino 2');
    await user.click(screen.getByRole('button', { name: TEXTS.save }));
    expect(await screen.findByText(TEXTS.codeTaken('Oso andino 2', 'Confirmed'))).toBeVisible();
    await user.click(screen.getByRole('button', { name: TEXTS.takeCode('Oso andino 4') }));
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(await screen.findByRole('heading', { level: 1, name: 'Oso andino 4' })).toBeVisible();
    expect(sent(api, '/annotation/create_individual')).toHaveLength(2);
  });

  it('keeps an added characteristic and records nothing when she withdraws (V2)', async () => {
    const { api, user } = await startBear();

    await user.click(screen.getByRole('button', { name: TEXTS.addCharacteristic }));
    await user.type(
      screen.getByRole('textbox', { name: TEXTS.newWording }),
      'oreja rasgada{Enter}',
    );
    expect(await screen.findByRole('button', { name: 'oreja rasgada' })).toBeVisible();
    await user.click(screen.getByRole('button', { name: TEXTS.cancel }));

    expect(sent(api, '/annotation/create_individual')).toEqual([]);
    expect(api.lists.get(BEAR)).toHaveLength(3);
    expect(await screen.findByRole('button', { name: 'oreja rasgada' })).toBeVisible();
  });

  it('adds no characteristic twice and corrects a wording (V4)', async () => {
    const { api, user } = await startBear();

    await user.click(screen.getByRole('button', { name: TEXTS.addCharacteristic }));
    await user.click(screen.getByRole('button', { name: TEXTS.add }));
    expect(sent(api, '/annotation/create_characteristic')).toEqual([]);
    await user.type(screen.getByRole('textbox', { name: TEXTS.newWording }), 'mancha en la oreja');
    await user.click(screen.getByRole('button', { name: TEXTS.add }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      TEXTS.alreadyListed('mancha en la oreja'),
    );
    await user.type(screen.getByRole('textbox', { name: TEXTS.newWording }), 's');
    expect(screen.queryByRole('alert')).toBeNull();

    await user.click(screen.getByRole('button', { name: TEXTS.correctList }));
    await user.click(screen.getByRole('button', { name: TEXTS.correct('mancha en la oreja') }));
    const wording = screen.getByRole('textbox', { name: TEXTS.wordingOf('mancha en la oreja') });
    await user.clear(wording);
    await user.type(wording, 'mancha blanca en la oreja{Enter}');

    expect(await screen.findByRole('button', { name: 'mancha blanca en la oreja' })).toBeVisible();
    expect(sent(api, '/annotation/update_characteristic')).toEqual([
      {
        expert: EXPERT.person,
        characteristic: 'char-ear',
        wording: 'mancha blanca en la oreja',
      },
    ]);
    expect(sent(api, '/annotation/create_individual')).toEqual([]);
  });

  it('names a file that cannot be read and saves nothing from it (E5)', async () => {
    const { api, user } = await startBear();

    await user.upload(screen.getByLabelText(TEXTS.chooseFile('right')), file('dañada.jpg'));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('dañada.jpg');
    expect(alert).toHaveTextContent(TEXTS.unreadableFile);
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    await screen.findByRole('heading', { level: 1, name: 'Oso andino 4' });
    expect(sent(api, '/annotation/create_individual')).toEqual([
      expect.objectContaining({ draft: expect.objectContaining({ photos: [] }) as unknown }),
    ]);
  });
});

describe('the page of an individual', () => {
  const openBear = async (api = new FakeCatalogue()) => {
    const opened = open(api);
    await opened.user.click(await card('Oso andino 1'));
    await screen.findByRole('heading', { level: 1, name: 'Oso andino 1' });
    return opened;
  };

  it('keeps the earlier photo of a flank beside the new one and shows both', async () => {
    const { api, user } = await openBear();

    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    await user.upload(screen.getByLabelText(TEXTS.chooseFile('left')), file('nueva.jpg'));
    await user.click(screen.getByRole('checkbox', { name: TEXTS.keepPrevious('left') }));
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    await screen.findByText(TEXTS.saved('Oso andino 1'));
    const left = { name: `${TEXTS.mediumOf('Oso andino 1')}, lado izquierdo` };
    await waitFor(() => {
      expect(screen.getAllByRole('img', left)).toHaveLength(2);
    });
    expect(api.kept('oso-1').photos).toHaveLength(3);
  });

  it('shows the sightings by station and height band, and the pending answers apart', async () => {
    await openBear();

    expect(screen.getByRole('heading', { name: 'Avistamientos · 4' })).toBeVisible();
    expect(screen.getByText('EST07 · 3 000 – 3 500 m')).toBeVisible();
    // The newest first, though the core gives the oldest first.
    const places = screen
      .getAllByText(/^EST\d\d · /u)
      .map((place) => place.textContent.slice(0, 5));
    expect(places).toEqual(['EST07', 'EST13', 'EST03', 'EST04']);
    expect(screen.getByText(TEXTS.pending(1, 'Oso andino 1'))).toBeVisible();
    // Only the left photo is not the one of the list.
    expect(screen.getAllByText(TEXTS.notInList)).toHaveLength(1);
  });

  it('marks an erased photo with its reason and says which flank has none (V3)', async () => {
    const api = new FakeCatalogue();
    const bear = api.kept('oso-1');
    bear.photos = bear.photos.map((p) =>
      p.flank === 'right' ? { ...p, file_state: 'erased', erase_reason: 'Mostraba un rostro.' } : p,
    );

    await openBear(api);

    expect(screen.getByText(TEXTS.marksOfFile.erased)).toBeVisible();
    expect(screen.getByText(TEXTS.eraseReason('Mostraba un rostro.'))).toBeVisible();
    expect(screen.getByText(TEXTS.lostFlank('right'))).toBeVisible();
    expect(screen.getByText(TEXTS.erasedEveryVersion)).toBeVisible();
    expect(sent(api, '/media/get_medium')).not.toContainEqual(
      expect.objectContaining({ medium: 'photo-1-right' }),
    );
  });

  it.each([
    ['the connection returns', () => window.dispatchEvent(new Event('online'))],
    ['she asks again', () => userEvent.click(screen.getByRole('button', { name: TEXTS.retry }))],
  ])('names the media that cannot come, and reads them when %s (E6)', async (_, readAgain) => {
    const api = new FakeCatalogue();
    api.kept('oso-1').sightings = api
      .kept('oso-1')
      .sightings.slice(0, 1)
      .map((s) => ({ ...s, media: s.media.map((m) => ({ ...m, on_this_computer: false })) }));
    api.offline = true;

    await openBear(api);
    expect(await screen.findByText(TEXTS.notHere)).toBeVisible();
    const sign = '.individual-sighting__thumb .individual-mark__icon';
    expect(document.querySelector(sign)).not.toBeNull();
    api.offline = false;
    await readAgain();

    await waitFor(() => {
      expect(screen.queryByText(TEXTS.notHere)).toBeNull();
    });
  });

  it('saves a new version with the photo she replaced and the one to show in the list', async () => {
    const { api, user } = await openBear();

    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    await user.upload(screen.getByLabelText(TEXTS.chooseFile('left')), file('con-persona.jpg'));
    const description = screen.getByRole('textbox', { name: /Descripción/u });
    await user.clear(description);
    await user.type(description, 'Marca en Y.');
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(await screen.findByText(TEXTS.saved('Oso andino 1'))).toBeVisible();
    expect(sent(api, '/annotation/update_individual')).toEqual([
      {
        expert: EXPERT.person,
        change: {
          individual: 'oso-1',
          based_on_version: 2,
          photos: [{ file: '/discos/antiguo/con-persona.jpg', flank: 'left' }],
          replaced: ['photo-1-left'],
          best: null,
          characteristics: null,
          description: 'Marca en Y.',
        },
      },
    ]);
    expect(await screen.findByText(TEXTS.showsPerson)).toBeVisible();
  });

  it('shows the individual as it is now when another change arrived first (E3)', async () => {
    const api = new FakeCatalogue();
    const { user } = await openBear(api);
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    const description = await screen.findByRole('textbox', { name: /Descripción/u });
    api.changedMeanwhile = true;

    await user.type(description, ' Corregida.');
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(await screen.findByText(TEXTS.changedMeanwhile('Oso andino 1'))).toBeVisible();
    expect(await screen.findByText('mancha en la oreja')).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('names a file that cannot be read and leaves the individual unchanged (E7)', async () => {
    const { api, user } = await openBear();

    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    await user.upload(screen.getByLabelText(TEXTS.chooseFile('left')), file('dañada.jpg'));
    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.unreadableFile);
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(sent(api, '/annotation/update_individual')).toEqual([]);
  });

  it('refuses to delete an individual that sightings or answers name (E2)', async () => {
    const { api, user } = await openBear();

    await user.click(screen.getByRole('button', { name: TEXTS.delete }));

    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(TEXTS.refusedBody(4, 1))).toBeVisible();
    expect(sent(api, '/annotation/delete_individual')).toEqual([]);
  });

  it('removes an unused individual and notes the corrected species', async () => {
    const api = new FakeCatalogue();
    const { user } = open(api);
    await user.click(await card('Oso andino 3'));
    await user.click(await screen.findByRole('button', { name: TEXTS.delete }));

    await user.click(await screen.findByRole('button', { name: TEXTS.confirmDelete }));

    expect(await screen.findByText(TEXTS.removed('Oso andino 3', true))).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Oso andino 3' })).toBeNull();
    // The notice of one act does not stay over the next page.
    await user.click(await card('Oso andino 1'));
    expect(screen.queryByText(TEXTS.removed('Oso andino 3', true))).toBeNull();
  });
});

describe('the guards of the catalogue', () => {
  it('asks for the species and the code before it saves', async () => {
    const { api, user } = await startNew(new FakeCatalogue());

    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.speciesAndCode);
    expect(sent(api, '/annotation/create_individual')).toEqual([]);
  });

  it('asks for a code when she chose a species and cleared it', async () => {
    const api = new FakeCatalogue();
    const { user } = await startNew(api);
    await chooseSpecies(user, 'Oso andino');
    const code = screen.getByRole('textbox', { name: TEXTS.code });
    await waitFor(() => {
      expect(code).toHaveValue('Oso andino 4');
    });

    await user.clear(code);
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.speciesAndCode);
    expect(sent(api, '/annotation/create_individual')).toEqual([]);
  });

  it('adds a characteristic once when she presses Enter twice while the core answers', async () => {
    const api = new FakeCatalogue();
    const { user } = await startNew(api);
    await chooseSpecies(user, 'Oso andino');
    await user.click(await screen.findByRole('button', { name: TEXTS.addCharacteristic }));
    const release = api.hold('/annotation/create_characteristic');

    await user.type(
      screen.getByRole('textbox', { name: TEXTS.newWording }),
      'cola corta{Enter}{Enter}',
    );
    release();

    expect(await screen.findByRole('button', { name: 'cola corta' })).toBeVisible();
    expect(sent(api, '/annotation/create_characteristic')).toHaveLength(1);
  });

  it('never replaces a code that she typed with the proposal', async () => {
    const { user } = await startNew(new FakeCatalogue());
    const code = screen.getByRole('textbox', { name: TEXTS.code });
    await user.type(code, 'Osa vieja');

    await chooseSpecies(user, 'Oso andino');
    await screen.findByRole('button', { name: 'mancha en la oreja' });

    expect(code).toHaveValue('Osa vieja');
  });

  it('drops a proposal that arrives for a species she left', async () => {
    const api = new FakeCatalogue();
    const { user } = await startNew(api);
    const release = api.hold('/annotation/get_code_proposal');
    await chooseSpecies(user, 'Oso andino');
    await waitFor(() => {
      expect(sent(api, '/annotation/get_code_proposal')).toHaveLength(1);
    });
    api.identified = [...api.identified, 'species-none'];
    api.individuals.splice(3);

    await chooseSpecies(user, 'Tapir de montaña');
    await act(async () => {
      release();
      await Promise.resolve();
    });

    expect(screen.getByRole('textbox', { name: TEXTS.code })).toHaveValue('');
  });

  it('saves once when she presses twice while the core answers', async () => {
    const api = new FakeCatalogue();
    const { user } = await startNew(api);
    await chooseSpecies(user, 'Oso andino');
    await waitFor(() => {
      expect(screen.getByRole('textbox', { name: TEXTS.code })).toHaveValue('Oso andino 4');
    });
    const release = api.hold('/annotation/create_individual');

    await user.click(screen.getByRole('button', { name: TEXTS.save }));
    await user.click(screen.getByRole('button', { name: TEXTS.save }));
    release();

    await screen.findByRole('heading', { level: 1, name: 'Oso andino 4' });
    expect(sent(api, '/annotation/create_individual')).toHaveLength(1);
  });

  it.each(['dañada.heic', 'dañada.tiff'])(
    'passes %s on, which the window cannot decode, and draws no broken picture',
    async (name) => {
      const { user } = await startNew();

      await user.upload(uploaded('left'), file(name));

      expect(await screen.findByText(name)).toBeVisible();
      expect(screen.getByText(TEXTS.noPreview)).toBeVisible();
      expect(screen.queryByRole('alert')).toBeNull();
      expect(screen.queryByRole('img', { name: 'Lado izquierdo' })).toBeNull();
    },
  );

  it.each([
    ['only an answer', 0, 1],
    ['only a sighting', 1, 0],
  ])(
    'refuses to delete an individual with %s that names it (E2)',
    async (_, sightings, pending) => {
      const api = new FakeCatalogue();
      const bear = api.kept('oso-3');
      bear.sightings = api.kept('oso-2').sightings.slice(0, sightings);
      bear.pending = pending;
      const { user } = await openCard('Oso andino 3', api);

      await user.click(screen.getByRole('button', { name: TEXTS.delete }));

      expect(await screen.findByText(TEXTS.refusedBody(sightings, pending))).toBeVisible();
    },
  );

  it('removes an individual whose species was never corrected without that note', async () => {
    const api = new FakeCatalogue();
    api.kept('oso-3').corrected = false;
    const { user } = await openCard('Oso andino 3', api);
    await user.click(screen.getByRole('button', { name: TEXTS.delete }));

    await user.click(await screen.findByRole('button', { name: TEXTS.confirmDelete }));

    expect(await screen.findByText(TEXTS.removed('Oso andino 3', false))).toBeVisible();
  });

  it('shows the refusal when an answer arrives between the check and the delete (E2)', async () => {
    const api = new FakeCatalogue();
    const { user } = await openCard('Oso andino 3', api);
    await user.click(screen.getByRole('button', { name: TEXTS.delete }));
    api.refusing.set('/annotation/delete_individual', 'IndividualStillCounted');
    api.kept('oso-3').pending = 1;

    await user.click(await screen.findByRole('button', { name: TEXTS.confirmDelete }));

    expect(await screen.findByText(TEXTS.refusedBody(0, 1))).toBeVisible();
  });

  it('goes back to the list when another computer removed the individual first', async () => {
    const api = new FakeCatalogue();
    const { user } = await openCard('Oso andino 3', api);
    await user.click(screen.getByRole('button', { name: TEXTS.delete }));
    api.refusing.set('/annotation/delete_individual', 'IndividualMergedOrDeleted');

    await user.click(await screen.findByRole('button', { name: TEXTS.confirmDelete }));

    expect(await screen.findByText(TEXTS.goneMeanwhile('Oso andino 3'))).toBeVisible();
    expect(await card('Oso andino 1')).toBeVisible();
  });

  it('goes back to the list when the edited individual is gone', async () => {
    const api = new FakeCatalogue();
    const { user } = await openCard('Oso andino 3', api);
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    api.refusing.set('/annotation/update_individual', 'IndividualMergedOrDeleted');

    await user.type(await screen.findByRole('textbox', { name: /Descripción/u }), ' Otra.');
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(await screen.findByText(TEXTS.goneMeanwhile('Oso andino 3'))).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('keeps the edit dialog open and says why when the core cannot save', async () => {
    const api = new FakeCatalogue();
    const { user } = await openCard('Oso andino 3', api);
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    api.refusing.set('/annotation/update_individual', undefined);

    await user.type(await screen.findByRole('textbox', { name: /Descripción/u }), ' Otra.');
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
    expect(screen.getByRole('dialog')).toBeVisible();
  });

  it('says that a photo on this computer cannot be shown, with no word of the cloud', async () => {
    const api = new FakeCatalogue();
    api.refusing.set('/media/get_medium', undefined);

    await openCard('Oso andino 1', api);

    expect(await screen.findAllByText(TEXTS.unopened)).not.toHaveLength(0);
    expect(screen.queryByText(TEXTS.notHere)).toBeNull();
  });
});

const figure = (side: string) =>
  screen.getByText(side, { selector: 'figcaption' }).closest('figure');

describe('what the list shows and the filter keeps', () => {
  it('marks the newest photo as the one of the list when none is marked', async () => {
    const api = new FakeCatalogue();
    const bear = api.kept('oso-1');
    bear.photos = bear.photos.map((photo) => ({ ...photo, best: false }));

    const { user } = await openCard('Oso andino 1', api);

    expect(figure('Lado derecho')).toHaveTextContent(TEXTS.inList);
    expect(figure('Lado izquierdo')).not.toHaveTextContent(TEXTS.inList);
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    expect(await screen.findByRole('radio', { name: /derecho/u })).toBeChecked();
    await user.click(save());
    expect(sent(api, '/annotation/update_individual')).toEqual([]);
  });

  it('keeps the filter on a characteristic whose wording she corrects (V4)', async () => {
    const { user } = open();
    await user.click(await screen.findByRole('button', { name: 'mancha en la oreja' }));
    await user.click(await card('Oso andino 2'));
    await user.click(await screen.findByRole('button', { name: TEXTS.edit }));
    await user.click(await screen.findByRole('button', { name: TEXTS.correctList }));
    await user.click(screen.getByRole('button', { name: TEXTS.correct('mancha en la oreja') }));
    const wording = screen.getByRole('textbox', { name: TEXTS.wordingOf('mancha en la oreja') });
    await user.clear(wording);
    await user.type(wording, 'mancha blanca{Enter}');
    expect(await screen.findByRole('button', { name: 'mancha blanca' })).toBeVisible();

    await user.click(screen.getByRole('button', { name: TEXTS.cancel }));
    // The page is read again, so it writes the new words.
    expect(await screen.findByText('mancha blanca', { selector: 'li' })).toBeVisible();
    await user.click(screen.getByRole('button', { name: TEXTS.back }));

    expect(await card('Oso andino 2')).toBeVisible();
    expect(screen.getByRole('button', { name: 'mancha blanca' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(screen.queryByRole('button', { name: 'Oso andino 1' })).toBeNull();
  });

  it('draws one chip for a wording that two species share, and narrows both by it', async () => {
    const api = new FakeCatalogue();
    api.lists.set(TAPIR, [{ characteristic: 'char-tapir-ear', wording: 'mancha en la oreja' }]);
    const { user } = open(api);

    await user.click(await screen.findByRole('button', { name: 'mancha en la oreja' }));

    await waitFor(() => {
      expect(sent(api, '/annotation/list_individuals')).toContainEqual(
        expect.objectContaining({ species: TAPIR, characteristics: ['char-tapir-ear'] }),
      );
    });
  });

  it.each([
    ['no species is identified', TEXTS.noSpecies, (api: FakeCatalogue) => (api.identified = [])],
    [
      'a species has no individual',
      TEXTS.emptySpecies,
      (api: FakeCatalogue) => api.individuals.splice(3),
    ],
  ])('says so when %s', async (_, text, arrange) => {
    // The link to the species list stands only where no species is listed (D-284).
    const api = new FakeCatalogue();
    arrange(api);

    open(api);

    expect(await screen.findByText(text)).toBeVisible();
    expect(screen.queryByRole('button', { name: TEXTS.create }) === null).toBe(
      api.identified.length === 0,
    );
    expect(screen.queryByRole('link', { name: TEXTS.toSpeciesList })?.getAttribute('href')).toBe(
      api.identified.length === 0 ? '#/especies' : undefined,
    );
  });

  it('says that no individual has the chosen characteristics', async () => {
    const api = new FakeCatalogue();
    api.individuals.splice(1, 1);
    const { user } = open(api);

    await user.click(await screen.findByRole('button', { name: 'mancha en la oreja' }));

    expect(await screen.findByText(TEXTS.noneMatch)).toBeVisible();
  });
});

describe('what each dialog sends', () => {
  it('saves the characteristics she chose, the one she added and the photo for the list', async () => {
    const { api, user } = await openCard('Oso andino 1');
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    await user.upload(uploaded('left'), file('nueva.jpg'));
    await user.click(screen.getByRole('checkbox', { name: TEXTS.keepPrevious('left') }));
    await user.click(screen.getByRole('radio', { name: TEXTS.showInList('left', 1, 1) }));
    await user.click(screen.getByRole('button', { name: TEXTS.addCharacteristic }));
    await user.type(
      screen.getByRole('textbox', { name: TEXTS.newWording }),
      '  cola corta {Enter}',
    );
    await user.click(await screen.findByRole('button', { name: 'cola corta' }));

    await user.click(save());

    await screen.findByText(TEXTS.saved('Oso andino 1'));
    expect(sent(api, '/annotation/update_individual')).toEqual([
      expect.objectContaining({
        change: expect.objectContaining({
          best: 'photo-1-left',
          replaced: [],
          characteristics: ['char-spectacles', 'char-cola corta'],
        }) as unknown,
      }),
    ]);
  });

  it('edits the newest version, not the one that the page read (E3)', async () => {
    const { api, user } = await openCard('Oso andino 1');
    Object.assign(api.kept('oso-1'), { description: 'Marca nueva.', version: 3 });

    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    const description = await screen.findByRole('textbox', { name: /Descripción/u });
    expect(description).toHaveValue('Marca nueva.');
    await user.type(description, ' Y otra.');
    await user.click(save());

    expect(await screen.findByText(TEXTS.saved('Oso andino 1'))).toBeVisible();
  });

  it('sends both flanks, and no characteristic of the species that she left', async () => {
    const { api, user } = await startBear();
    await user.click(await screen.findByRole('button', { name: 'mancha en la oreja' }));

    await chooseSpecies(user, 'Tapir de montaña');
    await waitFor(() => {
      expect(codeField()).toHaveValue('Tapir 2');
    });
    await user.upload(uploaded('left'), file('izquierdo.jpg'));
    await user.upload(uploaded('right'), file('derecho.jpg'));
    await user.click(save());

    await screen.findByRole('heading', { level: 1, name: 'Tapir 2' });
    expect(draftsSent(api)).toEqual([
      expect.objectContaining({
        species: TAPIR,
        characteristics: [],
        photos: [
          { file: '/discos/antiguo/izquierdo.jpg', flank: 'left' },
          { file: '/discos/antiguo/derecho.jpg', flank: 'right' },
        ],
      }),
    ]);
  });

  it('clears the proposed code of a species for one with no individual', async () => {
    const api = new FakeCatalogue();
    api.individuals.splice(3);
    const { user } = await startBear(api);

    await chooseSpecies(user, 'Tapir de montaña');

    expect(codeField()).toHaveValue('');
  });

  it('sends the code without its outer spaces', async () => {
    const { api, user, code } = await startBear();

    await user.clear(code);
    await user.type(code, '  Osa vieja  ');
    await user.click(save());

    await screen.findByRole('heading', { level: 1, name: 'Osa vieja' });
    expect(draftsSent(api)).toEqual([expect.objectContaining({ code: 'Osa vieja' })]);
  });

  it.each([
    ['merged', true, 'Merged'],
    ['deleted', false, 'Deleted'],
  ] as const)('says that a taken code was of a %s individual (E1)', async (_, merged, holder) => {
    const api = new FakeCatalogue();
    Object.assign(api.kept('oso-2'), { removed: true, merged });
    const { user } = await startNew(api);
    await chooseSpecies(user, 'Oso andino');

    await user.clear(codeField());
    await user.type(codeField(), 'Oso andino 2');
    await user.click(save());
    expect(await screen.findByText(TEXTS.codeTaken('Oso andino 2', holder))).toBeVisible();
    await user.type(codeField(), '0');

    expect(screen.queryByText(TEXTS.codeTaken('Oso andino 2', holder))).toBeNull();
  });

  it('sends no earlier file when the next one cannot be read (E5)', async () => {
    const { api, user } = await startBear();
    await user.upload(uploaded('left'), file('buena.jpg'));
    await screen.findByText('buena.jpg');

    await user.upload(screen.getByLabelText(TEXTS.chooseOther('left')), file('dañada.jpg'));
    await screen.findByRole('alert');
    await user.click(save());

    await screen.findByRole('heading', { level: 1, name: 'Oso andino 4' });
    expect(draftsSent(api)).toEqual([expect.objectContaining({ photos: [] })]);
  });

  it('reads again a file that she chooses twice', async () => {
    const decodes = vi.fn().mockResolvedValueOnce(false).mockResolvedValue(true);
    const { user } = await startNew(new FakeCatalogue(), { tools: { ...FAKE_TOOLS, decodes } });
    const chosen = file('foto.jpg');
    await user.upload(uploaded('left'), chosen);
    await screen.findByRole('alert');

    // The box of the refused file has a button of the same name, so the field is asked for.
    const field = screen.getByLabelText(TEXTS.chooseOther('left'), { selector: 'input' });
    const opens = vi.spyOn(field, 'click');
    await user.click(screen.getByRole('button', { name: TEXTS.chooseOther('left') }));
    expect(opens).toHaveBeenCalled();
    await user.upload(field, chosen);

    await waitFor(() => {
      expect(screen.queryByRole('alert')).toBeNull();
    });
  });

  it('holds «Guardar» while it reads a file, and lets a later choice win', async () => {
    const { ends, tools } = heldDecodings();
    const { api, user } = await startBear(new FakeCatalogue(), { tools });
    await user.upload(uploaded('left'), file('lenta.jpg'));
    expect(screen.getByText(TEXTS.readingPhoto)).toBeVisible();
    await user.click(save());
    expect(draftsSent(api)).toEqual([]);

    await user.upload(screen.getByLabelText(TEXTS.chooseOther('left')), file('rapida.jpg'));
    await act(async () => {
      ends[1]?.(true);
      await Promise.resolve();
    });
    await act(async () => {
      ends[0]?.(true);
      await Promise.resolve();
    });
    await user.click(save());

    await screen.findByRole('heading', { level: 1, name: 'Oso andino 4' });
    expect(draftsSent(api)).toEqual([
      expect.objectContaining({
        photos: [{ file: '/discos/antiguo/rapida.jpg', flank: 'left' }],
      }),
    ]);
  });

  it('says that the individual was saved when it cannot read it back', async () => {
    const { api, user } = await startBear();
    api.refusing.set('/annotation/get_individual_by_code', undefined);

    await user.click(save());

    expect(await screen.findByText(TEXTS.created('Oso andino 4'))).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(await card('Oso andino 4')).toBeVisible();
  });
});

describe('the files and sightings of an individual', () => {
  const firstSighting = (
    api: FakeCatalogue,
    media: readonly {
      readonly state?: 'erased' | 'retained' | 'in the recycle bin' | 'lost' | 'unreadable';
      readonly here?: boolean;
    }[],
  ) => {
    const bear = api.kept('oso-1');
    bear.sightings = bear.sightings.slice(0, 1).map((each) => ({
      ...each,
      media: media.map(({ state, here = true }, index) => ({
        medium: `m-${String(index)}`,
        file_state: state ?? 'available',
        erase_reason: state === 'erased' ? 'Mostraba un rostro.' : null,
        on_this_computer: state === undefined && here,
      })),
    }));
  };
  const sightingMedium = { name: /^Archivo de EST07/u };
  const openMedia = () => screen.getByRole('button', { name: /^Ver los archivos/u });

  it('draws a photo in the row and every file, mark or clip, when she opens it (V3)', async () => {
    const api = new FakeCatalogue();
    firstSighting(api, [{ state: 'erased' }, {}, { state: 'retained' }, {}]);
    api.clips.add('m-3');

    const { user } = await openCard('Oso andino 1', api);
    expect(await screen.findAllByRole('img', sightingMedium)).toHaveLength(1);
    expect(screen.queryByText(TEXTS.marksOfFile.erased)).toBeNull();
    await user.click(openMedia());

    expect(screen.getByText(TEXTS.marksOfFile.erased)).toBeVisible();
    expect(screen.getByText(TEXTS.eraseReason('Mostraba un rostro.'))).toBeVisible();
    expect(screen.getByText(TEXTS.marksOfFile.retained)).toBeVisible();
    await waitFor(() => {
      expect(screen.getByLabelText(/^Archivo de EST07/u, { selector: 'video' })).toBeVisible();
    });
  });

  it('draws a short mark in the row of a sighting whose files are all marked', async () => {
    const api = new FakeCatalogue();
    firstSighting(api, [{ state: 'erased' }]);

    await openCard('Oso andino 1', api);

    expect(screen.getByText(TEXTS.marksOfFile.erased)).toBeVisible();
    expect(screen.queryByText(TEXTS.eraseReason('Mostraba un rostro.'))).toBeNull();
  });

  it.each([
    ['the first is erased', [{ state: 'erased' }, { here: false }] as const],
    ['the first is here', [{}, { here: false }] as const],
  ])('names a sighting with a file away although %s (E6)', async (_, media) => {
    const api = new FakeCatalogue();
    firstSighting(api, media);
    api.offline = true;

    await openCard('Oso andino 1', api);

    expect(await screen.findByText(TEXTS.notHere)).toBeVisible();
  });

  it('shows a sighting with no height band by its station', async () => {
    const api = new FakeCatalogue();
    const bear = api.kept('oso-1');
    bear.sightings = bear.sightings.slice(0, 1).map((each) => ({ ...each, height_band: null }));

    await openCard('Oso andino 1', api);

    expect(screen.getByText('EST07')).toBeVisible();
  });

  it.each([
    [0, undefined],
    [3, '3 secuencias tienen respuestas'],
  ])('says how many sequences wait for an answer: %i', async (pending, start) => {
    const api = new FakeCatalogue();
    api.kept('oso-1').pending = pending;

    await openCard('Oso andino 1', api);

    const notice = screen.queryByText(/campo aún no es Final|campos se responden/u);
    expect(notice?.textContent.slice(0, start?.length)).toBe(start);
  });

  it('says that a flank never photographed has no photo, and that it lost none', async () => {
    await openCard('Oso andino 2');

    expect(figure('Lado derecho')).toHaveTextContent(TEXTS.noFlankPhoto);
    expect(screen.queryByText(TEXTS.lostFlank('right'))).toBeNull();
    // Its first version has no older one to tell of.
    expect(screen.queryByText(TEXTS.olderVersions)).toBeNull();
  });

  it.each(['in the recycle bin', 'retained'] as const)(
    'gives a file that is %s to a coordinator, and only its mark to others (V3)',
    async (state) => {
      const marked = () => {
        const api = new FakeCatalogue();
        const bear = api.kept('oso-1');
        bear.photos = bear.photos.map((p) =>
          p.flank === 'right' ? { ...p, file_state: state } : p,
        );
        firstSighting(api, [{ state }]);
        return api;
      };
      const cardOfBear = async () => (await card('Oso andino 1')).closest('li') as HTMLElement;
      const other = open(marked());
      const listed = await cardOfBear();
      expect(listed).toHaveTextContent(TEXTS.marksOfFile[state]);
      expect(listed).not.toHaveTextContent(TEXTS.markNotes[state]);
      await other.user.click(await card('Oso andino 1'));
      // The photo of the right flank says the sentence, and the sighting's row does not.
      expect(await screen.findByText(TEXTS.markNotes[state])).toBeVisible();
      expect(screen.getByText(TEXTS.lostFlank('right'))).toBeVisible();
      await other.user.click(openMedia());
      expect(screen.getAllByText(TEXTS.markNotes[state])).toHaveLength(2);
      cleanup();

      const api = marked();
      api.coordinator = true;
      const { user } = open(api, { person: EXPERT_COORDINATOR });
      expect(await within(await cardOfBear()).findByRole('img')).toBeVisible();
      expect(screen.queryByText(TEXTS.keptAside[state])).toBeNull();
      await user.click(await card('Oso andino 1'));
      const right = { name: `${TEXTS.mediumOf('Oso andino 1')}, lado derecho` };
      expect(await screen.findByRole('img', right)).toBeVisible();
      expect(await screen.findByRole('img', sightingMedium)).toBeVisible();
      expect(screen.getAllByText(TEXTS.keptAside[state])).toHaveLength(1);
      expect(screen.queryByText(TEXTS.lostFlank('right'))).toBeNull();
      await user.click(openMedia());
      expect(screen.getAllByText(TEXTS.keptAside[state])).toHaveLength(2);
      await user.click(screen.getByRole('button', { name: TEXTS.edit }));
      const dialog = within(await screen.findByRole('dialog'));
      await waitFor(() => {
        expect(dialog.getAllByRole('img')).toHaveLength(2);
      });
      expect(dialog.getByText(TEXTS.keptAside[state])).toBeVisible();
    },
  );

  const lostRight = (gone: boolean) => {
    const api = new FakeCatalogue();
    const bear = api.kept('oso-1');
    bear.photos = bear.photos.map((p) => (p.flank === 'right' ? { ...p, file_state: 'lost' } : p));
    if (gone) {
      api.gone.add('photo-1-right');
    }
    return api;
  };

  it('asks for a lost file, and keeps its word when the cloud store no longer has it', async () => {
    const api = lostRight(true);

    await openCard('Oso andino 1', api);

    expect(await screen.findByText(TEXTS.marksOfFile.lost)).toBeVisible();
    expect(await screen.findByText(TEXTS.lostFlank('right'))).toBeVisible();
    expect(sent(api, '/media/get_medium')).toContainEqual(
      expect.objectContaining({ medium: 'photo-1-right' }),
    );
  });

  it('says of no flank that it lost its photos while the page shows one of them (V3)', async () => {
    const api = lostRight(false);
    const bear = api.kept('oso-1');
    bear.photos = bear.photos.flatMap((p) =>
      p.flank === 'right'
        ? [p, { ...p, medium: 'erased-right', best: false, file_state: 'erased' }]
        : [p],
    );

    await openCard('Oso andino 1', api);

    const right = { name: `${TEXTS.mediumOf('Oso andino 1')}, lado derecho` };
    expect(await screen.findByRole('img', right)).toBeVisible();
    expect(screen.queryByText(TEXTS.lostFlank('right'))).toBeNull();
  });

  it('offers no change of the list photo under a marked file (V3)', async () => {
    const api = new FakeCatalogue();
    const bear = api.kept('oso-1');
    bear.photos = bear.photos.map((p) => (p.flank === 'left' ? { ...p, file_state: 'erased' } : p));

    await openCard('Oso andino 1', api);

    expect(screen.queryByText(TEXTS.notInList)).toBeNull();
  });

  it.each([
    ['lost', TEXTS.marksOfFile.lost],
    ['unreadable', TEXTS.marksOfFile.unreadable],
  ] as const)(
    'draws a photo beside a %s file, and alone says its word and waits for nothing (E6)',
    async (state, word) => {
      const holding = (media: Parameters<typeof firstSighting>[1]) => {
        const api = new FakeCatalogue();
        firstSighting(api, media);
        api.gone.add('m-0');
        return api;
      };
      await openCard('Oso andino 1', holding([{ state }, {}]));
      expect(await screen.findByRole('img', sightingMedium)).toBeVisible();
      cleanup();

      await openCard('Oso andino 1', holding([{ state }]));

      expect(await screen.findByText(word)).toBeVisible();
      // The row learns that the read failed one effect after it draws the word.
      await act(() => Promise.resolve());
      expect(screen.queryByText(TEXTS.notHere)).toBeNull();
    },
  );
});

describe('a call that fails', () => {
  const refusingFrom = (path: OperationPath) => {
    const api = new FakeCatalogue();
    api.refusing.set(path, undefined);
    return api;
  };

  it.each(['/annotation/list_characteristics', '/annotation/list_individuals'] as const)(
    'says why the catalogue cannot be read when %s fails, and reads it again',
    async (path) => {
      const api = refusingFrom(path);
      const { user } = open(api);
      expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);

      api.refusing.delete(path);
      await user.click(screen.getByRole('button', { name: TEXTS.retry }));

      expect(await card('Oso andino 1')).toBeVisible();
    },
  );

  it('says why an individual cannot be opened, and goes back to the list', async () => {
    const { user } = open(refusingFrom('/annotation/get_individual_detail'));
    await user.click(await card('Oso andino 1'));
    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);

    await user.click(screen.getByRole('button', { name: TEXTS.back }));

    expect(await card('Oso andino 1')).toBeVisible();
  });

  it.each([
    ['/annotation/get_individual', [TEXTS.edit]],
    ['/annotation/get_individual_use', [TEXTS.delete]],
    ['/annotation/delete_individual', [TEXTS.delete, TEXTS.confirmDelete]],
  ] as const)('says why %s gave nothing', async (path, buttons) => {
    const api = new FakeCatalogue();
    const { user } = await openCard('Oso andino 3', api);
    api.refusing.set(path, undefined);

    for (const name of buttons) {
      await user.click(await screen.findByRole('button', { name }));
    }

    expect(await screen.findByText(FAILURE_TEXTS.unavailable)).toBeVisible();
    // A confirmation left open would stand over the reason and take a second press.
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it.each(['/annotation/list_individuals', '/annotation/get_code_proposal'] as const)(
    'says why no code is proposed when %s fails',
    async (path) => {
      const api = new FakeCatalogue();
      const { user } = await startNew(api);
      api.refusing.set(path, undefined);

      await chooseSpecies(user, 'Oso andino');

      expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
    },
  );

  it.each(['/annotation/create_individual', '/annotation/create_characteristic'] as const)(
    'keeps the dialog and says why when %s fails',
    async (path) => {
      const { api, user } = await startBear();
      api.refusing.set(path, undefined);

      await user.click(screen.getByRole('button', { name: TEXTS.addCharacteristic }));
      await user.type(screen.getByRole('textbox', { name: TEXTS.newWording }), 'cola corta');
      await user.click(
        path === '/annotation/create_individual'
          ? save()
          : screen.getByRole('button', { name: TEXTS.add }),
      );

      expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
      expect(screen.getByRole('dialog')).toBeVisible();
    },
  );

  it('never calls a list empty that it could not read, and asks for it again', async () => {
    const api = new FakeCatalogue();
    const { user } = await startNew(api);
    api.refusing.set('/annotation/list_characteristics', undefined);
    await chooseSpecies(user, 'Oso andino');
    await screen.findByRole('button', { name: TEXTS.retry });
    expect(screen.queryByText(TEXTS.emptyList)).toBeNull();

    api.refusing.delete('/annotation/list_characteristics');
    await user.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByRole('button', { name: 'mancha en la oreja' })).toBeVisible();
  });
});

describe('the top bar', () => {
  it('ends with the code of the open individual', async () => {
    const onBar = vi.fn();
    const user = userEvent.setup();
    render(
      <LocalApiProvider api={new FakeCatalogue()}>
        <ScreenBarHost onBar={onBar}>
          <Individuals person={EXPERT} tools={FAKE_TOOLS} />
        </ScreenBarHost>
      </LocalApiProvider>,
    );

    await user.click(await card('Oso andino 1'));
    await screen.findByRole('heading', { level: 1, name: 'Oso andino 1' });

    expect(onBar).toHaveBeenLastCalledWith({ crumbs: [{ label: 'Oso andino 1' }] });
  });
});

// Each decoding ends inside act, so that the dialog has drawn its result before the next step.
const endDecoding = (end: ((readable: boolean) => void) | undefined) =>
  act(async () => {
    end?.(true);
    await Promise.resolve();
  });

describe('the dialogs while their reads run or their choices change', () => {
  it('holds «Guardar» of the edit dialog until it has read every file (E7)', async () => {
    const { ends, tools } = heldDecodings();
    const { api, user } = await openCard('Oso andino 1', new FakeCatalogue(), { tools });
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    await screen.findByRole('dialog');
    await user.upload(uploaded('left'), file('una.jpg'));
    await user.upload(uploaded('right'), file('otra.jpg'));
    await endDecoding(ends[0]);
    await user.click(save());
    expect(sent(api, '/annotation/update_individual')).toEqual([]);

    await endDecoding(ends[1]);
    await user.click(save());

    await waitFor(() => {
      expect(sent(api, '/annotation/update_individual')).toHaveLength(1);
    });
  });

  it('shows an earlier photo after a refused file, and beside a new one only while kept', async () => {
    const { user } = await openCard('Oso andino 1');
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    await screen.findByRole('dialog');
    const earlier = () => screen.queryByRole('radio', { name: TEXTS.showInList('left', 1, 1) });

    await user.upload(uploaded('left'), file('dañada.jpg'));
    await screen.findByRole('alert');
    expect(earlier()).not.toBeNull();
    const field = screen.getByLabelText(TEXTS.chooseOther('left'), { selector: 'input' });
    await user.upload(field, file('buena.jpg'));
    await screen.findByText('buena.jpg');
    expect(earlier()).toBeNull();
    await user.click(screen.getByRole('checkbox', { name: TEXTS.keepPrevious('left') }));

    expect(earlier()).not.toBeNull();
  });

  it('starts each act on the list of characteristics afresh (V4)', async () => {
    const { user } = await startBear();
    const press = (name: string) => user.click(screen.getByRole('button', { name }));
    const other = { name: TEXTS.correct('marcas de anteojos pálidas') };
    await screen.findByRole('button', { name: 'mancha en la oreja' });

    await press(TEXTS.correctList);
    await press(TEXTS.correct('mancha en la oreja'));
    // The wording that she corrects stands alone.
    expect(screen.queryByRole('button', other)).toBeNull();
    await press(TEXTS.addCharacteristic);
    expect(screen.getByRole('textbox', { name: TEXTS.newWording })).toHaveValue('');
    await press(TEXTS.correctList);
    await press(TEXTS.correct('mancha en la oreja'));
    await press(TEXTS.correctList);

    expect(screen.getByRole('button', other)).toBeVisible();
  });

  it('offers no correction of a list with no characteristic', async () => {
    const api = new FakeCatalogue();
    api.lists.set(TAPIR, []);
    const { user } = await startNew(api);

    await chooseSpecies(user, 'Tapir de montaña');

    expect(await screen.findByText(TEXTS.emptyList)).toBeVisible();
    expect(screen.queryByRole('button', { name: TEXTS.correctList })).toBeNull();
  });

  it('offers to keep no earlier photo of a flank that has none', async () => {
    const { user } = await openCard('Oso andino 2');
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    await screen.findByRole('dialog');

    await user.upload(uploaded('right'), file('derecha.jpg'));
    await screen.findByText('derecha.jpg');

    expect(screen.queryByRole('checkbox', { name: TEXTS.keepPrevious('right') })).toBeNull();
  });

  it('closes the edit dialog and saves nothing when she changed nothing', async () => {
    const { api, user } = await openCard('Oso andino 1');
    await user.click(screen.getByRole('button', { name: TEXTS.edit }));
    await screen.findByRole('dialog');

    await user.click(save());

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(sent(api, '/annotation/update_individual')).toEqual([]);
  });

  it('takes the note of the last act away when she starts a new individual', async () => {
    const { user } = await openCard('Oso andino 3');
    await user.click(screen.getByRole('button', { name: TEXTS.delete }));
    await user.click(await screen.findByRole('button', { name: TEXTS.confirmDelete }));
    await screen.findByText(TEXTS.removed('Oso andino 3', true));

    await user.click(await screen.findByRole('button', { name: TEXTS.create }));

    expect(screen.queryByText(TEXTS.removed('Oso andino 3', true))).toBeNull();
  });

  it('opens the file picker from the button of a flank with no file yet', async () => {
    const { user } = await startNew();
    const field = screen.getByLabelText(TEXTS.chooseFile('left'), { selector: 'input' });
    const opens = vi.spyOn(field, 'click');

    await user.click(screen.getByRole('button', { name: TEXTS.chooseFile('left') }));

    expect(opens).toHaveBeenCalled();
  });

  it('says that it reads the list, and never meanwhile that the list is empty', async () => {
    const api = new FakeCatalogue();
    const { user } = await startNew(api);
    api.hold('/annotation/list_characteristics');

    await chooseSpecies(user, 'Oso andino');

    expect(screen.getByText(TEXTS.readingList)).toBeVisible();
    expect(screen.queryByText(TEXTS.emptyList)).toBeNull();
  });

  it('drops the list and the editor of the species that she leaves', async () => {
    const api = new FakeCatalogue();
    const { user } = await startBear(api);
    await screen.findByRole('button', { name: 'mancha en la oreja' });
    await user.click(screen.getByRole('button', { name: TEXTS.addCharacteristic }));
    api.hold('/annotation/list_characteristics');

    await chooseSpecies(user, 'Tapir de montaña');

    expect(screen.queryByRole('button', { name: 'mancha en la oreja' })).toBeNull();
    expect(screen.queryByRole('textbox', { name: TEXTS.newWording })).toBeNull();
  });

  it('forgets a failed proposal and a taken code when she changes the species (E1)', async () => {
    const api = new FakeCatalogue();
    const { user } = await startNew(api);
    api.refusing.set('/annotation/list_individuals', undefined);
    await chooseSpecies(user, 'Oso andino');
    await screen.findByRole('alert');
    api.refusing.delete('/annotation/list_individuals');
    await chooseSpecies(user, 'Tapir de montaña');
    expect(screen.queryByRole('alert')).toBeNull();
    await user.clear(codeField());
    await user.type(codeField(), 'Tapir 1');
    await user.click(save());
    await screen.findByRole('button', { name: TEXTS.takeCode('Tapir 2') });

    await chooseSpecies(user, 'Oso andino');

    expect(screen.queryByText(TEXTS.codeTaken('Tapir 1', 'Confirmed'))).toBeNull();
    expect(screen.queryByRole('button', { name: TEXTS.takeCode('Tapir 2') })).toBeNull();
  });

  it('drops a code taken from the offer when she changes the species (E1)', async () => {
    const api = new FakeCatalogue();
    const { user } = await startBear(api);
    // Another computer takes the proposed code while the dialog is open.
    api.individuals.push({ ...api.kept('oso-2'), individual: 'oso-4', code: 'Oso andino 4' });
    await user.click(save());
    await user.click(await screen.findByRole('button', { name: TEXTS.takeCode('Oso andino 5') }));

    await chooseSpecies(user, 'Tapir de montaña');

    await waitFor(() => {
      expect(codeField()).toHaveValue('Tapir 2');
    });
  });

  it('says why no next code comes for a taken one (E1)', async () => {
    const { api, user, code } = await startBear();
    api.refusing.set('/annotation/get_code_proposal', undefined);

    await user.clear(code);
    await user.type(code, 'Oso andino 2');
    await user.click(save());

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
  });

  it('says that PACHA proposes a code only beside the code that it proposed', async () => {
    const api = new FakeCatalogue();
    api.individuals.splice(3);
    const { user, code } = await startBear(api);
    expect(screen.getByText(TEXTS.codeHint)).toBeVisible();
    await user.type(code, '0');
    expect(screen.queryByText(TEXTS.codeHint)).toBeNull();

    // No tapir is left, so PACHA proposes none, and the bear's proposal is no tapir's.
    await chooseSpecies(user, 'Tapir de montaña');
    await user.clear(codeField());
    await user.type(codeField(), 'Oso andino 4');

    expect(screen.queryByText(TEXTS.codeHint)).toBeNull();
  });

  it('narrows a species by every pressed word of its own list', async () => {
    const { user } = open();

    await user.click(await screen.findByRole('button', { name: 'mancha en la oreja' }));
    await user.click(screen.getByRole('button', { name: 'marcas de anteojos pálidas' }));

    // No bear carries both, although one carries each.
    expect(await screen.findByText(TEXTS.noneMatch)).toBeVisible();
    expect(screen.queryByText(TEXTS.emptySpecies)).toBeNull();
  });
});
