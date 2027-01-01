/**
 * The surveys screen's journeys: Playwright opens the screen's stories in the built Storybook
 * and checks each state with axe, one path with the keyboard alone, and the visual baselines at
 * 1440, 1024 and 640 px wide (UC-35, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the screen's own flow from the
 * list to a confirmed change without a core.
 */

import { expect, type Locator, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-surveys--';

// Every state of the screen and of its dialogs, as the stories name them.
const STATES = [
  'list',
  'with-deleted',
  'empty',
  'core-unavailable',
  'no-member',
  'survey',
  'survey-suggestions',
  'survey-saving',
  'survey-meanwhile',
  'survey-save-failed',
  'survey-without-deployments',
  'expert',
  'reader',
  'create',
  'create-suggestions',
  'create-contributors',
  'create-members-failed',
  'add-by-dates',
  'add-from-list',
  'remove',
  'delete',
  'restore',
  'undo-restore',
] as const;

// The states that open a dialog over the screen, each with the decision that shows once the
// dialog has read what it needs.
const DIALOGS: ReadonlyMap<string, string> = new Map([
  ['create', 'Crear la campaña'],
  ['create-suggestions', 'Crear la campaña'],
  ['create-contributors', 'Crear la campaña'],
  ['create-members-failed', 'Crear la campaña'],
  ['add-by-dates', 'Añadir los 3 despliegues'],
  ['add-from-list', 'Añadir los elegidos (0)'],
  ['remove', 'Quitar de todos modos'],
  ['delete', 'Borrar de todos modos'],
  ['restore', 'Restaurar'],
  ['undo-restore', 'Confirmar'],
]);

// The states of the survey's page that a story reaches by an act, each with the text that shows
// once the act has run.
const ACTED: ReadonlyMap<string, RegExp> = new Map([
  ['survey-saving', /Guardando los colaboradores/],
  ['survey-meanwhile', /Otra persona cambió esta campaña/],
  ['survey-save-failed', /PACHA todavía no responde/],
]);

// The states that the Figma draws, which carry a visual baseline at each width: frames 699:95893
// (list), 699:96285 (survey), 701:96265 (add by dates), 701:96832 (add from the list), 704:96643
// (remove), 704:97303 (delete) and 704:97954 (expert). The card «Colaboradores» of 699:96285
// draws the chips, the field and the legend of the new survey's form.
const BASELINES = [
  'create-contributors',
  'list',
  'survey',
  'add-by-dates',
  'add-from-list',
  'remove',
  'delete',
  'expert',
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

// Presses Tab until the control holds the focus, and fails after forty presses.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 40; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

// The screen reads its data after the first paint, so each check waits for the content.
async function settled(page: Page, state: string): Promise<void> {
  const ready: Record<string, string> = {
    'no-member': 'Entra con tu cuenta para ver las campañas.',
    'core-unavailable': 'Volver a intentarlo',
    empty: 'Todavía no hay campañas',
  };
  const text = ready[state];
  // A modal dialog hides the screen behind it from the accessibility tree, so a dialog's state
  // waits for the dialog alone.
  const decision = DIALOGS.get(state);
  if (decision !== undefined) {
    await expect(page.getByRole('dialog').getByRole('button', { name: decision })).toBeVisible();
    // A story that types or presses ends when its play function has run, and a failed read
    // shows after the dialog, so each of these waits for what it shows last.
    const dialog = page.getByRole('dialog');
    if (state === 'create-suggestions') {
      await expect(dialog.getByRole('option', { name: 'Nora Salcedo' })).toBeVisible();
    }
    if (state === 'create-contributors') {
      await expect(dialog.getByRole('listitem')).toHaveCount(2);
    }
    if (state === 'create-members-failed') {
      await expect(dialog.getByRole('button', { name: 'Volver a intentarlo' })).toBeVisible();
    }
    // The story of the list's period ends when its play function has shown the date fields.
    if (state === 'add-from-list') {
      await expect(page.getByRole('dialog').getByLabel('Hasta')).toBeVisible();
    }
  } else if (text !== undefined) {
    await expect(page.getByText(text).first()).toBeVisible();
  } else if (state === 'list' || state === 'with-deleted') {
    await expect(page.getByRole('button', { name: 'Monitoreo 2026' })).toBeVisible();
  } else {
    await expect(page.getByRole('heading', { name: 'Monitoreo 2025', level: 2 })).toBeVisible();
    const acted = ACTED.get(state);
    if (acted !== undefined) {
      await expect(page.getByText(acted)).toBeVisible();
    }
    if (state === 'survey-suggestions') {
      await expect(page.getByRole('option', { name: 'Norberto Quiroga' })).toBeVisible();
    }
  }
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

for (const state of STATES) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    const results = await scanAccessibility(page);

    expect(results.violations).toEqual([]);
  });
}

for (const state of ['list', 'survey', 'add-by-dates'] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`, 'oscuro');
    await settled(page, state);

    const results = await scanAccessibility(page);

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
        return [
          window.innerHeight,
          document.querySelector('.shell__content')?.clientHeight ?? 0,
          Math.ceil(document.querySelector('.surveys')?.getBoundingClientRect().height ?? 0),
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

test('a coordinator adds deployments to a survey with the keyboard alone (UC-35 V3)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Monitoreo 2025' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Monitoreo 2025', level: 2 })).toBeVisible();
  await tabTo(page, page.getByRole('button', { name: 'Añadir despliegues' }));
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Añadir despliegues a Monitoreo 2025' });
  const add = dialog.getByRole('button', { name: 'Añadir los 3 despliegues' });
  await expect(add).toBeVisible();
  await tabTo(page, add);
  await page.keyboard.press('Enter');
  const anyway = dialog.getByRole('button', { name: 'Añadir de todos modos' });
  await expect(
    dialog.getByText('Monitoreo 2025 pasa de 2 055 a 2 247 noches-cámara.'),
  ).toBeVisible();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
  await expect(anyway).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(dialog).toHaveCount(0);
  await expect(
    page
      .getByRole('region', { name: /Avisos breves/ })
      .getByText(/cuentan ahora en Monitoreo 2025/),
  ).toBeVisible();
  // The focus returns to the control that opened the dialog (WCAG 2.2, criterion 2.4.3).
  await expect(page.getByRole('button', { name: 'Añadir despliegues' })).toBeFocused();
});

test('a coordinator creates a survey with a member’s account by the keyboard alone (UC-35 Create)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);
  const axe = async (): Promise<void> => {
    const results = await scanAccessibility(page);
    expect(results.violations).toEqual([]);
  };
  await axe();

  await tabTo(page, page.getByRole('button', { name: 'Nueva campaña' }));
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Nueva campaña' });
  await tabTo(page, dialog.getByLabel('Nombre'));
  await page.keyboard.type('Monitoreo 2027');
  // Chromium's date field takes the month, the day and the year in the order of its language.
  await tabTo(page, dialog.getByLabel('Desde'));
  await page.keyboard.type('02012027');
  await expect(dialog.getByLabel('Desde')).toHaveValue('2027-02-01');
  await tabTo(page, dialog.getByLabel('Hasta'));
  await page.keyboard.type('12152027');
  await expect(dialog.getByLabel('Hasta')).toHaveValue('2027-12-15');
  const design = dialog.getByRole('combobox', { name: 'Diseño' });
  await tabTo(page, design);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('option').first()).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(design).toBeFocused();

  const name = dialog.getByRole('combobox', { name: 'Persona o institución' });
  await tabTo(page, name);
  await page.keyboard.type('nor');
  await expect(dialog.getByRole('option', { name: 'Nora Salcedo' })).toBeVisible();
  await axe();
  // Escape closes the suggestions alone, and an arrow opens them again.
  await page.keyboard.press('Escape');
  await expect(dialog.getByRole('listbox')).toHaveCount(0);
  await expect(dialog).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await expect(dialog.getByRole('option', { name: 'Nora Salcedo' })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await page.keyboard.press('Enter');
  await expect(name).toHaveValue('Nora Salcedo');
  await tabTo(page, dialog.getByRole('textbox', { name: 'Rol' }));
  await page.keyboard.type('Investigadora principal');
  await tabTo(page, dialog.getByRole('button', { name: 'Añadir', exact: true }));
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('listitem')).toHaveText(
    'Nora Salcedo · Investigadora principal (cuenta de PACHA)',
  );
  await expect(name).toBeFocused();
  await axe();
  await tabTo(page, dialog.getByRole('button', { name: 'Crear la campaña' }));
  await page.keyboard.press('Enter');

  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole('region', { name: /Avisos breves/ }).getByText(/quedó creada como/),
  ).toBeVisible();
  await axe();
});

test('a coordinator adds a contributor to a survey and removes her, by the keyboard alone (UC-35 Update)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}survey-keeping`);
  await settled(page, 'survey-keeping');
  await startAtTheTop(page);
  const axe = async (): Promise<void> => {
    const results = await scanAccessibility(page);
    expect(results.violations).toEqual([]);
  };
  await axe();

  const card = page.getByRole('group', { name: 'Colaboradores' });
  const name = card.getByRole('combobox', { name: 'Persona o institución' });
  await tabTo(page, name);
  await page.keyboard.type('Reserva Alisos');
  await tabTo(page, card.getByRole('radio', { name: 'Persona' }));
  // Radix checks the radio that an arrow reaches only while the key is still held, and moves the
  // focus in a timer. A person holds a key for a moment, so the press does too (D-1119).
  await page.keyboard.press('ArrowRight', { delay: 100 });
  await expect(card.getByRole('radio', { name: 'Institución' })).toBeChecked();
  await tabTo(page, card.getByRole('textbox', { name: 'Rol' }));
  await page.keyboard.type('Anfitriona');
  await tabTo(page, card.getByRole('button', { name: 'Añadir', exact: true }));
  await page.keyboard.press('Enter');

  const added = card.getByRole('listitem').filter({ hasText: 'Reserva Alisos' });
  await expect(added).toHaveText('Reserva Alisos · Anfitriona · Institución');
  await expect(name).toBeFocused();
  await axe();
  await tabTo(page, card.getByRole('button', { name: 'Quitar a Reserva Alisos' }));
  await page.keyboard.press('Enter');

  await expect(added).toHaveCount(0);
  await expect(card.getByRole('listitem')).toHaveCount(3);
  await expect(name).toBeFocused();
  await expect(
    page.getByRole('region', { name: /Avisos breves/ }).getByText(/Reserva Alisos ya no está/),
  ).toBeVisible();
  await axe();
});
