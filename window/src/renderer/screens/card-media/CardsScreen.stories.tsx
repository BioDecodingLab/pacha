/**
 * The states of the views of «Tarjetas y medios» beyond the import of one card, each in the
 * application frame at its own address, with a fake core (D-1106, D-1117).
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import type {
  LocalApi,
  OperationInput,
  OperationPath,
  OperationResult,
} from '../../api/local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { COORDINATOR } from '../import-card/fixtures.ts';
import { rememberArchive } from './archive-memory.ts';
import { ANSWERED, ARCHIVE_RESULT, CARD_SEQUENCES, cardsApi, done, refused } from './fixtures.ts';

const routes = new RouteTable(storyRows(screenId('tarjetas')));

interface ScreenStoryProps {
  /** The fake core behind the screen. */
  readonly api: LocalApi;
}

function ScreenStory({ api }: ScreenStoryProps): ReactNode {
  return (
    <CurrentPersonProvider person={COORDINATOR}>
      <ApplicationFrame
        routes={routes}
        api={api}
        person={{ name: 'Nora Salcedo', roles: 'Coordinadora', tone: AvatarTone.Amber }}
      />
    </CurrentPersonProvider>
  );
}

const meta = {
  title: 'Screens/Card media',
  component: ScreenStory,
  args: { api: cardsApi() },
  beforeEach: () => {
    // An archive that another story imported would add its button to the first step.
    rememberArchive(COORDINATOR, undefined);
    window.location.hash = '#/tarjetas';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ScreenStory>;

export default meta;
type Story = StoryObj<typeof meta>;

async function openTab(element: HTMLElement, name: string): Promise<void> {
  await userEvent.click(await within(element).findByRole('tab', { name }));
}

async function openCard(element: HTMLElement): Promise<void> {
  await openTab(element, 'Importaciones hechas');
  const canvas = within(element);
  await userEvent.click(await canvas.findByRole('button', { name: /^Ver medios de la tarjeta/ }));
  await canvas.findByRole('heading', { level: 2, name: /20 sep 2025, según la cámara$/ });
}

// Opens the move of the whole card and picks ST06; the dialog is drawn in a portal, outside the
// story's own element.
async function moveToTarget(element: HTMLElement): Promise<HTMLElement> {
  await openCard(element);
  await userEvent.click(within(element).getByRole('button', { name: 'Mover medios' }));
  const body = within(document.body);
  const dialog = await body.findByRole('dialog');
  await userEvent.click(
    within(dialog).getByRole('combobox', { name: 'A qué despliegue pertenecen' }),
  );
  await userEvent.click(await body.findByRole('option', { name: /^ST06/ }));
  await within(dialog).findByRole('heading', { name: 'Qué pasa al mover' });
  return dialog;
}

/** The imports done of one campaign (UC-14 V3). */
export const Done: Story = {
  play: async ({ canvasElement }) => {
    await openTab(canvasElement, 'Importaciones hechas');
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('button', { name: /^Ver medios/ })).toBeVisible();
  },
};

/** The media of one card, by day (frame 137:13475). */
export const Card: Story = {
  play: async ({ canvasElement }) => {
    await openCard(canvasElement);
  },
};

/** A card whose camera dated its media outside the deployment (frame 137:13475). */
export const DatesOutsidePeriod: Story = {
  args: {
    api: cardsApi().answer(
      '/media/list_card_sequences',
      done(
        CARD_SEQUENCES.map((each) => ({
          ...each,
          start: '2026-09-20T14:12:18-05:00',
          end: '2026-09-20T14:12:18-05:00',
        })),
      ),
    ),
  },
  play: async ({ canvasElement }) => {
    await openTab(canvasElement, 'Importaciones hechas');
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: /^Ver medios de la tarjeta/ }));
    await expect(await canvas.findByText(/^Las fechas no caben/)).toBeVisible();
  },
};

/** Two media selected, with the bar that moves them. */
export const Selected: Story = {
  play: async ({ canvasElement }) => {
    await openCard(canvasElement);
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18' }));
    await userEvent.click(canvas.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18 (2)' }));
    await expect(canvas.getByText('2 seleccionados')).toBeVisible();
  },
};

/** The move of media that nobody answered, which regroups the sequences (V3). */
export const MoveUnanswered: Story = {
  play: async ({ canvasElement }) => {
    await moveToTarget(canvasElement);
  },
};

/** The move of answered sequences, which move whole (V12, frame 791:106769). */
export const MoveAnswered: Story = {
  args: {
    api: cardsApi().answer(
      '/media/get_media_move_warning',
      done({ sequences_with_answers: 38, sequences_in_open_batches: 20 }),
    ),
  },
  play: async ({ canvasElement }) => {
    await moveToTarget(canvasElement);
  },
};

/** What a move did, with the station that became protected (D-949). */
export const Moved: Story = {
  play: async ({ canvasElement }) => {
    const dialog = await moveToTarget(canvasElement);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Mover' }));
    const canvas = within(canvasElement);
    await expect(await canvas.findByText('Se movieron 4 medios a ST06.')).toBeVisible();
  },
};

async function readArchive(element: HTMLElement): Promise<void> {
  await openTab(element, 'Un archivo de muchas tarjetas');
  const canvas = within(element);
  await userEvent.type(canvas.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\Monitoreo');
  await userEvent.click(canvas.getByRole('button', { name: 'Leer el árbol de carpetas' }));
  await canvas.findByRole('heading', { name: 'Un despliegue por estación y periodo' });
}

/** A move whose result PACHA could not read. */
export const MoveResultUnread: Story = {
  args: { api: cardsApi().answer('/media/get_media_move_result', refused(501)) },
  play: async ({ canvasElement }) => {
    const dialog = await moveToTarget(canvasElement);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Mover' }));
    const canvas = within(canvasElement);
    await expect(await canvas.findByText(/^Los medios se movieron/)).toBeVisible();
  },
};

/** The first step of an archive: its folder (V9). */
export const Archive: Story = {
  play: async ({ canvasElement }) => {
    await openTab(canvasElement, 'Un archivo de muchas tarjetas');
  },
};

/** The proposal, with a new station, a card without visit and an unmatched folder (V11). */
export const Proposal: Story = {
  play: async ({ canvasElement }) => {
    await readArchive(canvasElement);
  },
};

/** The result, with a card that waits for her (D-684, frame 791:106368). */
export const ArchiveDone: Story = {
  play: async ({ canvasElement }) => {
    await readArchive(canvasElement);
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Importar 2 tarjetas' }));
    await canvas.findByRole('heading', { name: 'Archivo importado' });
  },
};

async function startImport(element: HTMLElement): Promise<void> {
  await readArchive(element);
  await userEvent.click(within(element).getByRole('button', { name: 'Importar 2 tarjetas' }));
}

/** The entries of Epicollect that she trims before PACHA registers a deployment (V11). */
export const ArchiveEntries: Story = {
  play: async ({ canvasElement }) => {
    await readArchive(canvasElement);
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /despliegue de ST07$/ }));
    await expect(
      await canvas.findByRole('heading', { name: 'Visitas de ST07 en Epicollect' }),
    ).toBeVisible();
  },
};

// A core whose archive task ends as cancelled once she cancels it, with one card discarded, so the
// keyboard journey walks from the copy to the cancelled archive (UC-14 V10).
function endingOnCancel(fake: FakeLocalApi): LocalApi {
  return {
    call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
      const answer = fake.call(path, input);
      if (path === '/desktop_shell/cancel_task') {
        fake
          .answer(
            '/media/get_archive_import_result',
            done({ ...ARCHIVE_RESULT, discarded_card: 'ST06_R2', removed_files: 1100 }),
          )
          .answer('/desktop_shell/get_background_task', done({ state: 'Cancelled' } as never));
        fake.announce(ShellList.BackgroundTasks);
      }
      return answer;
    },
    onListChanged: (listener) => fake.onListChanged(listener),
  };
}

/** The copy under way, with its progress and the cancel (frame 791:106368, step 4). */
export const ArchiveCopying: Story = {
  args: {
    api: endingOnCancel(
      cardsApi()
        .answer('/media/import_archive', { outcome: 'core-unavailable' })
        .answer(
          '/desktop_shell/get_background_task',
          done({ state: 'Running', units_done: 1, units_total: 2 } as never),
        ),
    ),
  },
  play: async ({ canvasElement }) => {
    await startImport(canvasElement);
    const canvas = within(canvasElement);
    await expect(await canvas.findByText('1 de 2 tarjetas listas')).toBeVisible();
  },
};

/** A cancelled archive, with the card that PACHA discarded (V10). */
export const ArchiveCancelled: Story = {
  args: {
    api: cardsApi()
      .answer(
        '/media/get_archive_import_result',
        done({ ...ARCHIVE_RESULT, discarded_card: 'ST06_R2', removed_files: 1100 }),
      )
      .answer('/desktop_shell/get_background_task', done({ state: 'Cancelled' } as never)),
  },
  play: async ({ canvasElement }) => {
    await startImport(canvasElement);
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('heading', { name: /cancelada$/ })).toBeVisible();
  },
};

/** An archive whose import stopped before it ended. */
export const ArchiveStopped: Story = {
  args: {
    api: cardsApi().answer(
      '/desktop_shell/get_background_task',
      done({ state: 'Failed' } as never),
    ),
  },
  play: async ({ canvasElement }) => {
    await startImport(canvasElement);
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByRole('heading', { name: 'La importación se detuvo' }),
    ).toBeVisible();
  },
};

/** A waiting card with the files that she decides on (UC-14 E7.1, D-684). */
export const WaitingCard: Story = {
  args: {
    api: cardsApi()
      .answer(
        '/media/get_archive_import_result',
        done({
          ...ARCHIVE_RESULT,
          waiting_cards: [{ card_label: 'ST03_R2', reason: 'OtherCameraFiles' }],
        }),
      )
      .answer(
        '/media/list_files_of_other_camera',
        done(
          [1, 2, 3].map((number) => ({
            file: `DCIM/IMG_000${String(number)}.JPG`,
            file_name: `IMG_000${String(number)}.JPG`,
            size_bytes: 1_200_000,
            time: `2025-09-2${String(number)}T06:1${String(number)}:00-05:00`,
            problem: 'FromAnotherCamera',
          })),
        ),
      ),
  },
  play: async ({ canvasElement }) => {
    await startImport(canvasElement);
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole('button', { name: /^Decidir sobre los archivos/ }),
    );
    await expect(await canvas.findByText(/^IMG_0001\.JPG/)).toBeVisible();
  },
};

/** The sweep once no blank is left (UC-16 V7). */
export const BlankNone: Story = {
  args: { api: cardsApi().answer('/annotation/get_next_blank', done(null)) },
  play: async ({ canvasElement }) => {
    await openTab(canvasElement, 'Repaso de vacías');
    const canvas = within(canvasElement);
    await expect(await canvas.findByText('No quedan vacías por repasar')).toBeVisible();
  },
};

/** A blank of the sweep, before she answers (UC-16 V7). */
export const Blank: Story = {
  play: async ({ canvasElement }) => {
    await openTab(canvasElement, 'Repaso de vacías');
    const canvas = within(canvasElement);
    await canvas.findByRole('heading', { name: 'Lo que el detector propuso' });
  },
};

/** The blank after she answered it, with the earlier answers. */
export const BlankAnswered: Story = {
  args: { api: cardsApi().answer('/annotation/get_answered_field', done(ANSWERED)) },
  play: async ({ canvasElement }) => {
    await openTab(canvasElement, 'Repaso de vacías');
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'Está vacía' }));
    await userEvent.click(canvas.getByRole('button', { name: 'Guardar la respuesta' }));
    await expect(await canvas.findByText('Tu respuesta quedó guardada.')).toBeVisible();
  },
};
