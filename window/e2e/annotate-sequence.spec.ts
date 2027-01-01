/**
 * The annotation screen's journeys: Playwright opens the screen's stories in the built
 * Storybook and checks each state with axe, two paths with the keyboard alone, one through the
 * canvas and one through the answer panel, and the visual baselines at 1440, 1024 and 640 px wide
 * (UC-02 steps 2 and 3, D-402, D-403, D-1119). A third path goes through the guide of a first
 * sequence and accepts the models' proposals (UC-02 V5 and V18).
 *
 * The stories answer through a fake core with drawn photos and a drawn clip, so the journey runs
 * the canvas without a core.
 */

import { expect, type Locator, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-annotatesequence--';

// Every state of the canvas, as the stories name them.
const STATES = [
  'sequence',
  'recovered',
  'brightness',
  'clip',
  'does-not-open',
  'in-the-bin',
  'erased',
  'nothing-left',
  'core-unavailable',
  'answering',
  'searching',
  'flagged-species',
  'coarser-rank',
  'species-done',
  'field-done',
  'people-and-vehicles',
  'no-tracks',
  'fields-unreadable',
  'saved',
  'blank-saved',
  'moving-on',
  'save-failed',
  'end-question',
  'end-read-failed',
  'end-needs-connection',
  'batch-ended',
  'missing-answer',
  'raised-count',
  'second-look',
  'shortcuts',
  'proposals',
  'agreed-proposals',
  'animal-frames',
  'preparing',
  'preparation-unreadable',
  'blind',
  'guide-photos',
  'guide-tracks',
  'guide-proposals',
  'guide-timeline',
  'guide-answer',
  'recompute-ready',
  'recompute',
  'recomputing',
  'recomputed',
  'recompute-nothing',
  'recompute-failed',
  'recompute-refused',
  'box-chosen',
  'box-draft',
  'box-stretch',
  'box-behaviour',
  'box-gone',
  'box-following',
  'box-split',
  'box-send-stretch',
  'box-one-image',
  'box-join',
  'box-suggestion',
  'box-filling',
  'doubt',
  'doubt-saved',
  'blank-over-proposals',
  'person',
  'comment-confirm',
  'replaced',
  'cancelled',
  'freed',
  'completed-by-others',
  'restricted',
  'offline',
  'to-send',
  'reminded',
  'room-needed',
  'handed-back',
  'fetching-again',
  'sent-to-repair',
  'photo-waits',
  'earlier-offered',
  'earlier-answer',
  'earlier-elsewhere',
  'earlier-in-repair',
  'earlier-answering',
  'earlier-needs',
  'earlier-read-failed',
  'earlier-needs-failed',
  'earlier-answer-gone',
  'earlier-not-in-batch',
] as const;

// The states that the Figma draws, with a baseline at each width: frame 46:841 (sequence and
// answering), frame 47:2461 (brightness), frame 182:15693 (flagged-species), frame 182:16238
// (coarser-rank), frame 51:2451 (saved), frame 305:39864 (missing-answer), frame 51:2537
// (second-look) and frame 51:2644 (shortcuts). The failed save and the raised count have no frame
// of their own, so their baselines record the refinements that the docs page names. The end of the
// batch adds frame 183:17881 (end-question) and frame 512:91681 (batch-ended); the refused end has
// no frame, so its baseline records the refinement that the docs page names. The proposals add
// frames 47:3005 (proposals), 182:16785 (agreed-proposals), 143:14526 (preparing), component
// 492:961 (blind) and the guide's frames 142:14182, 142:14587, 142:14999, 142:15411 and 520:92511
// (guide-photos to guide-answer). The frames of an animal and a preparation that cannot be read
// have no frame of their own, so the baseline of the second records the refinement. The
// recompute adds frame 51:2565 (recompute); the list of the new proposals and the line of a run
// that goes have no frame, so their baselines record the refinements. The boxes and tracks add
// frames 47:157 (box-draft), 47:696 (box-chosen), 47:1128 (box-gone), 47:1524 (box-split),
// 47:1930 (box-behaviour), 292:39204 (box-stretch), 292:39736 (box-send-stretch), 292:40213
// (box-one-image) and 292:40690 (box-join). The suggestion and the fill under way have no frame
// of their own, so their baselines record what the docs page says of them.
const BASELINES = [
  'sequence',
  'recovered',
  'brightness',
  'answering',
  'flagged-species',
  'coarser-rank',
  'saved',
  'save-failed',
  'end-question',
  'end-needs-connection',
  'batch-ended',
  'missing-answer',
  'raised-count',
  'second-look',
  'shortcuts',
  'proposals',
  'agreed-proposals',
  'animal-frames',
  'preparing',
  'preparation-unreadable',
  'blind',
  'guide-photos',
  'guide-tracks',
  'guide-proposals',
  'guide-timeline',
  'guide-answer',
  'recompute',
  'recomputing',
  'recomputed',
  'box-chosen',
  'box-draft',
  'box-stretch',
  'box-behaviour',
  'box-gone',
  'box-split',
  'box-send-stretch',
  'box-one-image',
  'box-join',
  'box-suggestion',
  'box-filling',
  // The states of task WS12: frames 51:2494 (doubt), 925:138747 (doubt-saved), 513:91694
  // (blank-over-proposals), 47:3888 (person), 305:39802 (comment-confirm), 183:17392 (replaced),
  // 511:91753 (cancelled), 732:99938 (freed), 305:39768 (completed-by-others), 925:131701
  // (restricted), 183:16912 (offline), 545:92306 (to-send), 395:703 (reminded), 925:130196
  // (room-needed), 925:130703 (handed-back) and 183:15968 (fetching-again). No frame draws the
  // canvas after a repair or a later photo that waits, so the baselines of sent-to-repair and
  // photo-waits record the refinements.
  'doubt',
  'doubt-saved',
  'blank-over-proposals',
  'person',
  'comment-confirm',
  'replaced',
  'cancelled',
  'freed',
  'completed-by-others',
  'restricted',
  'offline',
  'to-send',
  'reminded',
  'room-needed',
  'handed-back',
  'fetching-again',
  'sent-to-repair',
  'photo-waits',
  // Frame 182:17340 draws the current answer. The answering and the needs have no frame of
  // their own, so their baselines record the refinements.
  'earlier-answer',
  'earlier-answering',
  'earlier-needs',
] as const;

// The states whose dialog hides the screen from the accessibility tree and covers it with a veil.
const DIALOG_STATES: Readonly<Record<string, string>> = {
  saved: 'Guardada',
  'blank-saved': 'Guardada',
  'second-look': 'Mira otra vez la cuenta',
  shortcuts: 'Atajos de teclado',
  'animal-frames': 'Cuadros de Animal 2',
  'guide-photos': 'Las fotos y el video',
  'guide-tracks': 'Las pistas',
  'guide-proposals': 'Las propuestas del modelo',
  'guide-timeline': 'La línea de tiempo',
  'guide-answer': 'Tu respuesta',
  recompute: 'Recalcular las propuestas',
  'recompute-refused': 'Recalcular las propuestas',
};

// The states of the end of the batch, which a dialog covers: Radix hides the screen behind the
// dialog from the accessibility tree, so each waits for the dialog's own text, and none has a
// panel to wait for.
const END_DIALOGS: Readonly<Record<string, readonly [string, string]>> = {
  'end-question': ['¿Quieres terminar el lote?', 'Respondiste las 40 secuencias del lote'],
  'end-read-failed': ['¿Quieres terminar el lote?', 'PACHA no pudo contar tus respuestas.'],
  'end-needs-connection': [
    '¿Quieres terminar el lote?',
    'Terminar el lote necesita conexión. PACHA no terminó nada y tu asignación sigue abierta.',
  ],
  'batch-ended': ['¡Terminaste tu lote!', 'quedó Completada'],
  doubt: ['¿Qué te hace dudar?', 'Enviar a los expertos'],
  'doubt-saved': ['Guardada', 'Tu duda ya está con los expertos.'],
  'blank-over-proposals': ['Guardada', 'Las propuestas del detector quedan registradas'],
  'comment-confirm': ['¿Guardamos este comentario?', 'Lo leerá la coordinación.'],
  replaced: ['Tu asignación se cerró: una coordinadora te reemplazó', 'cuentan'],
  cancelled: ['La coordinadora canceló tu lote', 'preparo otro lote'],
  freed: ['La coordinadora liberó parte de tu lote', 'Te quedan 57 por responder.'],
  'completed-by-others': ['Tu asignación quedó Completada', 'PACHA liberó 1,8 GB'],
  restricted: ['Ya no se pide un campo en tu lote', 'tu bandeja de salida'],
  'to-send': ['Por enviar', 'llevas 1 h 05 min sin conexión'],
  'room-needed': ['10 secuencias esperan sus fotos', 'Seguir anotando'],
  'handed-back': [
    'Tu asignación se cerró: devolviste el lote desde otra computadora',
    'pierdes lo que no guardaste',
  ],
};

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the popover opens at once and the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// The frame fills the page, so the focus leaves for the page's body, and the first Tab reaches
// the skip link, the first control of the page.
async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

// Presses Tab until the control holds the focus, and fails after sixty presses.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 60; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

// The canvas reads its sequence and its file after the first paint, so each check waits for
// the text or the medium that the state shows, and for the photo's pixels.
async function settled(page: Page, state: string): Promise<void> {
  const endDialog = END_DIALOGS[state];
  if (endDialog !== undefined) {
    const [name, text] = endDialog;
    await expect(page.getByRole('dialog', { name })).toContainText(text);
    // The words of the doubt are typed one by one, and a textarea's value is no text content.
    if (state === 'doubt') {
      await expect(page.getByRole('textbox', { name: /^Tu duda/u })).toHaveValue(
        'Parece macho, pero la foto es oscura.',
      );
    }
    await page.waitForFunction(() => document.getAnimations().length === 0);
    return;
  }
  const ready: Record<string, string> = {
    recovered: 'Recuperamos tu trabajo sin guardar',
    // The mark of the hole stands on the animal's bar, under the first photo.
    'box-gone': 'ya no se ve foto',
    'box-split': 'Dividiste la pista',
    'does-not-open': 'Esta foto no se abre.',
    'in-the-bin': 'Esta foto está en la Papelera.',
    erased: 'borrado',
    'nothing-left': 'No te quedan secuencias por responder en este lote.',
    'core-unavailable': 'Volver a intentarlo',
    // The dialog hides the screen behind it from the accessibility tree, so these two states wait
    // for its text and for the photo's pixels through the page's own elements.
    saved: 'Esto respondiste en esta secuencia. Te faltan 105.',
    'blank-saved': 'Respondiste vacía: no hay ningún animal. Te faltan 105.',
    'moving-on': 'Buscando la próxima secuencia…',
    'animal-frames': 'Cuadro 1 de 2',
    'recompute-refused': 'No se pudo pedir el recálculo.',
    person: 'Es el equipo instalando, revisando o retirando la cámara',
    offline: 'Seguir con KUY26-0625-a71f',
    reminded: 'sin conexión.',
    'fetching-again': 'otra vez desde la nube',
    'photo-waits': 'Esta foto espera la conexión.',
    'sent-to-repair': 'fue a reparación',
    'earlier-offered': 'Mis respuestas',
    'earlier-answering': 'Respondes de nuevo esta secuencia.',
  };
  // The answer panel reads its fields after the first paint, so each state of the panel waits
  // for the text that only that state shows. A story whose play function makes several clicks
  // waits for the text of its last click, since axe reads a chip while its state still changes.
  const panel: Record<string, string> = {
    answering: 'Sexo: No se ve',
    'earlier-answer': 'Si respondes de nuevo',
    'earlier-elsewhere': 'este lote no pregunta: hecho',
    'earlier-in-repair': 'Esta secuencia está en reparación',
    'earlier-needs': 'faltan 2 respuestas que coincidan',
    'earlier-needs-failed': 'Volver a intentarlo',
    'earlier-read-failed': 'Volver a intentarlo',
    'earlier-answer-gone': 'Ya no tienes una respuesta actual en esa secuencia.',
    'earlier-not-in-batch': 'Esa secuencia no la respondiste con este lote.',
    'species-done': 'Especie resuelta',
    'field-done': 'Este campo ya está resuelto: PACHA no te lo pregunta.',
    'people-and-vehicles':
      'Una persona o un vehículo no lleva especie, sexo, edad ni comportamiento.',
    'no-tracks': 'Esta secuencia no tiene pistas.',
    'fields-unreadable': 'PACHA no pudo leer los campos de tu lote.',
    'save-failed': 'No se guardó tu respuesta. Falta responder un campo en alguna pista.',
    'missing-answer':
      'Falta responder «Qué hace» y «Sexo». Elige un valor, «No se ve» o marca una duda: todavía no se guardó nada.',
    'flagged-species': 'Tu duda dice «No lo sé»',
    'coarser-rank': 'Mustelidae · familia · tu respuesta',
    'raised-count': 'Cuántos 7, más que las pistas',
    proposals: 'Dos modelos, dos opiniones',
    'agreed-proposals': 'Tu respuesta, campo por campo',
    preparing: 'Preparando las propuestas de esta secuencia… 2 de 6: pistas',
    'preparation-unreadable': 'Sin pistas todavía: PACHA aún no sabe',
    blind: 'Lote a ciegas',
    'recompute-ready': 'Esta secuencia no tiene pistas.',
    recomputing: 'Recalculando las propuestas…',
    recomputed: 'Recalculada: umbral 0,10, copia con más brillo',
    'recompute-nothing': 'El recálculo terminó sin propuestas nuevas.',
    'recompute-failed': 'El recálculo no terminó. Puedes pedirlo otra vez.',
    'box-chosen': 'Caja en este cuadro',
    'box-send-stretch': 'Animal nuevo',
    'box-one-image': 'Tramo de una sola imagen',
    'box-join': 'Unir estos 2 animales',
  };
  const text = ready[state];
  const dialog = DIALOG_STATES[state];
  if (dialog !== undefined) {
    await expect(page.getByRole('dialog', { name: dialog })).toBeVisible();
    if (text !== undefined) {
      await expect(page.getByText(text)).toBeVisible();
    }
    await expect
      .poll(() =>
        page
          .locator('.annotate-stage__medium')
          .first()
          .evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth),
      )
      .toBeGreaterThan(0);
  } else if (text !== undefined) {
    await expect(page.getByText(text).first()).toBeVisible();
    // The question covers the canvas until the story's play function closes it with «Revisar mis
    // respuestas», and the button that asks again shows only then.
    if (state === 'nothing-left') {
      await expect(page.getByRole('button', { name: 'Terminar el lote' })).toBeFocused();
    }
    // The first read of the sequence shows the same text, so the state waits for the count that
    // only the read after the save gives: 105 sequences left, where the first read gave 106.
    if (state === 'moving-on') {
      await expect(page.getByText('105 por responder').first()).toBeVisible();
    }
  } else if (state === 'box-suggestion' || state === 'box-filling') {
    // The play function of each story ends on a frame of the clip, whose suggested box is the
    // last thing that it waits for.
    await expect(
      page.getByRole('button', { name: 'Sugerencia para Animal 1, sin guardar' }),
    ).toBeVisible();
  } else if (
    state === 'earlier-not-in-batch' ||
    state === 'earlier-read-failed' ||
    state === 'earlier-answer-gone'
  ) {
    // No sequence of hers shows, so no photo does.
    await expect(page.getByRole('button', { name: 'Volver al lote' })).toBeVisible();
  } else if (state === 'clip') {
    await expect(page.getByRole('button', { name: 'Reproducir el video' })).toBeEnabled();
  } else {
    const photo = page.getByRole('img', { name: state === 'brightness' ? /^Foto 3/ : /^Foto 1/ });
    await expect(photo).toBeVisible();
    await expect
      .poll(() => photo.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth))
      .toBeGreaterThan(0);
    if (state === 'brightness') {
      await expect(page.getByRole('switch', { name: 'Igualar las fotos de noche' })).toBeChecked();
      await expect(page.getByText('+10')).toBeVisible();
      await expect(page.locator('.annotate-stage__lens')).toBeVisible();
    }
  }
  // The states without a sequence draw no panel, and the dialog hides it.
  const panelText = panel[state];
  if (
    state !== 'nothing-left' &&
    state !== 'core-unavailable' &&
    state !== 'moving-on' &&
    state !== 'offline' &&
    DIALOG_STATES[state] === undefined
  ) {
    await expect(
      panelText === undefined
        ? page.getByRole('region', { name: 'Especie' })
        : page.getByText(panelText).first(),
    ).toBeVisible();
  }
  // The results group shows after the first letter, while the play function still types «aguila».
  if (state === 'searching') {
    await expect(
      page
        .getByRole('radiogroup', { name: 'Resultados de la búsqueda' })
        .getByRole('radio', { name: /Águila mora/u }),
    ).toBeVisible();
  }
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

// The canvas keeps its photo and its bar «Foto 1 de 3 · 1×» in the window whatever the panel
// holds, so a panel that stretches the screen fails here and never enters a baseline. `settled`
// waits for texts only, and `toBeVisible` passes for an element below the fold (frame 46:841,
// D-1117).
async function stageIsInTheWindow(page: Page, state: string): Promise<void> {
  // These stories end on a frame of the clip, which has no photo and no «Foto 1 de 3».
  if (['box-split', 'box-suggestion', 'box-filling'].includes(state)) {
    await expect(page.locator('video.annotate-stage__medium')).toBeInViewport({ ratio: 1 });
    return;
  }
  const number = state === 'brightness' ? '3' : '1';
  await expect(page.getByRole('img', { name: new RegExp(`^Foto ${number}`, 'u') })).toBeInViewport({
    ratio: 1,
  });
  await expect(page.getByText(`Foto ${number} de 3 · 1×`, { exact: true })).toBeInViewport({
    ratio: 1,
  });
}

for (const state of STATES) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 960 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    const results = await scanAccessibility(page);

    expect(results.violations).toEqual([]);
  });
}

for (const state of [
  'sequence',
  'answering',
  'doubt',
  'comment-confirm',
  'replaced',
  'offline',
  'flagged-species',
  'coarser-rank',
  'people-and-vehicles',
  'saved',
  'save-failed',
  'end-question',
  'batch-ended',
  'missing-answer',
  'second-look',
  'shortcuts',
  'proposals',
  'preparing',
  'guide-proposals',
  'recompute',
  'recomputed',
  'earlier-answer',
  'earlier-needs',
] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 960 });
    await openStory(page, origin, storyIds, `${STORY}${state}`, 'oscuro');
    await settled(page, state);

    const results = await scanAccessibility(page);

    expect(results.violations).toEqual([]);
  });
}

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 960 });
      await openStory(page, origin, storyIds, `${STORY}${state}`);
      await settled(page, state);
      // The dialog hides the stage from the accessibility tree and covers it with a veil, so the
      // frame's baseline of the dialog holds no check of the photo's place.
      // The person state rests at the camera setup mark. In the other five states of task WS12,
      // the stage holds no photo, or a band or the reminder pushes it down on a narrow window.
      const rests = [
        'person',
        'offline',
        'reminded',
        'fetching-again',
        'sent-to-repair',
        'photo-waits',
      ].includes(state);
      // Below 1024 px the needs of an earlier sequence lie below the fold, under the photo, and the
      // heading that took the focus scrolls the screen to them.
      // Below 1024 px the line with «Cancelar» and the warning of a removal lies under the photo,
      // and where the press left the screen varies, so the baseline scrolls to that line.
      if (state === 'earlier-answering' && width < 1024) {
        await page.getByText('Respondes de nuevo esta secuencia.').evaluate((line) => {
          line.parentElement?.scrollIntoView({ block: 'center' });
        });
      } else if (state === 'earlier-needs' && width < 1024) {
        await expect(
          page.getByRole('heading', { name: 'Lo que falta para ser Final' }),
        ).toBeInViewport();
      } else if (!rests && DIALOG_STATES[state] === undefined && END_DIALOGS[state] === undefined) {
        await stageIsInTheWindow(page, state);
      }
      // Below 1024 px the whole screen scrolls, and the story rests at its head, where the photo
      // shows and the raised count lies below the fold, under the footer. The baseline of the
      // count shows the box that holds it, so a drawing of the stepper that breaks changes the
      // baseline. A trial hover fails when the footer covers the stepper.
      if (state === 'raised-count' && width < 1024) {
        await page.getByRole('region', { name: 'Tu respuesta' }).evaluate((box) => {
          box.scrollIntoView({ block: 'center' });
        });
        await page.getByRole('spinbutton', { name: 'Cuántos' }).hover({ trial: true });
      }
      // The card «Especie» lies below the fold of the panel, and these two baselines show what it
      // draws, as frames 182:15693 and 182:16238 draw it, so the card scrolls to the top of the
      // panel, or of the screen below 1024 px, after the check of the photo's place.
      if (state === 'flagged-species' || state === 'coarser-rank') {
        await page.getByRole('region', { name: 'Especie' }).evaluate((card) => {
          card.scrollIntoView({ block: 'start' });
        });
      }
      // The docs page says that the crumbs read whole from 1024 px, so the button «Atajos» may not
      // take their room.
      if (state === 'sequence' && width >= 1024) {
        const cut = await page
          .locator('.crumbs__level, .crumbs__current')
          .evaluateAll((crumbs) =>
            crumbs
              .filter((crumb) => crumb.scrollWidth > crumb.clientWidth)
              .map((crumb) => crumb.textContent),
          );
        expect(cut, 'the crumbs that end in an ellipsis').toEqual([]);
      }

      // UC-02 V18.1: each part of the guide points at its place, at every width.
      if (state.startsWith('guide-')) {
        await expect(page.locator('.guide__spot')).toBeVisible();
      }

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

test('an annotator changes an earlier answer with the keyboard alone (UC-02 V10)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}earlier-offered`);
  await expect(page.getByRole('button', { name: 'Ver mis respuestas de este lote' })).toBeVisible();
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('button', { name: 'Ver mis respuestas de este lote' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Tu respuesta actual' })).toBeFocused();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
  await page.keyboard.press('a');
  await expect(page.getByText('Respondes de nuevo esta secuencia.')).toBeFocused();
  // The key 1 picks the first species of the short list for the selected animal.
  await expect(page.getByRole('radio', { name: /Tapir de montaña/u }).first()).toBeVisible();
  await page.keyboard.press('1');
  await page.keyboard.press('a');
  const saved = page.getByRole('dialog');
  await expect(saved.getByRole('button', { name: /^Ver lo que falta/u })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Lo que falta para ser Final' })).toBeFocused();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
  await tabTo(page, page.getByRole('button', { name: 'Seguir con el lote' }));
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Lo que falta para ser Final' })).toHaveCount(0);
});

test('an annotator looks through a sequence and brightens a photo with the keyboard alone (UC-02 step 2)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}sequence`);
  await settled(page, 'sequence');
  await startAtTheTop(page);

  const next = page.getByRole('button', { name: 'Foto o video siguiente' });
  await tabTo(page, next);
  await page.keyboard.press('Enter');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('img', { name: /^Foto 3 de 3/ })).toBeVisible();
  await tabTo(page, page.getByRole('button', { name: 'Acercar' }));
  await page.keyboard.press('Enter');
  await expect(page.getByText('125 %')).toBeVisible();
  await page.keyboard.press('c');
  const card = page.getByRole('dialog', { name: 'Brillo y contraste' });
  await expect(card).toBeVisible();
  await tabTo(page, card.getByRole('slider', { name: 'Brillo' }));
  await page.keyboard.press('ArrowRight');
  await expect(card.getByText('+1')).toBeVisible();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
  await page.keyboard.press('Escape');

  await expect(card).toHaveCount(0);
  // The focus returns to the control that opened the card (WCAG 2.2, criterion 2.4.3).
  await expect(page.getByRole('button', { name: 'Brillo y contraste' })).toBeFocused();
});

test('an annotator answers a sequence field by field with the keyboard alone (UC-02 step 3)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}sequence`);
  await settled(page, 'sequence');
  await startAtTheTop(page);

  // She marks the three animals, then «/» moves the focus to the search of the species.
  await tabTo(page, page.getByRole('button', { name: 'Marcar todas' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Quitar todas' })).toBeVisible();
  await page.keyboard.press('/');
  const search = page.getByRole('searchbox', { name: 'Buscar en toda la lista' });
  await expect(search).toBeFocused();
  await page.keyboard.type('puma');
  const results = page.getByRole('radiogroup', { name: 'Resultados de la búsqueda' });
  await tabTo(page, results.getByRole('radio', { name: /Puma/ }));
  await page.keyboard.press('Space');
  await expect(page.getByText('Cuántos 3, de las pistas')).toBeVisible();

  // The behaviour takes several values: each Space toggles the one that has the focus.
  const behaviour = page.getByRole('toolbar', { name: 'Qué hace' });
  await tabTo(page, behaviour.getByRole('button', { name: 'Camina' }));
  await page.keyboard.press('Space');
  await expect(behaviour.getByRole('button', { name: 'Camina' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  // The focus follows each arrow key a moment later, so each step waits for its target.
  await page.keyboard.press('ArrowRight');
  await expect(behaviour.getByRole('button', { name: 'Corre' })).toBeFocused();
  await page.keyboard.press('ArrowRight');
  await expect(behaviour.getByRole('button', { name: 'Come' })).toBeFocused();
  await page.keyboard.press('Space');
  await expect(behaviour.getByRole('button', { name: 'Camina' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expect(behaviour.getByRole('button', { name: 'Come' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );

  // The sex takes one value. Radix's radio group chooses the option that an arrow key moves
  // the focus to only while the key is still down, so the key stays down until the focus moved.
  const sex = page.getByRole('radiogroup', { name: 'Sexo' });
  await tabTo(page, sex.getByRole('radio', { name: 'Macho' }));
  await page.keyboard.press('Space');
  await expect(sex.getByRole('radio', { name: 'Macho' })).toBeChecked();
  await page.keyboard.down('ArrowRight');
  await expect(sex.getByRole('radio', { name: 'Hembra' })).toBeFocused();
  await page.keyboard.up('ArrowRight');
  await expect(sex.getByRole('radio', { name: 'Hembra' })).toBeChecked();

  await expect(page.getByLabel('Acciones de la secuencia')).toContainText(
    'Especie, Cuántos, Qué hace, Sexo',
  );
  await expect(page.getByLabel('Acciones de la secuencia')).not.toContainText('Falta');
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
});

test('an annotator sends a doubt about her animals with the keyboard alone (UC-02 V4)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}sequence`);
  await settled(page, 'sequence');
  await startAtTheTop(page);
  const all = page.getByRole('button', { name: 'Marcar todas' });
  await tabTo(page, all);
  await page.keyboard.press('Enter');

  await tabTo(page, page.getByRole('button', { name: /^Duda/u }));
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: '¿Qué te hace dudar?' });
  // The chips are one group of toggles: the arrow keys move between them, and Space chooses.
  const species = dialog.getByRole('button', { name: 'Especie' });
  await tabTo(page, species);
  const rest = dialog.getByRole('button', { name: 'Todo lo que no respondiste' });
  for (let presses = 0; presses < 6; presses += 1) {
    await page.keyboard.press('ArrowRight');
    if (await rest.evaluate((element) => element === document.activeElement)) {
      break;
    }
  }
  await expect(rest).toBeFocused();
  await page.keyboard.press('Space');
  await expect(rest).toHaveAttribute('aria-pressed', 'true');
  await tabTo(page, dialog.getByRole('textbox', { name: /^Tu duda/u }));
  await page.keyboard.type('La foto es muy oscura.');
  await tabTo(page, dialog.getByRole('button', { name: 'Enviar a los expertos' }));
  await page.keyboard.press('Enter');

  // With every field answered by the doubt, the answer saves at once (UC-02 V4 step 3).
  await expect(page.getByRole('dialog', { name: 'Guardada' })).toBeVisible();
});

test('an annotator flags a species she cannot name and answers a coarser rank with the keyboard alone (UC-02 V2 and V3)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}sequence`);
  await settled(page, 'sequence');
  await startAtTheTop(page);

  // «Duda» opens the question of which fields she doubts, and Escape leaves it (UC-02 V4).
  const doubt = page.getByRole('button', { name: /^Duda/u });
  await tabTo(page, doubt);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog', { name: '¿Qué te hace dudar?' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(doubt).toBeFocused();

  // The row of the species flags the selected animal with the Space key (UC-02 V2).
  const flag = page.getByRole('button', { name: 'No sé qué animal es' });
  await tabTo(page, flag);
  await page.keyboard.press('Space');
  await expect(flag).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByText(/^Tu duda dice «No lo sé»/u)).toBeVisible();

  // The same row takes the flag off with the Space key.
  await tabTo(page, flag);
  await page.keyboard.press('Space');
  await expect(flag).toHaveAttribute('aria-pressed', 'false');
  await expect(page.getByText(/^Tu duda dice «No lo sé»/u)).toHaveCount(0);

  // «/» moves the focus to the search, and a family found there is a coarser answer.
  await page.keyboard.press('/');
  await expect(page.getByRole('searchbox', { name: 'Buscar en toda la lista' })).toBeFocused();
  await page.keyboard.type('mustelidae');
  const results = page.getByRole('radiogroup', { name: 'Resultados de la búsqueda' });
  await tabTo(page, results.getByRole('radio', { name: /Comadrejas y afines/u }));
  await page.keyboard.press('Space');
  await expect(page.getByText('Mustelidae · familia · tu respuesta')).toBeVisible();
  await expect(page.getByText(/^Tu respuesta es de un rango más alto/u)).toBeVisible();
  await expect(flag).toHaveAttribute('aria-pressed', 'false');
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
});

test('an annotator saves her answer and meets the next sequence with the keyboard alone (UC-02 steps 3 and 4)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}ready-to-save`);
  await settled(page, 'sequence');
  await startAtTheTop(page);

  // She marks the three animals and answers three fields, as in the journey of the panel.
  await tabTo(page, page.getByRole('button', { name: 'Marcar todas' }));
  await page.keyboard.press('Enter');
  await page.keyboard.press('/');
  await page.keyboard.type('puma');
  const results = page.getByRole('radiogroup', { name: 'Resultados de la búsqueda' });
  await tabTo(page, results.getByRole('radio', { name: /Puma/ }));
  await page.keyboard.press('Space');
  const behaviour = page.getByRole('toolbar', { name: 'Qué hace' });
  await tabTo(page, behaviour.getByRole('button', { name: 'Camina' }));
  await page.keyboard.press('Space');
  const sex = page.getByRole('radiogroup', { name: 'Sexo' });
  await tabTo(page, sex.getByRole('radio', { name: 'Macho' }));
  await page.keyboard.press('Space');
  await expect(sex.getByRole('radio', { name: 'Macho' })).toBeChecked();

  // The key A saves while the focus is in the panel, and the confirmation takes the focus.
  await page.keyboard.press('a');
  const saved = page.getByRole('dialog', { name: 'Guardada' });
  await expect(saved).toBeVisible();
  await expect(saved).toContainText('Puma');
  await expect(saved).toContainText('3, de las pistas');
  const next = saved.getByRole('button', { name: 'Siguiente secuencia', exact: true });
  await expect(next).toBeFocused();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);

  // Frame 51:2451 gives the button no letter key, so the keyboard reaches it by focus: Tab moves
  // to the cross and Shift+Tab back, and Enter shows the next sequence. The screen then takes the
  // focus, so its keys work at once.
  await page.keyboard.press('Tab');
  await expect(saved.getByRole('button', { name: 'Cerrar el diálogo' })).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(next).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(saved).toHaveCount(0);
  await expect(page.getByRole('checkbox', { name: /Animal 1/ })).toBeVisible();
  await expect(page.getByRole('checkbox', { name: /Animal 2/ })).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'Anotar una secuencia' })).toBeFocused();

  // «No hay animal» answers the new sequence with the key B, and Escape leaves the dialog.
  await page.keyboard.press('b');
  await expect(
    page.getByRole('dialog', { name: 'Guardada' }).getByText(/Respondiste vacía/u),
  ).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('an annotator raises a count and decides on the second look with the keyboard alone (UC-02 step 3, E5)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}ready-to-raise`);
  await settled(page, 'sequence');
  await startAtTheTop(page);

  // She marks the three animals and chooses the tapir for all of them.
  await tabTo(page, page.getByRole('button', { name: 'Marcar todas' }));
  await page.keyboard.press('Enter');
  await page.keyboard.press('/');
  await page.keyboard.type('tapir');
  const results = page.getByRole('radiogroup', { name: 'Resultados de la búsqueda' });
  await tabTo(page, results.getByRole('radio', { name: /Tapir/ }));
  await page.keyboard.press('Space');
  await expect(page.getByText('Cuántos 3, de las pistas')).toBeVisible();

  // «Es un grupo más grande» starts a count one above the tracks and gives its box the focus,
  // and the arrow key raises the count from 4 to 7.
  await tabTo(page, page.getByRole('button', { name: 'Es un grupo más grande' }));
  await page.keyboard.press('Enter');
  const count = page.getByRole('spinbutton', { name: 'Cuántos' });
  await expect(count).toBeFocused();
  await expect(count).toHaveValue('4');
  for (let steps = 0; steps < 3; steps += 1) {
    await page.keyboard.press('ArrowUp');
  }
  await expect(page.getByText('Cuántos 7, más que las pistas')).toBeVisible();

  // The check asks for a second look. The focus starts on «Revisar la cuenta», so Enter saves
  // nothing and returns her to the count.
  await tabTo(page, page.getByRole('button', { name: /^Listo, siguiente/ }));
  await page.keyboard.press('Enter');
  const look = page.getByRole('dialog', { name: 'Mira otra vez la cuenta' });
  await expect(look).toBeVisible();
  await expect(look.getByRole('button', { name: /^Revisar la cuenta/ })).toBeFocused();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
  await page.keyboard.press('Enter');
  await expect(look).toHaveCount(0);
  await expect(count).toBeFocused();
  await expect(count).toHaveValue('7');

  // She asks to save again and keeps the count with Shift+Tab and Enter.
  await tabTo(page, page.getByRole('button', { name: /^Listo, siguiente/ }));
  await page.keyboard.press('Enter');
  await expect(look).toBeVisible();
  await page.keyboard.press('Shift+Tab');
  await expect(look.getByRole('button', { name: /^Guardar con 7/ })).toBeFocused();
  await page.keyboard.press('Enter');
  const saved = page.getByRole('dialog', { name: 'Guardada' });
  await expect(saved).toBeVisible();
  await expect(saved.getByText('7', { exact: true })).toBeVisible();
});

test('an annotator opens the keys of the screen and leaves them with the keyboard alone (UC-02)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}sequence`);
  await settled(page, 'sequence');
  await startAtTheTop(page);

  const button = page.getByRole('button', { name: 'Atajos de teclado' });
  await tabTo(page, button);
  await page.keyboard.press('Enter');

  const dialog = page.getByRole('dialog', { name: 'Atajos de teclado' });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText('1 … 9')).toBeVisible();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
  await page.keyboard.press('Escape');

  await expect(dialog).toHaveCount(0);
  // The focus returns to the control that opened the dialog (WCAG 2.2, criterion 2.4.3).
  await expect(button).toBeFocused();
});

test('an annotator passes the guide and accepts what agrees with the keyboard alone (UC-02 V5 and V18)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}guide-photos`);
  await settled(page, 'guide-photos');

  // The amber button holds the focus at each step, so Enter walks the five parts.
  for (let step = 1; step <= 5; step += 1) {
    await expect(page.getByRole('dialog')).toContainText(`Paso ${String(step)} de 5`);
    await page.keyboard.press('Enter');
  }
  await expect(page.getByRole('dialog')).toHaveCount(0);

  const accept = page.getByRole('button', { name: 'Aceptar lo que coincide (2)' });
  await tabTo(page, accept);
  await page.keyboard.press('Enter');

  const proposals = page.getByRole('region', { name: 'Propuestas de los modelos' });
  await expect(proposals.getByText('aceptada', { exact: true })).toHaveCount(2);
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
});

test('an annotator accepts proposals, takes them back with Ctrl+Z and marks another species with the keyboard alone (UC-02 V5 step 4)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}proposals`);
  await settled(page, 'proposals');
  await startAtTheTop(page);

  const accept = page.getByRole('button', { name: 'Aceptar lo que coincide (2)' });
  await tabTo(page, accept);
  await page.keyboard.press('Enter');
  const proposals = page.getByRole('region', { name: 'Propuestas de los modelos' });
  await expect(proposals.getByText('aceptada', { exact: true })).toHaveCount(2);

  await page.keyboard.press('Control+z');
  await expect(proposals.getByText('aceptada', { exact: true })).toHaveCount(0);

  await tabTo(page, page.getByRole('button', { name: 'Marcar todas' }));
  await page.keyboard.press('Enter');
  await page.keyboard.press('/');
  await page.keyboard.type('puma');
  const puma = page
    .getByRole('radiogroup', { name: 'Resultados de la búsqueda' })
    .getByRole('radio', { name: /Puma/ });
  await tabTo(page, puma);
  await page.keyboard.press('Space');
  await expect(puma).toBeChecked();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
});

test('an annotator ends her batch with the keyboard alone (UC-02 V12)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}ready-to-end`);
  const question = page.getByRole('dialog', { name: '¿Quieres terminar el lote?' });
  await expect(question).toContainText('Respondiste las 40 secuencias del lote');

  // The focus starts on the amber «Revisar mis respuestas», so Enter does not end the batch. It
  // closes the question, and the focus goes to the button that asks it again.
  await expect(question.getByRole('button', { name: 'Revisar mis respuestas' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(question).toHaveCount(0);
  const again = page.getByRole('button', { name: 'Terminar el lote' });
  await expect(again).toBeFocused();
  await expect(page.getByText('No te quedan secuencias por responder en este lote.')).toBeVisible();

  // Enter on that button asks again, and Shift+Tab moves from the amber button to «Terminar el
  // lote», which ends the batch.
  await page.keyboard.press('Enter');
  await expect(question).toBeVisible();
  await expect(question.getByRole('button', { name: 'Revisar mis respuestas' })).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(question.getByRole('button', { name: 'Terminar el lote' })).toBeFocused();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
  await page.keyboard.press('Enter');

  // «Lote terminado» puts the focus on the amber «Tomar otro lote» and holds it: Escape closes
  // nothing, and Shift+Tab reaches «Volver al inicio».
  const ended = page.getByRole('dialog', { name: '¡Terminaste tu lote!' });
  await expect(ended).toContainText('quedó Completada');
  await expect(ended.getByRole('button', { name: 'Tomar otro lote' })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(ended).toBeVisible();
  await page.keyboard.press('Shift+Tab');
  await expect(ended.getByRole('button', { name: 'Volver al inicio' })).toBeFocused();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
});

test('an annotator asks for the proposals again and goes on to the new animal with the keyboard alone (UC-02 V16)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}recompute-ready`);
  await settled(page, 'recompute-ready');
  await startAtTheTop(page);
  // A screen reader hears the first text of a live region only if the region is there before it.
  await expect(page.getByRole('status').and(page.locator('.recompute__status'))).toHaveCount(1);

  const tool = page.getByRole('button', { name: 'Recalcular propuestas' });
  await tabTo(page, tool);
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Recalcular las propuestas' });
  await expect(dialog).toBeVisible();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
  const brighter = dialog.getByRole('switch', { name: 'Usar una copia con más brillo' });
  await tabTo(page, brighter);
  await page.keyboard.press('Space');
  const confirm = dialog.getByRole('button', { name: 'Recalcular' });
  await tabTo(page, confirm);
  await page.keyboard.press('Enter');

  await expect(dialog).toHaveCount(0);
  await expect(page.getByText('Recalculando las propuestas…')).toBeVisible();
  const made = page.getByRole('list', { name: 'Propuestas del recálculo' });
  await expect(made.getByText('Recalculada: umbral 0,10, copia con más brillo')).toBeVisible();
  // She goes on to name the species of the animal that the recompute found.
  const choose = page.getByRole('button', { name: 'Elegir Especie de Animal 1' });
  await tabTo(page, choose);
  await page.keyboard.press('Enter');

  const species = page.getByRole('region', { name: 'Especie' });
  await expect(species.locator(':focus')).toHaveCount(1);
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);
});

test('an annotator of a blind batch draws a box and takes it back with the keyboard alone (UC-02 V1 and V17)', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, `${STORY}box-draft`);
  const draft = page.getByRole('button', { name: /^Caja nueva/u });
  await expect(draft).toBeVisible();
  await startAtTheTop(page);
  await tabTo(page, draft);
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('Enter');
  await expect(page.getByText(/^Dibujaste la caja/u)).toBeVisible();
  await page.keyboard.press('Control+z');
  await expect(page.getByText('Deshiciste el último cambio.')).toBeVisible();
});

// She marks the three animals and names them, which the fake core of the story keeps, so the
// footer then waits only for what she did not answer.
async function answerTheSpecies(page: Page): Promise<void> {
  await startAtTheTop(page);
  await tabTo(page, page.getByRole('button', { name: 'Marcar todas' }));
  await page.keyboard.press('Enter');
  await page.keyboard.press('/');
  await page.keyboard.type('puma');
  const results = page.getByRole('radiogroup', { name: 'Resultados de la búsqueda' });
  await tabTo(page, results.getByRole('radio', { name: /Puma/ }));
  await page.keyboard.press('Space');
  await expect(footerOf(page)).toContainText('Falta: Qué hace, Sexo');
}

// A footer inside the panel is no landmark in a browser, so the class names it.
const footerOf = (page: Page): Locator => page.locator('.annotate-footer');

test('an annotator sets a sequence aside and finds it again with her work, with the keyboard alone (UC-02 V11)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}keeping`);
  await settled(page, 'sequence');
  await answerTheSpecies(page);
  const later = page.getByRole('button', { name: 'Luego', exact: true });

  await tabTo(page, later);
  await page.keyboard.press('Enter');

  // The next sequence holds one animal and none of her answers, and it takes the focus.
  await expect(page.getByRole('checkbox', { name: /Animal 2/ })).toHaveCount(0);
  await expect(footerOf(page)).toContainText('Falta: Especie');
  await expect(page.getByRole('region', { name: 'Anotar una secuencia' })).toBeFocused();
  expect(await scanAccessibility(page)).toHaveProperty('violations', []);

  await tabTo(page, later);
  await page.keyboard.press('Enter');

  await expect(page.getByRole('checkbox', { name: /Animal 2/ })).toBeVisible();
  await expect(footerOf(page)).toContainText('Falta: Qué hace, Sexo');
  await expect(page.getByText('Recuperamos tu trabajo sin guardar')).toHaveCount(0);
});

test('an annotator closes the window in the middle of an answer and opens it again with her work (UC-02 E2)', async ({
  context,
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}keeping`);
  await settled(page, 'sequence');
  await answerTheSpecies(page);
  await page.close();

  const again = await context.newPage();
  await again.setViewportSize({ width: 1440, height: 960 });
  await openStory(again, origin, storyIds, `${STORY}keeping`);
  await settled(again, 'sequence');

  await expect(
    again.getByRole('status').filter({ hasText: 'Recuperamos tu trabajo' }),
  ).toBeVisible();
  await expect(footerOf(again)).toContainText('Falta: Qué hace, Sexo');
  expect(await scanAccessibility(again)).toHaveProperty('violations', []);
});
