/**
 * The journeys of the background work and the notices (UC-50, UC-51 V2): Playwright opens their
 * stories in the built Storybook, checks each state with axe, walks one path with the keyboard
 * alone and compares the screens with their baselines at 1440, 1024 and 640 px wide (D-402,
 * D-403, D-1119). A reviewer approves each baseline against its Figma frame (D-1117).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const TOP_BAR = 'screens-backgroundwork--top-bar';
const NOTICES = 'screens-backgroundwork--notices';
const MAIN_FLOW = 'screens-backgroundwork--main-flow';

// Each state's story, with the text that shows once its play function has ended, since under
// load a story's first text shows before its play ends and axe would check a state in between.
const STATES: readonly { readonly id: string; readonly ready: (page: Page) => Locator }[] = [
  { id: MAIN_FLOW, ready: (page) => page.getByText('Subida de fotos') },
  {
    id: 'screens-backgroundwork--empty-filter',
    ready: (page) => page.getByText('No hay tareas en esta lista.'),
  },
  {
    id: 'screens-backgroundwork--cancelled',
    ready: (page) => page.getByText('Importación de un archivo de tarjetas'),
  },
  {
    id: 'screens-backgroundwork--cancel-warning',
    ready: (page) => page.getByRole('button', { name: 'Cancelar la evaluación' }),
  },
  {
    id: 'screens-backgroundwork--cancel-warning-unanswered',
    ready: (page) => page.getByRole('alert').filter({ hasText: 'no canceló la tarea' }),
  },
  {
    id: 'screens-backgroundwork--act-refused',
    ready: (page) => page.getByRole('alert').filter({ hasText: 'La lista muestra la tarea' }),
  },
  {
    id: 'screens-backgroundwork--retried',
    ready: (page) => page.getByText(/se detiene en el próximo punto seguro/u),
  },
  {
    id: 'screens-backgroundwork--failed',
    ready: (page) => page.getByText(/se cortó la conexión/u),
  },
  {
    id: 'screens-backgroundwork--core-unavailable',
    ready: (page) => page.getByText(/PACHA todavía no responde/u),
  },
  { id: TOP_BAR, ready: (page) => page.getByRole('button', { name: /Ejecutando el modelo/u }) },
  {
    id: 'screens-backgroundwork--top-bar-signed-out',
    ready: (page) => page.getByRole('link', { name: 'Avisos' }),
  },
  { id: NOTICES, ready: (page) => page.getByRole('heading', { level: 2, name: 'Hoy' }) },
  {
    id: 'screens-backgroundwork--notices-empty',
    ready: (page) => page.getByText('No tienes avisos sin leer.'),
  },
  {
    id: 'screens-backgroundwork--notices-unanswered',
    ready: (page) => page.getByText(/Tus avisos aparecen en cuanto el núcleo/u),
  },
  {
    id: 'screens-backgroundwork--notices-signed-out',
    ready: (page) => page.getByText(/cuando entres con tu cuenta/u),
  },
  {
    id: 'screens-backgroundwork--notices-mark-failed',
    ready: (page) => page.getByRole('alert').filter({ hasText: 'PACHA no pudo marcar' }),
  },
];

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the pill's ring holds still and the screenshots repeat (D-1106).
test.use({ reducedMotion: 'reduce' });

// The frame fills the page, so the focus leaves for the page's body and the first Tab reaches
// the skip link, the first control of the page.
async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

async function noViolations(page: Page): Promise<void> {
  expect((await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).violations).toEqual([]);
}

for (const mode of MODES) {
  for (const { id, ready } of STATES) {
    test(`${id} has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, id, mode);
      await ready(page).waitFor();
      await page.waitForFunction(() => document.getAnimations().length === 0);

      await noViolations(page);
    });
  }
}

test('the keyboard alone opens the work, filters it, closes it and reaches the notices', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, TOP_BAR);
  const pill = page.getByRole('button', { name: /Ejecutando el modelo · 66 %/u });
  await pill.waitFor();
  await startAtTheTop(page);

  // The skip link, the sidebar's one entry, then the pill at the end of the top bar.
  for (
    let step = 0;
    step < 12 && !(await pill.evaluate((el) => el === document.activeElement));
    step += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(pill).toBeFocused();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Lo que PACHA está haciendo' });
  await expect(dialog).toBeVisible();
  await noViolations(page);

  // Radix puts the focus on the dialog's first control, the chosen chip «Todas».
  const dialogStart = dialog.getByRole('radio', { name: 'Todas 4' });
  await expect(dialogStart).toBeFocused();
  // Radix moves the focus in a timer after each arrow key. Under load, a second key could reach
  // «Todas» before that timer runs and move the focus to «En curso» again, so each key waits for
  // the focus to move (D-1119).
  await page.keyboard.press('ArrowRight');
  await expect(dialog.getByRole('radio', { name: /^En curso/u })).toBeFocused();
  await page.keyboard.press('ArrowRight');
  await expect(dialog.getByRole('radio', { name: 'Terminadas 2' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('radio', { name: 'Terminadas 2' })).toHaveAttribute(
    'aria-checked',
    'true',
  );
  await expect(dialog.getByRole('listitem')).toHaveCount(2);

  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(pill).toBeFocused();

  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Avisos' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Avisos' })).toBeVisible();
  await noViolations(page);
});

test.describe('visual baselines', () => {
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  for (const id of [MAIN_FLOW, NOTICES]) {
    for (const width of WIDTHS) {
      test(`${id} at ${String(width)} px wide matches its baseline`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 960 });
        await openStory(page, origin, storyIds, id);
        await page
          .getByRole('listitem')
          .filter({ hasText: /Subida de fotos|Las fotos de tu lote/u })
          .waitFor();
        await page.waitForFunction(() => document.getAnimations().length === 0);

        await expect(page).toHaveScreenshot(`${id}-${String(width)}.png`, {
          fullPage: true,
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }
});
