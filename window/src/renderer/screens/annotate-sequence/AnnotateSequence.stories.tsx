/**
 * The states of the annotation canvas inside the application frame, with a fake core that
 * answers as UC-02's main scenario and its exceptions E1 and E14 do. The journeys of
 * `e2e/annotate-sequence.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, fireEvent, fn, userEvent, waitFor, within } from 'storybook/test';

import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { AnnotateSequence, type AnnotateSequenceProps } from './AnnotateSequence.tsx';
import {
  type AnnotationCore,
  ANNOTATOR,
  ASSIGNMENT,
  BATCH,
  contentOfDataAddress,
  countAboveTracks,
  endingCore,
  FIELD_IDS,
  FIELDS,
  fileOf,
  FINISHED_BATCH,
  FIRST_PHOTO,
  HeldCore,
  MEDIA,
  missingField,
  PERSON_TRACK,
  required,
  savingCore,
  SEQUENCE,
  SPECIES_CHOICES,
  sequenceCore,
  TRACKS,
  VEHICLE_TRACK,
} from './fixtures.ts';
import { keepingCore } from './kept-fixtures.ts';
import { EARLIER_ANSWERS, EARLIER_MEDIA, withEarlierAnswers } from './revise-fixtures.ts';
import { REVISE_TEXTS } from './revise-texts.ts';
import {
  assignmentIn,
  changesCore,
  notice,
  outboxOf,
  RepairingCore,
  waitOf,
  withChanges,
  exchangeOf,
  OTHER_BATCH,
  OtherBatchCore,
  RefetchingCore,
  stalled,
} from './changes-fixtures.ts';
import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { ALL_PARTS, PROPOSED, proposalsCore, RUNNING_STAGES } from './proposal-fixtures.ts';
import {
  GUIDE_TEXTS,
  type GuidePartName,
  PREVIEW_TEXTS,
  PROPOSAL_TEXTS,
  RECOMPUTE_TEXTS,
} from './proposal-texts.ts';
import { RecomputeCore, type RecomputeScript } from './recompute-fixtures.ts';
import { TEXTS } from './texts.ts';
import { BOXED, BOXED_TRACKS, boxCore, boxView, HER_TRACKS } from './track-fixtures.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import clipAddress from './fixtures/clip.webm?inline';
import dayAddress from './fixtures/day.png?inline';
import nightAddress from './fixtures/night.png?inline';

const DAY = contentOfDataAddress(dayAddress);
const NIGHT = contentOfDataAddress(nightAddress);
const CLIP = contentOfDataAddress(clipAddress);

// Each medium of the sequence with its own drawn file: two day photos, one night photo, a clip.
const CONTENTS: Readonly<Record<string, string>> = Object.fromEntries(
  MEDIA.map((view, index) => [view.medium, [DAY, DAY, NIGHT, CLIP][index] ?? DAY]),
);

interface StoryProps extends Omit<AnnotateSequenceProps, 'annotator' | 'assignment'> {
  /** The fake core of the story. */
  readonly api: LocalApi;
}

// The window's row «Anotar» opens the take-a-batch screen first and the canvas after a take, so
// the stories put a row that opens the canvas alone in its place: they show the canvas in its
// frame with no take before it.
const ANNOTATE_ID = screenId('anotar');

function AnnotateInFrame({ api, ...props }: StoryProps): ReactNode {
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(ANNOTATE_ID).map((route) =>
          route.id === ANNOTATE_ID
            ? {
                ...route,
                Screen: () => (
                  <AnnotateSequence {...props} annotator={ANNOTATOR} assignment={ASSIGNMENT} />
                ),
              }
            : route,
        ),
      ),
  );
  return (
    <ApplicationFrame
      routes={routes}
      api={api}
      person={{ name: 'Nora Salcedo', roles: 'Anotador', tone: AvatarTone.Leaf }}
    />
  );
}

const meta = {
  title: 'Screens/AnnotateSequence',
  component: AnnotateInFrame,
  parameters: { layout: 'fullscreen' },
  args: {
    api: sequenceCore(CONTENTS),
    batch: BATCH,
    onHandBack: fn(),
  },
  beforeEach: () => {
    window.location.hash = `#/${ANNOTATE_ID}`;
  },
} satisfies Meta<typeof AnnotateInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The first photo of the next sequence, with the batch's progress and the footer (UC-02 step 2). */
export const Sequence: Story = {};

/**
 * The first sequence of a session with work that she did not save, and the line of frame
 * 183:16443 that says PACHA recovered it (UC-02 E2).
 */
export const Recovered: Story = {
  args: {
    api: sequenceCore(CONTENTS, {
      ...SEQUENCE,
      tracks: SEQUENCE.tracks.map((track, index) =>
        index === 0
          ? {
              ...track,
              field_answers: [
                {
                  field: FIELD_IDS.species,
                  kind: 'value',
                  value: required(SPECIES_CHOICES[0]).value,
                  doubt: null,
                  origin: 'ChosenByAnnotator',
                  model: null,
                },
              ],
            }
          : track,
      ),
      kept: {
        comment: null,
        marked_camera_setup: false,
        raised_counts: [],
        time_on_screen: 'PT42S',
      },
    }),
  },
};

/**
 * A canvas whose fake core keeps her work as PACHA's core does, so a journey can press «Luego»
 * and close the window in the middle of an answer (UC-02 V11 and E2).
 */
export const Keeping: Story = {
  args: { api: keepingCore(CONTENTS) },
};

/**
 * The third photo, taken at night, as frame 47:2461 draws it: the card «Brillo y contraste» at
 * Brillo +24 and Contraste +10 with «Igualar las fotos de noche» on, and the magnifier's lens over
 * the photo.
 */
export const Brightness: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const next = await canvas.findByRole('button', { name: 'Foto o video siguiente' });
    await userEvent.click(next);
    await userEvent.click(next);
    const photo = await canvas.findByRole<HTMLImageElement>('img', { name: /^Foto 3 de 3/ });
    await waitFor(async () => {
      await expect(photo.naturalWidth).toBeGreaterThan(0);
    });
    await userEvent.click(canvas.getByRole('button', { name: 'Lupa' }));
    await userEvent.click(canvas.getByRole('button', { name: 'Brillo y contraste' }));
    const card = await within(document.body).findByRole('dialog', { name: 'Brillo y contraste' });
    within(card).getByRole('slider', { name: 'Brillo' }).focus();
    await userEvent.keyboard('{ArrowRight>24/}');
    within(card).getByRole('slider', { name: 'Contraste' }).focus();
    await userEvent.keyboard('{ArrowRight>10/}');
    await userEvent.click(within(card).getByRole('switch', { name: 'Igualar las fotos de noche' }));
    // The frame draws no focus ring, so the switch lets the focus go; the card stays open, since
    // it closes only when the focus moves to another control.
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
    // The frame draws the lens over the upper right of the photo. The photo fits its box whole,
    // so the point is measured on the fitted photo, which leaves bands beside it or above it.
    const box = photo.getBoundingClientRect();
    const scale = Math.min(box.width / photo.naturalWidth, box.height / photo.naturalHeight);
    const width = photo.naturalWidth * scale;
    const height = photo.naturalHeight * scale;
    await userEvent.pointer({
      target: photo,
      coords: {
        clientX: box.left + (box.width - width) / 2 + width * 0.7,
        clientY: box.top + (box.height - height) / 2 + height * 0.3,
      },
    });
    await expect(within(card).getByText('+24')).toBeVisible();
    await expect(within(card).getByText('+10')).toBeVisible();
    await expect(within(card).getByRole('switch')).toBeChecked();
  },
};

/** The clip of the sequence, which plays in the window's own player (UC-02 V9). */
export const Clip: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const next = await canvas.findByRole('button', { name: 'Foto o video siguiente' });
    for (let press = 0; press < 3; press += 1) {
      await userEvent.click(next);
    }
    await expect(await canvas.findByRole('button', { name: 'Reproducir el video' })).toBeEnabled();
  },
};

/** The first photo does not open, even after PACHA fetched it again (UC-02 E1). */
export const DoesNotOpen: Story = {
  args: {
    api: sequenceCore(CONTENTS).file(FIRST_PHOTO.medium, {
      outcome: CallOutcome.Done,
      answer: fileOf(FIRST_PHOTO, DAY, false),
    }),
  },
};

/** The first photo is in the recycle bin, and its place says so (UC-02 E14). */
export const InTheBin: Story = {
  args: {
    api: sequenceCore(CONTENTS, {
      ...SEQUENCE,
      media: SEQUENCE.media.map((view, index) =>
        index === 0 ? { ...view, state: 'in the recycle bin' } : view,
      ),
    }),
  },
};

/** The first photo was erased, and the mark «borrado» stands in its place (UC-02 E14). */
export const Erased: Story = {
  args: {
    api: sequenceCore(CONTENTS, {
      ...SEQUENCE,
      media: SEQUENCE.media.map((view, index) =>
        index === 0 ? { ...view, state: 'erased' } : view,
      ),
    }),
  },
};

/**
 * She has answered every sequence of her batch and closed the question with «Revisar mis
 * respuestas», so the canvas offers the question again with «Terminar el lote» (UC-02 V12). The
 * Figma has no frame for this state, which the docs page records.
 */
export const NothingLeft: Story = {
  args: { api: endingCore(CONTENTS), batch: FINISHED_BATCH },
  play: async ({ canvasElement }) => {
    const question = await within(document.body).findByRole('dialog', {
      name: '¿Quieres terminar el lote?',
    });
    await userEvent.click(within(question).getByRole('button', { name: 'Revisar mis respuestas' }));
    await expect(
      await within(canvasElement).findByRole('button', { name: 'Terminar el lote' }),
    ).toHaveFocus();
  },
};

/**
 * Every sequence has an answer, so the canvas asks «¿Quieres terminar el lote?» with her 37
 * answered, 2 flagged and 1 blank, as frame 183:17881 draws it (UC-02 V12 step 1). The focus is
 * on «Revisar mis respuestas», so Enter does not end the batch.
 */
export const EndQuestion: Story = {
  args: { api: endingCore(CONTENTS), batch: FINISHED_BATCH },
  play: async () => {
    const question = await within(document.body).findByRole('dialog', {
      name: '¿Quieres terminar el lote?',
    });
    await expect(within(question).getAllByRole('listitem')).toHaveLength(3);
    await expect(
      within(question).getByRole('button', { name: 'Revisar mis respuestas' }),
    ).toHaveFocus();
  },
};

/** The core cannot give her counts, so the question says so and offers to read them again. */
export const EndReadFailed: Story = {
  args: {
    api: endingCore(CONTENTS).answer('/annotation/get_answer_counts', {
      outcome: CallOutcome.CoreUnavailable,
    }),
    batch: FINISHED_BATCH,
  },
  play: async () => {
    const question = await within(document.body).findByRole('dialog', {
      name: '¿Quieres terminar el lote?',
    });
    await expect(question).toHaveTextContent('PACHA no pudo contar tus respuestas.');
    await expect(
      within(question).getByRole('button', { name: 'Volver a intentarlo' }),
    ).toBeVisible();
  },
};

/**
 * She presses «Terminar el lote» while the connection is down, so PACHA ends nothing and keeps her
 * assignment open (UC-02 V12 step 3, D-370). The Figma has no frame for the refusal.
 */
export const EndNeedsConnection: Story = {
  args: {
    api: endingCore(CONTENTS).answer('/annotation/end_batch', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    }),
    batch: FINISHED_BATCH,
  },
  play: async () => {
    const question = await within(document.body).findByRole('dialog', {
      name: '¿Quieres terminar el lote?',
    });
    await userEvent.click(within(question).getByRole('button', { name: 'Terminar el lote' }));
    await expect(await within(question).findByRole('alert')).toHaveTextContent(
      'Terminar el lote necesita conexión. PACHA no terminó nada y tu asignación sigue abierta.',
    );
  },
};

/**
 * Every sequence has an answer, and the question waits for a person, as in the window: the journey
 * of the keyboard alone starts here, since a story's play function does not run before it.
 */
export const ReadyToEnd: Story = {
  args: {
    api: endingCore(CONTENTS),
    batch: FINISHED_BATCH,
    onTakeAnother: fn(),
    onHome: fn(),
  },
};

/**
 * She ended the batch, and «Lote terminado» shows the assignment Complete and the 1,8 GB freed, as
 * frame 512:91681 draws it (UC-02 V12 step 3). The story gives both handlers to show the frame's
 * two buttons; the window gives only «Tomar otro lote» until the home exists.
 */
export const BatchEnded: Story = {
  args: {
    api: endingCore(CONTENTS),
    batch: FINISHED_BATCH,
    onTakeAnother: fn(),
    onHome: fn(),
  },
  play: async () => {
    const question = await within(document.body).findByRole('dialog', {
      name: '¿Quieres terminar el lote?',
    });
    await userEvent.click(within(question).getByRole('button', { name: 'Terminar el lote' }));
    const ended = await within(document.body).findByRole('dialog', {
      name: '¡Terminaste tu lote!',
    });
    await expect(ended).toHaveTextContent('quedó Completada');
    await expect(within(ended).getByRole('button', { name: 'Tomar otro lote' })).toHaveFocus();
  },
};

/** The core does not answer yet, and the canvas offers to read again. */
export const CoreUnavailable: Story = {
  args: {
    api: sequenceCore(CONTENTS).answer('/annotation/get_next_sequence', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
};

// The panel's states: the progress of each field, with the ones named here Done.
function withDone(...fields: readonly string[]): AnnotationCore {
  return sequenceCore(CONTENTS, {
    ...SEQUENCE,
    fields: SEQUENCE.fields.map((status) =>
      fields.includes(status.field) ? { ...status, progress: 'Done' } : status,
    ),
  });
}

// She selects the three animals, answers one species for all of them, marks two behaviours and
// answers «No se ve» for the sex, as frame 46:841 draws the panel with her answer.
async function answerEveryAnimal(canvasElement: HTMLElement, sex = true): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.click(await canvas.findByRole('button', { name: 'Marcar todas' }));
  const first = canvas.getByRole('radiogroup', { name: 'Los primeros de la lista' });
  await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/ }));
  const behaviour = canvas.getByRole('toolbar', { name: 'Qué hace' });
  await userEvent.click(within(behaviour).getByRole('button', { name: 'Camina' }));
  await userEvent.click(within(behaviour).getByRole('button', { name: 'Come' }));
  if (sex) {
    const group = canvas.getByRole('radiogroup', { name: 'Sexo' });
    await userEvent.click(within(group).getByRole('radio', { name: 'No se ve' }));
  }
}

// Each click scrolled to the card she touched: from 1024 px the panel scrolls in its own column,
// and below 1024 px the frame's main region scrolls the whole screen. A baseline shows each from
// its head, as frame 46:841 draws it.
function scrollToTheHead(canvasElement: HTMLElement): void {
  const panel = within(canvasElement).getByRole('tablist', { name: TRACK_TEXTS.tabs });
  for (const scroller of [panel.closest('.annotate__panel-body'), panel.closest('main')]) {
    if (scroller !== null) {
      scroller.scrollTop = 0;
    }
  }
}

/**
 * She selects the three animals, answers one species for all of them, marks two behaviours and
 * answers «No se ve» for the sex, as frame 46:841 draws the panel with her answer. Her answer
 * names «Cuántos 3, de las pistas», which PACHA counts from the tracks (UC-02 step 3).
 */
export const Answering: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await answerEveryAnimal(canvasElement);
    await expect(canvas.getByText('Cuántos 3, de las pistas')).toBeVisible();
    await expect(canvas.getByText(/Especie, Cuántos, Qué hace, Sexo/)).toBeVisible();
    scrollToTheHead(canvasElement);
  },
};

/** She searches the whole list with a text without its accent: «aguila» finds «Águila mora». */
export const Searching: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const search = await canvas.findByRole('searchbox', {
      name: 'Buscar en toda la lista',
    });
    await userEvent.type(search, 'aguila');
    await expect(
      within(canvas.getByRole('radiogroup', { name: 'Resultados de la búsqueda' })).getByRole(
        'radio',
        { name: /Águila mora/ },
      ),
    ).toBeVisible();
  },
};

// The two states below use a sequence of one animal, as frames 182:15693 and 182:16238 draw it.
// With the three animals of the usual sequence, the answer would cover one of them, and the line
// above the buttons would list the species as missing.
const oneAnimal = (): AnnotationCore =>
  sequenceCore(CONTENTS, { ...SEQUENCE, tracks: [required(TRACKS[0])] });

/**
 * She cannot name the animal and presses the row of the flag, as frame 182:15693 draws it: the row «No sé qué
 * animal es» stands pressed under «Especie», the note says that the flag is no vote, and «Tu
 * respuesta» counts the animal from its track (UC-02 V2).
 */
export const FlaggedSpecies: Story = {
  args: { api: oneAnimal() },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'No sé qué animal es' }));
    await expect(canvas.getByRole('button', { name: 'No sé qué animal es' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(canvas.getByText(/^Tu duda dice «No lo sé»/)).toBeVisible();
    await expect(canvas.getByText('Cuántos 1, de las pistas')).toBeVisible();
    scrollToTheHead(canvasElement);
  },
};

/**
 * She can name only the family and chooses it in the list, as frame 182:16238 draws it: the row
 * with its rank and the note on how the answer counts stand under «Especie» (UC-02 V3).
 */
export const CoarserRank: Story = {
  args: { api: oneAnimal() },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const first = await canvas.findByRole('radiogroup', { name: 'Los primeros de la lista' });
    await userEvent.click(within(first).getByRole('radio', { name: /Comadrejas y afines/ }));
    await expect(canvas.getByText('Mustelidae · familia · tu respuesta')).toBeVisible();
    await expect(canvas.getByText(/^Tu respuesta es de un rango más alto/)).toBeVisible();
    scrollToTheHead(canvasElement);
  },
};

/**
 * The species is Final, so the panel shows it as done and asks the other fields (D-805). She
 * answers the sex, so «Tu respuesta» shows the box «Especie resuelta» in place of a species.
 */
export const SpeciesDone: Story = {
  args: { api: withDone(FIELD_IDS.species) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByText('Este campo ya está resuelto: PACHA no te lo pregunta.'),
    ).toBeVisible();
    const sex = canvas.getByRole('radiogroup', { name: 'Sexo' });
    await userEvent.click(within(sex).getByRole('radio', { name: 'Macho' }));
    await expect(canvas.getByText('Especie resuelta')).toBeVisible();
  },
};

/** A field other than the species is Final, so its section shows as done (D-805). */
export const FieldDone: Story = {
  args: { api: withDone(FIELD_IDS.sex) },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByText(
        'Este campo ya está resuelto: PACHA no te lo pregunta.',
      ),
    ).toBeVisible();
  },
};

/**
 * The sequence holds one animal, one person and one vehicle, as the third card of frame 490:948
 * draws it: the person and the vehicle have no box to answer, «Tu respuesta» counts each from its
 * track, and the card says that they take no field and that photos with people stay not public
 * (UC-02 V8).
 */
export const PeopleAndVehicles: Story = {
  args: {
    api: sequenceCore(CONTENTS, {
      ...SEQUENCE,
      tracks: [required(TRACKS[0]), PERSON_TRACK, VEHICLE_TRACK],
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByText(
        'Una persona o un vehículo no lleva especie, sexo, edad ni comportamiento.',
      ),
    ).toBeVisible();
    const tracks = canvas.getByRole('list', { name: 'Pistas de la secuencia' });
    await expect(within(tracks).getAllByRole('checkbox')).toHaveLength(1);
    await expect(within(tracks).getByText('Persona 2')).toBeVisible();
    await expect(within(tracks).getByText('Vehículo 3')).toBeVisible();
  },
};

/** The sequence has no track, so there is no animal to answer for. */
export const NoTracks: Story = {
  args: { api: sequenceCore(CONTENTS, { ...SEQUENCE, tracks: [] }) },
};

/** The core cannot give the fields of her batch, and the panel offers to read them again. */
export const FieldsUnreadable: Story = {
  args: {
    api: sequenceCore(CONTENTS).answer('/annotation/list_fields_to_answer', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
};

/**
 * She saves her answer with «Listo, siguiente», and the dialog «Guardada» shows what she answered
 * and the 105 sequences left, as frame 51:2451 draws it (UC-02 step 4).
 */
export const Saved: Story = {
  args: { api: savingCore(CONTENTS) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await answerEveryAnimal(canvasElement);
    // The clicks scrolled the panel, so the page behind the veil starts from its head again.
    scrollToTheHead(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/ }));
    const dialog = await within(document.body).findByRole('dialog', { name: 'Guardada' });
    await expect(within(dialog).getByText('Tapir de montaña')).toBeVisible();
    await expect(within(dialog).getByText('3, de las pistas')).toBeVisible();
    await expect(
      within(dialog).getByRole('button', { name: /^Siguiente secuencia/ }),
    ).toHaveFocus();
  },
};

/** She answers «No hay animal», and the dialog says so without asking her to confirm (UC-02 V6). */
export const BlankSaved: Story = {
  args: { api: savingCore(CONTENTS) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: /^No hay animal/ }));
    await expect(
      await within(document.body).findByRole('dialog', { name: 'Guardada' }),
    ).toHaveAccessibleDescription('Respondiste vacía: no hay ningún animal. Te faltan 105.');
  },
};

/**
 * She saved her answer and left the dialog, and the core has not yet given the next sequence, so
 * the screen shows «Buscando la próxima secuencia…» and no panel (UC-02 step 4). The footer keeps
 * the acts that the opening screen gives, and neither «Listo, siguiente» nor «No hay animal»
 * shows, so nothing saves twice.
 */
export const MovingOn: Story = {
  args: { api: savingCore(CONTENTS, new HeldCore()) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await answerEveryAnimal(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/ }));
    const dialog = await within(document.body).findByRole('dialog', { name: 'Guardada' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Siguiente secuencia' }));
    await expect(await canvas.findByRole('status')).toHaveTextContent(
      'Buscando la próxima secuencia…',
    );
    await expect(canvas.queryByRole('button', { name: /^Listo, siguiente/ })).toBeNull();
    await expect(canvas.queryByRole('button', { name: /^No hay animal/ })).toBeNull();
    await expect(canvas.queryByRole('button', { name: /^Luego/ })).toBeNull();
    await expect(canvas.getByRole('button', { name: /^Devolver el lote/ })).toBeVisible();
  },
};

/**
 * The core refuses the save because a field has no answer, so her answer stays as she left it and
 * a red band above the buttons says why (UC-02 E8). The Figma has no frame for the failed save.
 */
export const SaveFailed: Story = {
  args: {
    api: savingCore(CONTENTS).answer('/annotation/record_sequence_answers', {
      outcome: CallOutcome.Refused,
      refusal: { status: 409, body: { exception: 'FieldWithoutAnswer' } },
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // She leaves the sex unanswered, so the line above the buttons agrees with the refusal.
    await answerEveryAnimal(canvasElement, false);
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/ }));
    await expect(await canvas.findByRole('alert')).toHaveTextContent(
      'No se guardó tu respuesta. Falta responder un campo en alguna pista.',
    );
    scrollToTheHead(canvasElement);
  },
};

/** The sequence waits for her answer, with a core that saves it and gives the next sequence. */
export const ReadyToSave: Story = {
  args: { api: savingCore(CONTENTS) },
};

// The core's answer to the check of an answer that leaves the behaviour and the sex unanswered on
// each animal (UC-02 E8).
const MISSING_ON_EVERY_ANIMAL = TRACKS.flatMap((track) => [
  missingField(FIELD_IDS.behaviour, track.track),
  missingField(FIELD_IDS.sex, track.track),
]);

/**
 * She presses «Listo, siguiente» with the behaviour and the sex unanswered. The check names both
 * fields in the band at the foot of the stage, as the refinements of the docs page place frame
 * 305:39864's band, and nothing saves (UC-02 E8).
 */
export const MissingAnswer: Story = {
  args: {
    api: savingCore(CONTENTS).answer('/annotation/list_rule_violations', {
      outcome: CallOutcome.Done,
      answer: MISSING_ON_EVERY_ANIMAL,
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'Marcar todas' }));
    const first = canvas.getByRole('radiogroup', { name: 'Los primeros de la lista' });
    await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/ }));
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/ }));
    await expect(await canvas.findByRole('alert')).toHaveTextContent(
      'Falta responder «Qué hace» y «Sexo». Elige un valor, «No se ve» o marca una duda: todavía no se guardó nada.',
    );
    scrollToTheHead(canvasElement);
  },
};

// She raises the tapirs' count from 3 to 7 with the stepper under «Tu respuesta».
async function raiseTheCount(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await answerEveryAnimal(canvasElement);
  const yours = within(canvas.getByRole('region', { name: 'Tu respuesta' }));
  await userEvent.click(yours.getByRole('button', { name: 'Es un grupo más grande' }));
  for (let count = 4; count < 7; count += 1) {
    await userEvent.click(yours.getByRole('button', { name: 'Subir la cuenta' }));
  }
}

/**
 * She raises the count of the tapirs from 3 to 7 for a group too large to box one by one: the box
 * shows the count she gave beside the tracks' number, and the stepper never goes below them
 * (UC-02 step 3, frame 305:39864).
 */
export const RaisedCount: Story = {
  play: async ({ canvasElement }) => {
    await raiseTheCount(canvasElement);
    const canvas = within(canvasElement);
    await expect(canvas.getByText('Cuántos 7, más que las pistas')).toBeVisible();
    await expect(canvas.getByRole('spinbutton', { name: 'Cuántos' })).toHaveValue(7);
    scrollToTheHead(canvasElement);
  },
};

/**
 * She presses «Listo, siguiente» with the count raised to 7 over 3 tracks, and the dialog asks her
 * to look again before it saves (UC-02 E5, frame 51:2537). The focus starts on «Revisar la cuenta»,
 * so Enter saves nothing.
 */
export const SecondLook: Story = {
  args: {
    api: savingCore(CONTENTS).answer('/annotation/list_rule_violations', {
      outcome: CallOutcome.Done,
      answer: [countAboveTracks(FIELD_IDS.count, required(TRACKS[0]).track)],
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await raiseTheCount(canvasElement);
    scrollToTheHead(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/ }));
    const dialog = await within(document.body).findByRole('dialog', {
      name: 'Mira otra vez la cuenta',
    });
    await expect(within(dialog).getByRole('button', { name: /^Revisar la cuenta/ })).toHaveFocus();
  },
};

/** She opens «Atajos» in the top bar, and the dialog lists each key of the screen (frame 51:2644). */
export const Shortcuts: Story = {
  play: async ({ canvasElement }) => {
    await userEvent.click(
      await within(canvasElement).findByRole('button', { name: 'Atajos de teclado' }),
    );
    const dialog = await within(document.body).findByRole('dialog', { name: 'Atajos de teclado' });
    await expect(within(dialog).getByText('1 … 9')).toBeVisible();
  },
};

/**
 * The sequence waits for her answer, with a core whose check asks for a second look at any count
 * above the tracks, so a journey raises the count and decides with the keyboard alone (UC-02 E5).
 */
export const ReadyToRaise: Story = {
  args: {
    api: savingCore(CONTENTS).answer('/annotation/list_rule_violations', {
      outcome: CallOutcome.Done,
      answer: [countAboveTracks(FIELD_IDS.count, required(TRACKS[0]).track)],
    }),
  },
};

const findProposals: NonNullable<Story['play']> = async ({ canvasElement }) => {
  await within(canvasElement).findByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
};

/**
 * The card «Tu respuesta, campo por campo» with what two models propose, as frame 47:3005 draws
 * it where they name two species for one animal (UC-02 V5 and E6).
 */
export const Proposals: Story = {
  args: { api: proposalsCore(CONTENTS) },
  play: findProposals,
};

/** The same card where every proposal agrees, as frame 182:16785 draws it (UC-02 V5). */
export const AgreedProposals: Story = {
  args: {
    api: proposalsCore(CONTENTS, {
      ...PROPOSED,
      proposals: PROPOSED.proposals.slice(0, 2),
    }),
  },
  play: findProposals,
};

/** The frames of one animal, which «Ver» shows with its boxes before she answers (UC-02 V5). */
export const AnimalFrames: Story = {
  args: { api: proposalsCore(CONTENTS) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole('button', { name: PROPOSAL_TEXTS.previewLabel('Animal 2') }),
    );
    const dialog = await within(document.body).findByRole('dialog', {
      name: PREVIEW_TEXTS.title('Animal 2'),
    });
    await within(dialog).findByRole('img', { name: /cuadro 1 de 2/ });
  },
};

/** A sequence that this computer still prepares, as frame 143:14526 draws it (UC-02 E7). */
export const Preparing: Story = {
  args: {
    api: proposalsCore(CONTENTS, { ...PROPOSED, tracks: [], proposals: [] }).answer(
      '/media/get_preparation_progress',
      { outcome: CallOutcome.Done, answer: RUNNING_STAGES },
    ),
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByText(/^Preparando ·/);
  },
};

/** A sequence without tracks whose preparation the core does not give, so no act saves. */
export const PreparationUnreadable: Story = {
  args: {
    api: proposalsCore(CONTENTS, { ...PROPOSED, tracks: [], proposals: [] }).answer(
      '/media/get_preparation_progress',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      },
    ),
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('alert');
  },
};

/** A sequence of a blind batch, which shows no proposal, as component 492:961 draws it. */
export const Blind: Story = {
  args: { api: proposalsCore(CONTENTS, { ...PROPOSED, blind: true, proposals: [] }) },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByText(PROPOSAL_TEXTS.blindTitle);
  },
};

const guideCore = (): AnnotationCore =>
  proposalsCore(CONTENTS).answer('/annotation/list_guide_parts', {
    outcome: CallOutcome.Done,
    answer: ALL_PARTS,
  });

/** The first step of the guide, over the photos, as frame 142:14182 draws it (UC-02 V18). */
export const GuidePhotos: Story = {
  args: { api: guideCore() },
  play: async () => {
    await within(document.body).findByRole('dialog', { name: GUIDE_TEXTS.parts.Media.title });
  },
};

// Walks the guide to one of its parts, since each step is a state of the screen.
function guideAt(part: GuidePartName): NonNullable<Story['play']> {
  return async () => {
    const body = within(document.body);
    for (const earlier of ALL_PARTS.slice(
      0,
      ALL_PARTS.findIndex((one) => one.part === part),
    )) {
      await body.findByRole('dialog', { name: GUIDE_TEXTS.parts[earlier.part].title });
      await userEvent.click(await body.findByRole('button', { name: GUIDE_TEXTS.next }));
    }
    await body.findByRole('dialog', { name: GUIDE_TEXTS.parts[part].title });
  };
}

/** The second step of the guide, over the tracks, as frame 142:14587 draws it. */
export const GuideTracks: Story = { args: { api: guideCore() }, play: guideAt('Tracks') };

/** The third step of the guide, over the proposals, as frame 142:14999 draws it. */
export const GuideProposals: Story = {
  args: { api: guideCore() },
  play: guideAt('ModelProposals'),
};

/** The fourth step of the guide, over the timeline, as frame 142:15411 draws it. */
export const GuideTimeline: Story = { args: { api: guideCore() }, play: guideAt('Timeline') };

/** The last step of the guide, over the answer, as frame 520:92511 draws it. */
export const GuideAnswer: Story = { args: { api: guideCore() }, play: guideAt('Answer') };

const recomputeCore = (script: RecomputeScript = {}): RecomputeCore =>
  new RecomputeCore({ contents: CONTENTS, ...script });

// Opens the dialog, asks for the brighter copy and lowers the threshold to 0,10, as frame
// 51:2565 draws it; with `ask`, it presses «Recalcular» too.
const recomputing =
  (ask: boolean, until?: RegExp | string): NonNullable<Story['play']> =>
  async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: RECOMPUTE_TEXTS.tool }));
    const dialog = await within(document.body).findByRole('dialog', {
      name: RECOMPUTE_TEXTS.title,
    });
    await userEvent.click(within(dialog).getByRole('switch', { name: RECOMPUTE_TEXTS.brighter }));
    within(dialog).getByRole('slider').focus();
    await userEvent.keyboard('{ArrowLeft>10}');
    if (!ask) {
      return;
    }
    await userEvent.click(within(dialog).getByRole('button', { name: RECOMPUTE_TEXTS.confirm }));
    if (until !== undefined) {
      await canvas.findByText(until, {}, { timeout: 10_000 });
    }
  };

/** The dialog that asks for the proposals again, as frame 51:2565 draws it (UC-02 V16). */
export const Recompute: Story = { args: { api: recomputeCore() }, play: recomputing(false) };

/** A night sequence before she recomputes, whose usual run proposed nothing (UC-02 V16). */
export const RecomputeReady: Story = { args: { api: recomputeCore() } };

/** The run that she asked for while it goes (UC-02 V16). */
export const Recomputing: Story = {
  args: { api: recomputeCore({ runningReads: Infinity }) },
  play: recomputing(true, RECOMPUTE_TEXTS.running),
};

/** The new proposal with the threshold and the input that produced it (UC-02 V16). */
export const Recomputed: Story = {
  args: { api: recomputeCore({ runningReads: 0 }) },
  play: recomputing(true, /^Recalculada: umbral 0,10/),
};

/** A run that ends without a new proposal (UC-02 V16). */
export const RecomputeNothing: Story = {
  args: { api: recomputeCore({ runningReads: 0, found: [] }) },
  play: recomputing(true, RECOMPUTE_TEXTS.nothing),
};

/** A run that does not end well (UC-02 V16). */
export const RecomputeFailed: Story = {
  args: { api: recomputeCore({ runningReads: 0, end: 'Failed' }) },
  play: recomputing(true, RECOMPUTE_TEXTS.failed),
};

const refusingCore = (): RecomputeCore => {
  const api = recomputeCore();
  api.core.answer('/models/recompute_proposals', { outcome: CallOutcome.CoreUnavailable });
  return api;
};

/** A request that PACHA's core does not take, which the dialog says (UC-02 V16). */
export const RecomputeRefused: Story = {
  args: { api: refusingCore() },
  // The dialog stands in a portal outside the canvas, so its words are found on the page.
  play: async (context) => {
    await recomputing(true)(context);
    await within(document.body).findByText(/^No se pudo pedir el recálculo/);
  },
};

const openDoubt = async (canvasElement: HTMLElement): Promise<HTMLElement> => {
  await userEvent.click(await within(canvasElement).findByRole('button', { name: /^Duda/ }));
  return within(document.body).findByRole('dialog', { name: '¿Qué te hace dudar?' });
};

/** «Duda» asks which fields she doubts, as frame 51:2494 draws it (UC-02 V4). */
export const Doubt: Story = {
  args: { api: withChanges(oneAnimal()) },
  play: async ({ canvasElement }) => {
    const dialog = await openDoubt(canvasElement);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sexo' }));
    await userEvent.type(
      within(dialog).getByRole('textbox', { name: /^Tu duda/ }),
      'Parece macho, pero la foto es oscura.',
    );
  },
};

/** She flags every unanswered field, and «Guardada» says where her doubt went (925:138747). */
export const DoubtSaved: Story = {
  args: {
    api: withChanges(
      savingCore(CONTENTS).answer('/annotation/get_next_sequence', {
        outcome: CallOutcome.Done,
        answer: { ...SEQUENCE, tracks: [required(TRACKS[0])] },
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await openDoubt(canvasElement);
    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Todo lo que no respondiste' }),
    );
    await userEvent.click(within(dialog).getByRole('button', { name: 'Enviar a los expertos' }));
    await within(document.body).findByRole('dialog', { name: 'Guardada' });
  },
};

/** «No hay animal» over the models' proposals, as frame 513:91694 draws it (UC-02 V6). */
export const BlankOverProposals: Story = {
  args: { api: withChanges(proposalsCore(CONTENTS)) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: /^No hay animal/ }));
    await within(document.body).findByRole('dialog', { name: 'Guardada' });
  },
};

/** A person is in the sequence, and she may mark the camera setup (frame 47:3888, UC-02 V8). */
export const Person: Story = {
  args: {
    api: withChanges(
      sequenceCore(CONTENTS, { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK] }),
    ),
  },
  play: async ({ canvasElement }) => {
    const mark = await within(canvasElement).findByRole('checkbox', {
      name: /^Es el equipo instalando/,
    });
    mark.scrollIntoView({ block: 'center' });
  },
};

/** The second look at her comment, as frame 305:39802 draws it (UC-02 V20). */
export const CommentConfirm: Story = {
  args: { api: changesCore(CONTENTS) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'Añadir un comentario' }));
    await userEvent.type(
      canvas.getByRole('textbox', { name: 'Tu comentario' }),
      'La cola se ve larga.',
    );
    await userEvent.click(canvas.getByRole('button', { name: 'Revisar el comentario' }));
    await within(document.body).findByRole('dialog', { name: '¿Guardamos este comentario?' });
  },
};

type Change = Partial<components['schemas']['AssignmentNotice']>;

const noticed = (change: Change, state: components['schemas']['AssignmentState']): Story => ({
  args: {
    api: changesCore(CONTENTS)
      .answer('/annotation/get_assignment_notice', {
        outcome: CallOutcome.Done,
        answer: notice(change),
      })
      .answer('/annotation/get_assignment', assignmentIn(state)),
    onTakeAnother: fn(),
    onHome: fn(),
  },
});

/** A coordinator replaced her (frame 183:17392, UC-02 E4). */
export const Replaced: Story = noticed({ reason: null }, 'Reassigned');

/** A coordinator cancelled her batch (frame 511:91753, UC-02 E9). */
export const Cancelled: Story = noticed(
  { kind: 'BatchCancelled', reason: 'Las fotos tienen la hora mal; preparo otro lote' },
  'Cancelled',
);

/** A coordinator freed the sequences that nobody had answered (frame 732:99938, UC-02 E10). */
export const Freed: Story = noticed({ kind: 'SequencesFreed' }, 'Being worked');

/** Other people's answers completed her sequences (frame 305:39768, UC-02 V19). */
export const CompletedByOthers: Story = noticed(
  { kind: 'Completed', reason: null, sequences_left: 0 },
  'Complete',
);

/**
 * A coordinator restricts a field of her batch while she works, with two answers that wait to be
 * sent (frame 925:131701, UC-02 E15).
 */
export const Restricted: Story = {
  args: {
    api: changesCore(CONTENTS).answer('/synchronisation/get_outbox_summary', outboxOf(2, 'PT0S')),
  },
  play: async ({ args, canvasElement }) => {
    await within(canvasElement).findByRole('radiogroup', { name: 'Sexo' });
    const core = args.api as AnnotationCore;
    core.answer('/annotation/list_fields_to_answer', {
      outcome: CallOutcome.Done,
      answer: FIELDS.filter((field) => field.name !== 'Sexo'),
    });
    core.announce(ShellList.Notices);
    await within(document.body).findByRole('dialog', { name: 'Ya no se pide un campo en tu lote' });
  },
};

const offlineCore = (core: AnnotationCore = changesCore(CONTENTS)): AnnotationCore =>
  core
    .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
    .answer('/synchronisation/get_outbox_summary', outboxOf(6, 'PT1H5M', true))
    .answer('/media/get_media_wait', waitOf(12));

/**
 * No connection and nothing left but sequences that wait for their photos, with her other batch
 * offered (frame 183:16912, UC-02 E3 step 2).
 */
export const Offline: Story = {
  args: {
    api: stalled(
      offlineCore(withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, new OtherBatchCore()))),
    ).answer('/annotation/list_open_assignments', {
      outcome: CallOutcome.Done,
      answer: [OTHER_BATCH],
    }),
    onContinue: fn(),
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('button', { name: `Seguir con ${OTHER_BATCH.code}` });
  },
};

/** An hour offline, with the line that reminds her once (frame 395:703, UC-02 E3 step 1). */
export const Reminded: Story = {
  args: { api: offlineCore() },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('button', { name: 'Ver las 6' });
  },
};

/** The dialog «Por enviar», as frame 545:92306 draws it (UC-02 E3). */
export const ToSend: Story = {
  args: { api: offlineCore() },
  play: async ({ canvasElement }) => {
    await userEvent.click(await within(canvasElement).findByRole('button', { name: 'Ver las 6' }));
    await within(document.body).findByRole('dialog', { name: 'Por enviar' });
  },
};

/**
 * The second photo is not here and she has no connection, so the stage says that it waits; no
 * frame draws it (UC-02 E3 step 2).
 */
export const PhotoWaits: Story = {
  args: {
    api: changesCore(CONTENTS)
      .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
      .answer('/media/get_media_wait', waitOf(12))
      .file(required(MEDIA[1]).medium, {
        outcome: CallOutcome.Done,
        answer: fileOf(required(MEDIA[1]), null, false),
      }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'Foto o video siguiente' }));
    await canvas.findByText('Esta foto espera la conexión.');
  },
};

/** The photos of 10 sequences do not fit on her computer (frame 925:130196, UC-02 E11). */
export const RoomNeeded: Story = {
  args: {
    api: changesCore(CONTENTS).answer('/media/get_media_wait', waitOf(10)),
    batch: { ...BATCH, mediaSize: 1_800_000_000 },
  },
  play: async () => {
    await within(document.body).findByRole('dialog', { name: /esperan sus fotos/ });
  },
};

/** She handed the batch back from another computer (frame 925:130703, UC-02 E13). */
export const HandedBack: Story = noticed({ kind: 'HandedBackElsewhere' }, 'Handed back');

/** The first photo does not open and PACHA fetches it again (frame 183:15968, UC-02 E1). */
export const FetchingAgain: Story = {
  args: {
    api: withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, new RefetchingCore())).file(
      FIRST_PHOTO.medium,
      { outcome: CallOutcome.Done, answer: fileOf(FIRST_PHOTO, null, false) },
    ),
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByText(/otra vez desde la nube…/);
  },
};

/** The first photo did not open twice, so the sequence went to repair (UC-02 E1 step 2). */
export const SentToRepair: Story = {
  args: {
    api: withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, new RepairingCore())).file(
      FIRST_PHOTO.medium,
      {
        outcome: CallOutcome.Done,
        answer: fileOf(FIRST_PHOTO, null, false),
      },
    ),
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByText(/fue a reparación/);
  },
};

// The canvas with the first photo open, its boxes drawn and the hands of one annotator on it.
async function onTheBoxes(canvasElement: HTMLElement) {
  const canvas = within(canvasElement);
  const photo = await canvas.findByRole<HTMLImageElement>('img', { name: /^Foto 1 de 3/ });
  await waitFor(async () => {
    await expect(photo.naturalWidth).toBeGreaterThan(0);
  });
  await canvas.findByRole('region', { name: 'Especie' });
  const press = async (key: string): Promise<void> => {
    await fireEvent.keyDown(
      canvas.getByRole('region', {
        name: new RegExp(`^${TEXTS.stageLabel('')}`, 'u'),
      }),
      { key },
    );
  };
  const goTo = async (index: number): Promise<void> => {
    const slider = canvas.getByRole('slider', { name: TRACK_TEXTS.position });
    await fireEvent.change(slider, { target: { value: String(index) } });
  };
  // A mark from the third photo back to the first, so the first photo stays on the stage.
  const markThreePhotos = async (): Promise<void> => {
    await goTo(2);
    await press('f');
    await goTo(0);
    await press('i');
  };
  return { canvas, press, goTo, markThreePhotos };
}

// The sequence once every box is hers, so the acts on boxes reach them.
const HERS = { ...BOXED, tracks: [...HER_TRACKS] };

/** The tab «Pistas y cajas» with the box of the chosen animal in pixels (UC-02 V1). */
export const BoxChosen: Story = {
  args: { api: boxCore(CONTENTS) },
  play: async ({ canvasElement }) => {
    const { canvas } = await onTheBoxes(canvasElement);
    await userEvent.click(canvas.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
    canvas.getByRole('button', { name: /^Caja de Animal 1/ }).focus();
    await waitFor(() =>
      expect(canvas.getByRole('group', { name: TRACK_TEXTS.boxBar('Animal 1') })).toBeVisible(),
    );
    await expect(canvas.getByText(TRACK_TEXTS.boxTitle)).toBeVisible();
  },
};

/** A new box in the middle of a photo of a blind batch, before she places it (UC-02 V17). */
export const BoxDraft: Story = {
  args: { api: boxCore(CONTENTS, { ...BOXED, blind: true, tracks: [] }) },
  play: async ({ canvasElement }) => {
    const { canvas, press } = await onTheBoxes(canvasElement);
    // While the sequence has no animal, PACHA takes no box and no blank until the core tells how far
    // the preparation is (UC-02 E7.2). Only this button shows that the answer came.
    await waitFor(() =>
      expect(
        canvas.getByRole('button', { name: new RegExp(`^${TEXTS.blank}`, 'u') }),
      ).toBeEnabled(),
    );
    await press('Enter');
    await expect(canvas.getByRole('button', { name: TRACK_TEXTS.draftLabel })).toBeVisible();
  },
};

/** A marked stretch of three photos, with its length and its acts (UC-02 V9 and V14). */
export const BoxStretch: Story = {
  args: { api: boxCore(CONTENTS) },
  play: async ({ canvasElement }) => {
    const { canvas, markThreePhotos } = await onTheBoxes(canvasElement);
    await markThreePhotos();
    await expect(canvas.getByRole('group', { name: TRACK_TEXTS.marked })).toBeVisible();
  },
};

/** The tapir walks on the whole track and eats during the three photos (UC-02 V13). */
export const BoxBehaviour: Story = {
  args: { api: boxCore(CONTENTS) },
  play: async ({ canvasElement }) => {
    const { canvas, press, markThreePhotos } = await onTheBoxes(canvasElement);
    const choose = async (value: string): Promise<void> => {
      await press('t');
      await userEvent.click(await within(document.body).findByRole('menuitem', { name: value }));
    };
    await choose('Camina');
    await markThreePhotos();
    await choose('Come');
    await expect(canvas.getByRole('list', { name: 'Qué hace: Animal 1' })).toBeVisible();
  },
};

/**
 * «Ya no se ve» from the second photo until she draws the animal again on the clip, which leaves
 * a hole between two parts of its track (UC-02 V14).
 */
export const BoxGone: Story = {
  args: { api: boxCore(CONTENTS, HERS) },
  play: async ({ canvasElement }) => {
    const { canvas, press, goTo } = await onTheBoxes(canvasElement);
    await goTo(1);
    await press('o');
    await expect(await canvas.findByText(/PACHA no sugiere cajas en ese hueco/u)).toBeVisible();
    await goTo(7);
    await press('n');
    await press('Enter');
    // The new box takes its own keys, so «Enter» goes to it and not to the stage.
    await fireEvent.keyDown(await canvas.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
      key: 'Enter',
    });
    await expect(await canvas.findByText(/Dibujaste la caja de Animal 1/u)).toBeVisible();
    await press('v');
    await goTo(0);
    await expect(canvas.getByText(/^ya no se ve foto/u)).toBeVisible();
  },
};

/** EdgeTAM follows the second animal from a box that she drew (UC-02 V1). */
export const BoxFollowing: Story = {
  args: {
    api: boxCore(CONTENTS, {
      ...BOXED,
      tracks: [
        required(BOXED_TRACKS[0]),
        { ...required(BOXED_TRACKS[1]), following_progress: 0.4 },
      ],
    }),
  },
  play: async ({ canvasElement }) => {
    const { canvas } = await onTheBoxes(canvasElement);
    await expect(canvas.getByText(/EdgeTAM sigue a Animal 2/u)).toBeVisible();
  },
};

/** She split the track from a frame of the clip into two animals (frame 47:1524). */
export const BoxSplit: Story = {
  args: { api: boxCore(CONTENTS, HERS) },
  play: async ({ canvasElement }) => {
    const { canvas, press, goTo } = await onTheBoxes(canvasElement);
    await goTo(6);
    await press('s');
    await expect(await canvas.findByText(/Dividiste la pista/u)).toBeVisible();
  },
};

/** The menu that sends the marked stretch to another animal (frame 292:39736). */
export const BoxSendStretch: Story = {
  args: { api: boxCore(CONTENTS, HERS) },
  play: async ({ canvasElement }) => {
    const { canvas, markThreePhotos } = await onTheBoxes(canvasElement);
    await markThreePhotos();
    const marked = canvas.getByRole('group', { name: TRACK_TEXTS.marked });
    await userEvent.click(within(marked).getByRole('button', { name: TRACK_TEXTS.move }));
    await expect(
      await within(document.body).findByRole('menuitem', { name: TRACK_TEXTS.newAnimal }),
    ).toBeVisible();
  },
};

/** A stretch of a single image, whose box «Mover a…» can send away (frame 292:40213). */
export const BoxOneImage: Story = {
  args: { api: boxCore(CONTENTS, HERS) },
  play: async ({ canvasElement }) => {
    const { canvas, press } = await onTheBoxes(canvasElement);
    await press('i');
    await expect(await canvas.findByText(TRACK_TEXTS.oneImageOnly)).toBeVisible();
  },
};

/** Two animals marked with their checkboxes, which «Unir» joins (frame 292:40690). */
export const BoxJoin: Story = {
  args: { api: boxCore(CONTENTS, HERS) },
  play: async ({ canvasElement }) => {
    const { canvas } = await onTheBoxes(canvasElement);
    await userEvent.click(canvas.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
    await expect(
      canvas.getByRole('button', { name: new RegExp(TRACK_TEXTS.joinTwo, 'u') }),
    ).toBeEnabled();
  },
};

/** A frame without a box of the marked animal shows its last box as a suggestion (D-432). */
export const BoxSuggestion: Story = {
  args: { api: boxCore(CONTENTS) },
  play: async ({ canvasElement }) => {
    const { canvas, goTo } = await onTheBoxes(canvasElement);
    await goTo(10);
    await expect(
      await canvas.findByRole('button', { name: TRACK_TEXTS.suggestionLabel('Animal 1') }),
    ).toBeVisible();
  },
};

/** The curve between her two boxes while PACHA fills the stretch (D-469). */
export const BoxFilling: Story = {
  args: {
    api: boxCore(CONTENTS, {
      ...BOXED,
      tracks: [
        {
          ...required(HER_TRACKS[0]),
          boxes: [0, 600].map((at) =>
            boxView(required(MEDIA[3]).medium, at, 'PlacedByPerson', at / 3000),
          ),
        },
      ],
    }),
  },
  play: async ({ canvasElement }) => {
    const { canvas, press, goTo } = await onTheBoxes(canvasElement);
    await goTo(3);
    await press('i');
    await goTo(9);
    await press('f');
    await press('l');
    await expect(await canvas.findByText(TRACK_TEXTS.did.filling)).toBeVisible();
    await goTo(6);
    await expect(
      await canvas.findByRole('button', { name: TRACK_TEXTS.suggestionLabel('Animal 1') }),
    ).toBeVisible();
  },
};

// Opens «Mis respuestas» from the top bar and waits for her current answer to take the focus.
async function openEarlier(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.click(await canvas.findByRole('button', { name: REVISE_TEXTS.openLabel }));
  await expect(await canvas.findByRole('heading', { name: REVISE_TEXTS.heading })).toHaveFocus();
}

/** She answered a sequence through this assignment, so the top bar offers «Mis respuestas». */
export const EarlierOffered: Story = {
  args: { api: withEarlierAnswers(sequenceCore(CONTENTS)) },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('button', { name: REVISE_TEXTS.openLabel });
  },
};

/**
 * Her current answer on the sequence that she answered last, with «Responder de nuevo», as frame
 * 182:17340 draws it (UC-02 V10 steps 1 and 2).
 */
export const EarlierAnswer: Story = {
  args: { api: withEarlierAnswers(sequenceCore(CONTENTS)) },
  play: async ({ canvasElement }) => {
    await openEarlier(canvasElement);
  },
};

/** One of her answers came through another batch, which shows as done (UC-02 V10 step 5). */
export const EarlierElsewhere: Story = {
  args: {
    api: withEarlierAnswers(sequenceCore(CONTENTS), {
      answers: [
        ...EARLIER_ANSWERS,
        { ...required(EARLIER_ANSWERS[0]), field: FIELD_IDS.lifeStage },
      ],
    }),
  },
  play: async ({ canvasElement }) => {
    await openEarlier(canvasElement);
    await expect(within(canvasElement).getByText(REVISE_TEXTS.elsewhere(1))).toBeVisible();
  },
};

/** A medium of the sequence does not open, so she cannot answer it again (UC-02 E1). */
export const EarlierInRepair: Story = {
  args: {
    api: withEarlierAnswers(sequenceCore(CONTENTS)).answer('/media/list_sequence_media', {
      outcome: CallOutcome.Done,
      answer: EARLIER_MEDIA.map((medium) => ({ ...medium, status: 'Damaged' as const })),
    }),
  },
  play: async ({ canvasElement }) => {
    await openEarlier(canvasElement);
    await expect(within(canvasElement).getByText(REVISE_TEXTS.inRepair)).toBeVisible();
  },
};

/** «Responder de nuevo» opens the fields with her answer (UC-02 V10 step 3). */
export const EarlierAnswering: Story = {
  args: { api: withEarlierAnswers(sequenceCore(CONTENTS)) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await openEarlier(canvasElement);
    await userEvent.click(
      canvas.getByRole('button', { name: new RegExp(REVISE_TEXTS.answerAgain) }),
    );
    await canvas.findByText(REVISE_TEXTS.answering);
    await canvas.findByRole('button', { name: /^Listo, siguiente/u });
  },
};

/** Her new answer is saved, and the panel says what each field still needs (UC-02 V10 step 4). */
export const EarlierNeeds: Story = {
  args: { api: withEarlierAnswers(sequenceCore(CONTENTS)) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await openEarlier(canvasElement);
    await userEvent.click(
      canvas.getByRole('button', { name: new RegExp(REVISE_TEXTS.answerAgain) }),
    );
    await userEvent.click(await canvas.findByRole('button', { name: /^Listo, siguiente/u }));
    const saved = await within(document.body).findByRole('dialog');
    await userEvent.click(within(saved).getByRole('button', { name: REVISE_TEXTS.seeNeeds }));
    await expect(
      await canvas.findByRole('heading', { name: REVISE_TEXTS.needsTitle }),
    ).toHaveFocus();
  },
};

/** The core did not give her earlier answer, so the canvas offers to read again or to go back. */
export const EarlierReadFailed: Story = {
  args: {
    api: withEarlierAnswers(sequenceCore(CONTENTS)).answer('/annotation/list_tracks', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: REVISE_TEXTS.openLabel }));
    await expect(await canvas.findByRole('button', { name: TEXTS.retry })).toBeVisible();
    await expect(canvas.getByRole('button', { name: REVISE_TEXTS.back })).toBeVisible();
  },
};

/** Her new answer is saved, and the core does not give what each field still needs. */
export const EarlierNeedsFailed: Story = {
  args: { api: withEarlierAnswers(sequenceCore(CONTENTS)) },
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await openEarlier(canvasElement);
    await userEvent.click(
      canvas.getByRole('button', { name: new RegExp(REVISE_TEXTS.answerAgain) }),
    );
    const done = await canvas.findByRole('button', { name: /^Listo, siguiente/u });
    (args.api as AnnotationCore).answer('/annotation/list_field_needs', {
      outcome: CallOutcome.CoreUnavailable,
    });
    await userEvent.click(done);
    const saved = await within(document.body).findByRole('dialog');
    await userEvent.click(within(saved).getByRole('button', { name: REVISE_TEXTS.seeNeeds }));
    await expect(await canvas.findByRole('button', { name: TEXTS.retry })).toBeVisible();
  },
};

/** She removed the only animal of her answer and cancelled, so her answer is gone. */
export const EarlierAnswerGone: Story = {
  args: { api: withEarlierAnswers(sequenceCore(CONTENTS)) },
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await openEarlier(canvasElement);
    await userEvent.click(
      canvas.getByRole('button', { name: new RegExp(REVISE_TEXTS.answerAgain) }),
    );
    await canvas.findByText(REVISE_TEXTS.removal);
    // As the core, which lists the sequence no more once she removed its only animal.
    (args.api as AnnotationCore).answer('/annotation/list_sequences_answered_in_assignment', {
      outcome: CallOutcome.Done,
      answer: [],
    });
    await userEvent.click(canvas.getByRole('button', { name: REVISE_TEXTS.cancel }));
    await canvas.findByRole('heading', { name: REVISE_TEXTS.answerGone });
  },
};

/** An address that names a sequence she did not answer through this assignment. */
export const EarlierNotInBatch: Story = {
  args: {
    api: withEarlierAnswers(sequenceCore(CONTENTS)),
    addressed: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600999',
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('heading', { name: REVISE_TEXTS.notInBatch });
  },
};
