import type { MenuItem, MenuItemConstructorOptions } from 'electron';
import { describe, expect, it, vi } from 'vitest';

import { TrayLabel, trayIconSide, trayMenu } from './tray.ts';

function click(item: MenuItemConstructorOptions | undefined): void {
  // Electron hands each click the item, the window and the keyboard's state; the menu reads none.
  item?.click?.({} as MenuItem, undefined, {});
}

describe('trayMenu', () => {
  it('opens the window, then keeps «Salir de PACHA» apart, last, behind a separator', () => {
    const items = trayMenu({ open: vi.fn(), quit: vi.fn() });

    expect(items.map((item) => item.label ?? item.type)).toEqual([
      TrayLabel.Open,
      'separator',
      TrayLabel.Quit,
    ]);
    expect(TrayLabel).toEqual({ Open: 'Abrir PACHA', Quit: 'Salir de PACHA' });
  });

  it('runs each action from its own item only', () => {
    const open = vi.fn();
    const quit = vi.fn();
    const [openItem, , quitItem] = trayMenu({ open, quit });

    click(openItem);
    expect(open).toHaveBeenCalledOnce();
    expect(quit).not.toHaveBeenCalled();

    click(quitItem);
    expect(quit).toHaveBeenCalledOnce();
    expect(open).toHaveBeenCalledOnce();
  });
});

describe('trayIconSide', () => {
  it('draws 16 px in the macOS menu bar and 32 px for the trays of Windows and Linux', () => {
    expect(trayIconSide('darwin')).toBe(16);
    expect(trayIconSide('win32')).toBe(32);
    expect(trayIconSide('linux')).toBe(32);
  });
});
