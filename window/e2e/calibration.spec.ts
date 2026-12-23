/**
 * The calibration's journeys: Playwright opens its stories in the built Storybook and checks
 * each state with axe, one path with the keyboard alone, and the visual baselines at 1440, 1024
 * and 640 px wide (UC-47, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the page's own flow from the
 * request to the saved calibration without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-calibration--';

// Each state of the calibration, with what shows once its story's steps have run.
const STATES = {
  before: 'Calibra la regla para ver',
  ready: 'Nueva calibración lista',
  learned: 'De la calibración que revisas',
  saved: 'Calibración guardada',
  report: 'Acierto por método',
  declined: 'No se guardó ninguna calibración.',
  'nothing-to-learn': 'Todavía no hay respuestas confirmadas',
  'other-counted': 'Otra coordinadora calibró antes',
  'rule-changed': 'La regla cambió',
  'answers-changed': 'Se calculó otra vez',
  arrived: 'Llegó otra calibración',
  'rule-first': 'Tu calibración no cuenta',
  waiting: 'Tu calibración espera a la nube',
  offline: 'necesita conexión con la nube',
  unread: 'PACHA no pudo leer el estado',
  'nothing-checked': 'ninguna secuencia al azar',
} as const;

type State = keyof typeof STATES;

// The states that the Figma draws, each with a baseline at each width (D-1117).
const BASELINES = [
  'ready',
  'learned',
  'saved',
  'report',
  'declined',
  'nothing-to-learn',
  'other-counted',
  'rule-changed',
  'answers-changed',
  'arrived',
  'rule-first',
] as const;

// The states that show as a dialog over the rule page.
const DIALOGS: ReadonlySet<State> = new Set([
  'ready',
  'nothing-to-learn',
  'other-counted',
  'rule-changed',
  'answers-changed',
  'arrived',
  'rule-first',
  'offline',
]);

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106), and the organisation's time zone, so a
// stored moment reads the same hour on every machine.
test.use({ reducedMotion: 'reduce', timezoneId: 'America/Guayaquil' });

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

for (const state of ['ready', 'learned', 'report'] as const) {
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
      // A dialog floats over the page, which keeps its own height behind the veil.
      if (!DIALOGS.has(state)) {
        await showWholeContent(page, width);
      }

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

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

test('a coordinator calibrates the rule with the keyboard alone (UC-47 main)', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, origin, storyIds, 'before', 1440);
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });

  await tabTo(page, page.getByRole('button', { name: 'Calibrar con las respuestas de expertos' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toBeVisible();
  await tabTo(page, page.getByRole('button', { name: 'Aceptar la calibración' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Calibración guardada' })).toBeVisible();
  await tabTo(page, page.getByRole('button', { name: 'Entendido' }));
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('button', { name: 'Calibrar con las respuestas de expertos' }),
  ).toBeFocused();
});
