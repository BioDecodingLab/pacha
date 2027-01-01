/**
 * The journey of UC-51 on the built stories: axe on every state in both modes, the keyboard
 * alone from the home to a pending item, to a founding step through the commitment and through
 * the search to a camera, and the baselines
 * (D-1106, D-1117).
 */

import { expect, type Locator, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { focusPage, openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-home--';

// Each state, with what shows once its story's steps have run.
const STATES = {
  coordinator: 'Lo siguiente, por rol',
  annotator: 'Devolver el lote',
  expert: 'Para ti hoy',
  specialist: 'Especialista invitado hasta el',
  practitioner: 'Seguir la ejecución',
  'awaiting-role': 'Eres un miembro que espera un rol',
  'founding-steps': 'Dar la tabla de especies',
  commitment: 'Cada persona lo lee y lo acepta al registrarse.',
  'nothing-awaits': 'hay 3 en oferta',
  offline: 'Trabajas sin conexión.',
  'not-built': 'PACHA todavía no puede mostrar lo que te espera.',
  'register-preview': 'Respondiste «no»: esto se iría',
  'register-erased': 'pasaron a «Papelera»',
  'register-refused': 'PACHA no pudo guardar tu respuesta.',
  search: 'Lote EST25-1002-c4d2',
} as const;

type State = keyof typeof STATES;

// The states that the Figma draws, each with a baseline at each width (D-1117).
const BASELINES = [
  'coordinator',
  'annotator',
  'expert',
  'specialist',
  'practitioner',
  'awaiting-role',
  'register-preview',
  'register-erased',
  'search',
] as const;

const DARK = [
  'coordinator',
  'annotator',
  'expert',
  'specialist',
  'practitioner',
  'search',
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce', timezoneId: 'UTC' });

async function open(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  state: State,
  width: number,
  mode?: 'oscuro',
): Promise<void> {
  // The greeting and the dates follow the clock, so the clock holds the fixtures' Monday.
  await page.clock.setFixedTime(new Date(Date.UTC(2026, 9, 5, 9, 30)));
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

for (const state of DARK) {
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

// Presses Tab from the top of the page until the control holds the focus, so that a control
// which the keyboard cannot reach fails the journey.
async function tabTo(page: Page, control: Locator): Promise<void> {
  await focusPage(page);
  for (let presses = 0; presses < 60; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

test('a keyboard reaches a pending item with Tab and opens it', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, origin, storyIds, 'coordinator', 1440);

  await tabTo(page, page.getByRole('button', { name: /secreto del cliente/u }));
  await page.keyboard.press('Enter');

  await expect(page).toHaveURL(/#\/reemplazar-cliente$/u);
});

test('a keyboard opens and leaves the commitment, then opens the next founding step', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, origin, storyIds, 'founding-steps', 1440);
  const steps = page.getByRole('region', { name: 'Prepara tu organización' });
  const commitment = steps.getByRole('button', {
    name: 'Escribir el compromiso de confidencialidad',
  });

  await tabTo(page, commitment);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog').getByRole('textbox')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(commitment).toBeFocused();

  await page.keyboard.press('Tab');
  await expect(steps.getByRole('button', { name: 'Invitar personas' })).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(page).toHaveURL(/#\/personas$/u);
});

test('the titles that take the focus after a save keep their ring off the line below', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, origin, storyIds, 'founding-steps', 1440);
  // A key first, so that the browser draws the ring of the focus that the test then gives.
  await page.keyboard.press('Tab');

  for (const title of [
    page.getByRole('heading', { level: 1 }),
    page.getByRole('heading', { name: 'Prepara tu organización' }),
  ]) {
    await title.focus();

    await expect(title).toHaveCSS('outline-style', 'solid');
    await expect(title).toHaveCSS('outline-offset', '0px');
  }
});

test('a keyboard finds a camera with Ctrl K and opens it', async ({ page, origin, storyIds }) => {
  await open(page, origin, storyIds, 'coordinator', 1440);
  const item = page.getByRole('button', { name: /secreto del cliente/u });
  await tabTo(page, item);
  const search = page.getByRole('combobox', { name: 'Buscar en PACHA' });
  await page.keyboard.press('Control+k');
  await expect(search).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(item).toBeFocused();

  await page.keyboard.press('Control+k');
  await page.keyboard.type('EST04');
  // The first match is the active row, and the arrows move from it and back.
  const camera = page.getByRole('option', { name: /^EST04/u });
  await expect(camera).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.press('ArrowDown');
  await expect(camera).toHaveAttribute('aria-selected', 'false');
  await page.keyboard.press('ArrowUp');
  await page.keyboard.press('Enter');

  await expect(page).toHaveURL(/#\/camaras$/u);
});

// The content scrolls inside `main`, so the window grows until a picture holds the whole screen.
async function showWholeScreen(page: Page, width: number): Promise<void> {
  const hidden = await page
    .locator('main')
    .first()
    .evaluate((main) => main.scrollHeight - main.clientHeight);
  if (hidden > 0) {
    await page.setViewportSize({ width, height: 900 + hidden });
  }
}

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`the state «${state}» at ${String(width)} px matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await open(page, origin, storyIds, state, width);
      await showWholeScreen(page, width);

      await expect(page).toHaveScreenshot(`${state}-${String(width)}.png`);
    });
  }
}

for (const state of ['coordinator', 'expert'] as const) {
  test(`the state «${state}» in the dark mode matches its baseline`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await open(page, origin, storyIds, state, 1440, 'oscuro');
    await showWholeScreen(page, 1440);

    await expect(page).toHaveScreenshot(`${state}-oscuro-1440.png`);
  });
}
