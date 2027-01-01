/**
 * Opens stories in English and finds a text that does not fit (D-466, ADR-0046).
 *
 * The Figma frames hold Spanish only, so an English text may be longer than the place that a
 * frame gives it. The helper opens each story in Spanish and in English at 1024 px, waits until
 * the story's play ends and reads the page. It takes no picture and runs no axe, since the
 * Spanish specs of the screens do both (D-1119).
 *
 * A cut placeholder of a one-line field passes, because Chromium leaves it out of the field's
 * width, so a reviewer looks for one by eye.
 */

import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { expect, type Page } from '@playwright/test';

import { BUILD, loadTypeface, test } from './storybook.ts';

/** A window of the medium layout, which the icon rail makes the tightest for a screen. */
const ENGLISH_VIEWPORT = { width: 1024, height: 900 } as const;

/** One story of the build. */
export interface Story {
  /** The story's ID, such as `shell-signin--person`. */
  readonly id: string;
  /** The story file that holds it, from `window/`, such as `src/…/SignIn.stories.tsx`. */
  readonly file: string;
}

/** The stories that a spec opens in English. */
export interface EnglishStories {
  /** The start of the titles of the stories, such as `Shell/`. */
  readonly titlePrefix: string;
  /** Each story file whose plays may stop early, with the reason, which a reviewer reads. */
  readonly playsMayStop?: Readonly<Record<string, string>>;
}

// What one opening of a story gives: the elements that cut their text, each by its place in the
// page and the side that it cuts, the width that scrolls sideways, and why the story or its play
// ended early.
interface Reading {
  readonly cut: readonly (readonly [place: string, text: string])[];
  readonly sideways: number;
  readonly stopped: string | undefined;
  readonly broken: string | undefined;
}

// What the page keeps of Storybook's events.
interface StoryEnd {
  ended: boolean;
  stopped: string | undefined;
  broken: string | undefined;
}

type WindowWithEnd = Window & { pachaStoryEnd?: StoryEnd };

/**
 * Lists the stories of a build whose titles start with a prefix.
 *
 * @param titlePrefix - The start of the titles, such as `Shell/`.
 * @param build - The folder of the built Storybook.
 * @returns The stories in the order of the build's index, without the docs pages.
 * @throws Error when no story has such a title, so a misspelt prefix cannot pass with no test.
 */
export function storiesTitled(titlePrefix: string, build: string = BUILD): readonly Story[] {
  const index = JSON.parse(readFileSync(join(build, 'index.json'), 'utf8')) as {
    entries: Record<string, { type: string; title: string; importPath: string }>;
  };
  const stories = Object.entries(index.entries)
    .filter(([, entry]) => entry.type === 'story' && entry.title.startsWith(titlePrefix))
    .map(([id, entry]) => ({ id, file: entry.importPath.replace(/^\.\//, '') }));
  if (stories.length === 0) {
    throw new Error(`No story of the build has a title that starts with ${titlePrefix}.`);
  }
  return stories;
}

// Runs in the page before Storybook's own scripts. Storybook tells on its channel how a story
// ends, and it sets the channel before any story renders, so the page listens from that moment.
function listenToStorybook(): void {
  const end: StoryEnd = { ended: false, stopped: undefined, broken: undefined };
  (window as WindowWithEnd).pachaStoryEnd = end;
  interface Channel {
    on: (event: string, listener: (data: { message?: string }) => void) => void;
  }
  let channel: Channel | undefined;
  Object.defineProperty(window, '__STORYBOOK_ADDONS_CHANNEL__', {
    configurable: true,
    get: () => channel,
    set: (given: Channel) => {
      channel = given;
      given.on('playFunctionThrewException', (error) => {
        end.stopped = `the play stopped early: ${error.message ?? 'no message'}`;
      });
      given.on('storyFinished', () => {
        end.ended = true;
      });
      for (const failure of ['storyThrewException', 'storyErrored', 'storyMissing']) {
        given.on(failure, () => {
          end.broken = `the story did not render (${failure})`;
          end.ended = true;
        });
      }
    },
  });
}

// Runs in the page. An element cuts its text when it hides part of what it holds: its overflow
// is not visible and its content is wider or taller than it. The two sides count apart, since a
// screen that scrolls down in Spanish may still scroll sideways in English alone. One pixel more
// counts as rounding, so an ellipsis that hides only that pixel passes.
function readPage(): Reading {
  const placeOf = (element: Element): string => {
    const parent = element.parentElement;
    if (element === document.body || parent === null) {
      return 'body';
    }
    const position = [...parent.children].indexOf(element);
    return `${placeOf(parent)} > ${element.localName}[${String(position)}]`;
  };
  // A form field shows its value or its placeholder, and textContent holds neither.
  const shownIn = (element: Element): string =>
    element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement
      ? element.value || element.placeholder
      : element.textContent;
  const cut: [string, string][] = [];
  for (const element of document.body.querySelectorAll('*')) {
    const text = shownIn(element).replace(/\s+/g, ' ').trim();
    const { overflowX, overflowY } = getComputedStyle(element);
    const sides = [
      ['width', overflowX !== 'visible' && element.scrollWidth > element.clientWidth + 1],
      ['height', overflowY !== 'visible' && element.scrollHeight > element.clientHeight + 1],
    ] as const;
    for (const [side, hidden] of sides) {
      if (text !== '' && hidden) {
        cut.push([`${placeOf(element)} (${side})`, text.slice(0, 80)]);
      }
    }
  }
  const root = document.documentElement;
  const end = (window as WindowWithEnd).pachaStoryEnd;
  return {
    cut,
    sideways: root.scrollWidth - root.clientWidth,
    stopped: end?.stopped,
    broken: end?.broken,
  };
}

// Storybook keeps the query that it does not know, so `language=en` reaches language.ts.
async function read(page: Page, origin: string, id: string, language: string): Promise<Reading> {
  await page.goto(
    `${origin}/iframe.html?id=${id}&viewMode=story${language}&globals=a11y.manual:!true`,
  );
  await page.waitForFunction(() => (window as WindowWithEnd).pachaStoryEnd?.ended === true);
  await loadTypeface(page);
  await page.waitForFunction(() => document.getAnimations().length === 0);
  return page.evaluate(readPage);
}

/**
 * Finds what keeps a story from showing its English whole at 1024 px.
 *
 * @param page - The page, which the story fills.
 * @param origin - The address at which the page opens the build.
 * @param story - The story to open.
 * @param playsMayStop - The story files whose plays may stop early, each with its reason.
 * @returns One line per fault: a text that English cuts and Spanish shows whole, a page that
 *   scrolls sideways, a play that stops early or a story that does not render.
 */
export async function englishFaults(
  page: Page,
  origin: string,
  story: Story,
  playsMayStop: Readonly<Record<string, string>> = {},
): Promise<readonly string[]> {
  await page.addInitScript(listenToStorybook);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize(ENGLISH_VIEWPORT);
  const spanish = await read(page, origin, story.id, '');
  const english = await read(page, origin, story.id, '&language=en');
  const cutInSpanish = new Set(spanish.cut.map(([place]) => place));
  const faults = english.cut
    .filter(([place]) => !cutInSpanish.has(place))
    .map(([place, text]) => `a text is cut: «${text}» at ${place}`);
  if (english.sideways > 0) {
    faults.push(`the page scrolls ${String(english.sideways)} px sideways`);
  }
  if (english.stopped !== undefined && !(story.file in playsMayStop)) {
    faults.push(english.stopped);
  }
  if (english.broken !== undefined) {
    faults.push(english.broken);
  }
  return faults;
}

/**
 * Declares one test per story under a title prefix, which fails on each fault of its English.
 *
 * A prefix that no story has fails too, so a misspelt prefix cannot pass with no test.
 *
 * @param stories - The prefix, and the story files whose plays may stop early.
 */
export function testStoriesInEnglish({ titlePrefix, playsMayStop }: EnglishStories): void {
  if (process.env['PACHA_STORYBOOK_DIR'] === undefined) {
    test.skip(`the ${titlePrefix} stories in English: PACHA_STORYBOOK_DIR names no build`, () =>
      undefined);
    return;
  }
  for (const story of storiesTitled(titlePrefix)) {
    test(`${story.id} shows its English whole`, async ({ page, origin }) => {
      expect(await englishFaults(page, origin, story, playsMayStop)).toEqual([]);
    });
  }
}
