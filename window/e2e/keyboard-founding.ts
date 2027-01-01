/**
 * What the journeys over a running core share: they start the core from the source and found an
 * organisation through the window, with the pointer or with the keyboard alone (D-1106, D-1119).
 */

import { type ChildProcess, spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

import { expect, type Locator, type Page } from '@playwright/test';

import { type Hands } from './hands.ts';
import { expectNoViolation } from './running-core.ts';

// The core opens its files and starts rclone before it reports its port, which can take minutes
// on the loaded node (D-1119).
const CORE_START_MS = 120_000;
// The founding writes through rclone to the drive and asks two notaries for stamps (D-1119).
const FOUNDING_MS = 120_000;
/**
 * The wait for a screen that the running core feeds. It appears only after the window has loaded
 * and the core has answered, which on the loaded node takes longer than the 5 s that `expect`
 * waits (D-1119).
 */
export const CORE_READY_MS = 30_000;

/** The repository's folder, where the journeys run the core from the source. */
export const REPOSITORY = fileURLToPath(new URL('../..', import.meta.url));

export interface RunningCore {
  /** The core's address, such as «http://127.0.0.1:50123». */
  readonly origin: string;
  /** Closes the core's input, as the window does when PACHA quits, and waits for its end. */
  stop(): Promise<void>;
}

/**
 * Starts the core of `tests/support/journey_core.py` from the source and hands it the launch key.
 *
 * @param folder - The folder that holds the core's data and its drive.
 * @param key - The launch key, which every call to the core carries (S9 of D-1061).
 * @returns The core, once it has reported its port.
 * @throws Error when the core ends, or says nothing for `CORE_START_MS`, before it reports.
 */
export async function startCore(folder: string, key: string): Promise<RunningCore> {
  const child: ChildProcess = spawn(
    'uv',
    ['run', '--no-sync', 'python', '-m', 'tests.support.journey_core', folder],
    {
      cwd: REPOSITORY,
      stdio: ['pipe', 'pipe', 'inherit'],
    },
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

/**
 * Presses Tab until the focus reaches the control, as a keyboard user does (D-1106).
 *
 * @param page - The window's page.
 * @param control - The control that the focus must reach.
 */
export async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 80; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

/**
 * Focuses a control and works it with a key. A radio group moves its choice with the arrow keys,
 * so a choice here focuses its radio and presses Space (D-1106).
 *
 * @param page - The window's page.
 * @param control - The control to work.
 * @param key - The key that works it.
 */
export async function press(page: Page, control: Locator, key = 'Enter'): Promise<void> {
  await control.focus();
  await expect(control).toBeFocused();
  await page.keyboard.press(key);
}

/**
 * Focuses a field and types a text into it (D-1106).
 *
 * @param page - The window's page.
 * @param field - The field.
 * @param text - What to type.
 */
export async function fill(page: Page, field: Locator, text: string): Promise<void> {
  await field.focus();
  await expect(field).toBeFocused();
  await page.keyboard.type(text);
}

/**
 * Moves the focus to the page's body, so the next Tab reaches the skip link, the first control
 * of the page (D-1106).
 *
 * @param page - The window's page.
 */
export async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

/** A screen of the founding, by the part of its picture's name that a journey may use. */
export type FoundingScreen = 'welcome' | 'drive' | 'place' | 'details' | 'done';

/**
 * Founds an organisation on a network drive and opens the start screen (UC-46).
 *
 * @param page - The window's page, which shows PACHA on a computer that has founded nothing.
 * @param hands - How the founder works the controls.
 * @param check - What the journey checks on each screen before she fills it; by default the scan
 *   with axe (D-1106).
 */
export async function foundThroughTheWindow(
  page: Page,
  hands: Hands,
  check: (screen: FoundingScreen) => Promise<void> = () => expectNoViolation(page),
): Promise<void> {
  await page.evaluate(() => {
    window.location.hash = '#/fundar';
  });
  await expect(page.getByRole('heading', { level: 1, name: 'Empieza con PACHA' })).toBeVisible();
  await check('welcome');

  const drive = page.getByRole('radio', { name: 'Una unidad de red' });
  await hands.choose(drive);
  await expect(drive).toBeChecked();
  await hands.press(page.getByRole('button', { name: 'Seguir' }));

  await expect(page.getByRole('heading', { name: 'Tu unidad de red' })).toBeFocused();
  await check('drive');
  await hands.fill(page.getByRole('textbox', { name: 'Usuario' }), 'oficina');
  await hands.fill(page.getByLabel('Contraseña'), 'clave-inventada');
  await hands.press(page.getByRole('button', { name: 'Seguir' }));

  await expect(
    page.getByRole('heading', { name: 'Elige dónde va la carpeta de la organización' }),
  ).toBeFocused();
  await check('place');
  const place = page.getByRole('radio', { name: /Proyectos/u });
  await hands.choose(place);
  await expect(place).toBeChecked();
  await hands.press(page.getByRole('button', { name: 'Usar este lugar' }));

  await expect(page.getByRole('heading', { name: 'Funda tu organización' })).toBeFocused();
  await check('details');
  await hands.fill(page.getByRole('textbox', { name: 'Nombre de la organización' }), 'Grupo Nube');
  await hands.fill(page.getByRole('textbox', { name: 'Nombre completo' }), 'Marta Salcedo');
  await hands.fill(page.getByRole('textbox', { name: 'Tu nombre visible' }), 'Marta');
  await hands.fill(page.getByRole('textbox', { name: 'Cómo contactarte' }), 'marta@example.org');
  await hands.press(page.getByRole('button', { name: 'Fundar la organización' }));

  await expect(page.getByRole('heading', { name: 'Tu organización está lista' })).toBeFocused({
    timeout: FOUNDING_MS,
  });
  await check('done');
  await hands.press(page.getByRole('button', { name: 'Ir al inicio' }));
}

/**
 * Founds an organisation on a network drive, with the keyboard alone, and opens the start screen
 * (UC-46, D-1106). A radio takes the focus by script and Space chooses it, since the arrow keys
 * move a radio group's choice.
 *
 * @param page - The window's page, which shows PACHA on a computer that has founded nothing.
 */
export async function foundWithTheKeyboard(page: Page): Promise<void> {
  await foundThroughTheWindow(page, {
    press: (control) => press(page, control),
    choose: (control) => press(page, control, 'Space'),
    fill: (field, text) => fill(page, field, text),
  });
}
