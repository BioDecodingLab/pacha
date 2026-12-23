/**
 * The journeys of the tab «Registro de campo»: Playwright opens its stories in the built
 * Storybook and checks each state with axe, one path with the keyboard alone, and the visual
 * baselines at 1440, 1024 and 640 px wide (UC-13, D-402, D-403, D-1119).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-field-register--';

// Stored moments show in the computer's zone, so every journey stands at UTC−5.
test.use({ timezoneId: 'America/Guayaquil' });

interface Ready {
  readonly role: 'button' | 'alert' | 'checkbox';
  readonly name?: RegExp;
}

// Every state with what shows once it has read what it needs.
const STATES: ReadonlyMap<string, Ready> = new Map<string, Ready>([
  ['connected', { role: 'button', name: /Buscar entradas nuevas/ }],
  ['disconnected', { role: 'button', name: /Conectar/ }],
  ['refused', { role: 'alert' }],
  ['deleted-entries', { role: 'button', name: /^Confirmar$/ }],
  ['questions', { role: 'button', name: /Seguir/ }],
  ['mapping', { role: 'button', name: /Importar los despliegues/ }],
  ['preview', { role: 'button', name: /no tienen dudas/ }],
  ['changed', { role: 'button', name: /^Confirmar$/ }],
  ['changed-without-deployment', { role: 'button', name: /^Confirmar$/ }],
  ['conflict', { role: 'button', name: /Volver a leer/ }],
  ['unreadable', { role: 'alert' }],
  ['lists', { role: 'button', name: /Cerrar/ }],
  ['survey-choice', { role: 'checkbox', name: /Monitoreo 2026/ }],
  ['search', { role: 'button', name: /Leer las entradas/ }],
  ['replace-client', { role: 'button', name: /Guardar/ }],
  ['disconnect', { role: 'button', name: /^Desconectar$/ }],
  ['rebuild-doubt', { role: 'button', name: /^Confirmar$/ }],
  ['missing-retrieval', { role: 'button', name: /^Confirmar/ }],
]);

// The states that the Figma draws: frames 789:106371, 61:6396, 128:12929 and 61:6425.
const DRAWN = ['deleted-entries', 'questions', 'mapping', 'preview'];

interface Fixtures {
  readonly page: Page;
  readonly origin: string;
  readonly storyIds: ReadonlySet<string>;
}

async function open(
  { page, origin, storyIds }: Fixtures,
  state: string,
  mode: 'claro' | 'oscuro' = 'claro',
): Promise<void> {
  await openStory(page, origin, storyIds, `${STORY}${state}`, mode);
  const ready = STATES.get(state);
  if (ready !== undefined) {
    const options = ready.name === undefined ? {} : { name: ready.name };
    await expect(page.getByRole(ready.role, options).first()).toBeVisible();
  }
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

// The frame scrolls only its content, so a baseline grows the window until the whole screen, or
// the whole dialog, fits. The height counts as settled once two readings agree.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural, veilExtra] = await page.evaluate(() => {
        const veil = document.querySelector('.dialog-veil');
        const content = document.querySelector('.campaigns');
        return [
          window.innerHeight,
          document.querySelector('.shell__content')?.clientHeight ?? 0,
          Math.ceil(content?.getBoundingClientRect().height ?? 0),
          veil === null ? -1 : veil.scrollHeight - veil.clientHeight,
        ] as const;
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
  for (const mode of ['claro', 'oscuro'] as const) {
    test(`UC-13: «${state}» passes axe in the mode ${mode}`, async ({ page, origin, storyIds }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await open({ page, origin, storyIds }, state, mode);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
}

async function tabTo(page: Page, target: Locator): Promise<void> {
  for (let presses = 0; presses < 60; presses += 1) {
    if (await target.evaluate((node) => node === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(target).toBeFocused();
}

test('UC-13 V6: a file is read and confirmed with the keyboard alone', async ({
  page,
  origin,
  storyIds,
}) => {
  await open({ page, origin, storyIds }, 'connected');

  await tabTo(page, page.getByLabel('Ruta del archivo exportado'));
  await page.keyboard.type('/home/nora/visitas.csv');
  await tabTo(page, page.getByRole('button', { name: 'Leer el archivo' }));
  await page.keyboard.press('Enter');
  await tabTo(page, page.getByRole('button', { name: 'Confirmar las que no tienen dudas' }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('PACHA registró 1 despliegue.')).toBeVisible();
});

for (const state of DRAWN) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await open({ page, origin, storyIds }, state);
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}
