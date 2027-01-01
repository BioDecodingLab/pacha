/**
 * The texts that differ from run to run, which take a fixed stand-in before a picture of a
 * journey, so that every run draws the same layout (D-1119).
 */

import { type Page } from '@playwright/test';

/** A text that differs between runs and the fixed text that takes its place. */
export type StandIn = readonly [RegExp, string];

// A batch's code holds the day of the run and four random characters, the free space is that of
// the computer, and the export's folder has a random name. Each is replaced also inside a
// sentence that wraps.
const STAND_INS: readonly StandIn[] = [
  [/(?<=\b[A-Z]{2,3}\d{2}-)\d{4}-[0-9a-f]{4}\b/gu, '0101-0000'],
  [/\d+(,\d+)?\s[KMGT]B(?= libres)/gu, '100 GB'],
  [/(?<=pacha-journey-)\w+/gu, '000000'],
];

// A fourth text can differ: the pill of the background work keeps what its one read of the list
// found, and the core's own exchange may run at that moment (D-583). Before a picture, the pill
// therefore takes the text of its idle state, which every baseline shows.
const IDLE_WORK = 'Nada en segundo plano';

/**
 * Gives every text that varies between runs its stand-in.
 *
 * @param page - The page before its picture.
 * @param more - The texts of one journey that vary too, such as the times of its acts.
 */
export async function fixVaryingTexts(page: Page, more: readonly StandIn[] = []): Promise<void> {
  const rules = [...STAND_INS, ...more].map(
    ([found, text]) => [found.source, found.flags, text] as const,
  );
  await page.locator('.work-pill__text').evaluateAll((pills, idle) => {
    for (const pill of pills) {
      pill.textContent = idle;
    }
  }, IDLE_WORK);
  await page.evaluate((standIns) => {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node !== null; node = walker.nextNode()) {
      for (const [source, flags, text] of standIns) {
        node.nodeValue = (node.nodeValue ?? '').replace(new RegExp(source, flags), text);
      }
    }
  }, rules);
}
