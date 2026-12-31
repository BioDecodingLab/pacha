import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  anotherVisitPreview,
  CUT_RESULT,
  FAILED_CLOCK,
  NEXT_REVISION,
  OUTSIDE_FILES,
  previewOf,
  resultOf,
  RETRIEVAL,
} from './fixtures.ts';
import {
  countLabel,
  dayLabel,
  durationSeconds,
  isoDuration,
  momentLabel,
  secondsLabel,
  shareLabel,
  sizeLabel,
} from './format.ts';
import {
  Blocker,
  blockers,
  cardVisits,
  chooseVisit,
  confirmationOf,
  CopyStand,
  copyStand,
  firstChoices,
  leftFilesBehind,
  previewRequest,
  realTimeOf,
  takingVisit,
  typedSeconds,
  isRepeatedImport,
} from './import-flow.ts';
import {
  type ChartPoint,
  chartPoints,
  chartScale,
  sequencesAt,
  stairPath,
  widestFlatStretch,
} from './interval-chart.ts';

describe('format', () => {
  it.each([
    ['PT30S', 30],
    ['PT1M', 60],
    ['PT1M30S', 90],
    ['PT2H', 7200],
    ['P1D', 86_400],
    ['PT0.5S', 0.5],
  ])('reads the duration %s as %d seconds', (text, seconds) => {
    expect(durationSeconds(text)).toBe(seconds);
  });

  it.each(['', 'P', 'PT', '30', 'PT30', 'P1DT'])('reads «%s» as no duration', (text) => {
    expect(durationSeconds(text)).toBeUndefined();
  });

  it('reads back every whole number of seconds that it writes', () => {
    fc.assert(
      fc.property(fc.integer({ min: 1, max: 10_000_000 }), (seconds) => {
        expect(durationSeconds(isoDuration(seconds))).toBe(seconds);
      }),
    );
  });

  it('groups thousands with a no-break space and keeps every digit', () => {
    fc.assert(
      fc.property(fc.integer({ min: -1e9, max: 1e9 }), (count) => {
        const label = countLabel(count);
        expect(Number(label.replaceAll('\u00a0', ''))).toBe(count);
        expect(
          label
            .split('\u00a0')
            .slice(1)
            .every((group) => group.length === 3),
        ).toBe(true);
      }),
    );
    expect(countLabel(2412)).toBe('2\u00a0412');
    expect(countLabel(999)).toBe('999');
  });

  it('writes sizes, shares, intervals and times as the Figma does', () => {
    expect(sizeLabel(14_200_000_000)).toBe('14,2\u00a0GB');
    expect(sizeLabel(6_900_000)).toBe('6,9\u00a0MB');
    expect(sizeLabel(512)).toBe('512\u00a0B');
    expect(shareLabel(0.384)).toBe('38\u00a0%');
    expect(secondsLabel(30)).toBe('30\u00a0s');
    expect(secondsLabel(1.5)).toBe('1,5\u00a0s');
    expect(dayLabel('2025-10-31T10:02:00-05:00')).toBe('31 oct 2025');
    expect(momentLabel('2025-09-02T08:14:00-05:00')).toBe('2 sep 2025 08:14');
    expect(momentLabel('no time')).toBe('no time');
  });
});

describe('interval chart', () => {
  const points = (counts: readonly number[]): ChartPoint[] =>
    counts.map((sequences, index) => ({ seconds: index + 1, sequences }));

  it('orders the points by interval and drops intervals that are no duration', () => {
    expect(
      chartPoints([
        { grouping_interval: 'PT60S', sequence_count: 641 },
        { grouping_interval: 'nonsense', sequence_count: 9 },
        { grouping_interval: 'PT5S', sequence_count: 1284 },
      ]),
    ).toEqual([
      { seconds: 5, sequences: 1284 },
      { seconds: 60, sequences: 641 },
    ]);
  });

  it('finds the widest flat stretch of the invented card, from 45 s to 149 s', () => {
    expect(widestFlatStretch(chartPoints(previewOf().interval_chart))).toEqual({
      from: 45,
      to: 149,
      sequences: 641,
    });
    expect(widestFlatStretch([])).toBeUndefined();
  });

  it('keeps the first of two flat stretches of the same ratio', () => {
    const chart = [
      { seconds: 5, sequences: 90 },
      { seconds: 10, sequences: 90 },
      { seconds: 20, sequences: 70 },
      { seconds: 40, sequences: 70 },
    ];

    expect(widestFlatStretch(chart)).toEqual({ from: 5, to: 10, sequences: 90 });
  });

  it('gives a stretch whose intervals all make its count, and none wider', () => {
    fc.assert(
      fc.property(
        fc.array(fc.integer({ min: 0, max: 5 }), { minLength: 1, maxLength: 30 }),
        (counts) => {
          const chart = points(counts);
          const stretch = widestFlatStretch(chart);
          expect(stretch).toBeDefined();
          if (stretch === undefined) {
            return;
          }
          const inside = chart.filter(
            ({ seconds }) => seconds >= stretch.from && seconds <= stretch.to,
          );
          expect(inside.every(({ sequences }) => sequences === stretch.sequences)).toBe(true);
          for (const start of chart) {
            const run = chart.filter(
              ({ seconds }) =>
                seconds >= start.seconds &&
                chart.every(
                  (point) =>
                    point.seconds < start.seconds ||
                    point.seconds > seconds ||
                    point.sequences === start.sequences,
                ),
            );
            const end = run.at(-1)?.seconds ?? start.seconds;
            expect(end / start.seconds).toBeLessThanOrEqual(stretch.to / stretch.from);
          }
        },
      ),
    );
  });

  it('gives the count of the last measured interval at or below the one asked', () => {
    const chart = chartPoints(previewOf().interval_chart);
    expect(sequencesAt(chart, 30)).toBe(702);
    expect(sequencesAt(chart, 35)).toBe(702);
    expect(sequencesAt(chart, 4)).toBeUndefined();
  });

  it('keeps every point inside the plotting box and draws one step per point', () => {
    const box = { left: 48, right: 548, top: 24, bottom: 178 };
    fc.assert(
      fc.property(
        fc.uniqueArray(fc.integer({ min: 1, max: 3600 }), { minLength: 1, maxLength: 20 }),
        fc.integer({ min: 0, max: 5000 }),
        (seconds, base) => {
          const chart = seconds
            .toSorted((a, b) => a - b)
            .map((value, index) => ({ seconds: value, sequences: base + index }));
          const scale = chartScale(chart, box);
          for (const point of chart) {
            expect(scale.x(point.seconds)).toBeGreaterThanOrEqual(box.left - 1e-9);
            expect(scale.x(point.seconds)).toBeLessThanOrEqual(box.right + 1e-9);
            expect(scale.y(point.sequences)).toBeGreaterThanOrEqual(box.top - 1e-9);
            expect(scale.y(point.sequences)).toBeLessThanOrEqual(box.bottom + 1e-9);
          }
          expect(stairPath(chart, scale).match(/H/gu)?.length ?? 0).toBe(chart.length - 1);
        },
      ),
    );
  });
});

describe('import flow', () => {
  it.each([
    [37, 0, true],
    [0, 12, true],
    [0, 0, false],
  ])(
    'takes %i replaced and %i added files as a repeated import: %s',
    (replaced, added, repeated) => {
      const result = resultOf({ replaced_files: replaced, added_files: added });

      expect(isRepeatedImport(result)).toBe(repeated);
    },
  );

  it('asks with the folder, the default interval and no answer yet', () => {
    expect(previewRequest(firstChoices('  E:\\DCIM\\ST03_R4 ', false))).toEqual({
      card_folder: 'E:\\DCIM\\ST03_R4',
      folder_station: null,
      deployment: null,
      time_lapse: false,
      grouping_interval: 'PT30S',
      excluded_files: [],
      file_placements: [],
      control_photo_times: [],
      arrival_photo_answers: [],
    });
  });

  it('blocks the import until the clock is corrected and the files outside are placed', () => {
    const preview = previewOf({ files_outside_period: 2 });
    const choices = firstChoices('E:\\DCIM\\ST03_R4', false);

    expect(blockers(preview, FAILED_CLOCK, choices)).toEqual([Blocker.Clock, Blocker.Outside]);
    expect(
      blockers(preview, FAILED_CLOCK, { ...choices, clockCorrected: true, outsideHere: true }),
    ).toEqual([]);
    expect(blockers(previewOf(), undefined, choices)).toEqual([]);
  });

  it('confirms the visit of the preview and places the files outside in its deployment', () => {
    const preview = previewOf({ files_outside_period: 2 });
    const choices = { ...firstChoices('E:\\DCIM\\ST03_R4', true), outsideHere: true };

    const confirmation = confirmationOf(choices, preview, OUTSIDE_FILES);

    expect(confirmation.visit).toBe(preview.visit.visit);
    expect(confirmation.grouping_interval).toBeNull();
    expect(confirmation.file_placements).toEqual(
      OUTSIDE_FILES.map(({ file }) => ({ deployment: preview.visit.deployment, file })),
    );
  });

  it('confirms, reads and places by the visit she chose, and asks with its deployment', () => {
    const preview = anotherVisitPreview();
    const choices = { ...firstChoices('E:\\DCIM\\ST03_R4', false), outsideHere: true };
    const chosen = chooseVisit(choices, preview, NEXT_REVISION);
    const again = chooseVisit({ ...chosen, outsideHere: true }, preview, NEXT_REVISION);

    expect(cardVisits(preview)).toEqual([preview.visit, RETRIEVAL, NEXT_REVISION]);
    expect(takingVisit(choices, preview)).toBe(preview.visit);
    expect(chosen.visit).toBe(NEXT_REVISION);
    expect(chosen.outsideHere).toBe(false);
    expect(again.outsideHere).toBe(true);
    expect(chooseVisit(choices, preview, RETRIEVAL).outsideHere).toBe(true);
    expect(confirmationOf(again, preview, OUTSIDE_FILES)).toEqual(
      expect.objectContaining({
        visit: NEXT_REVISION.visit,
        file_placements: OUTSIDE_FILES.map(({ file }) => ({
          deployment: NEXT_REVISION.deployment,
          file,
        })),
      }),
    );
    expect(previewRequest(again, { preview, outside: OUTSIDE_FILES })).toEqual(
      expect.objectContaining({
        deployment: NEXT_REVISION.deployment,
        file_placements: OUTSIDE_FILES.map(({ file }) => ({
          deployment: NEXT_REVISION.deployment,
          file,
        })),
      }),
    );
  });

  it('lists a stopped copy when a file arrived unchecked or never arrived (E3.1)', () => {
    const [file] = OUTSIDE_FILES;
    const files = file === undefined ? [] : [file];

    expect(leftFilesBehind(resultOf())).toBe(false);
    expect(leftFilesBehind(resultOf({ unverified_files: files }))).toBe(true);
    expect(leftFilesBehind(resultOf({ missing_files: files }))).toBe(true);
  });

  it.each([
    [undefined, CopyStand.Copying, CUT_RESULT],
    ['Running', CopyStand.Copying, CUT_RESULT],
    ['Queued', CopyStand.Copying, undefined],
    ['WaitingForDailyLimit', CopyStand.Copying, undefined],
    ['Stopping', CopyStand.Copying, CUT_RESULT],
    ['Finished', CopyStand.Imported, resultOf()],
    ['Finished', CopyStand.Failed, undefined],
    ['Failed', CopyStand.Cut, CUT_RESULT],
    ['Interrupted', CopyStand.Cut, CUT_RESULT],
    ['Failed', CopyStand.Failed, resultOf()],
    ['Failed', CopyStand.Failed, undefined],
    ['Cancelled', CopyStand.Cancelled, undefined],
  ] as const)('reads a lost copy whose task is %s as %s', (task, stand, result) => {
    expect(copyStand(task, result)).toBe(stand);
  });

  it.each([
    ['30', 30],
    ['1,5', 1.5],
    [' 60 ', 60],
    ['0', undefined],
    ['-5', undefined],
    ['', undefined],
    ['treinta', undefined],
  ])('reads the typed interval «%s» as %s', (text, seconds) => {
    expect(typedSeconds(text)).toBe(seconds);
  });

  it('gives a real time the offset of the camera time, and nothing for an empty field', () => {
    expect(realTimeOf('2026-05-05T10:00', '2026-05-05T09:58:00-05:00')).toBe(
      '2026-05-05T10:00:00-05:00',
    );
    expect(realTimeOf('2026-05-05T10:00', '2026-05-05T09:58:00Z')).toBe('2026-05-05T10:00:00Z');
    expect(realTimeOf('', '2026-05-05T09:58:00-05:00')).toBeUndefined();
  });
});
