import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { CardsScreen } from '../card-media/CardsScreen.tsx';
import {
  anotherVisitPreview,
  COORDINATOR,
  HoldingLocalApi,
  CUT_RESULT,
  DELETED_DEPLOYMENT,
  done,
  FAILED_CLOCK,
  FOLDER,
  FOUND_REVISION,
  IN_OTHER_DEPLOYMENT,
  importTaskOf,
  mainFlowApi,
  mappingApi,
  OTHER_CAMERA_FILES,
  previewOf,
  RECORDED_ELSEWHERE,
  RECORDED_HERE,
  REPEATED_RESULT,
  resultOf,
  RETRIEVAL,
  SAME_NAME_FILES,
  SECOND_CAMERA_REVISION,
  UNMATCHED_FOLDER,
  WITHOUT_TIME_FILES,
} from './fixtures.ts';
import {
  alreadyImportedApi,
  FIRST_PHOTO,
  missingVisitsApi,
  NO_ROOM,
  refusedStorageApi,
  STATION_DEPLOYMENTS,
  unreadableCardApi,
} from './before-copy-fixtures.ts';

const routes = new RouteTable(storyRows(screenId('tarjetas')));

interface ScreenStoryProps {
  /** The fake core behind the screen. */
  readonly api: LocalApi;
  /** Whether a person has signed in. */
  readonly signedIn: boolean;
}

// The screen inside the application frame, at its own address, as the window shows it.
function ScreenStory({ api, signedIn }: ScreenStoryProps): ReactNode {
  return (
    <CurrentPersonProvider person={signedIn ? COORDINATOR : undefined}>
      <ApplicationFrame
        routes={routes}
        api={api}
        person={{ name: 'Nora Salcedo', roles: 'Coordinadora', tone: AvatarTone.Amber }}
      />
    </CurrentPersonProvider>
  );
}

const meta = {
  title: 'Screens/Import a card',
  component: ScreenStory,
  // The route «tarjetas» draws the tabs of another folder around this screen. Naming them here lets
  // tools/journey_scope.py run this journey when they or the screen change (D-1119).
  subcomponents: { CardsScreen },
  args: { api: mainFlowApi(), signedIn: true },
  beforeEach: () => {
    window.location.hash = '#/tarjetas';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ScreenStory>;

export default meta;
type Story = StoryObj<typeof meta>;

// Gives the folder and reads the card, as step 1 asks (UC-14 main.1).
async function readTheCard(canvasElement: HTMLElement, timeLapse = false): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.type(canvas.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
  if (timeLapse) {
    await userEvent.click(canvas.getByRole('switch', { name: 'Son fotos de intervalo fijo' }));
  }
  await userEvent.click(canvas.getByRole('button', { name: 'Leer la tarjeta' }));
  await canvas.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
}

/** Step 1: the coordinator gives the card's folder. */
export const Choose: Story = {};

// Gives a folder whose name matches no station and reads it, up to the choice of its station.
async function giveUnmatchedFolder(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.type(
    canvas.getByRole('textbox', { name: 'Carpeta de la tarjeta' }),
    UNMATCHED_FOLDER,
  );
  await userEvent.click(canvas.getByRole('button', { name: 'Leer la tarjeta' }));
  await canvas.findByRole('combobox', { name: 'Estación' });
}

// Picks the second station of the list, which opens outside the story's canvas, and confirms.
async function confirmAStation(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.click(canvas.getByRole('combobox', { name: 'Estación' }));
  const page = within(canvasElement.ownerDocument.body);
  await userEvent.click(await page.findByRole('option', { name: 'ST9 · Sendero del mirador' }));
  await userEvent.click(canvas.getByRole('button', { name: 'Usar esta estación' }));
}

/** Step 1 when the folder's name matches no station: the choice of its station (UC-14 main.1). */
export const StationChoice: Story = {
  args: { api: mappingApi() },
  play: async ({ canvasElement }) => {
    await giveUnmatchedFolder(canvasElement);
  },
};

/** A computer whose PACHA holds no deployment yet, so no station can be picked. */
export const StationNone: Story = {
  args: { api: mappingApi().answer('/field_register/list_deployments', done([])) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(
      canvas.getByRole('textbox', { name: 'Carpeta de la tarjeta' }),
      UNMATCHED_FOLDER,
    );
    await userEvent.click(canvas.getByRole('button', { name: 'Leer la tarjeta' }));
    await canvas.findByRole('button', { name: 'Cambiar de carpeta' });
  },
};

/** The choice of the station while PACHA saves it. */
export const StationSaving: Story = {
  args: { api: new HoldingLocalApi(mappingApi(), '/media/save_folder_mapping') },
  play: async ({ canvasElement }) => {
    await giveUnmatchedFolder(canvasElement);
    await confirmAStation(canvasElement);
    await expect(
      within(canvasElement).getByRole('button', { name: 'Guardando la estación…' }),
    ).toHaveAttribute('aria-disabled', 'true');
  },
};

/** A save that the core refused keeps the folder and the pick, so she can try again. */
export const StationSaveFailed: Story = {
  args: {
    api: mappingApi().answer('/media/save_folder_mapping', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
  play: async ({ canvasElement }) => {
    await giveUnmatchedFolder(canvasElement);
    await confirmAStation(canvasElement);
    await expect(await within(canvasElement).findByRole('alert')).toBeVisible();
  },
};

/** Step 2 of the main flow: what PACHA read, the visit and the chart of sequences (UC-14 main.2). */
export const Review: Story = {
  args: { api: mainFlowApi() },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await expect(
      within(canvasElement).getByRole('img', { name: /702 secuencias con 30/u }),
    ).toBeVisible();
  },
};

/** Step 2 after she chose another visit among those that took a card out (UC-14 main.3). */
export const AnotherVisit: Story = {
  args: { api: mainFlowApi(anotherVisitPreview()) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /^31 oct 2025 Recogida/u }));
    await expect(
      await canvas.findByRole('button', { name: /^31 oct 2025 Recogida.*Visita elegida$/u }),
    ).toHaveAttribute('aria-pressed', 'true');
  },
};

/** Step 2 of time-lapse photos, each a sequence of its own (UC-14 V4). */
export const TimeLapse: Story = {
  args: {
    api: mainFlowApi(
      previewOf({
        grouping_interval: null,
        sequence_count: 2412,
        interval_chart: [],
        suggested_interval: null,
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement, true);
  },
};

/** Step 2 with files outside the deployment's period, whose times are confirmed (UC-14 E2). */
export const OutsideThePeriod: Story = {
  args: {
    api: mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      done(STATION_DEPLOYMENTS),
    ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
  },
};

/** Step 2 with a camera clock that went back to its factory date (UC-14 E4). */
export const ClockFailed: Story = {
  args: { api: mainFlowApi(previewOf(), FAILED_CLOCK) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
  },
};

// Makes the fake end the import's task as cancelled, as the core does before import_card answers
// a cancelled copy (UC-14 V15).
function endTheTaskCancelled(fake: FakeLocalApi): void {
  fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
}

// A core whose copy ends once she cancels it, since import_card answers after a cancel (UC-14
// V15), so the keyboard journey walks from the copy to its cancelled card.
class CancellableCopy extends HoldingLocalApi {
  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const answer = super.call(path, input);
    if (path === '/desktop_shell/cancel_task') {
      endTheTaskCancelled(this.fake);
      this.release();
    }
    return answer;
  }
}

const copying = new CancellableCopy(mainFlowApi());

/** Step 3 while the card copies: half the files copied, fewer checked (UC-14 main.4). */
export const Copying: Story = {
  args: { api: copying },
  play: async ({ canvasElement }) => {
    const fake: FakeLocalApi = copying.fake;
    fake.answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 1206, media_copied: 1150 })),
    );
    await readTheCard(canvasElement);
    await userEvent.click(
      within(canvasElement).getByRole('button', { name: 'Importar y verificar' }),
    );
    fake.announce(ShellList.BackgroundTasks);
    await within(canvasElement).findByText('1 206 / 2 412');
  },
};

const cancelling = new HoldingLocalApi(mainFlowApi());

/** The cancelled copy, which discards the card whole (UC-14 V15). */
export const Cancelled: Story = {
  args: { api: cancelling },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    cancelling.fake.answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 1206, media_copied: 1150 })),
    );
    await readTheCard(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Importar y verificar' }));
    cancelling.fake.announce(ShellList.BackgroundTasks);
    await canvas.findByText('1 206 / 2 412');
    await userEvent.click(canvas.getByRole('button', { name: 'Cancelar la importación' }));
    endTheTaskCancelled(cancelling.fake);
    cancelling.release();
    await expect(
      await canvas.findByRole('heading', { level: 1, name: 'Importación de ST03_R4 cancelada' }),
    ).toBeVisible();
  },
};

/** Step 3 once the card is imported, with the models that classify it (UC-14 main.4). */
export const Imported: Story = {
  args: { api: mainFlowApi() },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await userEvent.click(
      within(canvasElement).getByRole('button', { name: 'Importar y verificar' }),
    );
    await within(canvasElement).findByRole('heading', {
      level: 1,
      name: 'Tarjeta ST03_R4 importada',
    });
  },
};

/** The copy cut when the card reader came loose, and its task failed (UC-14 E3). */
export const CopyCut: Story = {
  args: {
    api: mainFlowApi()
      .answer('/media/import_card', { outcome: CallOutcome.CoreUnavailable })
      .answer('/media/get_card_import_result', done(CUT_RESULT))
      .answer('/desktop_shell/get_background_task', done(importTaskOf('Failed'))),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await userEvent.click(
      within(canvasElement).getByRole('button', { name: 'Importar y verificar' }),
    );
    await within(canvasElement).findByRole('heading', {
      level: 1,
      name: 'Se cortó la copia de ST03_R4',
    });
  },
};

// Imports the card read at step 2 and waits for the heading that the import reaches.
async function importTheCard(canvasElement: HTMLElement, heading: string): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.click(canvas.getByRole('button', { name: 'Importar y verificar' }));
  await canvas.findByRole('heading', { level: 1, name: heading });
}

/** Six files without a readable time, which she leaves on the card (UC-14 E5). */
export const WithoutTime: Story = {
  args: { api: mainFlowApi().answer('/media/list_files_without_time', done(WITHOUT_TIME_FILES)) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Dejar fuera' }));
    await within(canvasElement).findByText(/^PACHA los deja en la tarjeta/u);
  },
};

/** A video cut when the battery died, kept and marked unreadable in the result (UC-14 E6). */
export const Unreadable: Story = {
  args: {
    api: mainFlowApi().answer(
      '/media/get_card_import_result',
      done(
        resultOf({
          unreadable_videos: [{ file_name: '09210007.AVI', reason: 'EndsBeforeLastFrame' }],
        }),
      ),
    ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await importTheCard(canvasElement, 'Tarjeta ST03_R4 importada');
  },
};

/** 212 files of the station's second camera, before she places them (UC-14 E7). */
export const OtherCamera: Story = {
  args: {
    api: mainFlowApi(previewOf({ other_visit_candidates: [SECOND_CAMERA_REVISION] })).answer(
      '/media/list_files_of_other_camera',
      done(OTHER_CAMERA_FILES),
    ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
  },
};

/** Two files named 06120001.JPG, told apart by their time and size (UC-14 E10). */
export const SameName: Story = {
  args: { api: mainFlowApi().answer('/media/list_same_name_files', done(SAME_NAME_FILES)) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
  },
};

/** 120 files already under another deployment, which she leaves out (UC-14 E11). */
export const OtherDeployment: Story = {
  args: {
    api: mainFlowApi().answer('/media/list_files_in_other_deployment', done(IN_OTHER_DEPLOYMENT)),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Dejarlas fuera' }));
    await within(canvasElement).findByText(/^Se quedan en su despliegue/u);
  },
};

const elsewhereCopying = new HoldingLocalApi(
  mainFlowApi()
    .answer('/media/list_files_recorded_by_other_import', done(RECORDED_ELSEWHERE))
    .answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 1206, media_copied: 1150 })),
    ),
);

/**
 * Step 3 halfway through the copy, when another computer's import of the same card has recorded
 * 1 200 of its files (UC-14 E16). The cards name the other import above the copy's figures.
 */
export const RecordedElsewhere: Story = {
  args: { api: elsewhereCopying },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await readTheCard(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Importar y verificar' }));
    elsewhereCopying.fake.announce(ShellList.BackgroundTasks);
    await canvas.findByText('1 206 / 2 412');
    await expect(canvas.getByRole('region', { name: 'Archivos ya registrados' })).toBeVisible();
  },
};

/** The result of the same card, which keeps the files that the other computer recorded (E16). */
export const RecordedElsewhereImported: Story = {
  args: {
    api: mainFlowApi().answer(
      '/media/list_files_recorded_by_other_import',
      done(RECORDED_ELSEWHERE),
    ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await importTheCard(canvasElement, 'Tarjeta ST03_R4 importada');
    await expect(
      within(canvasElement).getByRole('region', { name: 'Archivos ya registrados' }),
    ).toBeVisible();
  },
};

const changedMeanwhile = {
  status: 409,
  body: { exception: 'DeploymentChangedMeanwhile' },
} as const;

/** Another computer deleted the deployment while she imported (UC-14 E17). */
export const DeploymentDeleted: Story = {
  args: {
    api: mainFlowApi().answer('/media/import_card', {
      outcome: CallOutcome.Refused,
      refusal: changedMeanwhile,
    }),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await importTheCard(canvasElement, 'Importando la tarjeta ST03_R4');
  },
};

/** Another computer moved the deployment's dates so that it no longer holds the card (E17). */
export const DatesChanged: Story = {
  args: {
    api: mainFlowApi()
      .answer('/media/import_card', {
        outcome: CallOutcome.Refused,
        refusal: changedMeanwhile,
      })
      .answer(
        '/field_register/get_deployment_status',
        done({ ...DELETED_DEPLOYMENT, deleted: false, end: '2025-09-30T17:00:00-05:00' }),
      ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await importTheCard(canvasElement, 'Importando la tarjeta ST03_R4');
  },
};

/** The question on an arrival photo five hours behind its visit (UC-14 E19). */
export const ArrivalPhoto: Story = {
  args: {
    api: mainFlowApi(
      previewOf({
        clock_errors_on_arrival: [
          { visit: FOUND_REVISION.visit, source: 'ArrivalPhoto', error: null },
        ],
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
  },
};

// Types an interval in the field without leaving it, so PACHA reads no card with it.
async function typeInterval(canvasElement: HTMLElement, seconds: string): Promise<void> {
  await readTheCard(canvasElement);
  const field = within(canvasElement).getByRole('textbox', {
    name: 'Intervalo de agrupación (segundos)',
  });
  await userEvent.clear(field);
  await userEvent.type(field, seconds);
}

/** An interval that PACHA refuses, which holds the import back (UC-14 E9). */
export const IntervalRefused: Story = {
  args: {
    api: mainFlowApi().answer(
      '/media/get_grouping_interval_check',
      done({ valid: false, minimum_exclusive: 'PT0S' }),
    ),
  },
  play: async ({ canvasElement }) => {
    await typeInterval(canvasElement, '0{Enter}');
    await within(canvasElement).findByText('El intervalo debe ser mayor que 0 segundos.');
  },
};

/** An interval that PACHA has not read yet, which holds the import back until it does (E9). */
export const IntervalUnread: Story = {
  args: { api: mainFlowApi() },
  play: async ({ canvasElement }) => {
    await typeInterval(canvasElement, '45');
    await within(canvasElement).findByText(/^PACHA todavía no ha leído la tarjeta/u);
  },
};

/** A card given again whose files PACHA already holds, so nothing is left to copy (UC-14 V2). */
export const NothingToCopy: Story = {
  args: {
    // A count that fails lets the card reach step 2, where the files to copy again settle it.
    api: mainFlowApi(previewOf({ files_already_imported: 2412 }))
      .answer('/media/count_files_already_imported', { outcome: CallOutcome.CoreUnavailable })
      .answer(
        '/media/list_files_in_other_deployment',
        done(IN_OTHER_DEPLOYMENT.map((row) => ({ ...row, deployment: RETRIEVAL.deployment }))),
      )
      .answer('/media/list_files_to_copy_again', done([])),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await within(canvasElement).findByText(/^Todos los archivos de esta tarjeta/u);
  },
};

/** The screen before anybody signs in, when PACHA cannot tell who imports. */
export const NoPerson: Story = { args: { signedIn: false } };

// Gives the folder and asks PACHA to read the card, for a state that stops before step 2.
async function giveTheCard(canvasElement: HTMLElement, heading: string | RegExp): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.type(canvas.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
  await userEvent.click(canvas.getByRole('button', { name: 'Leer la tarjeta' }));
  await canvas.findByRole('heading', { name: heading });
}

/** Every file of the card is already recorded, so she cancels (UC-14 V2). */
export const AlreadyImported: Story = {
  args: { api: alreadyImportedApi() },
  play: async ({ canvasElement }) => {
    await giveTheCard(canvasElement, 'La tarjeta ya estaba importada');
  },
};

/** The result of a card that a revision took out, which keeps the deployment Active (V7). */
export const RevisionImported: Story = {
  args: {
    api: mainFlowApi(previewOf({ visit: FOUND_REVISION }))
      .answer(
        '/media/get_card_import_result',
        done(resultOf({ visit: FOUND_REVISION, deployment_state: 'Active' })),
      )
      .answer(
        '/field_register/get_card_visit',
        done({ ...FOUND_REVISION, deployment_state: 'Active' }),
      ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Importar y verificar' }));
    await canvas.findByRole('heading', { name: 'Tarjeta de una revisión' });
  },
};

/** The deployment that PACHA proposes from the register for a card with no visit (V11). */
export const VisitsProposed: Story = {
  args: { api: missingVisitsApi() },
  play: async ({ canvasElement }) => {
    await giveTheCard(canvasElement, 'Despliegue propuesto desde Epicollect');
    const canvas = within(canvasElement);
    await userEvent.type(canvas.getByLabelText('Fecha y hora de la primera foto'), FIRST_PHOTO);
    await userEvent.click(canvas.getByRole('button', { name: 'Proponer el despliegue' }));
    await canvas.findByRole('button', { name: 'Quitar Revisión · 28 mar 2025 · CAM 7' });
  },
};

/** The card would leave less than 2 GB free (UC-14 E8). */
export const NoRoomForTheCard: Story = {
  args: { api: mainFlowApi().answer('/media/get_free_space_check', done(NO_ROOM)) },
  play: async ({ canvasElement }) => {
    await giveTheCard(canvasElement, 'Espacio en esta computadora');
  },
};

/** The storage that holds the folder refuses it (UC-14 E14). */
export const StorageRefused: Story = {
  args: { api: refusedStorageApi() },
  play: async ({ canvasElement }) => {
    await giveTheCard(canvasElement, 'El almacenamiento rechaza el acceso');
  },
};

/** No reader can read the card (UC-14 E18). */
export const CardUnreadable: Story = {
  args: { api: unreadableCardApi() },
  play: async ({ canvasElement }) => {
    await giveTheCard(canvasElement, 'Lo que PACHA leyó');
  },
};

// A card that PACHA holds in part, so step 2 names the files that it copies again.
const known = (): FakeLocalApi =>
  mainFlowApi(previewOf({ files_already_imported: 2363 })).answer(
    '/media/list_files_in_other_deployment',
    done(RECORDED_HERE),
  );

/** Step 2 of a card given again, with the files that PACHA copies again (UC-14 V1.1). */
export const ReviewAgain: Story = {
  args: { api: known().answer('/media/get_card_import_result', done(REPEATED_RESULT)) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await expect(within(canvasElement).getByText('y 2 más')).toBeVisible();
  },
};

/** The result of a second import, with the sequences that it changed (UC-14 V1.4). */
export const ImportedAgain: Story = {
  args: { api: known().answer('/media/get_card_import_result', done(REPEATED_RESULT)) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await importTheCard(canvasElement, 'Tarjeta ST03_R4 importada otra vez');
    await expect(
      await within(canvasElement).findByText(/quien respondió \(Nadia\)/u),
    ).toBeVisible();
  },
};

// Opens the card as the models alone read it, from the result of the import.
async function readWithModels(canvasElement: HTMLElement): Promise<void> {
  await readTheCard(canvasElement);
  await importTheCard(canvasElement, 'Tarjeta ST03_R4 importada');
  await userEvent.click(
    within(canvasElement).getByRole('button', { name: 'Analizar solo con los modelos' }),
  );
}

/** A card that nobody will annotate, while the models still classify it (UC-14 V13). */
export const ModelsRunning: Story = {
  args: { api: mainFlowApi() },
  play: async ({ canvasElement }) => {
    await readWithModels(canvasElement);
    await expect(
      await within(canvasElement).findByRole('button', { name: 'Cancelar la ejecución' }),
    ).toBeEnabled();
  },
};

/** A card that nobody will annotate, once the run ended: the models' proposals (UC-14 V13). */
export const ModelsRead: Story = {
  args: {
    api: mainFlowApi().answer('/desktop_shell/get_background_task', done(importTaskOf('Finished'))),
  },
  play: async ({ canvasElement }) => {
    await readWithModels(canvasElement);
    await expect(
      await within(canvasElement).findByText('1 secuencia sin resultado del modelo.'),
    ).toBeVisible();
  },
};
