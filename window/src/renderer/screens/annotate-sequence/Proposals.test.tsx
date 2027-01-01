/**
 * The annotation screen with proposals, with a sequence still in preparation and with the guide of
 * a first sequence, against a fake core (UC-02 V5, V18, E6 and E7).
 */

import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CallOutcome, type OperationPath, type OperationResult } from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { AnnotateSequence } from './AnnotateSequence.tsx';
import { ANSWER_TEXTS } from './answer-texts.ts';
import type { AnnotationCore } from './fixtures.ts';
import {
  ANNOTATOR,
  ASSIGNMENT,
  FIELD_IDS,
  FIELDS,
  MEDIA,
  NEXT_SEQUENCE,
  PERSON_TRACK,
  required,
  SPECIES_CHOICES,
  TRACKS,
} from './fixtures.ts';
import { GUIDE_TEXTS, PREPARING_TEXTS, PREVIEW_TEXTS, PROPOSAL_TEXTS } from './proposal-texts.ts';
import {
  ALL_PARTS,
  CONTENTS,
  MODEL,
  PREPARED_STAGES,
  PREVIEW,
  PROPOSED,
  proposalsCore,
  RUNNING_STAGES,
} from './proposal-fixtures.ts';
import { nextZoom, type SequenceToAnswer } from './sequence-view.ts';
import { SHORTCUT_TEXTS, TEXTS } from './texts.ts';
import { PREPARATION_POLL_MS } from './use-shown-sequence.ts';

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

const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;

beforeEach(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('innerWidth', 1440);
  reduceMotion(true);
  vi.stubGlobal('ResizeObserver', StillObserver);
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: () => 'blob:test/1',
    revokeObjectURL: () => undefined,
  });
});

afterEach(() => {
  cleanup();
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

// The frames of an animal play by themselves unless motion is reduced, so only the tests of the
// playing let them move.
function reduceMotion(reduced: boolean): void {
  vi.stubGlobal('matchMedia', () => ({ matches: reduced }));
}

const [FIRST, SECOND] = PROPOSED.tracks.map((track) => track.track) as [string, string];
const BEAR = required(SPECIES_CHOICES[1]).value;
const MALE = required(required(FIELDS[3]).choices[0]).value;

function proposed(
  track: string,
  field: string,
  value: string,
  model: string = MODEL.first,
): SequenceToAnswer['proposals'][number] {
  return { track, field, value, probability: 0.8, models: [model] };
}

// Both animals carry a sex: the species models agree on the first and differ on the second.
const WITH_SEX: SequenceToAnswer = {
  ...PROPOSED,
  proposals: [
    ...PROPOSED.proposals,
    proposed(FIRST, FIELD_IDS.sex, MALE),
    proposed(SECOND, FIELD_IDS.sex, MALE),
  ],
};

// Two animals on whose species the models agree, so an acceptance can take both.
const TWO_AGREED: SequenceToAnswer = {
  ...PROPOSED,
  proposals: [
    proposed(FIRST, FIELD_IDS.species, BEAR),
    proposed(FIRST, FIELD_IDS.species, BEAR, MODEL.second),
    proposed(SECOND, FIELD_IDS.species, BEAR),
  ],
};

// What the detector has found by the end of a stage: a third animal.
const THREE_ANIMALS: SequenceToAnswer = {
  ...PROPOSED,
  tracks: [...PROPOSED.tracks, required(TRACKS[2])],
};

// A sequence before the tracker ends.
const NO_TRACKS: SequenceToAnswer = { ...PROPOSED, tracks: [], proposals: [] };

const running = (sequence: SequenceToAnswer = PROPOSED): AnnotationCore =>
  proposalsCore(CONTENTS, sequence).answer('/media/get_preparation_progress', {
    outcome: CallOutcome.Done,
    answer: RUNNING_STAGES,
  });

// Holds each answer of one operation until the test releases it; the call is recorded at once.
function holding(api: AnnotationCore, held: OperationPath): () => void {
  const answered = api.call.bind(api);
  let release = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  api.call = async (path, input) => {
    const result = answered(path, input);
    if (path === held) {
      await gate;
    }
    return result;
  };
  return () => {
    release();
  };
}

const done = (): HTMLElement => screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`) });

async function chooseTigrillo(): Promise<void> {
  const species = within(screen.getByRole('region', { name: 'Especie' }));
  await user.click(required(species.getAllByRole('radio', { name: /Tigrillo/ })[0]));
}

const view = (): HTMLElement => screen.getByRole('region', { name: /^Vista de la secuencia/ });

// The walks read several cards, which takes longer than the default limit on a loaded node.
const WALK = { timeout: 20_000 };
const user = userEvent.setup({ delay: null });

function arrange(api: AnnotationCore = proposalsCore(CONTENTS)): AnnotationCore {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => <AnnotateSequence annotator={ANNOTATOR} assignment={ASSIGNMENT} />,
    },
  ]);
  render(<ApplicationFrame routes={routes} api={api} />);
  return api;
}

function inputs(api: AnnotationCore, path: string): readonly unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

async function card(): Promise<HTMLElement> {
  return screen.findByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
}

function animal(region: HTMLElement, number: number) {
  return within(within(region).getByRole('group', { name: `Animal ${String(number)}` }));
}

const UNREAD: OperationResult<'/media/get_preparation_progress'> = {
  outcome: CallOutcome.Refused,
  refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
};

const blank = (): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${TEXTS.blank}`) });

// Presses «Listo, siguiente» and gives the values of the answer that she saves, one line for
// each: the animal by its number, the field, the value, how she answered it and the model.
async function savedValues(api: AnnotationCore): Promise<readonly string[]> {
  await user.click(done());
  await waitFor(() => {
    expect(inputs(api, '/annotation/list_rule_violations')).toHaveLength(1);
  });
  const [checked] = inputs(api, '/annotation/list_rule_violations') as [
    components['schemas']['ListRuleViolationsInput'],
  ];
  return checked.answer.track_answers.flatMap((track) => {
    const number = THREE_ANIMALS.tracks.findIndex((one) => one.track === track.track) + 1;
    return track.field_answers
      .filter((given) => given.origin === 'AcceptedProposal')
      .map(
        (given) => `${String(number)} ${given.field} ${String(given.value)} ${String(given.model)}`,
      );
  });
}

const acceptedRows = (region: HTMLElement, number: number): number =>
  animal(region, number).queryAllByText(PROPOSAL_TEXTS.accepted).length;

describe('the proposals of two models (UC-02 E6)', () => {
  it(
    'shows both values where they differ and accepts what agrees on one animal alone',
    WALK,
    async () => {
      const api = arrange();
      const region = await card();

      expect(
        animal(region, 1).getByRole('button', { name: /^Oso andino .*aceptar en Especie/ }),
      ).toBeVisible();
      expect(animal(region, 2).getAllByRole('button', { name: /aceptar en Especie/ })).toHaveLength(
        2,
      );
      expect(animal(region, 2).getByText(PROPOSAL_TEXTS.waits)).toBeVisible();
      await user.click(within(region).getByRole('button', { name: /Aceptar lo que coincide/ }));

      expect(acceptedRows(region, 1)).toBe(2);
      expect(acceptedRows(region, 2)).toBe(0);
      // An acceptance waits for the save, so no answer reaches the core yet (D-296).
      expect(inputs(api, '/annotation/accept_proposals')).toEqual([]);
    },
  );

  it('saves each picked value with the model that she picked it from', WALK, async () => {
    const api = arrange();
    const region = await card();

    await user.click(animal(region, 1).getByRole('button', { name: /^Aceptar el animal/ }));
    await user.click(animal(region, 2).getByRole('button', { name: /Zorro.*modelo 2/ }));

    expect(animal(region, 2).getByText(PROPOSAL_TEXTS.accepted)).toBeVisible();
    expect(await savedValues(api)).toContainEqual(
      expect.stringMatching(new RegExp(`^2 ${FIELD_IDS.species} .+ ${MODEL.second}$`)),
    );
    expect(inputs(api, '/annotation/accept_proposals')).toEqual([]);
  });

  it('accepts one animal, then one field on every animal, at their buttons', WALK, async () => {
    arrange();
    const region = await card();

    await user.click(animal(region, 1).getByRole('button', { name: /^Aceptar el animal \(2\)/ }));

    expect(acceptedRows(region, 1)).toBe(2);
    expect(acceptedRows(region, 2)).toBe(0);
    // Every animal whose species the models agree on has its answer, so the act has nothing left.
    expect(
      within(region).queryByRole('button', {
        name: PROPOSAL_TEXTS.acceptFieldInAll('Especie'),
      }),
    ).toBeNull();
  });

  it('accepts a field on every animal at «Aceptar en todos»', WALK, async () => {
    arrange();
    const region = await card();

    await user.click(
      within(region).getByRole('button', {
        name: PROPOSAL_TEXTS.acceptFieldInAll('Especie'),
      }),
    );

    expect(animal(region, 1).getByText(PROPOSAL_TEXTS.accepted)).toBeVisible();
    expect(acceptedRows(region, 2)).toBe(0);
  });

  it('accepts the proposals of the selected animal alone with Enter', WALK, async () => {
    arrange(proposalsCore(CONTENTS, TWO_AGREED));
    const region = await card();

    view().focus();
    await user.keyboard('{Enter}');

    expect(acceptedRows(region, 1)).toBeGreaterThan(0);
    expect(acceptedRows(region, 2)).toBe(0);
  });

  it('accepts every selected animal with Enter', WALK, async () => {
    arrange(proposalsCore(CONTENTS, TWO_AGREED));
    const region = await card();

    await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.markAll }));
    view().focus();
    await user.keyboard('{Enter}');

    expect(acceptedRows(region, 1)).toBeGreaterThan(0);
    expect(acceptedRows(region, 2)).toBeGreaterThan(0);
  });

  it('names the first model of a value on which both models agree', WALK, async () => {
    const api = arrange(proposalsCore(CONTENTS, TWO_AGREED));
    const region = await card();

    await user.click(animal(region, 1).getByRole('button', { name: /^Oso andino/ }));

    expect(await savedValues(api)).toEqual([`1 ${FIELD_IDS.species} ${BEAR} ${MODEL.first}`]);
  });
});

describe('the frames and the removal of an animal (UC-02 V5)', () => {
  it('shows the frames of one animal and removes it with every box', WALK, async () => {
    const api = arrange();
    const region = await card();

    await user.click(animal(region, 2).getByRole('button', { name: /Ver Animal 2/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Cuadros de Animal 2' });
    expect(await within(dialog).findByRole('img', { name: /cuadro 1 de 2/ })).toBeVisible();
    await user.click(within(dialog).getByRole('button', { name: 'Cuadro siguiente' }));
    expect(within(dialog).getByText('Cuadro 2 de 2')).toBeVisible();
    await user.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
    await user.click(animal(region, 2).getByRole('button', { name: 'Quitar Animal 2' }));

    await waitFor(() => {
      expect(within(region).queryByRole('group', { name: 'Animal 2' })).toBeNull();
    });
    await waitFor(() => {
      expect(document.activeElement).toHaveClass('annotate__panel-body');
    });
    expect(inputs(api, '/annotation/get_animal_preview')).toEqual([
      expect.objectContaining({ track: PROPOSED.tracks[1]?.track }),
    ]);
    expect(inputs(api, '/annotation/delete_boxes')).toEqual([
      expect.objectContaining({
        deletion: {
          reach: 'WholeAnimal',
          track: PROPOSED.tracks[1]?.track,
          from_frame: null,
          stretch: null,
        },
      }),
    ]);
  });
});

describe('the proposals of an animal that she removes (UC-02 V5)', () => {
  it('leaves them out of the count of what agrees', WALK, async () => {
    arrange();
    const region = await card();

    await user.click(animal(region, 1).getByRole('button', { name: 'Quitar Animal 1' }));

    // The animals are numbered by their place, so the one that is left becomes «Animal 1».
    await waitFor(() => {
      expect(within(region).getAllByRole('group', { name: /^Animal/ })).toHaveLength(1);
    });
    expect(within(region).queryByRole('button', { name: /Aceptar lo que coincide/ })).toBeNull();
  });
});

describe('the animals of the card and of her selection (UC-02 V5)', () => {
  it('drops a removed animal from her selection', WALK, async () => {
    arrange();
    const region = await card();
    const second = screen.getByRole('checkbox', { name: /^Animal 2/ });
    await user.click(second);
    await user.click(second);

    await user.click(animal(region, 1).getByRole('button', { name: 'Quitar Animal 1' }));

    expect(await screen.findByText(ANSWER_TEXTS.noSelection)).toBeVisible();
  });

  it('gives a person no block in the card', WALK, async () => {
    arrange(proposalsCore(CONTENTS, { ...PROPOSED, tracks: [...PROPOSED.tracks, PERSON_TRACK] }));

    const region = await card();

    expect(within(region).getAllByRole('group')).toHaveLength(2);
  });
});

describe('a removal that the core refuses (UC-02 V5)', () => {
  it('says why and keeps the animal', WALK, async () => {
    arrange(
      proposalsCore(CONTENTS).answer('/annotation/delete_boxes', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      }),
    );
    const region = await card();

    await user.click(animal(region, 2).getByRole('button', { name: 'Quitar Animal 2' }));

    expect(await within(region).findByRole('alert')).toHaveTextContent(PROPOSAL_TEXTS.removeFailed);
    expect(within(region).getByRole('group', { name: 'Animal 2' })).toBeVisible();
  });

  it('drops the message of the refusal once she accepts', WALK, async () => {
    arrange(
      proposalsCore(CONTENTS).answer('/annotation/delete_boxes', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      }),
    );
    const region = await card();
    await user.click(animal(region, 2).getByRole('button', { name: 'Quitar Animal 2' }));
    await within(region).findByRole('alert');

    await user.click(animal(region, 1).getByRole('button', { name: /^Aceptar el animal/ }));

    expect(within(region).queryByRole('alert')).toBeNull();
  });
});

describe('the frames of an animal in a clip (UC-02 V5)', () => {
  it('moves the clip to the instant of each frame', WALK, async () => {
    const clip = required(MEDIA[3]);
    const at = (instant: string): (typeof PREVIEW.frames)[number] => ({
      ...required(PREVIEW.frames[0]),
      medium: clip.medium,
      instant,
    });
    arrange(
      proposalsCore(CONTENTS).answer('/annotation/get_animal_preview', {
        outcome: CallOutcome.Done,
        answer: { ...PREVIEW, frames: [at('PT1S'), at('PT2.5S')] },
      }),
    );
    const region = await card();
    await user.click(animal(region, 2).getByRole('button', { name: /Ver Animal 2/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Cuadros de Animal 2' });
    const video = await within(dialog).findByLabelText<HTMLVideoElement>(/cuadro 1 de 2/);
    video.dispatchEvent(new Event('loadedmetadata'));
    expect(video.currentTime).toBe(1);

    await user.click(within(dialog).getByRole('button', { name: 'Cuadro siguiente' }));

    expect(video.currentTime).toBe(2.5);
  });
});

describe('a sequence still in preparation (UC-02 E7)', () => {
  it(
    'shows the stages, saves nothing yet and sets the sequence aside at «Luego»',
    WALK,
    async () => {
      const api = arrange(
        proposalsCore(CONTENTS).answer('/media/get_preparation_progress', {
          outcome: CallOutcome.Done,
          answer: RUNNING_STAGES,
        }),
      );

      expect(await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'))).toBeVisible();
      expect(screen.getByRole('region', { name: PREPARING_TEXTS.cardTitle })).toHaveTextContent(
        '6. Etapa de vida',
      );
      const stages = within(
        screen.getByRole('region', { name: PREPARING_TEXTS.cardTitle }),
      ).getAllByRole('listitem');
      expect(stages[0]).toHaveTextContent(`: ${PREPARING_TEXTS.done}`);
      expect(stages[1]).toHaveTextContent(`: ${PREPARING_TEXTS.running}`);
      expect(stages[2]).toHaveTextContent(`: ${PREPARING_TEXTS.waiting}`);
      expect(screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`) })).toBeDisabled();
      expect(screen.getByRole('button', { name: new RegExp(`^${TEXTS.blank}`) })).toBeDisabled();
      expect(screen.getByRole('button', { name: new RegExp(`^${TEXTS.doubt}`) })).toBeDisabled();
      await user.click(screen.getByRole('button', { name: TEXTS.later }));

      await waitFor(() => {
        expect(inputs(api, '/annotation/set_aside_sequence')).toEqual([
          expect.objectContaining({ assignment: ASSIGNMENT, sequence: PROPOSED.sequence }),
        ]);
      });
      expect(inputs(api, '/annotation/record_sequence_answers')).toEqual([]);
    },
  );

  it('sets the sequence aside with what she accepted so far', WALK, async () => {
    const api = arrange(
      proposalsCore(CONTENTS).answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: RUNNING_STAGES,
      }),
    );
    const region = await card();
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));
    await user.click(animal(region, 1).getByRole('button', { name: /^Oso andino/ }));
    await waitFor(() => {
      expect(animal(region, 1).getByText(PROPOSAL_TEXTS.accepted)).toBeVisible();
    });

    await user.click(screen.getByRole('button', { name: TEXTS.later }));

    await waitFor(() => {
      expect(inputs(api, '/annotation/set_aside_sequence')).toHaveLength(1);
    });
    expect(JSON.stringify(inputs(api, '/annotation/set_aside_sequence'))).toContain(
      `"origin":"AcceptedProposal","model":"${MODEL.first}"`,
    );
  });

  it('says why when the core does not set the sequence aside', WALK, async () => {
    arrange(
      proposalsCore(CONTENTS)
        .answer('/media/get_preparation_progress', {
          outcome: CallOutcome.Done,
          answer: RUNNING_STAGES,
        })
        .answer('/annotation/set_aside_sequence', {
          outcome: CallOutcome.Refused,
          refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
        }),
    );
    const region = await card();
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));

    await user.click(screen.getByRole('button', { name: TEXTS.later }));

    expect(await within(region).findByRole('alert')).toHaveTextContent(PREPARING_TEXTS.laterFailed);
    expect(animal(region, 1).getByRole('button', { name: /^Oso andino/ })).toBeEnabled();
    expect(screen.getByRole('button', { name: TEXTS.later })).toBeEnabled();
  });

  it('shows what the sequence gained when a stage ends', WALK, async () => {
    const api = running();
    arrange(api);
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));

    api
      .answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: THREE_ANIMALS })
      .answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: PREPARED_STAGES,
      });

    const region = await card();
    expect(
      await within(region).findByRole('group', { name: 'Animal 3' }, { timeout: 8000 }),
    ).toBeVisible();
    expect(screen.queryByText(/^Preparando ·/)).toBeNull();
    expect(done()).toBeEnabled();
    // The tracks that a stage brings are no act of hers, so the sequence is not left open.
    expect(api.calls.map((call) => call.path)).not.toContain('/annotation/keep_partial_answer');
  });
});

describe('the guide of a first sequence (UC-02 V18)', () => {
  const guideCore = (): AnnotationCore =>
    proposalsCore(CONTENTS).answer('/annotation/list_guide_parts', {
      outcome: CallOutcome.Done,
      answer: ALL_PARTS,
    });
  // The guide opens once the core answers, so a test can find it one render before Radix turns
  // the pointer on inside it, and a click in that render fails.
  const dialog = async (title: string): Promise<HTMLElement> => {
    const shown = await screen.findByRole('dialog', { name: title });
    await waitFor(() => {
      expect(getComputedStyle(shown).pointerEvents).not.toBe('none');
    });
    return shown;
  };

  it('shows one part at a time and closes for good after the last', WALK, async () => {
    const api = arrange(guideCore());

    for (const part of ALL_PARTS.slice(0, -1)) {
      const shown = await dialog(GUIDE_TEXTS.parts[part.part].title);
      await user.click(within(shown).getByRole('button', { name: GUIDE_TEXTS.next }));
    }
    const timeline = await dialog(GUIDE_TEXTS.parts.Answer.title);
    await user.click(within(timeline).getByRole('button', { name: GUIDE_TEXTS.back }));
    const back = await dialog(GUIDE_TEXTS.parts.Timeline.title);
    await user.click(within(back).getByRole('button', { name: GUIDE_TEXTS.next }));
    const last = await dialog(GUIDE_TEXTS.parts.Answer.title);
    expect(last).toHaveTextContent('Paso 5 de 5');
    // Frame 520:92511 offers no skip on the last part.
    expect(within(last).queryByRole('button', { name: GUIDE_TEXTS.skip })).toBeNull();
    expect(inputs(api, '/annotation/close_guide')).toEqual([]);
    await user.click(within(last).getByRole('button', { name: GUIDE_TEXTS.finish }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(inputs(api, '/annotation/close_guide')).toEqual([{ annotator: ANNOTATOR }]);
  });

  it('shows at first only the parts that the core gives', WALK, async () => {
    arrange(
      proposalsCore(CONTENTS).answer('/annotation/list_guide_parts', {
        outcome: CallOutcome.Done,
        answer: ALL_PARTS.filter((each) => each.part !== 'ModelProposals'),
      }),
    );

    const first = await dialog(GUIDE_TEXTS.parts.Media.title);

    expect(first).toHaveTextContent('Paso 1 de 4');
  });

  it('ends at «Terminar la guía» and gives the screen the focus', WALK, async () => {
    const api = arrange(guideCore());
    await dialog(GUIDE_TEXTS.parts.Media.title);

    await user.click(screen.getByRole('button', { name: GUIDE_TEXTS.end }));

    expect(inputs(api, '/annotation/close_guide')).toEqual([{ annotator: ANNOTATOR }]);
    await waitFor(() => {
      expect(document.activeElement).toBe(screen.getByRole('region', { name: TEXTS.screenLabel }));
    });
  });

  it('stays open at a press outside it', WALK, async () => {
    arrange(guideCore());
    await dialog(GUIDE_TEXTS.parts.Media.title);

    // Radix starts to listen for presses one turn of the queue after the dialog mounts, and it
    // may wait for the click of the press before it closes.
    const turn = (): Promise<unknown> => new Promise((resolve) => setTimeout(resolve, 0));
    await turn();

    fireEvent.pointerDown(document.body);
    fireEvent.click(document.body);
    await turn();

    expect(screen.getByRole('dialog')).toBeVisible();
  });

  it('offers «Atrás» from the second part only', WALK, async () => {
    arrange(guideCore());

    const first = await dialog(GUIDE_TEXTS.parts.Media.title);

    expect(within(first).queryByRole('button', { name: GUIDE_TEXTS.back })).toBeNull();
  });

  it('skips with Esc and reopens from «Atajos» without closing it again', WALK, async () => {
    const api = arrange(guideCore());
    await dialog(GUIDE_TEXTS.parts.Media.title);

    await user.keyboard('{Escape}');
    await user.click(screen.getByRole('button', { name: 'Atajos de teclado' }));
    await user.click(screen.getByRole('button', { name: GUIDE_TEXTS.replay }));
    const again = await dialog(GUIDE_TEXTS.parts.Media.title);
    await user.click(within(again).getByRole('button', { name: GUIDE_TEXTS.skip }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(inputs(api, '/annotation/close_guide')).toEqual([{ annotator: ANNOTATOR }]);
    const [asked, replayed, ...later] = inputs(api, '/annotation/list_guide_parts');
    expect(asked).toMatchObject({ annotator: ANNOTATOR, from_help: false });
    expect(replayed).toMatchObject({ annotator: ANNOTATOR, from_help: true });
    expect(later).toEqual([]);
  });
});

describe('the keys that the guide names', () => {
  it('zooms the view with «+» and «-»', WALK, async () => {
    arrange();
    await card();

    screen.getByRole('region', { name: /^Vista de la secuencia/ }).focus();
    await user.keyboard('++-');

    expect(screen.getByText(TEXTS.zoomLevel(nextZoom(100, 1)))).toBeVisible();
  });

  it('lists Enter in «Atajos» where the sequence carries proposals', WALK, async () => {
    arrange();
    await card();

    await user.click(screen.getByRole('button', { name: 'Atajos de teclado' }));

    expect(await screen.findByRole('dialog')).toHaveTextContent(SHORTCUT_TEXTS.keys.accept);
  });

  it('plays and pauses a clip with Space, and leaves Space to a button', WALK, async () => {
    const played = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined);
    arrange(proposalsCore(CONTENTS, { ...PROPOSED, media: [required(MEDIA[3])] }));
    await card();
    const view = screen.getByRole('region', { name: /^Vista de la secuencia/ });
    await waitFor(() => {
      expect(view.querySelector('video')).not.toBeNull();
    });
    played.mockClear();

    view.focus();
    await user.keyboard(' ');
    expect(played).toHaveBeenCalledTimes(1);
    screen.getByRole('button', { name: TEXTS.zoomIn }).focus();

    await user.keyboard(' ');
    expect(played).toHaveBeenCalledTimes(1);
    played.mockRestore();
  });
});

describe('what an acceptance and a preparation leave alone', () => {
  it('keeps the value that she chose when she accepts what agrees', WALK, async () => {
    const api = arrange();
    const region = await card();

    const species = within(screen.getByRole('region', { name: 'Especie' }));
    await user.click(required(species.getAllByRole('radio', { name: /Tigrillo/ })[0]));
    await user.click(within(region).getByRole('button', { name: /Aceptar lo que coincide/ }));

    await waitFor(() => {
      expect(animal(region, 1).getAllByText(PROPOSAL_TEXTS.accepted)).toHaveLength(1);
    });
    expect(animal(region, 1).getByText(PROPOSAL_TEXTS.chosen)).toBeVisible();
    // Her species stays in place of the model's.
    expect(await savedValues(api)).toEqual([expect.stringContaining(`1 ${FIELD_IDS.behaviour} `)]);
  });

  it('offers a second behaviour beside the one that she marked, and takes it', WALK, async () => {
    arrange();
    const region = await card();

    // A behaviour takes several values, so each of its choices is a button that stays pressed.
    const eats = screen
      .getAllByRole('button', { pressed: false })
      .filter((one) => one.textContent.includes('Come'));
    await user.click(required(eats[0]));
    await user.click(animal(region, 1).getByRole('button', { name: /^Camina/ }));

    await waitFor(() => {
      expect(animal(region, 1).getByText('Come, Camina')).toBeVisible();
    });
    // She chose one of the two values, so the row does not call the pair accepted.
    expect(animal(region, 1).queryByText(PROPOSAL_TEXTS.accepted)).toBeNull();
    expect(animal(region, 1).queryByRole('button', { name: /^Camina/ })).toBeNull();
  });

  it('saves nothing while the core has not answered a removal', WALK, async () => {
    const api = proposalsCore(CONTENTS);
    holding(api, '/annotation/delete_boxes');
    arrange(api);
    const region = await card();

    await user.click(animal(region, 1).getByRole('button', { name: 'Quitar Animal 1' }));
    view().focus();
    await user.keyboard('adb{Enter}');

    expect(animal(region, 2).getByRole('button', { name: 'Quitar Animal 2' })).toBeDisabled();
    expect(done()).toBeDisabled();
    // Enter accepts nothing either while the removal waits.
    expect(animal(region, 1).queryByText(PROPOSAL_TEXTS.accepted)).toBeNull();
    expect(screen.queryByText(/No lo sé/)).toBeNull();
    expect(inputs(api, '/annotation/list_rule_violations')).toEqual([]);
    expect(inputs(api, '/annotation/record_sequence_answers')).toEqual([]);
  });

  it('keeps the focus in the panel once the pressed button goes', WALK, async () => {
    arrange();
    const region = await card();

    animal(region, 1)
      .getByRole('button', { name: /^Oso andino/ })
      .focus();
    await user.keyboard('{Enter}');

    await waitFor(() => {
      expect(document.activeElement).toHaveClass('annotate__panel-body');
    });
  });

  it('takes her to the control of a field at «Otra», for that animal', WALK, async () => {
    arrange();
    const region = await card();

    await user.click(animal(region, 2).getByRole('button', { name: 'Otra: Especie de Animal 2' }));

    const species = screen.getByRole('region', { name: 'Especie' });
    expect(species).toContainElement(document.activeElement as HTMLElement);
    await user.click(required(within(species).getAllByRole('radio', { name: /Tigrillo/ })[0]));
    expect(animal(region, 2).getByText(PROPOSAL_TEXTS.chosen)).toBeVisible();
    expect(animal(region, 1).queryByText(PROPOSAL_TEXTS.chosen)).toBeNull();
  });

  it('asks again when a read of the stages fails while some are left', WALK, async () => {
    const api = running();
    arrange(api);
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));
    const asked = (): number => inputs(api, '/media/get_preparation_progress').length;
    const before = asked();

    api.answer('/media/get_preparation_progress', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    });
    await waitFor(
      () => {
        expect(asked()).toBeGreaterThan(before);
      },
      { timeout: 8000 },
    );
    api.answer('/media/get_preparation_progress', {
      outcome: CallOutcome.Done,
      answer: PREPARED_STAGES,
    });

    await waitFor(
      () => {
        expect(screen.queryByText(/^Preparando ·/)).toBeNull();
      },
      { timeout: 8000 },
    );
  });

  it('leaves Enter on a button to that button', WALK, async () => {
    const api = arrange();
    const region = await card();

    animal(region, 1).getByRole('button', { name: 'Ver Animal 1' }).focus();
    await user.keyboard('{Enter}');

    expect(await screen.findByRole('dialog', { name: 'Cuadros de Animal 1' })).toBeVisible();
    expect(inputs(api, '/annotation/accept_proposals')).toEqual([]);
  });

  it('ignores the keys A, D and B while a stage is left', WALK, async () => {
    const api = arrange(running());
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));

    screen.getByRole('region', { name: /^Vista de la secuencia/ }).focus();
    await user.keyboard('adb');

    expect(screen.queryByText(/No lo sé/)).toBeNull();
    expect(inputs(api, '/annotation/list_rule_violations')).toEqual([]);
    expect(inputs(api, '/annotation/record_sequence_answers')).toEqual([]);
  });

  it('keeps this sequence when the core already gives the next one', WALK, async () => {
    const api = running();
    arrange(api);
    const region = await card();
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));

    api
      .answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: NEXT_SEQUENCE })
      .answer('/annotation/list_tracks', {
        outcome: CallOutcome.Done,
        answer: [...THREE_ANIMALS.tracks],
      })
      .answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: PREPARED_STAGES,
      });

    expect(
      await within(region).findByRole('group', { name: 'Animal 3' }, { timeout: 8000 }),
    ).toBeVisible();
    // The proposals stay those of this sequence, since the next one's are not asked for.
    await user.click(animal(region, 1).getByRole('button', { name: /^Aceptar el animal/ }));

    expect(animal(region, 1).getAllByText(PROPOSAL_TEXTS.accepted)).toHaveLength(2);
  });

  it('reopens from «Atajos» with the parts that the core gives', WALK, async () => {
    // The core leaves out the part on the proposals of a blind batch (UC-02 V17.1). proposalsCore
    // answers the first question with no part, as the core does once she closed the guide.
    const core = proposalsCore(CONTENTS, { ...PROPOSED, blind: true, proposals: [] });
    const api = arrange(core);
    await screen.findByText(PROPOSAL_TEXTS.blindTitle);
    await waitFor(() => {
      expect(inputs(api, '/annotation/list_guide_parts')).toHaveLength(1);
    });
    core.answer('/annotation/list_guide_parts', {
      outcome: CallOutcome.Done,
      answer: ALL_PARTS.filter((each) => each.part !== 'ModelProposals'),
    });

    await user.click(screen.getByRole('button', { name: 'Atajos de teclado' }));
    await user.click(screen.getByRole('button', { name: GUIDE_TEXTS.replay }));

    expect(await screen.findByRole('dialog')).toHaveTextContent('Paso 1 de 4');
  });
});

describe('the fields that are closed to a proposal (UC-02 step 2 and E6)', () => {
  it('keeps what depends on the species out while the models name two', WALK, async () => {
    arrange(proposalsCore(CONTENTS, WITH_SEX));
    const region = await card();

    expect(region).toHaveTextContent('«Sexo» espera tu especie.');
    expect(animal(region, 1).getByRole('button', { name: /^Macho/ })).toBeVisible();
    expect(animal(region, 2).getByText(PROPOSAL_TEXTS.waits)).toBeVisible();
    expect(animal(region, 2).queryByRole('button', { name: /^Aceptar el animal/ })).toBeNull();
    await user.click(within(region).getByRole('button', { name: PROPOSAL_TEXTS.acceptAgreed(3) }));

    expect(animal(region, 1).getAllByText(PROPOSAL_TEXTS.accepted)).toHaveLength(3);
    // The sex of the second animal waits for her species, so the press leaves it out.
    expect(animal(region, 2).queryByText(PROPOSAL_TEXTS.accepted)).toBeNull();
  });

  it('shows a Final field as done, and offers, counts and takes nothing on it', WALK, async () => {
    const fields = PROPOSED.fields.map((status) =>
      status.field === FIELD_IDS.species ? { ...status, progress: 'Done' as const } : status,
    );
    const api = arrange(proposalsCore(CONTENTS, { ...WITH_SEX, fields }));
    const region = await card();

    expect(animal(region, 1).getByText(PROPOSAL_TEXTS.done)).toBeVisible();
    expect(animal(region, 1).queryByRole('button', { name: /aceptar en Especie/ })).toBeNull();
    expect(
      within(region).queryByRole('button', {
        name: PROPOSAL_TEXTS.acceptFieldInAll('Especie'),
      }),
    ).toBeNull();
    expect(region).toHaveTextContent(PROPOSAL_TEXTS.title);
    expect(region).not.toHaveTextContent('espera tu especie');
    // A Final species is answered, so the sex of the second animal no longer waits.
    await user.click(within(region).getByRole('button', { name: PROPOSAL_TEXTS.acceptAgreed(3) }));

    expect(animal(region, 2).getByText(PROPOSAL_TEXTS.accepted)).toBeVisible();
    expect((await savedValues(api)).join()).not.toContain(FIELD_IDS.species);
  });
});

describe('what she chooses after an acceptance (UC-02 V5.4)', () => {
  it('keeps the species that she chose after accepting what agrees', WALK, async () => {
    arrange();
    const region = await card();
    await user.click(within(region).getByRole('button', { name: /Aceptar lo que coincide/ }));

    await chooseTigrillo();

    expect(animal(region, 1).getAllByText(PROPOSAL_TEXTS.accepted)).toHaveLength(1);
    expect(animal(region, 1).getByText('Tigrillo')).toBeVisible();
  });

  it('keeps the species that she chose after pressing one value', WALK, async () => {
    arrange();
    const region = await card();
    await user.click(animal(region, 1).getByRole('button', { name: /^Oso andino/ }));

    await chooseTigrillo();

    expect(animal(region, 1).getByText('Tigrillo')).toBeVisible();
    expect(animal(region, 1).queryByText(PROPOSAL_TEXTS.accepted)).toBeNull();
  });

  it('keeps a count that she raised, which the note of the card gives', WALK, async () => {
    arrange();
    const region = await card();
    await chooseTigrillo();
    await user.click(animal(region, 1).getByRole('button', { name: /^Camina/ }));
    await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.biggerGroup }));

    expect(region).toHaveTextContent('Cuántos sale de las pistas: 2 tigrillo.');
  });

  it('records as her own a value that she removes and picks again', WALK, async () => {
    arrange();
    const region = await card();
    await user.click(animal(region, 1).getByRole('button', { name: /^Camina/ }));
    await waitFor(() => {
      expect(animal(region, 1).getByText(PROPOSAL_TEXTS.accepted)).toBeVisible();
    });
    const walks = (): HTMLElement =>
      required(
        screen
          .getAllByRole('button')
          .find((one) => one.hasAttribute('aria-pressed') && one.textContent.includes('Camina')),
      );

    await user.click(walks());
    await user.click(walks());

    expect(animal(region, 1).getByText(PROPOSAL_TEXTS.chosen)).toBeVisible();
    expect(animal(region, 1).queryByText(PROPOSAL_TEXTS.accepted)).toBeNull();
  });

  it('names the box after the species that she chooses', WALK, async () => {
    arrange();
    await card();

    await chooseTigrillo();

    expect(await screen.findByText('Animal 1 · tigrillo')).toBeVisible();
  });
});

describe('the preparation of a sequence without tracks (UC-02 E7)', () => {
  it('says that the tracks and her answer will come, with the acts waiting', WALK, async () => {
    arrange(running(NO_TRACKS));

    expect(await screen.findByText(PREPARING_TEXTS.tracksToCome)).toBeVisible();
    expect(screen.getByText(PREPARING_TEXTS.answerToCome)).toBeVisible();
    expect(done()).toBeDisabled();
    expect(screen.getByRole('button', { name: new RegExp(`^${TEXTS.doubt}`) })).toBeDisabled();
  });

  it('says that there are no tracks once the tracker has ended with none', WALK, async () => {
    arrange(
      proposalsCore(CONTENTS, NO_TRACKS).answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: {
          stages: RUNNING_STAGES.stages.map((stage, at) => ({ ...stage, done: at < 2 })),
          stages_left: 4,
        },
      }),
    );
    await screen.findByText(PREPARING_TEXTS.answerToCome);

    expect(screen.getByText(ANSWER_TEXTS.noTracks)).toBeVisible();
  });

  it('sets it aside once, never as blank, and shows the next one', WALK, async () => {
    const api = running(NO_TRACKS);
    const release = holding(api, '/annotation/set_aside_sequence');
    arrange(api);
    await screen.findByText(PREPARING_TEXTS.tracksToCome);
    const later = screen.getByRole('button', { name: TEXTS.later });
    await user.click(later);
    await user.click(later);
    const reads = inputs(api, '/annotation/get_next_sequence').length;

    release();

    await waitFor(() => {
      expect(inputs(api, '/annotation/get_next_sequence').length).toBeGreaterThan(reads);
    });
    expect(inputs(api, '/annotation/set_aside_sequence')).toMatchObject([
      { partial_answer: { blank: false } },
    ]);
  });

  it('says in the footer why the core does not set it aside', WALK, async () => {
    arrange(
      running(NO_TRACKS).answer('/annotation/set_aside_sequence', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      }),
    );
    await screen.findByText(PREPARING_TEXTS.tracksToCome);

    await user.click(screen.getByRole('button', { name: TEXTS.later }));

    expect(await screen.findByRole('alert')).toHaveTextContent(PREPARING_TEXTS.laterFailed);
  });

  it('names in the footer what she accepted while it is prepared', WALK, async () => {
    arrange(running(TWO_AGREED));
    const region = await card();
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));
    const footer = (): HTMLElement => screen.getByRole('contentinfo', { name: TEXTS.footerLabel });
    expect(footer()).toHaveTextContent(PREPARING_TEXTS.nothingYet);

    await user.click(
      within(region).getByRole('button', {
        name: PROPOSAL_TEXTS.acceptFieldInAll('Especie'),
      }),
    );

    await waitFor(() => {
      expect(footer()).toHaveTextContent('Especie');
    });
    expect(footer()).not.toHaveTextContent(PREPARING_TEXTS.nothingYet);
  });

  it('holds the save until the results of the last stage show', WALK, async () => {
    const api = running();
    arrange(api);
    const region = await card();
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));
    const refused = {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    } as const;
    const asks = async (path: OperationPath, more: number): Promise<void> => {
      const before = inputs(api, path).length;
      await waitFor(
        () => {
          expect(inputs(api, path).length).toBeGreaterThanOrEqual(before + more);
        },
        { timeout: 12_000 },
      );
    };

    api
      .answer('/annotation/get_next_sequence', refused)
      .answer('/annotation/list_tracks', refused)
      .answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: PREPARED_STAGES,
      });
    // A second ask shows that the first refusal did not end the reading.
    await asks('/annotation/get_next_sequence', 2);
    expect(done()).toBeDisabled();
    api.answer('/annotation/get_next_sequence', {
      outcome: CallOutcome.Done,
      answer: NEXT_SEQUENCE,
    });
    await asks('/annotation/list_tracks', 2);
    expect(done()).toBeDisabled();
    api.answer('/annotation/list_tracks', {
      outcome: CallOutcome.Done,
      answer: [...THREE_ANIMALS.tracks],
    });

    expect(
      await within(region).findByRole('group', { name: 'Animal 3' }, { timeout: 8000 }),
    ).toBeVisible();
    expect(done()).toBeEnabled();
  });

  it('asks for the stages again when the background work changes', WALK, async () => {
    // The clock moves with real time, so the waits of the test still end.
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const api = proposalsCore(CONTENTS, NO_TRACKS);
    arrange(api);
    // With no track «No hay animal» waits for the first answer, so it shows that the answer came.
    await waitFor(() => {
      expect(blank()).toBeEnabled();
    });
    expect(inputs(api, '/media/get_preparation_progress')).toHaveLength(1);

    api.announce(ShellList.BackgroundTasks);

    await waitFor(() => {
      expect(inputs(api, '/media/get_preparation_progress')).toHaveLength(2);
    });
    // Once no stage is left, a refused read is not asked again.
    api.answer('/media/get_preparation_progress', UNREAD);
    api.announce(ShellList.BackgroundTasks);
    await waitFor(() => {
      expect(inputs(api, '/media/get_preparation_progress')).toHaveLength(3);
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(PREPARATION_POLL_MS + 500);
    });
    expect(inputs(api, '/media/get_preparation_progress')).toHaveLength(3);
  });
});

describe('the frames of one animal play once (UC-02 V5.2)', () => {
  const count = (frame: number, of: number): string => PREVIEW_TEXTS.frame(frame, of);
  const threeFrames = (): AnnotationCore =>
    proposalsCore(CONTENTS).answer('/annotation/get_animal_preview', {
      outcome: CallOutcome.Done,
      answer: { ...PREVIEW, frames: [...PREVIEW.frames, required(PREVIEW.frames[0])] },
    });
  const open = async (): Promise<ReturnType<typeof animal>> => {
    const region = await card();
    await user.click(animal(region, 2).getByRole('button', { name: /Ver Animal 2/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Cuadros de Animal 2' });
    await within(dialog).findByRole('img', { name: /cuadro 1 de/ });
    return within(dialog);
  };

  it('plays them as it opens, stops at the last and starts again', WALK, async () => {
    reduceMotion(false);
    arrange();
    const dialog = await open();

    expect(
      await dialog.findByRole('button', { name: PREVIEW_TEXTS.play }, { timeout: 8000 }),
    ).toBeVisible();
    expect(dialog.getByText(count(2, 2))).toBeVisible();
    await user.click(dialog.getByRole('button', { name: PREVIEW_TEXTS.play }));
    expect(dialog.getByText(count(1, 2))).toBeVisible();
    expect(await dialog.findByText(count(2, 2), undefined, { timeout: 8000 })).toBeVisible();
  });

  it('steps back and forth, and a step pauses the playing', WALK, async () => {
    reduceMotion(false);
    arrange(threeFrames());
    const dialog = await open();

    await user.click(dialog.getByRole('button', { name: PREVIEW_TEXTS.next }));
    expect(dialog.getByRole('button', { name: PREVIEW_TEXTS.play })).toBeVisible();
    await user.click(dialog.getByRole('button', { name: PREVIEW_TEXTS.next }));
    expect(dialog.getByRole('button', { name: PREVIEW_TEXTS.next })).toBeDisabled();
    await user.click(dialog.getByRole('button', { name: PREVIEW_TEXTS.previous }));

    expect(dialog.getByText(count(2, 3))).toBeVisible();
    await user.click(dialog.getByRole('button', { name: PREVIEW_TEXTS.play }));
    await user.click(dialog.getByRole('button', { name: PREVIEW_TEXTS.previous }));
    expect(dialog.getByRole('button', { name: PREVIEW_TEXTS.play })).toBeVisible();
  });

  it('opens on a still frame where motion is reduced', WALK, async () => {
    arrange();

    const dialog = await open();

    expect(dialog.getByRole('button', { name: PREVIEW_TEXTS.play })).toBeVisible();
  });

  it.each<{
    case: string;
    result: OperationResult<'/annotation/get_animal_preview'>;
    said: string;
  }>([
    {
      case: 'the detector drew no box',
      result: { outcome: CallOutcome.Done, answer: { ...PREVIEW, frames: [] } },
      said: PREVIEW_TEXTS.none,
    },
    {
      case: 'the core refuses the read',
      result: {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      },
      said: PREVIEW_TEXTS.failed,
    },
  ])('says why it shows no frame when $case', WALK, async ({ result, said }) => {
    arrange(proposalsCore(CONTENTS).answer('/annotation/get_animal_preview', result));
    const region = await card();

    await user.click(animal(region, 2).getByRole('button', { name: /Ver Animal 2/ }));

    const dialog = await screen.findByRole('dialog', { name: 'Cuadros de Animal 2' });
    await waitFor(() => {
      expect(dialog).toHaveTextContent(said);
    });
  });

  it('returns the focus to «Ver» once the dialog closes', WALK, async () => {
    arrange();
    const region = await card();
    const see = animal(region, 2).getByRole('button', { name: 'Ver Animal 2' });
    see.focus();
    await user.keyboard('{Enter}');
    await screen.findByRole('dialog', { name: 'Cuadros de Animal 2' });

    await user.keyboard('{Escape}');

    await waitFor(() => {
      expect(document.activeElement).toBe(see);
    });
  });

  it('returns the focus to the panel once the animal is gone', WALK, async () => {
    const api = running();
    arrange(api);
    await screen.findByText(PREPARING_TEXTS.ring('2 de 6: pistas'));
    await open();

    api
      .answer('/annotation/get_next_sequence', {
        outcome: CallOutcome.Done,
        answer: { ...PROPOSED, tracks: PROPOSED.tracks.slice(0, 1) },
      })
      .answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: PREPARED_STAGES,
      });

    await waitFor(
      () => {
        expect(document.activeElement).toHaveClass('annotate__panel-body');
      },
      { timeout: 8000 },
    );
  });
});

describe('a preparation that the core has not told of yet (UC-02 E7.2)', () => {
  it('holds the save, says why and asks again after a refused first read', WALK, async () => {
    const api = proposalsCore(CONTENTS, NO_TRACKS).answer(
      '/media/get_preparation_progress',
      UNREAD,
    );
    arrange(api);
    expect(await screen.findByRole('alert')).toHaveTextContent(PREPARING_TEXTS.unreadable);
    expect(screen.getByText(PREPARING_TEXTS.tracksUnknown)).toBeVisible();
    expect(blank()).toBeDisabled();
    expect(screen.getByRole('button', { name: TEXTS.later })).toBeEnabled();
    view().focus();
    await user.keyboard('b');

    api
      .answer('/annotation/get_next_sequence', {
        outcome: CallOutcome.Done,
        answer: THREE_ANIMALS,
      })
      .answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: PREPARED_STAGES,
      });

    const region = await screen.findByRole(
      'region',
      { name: PROPOSAL_TEXTS.cardLabel },
      { timeout: 8000 },
    );
    expect(animal(region, 3).getByRole('button', { name: 'Ver Animal 3' })).toBeVisible();
    expect(done()).toBeEnabled();
    expect(inputs(api, '/annotation/list_rule_violations')).toEqual([]);
  });

  it(
    'holds a sequence without tracks, with nothing said, until the first answer',
    WALK,
    async () => {
      const api = proposalsCore(CONTENTS, NO_TRACKS);
      const release = holding(api, '/media/get_preparation_progress');
      arrange(api);
      await screen.findByText(PREPARING_TEXTS.tracksUnknown);

      await waitFor(() => {
        expect(blank()).toBeDisabled();
      });
      // «Luego» saves nothing, so it stays available while the saves wait for the core.
      expect(screen.getByRole('button', { name: TEXTS.later })).toBeEnabled();
      expect(screen.queryByRole('alert')).toBeNull();
      release();

      await waitFor(() => {
        expect(blank()).toBeEnabled();
      });
    },
  );

  it('holds no sequence with tracks while the first read is on its way', WALK, async () => {
    const api = proposalsCore(CONTENTS);
    holding(api, '/media/get_preparation_progress');
    arrange(api);
    await card();

    await waitFor(() => {
      expect(done()).toBeEnabled();
    });
  });

  it('holds a sequence with tracks too once the core refuses the read', WALK, async () => {
    const api = proposalsCore(CONTENTS).answer('/media/get_preparation_progress', UNREAD);
    arrange(api);
    const region = await card();

    expect(await screen.findByRole('alert')).toHaveTextContent(PREPARING_TEXTS.unreadable);
    expect(screen.getByText(PREPARING_TEXTS.answerUnknown)).toBeVisible();
    expect(done()).toBeDisabled();
    // She accepts while the stages are unread, and the value stays in her draft.
    await user.click(animal(region, 1).getByRole('button', { name: /^Aceptar el animal/ }));
    expect(animal(region, 1).getAllByText(PROPOSAL_TEXTS.accepted)).toHaveLength(2);

    // The stages ended meanwhile, so the save opens only on what they brought.
    api
      .answer('/annotation/get_next_sequence', {
        outcome: CallOutcome.Done,
        answer: THREE_ANIMALS,
      })
      .answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: PREPARED_STAGES,
      });
    await waitFor(
      () => {
        expect(done()).toBeEnabled();
      },
      { timeout: 8000 },
    );
    expect(animal(region, 3).getByRole('button', { name: 'Ver Animal 3' })).toBeVisible();
  });

  it.each([
    { sequence: PROPOSED, save: done, tracks: 'with tracks' },
    { sequence: NO_TRACKS, save: blank, tracks: 'without tracks' },
  ])(
    'holds no save on a sequence $tracks and asks once where the core has no such read',
    WALK,
    async ({ sequence, save }) => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      const api = proposalsCore(CONTENTS, sequence).answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Refused,
        refusal: { status: 501, body: { exception: 'OperationNotBuilt' } },
      });
      arrange(api);

      await waitFor(() => {
        expect(save()).toBeEnabled();
      });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(PREPARATION_POLL_MS + 500);
      });

      expect(save()).toBeEnabled();
      expect(screen.queryByRole('alert')).toBeNull();
      expect(screen.queryByText(PREPARING_TEXTS.answerUnknown)).toBeNull();
      expect(inputs(api, '/media/get_preparation_progress')).toHaveLength(1);
    },
  );

  it('says in the footer why «Luego» failed, before why the save waits', WALK, async () => {
    const api = proposalsCore(CONTENTS, NO_TRACKS)
      .answer('/media/get_preparation_progress', UNREAD)
      .answer('/annotation/set_aside_sequence', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      });
    arrange(api);
    expect(await screen.findByRole('alert')).toHaveTextContent(PREPARING_TEXTS.unreadable);

    await user.click(screen.getByRole('button', { name: TEXTS.later }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(PREPARING_TEXTS.laterFailed);
    });
  });

  it('reads a sequence without tracks again once the first answer comes', WALK, async () => {
    const api = proposalsCore(CONTENTS, NO_TRACKS);
    const release = holding(api, '/media/get_preparation_progress');
    arrange(api);
    await screen.findByText(PREPARING_TEXTS.tracksUnknown);

    // The last stage ended between the read of the sequence and the answer on the stages. The
    // second read of the sequence fails once, and the footer says why the save waits.
    api.answer('/annotation/get_next_sequence', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    });
    release();
    expect(await screen.findByRole('alert')).toHaveTextContent(PREPARING_TEXTS.unreadable);
    api.answer('/annotation/get_next_sequence', {
      outcome: CallOutcome.Done,
      answer: THREE_ANIMALS,
    });

    const region = await screen.findByRole(
      'region',
      { name: PROPOSAL_TEXTS.cardLabel },
      { timeout: 8000 },
    );
    expect(animal(region, 3).getByRole('button', { name: 'Ver Animal 3' })).toBeVisible();
  });
});

describe('the subtitle of a disagreement (UC-02 E6.1)', () => {
  it('stops naming the waiting field once she answers the species', WALK, async () => {
    arrange(proposalsCore(CONTENTS, WITH_SEX));
    const region = await card();
    expect(region).toHaveTextContent('«Sexo» espera tu especie.');

    await user.click(animal(region, 2).getByRole('button', { name: /^Tigrillo/ }));

    await waitFor(() => {
      expect(region).not.toHaveTextContent('espera tu especie');
    });
  });

  it('names no waiting field where the models differ on the sex alone', WALK, async () => {
    const female = required(required(FIELDS[3]).choices[1]).value;
    arrange(
      proposalsCore(CONTENTS, {
        ...TWO_AGREED,
        // A person has no proposed species, and no field of theirs waits for one.
        tracks: [...TWO_AGREED.tracks, PERSON_TRACK],
        proposals: [
          ...TWO_AGREED.proposals,
          proposed(FIRST, FIELD_IDS.sex, MALE),
          proposed(FIRST, FIELD_IDS.sex, female, MODEL.second),
        ],
      }),
    );
    const region = await card();

    expect(region).toHaveTextContent(PROPOSAL_TEXTS.disagreementTitle);
    expect(region).not.toHaveTextContent('espera tu especie');
  });
});
