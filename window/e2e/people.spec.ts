/**
 * The journeys of «Personas»: Playwright opens the screen's stories in the built Storybook and
 * checks each state with axe, one path with the keyboard alone, and the visual baselines at
 * 1440, 1024 and 640 px wide (UC-36, D-402, D-403, D-1119).
 */

import { expect, type Locator, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { type Mode, MODES, openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-people--';

// Each state, with the text that shows once the screen has read what it draws.
const STATES: ReadonlyMap<string, string> = new Map([
  ['listing', 'mateo.ibarra@correo.example'],
  ['core-unavailable', 'Reintentar'],
  ['person-page', 'RIV25-0918-3a6e'],
  ['role-matrix', 'Carpeta compartida'],
  ['invite', 'Invitar a una persona'],
  ['registered', 'Envíaselo. Lo pega al abrir PACHA por primera vez.'],
  ['open-assignment', 'Ver sus asignaciones'],
  ['revoke', 'Si la recuperas, se registra otra vez con una llave nueva.'],
  ['anonymise', 'No se puede deshacer.'],
  ['delete', 'Borrar a Elisa Cordero'],
  ['own-record', 'Tu registro'],
  ['missing-data', 'Escribe el nombre completo.'],
  ['repeated-name', '¿Es otra persona con el mismo nombre?'],
  ['repeated-account', 'Abrir su registro'],
  ['network-drive', 'Registraste a Gabriel Ramos'],
  ['unsent-media', 'RIV07_R1: 12 archivos'],
  ['backups', 'Quién guarda COPIA-B7'],
  ['kept-backups', 'Anotar quién las guarda'],
  ['exclude', 'Excluir sus respuestas'],
  ['new-specialist', 'Fecha de fin'],
  ['refused', 'La organización quedaría sin un coordinador activo'],
  ['revoked-computer', 'cuenta cuando llegue a la nube'],
  ['anonymised', 'Persona anonimizada'],
  ['network-drive-invite', 'Correo o teléfono'],
  ['expert-invite', 'Carnivora'],
  ['no-species-groups', 'Registra su especialidad después'],
  ['expert-page', 'Registrada: Mammalia y Carnivora.'],
  ['waiting-sign-up', '¿Ya tenía una invitación?'],
  ['waiting-sign-up-joined', 'la invitación se borrará'],
  ['waiting-sign-up-unanswered', 'Responde primero'],
  ['waiting-sign-up-unread', 'PACHA no pudo leer los datos.'],
]);

// The states that the Figma draws, and those of a network drive and of a specialty, which no
// frame draws (D-1117). Each carries a visual baseline at each width.
const BASELINES = [
  'listing',
  'person-page',
  'role-matrix',
  'invite',
  'registered',
  'open-assignment',
  'revoke',
  'anonymise',
  'delete',
  'network-drive-invite',
  'expert-invite',
  'expert-page',
  'waiting-sign-up-joined',
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so dialogs open at once and the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce', timezoneId: 'America/Guayaquil' });

interface Build {
  readonly origin: string;
  readonly storyIds: ReadonlySet<string>;
}

async function open(
  page: Page,
  { origin, storyIds }: Build,
  state: string,
  mode: Mode = 'claro',
): Promise<void> {
  await openStory(page, origin, storyIds, `${STORY}${state}`, mode);
  await expect(page.getByText(STATES.get(state) ?? '').first()).toBeVisible();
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
          Math.ceil(document.querySelector('.people')?.getBoundingClientRect().height ?? 0),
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

for (const mode of MODES) {
  for (const state of STATES.keys()) {
    test(`the ${state} state passes axe in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await open(page, { origin, storyIds }, state, mode);

      const scan = await scanAccessibility(page);

      expect(scan.violations).toEqual([]);
    });
  }
}

test('a coordinator revokes a computer with the keyboard alone', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, { origin, storyIds }, 'listing');
  const name = page.getByRole('button', { name: 'Mateo Ibarra' });
  await tabTo(page, name);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Mateo Ibarra' })).toBeVisible();
  const revoke = page.getByRole('button', {
    name: 'Revocar Computadora sincronizada el 12 nov a las 7:50',
  });
  await tabTo(page, revoke);
  await page.keyboard.press('Enter');
  const confirm = page.getByRole('dialog').getByRole('button', { name: 'Revocar' });
  await tabTo(page, confirm);

  await page.keyboard.press('Enter');

  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByText('Computadora revocada').first()).toBeVisible();
});

test('a coordinator invites an expert with a specialty with the keyboard alone', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, { origin, storyIds }, 'listing');
  await tabTo(page, page.getByRole('button', { name: 'Invitar persona' }));
  await page.keyboard.press('Enter');
  await tabTo(page, page.getByLabel('Nombre completo'));
  await page.keyboard.type('Gabriel Ramos');
  await tabTo(page, page.getByLabel('Correo de su cuenta de almacenamiento'));
  await page.keyboard.type('gabriel@correo.example');
  // A row of chips takes one Tab, and the arrows move along it (D-1106).
  await tabTo(page, page.getByRole('button', { name: 'Anotador', exact: true }));
  await page.keyboard.press('ArrowRight');
  // The row moves the focus a moment after the arrow, so Space waits for it.
  await expect(page.getByRole('button', { name: 'Experto' })).toBeFocused();
  await page.keyboard.press('Space');
  await tabTo(page, page.getByRole('button', { name: 'Aves' }));
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('button', { name: 'Mammalia' })).toBeFocused();
  await page.keyboard.press('Space');
  await expect(page.getByRole('button', { name: 'Mammalia' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await tabTo(page, page.getByRole('button', { name: 'Invitar', exact: true }));

  await page.keyboard.press('Enter');

  await expect(page.getByRole('dialog', { name: 'Registraste a Gabriel Ramos' })).toBeVisible();
});

test('a coordinator changes a specialty with the keyboard alone', async ({
  page,
  origin,
  storyIds,
}) => {
  await open(page, { origin, storyIds }, 'expert-page');
  await tabTo(page, page.getByRole('button', { name: 'Carnivora' }));
  await page.keyboard.press('Space');
  await expect(page.getByRole('button', { name: 'Carnivora' })).toHaveAttribute(
    'aria-pressed',
    'false',
  );
  await tabTo(page, page.getByRole('button', { name: 'Guardar cambios' }));

  await page.keyboard.press('Enter');

  await expect(page.getByText('Cambios guardados').first()).toBeVisible();
});

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`${state} at ${String(width)} px matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, { origin, storyIds }, state);
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${state}-${String(width)}.png`, { fullPage: true });
    });
  }
}

// Frame 249:41882 draws the listing in dark mode. No frame draws the person's page in dark, so
// its picture only guards the dark colours of the page. The answered question holds the keyboard
// focus, and only a dark picture shows a ring that the dark card would hide (D-1106).
for (const state of ['listing', 'person-page', 'waiting-sign-up-joined']) {
  test(`${state} in dark mode matches its baseline`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await open(page, { origin, storyIds }, state, 'oscuro');
    await showWholeContent(page, 1440);

    await expect(page).toHaveScreenshot(`${state}-oscuro-1440.png`, { fullPage: true });
  });
}
