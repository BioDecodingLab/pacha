/**
 * The core journey of version 0.1.0 through the built window (D-1071, D-1119): the founder founds
 * the organisation, imports a card, cuts it into batches, takes one, answers it field by field,
 * reviews a doubtful field and exports the dataset as a Camtrap DP package, with the
 * synchronisation and the notices underneath (UC-46, UC-14, UC-06, UC-01, UC-02, UC-37, UC-16,
 * UC-11, UC-10). The consensus rule of the founding makes each field Final (UC-37).
 *
 * `tests/support/core_journey_world.py` runs the founder's core and takes, through the local API,
 * the steps that the window does not. The screens of the register and the roles have journeys of
 * their own (`people.spec.ts`, `surveys.spec.ts`, `cameras.spec.ts`, `deployments.spec.ts`), and
 * so do the drawing tools (`annotate-sequence.spec.ts`), so another annotator draws the boxes
 * there. `BatchList.test.tsx` covers the partition of the review batch, and the other annotators
 * have no window. The journey runs once with the pointer and once with the keyboard alone
 * (D-1106). Only the pointer run compares pictures, since the keyboard run draws the focus ring
 * on each control that it walks.
 */

import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { _electron as electron, expect, type Locator, type Page, test } from '@playwright/test';

import { type Hands, keyboard, pointer } from './hands.ts';
import { type JourneyWorld, startWorld } from './journey-world.ts';
import { CORE_READY_MS, foundThroughTheWindow } from './keyboard-founding.ts';
import { fixVaryingTexts, type StandIn } from './pictures.ts';
import {
  CORE_CAN_RUN,
  expectNoUnknownFailure,
  expectNoViolation,
  relayToCore,
} from './running-core.ts';

// Three cores start, and the acts of their people travel through rclone and two notaries, so on
// the loaded node the journey takes minutes (D-1119). A step ends the moment its wait holds, and
// no journey retries.
const JOURNEY_LIMIT_MS = 900_000;
// One wait of a screen for a core that writes through rclone and the notaries.
const CORE_WORK_MS = 120_000;
test.describe.configure({ timeout: JOURNEY_LIMIT_MS });
test.skip(!CORE_CAN_RUN, 'The journey needs uv, rclone and openssl on the PATH.');

const WINDOW = fileURLToPath(new URL('..', import.meta.url));
// The day after the one from which `tests/support/main_journey.py` dates the visit of the card.
// The window takes it as today, so that it writes each date alike in every run (D-1119).
const WINDOW_NOW = new Date('2026-05-21T12:00:00Z');
// The species that `core_journey_world.py` adds to the organisation's list.
const SPECIES = 'Tapir andino';
// The texts of the run's records that differ between runs and that the screens write (D-1119):
// their times and dates, the recovery code of the founding, and the size that PACHA frees at the
// end of a batch, which follows the photos of the batch that the run gave the founder.
const VARYING: readonly StandIn[] = [
  [/(?<=liberó\s)\d+(,\d+)?\s[kKMG]B/gu, '16 kB'],
  [/\b[A-Z2-7]{4}(-[A-Z2-7]{4}){12}\b/gu, Array<string>(13).fill('AAAA').join('-')],
  [
    /\b\d{1,2} de (enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre) de \d{4}/gu,
    '1 de enero de 2026',
  ],
  [/\b\d{1,2}:\d{2}\b/gu, '10:00'],
  [/\b\d{1,2} (ene|feb|mar|abr|may|jun|jul|ago|sept?|oct|nov|dic)\.?( \d{4})?/gu, '1 ene 2026'],
];

type CoreStep =
  | 'register-the-fieldwork'
  | 'sign-up-the-annotators'
  | 'box-the-founders-batch'
  | 'answer-for-the-others'
  | 'cut-review-batch'
  | 'check-export';

type CoreWorld = JourneyWorld<'office', CoreStep>;

// The photo that the canvas shows first differs between runs, since a batch orders its sequences
// by identifiers that each run makes anew.
const photoOf = (page: Page): Locator => page.locator('.annotate-stage__medium');

const goTo = (page: Page, address: string): Promise<void> =>
  page.evaluate((hash) => {
    window.location.hash = hash;
  }, address);

/** The window of the founder, and how she works it. */
interface Session {
  readonly page: Page;
  readonly hands: Hands;
  /** Whether the run compares the pictures of the screens. */
  readonly pictured: boolean;
}

// Every screen passes axe in both runs (D-1106). The picture holds the main region only, or an
// open dialog alone, since the sidebar and the top bar show the live table of routes, so each new
// screen would change every picture.
async function expectScreen(
  { page, pictured }: Session,
  name: string,
  { moving = [], only }: { readonly moving?: readonly Locator[]; readonly only?: Locator } = {},
): Promise<void> {
  await expectNoViolation(page);
  if (!pictured) {
    return;
  }
  await fixVaryingTexts(page, VARYING);
  const dialog = page.getByRole('dialog');
  const part = only ?? ((await dialog.count()) > 0 ? dialog : page.getByRole('main'));
  await expect(part).toHaveScreenshot(`core-journey-${name}-1440.png`, {
    maxDiffPixelRatio: 0.001,
    animations: 'disabled',
    mask: [...moving],
  });
}

// «Inicio» shows its greeting once the core has answered with the pending work.
const expectGreeting = (page: Page): Promise<void> =>
  expect(
    page.getByRole('heading', {
      level: 1,
      name: /^(Hola|Buenos días|Buenas tardes|Buenas noches), /u,
    }),
  ).toBeVisible({ timeout: CORE_WORK_MS });

// The first screen of a founder who holds a role is «Inicio».
async function expectHome(session: Session): Promise<void> {
  await expectGreeting(session.page);
  await expectScreen(session, 'home');
}

// A computer whose disk is not locked, as the node's, is warned at each opening (UC-50 V3.1). The
// warning arrives once the core has answered about the lock, so the journey waits for it, and a
// computer with a locked disk shows none.
async function dismissTheWarning({ page, hands }: Session): Promise<void> {
  const understood = page.getByRole('button', { name: 'Entendido' });
  await understood.waitFor({ timeout: CORE_READY_MS }).catch(() => undefined);
  if (await understood.isVisible()) {
    await hands.press(understood);
    await expect(understood).toHaveCount(0);
  }
}

async function open({ page, hands }: Session, entry: string): Promise<void> {
  const navigation = page.getByRole('navigation', { name: 'Navegación principal' });
  await hands.press(navigation.getByRole('button', { name: entry }));
  await expect(page.getByRole('navigation', { name: 'Migas de pan' })).toContainText(entry);
}

// A screen that is open does not read again after an exchange, so the person leaves it and opens
// it once more. She leaves through «Inicio», since «Anotar» and «Revisar» may open a dialog
// for a person who holds a batch, and that dialog takes the focus while the keyboard walks on.
// «Inicio» opens no dialog and leaves the focus on the pressed entry, so the walk goes on once the
// greeting shows (D-1119).
async function openAfresh(session: Session, entry: 'Anotar' | 'Revisar'): Promise<void> {
  await open(session, 'Inicio');
  await expectGreeting(session.page);
  await open(session, entry);
}

async function importTheCard(session: Session, card: string): Promise<void> {
  const { page, hands } = session;
  await open(session, 'Tarjetas y medios');
  const folder = page.getByRole('textbox', { name: 'Carpeta de la tarjeta' });
  await expect(folder).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'import-form');
  await hands.fill(folder, card);
  await hands.press(page.getByRole('button', { name: 'Leer la tarjeta' }));
  // The founding saves no folder name pattern, so she picks the station of the visit (UC-14).
  const station = page.getByRole('combobox', { name: 'Estación' });
  await expect(station).toBeVisible({ timeout: CORE_WORK_MS });
  // The card's folder has a random name, and no stand-in reaches the text of a field.
  await expectScreen(session, 'import-station', { moving: [folder] });
  await hands.press(station);
  await hands.press(page.getByRole('option', { name: 'ST22 · Upper lookout' }));
  await hands.press(page.getByRole('button', { name: 'Usar esta estación' }));
  const confirm = page.getByRole('button', { name: 'Importar y verificar' });
  await expect(confirm).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'import-review');
  await hands.press(confirm);
  await expect(page.getByRole('heading', { name: 'Tarjeta ST22_R1 importada' })).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  await expectScreen(session, 'import-done');
}

// The founder cuts the card's sequences into batches of two (UC-06 main flow).
async function partitionInTheWindow(session: Session): Promise<void> {
  const { page, hands } = session;
  await open(session, 'Lotes');
  const cut = page.getByRole('button', { name: 'Partir en lotes' });
  await expect(cut).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'batches');
  await hands.press(cut);
  await hands.press(page.getByRole('button', { name: /^Campaña: /u }));
  await hands.choose(page.getByRole('radio', { name: 'Invented river survey' }));
  await page.keyboard.press('Escape');
  await hands.press(page.getByRole('button', { name: /^Tamaño: /u }));
  await hands.fill(page.getByRole('textbox', { name: 'Secuencias por lote' }), '2');
  await hands.press(page.getByRole('button', { name: 'Usar este tamaño' }));
  await page.keyboard.press('Escape');
  for (const field of [/^Tipo de observación/u, /^Especie/u]) {
    await hands.choose(page.getByRole('checkbox', { name: field }));
  }
  await expect(page.getByRole('heading', { name: /^Propuesta: 2 lotes/u })).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  // The picture holds the sentence only. Below it, the screen says that it cannot read which
  // sequences hold an unverified medium, until the core answers that read (#1009). The founding
  // gives the fields an order of its own in each run, so their list is masked.
  await expectScreen(session, 'partition', {
    only: page.getByRole('region', { name: 'Tu pedido' }),
    moving: [page.locator('.phrase-fields__list')],
  });
  await hands.press(page.getByRole('button', { name: 'Aceptar la partición' }));
  await expect(page.getByRole('heading', { name: 'Se crearon 2 lotes' })).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  // The two columns that list the fields follow the order of the fields, which differs per run.
  await expectScreen(session, 'batches-created', {
    moving: [page.locator('main td:nth-child(4)'), page.locator('main td:nth-child(6)')],
  });
}

// The founder takes the batch that the window offers (UC-01).
async function takeTheBatch(session: Session): Promise<void> {
  const { page, hands } = session;
  await openAfresh(session, 'Anotar');
  const take = page.getByRole('button', { name: 'Tomar este lote' });
  await expect(take).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'offered-batch');
  await hands.press(take);
  await expect(page.getByRole('button', { name: 'Empezar a anotar' })).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  const first = page.getByRole('img', { name: 'Primera foto de la secuencia con la que empiezas' });
  await expect(first).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'taken-batch', { moving: [first] });
}

// Answers the sequence that the canvas shows, on both fields of the batch, and waits for the
// window to say that the answer is saved (UC-02 main flow).
async function answerInTheWindow(session: Session, first: boolean): Promise<void> {
  const { page, hands } = session;
  const animal = page.getByRole('checkbox', { name: /Animal 1/u });
  await expect(animal).toBeVisible({ timeout: CORE_WORK_MS });
  // The window selects the only animal of a sequence by itself, and a second press would
  // deselect it.
  if (!(await animal.isChecked())) {
    await hands.choose(animal);
  }
  const type = page.getByRole('radio', { name: 'Animal', exact: true });
  await expect(type).toBeEnabled({ timeout: CORE_WORK_MS });
  await hands.choose(type);
  await hands.fill(page.getByRole('searchbox', { name: 'Buscar en toda la lista' }), SPECIES);
  const species = page.getByRole('radio', { name: new RegExp(SPECIES, 'u') });
  await expect(species).toBeVisible({ timeout: CORE_WORK_MS });
  await hands.choose(species);
  if (first) {
    await expectScreen(session, 'annotate', { moving: [photoOf(page)] });
  }
  await hands.press(page.getByRole('button', { name: /^Listo, siguiente/u }));
  const next = page.getByRole('button', { name: /^Siguiente secuencia/u });
  await expect(next).toBeVisible({ timeout: CORE_WORK_MS });
  if (first) {
    await expectScreen(session, 'saved-answer');
  }
  await hands.press(next);
}

// The founder opens the batch that she took, once the boxes have reached her, and answers its two
// sequences (UC-02).
async function answerTheBatch(session: Session): Promise<void> {
  const { page, hands } = session;
  await openAfresh(session, 'Anotar');
  const start = page.getByRole('button', { name: 'Ir a mi lote' });
  await expect(start).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'open-batch');
  await hands.press(start);
  // The first sequence of a new annotator opens with the guide of the first time (UC-02 V18).
  const skip = page.getByRole('button', { name: 'Saltar la guía' });
  await expect(skip).toBeVisible({ timeout: CORE_WORK_MS });
  // The guide's dialog covers the whole window, the sidebar included, so the picture holds its
  // card alone.
  await expectScreen(session, 'guide', { only: page.locator('.guide__card') });
  await hands.press(skip);
  await answerInTheWindow(session, true);
  await answerInTheWindow(session, false);
  // With no sequence left, the window asks whether to end the batch (UC-02 V12).
  const end = page.getByRole('button', { name: 'Terminar el lote' });
  await expect(end).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'end-of-batch');
  await hands.press(end);
  const another = page.getByRole('button', { name: 'Tomar otro lote' });
  await expect(another).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'batch-ended');
  await hands.press(another);
}

// The founder, who is also an expert, takes the review batch and answers its doubtful field
// (UC-01 V1, UC-16).
async function reviewTheField(session: Session): Promise<void> {
  const { page, hands } = session;
  await openAfresh(session, 'Revisar');
  const take = page.getByRole('button', { name: 'Tomar este lote' });
  await expect(take).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'offered-review');
  await hands.press(take);
  const start = page.getByRole('button', { name: 'Empezar a revisar' });
  await expect(start).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'taken-review');
  await hands.press(start);
  const animal = page.getByRole('radio', { name: 'Animal', exact: true });
  await expect(animal).toBeEnabled({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'review', { moving: [photoOf(page)] });
  await hands.choose(animal);
  const done = page.getByRole('button', { name: /^Listo, siguiente/u });
  await expect(done).toBeEnabled({ timeout: CORE_WORK_MS });
  await hands.press(done);
  // The saved answer shows the earlier answers, and the same button then leads on (UC-16).
  await expect(page.getByText(/Tu respuesta quedó guardada/u)).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  await expect(done).toBeEnabled({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'reviewed', { moving: [photoOf(page)] });
  await hands.press(done);
  const end = page.getByRole('button', { name: 'Terminar el lote' });
  await expect(end).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'end-of-review');
  await hands.press(end);
  const close = page.getByRole('button', { name: 'Cerrar', exact: true });
  await expect(close).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'review-ended');
  await hands.press(close);
}

// The founder previews the problems and writes the Camtrap DP package (UC-11 main flow).
async function exportThePackage(session: Session, destination: string): Promise<void> {
  const { page, hands } = session;
  await open(session, 'Exportar');
  await hands.press(page.getByRole('button', { name: 'Alcance' }));
  await hands.press(page.getByRole('menuitemcheckbox', { name: /Invented river survey/u }));
  await page.keyboard.press('Escape');
  await hands.fill(page.getByRole('textbox', { name: 'Título' }), 'Ríos inventados');
  await hands.fill(page.getByRole('textbox', { name: 'Destino' }), destination);
  for (const licence of ['Licencia de los datos', 'Licencia de las fotos']) {
    await hands.press(page.getByRole('combobox', { name: licence }));
    await hands.press(page.getByRole('option', { name: 'CC BY 4.0', exact: true }));
  }
  const produce = page.getByRole('button', { name: 'Producir el paquete' });
  await expect(produce).toBeEnabled({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'export-form', {
    moving: [page.getByRole('textbox', { name: 'Destino' })],
  });
  await hands.press(produce);
  // The dialog lists the package's problems before PACHA writes it (UC-11 main.2).
  const before = page.getByRole('dialog', { name: 'Antes de escribir el paquete' });
  await expect(before).toBeVisible({ timeout: CORE_WORK_MS });
  await expectScreen(session, 'before-export');
  await hands.press(before.getByRole('button', { name: 'Producir el paquete' }));
  await expect(page.getByRole('heading', { name: 'Paquete listo' })).toBeVisible({
    timeout: CORE_WORK_MS,
  });
  await expectScreen(session, 'package-ready');
}

async function walk(session: Session, world: CoreWorld): Promise<void> {
  const { page } = session;
  // UC-46: the founder founds the organisation on a network drive.
  await foundThroughTheWindow(page, session.hands, (screen) =>
    expectScreen(session, `founding-${screen}`),
  );
  await world.run('register-the-fieldwork');
  // The window reads her new roles when it starts again.
  await page.reload();
  await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible();
  await dismissTheWarning(session);
  await expectHome(session);

  // UC-14 and UC-06: the founder imports the card and cuts it into batches.
  await importTheCard(session, world.card);
  await partitionInTheWindow(session);
  await world.run('sign-up-the-annotators');

  // UC-01 and UC-02: the founder takes a batch, another annotator draws its boxes, and the
  // founder answers it. The two others then give the same answers, so that the consensus rule
  // makes its fields Final, and one of them flags a field of the other batch (D-272).
  await takeTheBatch(session);
  await world.run('box-the-founders-batch');
  await answerTheBatch(session);
  await world.run('answer-for-the-others');
  await world.run('cut-review-batch');

  // UC-16 and UC-11: the founder reviews the flagged field and exports the package.
  await reviewTheField(session);
  await exportThePackage(session, world.export);
  await world.run('check-export');

  // UC-10: the notices show what the exchanges told the founder. No picture holds them, since
  // their count follows how many exchanges ran while a person waited for a role.
  await goTo(page, '#/avisos');
  await expect(page.getByRole('heading', { level: 1, name: 'Avisos' })).toBeVisible();
  await expect(page.getByText(/espera un rol/u).first()).toBeVisible({ timeout: CORE_WORK_MS });
  await expectNoViolation(page);
}

async function journey(folder: string, world: CoreWorld, withKeyboard: boolean): Promise<void> {
  const application = await electron.launch({
    args: ['.'],
    cwd: WINDOW,
    // The window writes each time in its computer's zone, which UTC makes one for every run.
    env: { ...process.env, TZ: 'UTC', PACHA_DATA_DIR: join(folder, 'window') },
  });
  try {
    const page = await application.firstWindow();
    // Only the date stands still; the window's timers keep running.
    await page.clock.setFixedTime(WINDOW_NOW);
    await page.setViewportSize({ width: 1440, height: 900 });
    await relayToCore(application, world.computers.office.origin, world.computers.office.key);
    await page.bringToFront();
    await walk(
      {
        page,
        hands: withKeyboard ? keyboard(page) : pointer(),
        // The baselines are drawn on Linux, as those of every other journey.
        pictured: !withKeyboard && process.platform === 'linux',
      },
      world,
    );
    await expectNoUnknownFailure(application);
  } finally {
    // A window left open would write into the journey's folder after the test removed it
    // (C18 of D-1066).
    await application.close();
  }
}

for (const withKeyboard of [false, true]) {
  const hands = withKeyboard ? 'the keyboard alone' : 'the pointer';
  test(`the core journey of version 0.1.0 with ${hands}`, async () => {
    // The screens write the folders that the person typed, so on Linux, where the pictures are
    // compared, the folder's path has one length whatever the checkout and TMPDIR are.
    const root = process.platform === 'linux' ? '/tmp' : tmpdir();
    const folder = await mkdtemp(join(root, 'pacha-journey-'));
    try {
      const world = await startWorld<'office', CoreStep>(
        folder,
        'tests.support.core_journey_world',
      );
      try {
        await journey(folder, world, withKeyboard);
      } finally {
        await world.stop();
      }
    } finally {
      await rm(folder, { recursive: true, force: true });
    }
  });
}
