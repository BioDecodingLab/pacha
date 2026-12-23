/**
 * The journeys of the screen «Lotes»: Playwright opens the screen's stories in the built
 * Storybook and checks each state with axe, one path with the keyboard alone, and the visual
 * baselines at 1440, 1024 and 640 px wide (UC-06, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the screen's own flow from the
 * empty page to the created batches without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-batches--';

// Each state with the text or control that shows it has read what it needs.
const STATES: ReadonlyMap<string, (page: Page) => Locator> = new Map([
  ['loading', (page: Page) => page.getByRole('status', { name: 'Cargando los lotes' })],
  ['empty', (page: Page) => page.getByText('Todavía no hay lotes')],
  ['open-batches', (page: Page) => page.getByText(/lotes por repartir/)],
  ['core-unavailable', (page: Page) => page.getByRole('button', { name: 'Volver a intentar' })],
  ['no-member', (page: Page) => page.getByText(/Entra con tu cuenta/)],
  ['sentence', (page: Page) => page.getByRole('checkbox', { name: /Especie/ })],
  [
    'proposal',
    (page: Page) =>
      page
        .getByRole('table', { name: /Propuesta/ })
        .or(page.getByText(/Lote 1/))
        .first(),
  ],
  ['held', (page: Page) => page.getByRole('button', { name: 'Entendido' })],
  ['locked-out', (page: Page) => page.getByRole('button', { name: 'Esperar' })],
  [
    'nothing-enters',
    (page: Page) => page.getByRole('heading', { name: 'Ninguna secuencia entra' }),
  ],
  ['size-out-of-range', (page: Page) => page.getByText('Corrige el tamaño para ver la propuesta.')],
  ['prioritised-set', (page: Page) => page.getByText('rango 121').first()],
  ['lapsed', (page: Page) => page.getByText(/pero nadie tocó/)],
  ['lapsed-taken', (page: Page) => page.getByText(/Tu reserva de .* venció/)],
  ['created', (page: Page) => page.getByRole('heading', { name: 'Se crearon 4 lotes' })],
  ['waiting', (page: Page) => page.getByRole('dialog').getByText(/RIV03_R1-001/)],
  ['not-counted', (page: Page) => page.getByRole('heading', { name: 'Tus lotes no cuentan' })],
]);

// The states that carry a visual baseline at each width: those that the Figma draws, in frames
// 143:14309 (loading), 136:13449 (empty), 52:3183 (proposal), 61:5977 (held), 603:92891 (move),
// and the case screens 237:23356 (E1), 237:23659 (E3), 237:23962 (E4), 925:142754 and
// 925:143103 (E6). The page of the created batches has no frame, and its baselines show that its
// text stays in its cells (D-402).
const BASELINES = [
  'loading',
  'empty',
  'proposal',
  'held',
  'move',
  'nothing-enters',
  'locked-out',
  'size-out-of-range',
  'lapsed',
  'lapsed-taken',
  'created',
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so dialogs open at once and the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

// Presses Tab until the control holds the focus, and fails after eighty presses.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 80; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

async function settled(page: Page, ready: Locator): Promise<void> {
  await expect(ready).toBeVisible();
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

async function openState(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  state: string,
  mode: 'claro' | 'oscuro' = 'claro',
): Promise<void> {
  const move = state === 'move';
  await openStory(page, origin, storyIds, `${STORY}${move ? 'proposal' : state}`, mode);
  const ready = STATES.get(move ? 'proposal' : state);
  if (ready !== undefined) {
    await settled(page, ready(page));
  }
  if (move) {
    await page.getByRole('checkbox', { name: 'Marcar Lote 2' }).check();
    await page.getByRole('button', { name: 'Mover secuencias' }).click();
    await settled(page, page.getByRole('dialog').getByText('RIV03_R2-001'));
  }
}

async function violations(page: Page): Promise<unknown[]> {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  return results.violations;
}

for (const state of [...STATES.keys(), 'move']) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openState(page, origin, storyIds, state);

    expect(await violations(page)).toEqual([]);
  });
}

for (const state of ['empty', 'proposal', 'move'] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openState(page, origin, storyIds, state, 'oscuro');

    expect(await violations(page)).toEqual([]);
  });
}

// The frame holds the window's height and scrolls only its content, so a baseline grows the
// window until the whole screen fits, or the whole dialog when one is open.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural, veilExtra] = await page.evaluate(() => {
        const veil = document.querySelector('.dialog-veil');
        return [
          window.innerHeight,
          document.querySelector('.shell__content')?.clientHeight ?? 0,
          Math.ceil(document.querySelector('.batches')?.getBoundingClientRect().height ?? 0),
          veil === null ? -1 : veil.scrollHeight - veil.clientHeight,
        ];
      });
      const height =
        veilExtra < 0 ? Math.max(inner - client + natural, 560) : inner + Math.max(veilExtra, 0);
      const settledHeight = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return settledHeight;
    })
    .toBe(true);
}

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openState(page, origin, storyIds, state);
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

test('a coordinator cuts batches with the keyboard alone (UC-06 main)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'empty');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Partir en lotes' }));
  await page.keyboard.press('Enter');
  const species = page.getByRole('checkbox', { name: /Especie/ });
  await expect(species).toBeVisible();
  await tabTo(page, species);
  await page.keyboard.press('Space');
  await expect(page.getByText(/Propuesta: 4 lotes/).first()).toBeVisible();

  await tabTo(page, page.getByRole('button', { name: 'Aceptar la partición' }));
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Se crearon 4 lotes' })).toBeVisible();
  await expect(page.getByText('MON25-1002-7f30')).toBeVisible();
  expect(await violations(page)).toEqual([]);
});

test('a lapsed lock makes PACHA propose again (UC-06 E6)', async ({ page, origin, storyIds }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'lapsed');

  await expect(page.getByText(/No cambió nada/)).toBeVisible();
  await expect(page.getByText(/Propuesta: 4 lotes/).first()).toBeVisible();
});
