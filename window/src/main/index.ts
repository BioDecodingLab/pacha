/**
 * The window's main process: it opens the window, starts the core and answers the bridge.
 *
 * At each start of an installed PACHA, before it opens a window or starts the core for work, it
 * installs the version that the core downloaded and checked, when one waits (D-592). A person
 * may also ask to restart and install at once, and the main process then waits for any exchange
 * and for any page's unsaved work.
 *
 * The pages reach the core only through this process, which alone holds the launch key (S9 of
 * D-1061). An installed PACHA starts its packed core with a new key at each launch, connects the
 * bridge to the core's local API and relays the core's socket to the pages. A development window
 * from `npm run dev` or the journeys starts no core, so every call answers that none is
 * available. Closing the window keeps PACHA in the system tray, where this process watches the
 * background work so that the computer stays awake while heavy work runs (S8 of D-1061), and
 * «Salir de PACHA» stops the core before PACHA ends (D-1060).
 */

import { dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';

import {
  app,
  BrowserWindow,
  dialog,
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
import { ClosedWindowWatch, watchWhileNoWindow } from './closed-window-watch.ts';
import { isConsolePage } from './console-pages.ts';
import { coreSocketUrl } from './core-origin.ts';
import {
  CoreProcess,
  coreEnvironment,
  DATA_FOLDER_VARIABLE,
  installedParts,
  readPublicHalf,
} from './core-process.ts';
import { CoreSocket } from './core-socket.ts';
import { KeepAwake } from './keep-awake.ts';
import { tellingOfTheKey } from './key-dialogs.ts';
import { LaunchKey } from './launch-key.ts';
import { LocalApiClient } from './local-api-client.ts';
import { askReadyUpdate, hasDownloads, runProgram, UPDATES_FOLDER } from './ready-update.ts';
import { TRAY_TOOLTIP, trayIconSide, trayMenu } from './tray.ts';
import { UpdateInstall } from './update-install.ts';
import {
  DiskImageInstaller,
  electronUpdater,
  type InstallerTable,
  installerFor,
  UpdaterInstaller,
} from './update-installers.ts';
import { exchangeRunningFrom, UpdateRestart } from './update-restart.ts';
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
let localApi: LocalApiClient | undefined;
const closedWindowWatch = new ClosedWindowWatch(() => localApi, keepAwake);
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

/** What the core's program and environment are for this launch of an installed PACHA. */
async function coreLaunch(): Promise<{
  readonly parts: ReturnType<typeof installedParts>;
  readonly environment: NodeJS.ProcessEnv;
  readonly updates: string;
}> {
  const parts = installedParts(process.resourcesPath, process.platform);
  const dataFolder = join(app.getPath('userData'), CORE_FOLDER);
  const environment = coreEnvironment(process.env, {
    dataFolder,
    // The installer stamps the tag's version into the window's package, and Electron reports it.
    version: app.getVersion(),
    rclone: parts.rclone,
    releasePublicHalf: await readPublicHalf(parts.releaseKey),
  });
  return { parts, environment, updates: join(dataFolder, UPDATES_FOLDER) };
}

async function startCore(): Promise<void> {
  const { parts, environment } = await coreLaunch();
  const key = LaunchKey.create();
  const started = await tellingOfTheKey(
    CoreProcess.start(parts.core, key, environment),
    (message) => dialog.showMessageBox(message),
  );
  core = started;
  localApi = new LocalApiClient(started.origin, key);
  bridgeHost.connect(localApi);
  coreSocket = new CoreSocket(coreSocketUrl(started.origin, CHANGES_PATH), key, {
    message: relay,
    closed: () => undefined,
  });
  started.onExit(() => {
    // A core that ended on its own runs no work, so the watch must not hold the computer awake
    // for the last answer it gave.
    bridgeHost.connect(undefined);
    localApi = undefined;
  });
}

async function stopCore(running: CoreProcess): Promise<void> {
  coreSocket?.close();
  bridgeHost.connect(undefined);
  localApi = undefined;
  await running.stop();
  core = undefined;
}

// An installer that frees the single-instance lock lets the new version start while this process
// still quits; the new one would otherwise find the lock held and end at once (D-592).
function releaseLock(): void {
  app.releaseSingleInstanceLock();
}

// An install that did not start leaves this process running, so it takes the lock back; without it
// a second launch would start a second core on the same files (D-1057, D-592).
function retakeLock(): void {
  if (!app.requestSingleInstanceLock()) {
    // Another launch took the lock in the instant that it was free, and its PACHA owns the data
    // folder now, so this one ends.
    app.quit();
  }
}

// The installed app is the folder `PACHA.app` that holds `Contents/MacOS/PACHA`.
function macBundle(): string {
  return dirname(dirname(dirname(app.getPath('exe'))));
}

function updaterInstaller(): UpdaterInstaller {
  return new UpdaterInstaller({
    updater: electronUpdater(),
    beforeQuit: releaseLock,
    afterFailedInstall: retakeLock,
  });
}

// electron-updater installs on Linux and Windows; macOS has an installer of PACHA's own, since
// electron-updater there needs a signed app that PACHA's ad hoc signature is not (C47 of D-1075).
const installers: InstallerTable = {
  linux: updaterInstaller,
  win32: updaterInstaller,
  darwin: () =>
    new DiskImageInstaller({
      run: runProgram,
      bundle: macBundle(),
      relaunch: () => {
        app.relaunch();
        app.exit(0);
      },
    }),
};

const updateInstall = new UpdateInstall({
  ask: async () => {
    const { parts, environment, updates } = await coreLaunch();
    return (await hasDownloads(updates)) ? askReadyUpdate(parts.core, environment) : undefined;
  },
  // A system without an installer fails when it tries, and PACHA goes on as it is.
  installer: {
    install: (update) => {
      const installer = installerFor(installers, process.platform);
      if (installer === undefined) {
        return Promise.reject(new Error(`PACHA has no installer for ${process.platform}.`));
      }
      return installer.install(update);
    },
  },
  stopCore: async () => {
    if (core !== undefined) {
      await stopCore(core);
    }
  },
  startCore,
});

const updateRestart = new UpdateRestart(appPages, updateInstall, async (member) => {
  if (localApi === undefined) {
    return undefined;
  }
  return exchangeRunningFrom(
    await localApi.send({
      method: 'POST',
      path: '/desktop_shell/list_background_tasks',
      body: { member },
    }),
  );
});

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

  // Closing the last window keeps PACHA working in the tray (D-1060). No page then reports heavy
  // work, so the main process watches it (S8 of D-1061).
  watchWhileNoWindow(app, closedWindowWatch);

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
    ipcMain.on(BridgeChannel.UnsavedWork, (event, on: unknown) => {
      updateRestart.reportUnsavedWork(event.senderFrame?.url, on);
    });
    ipcMain.handle(BridgeChannel.InstallUpdate, (event, member: unknown) =>
      updateRestart.answer(event.senderFrame?.url, member),
    );
    // A version that the core downloaded and checked installs before PACHA opens anything. The
    // install ends this process, and a new PACHA starts in its place (D-592).
    if (app.isPackaged && (await updateInstall.atStart())) {
      return;
    }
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
