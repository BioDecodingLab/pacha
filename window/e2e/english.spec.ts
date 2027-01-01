/**
 * The helper of `english.ts`, run on real stories of the frame that a test changes in English, so
 * each of its rules shows once (D-1119).
 */

import { writeFile } from 'node:fs/promises';

import { expect, type Page } from '@playwright/test';

import { englishFaults, storiesTitled, type Story, testStoriesInEnglish } from './english.ts';
import { test } from './storybook.ts';

// The frame of a coordinator on «Lotes», whose stand-in screen shows one heading.
const COORDINATOR = 'shell-applicationframe--coordinator';
// Its play asserts a window of 640 by 560 px, so it stops at the 1024 px of the helper.
const STOPS = 'shell-appshell--narrow-menu-open-smallest';
const NARROW_HEADING = '.frame-story__screen { width: 10px; overflow: hidden; }';
// The query matches only in a window 1024 px wide, at which the helper opens each story.
const NARROW_AT_1024 = `@media (width: 1024px) { ${NARROW_HEADING} }`;
const LOW_HEADING = '.frame-story__screen { height: 4px; overflow: hidden; }';
const WIDE_SPILL = '.frame-story__screen { width: 10px; white-space: nowrap; }';
const TALL_SPILL = '.frame-story__screen { height: 4px; }';
// A box of 600 px, wider than its heading, that holds 601 px, as rounding alone can make.
const ONE_PIXEL_WIDE =
  'h1.frame-story__screen { width: 600px; padding: 0; overflow: hidden; } ' +
  "h1.frame-story__screen::after { content: ''; display: block; width: 601px; }";
// The same in height: the text takes no room, and the box of 40 px holds 41 px.
const ONE_PIXEL_TALL =
  'h1.frame-story__screen { height: 40px; padding: 0; overflow: hidden; font-size: 0; ' +
  "line-height: 0; } h1.frame-story__screen::after { content: ''; display: block; height: 41px; }";
// The frame's content scrolls down and sideways, while the page itself never scrolls.
const LONG_SCREEN = '.frame-story__screen { height: 2000px; }';
const WIDE_SCREEN = '.frame-story__screen { width: 1400px; }';
// A box with no text but a space, which hides part of a picture, as a cropped photo does.
const CROPPED_PICTURE =
  '<div style="width: 10px; height: 10px; overflow: hidden"> ' +
  '<div style="width: 40px; height: 40px"></div></div>';
const LONG_WORDS = 'An English text that is far longer than the field that a frame gives it';

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

function story(id: string): Story {
  const found = storiesTitled('Shell/').find((each) => each.id === id);
  if (found === undefined) {
    throw new Error(`The build has no story ${id}.`);
  }
  return found;
}

// Adds elements to the page before the story draws, on English pages alone or on every one.
async function added(page: Page, markup: string, pages: 'english' | 'every'): Promise<void> {
  await page.addInitScript(
    ([html, on]) => {
      if (on === 'every' || location.search.includes('language=en')) {
        document.addEventListener('DOMContentLoaded', () => {
          document.body.insertAdjacentHTML('beforeend', html);
        });
      }
    },
    [markup, pages] as const,
  );
}

async function styled(page: Page, css: string, pages: 'english' | 'every'): Promise<void> {
  await added(page, `<style>${css}</style>`, pages);
}

for (const [side, sheet] of [
  ['width', NARROW_AT_1024],
  ['height', LOW_HEADING],
] as const) {
  test(`a text that English alone cuts in ${side} is a fault`, async ({ page, origin }) => {
    await styled(page, sheet, 'english');

    const faults = await englishFaults(page, origin, story(COORDINATOR));

    expect(faults).toEqual([
      expect.stringMatching(`^a text is cut: «Batches» at .*\\(${side}\\)$`),
    ]);
  });
}

test('a screen that scrolls down in Spanish too but sideways in English alone is a fault', async ({
  page,
  origin,
}) => {
  await styled(page, LONG_SCREEN, 'every');
  await styled(page, WIDE_SCREEN, 'english');

  const faults = await englishFaults(page, origin, story(COORDINATOR));

  expect(faults).toEqual([expect.stringMatching(/\(width\)$/)]);
});

for (const [field, markup] of [
  [
    'the placeholder of a text area',
    `<textarea style="width: 120px; height: 30px" placeholder="${LONG_WORDS}"></textarea>`,
  ],
  ['the value of an input', `<input style="width: 60px" value="${LONG_WORDS}">`],
] as const) {
  test(`${field} that English alone cuts is a fault`, async ({ page, origin }) => {
    await added(page, markup, 'english');

    const faults = await englishFaults(page, origin, story(COORDINATOR));

    expect(faults).toEqual([expect.stringContaining(`a text is cut: «${LONG_WORDS}»`)]);
  });
}

test('an element without text that hides part of its picture is no fault', async ({
  page,
  origin,
}) => {
  await added(page, CROPPED_PICTURE, 'english');

  const faults = await englishFaults(page, origin, story(COORDINATOR));

  expect(faults).toEqual([]);
});

for (const [shown, sheet] of [
  ['that spills out of its box in width', WIDE_SPILL],
  ['that spills out of its box in height', TALL_SPILL],
  ['one pixel wider than its box', ONE_PIXEL_WIDE],
  ['one pixel taller than its box', ONE_PIXEL_TALL],
] as const) {
  test(`a text ${shown} is no fault`, async ({ page, origin }) => {
    await styled(page, sheet, 'english');

    const faults = await englishFaults(page, origin, story(COORDINATOR));

    expect(faults).toEqual([]);
  });
}

test('a text that Spanish cuts too is no fault', async ({ page, origin }) => {
  await styled(page, NARROW_HEADING, 'every');

  const faults = await englishFaults(page, origin, story(COORDINATOR));

  expect(faults).toEqual([]);
});

test('a page that scrolls sideways is a fault', async ({ page, origin }) => {
  await styled(page, '#storybook-root { width: 1400px; }', 'english');

  const faults = await englishFaults(page, origin, story(COORDINATOR));

  expect(faults).toEqual([expect.stringMatching(/^the page scrolls \d+ px sideways$/)]);
});

test('a play that stops early is a fault', async ({ page, origin }) => {
  const faults = await englishFaults(page, origin, story(STOPS));

  expect(faults).toEqual([expect.stringContaining('the play stopped early')]);
});

test('a story file that the spec names may stop early', async ({ page, origin }) => {
  const stopping = story(STOPS);

  const faults = await englishFaults(page, origin, stopping, { [stopping.file]: 'It may.' });

  expect(faults).toEqual([]);
});

test('a story that does not render is a fault', async ({ page, origin }) => {
  const gone = { id: 'shell-appshell--gone', file: 'src/renderer/shell/AppShell.stories.tsx' };

  const faults = await englishFaults(page, origin, gone, { [gone.file]: 'It may.' });

  expect(faults).toEqual(['the story did not render (storyMissing)']);
});

// A page that tells the failure on Storybook's channel as soon as it loads, since no story of
// the build fails in this way.
for (const failure of ['storyThrewException', 'storyErrored'] as const) {
  test(`a story that fails with ${failure} did not render`, async ({ page, origin }) => {
    await page.route(
      (url) => url.pathname === '/iframe.html',
      (route) =>
        route.fulfill({
          contentType: 'text/html',
          body:
            '<script>const heard = {}; window.__STORYBOOK_ADDONS_CHANNEL__ = ' +
            '{ on: (event, listener) => { heard[event] = listener; } }; ' +
            `heard.${failure}({});</script>`,
        }),
    );

    const faults = await englishFaults(page, origin, story(COORDINATOR));

    expect(faults).toEqual([`the story did not render (${failure})`]);
  });
}

test('lists the stories whose titles start with the prefix, without the docs pages', async ({}, testInfo) => {
  const entry = (type: string, title: string) => ({
    type,
    title,
    importPath: './src/A.stories.tsx',
  });
  const entries = {
    'shell-a--one': entry('story', 'Shell/A'),
    'shell-a--docs': entry('docs', 'Shell/A'),
    'screens-shell-a--one': entry('story', 'Screens/Shell/A'),
  };
  await writeFile(testInfo.outputPath('index.json'), JSON.stringify({ entries }));

  const stories = storiesTitled('Shell/', testInfo.outputDir);

  expect(stories).toEqual([{ id: 'shell-a--one', file: 'src/A.stories.tsx' }]);
});

test('refuses a prefix that no story has, so a misspelt one cannot pass with no test', () => {
  expect(() => {
    testStoriesInEnglish({ titlePrefix: 'Shel/' });
  }).toThrow('starts with Shel/');
});
