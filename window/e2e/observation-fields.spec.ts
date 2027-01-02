/**
 * The journeys of the observation fields and the species list: Playwright opens the pages'
 * stories in the built Storybook and checks each state with axe, one path with the keyboard
 * alone, and the visual baselines at 1440, 1024 and 640 px wide (UC-43, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the pages' own flow without a core.
 */

import { expect, type Locator, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { focusPage, openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-observation-fields--';

// Each state of the pages, with what shows once its story's steps have run.
const STATES = {
  list: '40 respuestas lo usan',
  'expert-only': 'Solo una coordinadora puede marcar',
  'no-role': 'Solo una experta o una coordinadora',
  unavailable: 'PACHA no puede hacerlo ahora.',
  unsaved: 'sin guardar',
  'name-held': 'ya lo tiene el valor',
  'new-field': 'El rango y la diferencia cuentan',
  restrict: 'ya tiene 7 respuestas',
  readers: '2 respuestas pasarían',
  species: 'Lycalopex culpaeus',
  'species-empty': 'La lista aún no tiene especies.',
  'species-off-the-list': 'Se identifica por individuo',
  'species-on-the-list': 'Se identifica por individuo',
  'species-leaving-the-list': 'El catálogo guarda 4 individuos de esta especie.',
  table: 'Columnas que PACHA lee',
  'table-result': 'Rechazados porque el nombre ya está en uso:',
  'table-lacks-column': 'le falta la columna de nombres científicos',
  split: 'Valor que se divide',
} as const;

type State = keyof typeof STATES;

// The states that the Figma draws, each with a baseline at each width (D-1117).
const BASELINES = ['list', 'unsaved', 'new-field', 'species'] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// The story's steps run after the first paint, so each check waits for what the state shows.
async function open(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  state: State,
  width: number,
  mode?: 'oscuro',
): Promise<void> {
  await page.setViewportSize({ width, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}${state}`, mode);
  await expect(page.getByText(STATES[state]).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

for (const state of Object.keys(STATES) as State[]) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await open(page, origin, storyIds, state, 1440);

    const results = await scanAccessibility(page);

    expect(results.violations).toEqual([]);
  });
}

for (const state of BASELINES) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await open(page, origin, storyIds, state, 1440, 'oscuro');

    const results = await scanAccessibility(page);

    expect(results.violations).toEqual([]);
  });
}

// The frame holds the window's height and scrolls only its content, so a baseline grows the
// window until the whole page fits.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural] = await page.evaluate(() => [
        window.innerHeight,
        document.querySelector('.shell__content')?.clientHeight ?? 0,
        Math.ceil(document.querySelector('.fields-page')?.getBoundingClientRect().height ?? 0),
      ]);
      const height = Math.max(inner - client + natural, 560);
      const settled = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return settled;
    })
    .toBe(true);
  await page.evaluate(() => {
    document.querySelector('.shell__content')?.scrollTo(0, 0);
    (document.activeElement as HTMLElement | null)?.blur();
  });
}

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await open(page, origin, storyIds, state, width);
      if (state !== 'new-field') {
        await showWholeContent(page, width);
      }

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

// Presses Tab until the control holds the focus.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 80; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

test('a coordinator gives the species table with the keyboard alone (UC-43 V2)', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, origin, storyIds, 'species', 1440);
  await focusPage(page);

  await tabTo(page, page.getByRole('button', { name: 'Importar una lista (CSV)' }));
  await page.keyboard.press('Enter');
  await tabTo(page, page.getByRole('textbox', { name: 'O pega la tabla aquí' }));
  await page.keyboard.type('nombre;nombre científico\nPuma;Puma concolor');
  await tabTo(page, page.getByRole('button', { name: 'Agregar los valores' }));
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Se agregó 1 de 1 especie' })).toBeVisible();
  // The dialog's cross is a «Cerrar» too, and the button under the result is the last one.
  await tabTo(page, page.getByRole('button', { name: 'Cerrar' }).last());
  await page.keyboard.press('Enter');

  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(page.getByRole('region', { name: 'Taxonomía', exact: true })).toBeVisible();
});
