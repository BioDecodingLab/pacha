/**
 * The main journey of D-1071 in the built window: import a card, take a batch, answer it, review
 * a field and export the dataset, with the synchronisation underneath (UC-14, UC-01, UC-02,
 * UC-16, UC-11, UC-10).
 *
 * The window works in turn on the coordinator's computer, on one annotator's and on the expert's,
 * each a running core. `tests/support/journey_world.py` takes the steps that have no screen. The
 * journey runs once with the pointer and once with the keyboard alone (D-1106), and axe scans
 * every screen that it passes.
 */

import { randomUUID } from 'node:crypto';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  _electron as electron,
  type ElectronApplication,
  expect,
  type Locator,
  type Page,
  test,
} from '@playwright/test';

import { pressEveryScreen } from './every-screen.ts';
import { type Hands, keyboard, pointer } from './hands.ts';
import { type JourneyComputer, type JourneyWorld, startWorld } from './journey-world.ts';
import { fixVaryingTexts } from './pictures.ts';
import {
  CORE_CAN_RUN,
  expectNoUnknownFailure,
  expectNoViolation,
  failedAnswers,
  relayToCore,
  windowSettled,
} from './running-core.ts';

// Five cores start and every act travels through rclone and two notaries, so on the loaded node
// the whole journey takes minutes (D-1119). A step still ends the moment its wait holds, and no
// journey retries.
const JOURNEY_LIMIT_MS = 600_000;
// One wait of a screen for a core that writes through rclone and the notaries.
const CORE_WORK_MS = 120_000;
test.describe.configure({ timeout: JOURNEY_LIMIT_MS });

const WINDOW = fileURLToPath(new URL('..', import.meta.url));
// The day after the one from which `tests/support/main_journey.py` dates the card. The window
// takes it as today, so that it writes each of those dates alike in every run and year (D-1119).
const WINDOW_NOW = new Date('2026-05-21T12:00:00Z');
// The style that the pictures apply to the page while Playwright takes them. The «./» lets
// `tools/journey_scope.py` follow the name, so a change of the style sheet alone runs this journey
// (D-1119).
const PICTURE_STYLE = fileURLToPath(new URL('./main-journey.css', import.meta.url));

test.skip(!CORE_CAN_RUN, 'The journey needs uv, rclone and openssl on the PATH.');

interface Session {
  readonly application: ElectronApplication;
  readonly page: Page;
  readonly hands: Hands;
  /** Whether the run compares the pictures of the screens. */
  readonly pictured: boolean;
  close(): Promise<void>;
}

// «Inicio» shows its greeting once the core has answered with the pending work. The page that waits
// for the core has no greeting.
const expectGreeting = (page: Page): Promise<void> =>
  expect(
    page.getByRole('heading', {
      level: 1,
      name: /^(Hola|Buenos días|Buenas tardes|Buenas noches), /u,
    }),
  ).toBeVisible({ timeout: CORE_WORK_MS });

// Each computer of the journey has its own window and its own data folder.
async function openWindow(
  folder: string,
  computer: JourneyComputer,
  withKeyboard: boolean,
): Promise<Session> {
  const application = await electron.launch({
    args: ['.'],
    cwd: WINDOW,
    // The window writes each time in its computer's zone, which UTC makes one for every run.
    env: { ...process.env, TZ: 'UTC', PACHA_DATA_DIR: join(folder, `window-${randomUUID()}`) },
  });
  try {
    const page = await application.firstWindow();
    // Only the date stands still; the window's timers keep running.
    await page.clock.setFixedTime(WINDOW_NOW);
    await page.setViewportSize({ width: 1440, height: 900 });
    await relayToCore(application, computer.origin, computer.key);
    // The first screen of each window is «Inicio».
    await expectGreeting(page);
    await expectNoViolation(page);
    const hands = withKeyboard ? keyboard(page) : pointer();
    // A computer whose disk is not locked, as the node's, is warned at each opening (UC-50
    // V3.1). The person closes the warning before she works, and no picture holds it.
    const understood = page.getByRole('button', { name: 'Entendido' });
    if (await understood.isVisible()) {
      await hands.press(understood);
      await expect(understood).toHaveCount(0);
    }
    return {
      application,
      page,
      hands,
      // The baselines are drawn on Linux, as those of every other journey.
      pictured: !withKeyboard && process.platform === 'linux',
      close: () => application.close(),
    };
  } catch (error) {
    // A window left open would write into the journey's folder after the test removed it
    // (C18 of D-1066).
    await application.close();
    throw error;
  }
}

// Every screen passes axe in both runs. Only the pointer run compares its picture, since the
// keyboard run draws the focus ring on each control that it walks. An open dialog is pictured
// alone, since the mask of a field behind it would paint over the dialog. The mask covers the
// export's folder, a field whose text no stand-in reaches, and what the caller names.
async function expectScreen(
  { page, pictured }: Session,
  name: string,
  moving: readonly Locator[] = [],
): Promise<void> {
  await expectNoViolation(page);
  if (!pictured) {
    return;
  }
  await fixVaryingTexts(page);
  const dialog = page.getByRole('dialog');
  const part = (await dialog.count()) > 0 ? dialog : page;
  await expect(part).toHaveScreenshot(`main-journey-${name}-1440.png`, {
    maxDiffPixelRatio: 0.001,
    animations: 'disabled',
    stylePath: PICTURE_STYLE,
    mask: [part.getByRole('textbox', { name: 'Destino' }), ...moving],
  });
}

// The pill of the top bar opens the synchronisation, which sends and receives the records
// (UC-10). The dialog closes once the pill no longer says that an exchange runs.
async function synchronise({ page, hands }: Session): Promise<void> {
  const pill = page.getByRole('button', { name: /Ver la sincronización$/u });
  await hands.press(pill);
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('button', { name: 'Sincronizar ahora' })).toBeVisible();
  await expectNoViolation(page);
  await hands.press(dialog.getByRole('button', { name: 'Sincronizar ahora' }));
  await expect(page.locator('.sync-pill')).not.toContainText('Sincronizando', {
    timeout: CORE_WORK_MS,
  });
  // A failed exchange ends the pill's wait too. A request that PACHA could not make shows an
  // alert, and an exchange that failed changes the title, which names the day when the window's
  // fixed day is not the core's. The time is the core's, and Spanish writes «a la» in place of
  // «a las» during the hour of one o'clock, so the pattern takes both (D-1119).
  await expect(dialog.getByRole('alert')).toHaveCount(0);
  await expect(dialog).toContainText(/Sincronizado .*a las? \d/u);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
}

async function open({ page, hands }: Session, entry: string): Promise<void> {
  const navigation = page.getByRole('navigation', { name: 'Navegación principal' });
  await hands.press(navigation.getByRole('button', { name: entry }));
  await expect(page.getByRole('navigation', { name: 'Migas de pan' })).toContainText(entry);
}

// A screen that is open does not read again after a synchronisation, so the person leaves it and
// opens it once more. She leaves through «Inicio», since «Anotar» and «Revisar» may open a dialog
// for a person who holds a batch, and that dialog takes the focus while the keyboard walks on.
// «Inicio» opens no dialog and leaves the focus on the pressed entry, so the walk goes on once the
// greeting shows (D-1119).
async function openAfresh(session: Session, entry: 'Anotar' | 'Revisar'): Promise<void> {
  await open(session, 'Inicio');
  await expectGreeting(session.page);
  await open(session, entry);
}

async function importTheCard(office: Session, card: string): Promise<void> {
  const { page, hands } = office;
  await open(office, 'Tarjetas y medios');
  await expect(page.getByRole('textbox', { name: 'Carpeta de la tarjeta' })).toBeVisible();
  await expectNoViolation(page);
  await hands.fill(page.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), card);
  await hands.press(page.getByRole('button', { name: 'Leer la tarjeta' }));
  // The world saved no folder name pattern, so the card's folder names no station, and the
  // coordinator picks the station of the visit once (UC-14 main.1).
  const station = page.getByRole('combobox', { name: 'Estación' });
  await expect(station).toBeVisible({ timeout: CORE_WORK_MS });
  await expectNoViolation(page);
  await hands.press(station);
  await hands.press(page.getByRole('option', { name: 'ST22 · Upper lookout' }));
  await hands.press(page.getByRole('button', { name: 'Usar esta estación' }));
  const copy = page.getByRole('button', { name: 'Importar y verificar' });
  await expect(copy).toBeVisible({ timeout: CORE_WORK_MS });
  // Whether the core's own exchange already ran decides what the pill says (D-583).
  await expectScreen(office, 'import-review', [page.locator('.sync-pill')]);
  await hands.press(copy);
  await expect(page.getByRole('heading', { name: 'Tarjeta ST22_R1 importada' })).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  await expectNoViolation(page);
}

// The annotator takes the batch, whose sequences another annotator boxed before, so that the
// journey walks her answers alone. The journeys of the annotation screen draw boxes.
async function annotateTheBatch(annotator: Session): Promise<void> {
  const { page, hands } = annotator;
  await synchronise(annotator);
  await openAfresh(annotator, 'Anotar');
  const take = page.getByRole('button', { name: 'Tomar este lote' });
  await expect(take).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(annotator, 'offered-batch');
  await hands.press(take);
  const start = page.getByRole('button', { name: 'Empezar a anotar' });
  await expect(start).toBeVisible({ timeout: CORE_WORK_MS });
  // The photos may still be on their way when the button shows.
  await expect(page.getByText(/^Llegaron los /u)).toBeVisible({ timeout: CORE_WORK_MS });
  await expect(
    page.getByRole('img', { name: 'Primera foto de la secuencia con la que empiezas' }),
  ).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(annotator, 'taken-batch');
  await hands.press(start);
  // The first sequence of a new annotator opens with the guide of the first time (UC-02 V18).
  const skip = page.getByRole('button', { name: 'Saltar la guía' });
  await expect(skip).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(annotator, 'first-time-guide');
  await hands.press(skip);
  const animal = page.getByRole('radio', { name: 'Animal' });
  const done = page.getByRole('button', { name: /^Listo, siguiente/u });
  for (const place of [1, 2, 3]) {
    await expect(animal).toBeEnabled({ timeout: CORE_WORK_MS });
    if (place === 1) {
      await expectScreen(annotator, 'annotate');
    }
    await hands.choose(animal);
    await expect(done).toBeEnabled({ timeout: CORE_WORK_MS });
    await hands.press(done);
    // The saved answer shows in a dialog, whose button leads on (UC-02).
    const next = page.getByRole('button', { name: /^Siguiente secuencia/u });
    await expect(next).toBeVisible({ timeout: CORE_WORK_MS });
    if (place === 1) {
      await expectScreen(annotator, 'saved-answer');
    }
    await hands.press(next);
  }
  const end = page.getByRole('button', { name: 'Terminar el lote' });
  await expect(end).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(annotator, 'end-of-batch');
  await hands.press(end);
  const another = page.getByRole('button', { name: 'Tomar otro lote' });
  await expect(another).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(annotator, 'batch-ended');
  await hands.press(another);
}

// The expert takes the review batch and answers its one doubtful field (UC-16).
async function reviewTheField(expert: Session): Promise<void> {
  const { page, hands } = expert;
  await synchronise(expert);
  await openAfresh(expert, 'Revisar');
  const take = page.getByRole('button', { name: 'Tomar este lote' });
  await expect(take).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(expert, 'offered-review');
  await hands.press(take);
  const start = page.getByRole('button', { name: 'Empezar a revisar' });
  await expect(start).toBeVisible({ timeout: CORE_WORK_MS });
  await expectNoViolation(page);
  await hands.press(start);
  const animal = page.getByRole('radio', { name: /^Animal/u });
  await expect(animal).toBeEnabled({ timeout: CORE_WORK_MS });
  await expectScreen(expert, 'review');
  await hands.choose(animal);
  const done = page.getByRole('button', { name: /^Listo, siguiente/u });
  await expect(done).toBeEnabled({ timeout: CORE_WORK_MS });
  await hands.press(done);
  // The saved answer shows the earlier answers, and the same button then leads on (UC-16).
  await expect(page.getByText(/Tu respuesta quedó guardada/u)).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  await expect(done).toBeEnabled({ timeout: CORE_WORK_MS });
  await expectScreen(expert, 'reviewed');
  await hands.press(done);
  const end = page.getByRole('button', { name: 'Terminar el lote' });
  await expect(end).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(expert, 'end-of-review');
  await hands.press(end);
  const close = page.getByRole('button', { name: 'Cerrar', exact: true });
  await expect(close).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(expert, 'review-ended');
  await hands.press(close);
}

// The coordinator receives the expert's answer and exports the survey's Final fields (UC-11).
async function exportTheDataset(office: Session, destination: string): Promise<void> {
  const { page, hands } = office;
  await synchronise(office);
  await open(office, 'Exportar');
  await hands.press(page.getByRole('button', { name: 'Alcance' }));
  await hands.press(page.getByRole('menuitemcheckbox', { name: /Invented river survey/u }));
  await page.keyboard.press('Escape');
  await hands.fill(page.getByRole('textbox', { name: 'Título' }), 'Ríos inventados');
  await hands.fill(page.getByRole('textbox', { name: 'Destino' }), destination);
  for (const licence of ['Licencia de los datos', 'Licencia de las fotos']) {
    await hands.press(page.getByRole('combobox', { name: licence }));
    await hands.press(page.getByRole('option', { name: 'CC BY 4.0' }));
  }
  const produce = page.getByRole('button', { name: 'Producir el paquete' });
  await expect(produce).toBeEnabled({ timeout: CORE_WORK_MS });
  // The authors and the design come from the survey (UC-11 main.1). A wrong text in one field
  // changes too few pixels to fail the picture.
  await expect(page.getByRole('textbox', { name: 'Autores' })).toHaveValue(
    'Ridge Trust (rightsHolder)',
  );
  await expect(page.getByRole('textbox', { name: 'Diseño de muestreo' })).toHaveValue(
    'El de Invented river survey',
  );
  await expectScreen(office, 'export-form');
  await hands.press(produce);
  // What goes in and what stays out shows before anything is written (UC-11 main.2).
  const before = page.getByRole('dialog', { name: 'Antes de escribir el paquete' });
  await expect(before).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(office, 'before-export');
  await hands.press(before.getByRole('button', { name: 'Producir el paquete' }));
  // The core announces each change of the background work, so the open window moves from the
  // writing page to the written package by itself (D-1059).
  await expect(page.getByRole('heading', { name: 'Paquete listo' })).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  await expectNoViolation(page);
}

// The same window lists the export as ended, since it read the list again when the core named it.
async function readTheFinishedExport({ page, hands }: Session): Promise<void> {
  await hands.press(page.getByRole('button', { name: /Lo que PACHA está haciendo$/u }));
  const work = page.getByRole('dialog', { name: 'Lo que PACHA está haciendo' });
  const exported = work
    .getByRole('listitem')
    .filter({ has: page.getByRole('heading', { name: 'Exportación' }) });
  await expect(exported).toContainText('Terminada', { timeout: CORE_WORK_MS });
  await expectNoViolation(page);
}

async function journey(folder: string, world: JourneyWorld, withKeyboard: boolean): Promise<void> {
  const office = await openWindow(folder, world.computers.office, withKeyboard);
  try {
    await importTheCard(office, world.card);
    await world.run('cut-annotation-batch');
    await expectNoUnknownFailure(office.application);
  } finally {
    await office.close();
  }
  const annotator = await openWindow(folder, world.computers.annotator, withKeyboard);
  try {
    await world.run('place-boxes');
    await annotateTheBatch(annotator);
    await world.run('send-the-annotator-records');
    await world.run('answer-for-the-others');
    await world.run('cut-review-batch');
    await expectNoUnknownFailure(annotator.application);
  } finally {
    await annotator.close();
  }
  const expert = await openWindow(folder, world.computers.expert, withKeyboard);
  try {
    await reviewTheField(expert);
    await world.run('send-the-expert-records');
    await expectNoUnknownFailure(expert.application);
  } finally {
    await expert.close();
  }
  const again = await openWindow(folder, world.computers.office, withKeyboard);
  try {
    await exportTheDataset(again, world.export);
    await readTheFinishedExport(again);
    await world.run('check-export');
    await expectNoUnknownFailure(again.application);
  } finally {
    await again.close();
  }
}

// Once the journey ended, every screen of each person is opened and every control pressed, so
// that a control that leads to a later part fails the journey (D-1114). The presses run after
// the journey, so that none disturbs one of its steps.
async function pressEveryScreenOfEach(folder: string, world: JourneyWorld): Promise<void> {
  const { office, annotator, expert } = world.computers;
  // One report of the three windows, so that a run shows every control to mend at once.
  const found = [];
  for (const computer of [office, annotator, expert]) {
    const window = await openWindow(folder, computer, false);
    try {
      const { application, page } = window;
      await expect(page.getByRole('button', { name: /Ver la sincronización$/u })).toBeVisible({
        timeout: CORE_WORK_MS,
      });
      // The helper blames no control for an answer that the window got at its start.
      await windowSettled(application, page);
      await expectNoUnknownFailure(application);
      const findings = await pressEveryScreen(page, {
        failures: () => failedAnswers(application),
        settled: () => windowSettled(application, page),
      });
      found.push(...findings);
    } finally {
      await window.close();
    }
  }
  expect(found).toEqual([]);
}

for (const withKeyboard of [false, true]) {
  const hands = withKeyboard ? 'the keyboard alone' : 'the pointer';
  test(`the main journey with ${hands}: import, take, answer, review and export`, async () => {
    // The pointer run presses every control of three windows once the journey ended.
    if (!withKeyboard) {
      test.setTimeout(2 * JOURNEY_LIMIT_MS);
    }
    // The screens write the folders that the person typed, so on Linux, where the pictures are
    // compared, the folder's path has one length whatever the checkout and TMPDIR are.
    const root = process.platform === 'linux' ? '/tmp' : tmpdir();
    const folder = await mkdtemp(join(root, 'pacha-journey-'));
    try {
      const world = await startWorld(folder);
      try {
        await journey(folder, world, withKeyboard);
        if (!withKeyboard) {
          await pressEveryScreenOfEach(folder, world);
        }
      } finally {
        await world.stop();
      }
    } finally {
      await rm(folder, { recursive: true, force: true });
    }
  });
}
