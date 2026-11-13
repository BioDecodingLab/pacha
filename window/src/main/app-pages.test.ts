import { describe, expect, it } from 'vitest';

import { AppPages } from './app-pages.ts';

describe('AppPages for a built PACHA', () => {
  const pages = new AppPages('file:///opt/pacha/resources/out/renderer/index.html');

  it('accepts the entry page, with or without a fragment', () => {
    expect(pages.contains('file:///opt/pacha/resources/out/renderer/index.html')).toBe(true);
    expect(pages.contains('file:///opt/pacha/resources/out/renderer/index.html#contenido')).toBe(
      true,
    );
  });

  it.each([
    'file:///etc/passwd',
    'file:///opt/pacha/resources/out/renderer/other.html',
    'https://example.org/',
    'http://127.0.0.1:5173/',
    'not an address',
  ])('refuses %s', (address) => {
    expect(pages.contains(address)).toBe(false);
  });
});

describe('AppPages during development', () => {
  const pages = new AppPages('http://localhost:5173/');

  it('accepts every page of the development server', () => {
    expect(pages.contains('http://localhost:5173/src/renderer/index.html')).toBe(true);
  });

  it.each(['http://localhost:5174/', 'https://localhost:5173/', 'file:///tmp/index.html'])(
    'refuses %s, which another server or a file serves',
    (address) => {
      expect(pages.contains(address)).toBe(false);
    },
  );
});
