/**
 * The journey of work that a restart cut: PACHA starts again over an unfinished import and shows
 * it interrupted (UC-50 V3.1, D-577, D-1119).
 *
 * The person founds an organisation, PACHA quits, and `tests/support/interrupted_import.py` lists
 * an import as running in the stopped core's file. The next core and window then open over it.
 */

import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { _electron as electron, expect, type Page, test } from '@playwright/test';

import {
  CORE_READY_MS,
  foundWithTheKeyboard,
  REPOSITORY,
  type RunningCore,
  startAtTheTop,
  startCore,
  tabTo,
} from './keyboard-founding.ts';
import {
  CORE_CAN_RUN,
  expectNoUnknownFailure,
  expectNoViolation,
  relayToCore,
} from './running-core.ts';

// The journey starts the core and the window twice and founds an organisation through rclone and
// two notaries, so on the loaded node it needs more than the 30 s of playwright.config.ts and
// more than the journey of signed-in-person.spec.ts, which starts once (D-1119).
const JOURNEY_LIMIT_MS = 360_000;
test.describe.configure({ timeout: JOURNEY_LIMIT_MS });

const WINDOW = fileURLToPath(new URL('..', import.meta.url));

test.skip(
  !CORE_CAN_RUN,
  'The journey needs uv, rclone and openssl on the PATH to run the core from the source.',
);

// One opening of PACHA: its core and its window, which both end after the steps.
async function openPacha<Result>(
  world: string,
  key: string,
  steps: (page: Page, core: RunningCore) => Promise<Result>,
): Promise<Result> {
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
    const result = await steps(page, core);
    await expectNoUnknownFailure(application);
    return result;
  } finally {
    await application.close();
    await core.stop();
  }
}

async function signedInPerson(core: RunningCore, key: string): Promise<string> {
  const response = await fetch(`${core.origin}/synchronisation/get_signed_in_person`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
    body: '{}',
  });
  const { person } = (await response.json()) as { readonly person: string };
  return person;
}

test('an import that a restart cut shows as interrupted, with the keyboard alone', async ({}, testInfo) => {
  const world = testInfo.outputPath('world');
  await mkdir(world, { recursive: true });
  const key = randomBytes(32).toString('base64url');

  const person = await openPacha(world, key, async (page, core) => {
    // A computer that knows nobody opens the sign-up first.
    await expect(
      page.getByRole('heading', {
        level: 1,
        name: 'Entra con la cuenta a la que llegó la invitación',
      }),
    ).toBeVisible({ timeout: CORE_READY_MS });
    await foundWithTheKeyboard(page);
    await expect(page.getByRole('heading', { level: 1, name: 'Hola, Marta' })).toBeVisible({
      timeout: CORE_READY_MS,
    });
    return await signedInPerson(core, key);
  });
  execFileSync(
    'uv',
    [
      'run',
      '--no-sync',
      'python',
      '-m',
      'tests.support.interrupted_import',
      join(world, 'core'),
      person,
    ],
    { cwd: REPOSITORY, stdio: 'inherit' },
  );

  await openPacha(world, key, async (page) => {
    // The pill shows once PACHA knows the person, has checked the disk and recovered her work.
    const pill = page.getByRole('button', { name: /Lo que PACHA está haciendo/u });
    await expect(pill).toBeVisible({ timeout: CORE_READY_MS });
    await expect(page.getByRole('heading', { level: 1, name: 'Hola, Marta' })).toBeVisible({
      timeout: CORE_READY_MS,
    });
    await page.bringToFront();
    await startAtTheTop(page);
    await tabTo(page, pill);
    await page.keyboard.press('Enter');

    const dialog = page.getByRole('dialog', { name: 'Lo que PACHA está haciendo' });
    const imported = dialog.getByRole('listitem').filter({ hasText: 'Importación de una tarjeta' });
    await expect(imported).toContainText('Interrumpida');
    await expect(imported.getByRole('button', { name: /^Reintentar: /u })).toBeVisible();
    await expectNoViolation(page);
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await expect(pill).toBeFocused();
  });
});
