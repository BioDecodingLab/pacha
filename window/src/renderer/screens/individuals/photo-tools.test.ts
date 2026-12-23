import { afterEach, describe, expect, it, vi } from 'vitest';

import { WINDOW_PHOTO_TOOLS } from './photo-tools.ts';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('the tools of the running window', () => {
  it('lets a file go once Chromium decodes it, and keeps none of its bitmap', async () => {
    const close = vi.fn();
    vi.stubGlobal('createImageBitmap', () => Promise.resolve({ close }));

    await expect(WINDOW_PHOTO_TOOLS.decodes(new File(['x'], 'a.jpg'))).resolves.toBe(true);
    expect(close).toHaveBeenCalledOnce();
  });

  it('refuses a file that Chromium cannot decode (E5)', async () => {
    vi.stubGlobal('createImageBitmap', () => Promise.reject(new Error('not an image')));

    await expect(WINDOW_PHOTO_TOOLS.decodes(new File(['x'], 'a.jpg'))).resolves.toBe(false);
  });
});
