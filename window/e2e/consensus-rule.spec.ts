/**
 * The consensus rule page's journeys: Playwright opens the page's stories in the built Storybook
 * and checks each state with axe, one path with the keyboard alone, and the visual baselines at
 * 1440, 1024 and 640 px wide (UC-37, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the page's own flow from the
 * parameters to the rule in force without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-consensus-rule--';

// Each state of the page, with what shows once its story's steps have run.
const STATES = {
  parameters: 'Todos los valores son los recomendados.',
  effect: 'RIV06_R1-0035',
  warning: 'Las anotadoras activas no bastan',
  'stays-sensitive': 'sigue siendo sensible',
  'species-removed': 'Una estación ya protegida sigue protegida.',
  'out-of-range': 'debe estar entre',
  meanwhile: 'Rige la versión 8',
  superseded: 'llegó antes a la nube',
  confirmed: 'La regla en vigor',
  'show-answers': '¿Mostrar las respuestas de este campo?',
  reject: 'Rechazar la propuesta',
  'names-not-built': 'Esta parte de PACHA todavía no está construida.',
  'core-unavailable': 'PACHA todavía no responde.',
  'no-role': 'Solo una coordinadora ve y cambia la regla de consenso.',
} as const;

type State = keyof typeof STATES;

// The states that the Figma draws, each with a baseline at each width (D-1117).
const BASELINES = [
  'parameters',
  'effect',
  'warning',
  'stays-sensitive',
  'species-removed',
  'superseded',
  'confirmed',
] as const;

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

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of ['parameters', 'effect', 'superseded'] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await open(page, origin, storyIds, state, 1440, 'oscuro');

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

// The frame holds the window's height and scrolls only its content, so a baseline grows the
// window until the whole page fits. The height counts as settled once two readings agree,
// since a resize can wrap the page's text again.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural] = await page.evaluate(() => [
        window.innerHeight,
        document.querySelector('.shell__content')?.clientHeight ?? 0,
        Math.ceil(document.querySelector('.rule-page')?.getBoundingClientRect().height ?? 0),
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
  // A story's last step may leave the content scrolled.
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
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

test('the parameters in the dark mode match their baseline at 1440 px', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, origin, storyIds, 'parameters', 1440, 'oscuro');
  await showWholeContent(page, 1440);

  await expect(page).toHaveScreenshot(`${STORY}parameters-oscuro-1440.png`, {
    animations: 'disabled',
    maxDiffPixelRatio: 0.001,
  });
});

// Presses Tab until the control holds the focus. The page holds every parameter's help, input,
// slider and button, so the walk allows many presses.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 200; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

test('a coordinator changes the rule with the keyboard alone (UC-37 main)', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, origin, storyIds, 'parameters', 1440);
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });

  await tabTo(page, page.getByRole('textbox', { name: 'Confianza objetivo', exact: true }));
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.type('0,975');
  await tabTo(page, page.getByRole('button', { name: 'Ver el efecto' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('region', { name: 'El efecto de los valores nuevos' })).toBeVisible();
  await tabTo(page, page.getByRole('button', { name: 'Confirmar la regla' }).first());
  await page.keyboard.press('Enter');

  await expect(page.getByRole('region', { name: 'La regla en vigor' })).toBeFocused();
  await expect(page.getByText('Versión 8 en vigor, firmada por Greta Rivas.')).toBeVisible();
});
