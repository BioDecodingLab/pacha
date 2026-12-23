/**
 * The journeys of the dataset versions (UC-38 main, V2, V3, E1; UC-08 main, V2, V3, V5, E1 to E5
 * and E7): Playwright opens their stories in the built Storybook, checks each state with axe,
 * walks one path with the keyboard alone and compares the screens with their baselines at 1440,
 * 1024 and 640 px wide (D-402, D-403, D-1119). A reviewer approves each baseline against its
 * Figma frame (D-1117).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const PREFIX = 'screens-dataset-versions--';
const LIST = `${PREFIX}list`;
const PREVIEW = `${PREFIX}preview`;
const SAVED = `${PREFIX}saved`;

// Each state's story, with what shows once its play function has ended.
const STATES: readonly { readonly id: string; readonly ready: (page: Page) => Locator }[] = [
  { id: LIST, ready: (page) => page.getByRole('button', { name: 'Ver informe de selva-2025-v1' }) },
  { id: `${PREFIX}report`, ready: (page) => page.getByText(/Se añadió Pava andina/u) },
  {
    id: `${PREFIX}older`,
    ready: (page) => page.getByText(/nunca se podrá repetir entera\./u).first(),
  },
  { id: `${PREFIX}empty`, ready: (page) => page.getByText(/Ninguna versión coincide/u) },
  { id: `${PREFIX}refused`, ready: (page) => page.getByRole('alert') },
  { id: PREVIEW, ready: (page) => page.getByRole('button', { name: 'Revisar la propuesta' }) },
  {
    id: `${PREFIX}how-drawn`,
    ready: (page) => page.getByRole('heading', { name: 'Cómo sorteó PACHA la prueba' }),
  },
  {
    id: `${PREFIX}thin-categories`,
    ready: (page) => page.getByRole('dialog', { name: 'Categorías con pocos ejemplos' }),
  },
  {
    id: `${PREFIX}no-test-place`,
    ready: (page) => page.getByRole('dialog', { name: 'Categorías sin lugar de prueba' }),
  },
  {
    id: `${PREFIX}no-draw-passes`,
    ready: (page) => page.getByRole('dialog', { name: /Ningún reparto pasa/u }),
  },
  { id: `${PREFIX}warnings`, ready: (page) => page.getByText(/Sin cifra de acuerdo/u) },
  { id: SAVED, ready: (page) => page.getByRole('region', { name: 'Detalles' }) },
];

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

test.use({ reducedMotion: 'reduce' });

async function noViolations(page: Page): Promise<void> {
  expect((await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).violations).toEqual([]);
}

async function settled(page: Page): Promise<void> {
  await page.waitForFunction(() => document.getAnimations().length === 0);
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
      await settled(page);

      await noViolations(page);
    });
  }
}

// Presses Tab until the control holds the focus, so the path needs no pointer.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (
    let step = 0;
    step < 80 && !(await control.evaluate((el) => el === document.activeElement));
    step += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

test('the keyboard alone names a survey, previews, saves and exports a version', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  // The story of the list plays no act, so the path starts at an untouched screen.
  await openStory(page, origin, storyIds, LIST);
  await page.getByRole('rowheader', { name: /selva-2025-v1/u }).waitFor();

  await tabTo(page, page.getByRole('button', { name: 'Campañas', exact: true }));
  await page.keyboard.press('Enter');
  const survey = page.getByRole('menuitemcheckbox', { name: 'Monitoreo 2026' });
  await expect(survey).toBeFocused();
  await page.keyboard.press('Space');
  await expect(survey).toBeChecked();
  await page.keyboard.press('Escape');

  const generate = page.getByRole('button', { name: 'Generar un conjunto' });
  for (let step = 0; step < 6; step += 1) {
    await page.keyboard.press('Shift+Tab');
    if (await generate.evaluate((el) => el === document.activeElement)) {
      break;
    }
  }
  await expect(generate).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: /^Vista previa/u })).toBeVisible();

  const confirm = page.getByRole('button', { name: 'Confirmar y guardar la versión' });
  await tabTo(page, confirm);
  await page.keyboard.press('Enter');
  const name = page.getByRole('textbox', { name: 'Nombre de la línea' });
  await expect(name).toBeFocused();
  await page.keyboard.type('selva-2026');
  await noViolations(page);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'selva-2026-v1' })).toBeVisible();

  await tabTo(page, page.getByRole('button', { name: 'Exportar en COCO Camera Traps' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('status').filter({ hasText: 'dataset-versions/' })).toBeVisible();
});

// The frame holds the window's height and scrolls only its content, so a baseline grows the window
// until the whole screen fits. The height counts as settled once two readings agree, since a
// resize can wrap the screen's text again.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural] = await page.evaluate((): [number, number, number] => [
        window.innerHeight,
        document.querySelector('.shell__content')?.clientHeight ?? 0,
        Math.ceil(document.querySelector('.versions')?.getBoundingClientRect().height ?? 0),
      ]);
      const height = Math.max(inner - client + natural, 560);
      const unchanged = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return unchanged;
    })
    .toBe(true);
}

test.describe('visual baselines', () => {
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  const SCREENS: readonly { readonly id: string; readonly ready: (page: Page) => Locator }[] = [
    {
      id: LIST,
      ready: (page) => page.getByRole('button', { name: 'Ver informe de selva-2025-v1' }),
    },
    { id: PREVIEW, ready: (page) => page.getByRole('button', { name: 'Revisar la propuesta' }) },
    { id: SAVED, ready: (page) => page.getByRole('region', { name: 'Detalles' }) },
  ];

  for (const { id, ready } of SCREENS) {
    for (const width of WIDTHS) {
      test(`${id} at ${String(width)} px wide matches its baseline`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 960 });
        await openStory(page, origin, storyIds, id);
        await ready(page).waitFor();
        await showWholeContent(page, width);
        await settled(page);

        await expect(page).toHaveScreenshot(`${id}-${String(width)}.png`, {
          fullPage: true,
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }

  // The dark mode keeps one baseline for each screen at 1440 px, since it changes colours only.
  for (const { id, ready } of SCREENS) {
    test(`${id} in the dark mode at 1440 px wide matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 960 });
      await openStory(page, origin, storyIds, id, 'oscuro');
      await ready(page).waitFor();
      await showWholeContent(page, 1440);
      await settled(page);

      await expect(page).toHaveScreenshot(`${id}-oscuro-1440.png`, {
        fullPage: true,
        maxDiffPixelRatio: 0.001,
      });
    });
  }
});
