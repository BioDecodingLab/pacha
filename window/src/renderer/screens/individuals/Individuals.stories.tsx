/**
 * The states of the catalogue of individuals inside the application frame, with a fake core that
 * answers as UC-49's scenarios do. The journeys of `e2e/individuals.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { bytesOfBase64 } from '../annotate-sequence/sequence-view.ts';
import {
  ANNOTATOR,
  EXPERT,
  EXPERT_COORDINATOR,
  FAKE_TOOLS,
  FakeCatalogue,
  PICTURE,
} from './fixtures.ts';
import { Individuals, type IndividualsProps } from './Individuals.tsx';
import { TEXTS } from './texts.ts';

interface StoryProps extends IndividualsProps {
  /** The fake core of the story, made for each opening, so one story never sees another's acts. */
  readonly makeApi: () => FakeCatalogue;
}

const INDIVIDUALS_ID = screenId('individuos');

function IndividualsInFrame({ makeApi, ...props }: StoryProps): ReactNode {
  const [api] = useState(makeApi);
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(INDIVIDUALS_ID).map((route) =>
          route.id === INDIVIDUALS_ID
            ? { ...route, Screen: () => <Individuals {...props} /> }
            : route,
        ),
      ),
  );
  return (
    <ApplicationFrame
      routes={routes}
      api={api}
      person={{ name: 'Beatriz Lozano', roles: 'Experto', tone: AvatarTone.Amber }}
    />
  );
}

const changed = (change: (api: FakeCatalogue) => void) => (): FakeCatalogue => {
  const api = new FakeCatalogue();
  change(api);
  return api;
};

const meta = {
  title: 'Screens/Individuals',
  component: IndividualsInFrame,
  parameters: { layout: 'fullscreen' },
  args: { makeApi: () => new FakeCatalogue(), person: EXPERT, tools: FAKE_TOOLS },
  beforeEach: () => {
    window.location.hash = `#/${INDIVIDUALS_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof IndividualsInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

// The dialogs render in a portal at the end of the page, outside the story's canvas.
const page = () => within(document.body);

const press = async (name: string | RegExp): Promise<void> => {
  await userEvent.click(await page().findByRole('button', { name }));
};

/** The list by species (main.retrieve). */
export const List: Story = {};

/** The catalogue for a person who is not an expert. */
export const NotExpert: Story = { args: { person: ANNOTATOR } };

/** The core has not built the reads of the species field yet. */
export const NotBuilt: Story = {
  args: {
    makeApi: changed((api) => {
      api.notBuilt = true;
    }),
  },
};

/** One individual with its photos, characteristics, version and sightings. */
export const Detail: Story = { args: { initial: 'oso-1' } };

/** An erased photo and a flank that has no photo left to open (V3). */
export const Erased: Story = {
  args: {
    initial: 'oso-1',
    makeApi: changed((api) => {
      const bear = api.kept('oso-1');
      bear.photos = bear.photos.map((photo) =>
        photo.flank === 'right'
          ? {
              ...photo,
              file_state: 'erased',
              erase_reason: 'un guardaparque pidió borrar la foto, porque mostraba su cara.',
            }
          : photo,
      );
    }),
  },
};

/** Two sightings whose media are not on this computer, without a connection (E6). */
export const Offline: Story = {
  args: {
    initial: 'oso-1',
    makeApi: changed((api) => {
      api.offline = true;
      const bear = api.kept('oso-1');
      bear.sightings = bear.sightings.map((sighting, index) =>
        index < 2
          ? sighting
          : {
              ...sighting,
              media: sighting.media.map((medium) => ({ ...medium, on_this_computer: false })),
            },
      );
    }),
  },
};

/** The dialog of a new individual, with the proposed code (main.create). */
export const New: Story = {
  play: async () => {
    await press(TEXTS.create);
    await userEvent.click(page().getByRole('combobox', { name: TEXTS.species }));
    await userEvent.click(await page().findByRole('option', { name: 'Oso andino' }));
    await page().findByRole('button', { name: 'mancha en la oreja' });
  },
};

/** The code she typed is already in use, and PACHA proposes the next one (E1). */
export const CodeTaken: Story = {
  play: async (context) => {
    await New.play?.(context);
    const code = page().getByRole('textbox', { name: TEXTS.code });
    await userEvent.clear(code);
    await userEvent.type(code, 'Oso andino 2');
    await press(TEXTS.save);
    await page().findByText(TEXTS.codeTaken('Oso andino 2', 'Confirmed'));
  },
};

/** A new individual's photo that cannot be read as an image (E5). */
export const Unreadable: Story = {
  play: async (context) => {
    await New.play?.(context);
    await userEvent.upload(
      page().getByLabelText(TEXTS.chooseFile('right')),
      new File(['x'], 'foto_dañada.jpg', { type: 'image/jpeg' }),
    );
    await page().findByText(TEXTS.unreadableFile);
  },
};

/** The edit dialog with the photos the individual has (main.update). */
export const Edit: Story = {
  args: { initial: 'oso-1' },
  play: async () => {
    await press(TEXTS.edit);
    await page().findByRole('button', { name: 'mancha en la oreja' });
  },
};

/** Sightings and an answer name the individual, so PACHA does not delete it (E2). */
export const Refused: Story = {
  args: { initial: 'oso-1' },
  play: async () => {
    await press(TEXTS.delete);
    await page().findByRole('dialog');
  },
};

/** The confirmation before an unused individual leaves the list (main.delete). */
export const Confirm: Story = {
  args: { initial: 'oso-3' },
  play: async () => {
    await press(TEXTS.delete);
    await page().findByRole('dialog');
  },
};

/** Another change reached the core first, so the page shows the individual as it is now (E3). */
export const Stale: Story = {
  args: {
    initial: 'oso-1',
    makeApi: changed((api) => {
      api.changedMeanwhile = true;
    }),
  },
  play: async () => {
    await press(TEXTS.edit);
    await userEvent.type(
      await page().findByRole('textbox', { name: /Descripción/u }),
      ' Corregida.',
    );
    await press(TEXTS.save);
    await page().findByText(TEXTS.changedMeanwhile('Oso andino 1'));
  },
};

// The left photo goes to «Papelera» and the coordinators keep the right one.
const keepBothAside = (api: FakeCatalogue): void => {
  const bear = api.kept('oso-1');
  bear.photos = bear.photos.map((photo) => ({
    ...photo,
    file_state: photo.flank === 'left' ? 'in the recycle bin' : 'retained',
  }));
};

/** A photo in «Papelera» and one kept by the coordinators, for an expert who is not one (V3). */
export const KeptAside: Story = {
  args: { initial: 'oso-1', makeApi: changed(keepBothAside) },
};

/** The same two photos for an expert who also coordinates, who sees each one (V3). */
export const Coordinator: Story = {
  args: {
    initial: 'oso-1',
    person: EXPERT_COORDINATOR,
    makeApi: changed((api) => {
      api.coordinator = true;
      keepBothAside(api);
    }),
  },
};

/** A sighting whose only file was erased, with its short mark in the row (V3). */
export const MarkedSighting: Story = {
  args: {
    initial: 'oso-1',
    makeApi: changed((api) => {
      const bear = api.kept('oso-1');
      bear.sightings = bear.sightings.map((sighting, index) =>
        index > 0
          ? sighting
          : {
              ...sighting,
              media: [
                {
                  medium: 'erased-medium',
                  file_state: 'erased',
                  erase_reason: 'Mostraba la cara de una persona.',
                  on_this_computer: false,
                },
              ],
            },
      );
    }),
  },
};

/** A photo that shows a person, so it is not public (main.update.2). */
export const NotPublic: Story = {
  args: {
    initial: 'oso-1',
    makeApi: changed((api) => {
      const bear = api.kept('oso-1');
      bear.photos = bear.photos.map((photo) =>
        photo.flank === 'left' ? { ...photo, file_public: false } : photo,
      );
    }),
  },
};

/** The species' list cannot be read, so the dialog says why and offers to ask again. */
export const ListFailed: Story = {
  args: {
    initial: 'oso-1',
    makeApi: () => {
      const api = new FakeCatalogue();
      const call = api.call.bind(api);
      // The page read the list before the dialog opened, so only the dialog's read is refused.
      api.call = (path, input) => {
        if (
          path === '/annotation/list_characteristics' &&
          document.querySelector('[role="dialog"]') !== null
        ) {
          api.refusing.set(path, undefined);
        }
        return call(path, input);
      };
      return api;
    },
  },
  play: async () => {
    await press(TEXTS.edit);
    await page().findByRole('button', { name: TEXTS.retry });
  },
};

/** The expert adds a characteristic that is already on the species' list (V4). */
export const AlreadyListed: Story = {
  play: async (context) => {
    await New.play?.(context);
    await press(TEXTS.addCharacteristic);
    await userEvent.type(
      page().getByRole('textbox', { name: TEXTS.newWording }),
      'mancha en la oreja',
    );
    await press(TEXTS.add);
    await page().findByText(TEXTS.alreadyListed('mancha en la oreja'));
  },
};

/** The expert corrects the wording of a characteristic (V4). */
export const Correct: Story = {
  play: async (context) => {
    await New.play?.(context);
    await press(TEXTS.correctList);
    await press(TEXTS.correct('mancha en la oreja'));
    await page().findByRole('textbox', { name: TEXTS.wordingOf('mancha en la oreja') });
  },
};

const photoFile = (name: string): File =>
  new File([bytesOfBase64(PICTURE)], name, { type: 'image/png' });

/** A new photo of a flank, with the earlier one kept beside it (main.update). */
export const EditNewFile: Story = {
  args: { initial: 'oso-1' },
  play: async (context) => {
    await Edit.play?.(context);
    await userEvent.upload(
      page().getByLabelText(TEXTS.chooseFile('left')),
      photoFile('foto_nueva.png'),
    );
    await userEvent.click(
      await page().findByRole('checkbox', { name: TEXTS.keepPrevious('left') }),
    );
  },
};

/** A photo added to an individual that cannot be read as an image (E7). */
export const EditUnreadable: Story = {
  args: { initial: 'oso-1' },
  play: async (context) => {
    await Edit.play?.(context);
    await userEvent.upload(
      page().getByLabelText(TEXTS.chooseFile('left')),
      new File(['x'], 'foto_dañada.jpg', { type: 'image/jpeg' }),
    );
    await page().findByText(TEXTS.unreadableFile);
  },
};

/** The list after an unused individual was removed, with the note on its species (main.delete). */
export const Removed: Story = {
  args: { initial: 'oso-3' },
  play: async () => {
    await press(TEXTS.delete);
    await press(TEXTS.confirmDelete);
    await page().findByText(TEXTS.removed('Oso andino 3', true));
  },
};

export const NoSpeciesListed: Story = {
  args: { makeApi: changed((api) => (api.identified = [])) },
  play: async () => {
    await expect(await page().findByRole('link', { name: TEXTS.toSpeciesList })).toBeVisible();
  },
};
