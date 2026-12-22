/**
 * The export screen's journeys: Playwright opens the screen's stories in the built Storybook and
 * checks each state with axe, one path with the keyboard alone from the blank form to the page
 * «Paquete listo», and the visual baselines at 1440, 1024 and 640 px wide (UC-11 main flow, V4,
 * E3 and E4, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the screen's own flow from the
 * form to the written package without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-export-package--';

// Every state of the screen, as the stories name them.
const STATES = [
  'form',
  'missing-licence',
  'before-writing',
  'before-writing-locked',
  'writing',
  'ready',
  'validation-failed',
  'nothing-reaches',
  'core-unavailable',
  'role-refused',
  'no-member',
] as const;

type State = (typeof STATES)[number];

// The states that the Figma draws, which carry a visual baseline at each width: frames 58:5368
// (missing-licence), 959:174266 (before-writing) and 58:5621 (ready). The others are the states
// that the frames lack (D-1117).
const BASELINES = [
  'form',
  'missing-licence',
  'before-writing',
  'ready',
  'validation-failed',
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// The frame fills the page, so the focus leaves for the page's body, and the first Tab reaches
// the skip link, the first control of the page.
async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

// Presses Tab until the control holds the focus, and fails after sixty presses.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 60; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

// The screen reads and plays its flow after the first paint, so each check waits for what the
// state shows once the flow ends.
async function settled(page: Page, state: State): Promise<void> {
  const ready: Record<State, string> = {
    form: 'Qué va en el paquete',
    'missing-licence': 'Falta la licencia de las fotos.',
    'before-writing': 'Antes de escribir el paquete',
    'before-writing-locked': 'Antes de escribir el paquete',
    writing: 'Escribiendo el paquete…',
    ready: 'Lo que conviene saber',
    'validation-failed': 'El paquete no se escribió',
    'nothing-reaches':
      'Nada alcanza el nivel de evidencia. El paquete quedaría vacío. Cambia el alcance o el nivel.',
    'core-unavailable': 'Volver a intentarlo',
    'role-refused': 'Volver a intentarlo',
    'no-member': 'Entra con tu cuenta para exportar.',
  };
  await expect(page.getByText(ready[state]).first()).toBeVisible();
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

for (const state of STATES) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of ['form', 'before-writing', 'ready'] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`, 'oscuro');
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

// The frame holds the window's height and scrolls only its content, so a baseline grows the
// window until the whole screen fits. The height counts as settled once two readings agree,
// since a resize can wrap the screen's text again.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural] = await page.evaluate(() => [
        window.innerHeight,
        document.querySelector('.shell__content')?.clientHeight ?? 0,
        Math.ceil(document.querySelector('.export')?.getBoundingClientRect().height ?? 0),
      ]);
      const height = Math.max(inner - client + natural, 560);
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
      await openStory(page, origin, storyIds, `${STORY}${state}`);
      await settled(page, state);
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

test('a coordinator exports a package with the keyboard alone (UC-11 main flow)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}journey`);
  await expect(page.getByRole('heading', { name: 'Qué va en el paquete' })).toBeVisible();
  await startAtTheTop(page);

  // Step 1: the scope, with a tick on one survey and Escape to close the list.
  const scope = page.getByRole('button', { name: 'Alcance' });
  await tabTo(page, scope);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('menuitemcheckbox', { name: 'Todas las campañas' })).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(
    page.getByRole('menuitemcheckbox', { name: 'Monitoreo 2025 · feb–jun 2025' }),
  ).toBeFocused();
  await page.keyboard.press('Space');
  await page.keyboard.press('Escape');
  await expect(scope).toBeFocused();
  await expect(page.getByRole('textbox', { name: 'Diseño de muestreo' })).toHaveValue(
    'El de Monitoreo 2025',
  );

  // The title, the licence of the photos and the destination.
  await tabTo(page, page.getByRole('textbox', { name: 'Título' }));
  await page.keyboard.type('Cámaras del sendero norte, 2025');
  const photos = page.getByRole('combobox', { name: 'Licencia de las fotos' });
  await tabTo(page, photos);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('option', { name: 'CC0' })).toBeFocused();
  // The list moves one option for each press, so each press waits for the focus to arrive.
  await page.keyboard.press('ArrowDown');
  await expect(page.getByRole('option', { name: 'CC BY 4.0' })).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(page.getByRole('option', { name: 'CC BY-NC 4.0' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(photos).toHaveText(/CC BY-NC 4\.0/u);
  await tabTo(page, page.getByRole('textbox', { name: 'Destino' }));
  await page.keyboard.type('D:\\Exportes');

  // Steps 2 and 3: Enter in the field asks for the package, and the dialog holds the focus.
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Antes de escribir el paquete' });
  await expect(dialog).toBeVisible();
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
  await tabTo(page, dialog.getByRole('button', { name: 'Producir el paquete' }));
  await page.keyboard.press('Enter');

  // Step 4: the page «Paquete listo» takes the focus.
  const ready = page.getByRole('heading', { name: 'Paquete listo' });
  await expect(ready).toBeFocused();
  const last = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(last.violations).toEqual([]);
});
