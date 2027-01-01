/**
 * The journeys of the screen «Tarjetas y medios» (UC-14): Playwright opens the screen's stories
 * in the built Storybook, checks every state with axe, walks the main flow, V1, V2, V6, V7,
 * V11, V13, V15, E2, E5, E8, E9, E14, E16, E18 and the choice of the folder's station with the
 * keyboard alone, and compares thirty states with their baselines at 1440, 1024 and 640 px wide
 * (D-403, D-1106, D-1117, D-1119). Each baseline holds the screen's whole content, from the
 * page's header to its last button.
 *
 * The stories put the screen in its application frame with a fake core, so each state is the
 * one the window shows for the invented card of `fixtures.ts`.
 */

import { expect, type Locator, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { MODES, openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-import-a-card--';

// Every state the screen shows, by the story that reaches it and the heading that proves it.
const STATES = [
  ['choose', 'Elegir la tarjeta'],
  ['station-choice', 'Origen y destino'],
  ['station-none', 'Origen y destino'],
  ['station-saving', 'Origen y destino'],
  ['station-save-failed', 'Origen y destino'],
  ['review', 'Lo que PACHA leyó antes de copiar'],
  ['already-imported', 'La tarjeta ya estaba importada'],
  ['revision-imported', 'Tarjeta de una revisión'],
  ['visits-proposed', 'Despliegue propuesto desde Epicollect'],
  ['no-room-for-the-card', 'Espacio en esta computadora'],
  ['interval-refused', 'Lo que PACHA leyó antes de copiar'],
  ['storage-refused', 'El almacenamiento rechaza el acceso'],
  ['card-unreadable', 'Lo que PACHA leyó'],
  ['another-visit', 'Visita de la tarjeta'],
  ['time-lapse', 'Fotos de intervalo fijo'],
  ['outside-the-period', '2 archivos fuera del periodo, con hora comprobada'],
  ['clock-failed', 'Falló el reloj de la cámara'],
  ['copying', 'Importando ST03_R4'],
  ['imported', 'Tarjeta ST03_R4 importada'],
  ['copy-cut', 'Se cortó la copia de ST03_R4'],
  ['cancelled', 'Importación de ST03_R4 cancelada'],
  ['review-again', 'Archivos que fallaron o faltan'],
  ['imported-again', 'Secuencias que cambiaron'],
  ['models-running', 'Los modelos clasifican la tarjeta'],
  ['models-read', 'Sin resultado del modelo'],
  ['no-person', 'Falta saber quién eres'],
  ['without-time', 'Archivos sin hora legible'],
  ['unreadable', 'Tarjeta ST03_R4 importada'],
  ['other-camera', 'Fotos de otra cámara'],
  ['same-name', 'Mismo nombre, distinto contenido'],
  ['other-deployment', 'Fotos ya registradas en otro despliegue'],
  ['recorded-elsewhere', 'Archivos ya registrados'],
  ['recorded-elsewhere-imported', 'Archivos ya registrados'],
  ['deployment-deleted', 'Qué hacer con el despliegue'],
  ['dates-changed', 'Qué hacer con el despliegue'],
  ['arrival-photo', '¿Esta foto muestra al equipo llegando?'],
  ['interval-unread', 'Secuencias según el intervalo'],
  ['nothing-to-copy', 'Confirmar la importación'],
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// Some play functions go on after their heading appears: one chooses a visit and reads the card
// again, two announce a step of the copy, one cancels the copy, two answer a set-apart card, two
// type an interval and one waits for the lists of a card given again. Their last text shows that
// the play ended.
const LAST_TEXTS: Readonly<Partial<Record<string, string>>> = {
  'station-saving': 'Guardando la estación…',
  'station-save-failed':
    'PACHA no responde en esta computadora. Espera un momento y vuelve a intentarlo.',
  'another-visit': 'La tarjeta salió en la visita del 31 oct 2025: una recogida.',
  copying: '1 206 / 2 412',
  'recorded-elsewhere': '1 206 / 2 412',
  cancelled: 'Cancelada en el archivo 1 150 de 2 412.',
  'review-again': 'y 2 más',
  'without-time':
    'PACHA los deja en la tarjeta, no registra ninguno y sigue con los demás. Salen en el resultado de la importación.',
  'other-deployment': 'Se quedan en su despliegue y PACHA no las registra otra vez.',
  'visits-proposed': 'Revisión · 28 mar 2025 · CAM 7',
  'interval-refused': 'Escribe otro valor, como 30.',
  'interval-unread':
    'PACHA todavía no ha leído la tarjeta con este intervalo. Presiona Enter en el campo para leerla.',
  'nothing-to-copy':
    'Todos los archivos de esta tarjeta ya están registrados, así que no hay nada que copiar.',
};

// The value that a play function types in the interval's field. Clearing the field already shows
// its message, so only the value tells that the typing ended and no later key moves the focus.
const TYPED_INTERVALS: Readonly<Partial<Record<string, string>>> = {
  'interval-refused': '0',
  'interval-unread': '45',
};

// The story's play function drives the screen to its state; the heading shows it arrived.
async function openState(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  story: string,
  heading: string,
  mode?: (typeof MODES)[number],
): Promise<void> {
  await openStory(page, origin, storyIds, `${STORY}${story}`, mode);
  await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible();
  const last = LAST_TEXTS[story];
  if (last !== undefined) {
    await expect(page.getByText(last, { exact: true }).first()).toBeVisible();
  }
  const typed = TYPED_INTERVALS[story];
  if (typed !== undefined) {
    const field = page.getByRole('textbox', { name: 'Intervalo de agrupación (segundos)' });
    await expect(field).toHaveValue(typed);
  }
}

// One keyboard path per flow of the card given again, withdrawn or left to the models: where it
// starts, the buttons it presses in turn and the heading that each press reaches.
const PATHS = [
  {
    flow: 'V1, a card given again',
    story: 'review-again',
    heading: 'Archivos que fallaron o faltan',
    presses: [['Importar y verificar', 'Tarjeta ST03_R4 importada otra vez']],
  },
  {
    flow: 'V6, a cancel before the copy',
    story: 'review',
    heading: 'Lo que PACHA leyó antes de copiar',
    presses: [['Cancelar la importación', 'Elegir la tarjeta']],
  },
  {
    flow: 'V13, a card left to the models',
    story: 'imported',
    heading: 'Tarjeta ST03_R4 importada',
    presses: [
      ['Analizar solo con los modelos', 'Los modelos clasifican la tarjeta'],
      ['Volver al resultado', 'Resultado de la importación'],
    ],
  },
  {
    flow: 'V13, the proposals of the models',
    story: 'models-read',
    heading: 'Sin resultado del modelo',
    presses: [
      ['Volver al resultado', 'Resultado de la importación'],
      ['Analizar solo con los modelos', 'Sin resultado del modelo'],
    ],
  },
  {
    flow: 'V15, a cancel during the copy',
    story: 'copying',
    heading: 'Importando ST03_R4',
    presses: [
      ['Cancelar la importación', 'Importación de ST03_R4 cancelada'],
      ['Importar otra tarjeta', 'Elegir la tarjeta'],
    ],
  },
] as const;

for (const { flow, story, heading, presses } of PATHS) {
  test(`the keyboard alone walks ${flow}, with no WCAG 2.2 AA violation`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openState(page, origin, storyIds, story, heading);
    for (const [button, reached] of presses) {
      await tabTo(page, page.getByRole('button', { name: button, exact: true }));
      await page.keyboard.press('Enter');
      await expect(page.getByRole('heading', { name: reached, exact: true })).toBeVisible();
      const results = await scanAccessibility(page);
      expect(results.violations).toEqual([]);
    }
  });
}

// Frame 886:115989 greys the words of the cancelled stage, where a copy that passed reads green.
// The words are too few pixels for a baseline to tell the two colours apart.
test('the cancelled stage reads grey', async ({ page, origin, storyIds }) => {
  await openState(page, origin, storyIds, 'cancelled', 'Importación de ST03_R4 cancelada');

  await expect(page.getByText(/^cancelada en el archivo/u)).toHaveCSS('color', 'rgb(74, 90, 80)');
});

for (const [story, heading] of STATES) {
  for (const mode of MODES) {
    test(`the state «${story}» has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openState(page, origin, storyIds, story, heading, mode);

      const results = await scanAccessibility(page);

      expect(results.violations).toEqual([]);
    });
  }
}

for (const width of [1024, 640]) {
  test(`the review has no WCAG 2.2 AA violation and no sideways scroll at ${String(width)} px`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await openState(page, origin, storyIds, 'review', 'Lo que PACHA leyó antes de copiar');

    const results = await scanAccessibility(page);

    expect(results.violations).toEqual([]);
    const content = page.locator('.shell__content');
    expect(await content.evaluate((element) => element.scrollWidth - element.clientWidth)).toBe(0);
  });
}

test('the keyboard alone gives the card, reads it and imports it', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'choose', 'Elegir la tarjeta');
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });

  // The skip link leads past the sidebar to the screen, whose first field is the folder.
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  const folder = page.getByRole('textbox', { name: 'Carpeta de la tarjeta' });
  for (
    let presses = 0;
    presses < 10 && !(await folder.evaluate((field) => field === document.activeElement));
    presses += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(folder).toBeFocused();
  await page.keyboard.type('E:\\DCIM\\ST03_R4');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Tarjetas y medios' })).toBeFocused();

  const importButton = page.getByRole('button', { name: 'Importar y verificar' });
  for (
    let presses = 0;
    presses < 40 && !(await importButton.evaluate((button) => button === document.activeElement));
    presses += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(importButton).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' }),
  ).toBeFocused();
});

test('the keyboard alone leaves out the files without a readable time and imports', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'without-time', 'Archivos sin hora legible');
  // The play function chose «Dejar fuera»; the keyboard takes the other answer, then imports.
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
  const other = page.getByRole('button', { name: 'Importar con la fecha del archivo' });
  for (
    let presses = 0;
    presses < 40 && !(await other.evaluate((button) => button === document.activeElement));
    presses += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(other).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(other).toHaveAttribute('aria-pressed', 'true');

  const importButton = page.getByRole('button', { name: 'Importar y verificar' });
  for (
    let presses = 0;
    presses < 40 && !(await importButton.evaluate((button) => button === document.activeElement));
    presses += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(importButton).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(
    page.getByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' }),
  ).toBeFocused();
});

// The result of a card that another computer recorded in part offers the next card. The keyboard
// gives it, reads it and imports it, and the result names the other computer's files again (E16).
test('the keyboard alone imports a card that another computer recorded in part', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'recorded-elsewhere-imported', 'Archivos ya registrados');
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
  await tabTo(page, page.getByRole('button', { name: 'Importar otra tarjeta' }));
  await page.keyboard.press('Enter');

  const folder = page.getByRole('textbox', { name: 'Carpeta de la tarjeta' });
  await tabTo(page, folder);
  await page.keyboard.type('E:\\DCIM\\ST03_R4');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Tarjetas y medios' })).toBeFocused();
  await tabTo(page, page.getByRole('button', { name: 'Importar y verificar' }));
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' }),
  ).toBeFocused();
  await expect(page.getByRole('region', { name: 'Archivos ya registrados' })).toBeVisible();
  const results = await scanAccessibility(page);
  expect(results.violations).toEqual([]);
});

// Takes the focus back to the top of the page, where a keyboard user starts.
async function focusTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

// Presses one button with the keyboard alone, from where the focus stands.
async function press(page: Page, name: string): Promise<void> {
  await tabTo(page, page.getByRole('button', { name, exact: true }));
  await page.keyboard.press('Enter');
}

// The states that stop the import offer one act, which the keyboard reaches and which leads back
// to step 1 (UC-14 V2, E8, E14, E18).
for (const [story, heading, button] of [
  ['already-imported', 'La tarjeta ya estaba importada', 'Entendido'],
  ['no-room-for-the-card', 'Espacio en esta computadora', 'Entendido'],
  ['storage-refused', 'El almacenamiento rechaza el acceso', 'Volver al paso 1'],
  ['card-unreadable', 'Lo que PACHA leyó', 'Entendido'],
] as const) {
  test(`the keyboard alone leaves the state «${story}» for step 1`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openState(page, origin, storyIds, story, heading);
    await focusTop(page);

    await press(page, button);

    await expect(page.getByRole('heading', { name: 'Elegir la tarjeta' })).toBeVisible();
  });
}

test('the keyboard alone trims the proposed deployment and confirms it', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(
    page,
    origin,
    storyIds,
    'visits-proposed',
    'Despliegue propuesto desde Epicollect',
  );
  await focusTop(page);

  await press(page, 'Quitar Revisión · 7 may 2025 · CAM 7');
  // The focus stays in the list, on the button that took the place of the pressed one.
  await expect(
    page.getByRole('button', { name: 'Quitar Recogida · 2 jul 2025 · CAM 7' }),
  ).toBeFocused();
  await press(page, 'Confirmar el despliegue');

  await expect(
    page.getByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' }),
  ).toBeVisible();
});

test('the keyboard alone places the files outside the period in another deployment', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(
    page,
    origin,
    storyIds,
    'outside-the-period',
    '2 archivos fuera del periodo, con hora comprobada',
  );
  await focusTop(page);

  await press(page, 'Otro despliegue');
  await tabTo(page, page.getByRole('combobox', { name: 'Despliegue' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('option').first()).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(page.getByText('Se importan en el despliegue elegido.')).toBeVisible();
});

test('the keyboard alone types an interval of 0 seconds and reads why it is refused', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'interval-refused', 'Lo que PACHA leyó antes de copiar');
  await focusTop(page);

  await tabTo(page, page.getByRole('textbox', { name: 'Intervalo de agrupación (segundos)' }));
  await page.keyboard.press('Control+A');
  await page.keyboard.type('0');
  await page.keyboard.press('Enter');

  await expect(page.getByText('El intervalo debe ser mayor que 0 segundos.')).toBeVisible();
});

test('the keyboard alone imports a card that a revision took out', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'revision-imported', 'Tarjeta de una revisión');
  await focusTop(page);

  await press(page, 'Importar otra tarjeta');
  await tabTo(page, page.getByRole('textbox', { name: 'Carpeta de la tarjeta' }));
  await page.keyboard.type('E:\\DCIM\\ST03_R4');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Tarjetas y medios' })).toBeFocused();
  await press(page, 'Importar y verificar');

  await expect(page.getByRole('heading', { name: 'Tarjeta de una revisión' })).toBeVisible();
});

// From the station choice the keyboard goes back to step 1, gives the folder again, picks the
// folder's station from the list and reads the card there (UC-14 main.1).
test('the keyboard alone maps a folder to its station and reads the card', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'station-choice', 'Origen y destino');
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
  await tabTo(page, page.getByRole('button', { name: 'Cambiar de carpeta' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Tarjetas y medios' })).toBeFocused();
  const folder = page.getByRole('textbox', { name: 'Carpeta de la tarjeta' });
  await tabTo(page, folder);
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { level: 1, name: 'Tarjetas y medios' })).toBeFocused();
  const choiceViolations = await scanAccessibility(page);
  expect(choiceViolations.violations).toEqual([]);
  await tabTo(page, page.getByRole('combobox', { name: 'Estación' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('option', { name: 'ST03' })).toBeFocused();
  await page.keyboard.press('ArrowDown');
  // The list moves the focus after the key press, so Enter waits for the option to hold it.
  await expect(page.getByRole('option', { name: 'ST9 · Sendero del mirador' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('combobox', { name: 'Estación' })).toContainText('ST9');
  await tabTo(page, page.getByRole('button', { name: 'Usar esta estación' }));
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' }),
  ).toBeVisible();
  const reviewViolations = await scanAccessibility(page);
  expect(reviewViolations.violations).toEqual([]);
});

// Presses Tab until the control has the focus, at most 40 times.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (
    let presses = 0;
    presses < 40 && !(await control.evaluate((element) => element === document.activeElement));
    presses += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

// Only the frame's content scrolls, so a page screenshot shows the first screenful alone. The
// window takes the height of the screen's own content, and the baseline then holds every card.
// Under load the first reading can catch a passing layout, so the height counts only once two
// readings in a row agree and the window already has it; the smallest window is 560 px high.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural] = await page.evaluate(() => [
        window.innerHeight,
        document.querySelector('.shell__content')?.clientHeight ?? 0,
        Math.ceil(document.querySelector('.import-screen')?.getBoundingClientRect().height ?? 0),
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

for (const [story, heading] of [
  ['station-choice', 'Origen y destino'],
  ['station-none', 'Origen y destino'],
  ['station-save-failed', 'Origen y destino'],
  ['review', 'Lo que PACHA leyó antes de copiar'],
  ['already-imported', 'La tarjeta ya estaba importada'],
  ['revision-imported', 'Tarjeta de una revisión'],
  ['visits-proposed', 'Despliegue propuesto desde Epicollect'],
  ['no-room-for-the-card', 'Espacio en esta computadora'],
  ['interval-refused', 'Lo que PACHA leyó antes de copiar'],
  ['storage-refused', 'El almacenamiento rechaza el acceso'],
  ['card-unreadable', 'Lo que PACHA leyó'],
  ['another-visit', 'Visita de la tarjeta'],
  ['imported', 'Tarjeta ST03_R4 importada'],
  ['without-time', 'Archivos sin hora legible'],
  ['unreadable', 'Tarjeta ST03_R4 importada'],
  ['other-camera', 'Fotos de otra cámara'],
  ['same-name', 'Mismo nombre, distinto contenido'],
  ['other-deployment', 'Fotos ya registradas en otro despliegue'],
  ['recorded-elsewhere', 'Archivos ya registrados'],
  ['recorded-elsewhere-imported', 'Archivos ya registrados'],
  ['deployment-deleted', 'Qué hacer con el despliegue'],
  ['dates-changed', 'Qué hacer con el despliegue'],
  ['arrival-photo', '¿Esta foto muestra al equipo llegando?'],
  ['cancelled', 'Importación de ST03_R4 cancelada'],
  ['review-again', 'Archivos que fallaron o faltan'],
  ['imported-again', 'Secuencias que cambiaron'],
  ['models-running', 'Los modelos clasifican la tarjeta'],
  ['models-read', 'Sin resultado del modelo'],
  ['interval-unread', 'Secuencias según el intervalo'],
  ['nothing-to-copy', 'Confirmar la importación'],
] as const) {
  for (const width of WIDTHS) {
    test(`the state «${story}» at ${String(width)} px wide matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openState(page, origin, storyIds, story, heading);
      // The focus moved to the heading for screen readers; the baseline shows the page at rest.
      // Leaving the interval's field would read its value, so that state keeps its focus.
      if (story !== 'interval-unread') {
        await page.evaluate(() => {
          (document.activeElement as HTMLElement | null)?.blur();
        });
      }
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${story}-${String(width)}.png`, {
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}
