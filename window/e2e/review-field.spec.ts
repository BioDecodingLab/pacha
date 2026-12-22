/**
 * The review screen's journeys: Playwright opens the screen's stories in the built Storybook and
 * checks each state with axe, one path with the keyboard alone, and the visual baselines at 1440,
 * 1024 and 640 px wide (UC-16 steps 1 to 4, V6 and E5, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core with drawn photos, so the journey runs the screen
 * without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-reviewdoubtfulfield--';

// Every state of the screen, as the stories name them.
const STATES = [
  'blind',
  'searching',
  'chosen',
  'answered',
  'conversation',
  'missing-answer',
  'blocked',
  'save-failed',
  'second-look',
  'core-unavailable',
  'end-question',
  'batch-ended',
] as const;

// The states that the Figma draws, with a baseline at each width: frame 50:1784 (blind, and chosen,
// which is the same frame with her choice in the search box), frame 235:16388 (answered), frame
// 926:137802 (second-look), frame 237:41351 (end-question) and frame 927:139341 (batch-ended).
const BASELINES = [
  'blind',
  'chosen',
  'answered',
  'second-look',
  'end-question',
  'batch-ended',
] as const;

// The states whose dialog hides the screen from the accessibility tree and covers it with a veil.
const DIALOGS: Readonly<Record<string, readonly [string, string]>> = {
  'second-look': [
    'Mira otra vez la cuenta',
    'Subiste la cuenta a 2, y la secuencia tiene 1 pista.',
  ],
  'end-question': [
    '¿Quieres terminar el lote de revisión?',
    'Respondiste o escalaste los 4 campos',
  ],
  'batch-ended': ['Tu asignación de revisión quedó Completada', 'Terminaste el lote de revisión'],
};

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

// The screen reads its field and its file after the first paint, so each check waits for the text
// that only its state shows, and for the photo's pixels.
async function settled(page: Page, state: string): Promise<void> {
  const dialog = DIALOGS[state];
  if (dialog !== undefined) {
    const [name, text] = dialog;
    await expect(page.getByRole('dialog', { name })).toContainText(text);
    await page.waitForFunction(() => document.getAnimations().length === 0);
    return;
  }
  const ready: Record<string, string> = {
    blind:
      'Su duda, las propuestas del modelo, las respuestas anteriores y la conversación se muestran cuando respondas.',
    searching: 'Leopardus wiedii',
    chosen: 'Tu respuesta como experta',
    answered: 'Respuesta bloqueada',
    conversation: 'Parece un tigrillo, pero podría ser un margay; la cola se ve larga.',
    'missing-answer':
      'Falta responder Especie. Elige un valor o «Tampoco sé»: todavía no se guardó nada.',
    blocked:
      'Tu respuesta rompe la regla «un animal con cuenta cero» en «Cuántos»: la cuenta no puede ser cero. Todavía no se guardó nada.',
    'save-failed': 'No se guardó tu respuesta. Tu respuesta en este campo ya está bloqueada.',
    'core-unavailable': 'Volver a intentarlo',
  };
  await expect(page.getByText(ready[state] ?? '', { exact: false }).first()).toBeVisible();
  if (state === 'chosen') {
    // The story clicks a row and then leaves the list, so the state is settled once the box holds
    // her choice and no row is left.
    await expect(page.getByRole('searchbox')).toHaveValue('Leopardus wiedii · margay');
    await expect(page.getByRole('radio', { name: /margay/u })).toHaveCount(0);
  }
  if (state !== 'core-unavailable') {
    await expect(page.getByRole('img', { name: /^Foto 1/ })).toBeVisible();
    await expect
      .poll(() =>
        page
          .locator('.annotate-stage__medium')
          .first()
          .evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth),
      )
      .toBeGreaterThan(0);
  }
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

for (const state of STATES) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 960 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of ['blind', 'answered', 'second-look', 'batch-ended'] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 960 });
    await openStory(page, origin, storyIds, `${STORY}${state}`, 'oscuro');
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 960 });
      await openStory(page, origin, storyIds, `${STORY}${state}`);
      await settled(page, state);
      // From 1024 px the crumbs read whole, so the paws may not take their room.
      if (state === 'blind' && width >= 1024) {
        const cut = await page
          .locator('.crumbs__level, .crumbs__current')
          .evaluateAll((crumbs) =>
            crumbs
              .filter((crumb) => crumb.scrollWidth > crumb.clientWidth)
              .map((crumb) => crumb.textContent),
          );
        expect(cut, 'the crumbs that end in an ellipsis').toEqual([]);
      }

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

test('an expert chooses a value, saves it and moves on with the keyboard alone (UC-16 steps 3 and 4)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}blind`);
  await settled(page, 'blind');
  await startAtTheTop(page);

  // Radix's radio group chooses the option that an arrow key moves the focus to only while the key
  // is still down, so the key stays down until the focus moved to margay.
  await tabTo(page, page.getByRole('radio', { name: /tigrillo/u }));
  await page.keyboard.down('ArrowDown');
  await expect(page.getByRole('radio', { name: /margay/u })).toBeFocused();
  await page.keyboard.up('ArrowDown');
  await expect(page.getByRole('radio', { name: /margay/u })).toBeChecked();
  await tabTo(page, page.getByRole('button', { name: /^Listo, siguiente/u }));
  await page.keyboard.press('Enter');
  await expect(page.getByText(/Tu respuesta quedó guardada/u)).toBeVisible();
  await expect(page.getByText('Respuesta bloqueada')).toBeVisible();
  expect(await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).toHaveProperty(
    'violations',
    [],
  );

  // The same button moves on, so the next field shows blind again.
  await page.keyboard.press('Enter');
  await expect(page.getByText('Revisión · 13 de 62 dudas').first()).toBeVisible();
  await expect(page.getByText(/Su duda, las propuestas del modelo/u)).toBeVisible();
});

// A field's line is the only edge of its white box, so WCAG 2.2 asks 3:1 of it, and the focus needs
// a cue that the box at rest lacks (D-1106). The probe takes its colour from the token, so the
// test holds no copy of the hex, and the ring is what sets the focused box apart.
test('the box that holds her choice draws the line of «Marca/ámbar ícono» and adds a ring when it holds the focus', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}chosen`);
  await settled(page, 'chosen');
  const tokenColour = (name: string): Promise<string> =>
    page.evaluate((token) => {
      const probe = document.createElement('span');
      probe.style.color = `var(${token})`;
      document.body.append(probe);
      const colour = getComputedStyle(probe).color;
      probe.remove();
      return colour;
    }, name);
  const line = await tokenColour('--color-marca-ambar-icono');
  const ringColour = await tokenColour('--color-neutros-tinta');
  const box = page.locator('.review-search--chosen .field__box');
  const look = (): Promise<Record<string, string>> =>
    box.evaluate((element) => {
      const style = getComputedStyle(element);
      return {
        line: style.borderTopColor,
        width: style.borderTopWidth,
        ring: style.outlineStyle,
        ringWidth: style.outlineWidth,
        ringColour: style.outlineColor,
      };
    });

  expect(await look()).toMatchObject({ line, width: '2px', ring: 'none' });

  await page.getByRole('searchbox').focus();

  expect(await look()).toMatchObject({
    line,
    width: '2px',
    ring: 'solid',
    ringWidth: '2px',
    ringColour,
  });
});
