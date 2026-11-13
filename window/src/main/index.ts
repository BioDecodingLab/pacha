/**
 * The window's main process: it opens the window and answers the bridge.
 *
 * The pages reach the core only through this process, which alone will hold the launch key (S9
 * of D-1061). No core starts here yet: the task that packs the core makes the key with
 * `LaunchKey.create`, starts the core with it, learns its port and connects a LocalApiClient to
 * the bridge host. Until then every call answers that no core is available.
 */

import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

import { app, BrowserWindow, ipcMain, nativeTheme, screen, session } from 'electron';

import { BridgeChannel } from '../shared/bridge.ts';
import { AppPages } from './app-pages.ts';
import { BridgeHost } from './bridge-host.ts';
import { initialWindowSize, windowOptions } from './window-options.ts';

// Each end-to-end journey runs PACHA in a data folder of its own, so parallel journeys never
// share files (D-1119). The variable is unset in an installed PACHA.
const dataFolder = process.env['PACHA_DATA_DIR'];
if (dataFolder !== undefined && dataFolder !== '') {
  app.setPath('userData', dataFolder);
}

// electron-vite gives the development server's address; a built PACHA loads its own file.
const developmentUrl = process.env['ELECTRON_RENDERER_URL'];
const entryFile = join(import.meta.dirname, '../renderer/index.html');
const appPages = new AppPages(developmentUrl ?? pathToFileURL(entryFile).href);
const bridgeHost = new BridgeHost(appPages);

async function openWindow(): Promise<void> {
  const size = initialWindowSize(screen.getPrimaryDisplay().workAreaSize);
  const preload = join(import.meta.dirname, '../preload/index.cjs');
  const window = new BrowserWindow(windowOptions(preload, size, nativeTheme.shouldUseDarkColors));
  window.once('ready-to-show', () => {
    window.show();
  });
  await (developmentUrl === undefined
    ? window.loadFile(entryFile)
    : window.loadURL(developmentUrl));
}

app.on('web-contents-created', (_event, contents) => {
  // A page may open no other window and leave for no other address, so no foreign page ever
  // runs with the bridge.
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
  contents.on('will-navigate', (event, address) => {
    if (!appPages.contains(address)) {
      event.preventDefault();
    }
  });
});

// Until the tray of D-1060 arrives with the task that packs PACHA, closing the last window quits.
app.on('window-all-closed', () => {
  app.quit();
});

void app.whenReady().then(async () => {
  // The window needs no camera, microphone, location or notification permission from Chromium.
  session.defaultSession.setPermissionRequestHandler((_contents, _permission, decide) => {
    decide(false);
  });
  ipcMain.handle(BridgeChannel.Request, (event, call: unknown) =>
    bridgeHost.answer(event.senderFrame?.url, call),
  );
  await openWindow();
});
