import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import {
  ARRIVAL_QUESTION,
  COORDINATOR,
  FOUND_REVISION,
  IN_OTHER_DEPLOYMENT,
  NEXT_REVISION,
  OTHER_CAMERA_FILES,
  previewOf,
  RETRIEVAL,
  SECOND_CAMERA_REVISION,
  WITHOUT_TIME_FILES,
} from './fixtures.ts';
import { filesLabel } from './format.ts';
import {
  answerArrivalPhoto,
  asksArrivalPhoto,
  Blocker,
  blockers,
  chooseVisit,
  confirmationOf,
  deploymentChanged,
  filesInOtherDeployment,
  firstChoices,
  forAnotherDeployment,
  NO_LISTS,
  otherCameraVisits,
  previewRequest,
  Recorder,
  recordedElsewhere,
} from './import-flow.ts';
import { ELSEWHERE, OTHER_CAMERA, OTHER_DEPLOYMENT, RESULT, WITHOUT_TIME } from './texts.ts';

const FOLDER = 'E:\\DCIM\\ST03_R4';

describe('otherCameraVisits', () => {
  it('offers one visit per deployment of another camera and never the taking deployment', () => {
    const twice = { ...SECOND_CAMERA_REVISION, visit: 'a-later-visit' };

    const offered = otherCameraVisits(
      [RETRIEVAL, SECOND_CAMERA_REVISION, twice, NEXT_REVISION],
      RETRIEVAL,
    );

    // NEXT_REVISION is the same camera's next deployment, which holds no file of another camera.
    expect(offered).toEqual([SECOND_CAMERA_REVISION]);
  });
});

describe('asksArrivalPhoto', () => {
  const pending = previewOf({
    clock_errors_on_arrival: [{ visit: FOUND_REVISION.visit, source: 'ArrivalPhoto', error: null }],
  });

  it('asks while an error read from an arrival photo stays empty and unanswered', () => {
    expect(asksArrivalPhoto(pending, firstChoices(FOLDER, false))).toBe(true);
  });

  it('asks nothing once she answered that visit, or when the error is known', () => {
    const answered = answerArrivalPhoto(firstChoices(FOLDER, false), ARRIVAL_QUESTION, false);
    const measured = previewOf({
      clock_errors_on_arrival: [
        { visit: FOUND_REVISION.visit, source: 'ArrivalPhoto', error: '-PT5H' },
        { visit: RETRIEVAL.visit, source: 'NoEvidence', error: null },
      ],
    });

    expect(asksArrivalPhoto(pending, answered)).toBe(false);
    expect(asksArrivalPhoto(measured, firstChoices(FOLDER, false))).toBe(false);
  });
});

describe('answerArrivalPhoto', () => {
  it('keeps one answer per visit, the last one she gave', () => {
    const once = answerArrivalPhoto(firstChoices(FOLDER, false), ARRIVAL_QUESTION, false);

    const twice = answerArrivalPhoto(once, ARRIVAL_QUESTION, true);

    expect(twice.arrivalAnswers).toEqual([
      {
        visit: FOUND_REVISION.visit,
        arrival_photo: ARRIVAL_QUESTION.arrival_photo,
        shows_team_arriving: true,
      },
    ]);
    expect(previewRequest(twice).arrival_photo_answers).toEqual(twice.arrivalAnswers);
  });
});

describe('blockers of the files set apart', () => {
  const preview = previewOf();
  const lists = {
    ...NO_LISTS,
    withoutTime: WITHOUT_TIME_FILES,
    otherCamera: OTHER_CAMERA_FILES,
    otherDeployment: IN_OTHER_DEPLOYMENT,
    arrival: ARRIVAL_QUESTION,
  };

  it('holds the import until every list has her answer', () => {
    expect(blockers(preview, undefined, firstChoices(FOLDER, false), lists)).toEqual([
      Blocker.WithoutTime,
      Blocker.OtherCamera,
      Blocker.OtherDeployment,
      Blocker.ArrivalPhoto,
    ]);
  });

  it('lets her import once she answered each list and no question remains', () => {
    const choices = {
      ...firstChoices(FOLDER, false),
      withoutTime: 'LeaveOut' as const,
      otherCameraDeployment: SECOND_CAMERA_REVISION.deployment,
      otherDeploymentLeftOut: true,
    };

    expect(blockers(preview, undefined, choices, { ...lists, arrival: undefined })).toEqual([]);
  });

  it('holds nothing for files that sit under the deployment that takes the card', () => {
    const own = IN_OTHER_DEPLOYMENT.map((row) => ({ ...row, deployment: RETRIEVAL.deployment }));

    expect(
      blockers(preview, undefined, firstChoices(FOLDER, false), {
        ...NO_LISTS,
        otherDeployment: own,
      }),
    ).toEqual([]);
  });
});

describe('filesInOtherDeployment', () => {
  it('keeps the files of every other deployment, in the core’s order', () => {
    const [first, second, third] = IN_OTHER_DEPLOYMENT;
    if (first === undefined || second === undefined || third === undefined) {
      throw new Error('The fixture holds 120 files.');
    }
    const own = { ...second, deployment: RETRIEVAL.deployment };
    const later = { ...third, deployment: NEXT_REVISION.deployment };

    expect(filesInOtherDeployment([first, own, later], RETRIEVAL.deployment)).toEqual([
      first,
      later,
    ]);
  });
});

describe('chooseVisit and the answers that depend on the deployment', () => {
  it('takes back her answers only for a visit of another deployment', () => {
    const preview = previewOf();
    const choices = {
      ...firstChoices(FOLDER, false),
      outsideHere: true,
      otherCameraDeployment: SECOND_CAMERA_REVISION.deployment,
      otherDeploymentLeftOut: true,
    };

    const same = chooseVisit(choices, preview, FOUND_REVISION);
    const other = chooseVisit(choices, preview, NEXT_REVISION);

    expect(same.outsideHere).toBe(true);
    expect(same.otherCameraDeployment).toBe(SECOND_CAMERA_REVISION.deployment);
    expect(same.otherDeploymentLeftOut).toBe(true);
    expect(other.outsideHere).toBe(false);
    expect(other.otherCameraDeployment).toBeUndefined();
    expect(other.otherDeploymentLeftOut).toBe(false);
  });

  // «Elegir otro despliegue» passes no visit, so step 2 starts again from the visit PACHA finds.
  it('forAnotherDeployment takes back the visit and the three answers, and keeps the rest', () => {
    const choices = {
      ...firstChoices(FOLDER, false),
      visit: NEXT_REVISION,
      outsideHere: true,
      withoutTime: 'LeaveOut' as const,
      otherCameraDeployment: SECOND_CAMERA_REVISION.deployment,
      otherDeploymentLeftOut: true,
    };

    expect(forAnotherDeployment(choices, undefined)).toEqual({
      ...choices,
      visit: undefined,
      outsideHere: false,
      otherCameraDeployment: undefined,
      otherDeploymentLeftOut: false,
    });
    expect(forAnotherDeployment(choices, FOUND_REVISION).visit).toBe(FOUND_REVISION);
  });
});

describe('confirmationOf with the files set apart', () => {
  it('sends her choice on the files without time only when the card holds such files', () => {
    const choices = { ...firstChoices(FOLDER, false), withoutTime: 'LeaveOut' as const };

    const withFiles = confirmationOf(choices, previewOf(), [], {
      ...NO_LISTS,
      withoutTime: WITHOUT_TIME_FILES,
    });
    const without = confirmationOf(choices, previewOf(), [], NO_LISTS);

    expect(withFiles.files_without_time).toBe('LeaveOut');
    expect(without.files_without_time).toBeNull();
  });

  it('places each file of another camera in the deployment she chose', () => {
    const files = OTHER_CAMERA_FILES.slice(0, 2);
    const choices = {
      ...firstChoices(FOLDER, false),
      otherCameraDeployment: SECOND_CAMERA_REVISION.deployment,
    };

    const confirmation = confirmationOf(choices, previewOf(), [], {
      ...NO_LISTS,
      otherCamera: files,
    });

    expect(confirmation.file_placements).toEqual(
      files.map(({ file }) => ({ deployment: SECOND_CAMERA_REVISION.deployment, file })),
    );
  });
});

describe('recordedElsewhere', () => {
  const at = (minute: number): string =>
    `2025-11-04T10:${String(minute).padStart(2, '0')}:00-05:00`;

  it('names her, another person or several, with the first and last time', () => {
    const mine = [
      { file: 'a', imported_by: COORDINATOR, imported_at: at(15) },
      { file: 'b', imported_by: COORDINATOR, imported_at: at(2) },
    ];
    const theirs = [{ file: 'c', imported_by: 'someone-else', imported_at: at(5) }];

    expect(recordedElsewhere(mine, COORDINATOR)).toEqual({
      count: 2,
      who: Recorder.Self,
      first: at(2),
      last: at(15),
    });
    expect(recordedElsewhere(theirs, COORDINATOR)?.who).toBe(Recorder.Other);
    expect(recordedElsewhere([...mine, ...theirs], COORDINATOR)?.who).toBe(Recorder.Several);
    expect(recordedElsewhere([], COORDINATOR)).toBeUndefined();
  });

  it('counts every file and never puts the last time before the first', () => {
    fc.assert(
      fc.property(fc.array(fc.integer({ min: 0, max: 59 }), { minLength: 1 }), (minutes) => {
        const files = minutes.map((minute, index) => ({
          file: String(index),
          imported_by: COORDINATOR,
          imported_at: at(minute),
        }));

        const summary = recordedElsewhere(files, COORDINATOR);

        expect(summary?.count).toBe(files.length);
        expect(summary?.first).toBe(at(Math.min(...minutes)));
        expect(summary?.last).toBe(at(Math.max(...minutes)));
      }),
    );
  });
});

describe('deploymentChanged', () => {
  it('reads only the refusal that names DeploymentChangedMeanwhile', () => {
    expect(
      deploymentChanged<'/media/import_card'>({
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'DeploymentChangedMeanwhile' } },
      }),
    ).toBe(true);
    expect(
      deploymentChanged<'/media/import_card'>({
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'NoRoomForCard' } },
      }),
    ).toBe(false);
    expect(deploymentChanged<'/media/import_card'>({ outcome: CallOutcome.CoreUnavailable })).toBe(
      false,
    );
  });
});

// The E6 scenario of UC-14 cuts one video, so every count of a file set apart has a singular form.
describe('the count texts for one file', () => {
  it('writes one file in the singular and more in the plural', () => {
    expect(filesLabel(1)).toBe('1 archivo');
    expect(filesLabel(2412)).toBe('2 412 archivos');
    expect(RESULT.unreadable(1)).toBe('1 archivo que no se puede leer');
    expect(RESULT.unreadable(2)).toBe('2 archivos que no se pueden leer');
    expect(RESULT.unreadableNote(1)).toMatch(/^PACHA lo guarda como medio del despliegue,/u);
    expect(RESULT.unreadableNote(2)).toMatch(/^PACHA los guarda como medios del despliegue,/u);
    expect(WITHOUT_TIME.subtitle(1, 'ST03_R4')).toBe('1 archivo de ST03_R4');
    expect(OTHER_CAMERA.subtitle(1)).toBe('1 archivo lleva el número de serie de otra cámara.');
    expect(OTHER_CAMERA.subtitle(2)).toBe('2 archivos llevan el número de serie de otra cámara.');
    expect(OTHER_DEPLOYMENT.subtitle(1)).toBe(
      'PACHA ya guarda 1 archivo de esta tarjeta en otro despliegue, con la misma huella.',
    );
    expect(OTHER_DEPLOYMENT.group(1, 'ST04', null)).toBe('1 archivo en ST04');
    expect(OTHER_DEPLOYMENT.group(1, 'ST04', 'Campaña de prueba')).toBe(
      '1 archivo en ST04 · Campaña de prueba',
    );
  });

  it('gives one file recorded elsewhere its pronoun and its one time', () => {
    const first = '2026-01-12T10:02:00-05:00';
    const last = '2026-01-12T10:15:00-05:00';

    expect(ELSEWHERE.band(1, 2412, 'ST03_R4', Recorder.Other, first, first)).toBe(
      '1 de los 2 412 archivos de ST03_R4 ya lo registró otra persona coordinadora desde otra computadora, a las 10:02.',
    );
    expect(ELSEWHERE.band(1, 1, 'ST03_R4', Recorder.Self, first, first)).toBe(
      'El único archivo de ST03_R4 ya lo registraste tú desde otra computadora, a las 10:02.',
    );
    expect(ELSEWHERE.band(2, 2412, 'ST03_R4', Recorder.Several, first, last)).toBe(
      '2 de los 2 412 archivos de ST03_R4 ya los registraron varias personas desde otra computadora, entre las 10:02 y las 10:15.',
    );
  });
});

// The screen shows hours and minutes alone, and the first answers of a live copy often hold
// files of a single minute (UC-14 E16.1).
describe('the time of files recorded elsewhere', () => {
  it('gives files recorded within one minute one time', () => {
    const first = '2026-01-12T10:02:05-05:00';
    const last = '2026-01-12T10:02:48-05:00';

    expect(ELSEWHERE.band(3, 2412, 'ST03_R4', Recorder.Other, first, last)).toBe(
      '3 de los 2 412 archivos de ST03_R4 ya los registró otra persona coordinadora desde otra computadora, a las 10:02.',
    );
    expect(ELSEWHERE.whenValue(first, last)).toBe('A las 10:02');
    expect(ELSEWHERE.whenValue(first, '2026-01-12T10:03:00-05:00')).toBe(
      'Entre las 10:02 y las 10:03',
    );
  });
});
