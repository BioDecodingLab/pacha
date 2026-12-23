/**
 * The states of the calibration on the consensus rule page (UC-47), with a fake core of an
 * invented organisation. The journey of `e2e/calibration.spec.ts` opens these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, within } from 'storybook/test';

import { CallOutcome } from '../../api/local-api.ts';
import { greta } from '../consensus-rule/fixtures.ts';
import { addressRulePage, RuleInFrame } from '../consensus-rule/RuleInFrame.tsx';
import { CalibrationCore, type Fate, REPORT } from './fixtures.ts';
import { TEXTS } from './texts.ts';

const core = (fate: Fate = 'counts'): CalibrationCore => {
  const api = new CalibrationCore();
  api.fate = fate;
  return api;
};

const meta = {
  title: 'Screens/Calibration',
  component: RuleInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: core(), member: greta(['coordinator', 'expert']) },
  beforeEach: addressRulePage,
} satisfies Meta<typeof RuleInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

// Radix draws a dialog in the document's body, outside the story's canvas.
const page = (root: HTMLElement) => within(root.ownerDocument.body);

async function press(root: HTMLElement, name: string): Promise<void> {
  await userEvent.click(await page(root).findByRole('button', { name }));
}

async function shows(root: HTMLElement, text: string): Promise<void> {
  await expect((await page(root).findAllByText(text, { exact: false }))[0]).toBeVisible();
}

async function calibrate(root: HTMLElement): Promise<void> {
  await press(root, TEXTS.calibrate);
  await shows(root, TEXTS.dialog.ready);
}

async function accept(root: HTMLElement): Promise<void> {
  await calibrate(root);
  await press(root, TEXTS.dialog.accept);
}

/** The rule page before any calibration, with the card's introduction. */
export const Before: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await shows(canvasElement, TEXTS.card.intro);
  },
};

/** The new calibration with what would change, as frame 61:6283 draws it (main step 2). */
export const Ready: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await calibrate(canvasElement);
  },
};

/** The learned values on the rule page, as frame 53:3750 draws them (main step 2). */
export const Learned: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await calibrate(canvasElement);
    await userEvent.keyboard('{Escape}');
    await shows(canvasElement, TEXTS.card.reviewed);
  },
};

/** The saved calibration, as frame 895:120416 draws it (main step 4). */
export const Saved: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.saved.title);
  },
};

/** The validation report (V2). */
export const Report: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.card.report);
    await shows(canvasElement, TEXTS.report.accuracy);
  },
};

/** The declined calibration (V3). */
export const Declined: Story = {
  args: { api: core() },
  play: async ({ canvasElement }) => {
    await calibrate(canvasElement);
    await press(canvasElement, TEXTS.dialog.keep);
    await shows(canvasElement, TEXTS.declined);
  },
};

/** No expert has confirmed an answer yet (E1). */
export const NothingToLearn: Story = {
  args: { api: Object.assign(core(), { nothingToLearn: true }) },
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.calibrate);
    await shows(canvasElement, TEXTS.nothing.title);
  },
};

/** Another coordinator's calibration reached the cloud first (E2). */
export const OtherCounted: Story = {
  args: { api: core('anotherFirst') },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.otherCounted.title);
  },
};

/** The rule changed while the coordinator looked (E3). */
export const RuleChanged: Story = {
  args: { api: core('ruleChanged') },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.dialog.ruleChanged);
  },
};

/** Answers arrived while the coordinator looked (E5). */
export const AnswersChanged: Story = {
  args: { api: core('answersChanged') },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.dialog.recalculated);
  },
};

/** Another calibration arrived before she accepted (E6). */
export const Arrived: Story = {
  args: { api: core('arrived') },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.arrived.title);
  },
};

/** The cloud registered a rule change before her calibration (E7). */
export const RuleFirst: Story = {
  args: { api: core('ruleFirst') },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.ruleFirst.title);
  },
};

/** The accepted calibration waits for the cloud to register it. */
export const Waiting: Story = {
  args: { api: core('waits') },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.waiting.title);
  },
};

/** PACHA accepted the calibration and cannot read what became of it. */
export const Unread: Story = {
  args: {
    api: (() => {
      const api = core();
      api.unavailable.add('/annotation/get_latest_rule_change');
      return api;
    })(),
  },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.unread.title);
  },
};

/** The report before experts check any sequence at random (V2). */
export const NothingChecked: Story = {
  args: {
    api: core().answer('/annotation/get_validation_report', {
      outcome: CallOutcome.Done,
      answer: {
        ...REPORT,
        sequences: 0,
        methods: [],
        months: [],
        expert_agreement: [],
        confirmation_by_kind: { accepted_proposal: null, chosen_by_people: null },
      },
    }),
  },
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.card.report);
    await shows(canvasElement, TEXTS.report.nothingChecked);
  },
};

/** Accepting without the cloud saves nothing (D-594). */
export const Offline: Story = {
  args: { api: core('offline') },
  play: async ({ canvasElement }) => {
    await accept(canvasElement);
    await shows(canvasElement, TEXTS.failures.accept.needsCloud);
  },
};
