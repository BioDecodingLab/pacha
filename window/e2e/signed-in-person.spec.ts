/**
 * The journey of the person who uses PACHA: the window reads who she is from a running core,
 * founds an organisation through it, and then acts for her (UC-46, UC-50 V3.1, D-1119).
 *
 * The core is the program of `tests/support/journey_core.py`: the core that task S18 gave its
 * storage, with a network drive in the journey's folder, two notaries that OpenSSL runs and a
 * time server on the loopback address, so the journey reaches no network. Electron starts no
 * core outside an installation, so the journey stands in for the main process's relay: it
 * replaces the handler of the bridge's channel with one that sends each call to the core with
 * the launch key, the part of `LocalApiClient` that the installed journey checks.
 */

import { type ChildProcess, spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import { delimiter, join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

import AxeBuilder from '@axe-core/playwright';
import {
  _electron as electron,
  type ElectronApplication,
  expect,
  type Locator,
  type Page,
  test,
} from '@playwright/test';

import { BridgeChannel } from '../src/shared/bridge.ts';

// WCAG 2.2 at level AA, and every level below it (D-1106).
const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa'];

// The core opens its seven files and starts rclone before it reports its port, and each step of
// the founding writes through rclone to the drive. On the loaded node the whole journey may need
// minutes, so it has more time than the 30 s of playwright.config.ts, as smoke.spec.ts does
// (D-1119). A step still ends the moment its wait holds, and no journey retries.
const JOURNEY_LIMIT_MS = 240_000;
const CORE_START_MS = 120_000;
const FOUNDING_MS = 120_000;
test.describe.configure({ timeout: JOURNEY_LIMIT_MS });

const REPOSITORY = fileURLToPath(new URL('../..', import.meta.url));
const WINDOW = fileURLToPath(new URL('..', import.meta.url));

function onPath(program: string): boolean {
  const suffixes = process.platform === 'win32' ? ['', '.exe'] : [''];
  return (process.env['PATH'] ?? '')
    .split(delimiter)
    .some((folder) => suffixes.some((suffix) => existsSync(join(folder, `${program}${suffix}`))));
}

// The journey needs the three programs that the core's tests need: uv runs the core from the
// source, rclone connects it to the drive and OpenSSL runs the notaries.
test.skip(
  !['uv', 'rclone', 'openssl'].every(onPath),
  'The journey needs uv, rclone and openssl on the PATH to run the core from the source.',
);

interface RunningCore {
  /** The core's address, such as «http://127.0.0.1:50123». */
  readonly origin: string;
  /** Closes the core's input, as the window does when PACHA quits, and waits for its end. */
  stop(): Promise<void>;
}

async function startCore(folder: string, key: string): Promise<RunningCore> {
  const child: ChildProcess = spawn(
    'uv',
    ['run', '--no-sync', 'python', '-m', 'tests.support.journey_core', folder],
    { cwd: REPOSITORY, stdio: ['pipe', 'pipe', 'inherit'] },
  );
  const { stdin, stdout } = child;
  if (stdin === null || stdout === null) {
    throw new Error('The core has no pipes for its key and its port.');
  }
  stdin.write(`${key}\n`);
  const lines = createInterface({ input: stdout });
  const first = await new Promise<string>((resolve, reject) => {
    const timer = setTimeout(() => {
      reject(new Error(`The core reported no port within ${String(CORE_START_MS)} ms.`));
    }, CORE_START_MS);
    lines.once('line', (line) => {
      clearTimeout(timer);
      resolve(line);
    });
    child.once('exit', (code) => {
      clearTimeout(timer);
      reject(new Error(`The core ended with code ${String(code)} before its port.`));
    });
  });
  const reported = JSON.parse(first) as { readonly port: number };
  return {
    origin: `http://127.0.0.1:${String(reported.port)}`,
    stop: async () => {
      lines.close();
      stdin.end();
      if (child.exitCode === null) {
        await new Promise<void>((resolve) => {
          child.once('exit', () => {
            resolve();
          });
        });
      }
    },
  };
}

// Replaces the main process's handler of the bridge's requests with a relay to the running core,
// which sends the launch key on every call, as LocalApiClient does. A page that already asked
// meets «no core» until the next try of the window, which is the state of a core that starts
// after the window.
async function relayToCore(
  application: ElectronApplication,
  origin: string,
  key: string,
): Promise<void> {
  await application.evaluate(
    ({ ipcMain }, relay) => {
      ipcMain.removeHandler(relay.channel);
      ipcMain.handle(
        relay.channel,
        async (_event, call: { method: string; path: string; body?: unknown }) => {
          try {
            const response = await fetch(`${relay.origin}${call.path}`, {
              method: call.method,
              headers: { Authorization: `Bearer ${relay.key}`, 'Content-Type': 'application/json' },
              body: call.body === undefined ? null : JSON.stringify(call.body),
            });
            const text = await response.text();
            return {
              outcome: 'answered',
              status: response.status,
              body: text === '' ? undefined : (JSON.parse(text) as unknown),
            };
          } catch {
            return { outcome: 'core-unavailable' };
          }
        },
      );
    },
    { channel: BridgeChannel.Request, origin, key },
  );
}

async function expectNoViolation(page: Page): Promise<void> {
  // Electron opens no extra page for axe's last step, so axe runs in its legacy mode, inside the
  // window's page itself, as smoke.spec.ts does.
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).setLegacyMode(true).analyze();
  expect(results.violations).toEqual([]);
}

// Presses Tab until the focus reaches the control, as a keyboard user does.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 80; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

// The keyboard reaches a control with Tab and works it with Enter or Space. A radio group moves
// its choice with the arrow keys, so a choice here focuses its radio and presses Space.
async function press(page: Page, control: Locator, key = 'Enter'): Promise<void> {
  await control.focus();
  await expect(control).toBeFocused();
  await page.keyboard.press(key);
}

async function fill(page: Page, field: Locator, text: string): Promise<void> {
  await field.focus();
  await expect(field).toBeFocused();
  await page.keyboard.type(text);
}

// The focus leaves for the page's body, so the next Tab reaches the skip link, the first
// control of the page.
async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

async function foundWithTheKeyboard(page: Page): Promise<void> {
  await page.evaluate(() => {
    window.location.hash = '#/fundar';
  });
  await expect(page.getByRole('heading', { level: 1, name: 'Empieza con PACHA' })).toBeVisible();
  await expectNoViolation(page);

  await press(page, page.getByRole('radio', { name: 'Una unidad de red' }), 'Space');
  await expect(page.getByRole('radio', { name: 'Una unidad de red' })).toBeChecked();
  await press(page, page.getByRole('button', { name: 'Seguir' }));

  await expect(page.getByRole('heading', { name: 'Tu unidad de red' })).toBeFocused();
  await fill(page, page.getByRole('textbox', { name: 'Usuario' }), 'oficina');
  await fill(page, page.getByLabel('Contraseña'), 'clave-inventada');
  await press(page, page.getByRole('button', { name: 'Seguir' }));

  await expect(
    page.getByRole('heading', { name: 'Elige dónde va la carpeta de la organización' }),
  ).toBeFocused();
  await press(page, page.getByRole('radio', { name: /Proyectos/u }), 'Space');
  await expect(page.getByRole('radio', { name: /Proyectos/u })).toBeChecked();
  await press(page, page.getByRole('button', { name: 'Usar este lugar' }));

  await expect(page.getByRole('heading', { name: 'Funda tu organización' })).toBeFocused();
  await fill(page, page.getByRole('textbox', { name: 'Nombre de la organización' }), 'Grupo Nube');
  await fill(page, page.getByRole('textbox', { name: 'Nombre completo' }), 'Marta Salcedo');
  await fill(page, page.getByRole('textbox', { name: 'Tu nombre visible' }), 'Marta');
  await fill(page, page.getByRole('textbox', { name: 'Cómo contactarte' }), 'marta@example.org');
  await press(page, page.getByRole('button', { name: 'Fundar la organización' }));

  await expect(page.getByRole('heading', { name: 'Tu organización está lista' })).toBeFocused({
    timeout: FOUNDING_MS,
  });
  await press(page, page.getByRole('button', { name: 'Ir al inicio' }));
}

test('the window learns the founder from the core and acts for her, with the keyboard alone', async ({}, testInfo) => {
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

    // The core knows nobody on a computer that has founded nothing, so the start screen asks.
    await expect(page.getByText('Falta saber quién eres')).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole('button', { name: /Lo que PACHA está haciendo/u })).toHaveCount(0);

    await foundWithTheKeyboard(page);

    // The founding's end made the window ask again, so her screens open without a restart: the
    // frame's first screen shows, and it no longer asks who she is. She may take no batch, so the
    // core refuses her list, and the screen then moves the focus to its heading for a screen
    // reader (D-1106). The heading already shows while the list loads, so the keyboard starts only
    // once the heading holds the focus: a later move would take the focus from the skip link.
    await expect(
      page.getByRole('heading', { level: 1, name: 'Elige tu próximo lote' }),
    ).toBeVisible();
    await expect(page.getByText('Falta saber quién eres')).toHaveCount(0);
    await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible();
    await expect(
      page.getByRole('heading', { level: 1, name: 'Elige tu próximo lote' }),
    ).toBeFocused();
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
