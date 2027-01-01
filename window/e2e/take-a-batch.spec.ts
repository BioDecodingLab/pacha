/**
 * The journeys of the screen «Elige tu próximo lote» (UC-01): Playwright opens the screen's
 * stories in the built Storybook, checks every state with axe, walks the main flow and the review
 * flow (V1) with the keyboard alone, leaves the review list without a take (V2), and compares
 * the states of the filter (V3), of E5, E7, E8 and E9 and of a review take with their visual
 * baselines beside the main ones, at 1440, 1024 and 640 px wide (D-403, D-1106, D-1117,
 * D-1119). Each baseline holds the screen's whole content.
 *
 * The stories put the screen in its application frame with a fake core that answers as the real
 * one does, so each state is the one the window shows for the invented batches of `fixtures.ts`.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

import { MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-take-a-batch--';

// Every state the screen shows, by the story that reaches it and the heading that proves it.
const STATES = [
  ['offer', 'Por qué te lo recomendamos'],
  ['two-deployments', 'Por qué te lo recomendamos'],
  ['another-batch-chosen', 'RIV25-1008-d21c'],
  ['night-batches', 'RIV25-1009-e60a'],
  ['nothing-matches', 'Elige tu próximo lote'],
  ['taken', 'El lote RIV25-1003-a71f es tuyo'],
  ['taken-photo-on-its-way', 'El lote RIV25-1003-a71f es tuyo'],
  ['both-kinds-of-sequences', 'Por qué te lo recomendamos'],
  ['organisation-median', 'Por qué te lo recomendamos'],
  ['no-median-yet', 'Por qué te lo recomendamos'],
  ['assignment-open', 'Ya tienes un lote abierto'],
  ['no-batch', 'No hay lotes para tomar'],
  ['role-lost', 'Ya no puedes tomar lotes'],
  ['no-room', 'No hay espacio para las fotos del lote'],
  ['no-room-at-all', 'Falta espacio en esta computadora'],
  ['room-came-back', 'Elige tu próximo lote'],
  ['cloud-down', 'Tomar un lote necesita la nube'],
  ['nothing-left', 'Elige tu próximo lote'],
  ['left-the-offer', 'Elige tu próximo lote'],
  ['another-took-it', 'Elige tu próximo lote'],
  ['waiting-for-the-cloud', 'Elige tu próximo lote'],
  ['review-offer', 'RIV25-2001-c4d1'],
  ['review-taken', 'El lote RIV25-2001-c4d1 es tuyo'],
  ['review-left-the-offer', 'Elige tu próximo lote de revisión'],
  ['review-another-took-it', 'Elige tu próximo lote de revisión'],
  ['review-waiting-for-the-cloud', 'Elige tu próximo lote de revisión'],
  ['no-person', 'Falta saber quién eres'],
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// The play function of each story ends with a text that shows the state arrived; the heading
// alone can appear before the room above the floor or a banner does.
const LAST_TEXTS: Readonly<Partial<Record<string, string>>> = {
  taken: 'Descargando 0,4 de 0,6 GB',
  'taken-media-arrived': 'Llegaron los 0,6 GB de fotos y videos',
  'taken-photo-on-its-way': 'Descargando 0,4 de 0,6 GB',
  offer: 'De tus 3,1 GB libres',
  'two-deployments': 'De tus 3,1 GB libres',
  'another-batch-chosen': 'De tus 3,1 GB libres',
  'both-kinds-of-sequences': 'De tus 3,1 GB libres',
  'organisation-median': 'De tus 3,1 GB libres',
  'no-median-yet': 'De tus 3,1 GB libres',
  'no-room-at-all': 'Disco C: 254,9 de 256 GB usados · quedan 1,1 GB',
  'night-batches': '2 de 5 lotes',
  'nothing-matches': 'Ningún lote coincide con este filtro. Elige otro o vuelve a «Todos».',
  'room-came-back': 'Ya hay espacio para las fotos y videos de RIV25-1003-a71f. Puedes tomarlo.',
  'nothing-left':
    'Ya no queda nada para ti en RIV25-1003-a71f, o el lote ya tiene las personas que su regla de consenso necesita. Esta es la lista otra vez.',
  'left-the-offer':
    'RIV25-1003-a71f ya no está en la oferta: la coordinación lo borró, canceló o cambió, o lo está cambiando. Esta es la lista otra vez.',
  'another-took-it':
    'RIV25-1003-a71f ya tiene las personas que su regla de consenso necesita: la toma de otra persona llegó antes a la nube. No se emitió ninguna asignación y no llegó ninguna foto a esta computadora. Esta es la lista otra vez.',
  'waiting-for-the-cloud':
    'Aún no sabemos si tu toma de RIV25-1003-a71f contó. Se cortó tu conexión. No te emitimos nada ni te enviamos fotos todavía. Cuando vuelva la conexión, PACHA lo revisa.',
  'review-offer': '62 campos con duda',
  'review-taken':
    '62 campos con duda te esperan. Las fotos y videos de sus secuencias ya están llegando a esta computadora para que trabajes rápido.',
  'review-left-the-offer':
    'RIV25-2001-c4d1 ya no está en la oferta: la coordinación lo borró, canceló o cambió, o lo está cambiando. Esta es la lista otra vez.',
  'review-another-took-it':
    'RIV25-2001-c4d1 ya tiene las personas que su regla de consenso necesita: la toma de otra persona llegó antes a la nube. No se emitió ninguna asignación y no llegó ninguna foto a esta computadora. Esta es la lista otra vez.',
  'review-waiting-for-the-cloud':
    'Aún no sabemos si tu toma de RIV25-2001-c4d1 contó. Se cortó tu conexión. No te emitimos nada ni te enviamos fotos todavía. Cuando vuelva la conexión, PACHA lo revisa.',
};

// The story's play function drives the screen to its state; the heading shows it arrived.
async function openState(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  story: string,
  heading: string,
  mode?: (typeof MODES)[number],
): Promise<void> {
  await openStory(page, origin, storyIds, `${STORY}${story}`, mode);
  await expect(page.getByRole('heading', { name: heading, exact: true }).first()).toBeVisible();
  const last = LAST_TEXTS[story];
  if (last !== undefined) {
    await expect(page.getByText(last).first()).toBeVisible();
  }
}

for (const [story, heading] of STATES) {
  for (const mode of MODES) {
    test(`the state «${story}» has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openState(page, origin, storyIds, story, heading, mode);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
}

for (const width of [1024, 640]) {
  test(`the offer has no WCAG 2.2 AA violation and no sideways scroll at ${String(width)} px`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await openState(page, origin, storyIds, 'offer', 'Por qué te lo recomendamos');

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
    const content = page.locator('.shell__content');
    expect(await content.evaluate((element) => element.scrollWidth - element.clientWidth)).toBe(0);
  });
}

async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

async function tabTo(page: Page, name: string | RegExp, role: 'button' | 'radio'): Promise<void> {
  const target = page.getByRole(role, { name, exact: true });
  for (
    let presses = 0;
    presses < 40 && !(await target.evaluate((element) => element === document.activeElement));
    presses += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(target).toBeFocused();
}

test('the keyboard alone chooses a batch and takes it', async ({ page, origin, storyIds }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'offer', 'Por qué te lo recomendamos');
  await startAtTheTop(page);

  // The skip link leads past the sidebar to the screen, whose first stop is the chosen chip.
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await tabTo(page, 'Todos 5', 'radio');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('radio', { name: /^RIV25-1003-a71f/u })).toBeFocused();
  // The arrow key moves the choice to the next batch, and the detail follows it.
  await page.keyboard.press('ArrowDown', { delay: 100 });
  await expect(page.getByRole('radio', { name: /^RIV25-1003-0d4e/u })).toBeFocused();
  await expect(page.getByRole('heading', { level: 2, name: 'RIV25-1003-0d4e' })).toBeVisible();

  await tabTo(page, 'Tomar este lote', 'button');
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { level: 1, name: 'El lote RIV25-1003-0d4e es tuyo' }),
  ).toBeFocused();
});

test('the keyboard alone filters the list with the arrow keys', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'offer', 'Por qué te lo recomendamos');
  await startAtTheTop(page);
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await tabTo(page, 'Todos 5', 'radio');

  await page.keyboard.press('ArrowRight', { delay: 100 });
  await page.keyboard.press('ArrowRight', { delay: 100 });

  await expect(page.getByRole('radio', { name: 'De noche 2' })).toBeChecked();
  await expect(page.getByText('2 de 5 lotes', { exact: false })).toBeVisible();
});

test('the keyboard closes the dialog of missing room and gives the focus back to the button', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}offer`);
  await expect(page.getByRole('button', { name: 'Tomar este lote' })).toBeVisible();
  await openState(page, origin, storyIds, 'no-room', 'No hay espacio para las fotos del lote');

  await page.keyboard.press('Escape');

  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Tomar este lote' })).toBeFocused();
});

test('the keyboard alone leaves the dialog of missing room for the list and meets it again (UC-01 E5)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'no-room', 'No hay espacio para las fotos del lote');
  const dialogResults = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  await expect(page.getByRole('button', { name: 'Entendido' })).toBeFocused();

  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeVisible();
  const takeButton = page.getByRole('button', { name: 'Tomar este lote' });
  await expect(takeButton).toBeFocused();
  const listResults = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  await page.keyboard.press('Enter');
  await expect(
    page.getByRole('dialog', { name: 'No hay espacio para las fotos del lote' }),
  ).toBeVisible();
  expect(dialogResults.violations).toEqual([]);
  expect(listResults.violations).toEqual([]);
});

test('the keyboard alone chooses a review batch and takes it (UC-01 V1)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'review-offer', 'RIV25-2001-c4d1');
  await startAtTheTop(page);

  // The skip link leads past the sidebar to the screen, whose first stop is the list.
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await tabTo(page, /^RIV25-2001-c4d1/u, 'radio');
  await page.keyboard.press('ArrowDown', { delay: 100 });
  await expect(page.getByRole('radio', { name: /^RIV25-2002-9e0a/u })).toBeFocused();
  await expect(page.getByRole('heading', { level: 2, name: 'RIV25-2002-9e0a' })).toBeVisible();
  await expect(page.getByText('1 campo pide 2 respuestas más')).toBeVisible();

  await tabTo(page, 'Tomar este lote', 'button');
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { level: 1, name: 'El lote RIV25-2002-9e0a es tuyo' }),
  ).toBeFocused();
});

test('she leaves the review list without a take and meets no open assignment on her return (UC-01 V2)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'review-offer', 'RIV25-2001-c4d1');

  await page.getByRole('button', { name: 'Anotar', exact: true }).click();
  await expect(
    page.getByRole('heading', { level: 1, name: 'Elige tu próximo lote' }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Revisar', exact: true }).click();

  // The core would refuse the list with E1 had the visit issued an assignment.
  await expect(
    page.getByRole('radiogroup', { name: 'Lotes de revisión que puedes tomar' }),
  ).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('the banner of a wait that the cloud store has not ended offers no button', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'waiting-for-the-cloud', 'Elige tu próximo lote');

  await expect(page.getByRole('status').getByRole('button')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Tomar este lote' })).toHaveAttribute(
    'aria-busy',
    'true',
  );
});

// Only the frame's content scrolls, so a page screenshot shows the first screenful alone. The
// window takes the height of the screen's own content, and the baseline then holds every card.
// Under load the first reading can catch a passing layout, so the height counts only once two
// readings in a row agree and the window already has it; the smallest window is 560 px high.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural] = await page.evaluate(() => [
        window.innerHeight,
        document.querySelector('.shell__content')?.clientHeight ?? 0,
        Math.ceil(document.querySelector('.take-screen')?.getBoundingClientRect().height ?? 0),
      ]);
      const height = Math.max(inner - client + natural, 560);
      const settled = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return settled;
    })
    .toBe(true);
}

for (const [story, heading] of [
  ['offer', 'Por qué te lo recomendamos'],
  ['two-deployments', 'Por qué te lo recomendamos'],
  ['night-batches', 'RIV25-1009-e60a'],
  ['taken', 'El lote RIV25-1003-a71f es tuyo'],
  ['taken-photo-on-its-way', 'El lote RIV25-1003-a71f es tuyo'],
  ['both-kinds-of-sequences', 'Por qué te lo recomendamos'],
  ['organisation-median', 'Por qué te lo recomendamos'],
  ['no-median-yet', 'Por qué te lo recomendamos'],
  ['assignment-open', 'Ya tienes un lote abierto'],
  ['no-room', 'No hay espacio para las fotos del lote'],
  ['no-room-at-all', 'Falta espacio en esta computadora'],
  ['left-the-offer', 'Elige tu próximo lote'],
  ['another-took-it', 'Elige tu próximo lote'],
  ['waiting-for-the-cloud', 'Elige tu próximo lote'],
  ['review-offer', 'RIV25-2001-c4d1'],
  ['review-taken', 'El lote RIV25-2001-c4d1 es tuyo'],
] as const) {
  for (const width of WIDTHS) {
    test(`the state «${story}» at ${String(width)} px wide matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openState(page, origin, storyIds, story, heading);
      // The focus moved to the heading for screen readers; the baseline shows the page at rest.
      await page.evaluate(() => {
        (document.activeElement as HTMLElement | null)?.blur();
      });
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${story}-${String(width)}.png`, {
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}
