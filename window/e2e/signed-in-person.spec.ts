/**
 * The journey of the person who uses PACHA: the window reads from a running core that it knows
 * nobody, opens the sign-up, founds an organisation from it, and then acts for the founder
 * (UC-44 V3, UC-46, UC-50 V3.1, D-1119).
 *
 * The core is the program of `tests/support/journey_core.py`: the core that task S18 gave its
 * storage, with a network drive in the journey's folder, two notaries that OpenSSL runs and a
 * time server on the loopback address, so the journey reaches no network. Electron starts no
 * core outside an installation, so the journey stands in for the main process's relay: it
 * replaces the handler of the bridge's channel with one that sends each call to the core with
 * the launch key, the part of `LocalApiClient` that the installed journey checks.
 */

import { randomBytes } from 'node:crypto';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { _electron as electron, expect, test } from '@playwright/test';

import {
  CORE_READY_MS,
  foundWithTheKeyboard,
  press,
  startAtTheTop,
  startCore,
  tabTo,
} from './keyboard-founding.ts';
import { CORE_CAN_RUN, expectNoViolation, relayToCore } from './running-core.ts';

// The core opens its seven files and starts rclone before it reports its port, and each step of
// the founding writes through rclone to the drive. On the loaded node the whole journey may need
// minutes, so it has more time than the 30 s of playwright.config.ts, as smoke.spec.ts does
// (D-1119). A step still ends the moment its wait holds, and no journey retries.
const JOURNEY_LIMIT_MS = 240_000;
test.describe.configure({ timeout: JOURNEY_LIMIT_MS });

const WINDOW = fileURLToPath(new URL('..', import.meta.url));

// The journey needs the three programs that the core's tests need: uv runs the core from the
// source, rclone connects it to the drive and OpenSSL runs the notaries.
test.skip(
  !CORE_CAN_RUN,
  'The journey needs uv, rclone and openssl on the PATH to run the core from the source.',
);

test('a computer that knows nobody founds from the first screen, with the keyboard alone', async ({}, testInfo) => {
  const world = testInfo.outputPath('world');
  await mkdir(world, { recursive: true });
  const key = randomBytes(32).toString('base64url');
  const core = await startCore(world, key);
  const application = await electron.launch({
    args: ['.'],
    cwd: WINDOW,
    env: { ...process.env, PACHA_DATA_DIR: join(world, 'window') },
  });
  try {
    const page = await application.firstWindow();
    await page.setViewportSize({ width: 1440, height: 900 });
    await relayToCore(application, core.origin, key);

    // The core knows nobody on a computer that has founded nothing, so the sign-up is the first
    // screen. It offers the founding once she asks to sign in with no join code (UC-44 V3).
    await expect(
      page.getByRole('heading', {
        level: 1,
        name: 'Entra con la cuenta a la que llegó la invitación',
      }),
    ).toBeVisible({ timeout: CORE_READY_MS });
    await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toHaveCount(0);
    await expectNoViolation(page);
    await page.bringToFront();
    const signIn = page.getByRole('button', { name: /^Entrar con/u });
    await press(page, signIn);
    const found = page.getByRole('button', { name: 'Fundar una organización' });
    await expect(found).toBeVisible();
    await startAtTheTop(page);
    await tabTo(page, found);
    await page.keyboard.press('Enter');
    await expect(page.getByRole('heading', { level: 1, name: 'Empieza con PACHA' })).toBeVisible();

    await foundWithTheKeyboard(page);

    // The founding's end made the window ask again, so her screens open without a restart: the
    // home shows, and it no longer asks who is at the computer. The core counts the stages of a
    // coordinator's work by identifier, and the strip writes them in Spanish. The keyboard starts
    // only once the strip shows, because until then the home is still reading and its content may
    // move.
    await expect(page.getByRole('heading', { level: 1, name: 'Hola, Marta' })).toBeVisible({
      timeout: CORE_READY_MS,
    });
    await expect(
      page.getByRole('list', { name: 'Trabajo por etapa' }).getByText('Lotes abiertos'),
    ).toBeVisible();
    await expect(page.getByText('Falta saber quién eres')).toHaveCount(0);
    // The founder's card ends the sidebar, and a founder coordinates.
    const navigation = page.getByRole('navigation', { name: 'Navegación principal' });
    await expect(navigation.getByText('Marta', { exact: true })).toBeVisible();
    await expect(navigation.getByText('Coordinadora')).toBeVisible();
    await expectNoViolation(page);
    // Parallel journeys share one display, so the window takes the focus of the system first.
    await page.bringToFront();
    await startAtTheTop(page);
    await page.keyboard.press('Tab');
    await expect(page.getByRole('link', { name: 'Saltar al contenido' })).toBeFocused();
    const importEntry = page.getByRole('button', { name: 'Tarjetas y medios' });
    await tabTo(page, importEntry);
    await page.keyboard.press('Enter');
    await expect(page.getByRole('heading', { level: 1, name: 'Tarjetas y medios' })).toBeVisible();
    await expect(
      page.getByRole('list', { name: 'Pasos de la importación' }).getByText('Elegir la tarjeta'),
    ).toBeVisible();
    await expect(page.getByText('Falta saber quién eres')).toHaveCount(0);

    // The pill sits before the bell, and the keyboard opens its dialog and closes it again.
    const pill = page.getByRole('button', { name: /Lo que PACHA está haciendo/u });
    await expect(pill).toBeVisible();
    const bell = page.getByRole('link', { name: 'Avisos' });
    const beside = await pill.evaluate(
      (element, other) => element.nextElementSibling === other,
      await bell.elementHandle(),
    );
    expect(beside).toBe(true);
    await expectNoViolation(page);
    await tabTo(page, pill);
    await page.keyboard.press('Enter');
    await expect(page.getByRole('dialog', { name: 'Lo que PACHA está haciendo' })).toBeVisible();
    await expectNoViolation(page);
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await expect(pill).toBeFocused();
  } finally {
    await application.close();
    await core.stop();
  }
});
