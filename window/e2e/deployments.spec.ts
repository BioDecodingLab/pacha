/**
 * The deployments screen's journeys: Playwright opens the screen's stories in the built Storybook
 * and checks each state with axe, one path with the keyboard alone, and the visual baselines at
 * 1440, 1024 and 640 px wide (UC-13, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the screen's own flows, from the list
 * to a saved deployment and from its end to its deletion, without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-deployments--';

// Every state of the screen and of its dialogs, as the stories name them.
const STATES = [
  'list',
  'grouped',
  'expert',
  'filtered',
  'empty',
  'core-unavailable',
  'no-member',
  'no-access',
  'surveys-tab',
  'form-empty',
  'form',
  'camera-unavailable',
  'conflicts',
  'coordinates-refused',
  'coordinates-far',
  'outside-surveys',
  'previous',
  'entry-waiting',
  'acts',
  'end-card',
  'ended',
  'correct',
  'period-warning',
  'visit',
  'delete-media',
  'restore-conflict',
  'restored',
  'lost',
  'end-warning',
  'refused-media',
  'edited-meanwhile',
  'surveys',
  'period-refused',
  'card-problem',
  'reason',
  'visit-swap',
  'visit-relocation',
  'visit-entry-waiting',
  'delete-empty',
  'reopen-offered',
  'reopen-refused',
  'undo',
  'undo-blocked',
] as const;

// What shows once a state has read what it needs.
const READY: Readonly<Record<string, string | RegExp>> = {
  'no-member': 'Entra con tu cuenta para ver los despliegues.',
  'no-access': /Tu rol no ve los despliegues/,
  'core-unavailable': 'Volver a intentarlo',
  empty: 'Aún no hay despliegues.',
  'surveys-tab': 'Nueva campaña',
  'form-empty': 'Guardar el despliegue',
  form: 'Guardar el despliegue',
  'camera-unavailable': /Elige otra cámara\./,
  'coordinates-refused': /Estas coordenadas no existen/,
  'coordinates-far': 'Hay una coordenada lejos de las demás.',
  'outside-surveys': 'Hay noches fuera de sus campañas.',
  ended: /terminado\. Resultado/,
  // The page of the restored deployment loads after the banner, and its button is the last part.
  restored: 'Deshacer la restauración',
};

// The states that open a dialog over the screen, each with a control that shows inside it.
const DIALOGS: ReadonlyMap<string, string> = new Map([
  ['conflicts', 'Volver al formulario'],
  ['previous', 'Unir al grupo'],
  ['entry-waiting', 'Registrar la entrada'],
  ['visit-entry-waiting', 'Registrar la entrada'],
  ['end-card', 'Terminar'],
  ['correct', 'Guardar los cambios'],
  ['period-warning', 'Registrar así'],
  ['visit', 'Anotar la visita'],
  ['delete-media', 'Borrar igual'],
  ['restore-conflict', 'Restaurar y terminarlo'],
  ['lost', 'Terminar'],
  ['end-warning', 'Guardar así'],
  ['refused-media', 'Terminar'],
  ['edited-meanwhile', 'Guardar los cambios'],
  ['surveys', 'Guardar los cambios'],
  ['period-refused', 'Registrar'],
  ['card-problem', 'Registrar'],
  ['reason', 'Anotar el motivo'],
  ['visit-swap', 'Anotar la visita'],
  ['visit-relocation', 'Anotar la visita'],
  ['delete-empty', 'Borrar'],
  ['reopen-offered', 'Borrar'],
  ['reopen-refused', 'Borrar'],
  ['undo', 'Deshacer la restauración'],
  ['undo-blocked', 'Cancelar'],
]);

// The states that the Figma draws, which carry a visual baseline at each width: frames 718:100093
// (list and expert), 718:98682 and 54:3587 (form), 718:99199 (outside the surveys), 237:34117
// (dates that clash), 867:111323 (previous deployment), 870:112150 (an entry that waits) and
// 54:3887 (the acts). The acts' dialogs
// and results follow 61:6494 (end), 786:105435 (ended), 788:105279 (period), 786:104945 (visit),
// 61:6466 (delete), 789:105484 (restore) and 789:105916 (restored).
const BASELINES = [
  'list',
  'expert',
  'form',
  'outside-surveys',
  'conflicts',
  'previous',
  'entry-waiting',
  'acts',
  'end-card',
  'ended',
  'period-warning',
  'visit',
  'delete-media',
  'restore-conflict',
  'restored',
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so dialogs open at once and the screenshots hold still (D-1106).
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

// The screen reads its data after the first paint, so each check waits for the content.
async function settled(page: Page, state: string): Promise<void> {
  const decision = DIALOGS.get(state);
  const ready = READY[state];
  // A modal dialog hides the screen behind it from the accessibility tree, so a dialog's state
  // waits for the dialog alone.
  if (decision !== undefined) {
    await expect(page.getByRole('dialog').getByRole('button', { name: decision })).toBeVisible();
    // The story of this dialog types the day on which the camera left once the dialog shows.
    if (state === 'restore-conflict') {
      await expect(page.getByLabel('Fin de ST03 · RIV 201')).toHaveValue('2026-10-06T15:00');
    }
  } else if (ready !== undefined) {
    await expect(page.getByText(ready).first()).toBeVisible();
  } else {
    await expect(page.getByRole('heading', { level: 2, name: /^ST0/ })).toBeVisible();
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

for (const state of ['list', 'form', 'outside-surveys'] as const) {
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

// The frame holds the window's height and scrolls only its content, so a baseline grows the
// window until the whole screen fits, or the whole dialog when one is open. The height counts as
// settled once two readings agree, since a resize can wrap the screen's text again.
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

// Opens a select with the keyboard and moves down until the option holds the focus, which is the
// option that Radix highlights; Enter then chooses it.
async function pick(page: Page, name: string, option: RegExp): Promise<void> {
  await tabTo(page, page.getByRole('combobox', { name }));
  await page.keyboard.press('Enter');
  // The list mounts after the key, and a key pressed before it would reach the page.
  await expect(page.getByRole('listbox')).toBeVisible();
  const wanted = page.getByRole('option', { name: option });
  for (let press = 0; press < 12; press += 1) {
    if (await wanted.evaluate((element) => element === document.activeElement)) {
      break;
    }
    await page.keyboard.press('ArrowDown');
  }
  await expect(wanted).toBeFocused();
  await page.keyboard.press('Enter');
}

test('a coordinator records a deployment with the keyboard alone (UC-13 Create)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Nuevo despliegue' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Nuevo despliegue' })).toBeVisible();
  await pick(page, 'Cámara', /^RIV 205/);
  await expect(page.getByRole('combobox', { name: 'Cámara' })).toContainText('RIV 205');
  await pick(page, 'Estación', /^ST04/);
  await expect(page.getByRole('combobox', { name: 'Estación' })).toContainText('ST04');
  await tabTo(page, page.getByLabel('Inicio'));
  // The date-time field takes its segments in order: month, day, year, hour, minutes, period.
  // The year takes up to six digits, so an arrow key ends it before the hour.
  await page.keyboard.type('10192026');
  await page.keyboard.press('ArrowRight');
  await page.keyboard.type('0930AM');
  await tabTo(page, page.getByRole('checkbox', { name: /Monitoreo 2026/ }));
  await page.keyboard.press('Space');
  await expect(page.getByRole('checkbox', { name: /Monitoreo 2026/ })).toBeChecked();
  await tabTo(page, page.getByLabel('Retardo entre disparos (s)'));
  await page.keyboard.type('30');
  await page.keyboard.press('Tab');
  await page.keyboard.type('3 fotos y video de 15 s');
  await tabTo(page, page.getByRole('button', { name: 'Guardar el despliegue' }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('quedó Activo.').first()).toBeVisible();
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
});

test('a coordinator confirms nights outside the surveys with the keyboard alone (UC-13 E5)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}outside-surveys`);
  await settled(page, 'outside-surveys');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Guardar así' }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('quedó Activo.').first()).toBeVisible();
});

test('the tabs move with the arrow keys (UC-13 Listing, UC-35 Listing)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('tab', { name: 'Despliegues' }));
  await page.keyboard.press('ArrowLeft');

  await expect(page.getByRole('tab', { name: 'Campañas' })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await expect(page.getByRole('button', { name: 'Nueva campaña' })).toBeVisible();
});

test('she ends a deployment and deletes another one with the keyboard alone', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}acts`);
  const group = page.getByRole('group', { name: 'Acciones del despliegue' });
  await expect(group).toBeVisible();
  await startAtTheTop(page);

  await tabTo(page, group.getByRole('button', { name: 'Terminar' }));
  await page.keyboard.press('Enter');
  const end = page.getByRole('dialog');
  await tabTo(page, end.getByRole('button', { name: 'Terminar' }));
  await page.keyboard.press('Enter');
  await expect(page.getByText(/terminado\. Resultado/)).toBeVisible();

  await tabTo(page, group.getByRole('button', { name: 'Borrar' }));
  await page.keyboard.press('Enter');
  const remove = page.getByRole('dialog');
  await expect(remove.getByText(/Sale de las listas/)).toBeVisible();
  await tabTo(page, remove.getByRole('button', { name: 'Borrar' }));
  await page.keyboard.press('Enter');
  // For a moment the toast writes its text twice: on the screen and for the screen reader.
  await expect(page.getByText(/PACHA borró/).first()).toBeVisible();
});
