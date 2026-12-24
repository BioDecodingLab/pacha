/**
 * The journeys of «Conversaciones» (UC-45) against the built Storybook: axe on every state, the
 * baselines of its frames at the three widths of D-402 and D-403, and the paths to write a
 * message and to open a reply with the keyboard alone (D-1106).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-conversations--';

// Every state of the screen and of its dialogs, with what shows once the state is ready.
const STATES: ReadonlyMap<string, string> = new Map([
  ['coordinator', '¿Tapir o pecarí?'],
  ['expert', 'Los mensajes de conteo (2) se muestran cuando respondas cada campo.'],
  ['specialist', 'Todavía no puedes escribir desde aquí'],
  ['annotator-before-opening', 'Al abrirla se cierran tus respuestas en esta secuencia.'],
  ['annotator', 'Solo lectura: tu campo especie ya es Final.'],
  ['unreplied', 'Nadie respondió a tu duda'],
  ['hidden-field', 'Mostrar los de conteo · 3'],
  ['show-warning', '¿Mostrar los mensajes de conteo?'],
  ['erase-doubt', 'Borrar el texto de este mensaje'],
  ['marks', 'mensaje eliminado'],
  ['private-data', 'No se guardó nada'],
  ['list', 'RIO03 · tu duda en especie'],
  ['not-readable', 'No puedes leer esta conversación'],
  ['cite-moment', 'El momento debe estar entre 0:00 y 0:15.'],
  ['not-named', 'Sara Luz no puede leer el mensaje'],
  ['read-failed', 'PACHA no pudo leer la conversación.'],
]);

// The states of the frames 193:15599, 51:2216, 193:15408, 193:15222, 961:183766 and 961:183451.
const BASELINES = [
  'coordinator',
  'expert',
  'specialist',
  'annotator',
  'show-warning',
  'erase-doubt',
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so dialogs open at once and the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce', timezoneId: 'America/Guayaquil' });

async function settled(page: Page, state: string): Promise<void> {
  await expect(page.getByText(STATES.get(state) ?? '').first()).toBeVisible();
  // The medium has no image element until the core gives its file.
  await expect(page.getByText('Abriendo el medio…')).toHaveCount(0);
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
          Math.ceil(document.querySelector('.conversations')?.getBoundingClientRect().height ?? 0),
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
    test(`the state «${state}» has no WCAG 2.2 AA violation in the mode ${mode}`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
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

// Frame 249:38836 draws the annotator in the mode oscuro, where the band and the bubbles differ.
test('the state «annotator» matches its baseline in the mode oscuro at 1440 px', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}annotator`, 'oscuro');
  await settled(page, 'annotator');
  await showWholeContent(page, 1440);

  await expect(page).toHaveScreenshot(`${STORY}annotator-oscuro-1440.png`, {
    animations: 'disabled',
    maxDiffPixelRatio: 0.001,
  });
});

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

test('a coordinator writes a message with the keyboard alone (UC-45 main.3)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}coordinator`);
  await settled(page, 'coordinator');
  await startAtTheTop(page);

  const box = page.getByRole('textbox', { name: 'Mensaje' });
  await tabTo(page, box);
  await page.keyboard.type('Veo dos en la foto 2.');
  await tabTo(page, page.getByRole('button', { name: 'Enviar' }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('Mensaje guardado y firmado por Celia Ríos.')).toBeVisible();
  await expect(box).toHaveValue('');
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
});

test('an annotator opens the reply to her doubt with the keyboard alone (UC-45 V3)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}annotator-before-opening`);
  await settled(page, 'annotator-before-opening');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Abrir la respuesta' }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('¿Tapir o pecarí?')).toBeVisible();
});

test('a coordinator erases a text with the keyboard alone (UC-45 V7)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}coordinator`);
  await settled(page, 'coordinator');
  await startAtTheTop(page);

  const erase = page.getByRole('button', { name: 'Borrar el texto de Alba Ferrer, hace 2 días' });
  await tabTo(page, erase);
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog');
  await tabTo(page, dialog.getByRole('textbox', { name: 'Motivo' }));
  await page.keyboard.type('un teléfono');
  await tabTo(page, dialog.getByRole('button', { name: 'Borrar el texto' }));
  await page.keyboard.press('Enter');

  await expect(dialog).toBeHidden();
});
