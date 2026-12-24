/**
 * The journeys of «Secuencias» (UC-52) against the built Storybook: axe on every state, the
 * baselines of its frames at the three widths of D-402 and D-403, and the path from the list
 * through the sequences with the keyboard alone (D-1106).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-consult-sequences--';

// Every state of the screen and of its dialog, with what shows once the state is ready.
const STATES: ReadonlyMap<string, string> = new Map([
  ['list', 'EST03_R1-0420'],
  ['queue', 'Nadie los responde desde aquí'],
  ['imports', 'Importaciones'],
  ['set-filters', 'Día o noche: De noche'],
  ['nothing-matches', 'sin él entrarían 23'],
  ['partition-dialog', 'no filtra por quién respondió'],
  ['sequence', 'Volver a la lista'],
  ['conversation', 'Parece el mismo animal.'],
  ['person-answers', 'en que difiere'],
  ['no-proposal', 'Volver a la lista'],
  ['unreadable-medium', 'Ir a Importar medios'],
  ['cloud-away', 'Volver a la lista'],
  ['hidden-answers', 'Mostrar las respuestas'],
  ['show-warning', 'Volver a la lista'],
  ['read-failed', 'Secuencias'],
]);

// The states of the frames 975:186454, 976:187118, 980:187131, 980:187593, 980:188055,
// 980:188517, 983:187788, 983:188171, 983:188549, 984:188323 and 984:188677.
const BASELINES = [
  'list',
  'set-filters',
  'nothing-matches',
  'person-answers',
  'sequence',
  'imports',
  'queue',
  'partition-dialog',
  'conversation',
  'no-proposal',
  'unreadable-medium',
  'cloud-away',
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so dialogs open at once and the screenshots hold still (D-1106). The time zone is
// fixed, so every computer draws the same days and hours.
test.use({ reducedMotion: 'reduce', timezoneId: 'America/Guayaquil' });

async function settled(page: Page, state: string): Promise<void> {
  await expect(page.getByText(STATES.get(state) ?? '').first()).toBeVisible();
  await expect(page.getByText('Leyendo…')).toHaveCount(0);
  await page.waitForFunction(
    () =>
      document.getAnimations().length === 0 &&
      [...document.images].every((image) => image.complete),
  );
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
          Math.ceil(document.querySelector('.sequences')?.getBoundingClientRect().height ?? 0),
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

for (const state of STATES.keys()) {
  for (const mode of ['claro', 'oscuro'] as const) {
    test(`axe finds nothing in the state «${state}» in the mode ${mode}`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await openStory(page, origin, storyIds, `${STORY}${state}`, mode);
      await settled(page, state);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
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

// The frame fills the page, so the focus leaves for the page's body, and the first Tab reaches
// the skip link, the first control of the page.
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

test('a coordinator reads one sequence after another with the keyboard alone (UC-52)', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Abrir EST03_R1-0415' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'EST03_R1-0415' })).toBeVisible();
  await startAtTheTop(page);
  await tabTo(page, page.getByRole('button', { name: 'Siguiente' }));
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'EST03_R1-0420' })).toBeVisible();
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
});
