/**
 * The design system's journeys: Playwright opens the built Storybook in Chromium and checks
 * every gallery of the basic components with axe, with the keyboard alone, with a real pointer
 * and against the visual baselines at the three widths of the layouts (D-402, D-403, D-1119).
 *
 * The built Storybook comes from `PACHA_STORYBOOK_DIR`, which `scripts/check.sh` sets after its
 * Storybook step. Without it the whole file skips, so `npm run e2e` still runs the Electron
 * journeys alone.
 *
 * The baselines exist for Linux only, because each system draws text a little differently. A
 * reviewer approves a new baseline after comparing it with its Figma frame (D-1117).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect } from '@playwright/test';

import { focusPage, MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

// The galleries that show every component of the task in each of its types and states.
const GALLERIES = [
  'components-button--types',
  'components-badge--tones',
  'components-notice--all',
  'components-headers-and-action-bar--page-headers',
  'components-headers-and-action-bar--card-headers',
  'components-headers-and-action-bar--action-bars',
  'components-segmented-control--sets',
  'components-avatar--sizes-and-tones',
  'components-forms--all',
  'components-data--all',
  'components-brief-notices-and-bands--all',
  'components-navigation--all',
] as const;

// The stories whose parts stand outside the story's root: a dialog in its portal over the veil,
// and a brief notice fixed at the foot of the window. axe reads the whole page, and their
// baselines capture the whole window.
const WINDOW_STORIES = [
  'components-dialogs--merge',
  'components-dialogs--delete-weights',
  'components-frame-dialog--form',
  'components-brief-notices-and-bands--saved',
] as const;

// The galleries of columns that are exactly 640 px wide, as the Figma's frames are. They keep
// their layout in any window that holds the column, so axe and one baseline at 1440 px check them,
// and the overflow test leaves them out, since a window of 640 px cannot hold the column and the
// stage's padding.
const COLUMN_GALLERIES = ['components-headers-and-action-bar--page-header-narrow'] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the busy spinner and every transition hold still for the screenshots (D-1106).
test.use({ reducedMotion: 'reduce' });

for (const mode of MODES) {
  for (const id of [...GALLERIES, ...COLUMN_GALLERIES, ...WINDOW_STORIES]) {
    test(`the gallery ${id} has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, id, mode);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
}

test('the keyboard alone reaches the ten buttons in order, each with a ring 3 px away', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, 'components-button--types');
  await focusPage(page);
  const names = await page
    .getByRole('button')
    .evaluateAll((buttons) => buttons.map((button) => button.textContent));

  for (const expected of names) {
    await page.keyboard.press('Tab');
    const visited = await page.evaluate(() => document.activeElement?.textContent ?? null);
    const focused = page.locator(':focus');
    await expect(focused).toHaveCSS('outline-style', 'solid');
    await expect(focused).toHaveCSS('outline-width', '2px');
    await expect(focused).toHaveCSS('outline-offset', '3px');

    expect(visited).toBe(expected);
  }
});

test('under reduced motion an option shows its chosen colours as soon as it is chosen', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, 'components-segmented-control--sets');
  const group = page.getByRole('radiogroup', { name: 'Vista de la secuencia' });
  const chosenLook = await group.getByRole('radio', { name: 'Etiquetar' }).evaluate((option) => {
    const style = getComputedStyle(option);
    return [style.color, style.backgroundColor];
  });

  // The click and the reading share one task of the page, and the browser draws no frame inside
  // a task. A transition that the click started would therefore still show the colours of an
  // option that is not chosen, and axe could read the text of a chosen chip in grey (D-1106).
  const after = await group
    .getByRole('radio', { name: 'Pistas y cajas' })
    .evaluate(async (option: HTMLElement) => {
      option.click();
      // React applies the choice in a microtask, which runs before the task ends.
      await Promise.resolve();
      const style = getComputedStyle(option);
      return {
        state: option.dataset['state'],
        running: document.getAnimations().length,
        look: [style.color, style.backgroundColor],
      };
    });

  expect(after).toEqual({ state: 'checked', running: 0, look: chosenLook });
});

// What one click on the switch «Mostrar las cajas» leaves in the light mode, by the state it finds:
// the other state, no transition running, and the track's fill of that state, «Marca/hoja» when on
// and «Neutros/interruptor apagado» when off.
const SWITCH_TOGGLES = [
  { from: 'unchecked', to: 'checked', running: 0, fill: 'rgb(47, 138, 87)' },
  { from: 'checked', to: 'unchecked', running: 0, fill: 'rgb(207, 216, 207)' },
] as const;

test('under reduced motion a switch shows its new state as soon as it is toggled', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, 'components-forms--switch-toggles');

  // The segmented option above has no transition of its own, while the switch's style sheet
  // declares 150 ms on its track and its thumb, which reduced motion must stop as well (D-1106).
  // The click and the reading share one task, as above. The story's play function toggles the
  // switch twice and can still be running, so the reading keeps the state that the click found.
  const toggle = await page
    .getByRole('switch', { name: 'Mostrar las cajas' })
    .evaluate(async (track: HTMLElement) => {
      const from = track.dataset['state'];
      track.click();
      // React applies the toggle in a microtask, which runs before the task ends.
      await Promise.resolve();
      return {
        from,
        to: track.dataset['state'],
        running: document.getAnimations().length,
        fill: getComputedStyle(track).backgroundColor,
      };
    });

  expect(SWITCH_TOGGLES).toContainEqual(toggle);
});

test('the arrow keys move the choice of a segmented control that one Tab entered', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, 'components-segmented-control--sets');
  await focusPage(page);
  const group = page.getByRole('radiogroup', { name: 'Vista de la secuencia' });

  await page.keyboard.press('Tab');
  await expect(group.getByRole('radio', { name: 'Etiquetar' })).toBeFocused();
  // Radix moves the focus in a timer and chooses the option only if the key is still down, as
  // it is under a finger, so each press lasts 100 ms.
  await page.keyboard.press('ArrowRight', { delay: 100 });
  await expect(group.getByRole('radio', { name: 'Pistas y cajas' })).toBeChecked();
  await page.keyboard.press('ArrowRight', { delay: 100 });
  await expect(group.getByRole('radio', { name: 'Conversación' })).toBeChecked();
  // One Tab leaves the group for the next one, whose chosen option takes the focus.
  await page.keyboard.press('Tab');
  await expect(page.getByRole('radio', { name: 'Abiertas · 3' })).toBeFocused();
});

test('the keyboard alone visits the form controls in order, each with its focus cue', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, 'components-forms--all');
  await focusPage(page);
  // The disabled field leaves the order, and each segmented control and each row of chips takes
  // one stop, since the arrow keys move inside them.
  const expected = [
    'Normal',
    'Con foco',
    'Con error',
    'Correcto',
    'Lista desplegable',
    'Con icono',
    'Opcional',
    'Activado',
    'Desactivado',
    'Firme',
    'Pistas y cajas',
    'Camina',
    'Anotadora',
    'Confianza objetivo',
  ];

  for (const name of expected) {
    await page.keyboard.press('Tab');
    await expect(page.locator(':focus')).toHaveAccessibleName(name);
    if (name === 'Normal') {
      // A field shows its focus by the box's 2 px line in «Marca/ámbar ícono» (D-1106).
      const box = page.locator('.field__box:focus-within');
      await expect(box).toHaveCSS('border-top-width', '2px');
      await expect(box).toHaveCSS('border-top-color', 'rgb(183, 121, 31)');
    }
  }
});

test('the keyboard alone opens a destructive dialog, closes it, then confirms it by name', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1024, height: 900 });
  await openStory(page, origin, storyIds, 'components-dialogs--screen');
  await focusPage(page);
  const opener = page.getByRole('button', { name: 'Borrar los pesos' });

  await page.keyboard.press('Tab');
  await expect(opener).toBeFocused();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Borrar los pesos de PACHA-Andes v2' });
  await expect(dialog.getByLabel('Para confirmar, escribe PACHA-Andes v2')).toBeFocused();
  expect((await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).violations).toEqual([]);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(opener).toBeFocused();

  await page.keyboard.press('Enter');
  await page.keyboard.type('PACHA-Andes v2');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');
  await expect(dialog.getByRole('button', { name: 'Borrar los pesos' })).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('region', { name: /^Avisos breves/u })).toContainText(
    'Pesos borrados.',
  );
});

test('a table shows its rows as cards below 1024 px and as a table from 1024 px', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1023, height: 900 });
  await openStory(page, origin, storyIds, 'components-data--all');
  const cards = page.getByRole('list', { name: 'Lotes' });

  await expect(cards.getByRole('listitem')).toHaveCount(2);
  await expect(page.getByRole('table')).toHaveCount(0);
  await page.setViewportSize({ width: 1024, height: 900 });
  await expect(page.getByRole('table', { name: 'Lotes' }).getByRole('row')).toHaveCount(3);
});

test('a real pointer darkens the amber on hover and sinks the button when pressed', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, 'components-button--normal');
  const button = page.getByRole('button', { name: 'Listo, siguiente' });

  await expect(button).toHaveCSS('background-color', 'rgb(227, 162, 26)');
  await button.hover();
  await expect(button).not.toHaveCSS('background-color', 'rgb(227, 162, 26)');
  await page.mouse.down();
  // The large button's relief is 5 px deep, so a pressed button sinks by 5 px.
  await expect(button).toHaveCSS('transform', 'matrix(1, 0, 0, 1, 0, 5)');
  await expect(button).toHaveCSS('box-shadow', 'none');
  await page.mouse.up();
});

for (const width of WIDTHS) {
  test(`no gallery overflows a window ${String(width)} px wide`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const id of GALLERIES) {
      await openStory(page, origin, storyIds, id);

      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );

      expect(overflow, `${id} at ${String(width)} px`).toBeLessThanOrEqual(0);
    }
  });
}

test.describe('visual baselines', () => {
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  for (const width of WIDTHS) {
    for (const id of GALLERIES) {
      test(`${id} at ${String(width)} px wide matches its baseline`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 900 });
        await openStory(page, origin, storyIds, id);

        await expect(page.locator('#storybook-root')).toHaveScreenshot(
          `${id}-${String(width)}.png`,
          { animations: 'disabled', maxDiffPixelRatio: 0.001 },
        );
      });
    }
  }

  for (const id of COLUMN_GALLERIES) {
    test(`${id} at 1440 px wide matches its baseline`, async ({ page, origin, storyIds }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, id);

      await expect(page.locator('#storybook-root')).toHaveScreenshot(`${id}-1440.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }

  for (const width of WIDTHS) {
    for (const id of WINDOW_STORIES) {
      test(`${id} at ${String(width)} px wide matches its baseline`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 900 });
        await openStory(page, origin, storyIds, id);

        await expect(page).toHaveScreenshot(`${id}-${String(width)}.png`, {
          animations: 'disabled',
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }

  for (const id of [
    'components-button--types-dark',
    'components-notice--all-dark',
    'components-forms--all-dark',
    'components-data--all-dark',
    'components-brief-notices-and-bands--all-dark',
  ]) {
    test(`${id} at 1440 px wide matches its baseline`, async ({ page, origin, storyIds }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, id, 'oscuro');

      await expect(page.locator('#storybook-root')).toHaveScreenshot(`${id}-1440.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
});
