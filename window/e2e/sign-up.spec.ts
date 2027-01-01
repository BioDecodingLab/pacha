/**
 * The journey of the sign-up screens against the built Storybook (UC-44, D-1119): axe on every
 * card at three widths, one path with the keyboard alone, and the visual baselines that a
 * reviewer compares with the Figma frames (D-1117).
 */

import { expect, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-signup';

// The cards of frames 49:1861, 959:174336, 49:1893 and 959:174431.
const FIGMA_CARDS = ['start', 'confirm', 'details', 'ready'];

// The cards of the case screens of frame 398:88269, and the states that the Figma lacks.
const CASE_CARDS = [
  'missing-code',
  'invalid-code',
  'refused-client',
  'declined',
  'client-may-be-full',
  'confirm-two',
  'confirm-no-sharer',
  'details-missing',
  'ready-unlocked',
  'ready-coordinator',
  'ready-returning',
  'ready-awaiting',
  'network',
  'network-found',
  'network-no-organisation',
  'no-organisation',
  'unsigned',
  'unsigned-no-sharer',
  'mismatch',
  'mismatch-no-sharer',
  'login-in-use',
  'unread',
  'offered',
  'not-joined',
  'not-joined-unconfirmed',
  'next-refused',
  'clash',
  'at-start',
  'microsoft',
];

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

async function expectNoViolation(page: Page): Promise<void> {
  const results = await scanAccessibility(page);
  expect(results.violations).toEqual([]);
}

for (const card of [...FIGMA_CARDS, ...CASE_CARDS]) {
  for (const width of WIDTHS) {
    test(`the card «${card}» has no WCAG 2.2 AA violation at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openStory(page, origin, storyIds, `${STORY}--${card}`);

      await expectNoViolation(page);
    });
  }
}

for (const card of ['start', 'ready']) {
  test(`the card «${card}» has no WCAG 2.2 AA violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}--${card}`, 'oscuro');

    await expectNoViolation(page);
  });
}

// Presses Tab until the focus reaches the control of that name, as a keyboard user does.
async function tabTo(page: Page, name: string): Promise<void> {
  for (let presses = 0; presses < 25; presses += 1) {
    await page.keyboard.press('Tab');
    const focused = await page.evaluate(() => {
      const element = document.activeElement;
      if (element === null) {
        return '';
      }
      const label =
        element instanceof HTMLInputElement
          ? (element.labels?.[0]?.textContent ?? '')
          : element.textContent;
      return (element.getAttribute('aria-label') ?? label).trim();
    });
    if (focused.startsWith(name)) {
      return;
    }
  }
  throw new Error(`The keyboard never reached «${name}».`);
}

test('the keyboard alone signs up, with no violation on any card', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--journey`);
  await expectNoViolation(page);

  await tabTo(page, 'Código para unirse');
  await page.keyboard.type(
    `pacha-join-1.${Buffer.from(
      JSON.stringify({
        client_id: '1234-invented.apps.googleusercontent.com',
        secret: null,
        founding_fingerprint: 'ab'.repeat(32),
      }),
    ).toString('base64url')}`,
  );
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Confirma tu organización' })).toBeFocused();
  await expectNoViolation(page);
  await tabTo(page, 'Unirme');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: '¿Cómo te verán los demás?' })).toBeFocused();
  await expectNoViolation(page);
  await tabTo(page, 'Nombre visible');
  await page.keyboard.type('Sara O.');
  await tabTo(page, 'Acepto el compromiso');
  await page.keyboard.press('Space');
  await tabTo(page, 'Entrar a PACHA');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Tu registro está listo' })).toBeFocused();
  await expectNoViolation(page);
  await tabTo(page, 'Ir al inicio');
});

test('the keyboard alone reaches the founding from the first card and from a network drive', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  for (const card of ['start', 'network-no-organisation']) {
    await openStory(page, origin, storyIds, `${STORY}--${card}`);
    await tabTo(page, 'Fundar una organización');
  }
});

test.describe('visual baselines', () => {
  // A baseline holds only once a reviewer approved it against the Figma frame (D-1117).
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  const shots = [
    ...FIGMA_CARDS.flatMap((card) => WIDTHS.map((width) => ({ card, width }))),
    ...CASE_CARDS.map((card) => ({ card, width: 1440 })),
  ];
  for (const { card, width } of shots) {
    test(`the card «${card}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 960 });
      await openStory(page, origin, storyIds, `${STORY}--${card}`);

      await expect(page).toHaveScreenshot(`sign-up-${card}-${String(width)}.png`, {
        animations: 'disabled',
        fullPage: true,
        maxDiffPixelRatio: 0.001,
      });
    });
  }
});
