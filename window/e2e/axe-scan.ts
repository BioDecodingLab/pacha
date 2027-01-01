/**
 * The accessibility scan of the journeys (D-1106).
 *
 * Every journey scans its page through `scanAccessibility`, so all of them check the same rules
 * in the same way.
 */

import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';

// WCAG 2.2 at level AA, and every level below it (D-1106).
const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa'];

/** What axe found in a page; `violations` is empty when the page breaks none of the checked rules. */
export type AccessibilityScan = Awaited<ReturnType<AxeBuilder['analyze']>>;

/**
 * Scans a page with every rule that axe has for WCAG 2.2 up to level AA.
 *
 * @param page - The page to scan, once its state is on screen and still.
 * @returns What axe found.
 */
export async function scanAccessibility(page: Page): Promise<AccessibilityScan> {
  // By default, the builder opens a second, blank page for axe's last step, and Chromium starts a
  // process for that page. On 31 December 2026, two scans on the loaded node waited for the answer
  // of their blank pages until the 30 s of their journeys ran out. In its legacy mode, the builder
  // runs every step inside the scanned page, so a scan depends on no other page (D-1119). Electron
  // opens no second page at all, so its journeys need this mode too.
  return new AxeBuilder({ page }).withTags(WCAG_TAGS).setLegacyMode(true).analyze();
}
