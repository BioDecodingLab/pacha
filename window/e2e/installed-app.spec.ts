/**
 * The smoke journey of the installed PACHA: it starts, its core answers, its window closes into
 * the tray, and «Salir de PACHA» stops the core (S9 of D-1061, D-1060).
 *
 * scripts/installer.sh names the installed program in PACHA_INSTALLED_APP: the AppImage on Linux,
 * PACHA.exe after the silent install on Windows, and the program inside PACHA.app on macOS. The
 * other journeys run without it, so this journey skips there. Without FUSE, as on the node, the
 * AppImage unpacks itself into the journey's own temporary folder.
 */

import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { _electron as electron, expect, type Page, test } from '@playwright/test';

import type { LocalApiReply, PachaBridge } from '../src/shared/bridge.ts';

const installedApp = process.env['PACHA_INSTALLED_APP'] ?? '';

// The core opens its files before it answers, so its first answer may come after the window.
const CORE_START_MS = 60_000;

// Chromium keeps its single-instance socket in the temporary folder, and a socket's path may hold
// at most 107 bytes on Linux and 103 on macOS, so the journey's own folder sits directly under
// /tmp there. Windows names the socket otherwise, and its temporary folder may lie on any drive.
const TEMPORARY_ROOT = process.platform === 'win32' ? tmpdir() : '/tmp';

// An invented person and task: the call passes validation and reaches the Desktop shell's
// service, which finds no such task in the shell's file. A core that lacks a module or a data
// file would answer a server error instead.
const UNKNOWN_TASK = {
  member: '00000000-0000-0000-0000-000000000001',
  task: '00000000-0000-0000-0000-000000000002',
};

function askCore(page: Page): Promise<LocalApiReply> {
  return page.evaluate(
    (body) =>
      (window as unknown as { pacha: PachaBridge }).pacha.request({
        method: 'POST',
        path: '/desktop_shell/get_background_task',
        body,
      }),
    UNKNOWN_TASK,
  );
}

async function expectCoreAnswers(page: Page): Promise<void> {
  await expect
    .poll(async () => (await askCore(page)).outcome, { timeout: CORE_START_MS })
    .toBe('answered');
  // The main process adds the launch key, so the call passes the key and the service answers.
  expect(await askCore(page)).toEqual({
    outcome: 'answered',
    status: 404,
    body: { exception: 'UnknownIdentifier' },
  });
}

test.skip(
  installedApp === '',
  'scripts/installer.sh names the installed program in PACHA_INSTALLED_APP',
);

test('the installed PACHA starts its core, keeps it in the tray and stops it when it quits', async ({}, testInfo) => {
  test.setTimeout(3 * CORE_START_MS);
  const dataFolder = testInfo.outputPath('data');
  const temporary = await mkdtemp(join(TEMPORARY_ROOT, 'pacha-journey-'));
  try {
    const application = await electron.launch({
      executablePath: installedApp,
      env: {
        ...process.env,
        PACHA_DATA_DIR: dataFolder,
        APPIMAGE_EXTRACT_AND_RUN: '1',
        TMPDIR: temporary,
      },
    });

    const page = await application.firstWindow();
    // The main region shows in every layout. Below 1024 px, as on a screen of 1024 by 768 px, the
    // navigation hides behind the menu button (D-402, D-403).
    await expect(page.getByRole('main')).toBeVisible();
    await expectCoreAnswers(page);

    await application.evaluate(({ BrowserWindow }) => {
      BrowserWindow.getAllWindows()[0]?.close();
    });
    await expect
      .poll(() => application.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().length))
      .toBe(0);
    // The tray's «Abrir PACHA» and the Dock's icon on macOS both reopen the window this way.
    const reopened = application.waitForEvent('window');
    await application.evaluate(({ app }) => {
      app.emit('activate');
    });
    await expectCoreAnswers(await reopened);

    await application.close();
  } finally {
    // Windows may hold a file of the closed program for a moment, so the removal retries.
    await rm(temporary, { recursive: true, force: true, maxRetries: 10 });
  }
  const log = await readFile(join(dataFolder, 'core', 'pacha.log'), 'utf8');
  expect(log.match(/Started server process/g)).toHaveLength(1);
  expect(log).toContain('Finished server process');
});
