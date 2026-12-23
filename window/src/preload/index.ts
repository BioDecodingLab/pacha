/**
 * The preload script, which hands every page the bridge to the main process (S9 of D-1061).
 *
 * Context isolation keeps this script's objects apart from the page's, so a page sees only the
 * functions of `window.pacha` and never Electron's IPC itself.
 */

import { contextBridge, ipcRenderer, type IpcRendererEvent, webUtils } from 'electron';

import {
  BridgeChannel,
  type InstallUpdateReply,
  type LocalApiReply,
  type PachaBridge,
} from '../shared/bridge.ts';

const bridge: PachaBridge = {
  request: (call) => ipcRenderer.invoke(BridgeChannel.Request, call) as Promise<LocalApiReply>,
  onCoreMessage: (listener) => {
    const relay = (_event: IpcRendererEvent, message: string): void => {
      listener(message);
    };
    ipcRenderer.on(BridgeChannel.CoreMessage, relay);
    return () => {
      ipcRenderer.removeListener(BridgeChannel.CoreMessage, relay);
    };
  },
  keepAwake: (on) => {
    ipcRenderer.send(BridgeChannel.KeepAwake, on);
  },
  installUpdate: (member) =>
    ipcRenderer.invoke(BridgeChannel.InstallUpdate, member) as Promise<InstallUpdateReply>,
  reportUnsavedWork: (on) => {
    ipcRenderer.send(BridgeChannel.UnsavedWork, on);
  },
  // Only the preload script may ask Electron for a file's path (context isolation).
  pathOfFile: (file) => webUtils.getPathForFile(file),
};

contextBridge.exposeInMainWorld('pacha', bridge);
