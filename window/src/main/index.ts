/**
 * The window's main process: it opens the window, starts the core and answers the bridge.
 *
 * The pages reach the core only through this process, which alone holds the launch key (S9 of
 * D-1061). An installed PACHA starts its packed core with a new key at each launch, connects the
 * bridge to the core's local API and relays the core's socket to the pages. A development window
 * from `npm run dev` or the journeys starts no core, so every call answers that none is
 * available. Closing the window keeps PACHA in the system tray, and «Salir de PACHA» stops the
 * core before PACHA ends (D-1060).
 */

import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

import {
  app,
  BrowserWindow,
  ipcMain,
  Menu,
  nativeImage,
  nativeTheme,
  powerSaveBlocker,
  screen,
  session,
  shell,
  Tray,
} from 'electron';

import markFile from '../renderer/assets/pacha-mark.png?asset';
import { BridgeChannel } from '../shared/bridge.ts';
import { AppPages } from './app-pages.ts';
import { BridgeHost } from './bridge-host.ts';
import { isConsolePage } from './console-pages.ts';
import { coreSocketUrl } from './core-origin.ts';
import {
  CoreProcess,
  coreEnvironment,
  DATA_FOLDER_VARIABLE,
  installedParts,
} from './core-process.ts';
import { CoreSocket } from './core-socket.ts';
import { KeepAwake } from './keep-awake.ts';
import { LaunchKey } from './launch-key.ts';
import { LocalApiClient } from './local-api-client.ts';
import { TRAY_TOOLTIP, trayIconSide, trayMenu } from './tray.ts';
import { initialWindowSize, windowOptions } from './window-options.ts';

// Each end-to-end journey runs PACHA in a data folder of its own, so parallel journeys never
// share files (D-1119). The variable is unset in an installed PACHA.
const dataFolder = process.env[DATA_FOLDER_VARIABLE];
if (dataFolder !== undefined && dataFolder !== '') {
  app.setPath('userData', dataFolder);
}

// The core keeps its files in a folder of their own, apart from Chromium's caches.
const CORE_FOLDER = 'core';
// The socket on which the core pushes the Desktop shell's changes, as CHANGES_PATH in
// `pacha.local_api.changes` names it (D-1059).
const CHANGES_PATH = '/changes';

// electron-vite gives the development server's address; a built PACHA loads its own file.
const developmentUrl = process.env.ELECTRON_RENDERER_URL;
const entryFile = join(import.meta.dirname, '../renderer/index.html');
const appPages = new AppPages(developmentUrl ?? pathToFileURL(entryFile).href);
const bridgeHost = new BridgeHost(appPages);
const keepAwake = new KeepAwake(appPages, powerSaveBlocker);

let core: CoreProcess | undefined;
let coreSocket: CoreSocket | undefined;
let stopping: Promise<void> | undefined;
// The tray icon lives as long as PACHA; without this reference, the collector would remove it.
let tray: Tray | undefined;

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

function showWindow(): void {
  const [window] = BrowserWindow.getAllWindows();
  if (window === undefined) {
    void openWindow();
    return;
  }
  if (window.isMinimized()) {
    window.restore();
  }
  window.show();
  window.focus();
}

function relay(message: string): void {
  for (const window of BrowserWindow.getAllWindows()) {
    window.webContents.send(BridgeChannel.CoreMessage, message);
  }
}

async function startCore(): Promise<void> {
  const parts = installedParts(process.resourcesPath, process.platform);
  const key = LaunchKey.create();
  // The installer stamps the tag's version into the window's package, and Electron reports it.
  const started = await CoreProcess.start(
    parts.core,
    key,
    coreEnvironment(process.env, {
      dataFolder: join(app.getPath('userData'), CORE_FOLDER),
      version: app.getVersion(),
      rclone: parts.rclone,
    }),
  );
  core = started;
  bridgeHost.connect(new LocalApiClient(started.origin, key));
  coreSocket = new CoreSocket(coreSocketUrl(started.origin, CHANGES_PATH), key, {
    message: relay,
    closed: () => undefined,
  });
  started.onExit(() => {
    bridgeHost.connect(undefined);
  });
}

async function stopCore(running: CoreProcess): Promise<void> {
  coreSocket?.close();
  bridgeHost.connect(undefined);
  await running.stop();
  core = undefined;
}

function showTray(): void {
  const side = trayIconSide(process.platform);
  tray = new Tray(nativeImage.createFromPath(markFile).resize({ width: side, height: side }));
  tray.setToolTip(TRAY_TOOLTIP);
  tray.setContextMenu(
    Menu.buildFromTemplate(
      trayMenu({
        open: showWindow,
        quit: () => {
          app.quit();
        },
      }),
    ),
  );
}

// One PACHA runs per data folder, since only one core may write the modules' files (D-1057).
// A second launch hands over to the first, which shows its window, and ends.
if (app.requestSingleInstanceLock()) {
  app.on('second-instance', showWindow);
  // macOS reopens a program's window when its icon in the Dock is clicked.
  app.on('activate', showWindow);

  app.on('web-contents-created', (_event, contents) => {
    // A page may open no other window and leave for no other address, so no foreign page ever
    // runs with the bridge. A page of a storage console, which the founding guide links, opens
    // in the system's browser instead (UC-46 main.1, D-772).
    contents.setWindowOpenHandler(({ url }) => {
      if (isConsolePage(url)) {
        void shell.openExternal(url);
      }
      return { action: 'deny' };
    });
    contents.on('will-navigate', (event, address) => {
      if (!appPages.contains(address)) {
        event.preventDefault();
      }
    });
  });

  // Closing the last window keeps PACHA working in the tray (D-1060). Without this listener,
  // Electron would quit.
  app.on('window-all-closed', () => undefined);

  // PACHA ends only after the core has closed its files. The first quit waits for the core's
  // stop, and the quit that follows finds no core left.
  app.on('before-quit', (event) => {
    if (core === undefined) {
      return;
    }
    event.preventDefault();
    stopping ??= stopCore(core).finally(() => {
      app.quit();
    });
  });

  void app.whenReady().then(async () => {
    // The window needs no camera, microphone, location or notification permission.
    session.defaultSession.setPermissionRequestHandler((_contents, _permission, decide) => {
      decide(false);
    });
    ipcMain.handle(BridgeChannel.Request, (event, call: unknown) =>
      bridgeHost.answer(event.senderFrame?.url, call),
    );
    ipcMain.on(BridgeChannel.KeepAwake, (event, on: unknown) => {
      keepAwake.report(event.senderFrame?.url, on);
    });
    showTray();
    if (app.isPackaged) {
      // The window opens while the core starts; until then each call answers that no core is
      // available. A failed start leaves the bridge in that state, and its reason, which holds
      // no key, goes to the main process's error output.
      startCore().catch((error: unknown) => {
        process.stderr.write(`${String(error)}\n`);
      });
    }
    await openWindow();
  });
} else {
  app.quit();
}
