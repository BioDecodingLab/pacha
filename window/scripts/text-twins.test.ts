/** The plugin in a small project of its own, which Vite serves to this process as to a page. */

import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { createServer, type ViteDevServer } from 'vite';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import storybook from '../.storybook/main.ts';
import windowSettings from '../electron.vite.config.ts';
import { textTwins } from './text-twins.ts';

let folder: string;
let server: ViteDevServer;

beforeEach(async () => {
  folder = mkdtempSync(join(tmpdir(), 'pacha-text-twins-'));
  server = await createServer({
    root: folder,
    configFile: false,
    logLevel: 'silent',
    appType: 'custom',
    server: { middlewareMode: true, watch: null, ws: false },
    plugins: [textTwins()],
  });
});

afterEach(async () => {
  await server.close();
  rmSync(folder, { recursive: true });
  vi.unstubAllGlobals();
});

function write(files: Readonly<Record<string, string>>): void {
  Object.entries(files).forEach(([name, source]) => {
    writeFileSync(join(folder, name), source);
  });
}

// The page whose address asks for a language, as far as language.ts reads it.
function openPage(search: string): void {
  vi.stubGlobal('document', { location: { search }, documentElement: { lang: '' } });
}

const load = (name: string): Promise<Record<string, unknown>> =>
  server.ssrLoadModule(join(folder, name));

const SCREEN = "import { HOME } from './texts.ts';\nexport const shown = HOME;\n";
const PAIR = {
  'screen.ts': SCREEN,
  'texts.ts': "export const HOME: string = 'Inicio';\n",
  'texts.en.ts': "export const HOME: string = 'Home';\n",
};

describe('textTwins', () => {
  it.each([
    ['?language=en', 'Home'],
    ['', 'Inicio'],
  ])('shows a file with a twin on the page «%s» as «%s»', async (search, expected) => {
    openPage(search);
    write(PAIR);

    const screen = await load('screen.ts');

    expect(screen['shown']).toBe(expected);
  });

  it('shows the Spanish text where no page exists', async () => {
    write(PAIR);

    const screen = await load('screen.ts');

    expect(screen['shown']).toBe('Inicio');
  });

  it('shows a file without a twin in Spanish on an English page', async () => {
    openPage('?language=en');
    write({ 'screen.ts': SCREEN, 'texts.ts': PAIR['texts.ts'] });

    const screen = await load('screen.ts');

    expect(screen['shown']).toBe('Inicio');
  });

  it('answers an import that leaves out the ending of the file', async () => {
    openPage('?language=en');
    write({ ...PAIR, 'screen.ts': SCREEN.replace('./texts.ts', './texts') });

    const screen = await load('screen.ts');

    expect(screen['shown']).toBe('Home');
  });

  it('gives a twin its own Spanish file, and the English of every other one', async () => {
    openPage('?language=en');
    write({
      ...PAIR,
      'screen.ts': "import { PAGE } from './page-texts.ts';\nexport const shown = PAGE;\n",
      'page-texts.ts': "export const CODE = 'EC';\nexport const PAGE = ['Hogar', CODE];\n",
      'page-texts.en.ts': [
        "import { CODE } from './page-texts.ts';",
        "import { HOME } from './texts.ts';",
        'export { CODE };',
        'export const PAGE = [HOME, CODE];',
      ].join('\n'),
    });

    const screen = await load('screen.ts');

    expect(screen['shown']).toEqual(['Home', 'EC']);
  });

  // The cache of vitest asks for a module by its address alone, once a first run has filled it.
  it('gives each address one module, whoever asks for it', async () => {
    write({
      'screen.ts': "import { PAGE } from './texts.ts';\nexport const shown = PAGE;\n",
      'texts.ts': "export const CODE = 'EC';\nexport const PAGE = ['Hogar', CODE];\n",
      'texts.en.ts': "export { CODE } from './texts.ts';\nexport const PAGE = ['Home', 'EC'];\n",
    });
    await load('screen.ts');
    const { moduleGraph, pluginContainer } = server.environments.ssr;
    const loaded = [...moduleGraph.urlToModuleMap].map(([address, { id }]) => ({ address, id }));

    const asked = await Promise.all(
      loaded.map(async ({ address }) => {
        const answer = await pluginContainer.resolveId(address);
        return { address, id: answer?.id ?? address };
      }),
    );

    expect(asked).toStrictEqual(loaded);
  });

  it('hands on a name that the file exports in a list, and leaves its types out', async () => {
    openPage('?language=en');
    write({
      'screen.ts': "import * as texts from './texts.ts';\nexport const shown = { ...texts };\n",
      'texts.ts': [
        "const HOME: string = 'Inicio';",
        'type Kind = string;',
        'export type Shape = Kind;',
        'export type { Kind };',
        'export { HOME, type Kind as Other };',
      ].join('\n'),
      'texts.en.ts': "const HOME: string = 'Home';\nexport { HOME };\n",
    });

    const screen = await load('screen.ts');

    expect(screen['shown']).toStrictEqual({ HOME: 'Home' });
  });

  it('learns a text that an edit adds while the server runs', async () => {
    openPage('?language=en');
    write(PAIR);
    await load('screen.ts');
    write({
      'screen.ts': "import { AWAY } from './texts.ts';\nexport const shown = AWAY;\n",
      'texts.ts': `${PAIR['texts.ts']}export const AWAY = 'Fuera';\n`,
      'texts.en.ts': `${PAIR['texts.en.ts']}export const AWAY = 'Away';\n`,
    });

    for (const name of ['texts.en.ts', 'texts.ts', 'screen.ts']) {
      server.watcher.emit('change', join(folder, name));
    }

    await vi.waitFor(async () => {
      expect((await load('screen.ts'))['shown']).toBe('Away');
    });
  });

  // vitest's own settings need no test here: OpeningNotice.test.tsx reads its English text.
  it('serves the page of the window', () => {
    expect(windowSettings).toHaveProperty('renderer.plugins.0.name', textTwins().name);
  });

  it('serves the pictures of Storybook', async () => {
    const settings = await storybook.viteFinal?.({}, {} as never);

    expect(settings).toHaveProperty('plugins.0.name', textTwins().name);
  });
});
