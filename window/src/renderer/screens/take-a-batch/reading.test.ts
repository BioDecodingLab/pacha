import { describe, expect, it } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import {
  ASSIGNMENT_ID,
  BatchesCore,
  mainFlowSetup,
  OFFERS,
  ANNOTATOR,
  REVIEW_HELD,
  REVIEW_NOBODY,
  reviewAssignmentOf,
  SURVEY_ID,
  CAMERA_IDS,
} from './fixtures.ts';
import {
  NO_NAMES,
  Problem,
  problemOf,
  readMediaWait,
  readNames,
  readOffers,
  readOpenAssignment,
  readReviewOffers,
  readTake,
} from './reading.ts';

const refused = (status: number, body?: unknown) =>
  ({ outcome: CallOutcome.Refused, refusal: { status, body } }) as const;

describe('problemOf', () => {
  it('reads a 403 as an act outside her roles', () => {
    expect(problemOf(refused(403, { exception: 'ActOutsideRole' }))).toBe(Problem.Role);
  });

  it('reads a 503 for the cloud store as E6', () => {
    expect(problemOf(refused(503, { exception: 'CloudStoreUnavailable' }))).toBe(Problem.Cloud);
  });

  it('reads a 503 for a core that has not started as no core', () => {
    expect(problemOf(refused(503, { exception: 'CoreNotStarted' }))).toBe(Problem.NoCore);
  });

  it.each(['TrustedTimeUnknown', 'SecureStoreUnavailable'])(
    'reads a 503 for %s as a fault that she cannot fix',
    (reason) => {
      expect(problemOf(refused(503, { exception: reason }))).toBe(Problem.Fault);
    },
  );

  it('reads a 503 with no body as a fault', () => {
    expect(problemOf(refused(503))).toBe(Problem.Fault);
  });

  it.each([404, 422, 500, 501])('reads a %s as a fault', (status) => {
    expect(problemOf(refused(status, { exception: 'CoreFault' }))).toBe(Problem.Fault);
  });

  it('reads a core that does not answer and a call that did not leave', () => {
    expect(problemOf({ outcome: CallOutcome.CoreUnavailable })).toBe(Problem.NoCore);
    expect(problemOf({ outcome: CallOutcome.NotSent })).toBe(Problem.NotSent);
  });
});

describe('readOffers', () => {
  it('reads the list and the counts of the chips', async () => {
    const reading = await readOffers(new BatchesCore(), ANNOTATOR, 'All');

    expect(reading.kind).toBe('offers');
    if (reading.kind === 'offers') {
      expect(reading.offers).toHaveLength(OFFERS.length);
      expect(reading.counts?.All).toBe(OFFERS.length);
    }
  });

  it('reads the open assignment when the list answers that one is open', async () => {
    const setup = mainFlowSetup();
    setup.open = {
      assignment: 'eeeeeeee-0000-4000-8000-000000000002',
      batch: OFFERS[0]?.batch ?? '',
      code: 'RIV25-1003-5b02',
      holder: ANNOTATOR,
      kind: 'annotation',
      media_size: 1,
      sequence_count: 120,
      sequences_left: 106,
      state: 'Being worked',
    };

    const reading = await readOffers(new BatchesCore(setup), ANNOTATOR, 'All');

    expect(reading).toMatchObject({ kind: 'open', assignment: { code: 'RIV25-1003-5b02' } });
  });

  it('reads a refusal of the list as a problem', async () => {
    const setup = mainFlowSetup();
    setup.cloudDown = true;

    const reading = await readOffers(new BatchesCore(setup), ANNOTATOR, 'All');

    expect(reading).toStrictEqual({ kind: 'problem', problem: Problem.Cloud });
  });
});

describe('readOpenAssignment', () => {
  it('asks for the annotation kind and gives nothing when she holds none', async () => {
    const core = new BatchesCore();

    expect(await readOpenAssignment(core, ANNOTATOR, 'annotation')).toBeUndefined();
    expect(core.calls[0]).toStrictEqual({
      path: '/annotation/get_open_assignment',
      input: { holder: ANNOTATOR, kind: 'annotation' },
    });
  });
});

describe('readNames', () => {
  it('reads each survey and camera once and keeps the names already known', async () => {
    const core = new BatchesCore();

    const first = await readNames(core, ANNOTATOR, OFFERS, NO_NAMES);
    const callsAfterFirst = core.calls.length;
    const second = await readNames(core, ANNOTATOR, OFFERS, first);

    expect(first.surveys.get(SURVEY_ID)).toBe('Monitoreo 2025');
    expect(first.cameras.get(CAMERA_IDS.RIV20)).toBe('RIV20');
    expect(core.callsTo('/field_register/get_survey')).toBe(1);
    expect(core.callsTo('/field_register/get_camera')).toBe(4);
    expect(core.calls).toHaveLength(callsAfterFirst);
    expect(second.cameras.size).toBe(4);
  });

  it('leaves out the name that the core cannot give', async () => {
    const setup = mainFlowSetup();
    setup.namesUnknown = true;

    const names = await readNames(new BatchesCore(setup), ANNOTATOR, OFFERS, NO_NAMES);

    expect(names.surveys.size).toBe(0);
    expect(names.cameras.size).toBe(0);
  });
});

describe('readTake', () => {
  it('reads Counted with her open assignment', async () => {
    const core = new BatchesCore();
    await core.call('/annotation/take_batch', { holder: ANNOTATOR, batch: OFFERS[0]?.batch ?? '' });

    const read = await readTake(core, ANNOTATOR, OFFERS[0]?.batch ?? '', 'annotation');

    expect(read).toMatchObject({ kind: 'counted', assignment: { code: OFFERS[0]?.code } });
  });

  it('reads another take that came first', async () => {
    const setup = mainFlowSetup();
    setup.takeResults = ['AnotherTakeCameFirst'];

    expect(await readTake(new BatchesCore(setup), ANNOTATOR, 'b', 'annotation')).toStrictEqual({
      kind: 'another',
    });
  });

  it('waits while the cloud store has not confirmed, and when the read itself fails', async () => {
    const setup = mainFlowSetup();
    setup.takeResults = ['NeverReachedCloudStore'];

    expect(await readTake(new BatchesCore(setup), ANNOTATOR, 'b', 'annotation')).toStrictEqual({
      kind: 'waiting',
    });
    expect(
      await readTake(
        {
          call: () => Promise.resolve({ outcome: CallOutcome.CoreUnavailable }),
          onListChanged: () => () => undefined,
        },
        ANNOTATOR,
        'b',
        'annotation',
      ),
    ).toStrictEqual({ kind: 'waiting' });
  });
});

describe('readMediaWait', () => {
  it('asks for the annotator and the assignment, and gives what still waits', async () => {
    const core = new BatchesCore();

    const wait = await readMediaWait(core, ANNOTATOR, ASSIGNMENT_ID);

    expect(wait).toStrictEqual({
      sequences_waiting: 8,
      room_needed: Math.round(0.2 * 1024 ** 3),
      free_above_floor: Math.round(1.1 * 1024 ** 3),
    });
    expect(core.calls).toStrictEqual([
      {
        path: '/media/get_media_wait',
        input: { annotator: ANNOTATOR, assignment: ASSIGNMENT_ID },
      },
    ]);
  });

  it('gives nothing when the core refuses the read', async () => {
    const setup = mainFlowSetup();
    setup.mediaWaitFails = true;

    expect(await readMediaWait(new BatchesCore(setup), ANNOTATOR, ASSIGNMENT_ID)).toBeUndefined();
  });

  it('gives nothing for an assignment that the annotator does not hold', async () => {
    expect(await readMediaWait(new BatchesCore(), ANNOTATOR, 'another')).toBeUndefined();
  });

  it('gives nothing when no core answers', async () => {
    const silent = {
      call: () => Promise.resolve({ outcome: CallOutcome.CoreUnavailable }),
      onListChanged: () => () => undefined,
    };

    expect(await readMediaWait(silent, ANNOTATOR, ASSIGNMENT_ID)).toBeUndefined();
  });
});

describe('readReviewOffers', () => {
  it('asks for the expert’s review batches and sorts the ones nobody holds first', async () => {
    const core = new BatchesCore();

    const reading = await readReviewOffers(core, ANNOTATOR);

    expect(core.calls).toStrictEqual([
      {
        path: '/annotation/list_offered_review_batches',
        input: { expert: ANNOTATOR, local_media_only: false },
      },
    ]);
    expect(reading.kind).toBe('review-offers');
    expect(reading.kind === 'review-offers' ? reading.offers[0] : undefined).toBe(REVIEW_NOBODY);
  });

  it('reads her open review assignment when the list names one (E1)', async () => {
    const setup = mainFlowSetup();
    setup.openReview = reviewAssignmentOf(REVIEW_HELD);
    const core = new BatchesCore(setup);

    const reading = await readReviewOffers(core, ANNOTATOR);

    expect(reading).toStrictEqual({ kind: 'open', assignment: reviewAssignmentOf(REVIEW_HELD) });
    expect(core.calls[1]?.input).toStrictEqual({ holder: ANNOTATOR, kind: 'review' });
  });

  it('reads an act outside her roles as a problem of the role, and the cloud store as E6', async () => {
    const roleSetup = mainFlowSetup();
    roleSetup.refuseRole = true;
    const cloudSetup = mainFlowSetup();
    cloudSetup.cloudDown = true;

    expect(await readReviewOffers(new BatchesCore(roleSetup), ANNOTATOR)).toStrictEqual({
      kind: 'problem',
      problem: Problem.Role,
    });
    expect(await readReviewOffers(new BatchesCore(cloudSetup), ANNOTATOR)).toStrictEqual({
      kind: 'problem',
      problem: Problem.Cloud,
    });
  });
});

describe('readOpenAssignment for a review batch', () => {
  it('asks for the review kind, apart from the annotation kind', async () => {
    const setup = mainFlowSetup();
    setup.openReview = reviewAssignmentOf(REVIEW_HELD);
    const core = new BatchesCore(setup);

    expect(await readOpenAssignment(core, ANNOTATOR, 'review')).toStrictEqual(
      reviewAssignmentOf(REVIEW_HELD),
    );
    expect(await readOpenAssignment(core, ANNOTATOR, 'annotation')).toBeUndefined();
  });
});

describe('readTake for a review batch', () => {
  it('reads Counted with her open review assignment', async () => {
    const core = new BatchesCore();
    await core.call('/annotation/take_batch', { holder: ANNOTATOR, batch: REVIEW_NOBODY.batch });

    const read = await readTake(core, ANNOTATOR, REVIEW_NOBODY.batch, 'review');

    expect(read).toStrictEqual({ kind: 'counted', assignment: reviewAssignmentOf(REVIEW_NOBODY) });
  });
});

describe('readNames for review offers', () => {
  it('reads each survey once and reads no camera, since a review offer names none', async () => {
    const core = new BatchesCore();

    const names = await readNames(core, ANNOTATOR, [REVIEW_NOBODY, REVIEW_HELD], NO_NAMES);

    expect(names.surveys.get(SURVEY_ID)).toBe('Monitoreo 2025');
    expect(core.callsTo('/field_register/get_survey')).toBe(1);
    expect(core.callsTo('/field_register/get_camera')).toBe(0);
  });

  it('reads no survey for an offer that carries none', async () => {
    const core = new BatchesCore();

    await readNames(core, ANNOTATOR, [{ survey: null }], NO_NAMES);

    expect(core.calls).toStrictEqual([]);
  });
});
