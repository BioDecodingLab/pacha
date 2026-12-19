/**
 * The journeys of the synchronisation (UC-10 main, V1 to V3, E1, E3): Playwright opens their
 * stories in the built Storybook, checks each state with axe, walks one path with the keyboard
 * alone and compares the screens with their baselines at 1440, 1024 and 640 px wide (D-402,
 * D-403, D-1119). A reviewer approves each baseline against its Figma frame (D-1117).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const TOP_BAR = 'screens-synchronisation--top-bar';
const MAIN_FLOW = 'screens-synchronisation--synchronised';
const OFFLINE_TOP_BAR = 'screens-synchronisation--top-bar-offline';
const STORE_FULL = 'screens-synchronisation--store-full';

// Each state's story, with the text that shows once its play function has ended, since under
// load a story's first text shows before its play ends and axe would check a state in between.
const STATES: readonly { readonly id: string; readonly ready: (page: Page) => Locator }[] = [
  { id: MAIN_FLOW, ready: (page) => page.getByText('vacía') },
  { id: 'screens-synchronisation--waiting', ready: (page) => page.getByText('4 registros') },
  { id: 'screens-synchronisation--nothing-new', ready: (page) => page.getByText('nada nuevo') },
  {
    id: 'screens-synchronisation--mixed',
    ready: (page) => page.getByText(/1 campo llegó a Final/u),
  },
  {
    id: 'screens-synchronisation--photos-waiting',
    ready: (page) => page.getByRole('switch', { checked: true }),
  },
  { id: 'screens-synchronisation--first-time', ready: (page) => page.getByText('unos 3 minutos') },
  {
    id: 'screens-synchronisation--first-time-unplanned',
    ready: (page) => page.getByText('PACHA aún no sabe cuánto va a recibir.'),
  },
  { id: 'screens-synchronisation--offline', ready: (page) => page.getByText('desde hace 4 h') },
  {
    id: 'screens-synchronisation--offline-coordinator',
    ready: (page) => page.getByText('23 registros'),
  },
  { id: STORE_FULL, ready: (page) => page.getByText('a las 10:35:22') },
  {
    id: 'screens-synchronisation--store-refused',
    ready: (page) => page.getByText('La nube no acepta los archivos de esta computadora.'),
  },
  {
    id: 'screens-synchronisation--stopped-halfway',
    ready: (page) => page.getByText(/Nada incompleto se aplicó/u),
  },
  {
    id: 'screens-synchronisation--new-key-needed',
    ready: (page) => page.getByText('PACHA no envía nada hasta tener una llave nueva.'),
  },
  { id: 'screens-synchronisation--six-steps', ready: (page) => page.getByText('Informar.') },
  {
    id: 'screens-synchronisation--working',
    ready: (page) => page.getByRole('status').filter({ hasText: 'PACHA está sincronizando' }),
  },
  {
    id: 'screens-synchronisation--request-refused',
    ready: (page) => page.getByRole('alert').filter({ hasText: 'El núcleo no aceptó' }),
  },
  {
    id: 'screens-synchronisation--core-unavailable',
    ready: (page) => page.getByText(/PACHA todavía no responde/u),
  },
  { id: TOP_BAR, ready: (page) => page.getByRole('button', { name: /^Sincronizado ?\./u }) },
  {
    id: OFFLINE_TOP_BAR,
    ready: (page) => page.getByRole('button', { name: /^Sin conexión · 1 h · 2 por enviar ?\./u }),
  },
  {
    id: 'screens-synchronisation--top-bar-full',
    ready: (page) => page.getByRole('button', { name: /^Nube llena · 4 por enviar ?\./u }),
  },
  {
    id: 'screens-synchronisation--top-bar-unanswered',
    ready: (page) => page.getByRole('button', { name: /^Sincronización ?\./u }),
  },
  {
    id: 'screens-synchronisation--top-bar-signed-out',
    ready: (page) => page.getByRole('heading', { level: 1, name: 'Inicio' }),
  },
];

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the pill's icon holds still and the screenshots repeat (D-1106).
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

test('the keyboard alone opens the dialog, sets the switch, reads the six steps and closes it', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, TOP_BAR);
  const pill = page.getByRole('button', { name: /^Sincronizado ?\./u });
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
  const dialog = page.getByRole('dialog', { name: /^Sincronizado a las 10:42/u });
  await expect(dialog).toBeVisible();
  await noViolations(page);

  // Radix puts the focus on the dialog's first control: the switch, then the link of the steps.
  const recordsOnly = dialog.getByRole('switch', { name: /Solo registros ahora/u });
  await expect(recordsOnly).toBeFocused();
  await page.keyboard.press('Space');
  await expect(recordsOnly).toBeChecked();
  await page.keyboard.press('Tab');
  const steps = dialog.getByRole('button', { name: 'Ver los seis pasos' });
  await expect(steps).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('listitem')).toHaveCount(6);
  await noViolations(page);

  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(pill).toBeFocused();
});

test.describe('visual baselines', () => {
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  const SCREENS: readonly { readonly id: string; readonly ready: (page: Page) => Locator }[] = [
    { id: MAIN_FLOW, ready: (page) => page.getByText('vacía') },
    { id: STORE_FULL, ready: (page) => page.getByText('a las 10:35:22') },
    {
      id: OFFLINE_TOP_BAR,
      ready: (page) =>
        page.getByRole('button', { name: /^Sin conexión · 1 h · 2 por enviar ?\./u }),
    },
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
        await page.waitForFunction(() => document.getAnimations().length === 0);

        await expect(page).toHaveScreenshot(`${id}-${String(width)}.png`, {
          fullPage: true,
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }

  // The dark mode keeps one baseline for the dialog of the main flow and one for the pill of an
  // offline computer, at 1440 px, since the mode changes colours and not layout.
  for (const { id, ready } of SCREENS.filter((screen) => screen.id !== STORE_FULL)) {
    test(`${id} in the dark mode at 1440 px wide matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 960 });
      await openStory(page, origin, storyIds, id, 'oscuro');
      await ready(page).waitFor();
      await page.waitForFunction(() => document.getAnimations().length === 0);

      await expect(page).toHaveScreenshot(`${id}-oscuro-1440.png`, {
        fullPage: true,
        maxDiffPixelRatio: 0.001,
      });
    });
  }
});
