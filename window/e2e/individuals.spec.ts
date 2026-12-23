/**
 * The journeys of the catalogue of individuals (UC-49) against the built Storybook: axe on every
 * state, the baselines of the three frames at the three widths of D-402 and D-403, and the paths
 * to create and delete with the keyboard alone (D-1106).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-individuals--';

// What stands in place of a photo while the core reads its file.
const OPENING = 'Abriendo la foto…';

// Every state of the screen and of its dialogs, with what shows once the state is ready.
const STATES: ReadonlyMap<string, string> = new Map([
  ['list', 'Oso andino 1'],
  ['not-expert', 'El catálogo de individuos lo llevan las personas expertas.'],
  ['not-built', 'Esta parte de PACHA todavía no está construida.'],
  ['detail', 'EST07 · 3 000 – 3 500 m'],
  ['erased', 'borrado'],
  ['kept-aside', 'Las coordinadoras lo retienen; solo una coordinadora puede abrirlo.'],
  ['coordinator', 'Retenido: solo las coordinadoras pueden abrirlo.'],
  ['marked-sighting', 'borrado'],
  [
    'not-public',
    'No pública: muestra una persona. Elige otra foto o pide a una coordinadora que la envíe a «Papelera».',
  ],
  ['offline', 'Sus medios no están en esta computadora. Llegan cuando vuelva la conexión.'],
  ['new', 'mancha en la oreja'],
  ['code-taken', 'El código «Oso andino 2» ya es de un individuo del catálogo.'],
  ['unreadable', 'No se puede leer como imagen. No se guardó nada de este archivo.'],
  ['edit', 'mancha en la oreja'],
  ['edit-new-file', 'foto_nueva.png'],
  ['edit-unreadable', 'No se puede leer como imagen. No se guardó nada de este archivo.'],
  ['list-failed', 'Volver a intentar'],
  ['already-listed', '«mancha en la oreja» ya está en la lista.'],
  ['correct', 'Guardar la redacción'],
  ['removed', '«Oso andino 3» se quitó del catálogo. La especie de su avistamiento se corrigió.'],
  ['refused', 'Entendido'],
  ['confirm', 'Borrar'],
  [
    'stale',
    'Otra persona cambió «Oso andino 1». PACHA lo muestra como está ahora. Haz tu cambio otra vez.',
  ],
]);

// The states that open a dialog, where the ready text stands inside the dialog.
const DIALOGS = new Set([
  'new',
  'code-taken',
  'unreadable',
  'edit',
  'edit-new-file',
  'edit-unreadable',
  'list-failed',
  'already-listed',
  'correct',
  'refused',
  'confirm',
]);

// The frames that the Figma draws: 53:4013 (list), 959:168063 (detail) and 959:171354 (new).
const BASELINES = ['list', 'detail', 'new'] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so dialogs open at once and the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce', timezoneId: 'America/Guayaquil' });

async function settled(page: Page, state: string): Promise<void> {
  const text = STATES.get(state) ?? '';
  if (DIALOGS.has(state)) {
    await expect(page.getByRole('dialog').getByText(text, { exact: true }).last()).toBeVisible();
  } else {
    await expect(page.getByText(text).first()).toBeVisible();
  }
  // The dialog fills its list of characteristics and its code in separate reads.
  if (state === 'new') {
    await expect(page.getByRole('textbox', { name: 'Código' })).toHaveValue('Oso andino 4');
  }
  // A photo has no image element until the core gives its file, so the wait for the images to
  // load holds only once no photo is still opening.
  await expect(page.getByText(OPENING)).toHaveCount(0);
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
          Math.ceil(document.querySelector('.individuals')?.getBoundingClientRect().height ?? 0),
          veil === null ? -1 : veil.scrollHeight - veil.clientHeight,
        ];
      });
      const height =
        veilExtra < 0 ? Math.max(inner - client + natural, 560) : inner + Math.max(veilExtra, 0);
      const settled = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return settled;
    })
    .toBe(true);
}

for (const state of STATES.keys()) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of BASELINES) {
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

// Presses Tab until the control holds the focus, and fails after sixty presses.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 60; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

test('an expert adds an individual with the keyboard alone (UC-49 Create)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Nuevo individuo' }));
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog');
  await tabTo(page, dialog.getByRole('combobox', { name: 'Especie' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('option', { name: 'Oso andino' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('textbox', { name: 'Código' })).toHaveValue('Oso andino 4');
  await tabTo(page, dialog.getByRole('textbox', { name: /Descripción/u }));
  await page.keyboard.type('Banda pálida en el pecho.');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { level: 1, name: 'Oso andino 4' })).toBeVisible();
  await expect(dialog).toBeHidden();
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
});

test('an expert deletes an unused individual with the keyboard alone (UC-49 Delete)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Oso andino 3' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Oso andino 3' })).toBeVisible();
  await tabTo(page, page.getByRole('button', { name: 'Borrar el individuo' }));
  await page.keyboard.press('Enter');
  await tabTo(page, page.getByRole('dialog').getByRole('button', { name: 'Borrar' }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('«Oso andino 3» se quitó del catálogo.').first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Oso andino 3' })).toHaveCount(0);
});
