/**
 * The journeys of the views of «Tarjetas y medios» beyond the import of one card (UC-14 V3, V9 and
 * V12, UC-16 V7): Playwright opens their stories in the built Storybook, checks every state with
 * axe in both colour modes, walks the move, the archive and the sweep with the keyboard alone, and
 * compares the states with their baselines at 1440, 1024 and 640 px wide (D-403, D-1106, D-1117,
 * D-1119). A baseline of a page holds its whole content; a baseline of a dialog holds the window.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-card-media--';

// Every state, by the story that reaches it and the text that proves it arrived.
const PAGE_STATES = [
  ['done', 'Ver medios'],
  ['card', 'Detalle del medio'],
  ['selected', '2 seleccionados'],
  ['dates-outside-period', 'Las fechas no caben'],
  ['moved', 'Se movieron 4 medios a ST06.'],
  ['move-result-unread', 'Los medios se movieron, pero PACHA no pudo leer el resultado.'],
  ['archive', 'Elegir el origen'],
  ['proposal', 'Un despliegue por estación y periodo'],
  ['archive-entries', 'Visitas de ST07 en Epicollect'],
  ['archive-copying', '1 de 2 tarjetas listas'],
  ['archive-done', 'Tarjetas por resolver (1)'],
  ['waiting-card', '3 archivos en la carpeta de la tarjeta.'],
  ['archive-cancelled', 'Tarjetas del archivo'],
  ['archive-stopped', 'La importación se detuvo'],
  ['blank-none', 'No quedan vacías por repasar'],
  ['blank', 'Lo que el detector propuso'],
  ['blank-answered', 'Tu respuesta quedó guardada.'],
] as const;
const DIALOG_STATES = [
  ['move-unanswered', 'Qué pasa al mover'],
  ['move-answered', 'Qué pasa al mover'],
] as const;

type State = (typeof PAGE_STATES)[number][0] | (typeof DIALOG_STATES)[number][0];

interface NamedControl {
  readonly role: 'button' | 'combobox' | 'heading' | 'tab';
  readonly name: string;
}

const MOVE_BUTTON: NamedControl = { role: 'button', name: 'Mover medios' };
const TARGET_CHOOSER: NamedControl = { role: 'combobox', name: 'A qué despliegue pertenecen' };

// The states whose text shows before the screen makes its last move of the focus, by the control
// that takes the focus. A closed dialog or list gives the focus back a moment later, and React
// draws a tab or a heading before it runs the effect that moves the focus there.
const LAST_FOCUS: Readonly<Partial<Record<State, NamedControl>>> = {
  moved: MOVE_BUTTON,
  'move-result-unread': MOVE_BUTTON,
  archive: { role: 'tab', name: 'Un archivo de muchas tarjetas' },
  'archive-cancelled': {
    role: 'heading',
    name: 'Importación del archivo «Monitoreo» cancelada',
  },
  'move-unanswered': TARGET_CHOOSER,
  'move-answered': TARGET_CHOOSER,
};

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106), and one time zone, since the list of imports
// writes the time of an act on this computer's clock.
test.use({ reducedMotion: 'reduce', timezoneId: 'UTC' });

async function openState(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  story: string,
  proof: string,
  mode?: (typeof MODES)[number],
): Promise<void> {
  // The dates of the register's entries end today, so the clock holds still for the baselines.
  await page.clock.setFixedTime(new Date('2025-10-14T12:00:00Z'));
  await openStory(page, origin, storyIds, `${STORY}${story}`, mode);
  const found =
    story === 'card'
      ? page.getByRole('complementary', { name: proof })
      : page.getByText(proof).first();
  await expect(found).toBeVisible();
}

for (const [story, proof] of [...PAGE_STATES, ...DIALOG_STATES]) {
  for (const mode of MODES) {
    test(`the state «${story}» has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openState(page, origin, storyIds, story, proof, mode);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
}

for (const width of [1024, 640]) {
  test(`the card's media scroll no page sideways at ${String(width)} px`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await openState(page, origin, storyIds, 'card', 'Detalle del medio');

    const content = page.locator('.shell__content');

    expect(await content.evaluate((element) => element.scrollWidth - element.clientWidth)).toBe(0);
  });
}

async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

// Presses Tab until the control has the focus, at most 60 times.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (
    let presses = 0;
    presses < 60 && !(await control.evaluate((element) => element === document.activeElement));
    presses += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

test('the keyboard alone opens a card, selects a photo and moves it', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'done', 'Ver medios');
  await startAtTheTop(page);
  await tabTo(page, page.getByRole('button', { name: /^Ver medios/ }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Tarjeta de ST03' })).toBeFocused();
  await tabTo(page, page.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18', exact: true }));
  await page.keyboard.press('Space');
  await tabTo(page, page.getByRole('button', { name: 'Mover a otro despliegue' }));
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog');
  await tabTo(page, dialog.getByRole('combobox', { name: 'A qué despliegue pertenecen' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('option', { name: /^ST06/ })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('heading', { name: 'Qué pasa al mover' })).toBeVisible();
  await tabTo(page, dialog.getByRole('button', { name: 'Mover', exact: true }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('Se movió 1 medio a ST06.')).toBeVisible();
});

test('the arrow keys move between the tabs and keep the focus', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'done', 'Ver medios');
  await page.getByRole('tab', { name: 'Importaciones hechas' }).focus();
  await page.keyboard.press('ArrowRight');

  await expect(page.getByRole('tab', { name: 'Repaso de vacías' })).toBeFocused();
  await expect(page.getByRole('heading', { name: 'Lo que el detector propuso' })).toBeVisible();
});

test('the keyboard alone reads an archive and imports it', async ({ page, origin, storyIds }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'archive', 'Elegir el origen');
  await startAtTheTop(page);
  await tabTo(page, page.getByRole('textbox', { name: 'Carpeta de arriba' }));
  await page.keyboard.type('D:\\Monitoreo');
  await page.keyboard.press('Enter');
  await tabTo(page, page.getByRole('button', { name: 'Importar 2 tarjetas' }));
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Archivo importado' })).toBeVisible();
});

test('the keyboard alone cancels an archive and reads what stays', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'archive-copying', '1 de 2 tarjetas listas');
  await startAtTheTop(page);
  await tabTo(page, page.getByRole('button', { name: 'Cancelar la importación' }));
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: /cancelada$/ })).toBeFocused();
  await expect(page.getByRole('region', { name: 'Tarjetas del archivo' })).toBeVisible();
  // Frame 886:115741 paints the discarded card's words red, and the finished cards' green. The
  // words are too few pixels for a baseline to tell the two colours apart.
  await expect(page.getByText('descartada entera')).toHaveCSS('color', 'rgb(154, 47, 26)');
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
  await tabTo(page, page.getByRole('button', { name: 'Importar otro archivo' }));
  await page.keyboard.press('Enter');
  await expect(page.getByText('Elegir el origen').first()).toBeVisible();
});

test('the keyboard alone answers a blank', async ({ page, origin, storyIds }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'blank', 'Lo que el detector propuso');
  await startAtTheTop(page);
  await tabTo(page, page.getByRole('button', { name: 'Está vacía' }));
  await page.keyboard.press('Space');
  await tabTo(page, page.getByRole('button', { name: 'Guardar la respuesta' }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('Tu respuesta quedó guardada.')).toBeVisible();
});

// The window takes the height of the screen's content, so the baseline holds every card.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural] = await page.evaluate(() => [
        window.innerHeight,
        document.querySelector('.shell__content')?.clientHeight ?? 0,
        Math.ceil(
          document.querySelector('.import-screen:not([hidden] *)')?.getBoundingClientRect()
            .height ?? 0,
        ),
      ]);
      const height = Math.max(inner - client + natural, 560);
      const settled = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return settled;
    })
    .toBe(true);
}

// The focus moved for screen readers; a baseline shows the page at rest. A blur sent before the
// screen's last move of the focus leaves the focus ring in the screenshot, so the blur waits for
// that move (D-1119).
async function rest(page: Page, story: State): Promise<void> {
  const last = LAST_FOCUS[story];
  if (last !== undefined) {
    await expect(page.getByRole(last.role, { name: last.name, exact: true })).toBeFocused();
  }
  await page.evaluate(() => {
    (document.activeElement as HTMLElement | null)?.blur();
  });
}

for (const width of WIDTHS) {
  for (const [story, proof] of PAGE_STATES) {
    test(`the state «${story}» at ${String(width)} px wide matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openState(page, origin, storyIds, story, proof);
      await rest(page, story);
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${story}-${String(width)}.png`, {
        maxDiffPixelRatio: 0.001,
      });
    });
  }
  for (const [story, proof] of DIALOG_STATES) {
    test(`the dialog «${story}» at ${String(width)} px wide matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openState(page, origin, storyIds, story, proof);
      await rest(page, story);

      await expect(page).toHaveScreenshot(`${STORY}${story}-${String(width)}.png`, {
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}
