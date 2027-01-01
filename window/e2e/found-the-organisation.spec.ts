/**
 * The founding journeys: Playwright opens the founding stories in the built Storybook and checks
 * each card with axe, the whole flow with the keyboard alone, and the visual baselines at 1440,
 * 1024 and 640 px wide (UC-46, D-402, D-403, D-1119).
 *
 * The stories «Journey…» run the screens against a fake core. The keyboard path reaches the ready
 * organisation without a cloud storage, writes the confidentiality commitment from the checklist,
 * and one journey per exception of UC-46 runs its steps.
 */

import { expect, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-foundorganisation';

// The client that the journeys paste: invented, and not in the form of a real secret.
const CLIENT_ID = '1234-abcd.apps.googleusercontent.com';
const CLIENT_SECRET = 'secreto-de-google-inventado';

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// The cards that the Figma draws, and the states of the variants and exceptions in scope.
const FIGMA_CARDS = [
  'start',
  'facts',
  'place',
  'details',
  'ready',
  'start-workspace',
  'client-problems',
  'access-declined',
  'login-in-use',
  'interrupted',
  'folder-invalid',
] as const;
const CASE_CARDS = [
  'start-network-drive',
  'network-login',
  'guide',
  'guide-secret-missing',
  'details-missing',
  'unreachable',
  'folder-taken',
  'access-blocked',
  'summary-unread',
  'ready-sharing-on',
] as const;

// The states of the commitment's dialog and of the checklist after it. The stories type and click
// in their play functions, which Playwright does not wait for, so each state names the sign that
// its play function ended (UC-46 main.4).
const SAVE_BUTTON = 'Guardar el compromiso';
// Chromium reads the hidden state as a word of its own, so the name holds a space before the comma,
// as the name of each stage in the brand panel does.
const STEP_DONE = /Escribir el compromiso de confidencialidad\s*,\s*hecho/u;
const COMMITMENT_STATES: readonly (readonly [string, (page: Page) => Promise<void>])[] = [
  [
    'commitment',
    async (page) => {
      await expect(
        page.getByRole('dialog', { name: 'Escribir el compromiso de confidencialidad' }),
      ).toBeVisible();
      await expect(page.getByRole('button', { name: SAVE_BUTTON })).toBeDisabled();
    },
  ],
  [
    'commitment-written',
    async (page) => {
      await expect(page.getByRole('button', { name: SAVE_BUTTON })).toBeEnabled();
    },
  ],
  [
    'commitment-saving',
    async (page) => {
      await expect(page.getByRole('button', { name: SAVE_BUTTON })).toHaveAttribute(
        'aria-busy',
        'true',
      );
    },
  ],
  [
    'commitment-refused',
    async (page) => {
      await expect(page.getByRole('alert')).toContainText(
        'Solo una coordinadora puede escribir el compromiso.',
      );
    },
  ],
  [
    'commitment-dark',
    async (page) => {
      await expect(page.getByRole('button', { name: SAVE_BUTTON })).toBeDisabled();
    },
  ],
  [
    'ready-commitment-saved',
    async (page) => {
      await expect(page.getByRole('button', { name: STEP_DONE })).toBeVisible();
    },
  ],
];

for (const [card, ready] of COMMITMENT_STATES) {
  for (const width of WIDTHS) {
    test(`the state «${card}» has no WCAG 2.2 AA violation at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openStory(
        page,
        origin,
        storyIds,
        `${STORY}--${card}`,
        card.endsWith('-dark') ? 'oscuro' : 'claro',
      );
      await ready(page);

      const results = await scanAccessibility(page);

      expect(results.violations).toEqual([]);
    });
  }
}

for (const card of [...FIGMA_CARDS, ...CASE_CARDS, 'start-dark', 'ready-dark']) {
  for (const width of WIDTHS) {
    test(`the card «${card}» has no WCAG 2.2 AA violation at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openStory(
        page,
        origin,
        storyIds,
        `${STORY}--${card}`,
        card.endsWith('-dark') ? 'oscuro' : 'claro',
      );

      const results = await scanAccessibility(page);

      expect(results.violations).toEqual([]);
    });
  }
}

// Presses Tab until the focus reaches the control of that name, as a keyboard user does.
async function tabTo(page: Page, name: string): Promise<void> {
  for (let presses = 0; presses < 25; presses += 1) {
    await page.keyboard.press('Tab');
    const focused = await page.evaluate(() => {
      const element = document.activeElement;
      if (element === null) {
        return '';
      }
      // A field takes its name from its label; a button or a link from its text.
      const label =
        element instanceof HTMLInputElement
          ? (element.labels?.[0]?.textContent ?? '')
          : element.textContent;
      return (element.getAttribute('aria-label') ?? label).trim();
    });
    if (focused === name) {
      return;
    }
  }
  throw new Error(`The keyboard never reached «${name}».`);
}

async function expectNoViolation(page: Page): Promise<void> {
  const results = await scanAccessibility(page);
  expect(results.violations).toEqual([]);
}

test('the keyboard alone founds the organisation, with no violation on any card', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--journey`);
  await expectNoViolation(page);

  await tabTo(page, 'Crear el cliente con la guía');
  await page.keyboard.press('Enter');
  await expect(
    page.getByRole('heading', { name: 'Crea el cliente de la organización' }),
  ).toBeFocused();
  await expectNoViolation(page);
  await tabTo(page, 'Confirmo que publiqué el cliente en la consola.');
  await page.keyboard.press('Space');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('textbox', { name: 'ID del cliente' })).toBeFocused();
  await page.keyboard.type(CLIENT_ID);
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Secreto del cliente')).toBeFocused();
  await page.keyboard.type(CLIENT_SECRET);
  await tabTo(page, 'Comprobar el cliente');
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { name: 'Antes de fundar: tu cuenta personal de Google' }),
  ).toBeFocused();
  await expectNoViolation(page);
  await tabTo(page, 'Entrar con Google');
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { name: 'Elige dónde va la carpeta de la organización' }),
  ).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('radio', { name: /Mi unidad/u })).toBeFocused();
  // Radix's radio group chooses an option only while the arrow key is still down, so the key
  // stays down until the choice shows.
  await page.keyboard.down('ArrowDown');
  await expect(page.getByRole('radio', { name: /Fauna/u })).toBeChecked();
  await page.keyboard.up('ArrowDown');
  await expect(
    page.getByText(/Los miembros de «Fauna» deben ser solo coordinadoras/u),
  ).toBeVisible();
  await expectNoViolation(page);
  await tabTo(page, 'Usar este lugar');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Funda tu organización' })).toBeFocused();
  await page.keyboard.press('Tab');
  await page.keyboard.type('Fundación Páramo Vivo');
  await page.keyboard.press('Tab');
  await page.keyboard.type('Valeria Montes');
  await page.keyboard.press('Tab');
  await page.keyboard.type('Valeria');
  await expectNoViolation(page);
  await tabTo(page, 'Fundar la organización');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Tu organización está lista' })).toBeFocused();
  await expect(page.getByText('pacha-union-2f9c-81ad-77e0')).toBeVisible();
  await expectNoViolation(page);

  // The founder reaches the button that prints her recovery code. No test opens the system's
  // print dialog.
  await tabTo(page, 'Imprimir el código');

  // The checklist's first step opens the dialog of the commitment, and saving marks the step
  // (UC-46 main.4). Radix focuses the field, and the focus returns to the step when the dialog
  // closes.
  await tabTo(page, 'Escribir el compromiso de confidencialidad, pendiente');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('textbox', { name: 'Texto del compromiso' })).toBeFocused();
  await expect(page.getByRole('button', { name: SAVE_BUTTON })).toBeDisabled();
  await expectNoViolation(page);
  await page.keyboard.type('Me comprometo a no compartir la ubicación de las cámaras.');
  await tabTo(page, SAVE_BUTTON);
  await page.keyboard.press('Enter');

  await expect(page.getByRole('button', { name: STEP_DONE })).toBeFocused();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expectNoViolation(page);
});

test('the printed page of the ready card holds the recovery code and its names alone', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--ready`);
  await page.emulateMedia({ media: 'print' });

  for (const line of [
    'Fundación Páramo Vivo',
    'Valeria Montes',
    'Código de recuperación',
    'TAPIR-4821-QUINUA-0937-NEBLINA-5512',
    'Si se pierden todas las computadoras de coordinadoras de confianza, con ese código tu clave de repuesto firma una clave nueva tuya.',
  ]) {
    await expect(page.getByText(line, { exact: true })).toBeVisible();
  }
  for (const hidden of [
    page.getByRole('heading', { name: 'Tu organización está lista' }),
    page.getByRole('img', { name: 'PACHA' }),
    page.getByText('pacha-union-2f9c-81ad-77e0'),
    page.getByText('PACHA lo muestra solo esta vez.'),
    page.getByRole('button', { name: 'Imprimir el código' }),
    page.getByRole('button', { name: 'Ir al inicio' }),
    page.getByRole('list', { name: /Lo que falta/u }),
  ]) {
    await expect(hidden).toBeHidden();
  }
  // The paper holds one sheet: at the width of A4 the page is no taller than the sheet.
  await page.setViewportSize({ width: 794, height: 1123 });
  expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(
    1123,
  );
});

test('the keyboard alone picks the client of a Workspace account and opens its guide (V4)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1024, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--journey`);

  await tabTo(page, 'Personal');
  // Radix's radio group chooses an option only while the arrow key is still down.
  await page.keyboard.down('ArrowRight');
  await expect(
    page.getByRole('radio', { name: 'De tu organización, como Google Workspace' }),
  ).toBeChecked();
  await page.keyboard.up('ArrowRight');
  const clients = page.getByRole('radiogroup', { name: '¿Qué cliente crea la guía?' });
  await expect(clients).toBeVisible();
  // The group shows while the core lists the clients, so the key waits for the first client.
  // A Tab pressed earlier would pass the group by (D-1119).
  await expect(page.getByRole('radio', { name: /^Interno/u })).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('radio', { name: /^Interno/u })).toBeFocused();
  await page.keyboard.down('ArrowDown');
  await expect(page.getByRole('radio', { name: /^Externo/u })).toBeChecked();
  await page.keyboard.up('ArrowDown');
  await expectNoViolation(page);
  await tabTo(page, 'Continuar');
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { name: 'Crea el cliente de la organización' }),
  ).toBeFocused();
  await expectNoViolation(page);
});

test('the keyboard alone hears what is missing and lands on the first missing field (E10)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 640, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--journey`);

  await page.getByRole('radio', { name: 'Una unidad de red' }).click();
  await tabTo(page, 'Seguir');
  await page.keyboard.press('Enter');
  await page.getByRole('textbox', { name: 'Usuario' }).fill('epaz');
  await page.getByLabel('Contraseña').fill('clave-inventada');
  await tabTo(page, 'Seguir');
  await page.keyboard.press('Enter');
  await page.getByRole('radio', { name: /Mi unidad/u }).click();
  await tabTo(page, 'Usar este lugar');
  await page.keyboard.press('Enter');
  await tabTo(page, 'Fundar la organización');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('alert')).toHaveText(
    'Faltan el nombre de la organización, tu nombre completo y tu nombre visible.',
  );
  await expect(page.getByRole('textbox', { name: 'Nombre de la organización' })).toBeFocused();
  await expectNoViolation(page);
});

// Walks the Google guide with the pointer: she ticks the publishing, pastes the client's
// identifier and its secret, and asks for the check.
async function passTheGuide(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Crear el cliente con la guía' }).click();
  await page
    .getByRole('checkbox', { name: 'Confirmo que publiqué el cliente en la consola.' })
    .click();
  await page.getByRole('textbox', { name: 'ID del cliente' }).fill(CLIENT_ID);
  await page.getByLabel('Secreto del cliente').fill(CLIENT_SECRET);
  await page.getByRole('button', { name: 'Comprobar el cliente' }).click();
}

// Walks from the start card through the guide and its check, and signs in with Google.
async function signIn(page: Page): Promise<void> {
  await passTheGuide(page);
  await page.getByRole('button', { name: 'Entrar con Google' }).click();
}

// Walks from the start card to the founding: after the sign-in she picks «Fauna», fills the
// form and founds.
async function found(page: Page): Promise<void> {
  await signIn(page);
  await page.getByRole('radio', { name: /Fauna/u }).click();
  await page.getByRole('button', { name: 'Usar este lugar' }).click();
  await page
    .getByRole('textbox', { name: 'Nombre de la organización' })
    .fill('Fundación Páramo Vivo');
  await page.getByRole('textbox', { name: 'Nombre completo' }).fill('Valeria Montes');
  await page.getByRole('textbox', { name: 'Tu nombre visible' }).fill('Valeria');
  await page.getByRole('button', { name: 'Fundar la organización' }).click();
}

test.describe('the journeys of the exceptions', () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
  });

  test('a failed check opens its console page, and the guide keeps the pasted client (E11)', async ({
    page,
    origin,
    storyIds,
  }) => {
    await openStory(page, origin, storyIds, `${STORY}--journey-client-problems`);
    await passTheGuide(page);

    await expect(page.getByText('PACHA comprobó el cliente que pegaste.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Abrir esa página de la consola' })).toBeVisible();
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Volver a la guía' }).click();
    await expect(page.getByRole('textbox', { name: 'ID del cliente' })).toHaveValue(CLIENT_ID);
    await expect(page.getByLabel('Secreto del cliente')).toHaveValue(CLIENT_SECRET);
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Comprobar el cliente' }).click();

    await expect(
      page.getByRole('heading', { name: 'Antes de fundar: tu cuenta personal de Google' }),
    ).toBeFocused();
    await expectNoViolation(page);
  });

  test('a client that Google refuses at the sign-in leads back to the check (E11)', async ({
    page,
    origin,
    storyIds,
  }) => {
    await openStory(page, origin, storyIds, `${STORY}--journey-client-refused`);
    await signIn(page);

    await expect(
      page.getByText('El almacenamiento no reconoce el ID o el secreto del cliente.'),
    ).toBeVisible();
    await expect(page.getByRole('link', { name: 'Abrir esa página de la consola' })).toBeVisible();
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Volver a la guía' }).click();
    await page.getByRole('button', { name: 'Comprobar el cliente' }).click();
    await page.getByRole('button', { name: 'Entrar con Google' }).click();

    await expect(
      page.getByRole('heading', { name: 'Elige dónde va la carpeta de la organización' }),
    ).toBeFocused();
    await expectNoViolation(page);
  });

  test('a declined access says what it reaches, and «Entrar otra vez» opens the places (E9)', async ({
    page,
    origin,
    storyIds,
  }) => {
    await openStory(page, origin, storyIds, `${STORY}--journey-access-declined`);
    await signIn(page);

    await expect(
      page.getByRole('heading', { name: 'PACHA necesita acceso a tu Drive' }),
    ).toBeFocused();
    await expect(page.getByText('Rechazaste en Google el acceso que PACHA pide.')).toBeVisible();
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Entrar otra vez' }).click();

    await expect(
      page.getByRole('heading', { name: 'Elige dónde va la carpeta de la organización' }),
    ).toBeFocused();
    await expectNoViolation(page);
  });

  test('a login that holds another account ends the founding at «Entendido» (E13)', async ({
    page,
    origin,
    storyIds,
  }) => {
    await openStory(page, origin, storyIds, `${STORY}--journey-login-in-use`);
    await signIn(page);

    await expect(page.getByRole('heading', { name: 'Empieza con PACHA' })).toBeFocused();
    await expect(page.getByRole('alert')).toContainText(
      'Cada persona necesita su propio usuario de la computadora',
    );
    await expect(page.getByRole('button', { name: 'Crear el cliente con la guía' })).toHaveCount(0);
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Entendido' }).click();

    await expect(page.getByRole('alert')).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Crear el cliente con la guía' })).toBeVisible();
    await expectNoViolation(page);
  });

  test('a founding that Google Drive interrupts keeps nothing and shows no join code (E4)', async ({
    page,
    origin,
    storyIds,
  }) => {
    await openStory(page, origin, storyIds, `${STORY}--journey-interrupted`);
    await found(page);

    await expect(page.getByRole('alert')).toContainText(
      'PACHA no pudo terminar la fundación: Google Drive rechazó una escritura o se perdió la conexión.',
    );
    await expect(page.getByRole('heading', { name: 'Funda tu organización' })).toBeVisible();
    await expect(page.getByText('Código para unirse')).toHaveCount(0);
    await expectNoViolation(page);
  });

  test('a folder without a valid founding record offers another name or another place (E12)', async ({
    page,
    origin,
    storyIds,
  }) => {
    await openStory(page, origin, storyIds, `${STORY}--journey-folder-invalid`);
    await found(page);

    await expect(page.getByRole('alert')).toContainText(
      'La carpeta no tiene un registro de fundación válido',
    );
    await expect(page.getByText('sin registro de fundación')).toBeVisible();
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Usar otro nombre' }).click();
    await expect(page.getByRole('textbox', { name: 'Nombre de la organización' })).toHaveValue(
      'Fundación Páramo Vivo',
    );
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Fundar la organización' }).click();
    await page.getByRole('button', { name: 'Elegir otro lugar' }).click();

    await expect(page.getByRole('radiogroup', { name: 'Lugares para la carpeta' })).toBeVisible();
    await expectNoViolation(page);
  });
});

test.describe('visual baselines', () => {
  // A baseline holds only once a reviewer approved it against the Figma frame (D-1117).
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  // The printed sheet in the dark mode: black on white, with the block at its top corner and no
  // card around it.
  test('the printed page of the ready card matches its baseline', async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 794, height: 1123 });
    await openStory(page, origin, storyIds, `${STORY}--ready`, 'oscuro');
    await page.emulateMedia({ media: 'print' });

    await expect(page).toHaveScreenshot('founding-ready-print.png', {
      animations: 'disabled',
      fullPage: true,
      maxDiffPixelRatio: 0.001,
    });
  });

  for (const card of FIGMA_CARDS) {
    for (const width of WIDTHS) {
      test(`the card «${card}» matches its baseline at ${String(width)} px`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 960 });
        await openStory(page, origin, storyIds, `${STORY}--${card}`);

        await expect(page).toHaveScreenshot(`founding-${card}-${String(width)}.png`, {
          animations: 'disabled',
          fullPage: true,
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }

  for (const [card, ready] of COMMITMENT_STATES) {
    test(`the state «${card}» matches its baseline at 1440 px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 960 });
      await openStory(
        page,
        origin,
        storyIds,
        `${STORY}--${card}`,
        card.endsWith('-dark') ? 'oscuro' : 'claro',
      );
      await ready(page);

      await expect(page).toHaveScreenshot(`founding-${card}-1440.png`, {
        animations: 'disabled',
        fullPage: true,
        maxDiffPixelRatio: 0.001,
      });
    });
  }

  for (const card of CASE_CARDS) {
    test(`the card «${card}» matches its baseline at 1440 px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 960 });
      await openStory(page, origin, storyIds, `${STORY}--${card}`);

      await expect(page).toHaveScreenshot(`founding-${card}-1440.png`, {
        animations: 'disabled',
        fullPage: true,
        maxDiffPixelRatio: 0.001,
      });
    });
  }
});
