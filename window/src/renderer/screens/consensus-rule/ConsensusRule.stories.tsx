/**
 * The states of the consensus rule page inside the application frame, with a fake core of an
 * invented organisation. The journey of `e2e/consensus-rule.spec.ts` opens these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, within } from 'storybook/test';
import { type ReactNode, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { ROUTES, RouteTable } from '../../shell/routes.tsx';
import { ConsensusRule } from './ConsensusRule.tsx';
import { greta, refused, RuleCore, type Store } from './fixtures.ts';
import { TEXTS } from './texts.ts';

interface StoryProps {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
  readonly member: SignedInPerson;
}

// The address of the rule page in the sidebar's group «Organización».
const RULE_ID = screenId('regla');

// The sidebar's person card shows the invented coordinator of the fixtures (D-1082).
const COORDINATOR: PersonCardProps = {
  name: 'Greta Rivas',
  roles: 'Coordinadora',
  tone: AvatarTone.Amber,
};

function RuleInFrame({ api, member }: StoryProps): ReactNode {
  // The rule row draws the page with the story's person, made once so the page keeps its state
  // across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        ROUTES.map((route) =>
          route.id === RULE_ID
            ? { ...route, Screen: () => <ConsensusRule person={member} /> }
            : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={COORDINATOR} />;
}

const core = (store: Store = 'stamps'): RuleCore => {
  const api = new RuleCore();
  api.store = store;
  return api;
};

const meta = {
  title: 'Screens/Consensus rule',
  component: RuleInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: core(), member: greta(['coordinator', 'expert']) },
  // The frame opens the screen that the address names, so each story addresses the rule page
  // and gives the address back when it ends.
  beforeEach: () => {
    window.location.hash = `#/${RULE_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof RuleInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

async function type(root: HTMLElement, name: string, text: string): Promise<void> {
  const canvas = within(root);
  const input = await canvas.findByRole('textbox', { name });
  await userEvent.clear(input);
  await userEvent.type(input, text);
}

async function press(root: HTMLElement, name: string): Promise<void> {
  const canvas = within(root);
  const [first] = await canvas.findAllByRole('button', { name });
  if (first === undefined) {
    throw new Error(`No button «${name}».`);
  }
  await userEvent.click(first);
}

async function changeTwo(root: HTMLElement): Promise<void> {
  await type(root, 'Confianza objetivo', '0,975');
  await type(root, 'Personas de acuerdo, como mínimo', '2');
}

async function seeEffect(root: HTMLElement): Promise<void> {
  await changeTwo(root);
  await press(root, TEXTS.seeEffect);
  await expect(await within(root).findByText('RIV06_R1-0035')).toBeVisible();
}

async function confirm(root: HTMLElement): Promise<void> {
  await seeEffect(root);
  await press(root, TEXTS.confirm);
}

/** The parameters of the version in force, as frame 793:106668 draws them. */
export const Parameters: Story = { args: { api: core() } };

/** The effect of two changed values, as frame 793:107601 draws it. */
export const Effect: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await seeEffect(canvasElement);
  },
};

/** A rule that the active people cannot meet, as frame 795:107553 draws it (E4). */
export const Warning: Story = {
  args: {
    api: core().answer('/annotation/get_rule_feasibility_warning', {
      outcome: CallOutcome.Done,
      answer: {
        kind: 'AnnotatorsCannotFinishFields',
        fields_waiting_for_expert: 37,
        fields_waiting_on_coordinators_list: 0,
      },
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await type(canvasElement, 'Personas de acuerdo, como mínimo', '5');
    await press(canvasElement, TEXTS.seeEffect);
    await expect(await canvas.findByText('RIV06_R1-0035')).toBeVisible();
  },
};

/** A species that a list gives as Vulnerable or worse stays sensitive (E5). */
export const StaysSensitive: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await press(canvasElement, TEXTS.locked('Oso andino (Tremarctos ornatus)'));
    await expect(canvas.getByRole('alert')).toBeVisible();
  },
};

/** A species removed by hand, with the protection that ends, as frame 795:108533 draws it (E5). */
export const SpeciesRemoved: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await press(canvasElement, TEXTS.remove('Venado de cola blanca (Odocoileus virginianus)'));
    await press(canvasElement, TEXTS.seeEffect);
    await expect(await canvas.findByText('RIV06_R1-0035')).toBeVisible();
  },
};

/** A target outside its range (E1). */
export const OutOfRange: Story = {
  args: {
    api: core().answer('/annotation/list_range_violations', {
      outcome: CallOutcome.Done,
      answer: [{ parameter: 'ordinary_target', range: '0.51 to 0.995', dependent_on: null }],
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await type(canvasElement, 'Confianza objetivo', '1,2');
    await expect(await canvas.findByText(/debe estar entre/)).toBeVisible();
  },
};

/** Another coordinator changed the rule meanwhile (E2). */
export const Meanwhile: Story = {
  args: { api: core('meanwhile') },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await confirm(canvasElement);
    await expect(await canvas.findByText(/Rige la versión 8/)).toBeVisible();
    await expect(await canvas.findByText('RIV06_R1-0035')).toBeVisible();
  },
};

/** The other change reached the cloud first, as frame 795:107171 draws it (E3). */
export const Superseded: Story = {
  args: { api: core('superseded') },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await confirm(canvasElement);
    await expect(await canvas.findByText(/La versión 8, de Ilse Mora, del/)).toBeVisible();
  },
};

/** The version in force after her change, as frame 960:182873 draws it. */
export const Confirmed: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await confirm(canvasElement);
    await expect(await canvas.findByRole('region', { name: TEXTS.confirmedTitle })).toBeVisible();
  },
};

/** The warning before she shows a field's hidden answers (D-744). */
export const ShowAnswers: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await seeEffect(canvasElement);
    await press(canvasElement, TEXTS.show('RIV06_R1-0091, Especie'));
    await expect(await within(document.body).findByRole('dialog')).toBeVisible();
  },
};

/** The warning before a rejection asks her reason (V3). */
export const Reject: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.reject('Paca de montaña (Cuniculus taczanowskii)'));
    await expect(await within(document.body).findByRole('dialog')).toBeVisible();
  },
};

/** The core does not build the reads of the names yet. */
export const NamesNotBuilt: Story = {
  args: { api: core().answer('/annotation/list_observation_fields', refused(501)) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByText(TEXTS.keptSpecies(3))).toBeVisible();
  },
};

/** The core does not answer. */
export const CoreUnavailable: Story = {
  args: {
    api: core().answer('/annotation/list_rule_parameters', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
};

/** A person who is no coordinator (D-701). */
export const NoRole: Story = { args: { member: greta(['expert']) } };
