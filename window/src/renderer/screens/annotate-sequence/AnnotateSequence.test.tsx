import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { AnnotateSequence, type AnnotateSequenceProps } from './AnnotateSequence.tsx';
import { failure } from './failure.ts';
import { FOOTER_KEYS } from './SequenceFooter.tsx';
import {
  type AnnotationCore,
  ANNOTATOR,
  ASSIGNMENT,
  BATCH,
  fileOf,
  FIRST_PHOTO,
  MEDIA,
  SEQUENCE,
  sequenceCore,
} from './fixtures.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { DOUBT_TEXTS } from './changes-texts.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import { FAILURE_TEXTS, TEXTS } from './texts.ts';

// Each medium's file is a few invented bytes; jsdom decodes no image, so any bytes serve.
const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));

// Radix's slider measures itself with ResizeObserver, which jsdom lacks.
class StillObserver {
  observe(): void {
    // jsdom draws nothing, so no size ever changes.
  }
  unobserve(): void {
    // Nothing is observed.
  }
  disconnect(): void {
    // Nothing is observed.
  }
}

// Radix's select captures the pointer and scrolls its list to the chosen option, and jsdom has
// neither, so the stand-ins exist only while a test, or the render before the tests, runs.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;

let made: string[] = [];
let revoked: string[] = [];

function standIn(): void {
  made = [];
  revoked = [];
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('innerWidth', 1440);
  vi.stubGlobal('ResizeObserver', StillObserver);
  // jsdom has no blob: addresses, so the test records each one that the stage makes and frees.
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: () => {
      const address = `blob:test/${String(made.length + 1)}`;
      made.push(address);
      return address;
    },
    revokeObjectURL: (address: string) => {
      revoked.push(address);
    },
  });
}

function restore(): void {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.unstubAllGlobals();
}

beforeEach(standIn);
afterEach(restore);

// Most tests here concern the canvas (UC-02 step 2). The core they arrange lists no field to answer,
// so the answer panel (UC-02 step 3, which AnswerPanel.test.tsx tests) draws no field card. The
// cards more than double the time that a test spends drawing the screen, and a loaded node then
// stretches a wait past the 1 s that it gets (rule 6 of docs/testing.md, D-1119). The tests of the
// footer and of the panel's keys arrange `sequenceCore(CONTENTS)`, which lists the fields.
function canvasCore(sequence: SequenceToAnswer | null = SEQUENCE): AnnotationCore {
  return sequenceCore(CONTENTS, sequence, []);
}

// The canvas opens inside the application frame, whose top bar draws the batch's progress that
// the screen hands up, and whose sidebar lies outside the screen's letter keys.
function arrange(
  api: AnnotationCore = canvasCore(),
  props: Partial<AnnotateSequenceProps> = {},
): AnnotationCore {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => (
        <AnnotateSequence annotator={ANNOTATOR} assignment={ASSIGNMENT} batch={BATCH} {...props} />
      ),
    },
  ]);
  render(<ApplicationFrame routes={routes} api={api} />);
  return api;
}

// A click on the stage gives the screen the focus, as a click on the photo does.
function focusTheCanvas(): void {
  screen.getByRole('region', { name: /^Vista de la secuencia/ }).focus();
}

function crumbsText(): readonly (string | null)[] {
  const crumbs = screen.getByRole('navigation', { name: 'Migas de pan' });
  return within(crumbs)
    .getAllByRole('listitem')
    .map((item) => item.textContent);
}

const LINE_1 = 'Foto 1 de 3 · 16 may 2025, 14:11:12 · KUY03 · 3 000 a 3 500 m';

// A file's first render of the canvas costs three to five times a later one: Node.js loads the
// modules, the JavaScript engine compiles the code, and jsdom builds its style and selector
// engines. On parallel checks under load, that cost pushed the first test's wait for the photo
// past testing-library's 1 s. One render before the tests pays most of that cost, so the first
// test's wait costs little more than a later one, and the first test waits for the photo as the
// later tests do. The render runs inside act, which carries the fake core's answers up to the
// photo without a timed wait (rule 12 of docs/testing.md, D-1119).
beforeAll(async () => {
  standIn();
  await renderWithAnswers(() => {
    arrange();
  });
  // The role query pays the first use of the role and name lookup that the tests' queries use,
  // and it fails here if act stops short of the photo.
  screen.getByRole('img', { name: LINE_1 });
  // vitest.setup.ts unmounts only after each test, so the first test would see two canvases.
  cleanup();
  restore();
});

describe('the canvas shows the next sequence of her assignment (UC-02 step 2)', () => {
  it('asks the core for her next sequence and the first medium of it', async () => {
    const api = arrange();

    expect(await screen.findByRole('img', { name: LINE_1 })).toHaveAttribute('src', 'blob:test/1');
    expect(api.calls.map((call) => call.path)).toEqual(
      expect.arrayContaining([
        '/annotation/get_next_sequence',
        '/annotation/count_sequences_left',
        '/media/get_medium',
      ]),
    );
    expect(api.calls.find((call) => call.path === '/annotation/get_next_sequence')?.input).toEqual({
      annotator: ANNOTATOR,
      assignment: ASSIGNMENT,
    });
    expect(api.calls.find((call) => call.path === '/media/get_medium')?.input).toEqual({
      member: ANNOTATOR,
      medium: FIRST_PHOTO.medium,
    });
  });

  it('writes the medium, its time, the station and the height band above it', async () => {
    arrange();

    // The text queries fold a no-break space into a space, and the role queries keep it.
    expect(await screen.findByText(LINE_1.replaceAll('\u00a0', ' '))).toBeVisible();
  });

  it('hands the top bar the batch, the sequence of 120, the paws and the count left', async () => {
    arrange();

    expect(await screen.findByText('106 por responder')).toBeVisible();
    // count_sequences_left counts the sequence on the canvas, so 106 left of 120 is the 15th.
    expect(crumbsText()).toEqual(['Anotar', `Lote ${BATCH.code}`, 'Secuencia 15 de 120']);
    expect(screen.getByRole('img', { name: 'Avance del lote: secuencia 15 de 120' })).toBeVisible();
    expect(screen.getByRole('banner')).toContainElement(screen.getByText('106 por responder'));
  });

  it.each([
    [120, 'Secuencia 1 de 120'],
    [119, 'Secuencia 2 de 120'],
    [1, 'Secuencia 120 de 120'],
  ])('with %i left, names the sequence on the canvas «%s»', async (left, text) => {
    arrange(
      canvasCore().answer('/annotation/count_sequences_left', {
        outcome: CallOutcome.Done,
        answer: left,
      }),
    );

    expect(await screen.findByText(text)).toHaveAttribute('aria-current', 'page');
  });

  it('leaves the paws out when the opening screen gives no batch', async () => {
    arrange(undefined, { batch: undefined });

    expect(await screen.findByText('106 por responder')).toBeVisible();
    expect(screen.queryByRole('img', { name: /Avance del lote/ })).toBeNull();
    expect(crumbsText()).toEqual(['Anotar']);
  });

  it('moves through the photos and the clip in order and frees each file it leaves', async () => {
    arrange();
    await screen.findByRole('img', { name: LINE_1 });
    const next = screen.getByRole('button', { name: TEXTS.nextMedium });

    await userEvent.click(next);
    expect(await screen.findByRole('img', { name: /^Foto 2 de 3/ })).toBeVisible();
    await userEvent.click(next);
    await userEvent.click(next);

    expect(await screen.findByLabelText(/^Video 1 de 1 · 16 may 2025, 14:11:15/)).toBeVisible();
    expect(next).toBeDisabled();
    expect(revoked).toEqual(['blob:test/1', 'blob:test/2', 'blob:test/3']);
    expect(screen.getByText('Video 1 de 1 · 1×')).toBeVisible();
  });

  it('keeps her speed on a clip that she leaves and opens again', async () => {
    arrange();
    await screen.findByRole('img', { name: LINE_1 });
    const next = screen.getByRole('button', { name: TEXTS.nextMedium });
    for (let press = 0; press < 3; press += 1) {
      await userEvent.click(next);
    }
    await screen.findByLabelText(/^Video 1 de 1/);

    await userEvent.click(screen.getByRole('combobox', { name: TEXTS.speed }));
    await userEvent.click(await screen.findByRole('option', { name: '2×' }));
    await userEvent.click(screen.getByRole('button', { name: TEXTS.previousMedium }));
    await screen.findByRole('img', { name: /^Foto 3 de 3/ });
    await userEvent.click(next);
    const clip = await screen.findByLabelText<HTMLVideoElement>(/^Video 1 de 1/);

    expect(clip.playbackRate).toBe(2);
    expect(clip.defaultPlaybackRate).toBe(2);
    expect(screen.getByText('Video 1 de 1 · 2×')).toBeVisible();
    expect(screen.getByRole('combobox', { name: TEXTS.speed })).toHaveTextContent('2×');
  });

  it('offers the speed only on a clip', async () => {
    arrange();

    await screen.findByRole('img', { name: LINE_1 });

    expect(screen.getByRole('combobox', { name: TEXTS.speed })).toBeDisabled();
  });

  it('starts at the first medium, where nothing lies before it', async () => {
    arrange();

    await screen.findByRole('img', { name: LINE_1 });

    expect(screen.getByRole('button', { name: TEXTS.previousMedium })).toBeDisabled();
    expect(screen.getByRole('button', { name: TEXTS.play })).toBeDisabled();
  });
});

describe('a medium that cannot show says why in its place (UC-02 E1, E14)', () => {
  it('says that a photo does not open when no reader decodes it', async () => {
    arrange(
      canvasCore().file(FIRST_PHOTO.medium, {
        outcome: CallOutcome.Done,
        answer: fileOf(FIRST_PHOTO, 'AAEC', false),
      }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent('Esta foto no se abre.');
  });

  it('says that a photo does not open when the core refuses to read it', async () => {
    arrange(canvasCore().file(FIRST_PHOTO.medium, { outcome: CallOutcome.CoreUnavailable }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Esta foto no se abre.');
  });

  it('says that a photo does not open when the window cannot decode it', async () => {
    arrange();
    const photo = await screen.findByRole('img', { name: LINE_1 });

    fireEvent.error(photo);
    // The window reads the file once more before it says that it does not open (UC-02 E1).
    await waitFor(() => {
      expect(screen.getByRole('img', { name: LINE_1 })).not.toBe(photo);
    });
    fireEvent.error(screen.getByRole('img', { name: LINE_1 }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Esta foto no se abre.');
  });

  it('marks a photo in the recycle bin and never asks for its file', async () => {
    const api = arrange(
      canvasCore({
        ...SEQUENCE,
        media: SEQUENCE.media.map((view, index) =>
          index === 0 ? { ...view, state: 'in the recycle bin' } : view,
        ),
      }),
    );

    expect(await screen.findByText('Esta foto está en la Papelera.')).toBeVisible();
    expect(api.calls.some((call) => call.path === '/media/get_medium')).toBe(false);
  });

  it('shows the mark «borrado» in the place of an erased photo', async () => {
    arrange(
      canvasCore({
        ...SEQUENCE,
        media: SEQUENCE.media.map((view, index) =>
          index === 0 ? { ...view, state: 'erased' } : view,
        ),
      }),
    );

    expect(await screen.findByText('borrado')).toBeVisible();
    expect(screen.getByText('Esta foto fue borrada.')).toBeInTheDocument();
  });
});

describe('the canvas reads no sequence when none waits or the core fails', () => {
  it('says that nothing is left when the core gives no sequence', async () => {
    arrange(canvasCore(null));

    expect(await screen.findByRole('heading', { name: TEXTS.nothingLeft })).toBeVisible();
  });

  it('offers to read again when the core does not answer, and reads again', async () => {
    const api = arrange(
      canvasCore().answer('/annotation/get_next_sequence', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    await screen.findByRole('heading', { name: FAILURE_TEXTS.noCore });
    api.answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: SEQUENCE });

    await userEvent.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByRole('img', { name: LINE_1 })).toBeVisible();
  });

  it.each([
    [403, FAILURE_TEXTS.role],
    [404, FAILURE_TEXTS.unknown],
    [501, FAILURE_TEXTS.notBuilt],
    [503, FAILURE_TEXTS.unavailable],
    [500, FAILURE_TEXTS.fault],
  ])('names the cause of a refusal with status %i', (status, text) => {
    const refusal = { status, body: {} } as never;

    expect(failure({ outcome: CallOutcome.Refused, refusal })).toBe(text);
  });

  it('names a call that the window did not send', () => {
    expect(failure({ outcome: CallOutcome.NotSent })).toBe(FAILURE_TEXTS.notSent);
  });
});

describe('the view tools change only what she sees (UC-02 step 2)', () => {
  it('zooms in by steps, stops at the fitted view and fits again', async () => {
    arrange();
    await screen.findByRole('img', { name: LINE_1 });
    const zoomOut = screen.getByRole('button', { name: TEXTS.zoomOut });
    expect(zoomOut).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: TEXTS.zoomIn }));
    await userEvent.click(screen.getByRole('button', { name: TEXTS.zoomIn }));
    expect(screen.getByText('150 %')).toBeVisible();
    await userEvent.click(zoomOut);
    expect(screen.getByText('125 %')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: TEXTS.fitLabel }));

    expect(screen.getByText('100 %')).toBeVisible();
  });

  it('turns the magnifier on and off with its button and with Z', async () => {
    arrange();
    await screen.findByRole('img', { name: LINE_1 });
    const lens = screen.getByRole('button', { name: TEXTS.magnifier });

    await userEvent.click(lens);
    expect(lens).toHaveAttribute('aria-pressed', 'true');
    focusTheCanvas();
    await userEvent.keyboard('z');

    expect(lens).toHaveAttribute('aria-pressed', 'false');
  });

  it('offers no magnifier on a clip', async () => {
    arrange();
    await screen.findByRole('img', { name: LINE_1 });
    const next = screen.getByRole('button', { name: TEXTS.nextMedium });
    for (let press = 0; press < 3; press += 1) {
      await userEvent.click(next);
    }

    await screen.findByLabelText(/^Video 1 de 1/);

    expect(screen.getByRole('button', { name: TEXTS.magnifier })).toBeDisabled();
    expect(screen.getByRole('button', { name: TEXTS.play })).toBeEnabled();
  });

  it('opens the brightness card with C and brightens the photo with its slider', async () => {
    arrange();
    const photo = await screen.findByRole('img', { name: LINE_1 });

    focusTheCanvas();
    await userEvent.keyboard('c');
    const card = await screen.findByRole('dialog', { name: TEXTS.brightness });
    const slider = within(card).getByRole('slider', { name: TEXTS.brightnessSlider });
    slider.focus();
    await userEvent.keyboard('{ArrowRight}{ArrowRight}');

    expect(photo).toHaveStyle({ filter: 'brightness(1.02)' });
    expect(within(card).getByText('+2')).toBeVisible();
    expect(within(card).getByRole('switch', { name: TEXTS.evenOut })).not.toBeChecked();
  });

  it('brightens the clip with the same slider and leaves its box unfiltered', async () => {
    arrange();
    await screen.findByRole('img', { name: LINE_1 });
    const next = screen.getByRole('button', { name: TEXTS.nextMedium });
    for (let press = 0; press < 3; press += 1) {
      await userEvent.click(next);
    }
    const clip = await screen.findByLabelText<HTMLVideoElement>(/^Video 1 de 1/);
    focusTheCanvas();
    await userEvent.keyboard('c');
    const card = await screen.findByRole('dialog', { name: TEXTS.brightness });
    within(card).getByRole('slider', { name: TEXTS.brightnessSlider }).focus();

    await userEvent.keyboard('{ArrowRight}{ArrowRight}');

    expect(clip).toHaveStyle({ filter: 'brightness(1.02)' });
    expect(clip.parentElement?.style.filter).toBe('');
  });

  it('filters the photo inside the magnifier and leaves its ring and shadow as drawn', async () => {
    arrange();
    const photo = await screen.findByRole('img', { name: LINE_1 });
    // jsdom decodes no image, so the photo states the size that the magnifier needs.
    Object.defineProperty(photo, 'naturalWidth', { value: 800 });
    Object.defineProperty(photo, 'naturalHeight', { value: 600 });
    await userEvent.click(screen.getByRole('button', { name: TEXTS.magnifier }));
    await userEvent.pointer({ target: photo, coords: { clientX: 0, clientY: 0 } });
    focusTheCanvas();
    await userEvent.keyboard('c');
    const card = await screen.findByRole('dialog', { name: TEXTS.brightness });
    within(card).getByRole('slider', { name: TEXTS.brightnessSlider }).focus();

    await userEvent.keyboard('{ArrowRight}{ArrowRight}');

    const box = photo.parentElement;
    const lens = box?.querySelector<HTMLElement>('.annotate-stage__lens');
    const enlarged = lens?.querySelector<HTMLElement>('.annotate-stage__lens-photo');
    expect(enlarged).toHaveStyle({ filter: 'brightness(1.02)' });
    expect(lens?.style.filter).toBe('');
    expect(box?.style.filter).toBe('');
  });

  it.each([
    [TEXTS.magnifier, TEXTS.magnifierHint],
    [TEXTS.brightness, TEXTS.brightnessTip],
  ])('says what «%s» is for when the keyboard reaches it', async (tool, purpose) => {
    arrange();
    await screen.findByRole('img', { name: LINE_1 });

    screen.getByRole('button', { name: tool }).focus();

    expect(await screen.findByRole('tooltip')).toHaveTextContent(purpose);
  });

  it('ignores her letter keys while the focus sits outside the screen', async () => {
    const core = arrange();
    await screen.findByRole('img', { name: LINE_1 });
    const sidebar = screen.getByRole('navigation', { name: 'Navegación principal' });
    within(sidebar).getByRole('button', { name: 'Anotar' }).focus();

    await userEvent.keyboard('czab');

    expect(screen.queryByRole('dialog', { name: TEXTS.brightness })).toBeNull();
    expect(screen.getByRole('button', { name: TEXTS.magnifier })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(core.calls.map((call) => call.path)).not.toContain(
      '/annotation/record_sequence_answers',
    );
  });
});

describe('the fixed footer shows the acts that its handlers give', () => {
  it('offers only «No hay animal» for a sequence with no animal to label', async () => {
    arrange(sequenceCore(CONTENTS, { ...SEQUENCE, tracks: [] }));

    await screen.findByRole('img', { name: LINE_1 });

    const footer = await screen.findByRole('contentinfo', { name: TEXTS.footerLabel });
    expect(
      within(footer)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual([`${TEXTS.blank}${FOOTER_KEYS.blank}`]);
  });

  it('shows «Listo, siguiente», «Duda» and «No hay animal» and no act that the screen does not give', async () => {
    arrange(sequenceCore(CONTENTS));
    await screen.findByRole('img', { name: LINE_1 });

    const footer = await screen.findByRole('contentinfo', { name: TEXTS.footerLabel });

    expect(
      within(footer)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual([
      `${TEXTS.done}${FOOTER_KEYS.done}`,
      `${TEXTS.doubt}${FOOTER_KEYS.doubt}`,
      `${TEXTS.blank}${FOOTER_KEYS.blank}`,
    ]);
    expect(footer).toHaveTextContent('Falta: Especie, Cuántos, Qué hace, Sexo');
  });

  it('shows her fields and each act, and the key D asks which fields she doubts', async () => {
    arrange(sequenceCore(CONTENTS), { onLater: vi.fn(), onHandBack: vi.fn() });
    await screen.findByRole('img', { name: LINE_1 });
    await screen.findByRole('region', { name: 'Especie' });

    focusTheCanvas();
    await userEvent.keyboard('d');

    await userEvent.click(
      within(screen.getByRole('dialog', { name: DOUBT_TEXTS.title })).getByRole('button', {
        name: DOUBT_TEXTS.cancel,
      }),
    );
    expect(screen.getByRole('button', { name: /Luego/ })).toBeVisible();
    expect(screen.getByRole('button', { name: /Devolver el lote/ })).toBeVisible();
  });

  it.each([
    ['the sequence without a number while its count is unread', true],
    ['nothing open before a sequence shows', false],
  ])('hands the hand-back %s (UC-05 step 1)', async (_case, shows) => {
    const onHandBack = vi.fn();
    const core = sequenceCore(CONTENTS).answer('/annotation/count_sequences_left', {
      outcome: CallOutcome.CoreUnavailable,
    });
    if (!shows) {
      core.answer('/annotation/get_next_sequence', { outcome: CallOutcome.CoreUnavailable });
    }
    arrange(core, { onHandBack });
    if (shows) {
      await screen.findByRole('img', { name: LINE_1 });
    }

    await userEvent.click(await screen.findByRole('button', { name: /Devolver el lote/u }));

    expect(onHandBack).toHaveBeenCalledWith(
      shows
        ? { kind: 'sequence', sequence: SEQUENCE.sequence, number: undefined }
        : { kind: 'none' },
    );
  });

  it('leaves a letter typed in a field as text', async () => {
    const core = arrange(sequenceCore(CONTENTS));
    await screen.findByRole('img', { name: LINE_1 });

    const search = await screen.findByRole('searchbox', { name: ANSWER_TEXTS.searchLabel });
    await userEvent.type(search, 'ab');

    expect(core.calls.map((call) => call.path)).not.toContain(
      '/annotation/record_sequence_answers',
    );
    await waitFor(() => {
      expect(search).toHaveValue('ab');
    });
  });
});
