import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { LocalApi } from '../../api/local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import {
  ANNOTATOR,
  assignmentOf,
  BatchesCore,
  type CoreSetup,
  mainFlowSetup,
  OFFERS,
  offerOf,
  RECOMMENDED,
  REVIEW_NOBODY,
  SPANNING,
} from './fixtures.ts';
import { StartToAnnotate } from '../start-to-annotate/StartToAnnotate.tsx';
import { TakeABatch } from './TakeABatch.tsx';
import { TAKEN } from './texts.ts';

const GIB = 1024 ** 3;

// The row «Anotar» takes no waits from the window, so a story gives the screen none: each step of
// a take runs at once, and the waiting story keeps its retry far away. The row opens the screen
// through StartToAnnotate, as the window does, so «Lote tomado» shows «Empezar a anotar».
function InstantTake(): ReactNode {
  return <StartToAnnotate settleMs={0} retryMs={0} />;
}

function PatientTake(): ReactNode {
  return <StartToAnnotate settleMs={0} retryMs={3_600_000} />;
}

// The row «Revisar» of the window's route table opens the review screen of UC-16, which shows the
// take screen when no field waits for an expert. The stories of the review variant put the take
// screen in that row directly, so the take screen shows in its frame and the sidebar marks
// «Revisar» as the window does. The button «Empezar a revisar» shows because the frame draws it;
// a press does nothing in a story.
function InstantReview(): ReactNode {
  return <TakeABatch kind="review" settleMs={0} retryMs={0} onStart={fn()} />;
}

function PatientReview(): ReactNode {
  return <TakeABatch kind="review" settleMs={0} retryMs={3_600_000} onStart={fn()} />;
}

const routes = (patient: boolean, review: boolean): RouteTable =>
  new RouteTable(
    storyRows(screenId(review ? 'revisar' : 'anotar')).map((route) => {
      if (route.id === 'anotar') {
        return { ...route, Screen: patient ? PatientTake : InstantTake };
      }
      if (route.id === 'revisar' && review) {
        return { ...route, Screen: patient ? PatientReview : InstantReview };
      }
      return route;
    }),
  );

interface ScreenStoryProps {
  /** Makes the fake core behind the screen, once for each time the story mounts. */
  readonly makeApi: () => LocalApi;
  /** Whether a person has signed in. */
  readonly signedIn: boolean;
  /** Whether the screen waits long between its reads of an unconfirmed take. */
  readonly patient: boolean;
  /** Whether the story opens the review variant of the screen, for an expert (UC-01 V1). */
  readonly review: boolean;
}

// The screen inside the application frame, at its own address, as the window shows it.
function ScreenStory({ makeApi, signedIn, patient, review }: ScreenStoryProps): ReactNode {
  // A take changes what the core holds, so every mount of a story starts with a core of its own.
  const [api] = useState(makeApi);
  return (
    <CurrentPersonProvider person={signedIn ? ANNOTATOR : undefined}>
      <ApplicationFrame
        routes={routes(patient, review)}
        api={api}
        person={{
          name: 'Nora Salcedo',
          roles: review ? 'Experta' : 'Anotadora voluntaria',
          tone: AvatarTone.Amber,
        }}
      />
    </CurrentPersonProvider>
  );
}

const meta = {
  title: 'Screens/Take a batch',
  component: ScreenStory,
  args: { makeApi: () => new BatchesCore(), signedIn: true, patient: false, review: false },
  beforeEach: ({ args }) => {
    window.location.hash = args.review ? '#/revisar' : '#/anotar';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ScreenStory>;

export default meta;
type Story = StoryObj<typeof meta>;

// A core of the main flow with one change, so each story states what differs.
function core(change: (setup: CoreSetup) => void = () => undefined): BatchesCore {
  const setup = mainFlowSetup();
  change(setup);
  return new BatchesCore(setup);
}

async function listShown(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await canvas.findByRole('radiogroup', { name: 'Lotes que puedes tomar' });
  // The room above the floor arrives with the detail, so the story waits for its figure.
  await canvas.findByText(/^De tus .* libres$/u);
}

async function takeBatch(canvasElement: HTMLElement): Promise<void> {
  await userEvent.click(within(canvasElement).getByRole('button', { name: 'Tomar este lote' }));
}

/** Steps 1 and 2 of the main flow: the batches on offer and the one PACHA recommends. */
export const Offer: Story = {
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await expect(
      within(canvasElement).getByRole('heading', { name: 'Por qué te lo recomendamos' }),
    ).toBeVisible();
  },
};

// The offers of the main flow, with one change to the recommended batch's estimate.
function estimated(
  terms: (typeof RECOMMENDED)['duration_terms'],
  expected: string,
): () => BatchesCore {
  const offer = { ...RECOMMENDED, duration_terms: terms, expected_duration: expected };
  return () => core((setup) => (setup.offers = [offer, ...OFFERS.slice(1)]));
}

const NO_SEQUENCES = { sequences: 0, median_time: null, own_median: false };

/** The time line of a batch with sequences of both kinds (UC-01 main.2). */
export const BothKindsOfSequences: Story = {
  args: {
    makeApi: estimated(
      {
        with_proposals: { sequences: 18, median_time: 'PT44S', own_median: true },
        without_proposals: { sequences: 6, median_time: 'PT1M10S', own_median: true },
      },
      'PT20M12S',
    ),
  },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await within(canvasElement).findByText(
      '18 × tu mediana de 44 s con propuestas + 6 × tu mediana de 1 min 10 s sin propuestas',
    );
  },
};

/** The time line before she has timed 30 sequences of the kind (UC-01 main.2). */
export const OrganisationMedian: Story = {
  args: {
    makeApi: estimated(
      {
        with_proposals: { sequences: 24, median_time: 'PT50S', own_median: false },
        without_proposals: NO_SEQUENCES,
      },
      'PT20M',
    ),
  },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await within(canvasElement).findByText(
      '24 × la mediana de la organización de 50 s con propuestas',
    );
  },
};

/** A kind that nobody has timed yet, so PACHA promises no time (UC-01 main.2). */
export const NoMedianYet: Story = {
  args: {
    makeApi: estimated(
      {
        with_proposals: { sequences: 24, median_time: null, own_median: false },
        without_proposals: NO_SEQUENCES,
      },
      'PT0S',
    ),
  },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await within(canvasElement).findByText('24 × una mediana por medir con propuestas');
  },
};

/** A batch of two deployments, named in its row and in the detail pane (UC-01 main.2). */
export const TwoDeployments: Story = {
  args: { makeApi: () => core((setup) => (setup.offers = [SPANNING, ...OFFERS.slice(1)])) },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await expect(
      within(canvasElement).getByRole('region', { name: 'Detalle del lote' }),
    ).toHaveTextContent('Despliegues: RIV03 CAM 031 2025-06-20 y RIV04 CAM 044 2025-06-28');
  },
};

/** Step 2 after she chose another batch: its figures, with no reasons (UC-01 main.2). */
export const AnotherBatchChosen: Story = {
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await userEvent.click(within(canvasElement).getByRole('radio', { name: /RIV25-1008-d21c/u }));
    await expect(
      within(canvasElement).getByRole('heading', { name: 'RIV25-1008-d21c' }),
    ).toBeVisible();
  },
};

/** The night batches only, with the recommendation drawn again among them (UC-01 V3). */
export const NightBatches: Story = {
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await userEvent.click(within(canvasElement).getByRole('radio', { name: /^De noche/u }));
    await within(canvasElement).findByText(/2 de 5 lotes/u);
  },
};

/** A filter that matches no batch while others exist (UC-01 V3). */
export const NothingMatches: Story = {
  args: {
    makeApi: () => core((setup) => (setup.offers = OFFERS.filter((o) => o.night_share <= 0.5))),
  },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await userEvent.click(within(canvasElement).getByRole('radio', { name: /^De noche/u }));
    await within(canvasElement).findByText(/Ningún lote coincide con este filtro/u);
  },
};

/** Step 4: the new assignment, Issued, with a third of its media still on the way (UC-01 main.4). */
export const Taken: Story = {
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByRole('heading', {
      level: 1,
      name: `El lote ${RECOMMENDED.code} es tuyo`,
    });
    // The figures arrive with the read of the media, after the heading, and the photo with the
    // read of the sequence that «Empezar a anotar» opens.
    await within(canvasElement).findByText('Descargando 0,4 de 0,6 GB');
    await within(canvasElement).findByRole('img', { name: TAKEN.photo });
    await within(canvasElement).findByRole('list', { name: TAKEN.asks });
  },
};

/** Step 4 while the first photo of the batch is still on its way, so a tile stands for it. */
export const TakenPhotoOnItsWay: Story = {
  args: { makeApi: () => core((setup) => (setup.photo = null)) },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByRole('heading', {
      level: 1,
      name: `El lote ${RECOMMENDED.code} es tuyo`,
    });
    await within(canvasElement).findByText('Descargando 0,4 de 0,6 GB');
    await within(canvasElement).findByRole('list', { name: TAKEN.asks });
  },
};

/** Step 4 once every medium of the batch is on this computer: a full bar and the step done. */
export const TakenMediaArrived: Story = {
  args: { makeApi: () => core((setup) => (setup.mediaToCome = { sequences: 0, bytes: 0 })) },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByRole('heading', {
      level: 1,
      name: `El lote ${RECOMMENDED.code} es tuyo`,
    });
    await within(canvasElement).findByText('Llegaron los 0,6 GB de fotos y videos');
  },
};

/** E1: she already holds an unfinished assignment, and a dialog says which and leads to it. */
export const AssignmentOpen: Story = {
  args: {
    makeApi: () =>
      core((setup) => {
        setup.open = {
          ...assignmentOf(offerOf('RIV25-1003-5b02', { sequences_left: 106 })),
          sequences_left: 106,
        };
      }),
  },
  play: async ({ canvasElement }) => {
    const dialog = await within(canvasElement.ownerDocument.body).findByRole('dialog', {
      name: 'Ya tienes un lote abierto',
    });
    await expect(within(dialog).getByRole('button', { name: 'Ir a mi lote' })).toBeVisible();
  },
};

/** E3: no batch to take. */
export const NoBatch: Story = {
  args: { makeApi: () => core((setup) => (setup.offers = [])) },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('heading', { name: 'No hay lotes para tomar' });
  },
};

/** E4: she lost the role the batch needs while she chose. */
export const RoleLost: Story = {
  args: { makeApi: () => core((setup) => (setup.takeRefusal = 'HolderMayNotTake')) },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByRole('heading', { name: 'Ya no puedes tomar lotes' });
  },
};

/**
 * E5 in the scene of UC-01: a batch of 1.8 GB on a computer with 3.0 GB free, so 1.0 GB lies above
 * the 2 GB and a smaller batch would fit.
 */
export const NoRoom: Story = {
  args: {
    makeApi: () =>
      core((setup) => {
        setup.freeAboveFloor = GIB;
        setup.mediaSizes = { [RECOMMENDED.batch]: Math.round(1.8 * GIB) };
      }),
  },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement.ownerDocument.body).findByRole('dialog', {
      name: 'No hay espacio para las fotos del lote',
    });
  },
};

/** E5 with no room at all above the floor, so she must free room first (frame 51:2767). */
export const NoRoomAtAll: Story = {
  args: {
    makeApi: () =>
      core((setup) => {
        setup.freeAboveFloor = 0;
        setup.freeRoom = Math.ceil(1.1 * GIB);
        setup.mediaSizes = { [RECOMMENDED.batch]: Math.round(1.8 * GIB) };
      }),
  },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    const body = within(canvasElement.ownerDocument.body);
    await body.findByRole('dialog', { name: 'Falta espacio en esta computadora' });
    await body.findByText('Disco C: 254,9 de 256 GB usados · quedan 1,1 GB');
  },
};

/** E5 when room came free between the refused take and the check: the list, with a banner. */
export const RoomCameBack: Story = {
  args: { makeApi: () => core((setup) => (setup.takeRefusal = 'NoRoomForBatchMedia')) },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByText(/Ya hay espacio para las fotos y videos/u);
  },
};

/** E6: the cloud store does not answer, so no batch can be taken. */
export const CloudDown: Story = {
  args: { makeApi: () => core((setup) => (setup.cloudDown = true)) },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('heading', { name: 'Tomar un lote necesita la nube' });
  },
};

/** E2: the batch had nothing left for her when she took it, and the list returns. */
export const NothingLeft: Story = {
  args: { makeApi: () => core((setup) => (setup.takeRefusal = 'BatchNothingLeftForHolder')) },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByText(/Ya no queda nada para ti en RIV25-1003-a71f/u);
  },
};

/** E7: a coordinator cancelled or changed the batch while she chose. */
export const LeftTheOffer: Story = {
  args: { makeApi: () => core((setup) => (setup.takeRefusal = 'BatchNoLongerOnOffer')) },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByText(/ya no está en la oferta/u);
  },
};

/** E8: another person's take reached the cloud store first. */
export const AnotherTookIt: Story = {
  args: { makeApi: () => core((setup) => (setup.takeResults = ['AnotherTakeCameFirst'])) },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByText(/la toma de otra persona llegó antes a la nube/u);
  },
};

/** E9: the cloud store has not yet confirmed her take, and a banner over the list says so. */
export const WaitingForTheCloud: Story = {
  args: {
    makeApi: () => core((setup) => (setup.takeResults = ['NeverReachedCloudStore'])),
    patient: true,
  },
  play: async ({ canvasElement }) => {
    await listShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByText(
      `Aún no sabemos si tu toma de ${RECOMMENDED.code} contó.`,
    );
  },
};

// The review stories open the screen as an expert, with the review batches of the fake core.
async function reviewListShown(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await canvas.findByRole('radiogroup', { name: 'Lotes de revisión que puedes tomar' });
  await canvas.findAllByText('62 campos con duda');
}

/** V1 steps 1 and 2: the review batches, the one that nobody holds first, with the answers each field needs. */
export const ReviewOffer: Story = {
  args: { review: true },
  play: async ({ canvasElement }) => {
    await reviewListShown(canvasElement);
    await expect(
      within(canvasElement).getByRole('heading', { level: 2, name: REVIEW_NOBODY.code ?? '' }),
    ).toBeVisible();
  },
};

/** V1 step 4: the new review assignment, Issued, with the fields that wait for the expert. */
export const ReviewTaken: Story = {
  args: { review: true },
  play: async ({ canvasElement }) => {
    await reviewListShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByRole('heading', {
      level: 1,
      name: `El lote ${REVIEW_NOBODY.code ?? ''} es tuyo`,
    });
    await expect(
      within(canvasElement).getByRole('button', { name: 'Empezar a revisar' }),
    ).toBeVisible();
  },
};

/** E7 in a review take: a coordinator cancelled or changed the batch while the expert chose. */
export const ReviewLeftTheOffer: Story = {
  args: {
    review: true,
    makeApi: () => core((setup) => (setup.takeRefusal = 'BatchNoLongerOnOffer')),
  },
  play: async ({ canvasElement }) => {
    await reviewListShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByText(/ya no está en la oferta/u);
  },
};

/** E8 in a review take: another expert's take reached the cloud store first. */
export const ReviewAnotherTookIt: Story = {
  args: {
    review: true,
    makeApi: () => core((setup) => (setup.takeResults = ['AnotherTakeCameFirst'])),
  },
  play: async ({ canvasElement }) => {
    await reviewListShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByText(/la toma de otra persona llegó antes a la nube/u);
  },
};

/** E9 in a review take: the cloud store has not yet confirmed the expert's take. */
export const ReviewWaitingForTheCloud: Story = {
  args: {
    review: true,
    patient: true,
    makeApi: () => core((setup) => (setup.takeResults = ['NeverReachedCloudStore'])),
  },
  play: async ({ canvasElement }) => {
    await reviewListShown(canvasElement);
    await takeBatch(canvasElement);
    await within(canvasElement).findByText(
      `Aún no sabemos si tu toma de ${REVIEW_NOBODY.code ?? ''} contó.`,
    );
  },
};

/** Before anybody signs in, the screen asks who she is. */
export const NoPerson: Story = {
  args: { signedIn: false },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('heading', { name: 'Falta saber quién eres' });
  },
};
