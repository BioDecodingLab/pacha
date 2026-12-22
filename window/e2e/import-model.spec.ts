/**
 * The journeys of the import of an external model: Playwright opens the stories of the dialog in
 * the built Storybook and checks each state with axe, each exception with what she does next, one
 * path with the keyboard alone, and the visual baselines at 1440, 1024 and 640 px wide (UC-28 main
 * flow, V2, V3, E1 to E7 and E11, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the dialog's own flow from the
 * button to the registered model without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-models-import--';

// Every state of the dialog, as the stories name them.
const STATES = [
  'closed',
  'start',
  'filled',
  'registered',
  'classifier',
  'learned-from-photos',
  'weights-file',
  'already-registered',
  'missing',
  'refused',
  'fields-not-built',
  'licence-warning',
  'hardware-warning',
  'not-runnable',
  'unmatched-species',
  'no-room',
  'download-stopped',
] as const;

type State = (typeof STATES)[number];

// The states that carry a visual baseline at each width. Frames 61:6711 (filled), 885:114890
// (registered), 237:60482 (already registered), 881:114357 (licence warning), 237:60348 (not
// runnable), 237:60616 (unmatched species), 237:60750 (no room) and 881:114704 (download
// stopped) draw eight of them; the other four are the variants and states that the frames lack
// (D-1117).
const BASELINES = [
  'filled',
  'registered',
  'already-registered',
  'classifier',
  'learned-from-photos',
  'weights-file',
  'licence-warning',
  'hardware-warning',
  'not-runnable',
  'unmatched-species',
  'no-room',
  'download-stopped',
] as const;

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

// The story arranges its state through the dialog's own controls after the first paint, so each
// check waits for what the state shows last.
async function settled(page: Page, state: State): Promise<void> {
  const ready: Record<State, Locator> = {
    closed: page.getByRole('button', { name: 'Importar un modelo externo' }),
    start: page.getByRole('dialog', { name: 'Importar un modelo' }),
    filled: page.getByRole('textbox', { name: 'Licencia' }),
    registered: page.getByText('Umbral de detección'),
    classifier: page.getByRole('combobox', { name: 'Detector cuyas cajas lee' }),
    'learned-from-photos': page.getByRole('combobox', { name: 'Versión del conjunto' }),
    'weights-file': page.getByRole('combobox', { name: 'Valor de PACHA para animal' }),
    'already-registered': page.getByText(/ya está registrado desde el 28 sep/u),
    missing: page.getByRole('alert'),
    refused: page.getByText(/La nube de la organización no está disponible/u),
    'fields-not-built': page.getByText(/todavía no está construida/u),
    'licence-warning': page.getByRole('button', { name: 'Registrar solo para uso local' }),
    'hardware-warning': page.getByRole('button', { name: 'Confirmar e importar' }),
    'not-runnable': page.getByRole('dialog', { name: 'No es un modelo que PACHA pueda correr' }),
    'unmatched-species': page.getByRole('dialog', {
      name: 'Nombra una especie que la organización no tiene',
    }),
    'no-room': page.getByRole('dialog', { name: 'No hay espacio para los pesos' }),
    'download-stopped': page.getByRole('dialog', {
      name: 'No se pudo descargar SpeciesNet v4',
    }),
  };
  await expect(ready[state]).toBeVisible();
  if (state === 'filled') {
    await expect(ready[state]).toHaveValue('MIT');
  }
  if (state === 'classifier') {
    await expect(ready[state]).toContainText('MegaDetector v6 · compacto');
  }
  if (state === 'learned-from-photos') {
    await expect(ready[state]).toContainText('valle-2025-v2');
  }
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

for (const state of STATES) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of [
  'filled',
  'registered',
  'already-registered',
  'licence-warning',
  'not-runnable',
  'download-stopped',
] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`, 'oscuro');
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

// What she does at each exception, and what the page shows next.
const EXCEPTIONS = [
  {
    title: 'returns to step 1 from a file that PACHA cannot run (UC-28 E1)',
    state: 'not-runnable',
    press: 'Volver al paso 1',
    next: { role: 'dialog', name: 'Importar un modelo' },
  },
  {
    title: 'confirms a restrictive licence and registers the model (UC-28 E3)',
    state: 'licence-warning',
    press: 'Registrar solo para uso local',
    next: { role: 'dialog', name: /está registrado/u },
  },
  {
    title: 'confirms the hardware warning and registers the model (UC-28 E4)',
    state: 'hardware-warning',
    press: 'Confirmar e importar',
    next: { role: 'dialog', name: /está registrado/u },
  },
  {
    title: 'returns to step 1 to map a species that the organisation lacks (UC-28 E5)',
    state: 'unmatched-species',
    press: 'Volver al paso 1',
    next: { role: 'combobox', name: 'Valor de PACHA para Pudu mephistophiles' },
  },
  {
    title: 'ends the import when the weights do not fit (UC-28 E6)',
    state: 'no-room',
    press: 'Entendido',
    next: { role: 'button', name: 'Importar un modelo externo' },
  },
  {
    title: 'imports again after a download that stopped (UC-28 E7)',
    state: 'download-stopped',
    press: 'Importar otra vez',
    next: { role: 'dialog', name: 'SpeciesNet v4 está registrado' },
  },
  {
    title: 'declines a warning and leaves the list as it was (UC-28 E11)',
    state: 'licence-warning',
    press: 'Cancelar',
    next: { role: 'button', name: 'Importar un modelo externo' },
  },
] as const;

for (const { title, state, press, next } of EXCEPTIONS) {
  test(`a practitioner ${title}`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    await page.getByRole('button', { name: press, exact: true }).click();

    await expect(page.getByRole(next.role, { name: next.name })).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
    expect(results.violations).toEqual([]);
  });
}

test('a practitioner declines the licence warning with the keyboard alone (UC-28 E3, E11)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}licence-warning`);
  await settled(page, 'licence-warning');
  const dialog = page.getByRole('dialog', { name: 'Importar un modelo' });
  await expect(dialog.getByRole('group', { name: 'Avisos antes de registrar' })).toBeFocused();

  await tabTo(page, dialog.getByRole('button', { name: 'Cancelar' }));
  await page.keyboard.press('Enter');

  await expect(dialog).toBeHidden();
  await expect(page.getByRole('button', { name: 'Importar un modelo externo' })).toBeFocused();
});

// The dialog is taller than a short window, so a baseline grows the window until the whole dialog
// fits with the veil's 24 px on each side. The height counts as settled once two readings agree,
// since a resize can wrap the dialog's text again.
async function showWholeDialog(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, natural] = await page.evaluate(() => [
        window.innerHeight,
        Math.ceil(document.querySelector('.import-model')?.getBoundingClientRect().height ?? 0) +
          48,
      ]);
      const height = Math.max(natural, 560);
      const settledHeight = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return settledHeight;
    })
    .toBe(true);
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
      await showWholeDialog(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

test('a practitioner imports a public detector with the keyboard alone (UC-28 main flow)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}closed`);
  await settled(page, 'closed');
  await startAtTheTop(page);

  const opener = page.getByRole('button', { name: 'Importar un modelo externo' });
  await tabTo(page, opener);
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Importar un modelo' });
  await expect(dialog).toBeVisible();

  const source = dialog.getByRole('combobox', { name: 'Fuente pública' });
  await tabTo(page, source);
  await page.keyboard.press('Enter');
  await page.keyboard.press('Enter');
  await expect(source).toContainText('MegaDetector v6 · compacto');

  const licence = dialog.getByRole('textbox', { name: 'Licencia' });
  await tabTo(page, licence);
  await page.keyboard.type('MIT');
  await expect(dialog.getByRole('combobox', { name: 'Valor de PACHA para animal' })).toBeVisible();
  const filled = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(filled.violations).toEqual([]);

  await tabTo(page, dialog.getByRole('button', { name: 'Importar y validar' }));
  await page.keyboard.press('Enter');
  const registered = page.getByRole('dialog', { name: 'MegaDetector v6 está registrado' });
  await expect(registered.getByText('Umbral de detección')).toBeVisible();
  const done = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(done.violations).toEqual([]);

  await tabTo(page, registered.getByRole('button', { name: 'Entendido' }));
  await page.keyboard.press('Enter');

  await expect(registered).toBeHidden();
  await expect(opener).toBeFocused();
});
