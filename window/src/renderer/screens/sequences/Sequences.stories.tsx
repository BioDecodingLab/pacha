/**
 * The states of «Secuencias» inside the application frame, with a fake core that answers as
 * UC-52's scenarios do. The journeys of `e2e/consult-sequences.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, waitFor, within } from 'storybook/test';

import type { LocalApi } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { takePartition } from '../batches/handover.ts';
import { SEQUENCES_SCREEN } from './address.ts';
import {
  ANNOTATOR,
  batchOf,
  COORDINATOR,
  done,
  FIRST_CODE,
  listingOf,
  PHOTO,
  PHOTOS,
  refused,
  SECOND_CODE,
  sequencesCore,
  SPECIES_ROW,
  speciesView,
  viewOf,
} from './fixtures.ts';
import { Sequences } from './Sequences.tsx';

const NOW = Date.parse('2026-05-27T12:00:00Z');

const routes = new RouteTable(
  storyRows(SEQUENCES_SCREEN).map((route) =>
    route.id === SEQUENCES_SCREEN
      ? { ...route, Screen: () => <Sequences coordinator={COORDINATOR} now={NOW} /> }
      : route,
  ),
);

interface StoryProps {
  /** The fake core of the story, made for each opening, so one story never sees another's acts. */
  readonly makeApi: () => LocalApi;
}

function SequencesInFrame({ makeApi }: StoryProps): ReactNode {
  const [api] = useState(makeApi);
  return (
    <LocalApiProvider api={api}>
      <ApplicationFrame
        routes={routes}
        api={api}
        person={{ name: 'Valeria Montes', roles: 'Coordinador', tone: AvatarTone.Amber }}
      />
    </LocalApiProvider>
  );
}

const meta = {
  title: 'Screens/Consult sequences',
  component: SequencesInFrame,
  parameters: { layout: 'fullscreen' },
  args: { makeApi: (): LocalApi => sequencesCore() },
  beforeEach: () => {
    window.location.hash = '#/secuencias';
    return () => {
      takePartition();
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof SequencesInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

const page = () => within(document.body);

async function press(
  role: 'button' | 'link' | 'radio' | 'combobox' | 'option' | 'menuitemcheckbox',
  name: string | RegExp,
) {
  await userEvent.click(await page().findByRole(role, { name }));
}

async function openFirst(): Promise<void> {
  await press('button', `Abrir ${FIRST_CODE}`);
  await page().findByRole('heading', { name: FIRST_CODE });
}

/** The list of the latest survey (frame 975:186454). */
export const List: Story = {};

/** The review queue (V2, frame 980:187593). */
export const Queue: Story = {
  play: async () => {
    await press('radio', 'Cola de revisión');
  },
};

/** The cards imported (V1, frame 980:187131). */
export const Imports: Story = {
  play: async () => {
    await press('radio', 'Importaciones');
  },
};

/** Set filters, each dark with its value (step 1, frame 975:186454). */
export const SetFilters: Story = {
  play: async () => {
    await press('button', 'Estaciones');
    await press('menuitemcheckbox', 'EST03');
    await userEvent.keyboard('{Escape}');
    await press('button', /^Confianza del modelo/u);
    await press('menuitemcheckbox', /^Muy insegura/u);
    await userEvent.keyboard('{Escape}');
    await press('button', 'Más filtros');
    await press('combobox', 'Día o noche');
    await press('option', 'De noche');
    await press('button', 'Más filtros');
    await page().findByRole('button', { name: 'Quitar «Día o noche: De noche»' });
  },
};

/** Nothing matches, with the filter that leaves out the most (E1, frame 980:188517). */
export const NothingMatches: Story = {
  args: {
    makeApi: () =>
      sequencesCore().on('/annotation/get_sequence_listing', ({ filters }) =>
        done(
          filters.partition_filters.difficulty === null
            ? listingOf()
            : listingOf({
                lines: [],
                match_count: 0,
                with_proposals: 0,
                in_open_batch: 0,
                with_doubtful_fields: 0,
                nothing_matches: {
                  filter_leaving_out_most: 'difficulty',
                  matches_without_it: 23,
                },
              }),
        ),
      ),
  },
  play: async () => {
    await press('button', 'Más filtros');
    await press('combobox', 'Dificultad');
    await press('option', 'Fácil');
    await press('button', 'Más filtros');
    await page().findByText(/sin él entrarían 23/u);
  },
};

/** The dialog of the partition (V3, frame 980:188055). */
export const PartitionDialog: Story = {
  args: {
    makeApi: () =>
      sequencesCore().answer('/annotation/list_uncarried_filters', done(['answered_by'])),
  },
  play: async () => {
    await press('button', 'Más filtros');
    await press('combobox', 'Quién respondió');
    await press('option', 'Lorena Castillo');
    await press('button', 'Más filtros');
    const cut = await page().findByRole('button', { name: 'Partir estas secuencias' });
    // The button stays disabled until the core has listed the sequences, so an earlier press would
    // do nothing (D-1119).
    await waitFor(() => expect(cut).toBeEnabled());
    await userEvent.click(cut);
    await page().findByText(/no filtra por quién respondió/u);
  },
};

/** One sequence (frame 976:187118). */
export const Sequence: Story = {
  play: openFirst,
};

/** The conversation of a doubt (V7, frame 983:187788). */
export const Conversation: Story = {
  play: async () => {
    await openFirst();
    await press('button', 'Leer la conversación de Especie');
    await page().findByText('Parece el mismo animal.');
  },
};

/** One person's answers, one by one (V8, frame 983:188171). */
export const PersonAnswers: Story = {
  args: {
    makeApi: () =>
      sequencesCore().answer(
        '/annotation/list_person_answers',
        done([
          {
            answer: 'a',
            answer_value: 'Tigrillo',
            differs: true,
            final_value: null,
            leading_answer: 'Margay',
            sequence_field: SPECIES_ROW,
          },
        ]),
      ),
  },
  play: async () => {
    await press('button', 'Más filtros');
    await press('combobox', 'Quién respondió');
    await press('option', 'Lorena Castillo');
    await press('button', 'Leer las respuestas de Lorena Castillo una por una');
    await page().findByText(/en que difiere/u);
  },
};

/** A sequence that no model has run on (V9, frame 983:188549). */
export const NoProposal: Story = {
  play: async () => {
    await press('button', `Abrir ${SECOND_CODE}`);
    await page().findByRole('heading', { name: SECOND_CODE });
  },
};

/** A photo that fails its check (E2, frame 984:188323). */
export const UnreadableMedium: Story = {
  args: {
    makeApi: () =>
      sequencesCore().on('/media/get_medium', ({ medium }) =>
        done(
          medium === PHOTOS[1]
            ? { medium, kind: 'still', content: null, opens: false }
            : { medium, kind: 'still', content: PHOTO, opens: true },
        ),
      ),
  },
  play: openFirst,
};

/** The cloud store does not answer and the photos are elsewhere (E3, frame 984:188677). */
export const CloudAway: Story = {
  args: {
    makeApi: () =>
      sequencesCore()
        .on('/annotation/get_sequence_view', () => done(viewOf({ media_unavailable: true })))
        .on('/media/list_sequence_media', () =>
          done(
            PHOTOS.map((medium) => ({
              medium,
              kind: 'still',
              status: 'NotOnThisComputer',
              duration: null,
              taken_at: '2026-02-19T03:16:14-05:00',
            })),
          ),
        )
        // The core answers without content when the cloud store is silent.
        .on('/media/get_medium', ({ medium }) =>
          done({ medium, kind: 'still', content: null, opens: false }),
        ),
  },
  play: openFirst,
};

function hiddenCore(): LocalApi {
  return sequencesCore({ roles: ['coordinator', 'expert'] })
    .on('/annotation/get_batch_change_result', () =>
      done({
        batches: [batchOf({ holders: [ANNOTATOR] })],
        assignments_closed: [],
        sequences_freed: 0,
        answers_discarded: 0,
        fields_reopened: 0,
        counted: false,
        earlier_act: null,
      }),
    )
    .on('/annotation/get_sequence_view', () =>
      done(viewOf({ fields: [speciesView({ answers: null, answers_agree: null })] })),
    );
}

/** Answers hidden from a coordinator who also reviews as an expert (step 4, D-744). */
export const HiddenAnswers: Story = {
  args: { makeApi: hiddenCore },
  play: openFirst,
};

/** The warning before the hidden answers show. */
export const ShowWarning: Story = {
  args: { makeApi: hiddenCore },
  play: async () => {
    await openFirst();
    await press('button', 'Mostrar las respuestas de Especie');
    await page().findByRole('dialog');
  },
};

/** A read that fails. */
export const ReadFailed: Story = {
  args: {
    makeApi: () => sequencesCore().answer('/annotation/get_sequence_listing', refused(503)),
  },
};
