/**
 * Tests of the rules of the deployments screen that need no window: access by role, the filter
 * that the list sends, the offsets and moments, and the reading of the form (UC-13).
 */

import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  accessOf,
  ANY,
  computerOffset,
  DeploymentAccess,
  durationSeconds,
  emptyForm,
  filterInput,
  formatDegrees,
  formatMomentAt,
  type FormValues,
  historyRows,
  listFigures,
  momentAtOffset,
  namesOf,
  narrows,
  NEW_STATION,
  NO_FILTERS,
  OFFSET_CHOICES,
  offsetDuration,
  offsetLabel,
  parseNumber,
  parseOffsetMinutes,
  PeriodKind,
  readForm,
  stationsOf,
} from './deployment-view.ts';
import { DEPLOYMENT, deploymentsApi, STATION, SURVEY } from './fixtures.ts';

const CAMERA = '11111111-2222-4333-8444-000000000205';
const CAMERA_207 = '11111111-2222-4333-8444-000000000207';

// A form that passes its own checks, for a station from the list.
const LISTED: FormValues = {
  ...emptyForm(-300),
  camera: CAMERA,
  station: STATION.st03,
  start: '2026-10-19T09:30',
  surveys: [SURVEY.m26],
  delay: '30',
  capture: '3 fotos y video de 15 s',
};

describe('accessOf', () => {
  it('gives a coordinator the acts, whatever other role she holds', () => {
    expect(accessOf(['annotator', 'coordinator'])).toBe(DeploymentAccess.Coordinator);
  });

  it('lets an expert and a specialist read, and nobody else (D-672, D-675)', () => {
    expect(accessOf(['expert'])).toBe(DeploymentAccess.Reader);
    expect(accessOf(['specialist'])).toBe(DeploymentAccess.Reader);
    expect(accessOf(['annotator'])).toBeUndefined();
    expect(accessOf(['ML practitioner'])).toBeUndefined();
    expect(accessOf([])).toBeUndefined();
  });
});

describe('filterInput', () => {
  it('sends no condition while nothing is chosen', () => {
    expect(filterInput(NO_FILTERS)).toEqual({
      survey: null,
      camera: null,
      state: null,
      period: null,
      purposes: [],
    });
    expect(narrows(NO_FILTERS)).toBe(false);
  });

  it('sends each chosen filter', () => {
    const filters = {
      survey: SURVEY.m26,
      camera: CAMERA,
      state: 'Active' as const,
      periodKind: PeriodKind.Between,
      from: '2026-01-01',
      to: '2026-06-30',
    };
    expect(filterInput(filters)).toEqual({
      survey: SURVEY.m26,
      camera: CAMERA,
      state: 'Active',
      period: { start: '2026-01-01', end: '2026-06-30' },
      purposes: [],
    });
    expect(narrows(filters)).toBe(true);
  });

  it('keeps the period out while it has one date or ends before it starts', () => {
    const between = { ...NO_FILTERS, periodKind: PeriodKind.Between };
    expect(filterInput({ ...between, from: '2026-01-01' }).period).toBeNull();
    expect(filterInput({ ...between, to: '2026-06-30' }).period).toBeNull();
    expect(filterInput({ ...between, from: '2026-06-30', to: '2026-01-01' }).period).toBeNull();
    expect(filterInput({ ...NO_FILTERS, from: '2026-01-01', to: '2026-02-01' }).period).toBeNull();
  });

  it('takes a period of one day, whose end equals its start', () => {
    const filters = {
      ...NO_FILTERS,
      periodKind: PeriodKind.Between,
      from: '2026-05-01',
      to: '2026-05-01',
    };
    expect(filterInput(filters).period).toEqual({ start: '2026-05-01', end: '2026-05-01' });
  });

  it('says that a filter at «any» narrows nothing', () => {
    expect(narrows({ ...NO_FILTERS, survey: ANY })).toBe(false);
  });

  it('says that each filter that sends a condition narrows the list, a complete period included', () => {
    expect(narrows({ ...NO_FILTERS, survey: SURVEY.m26 })).toBe(true);
    expect(narrows({ ...NO_FILTERS, camera: CAMERA })).toBe(true);
    expect(narrows({ ...NO_FILTERS, state: 'Active' })).toBe(true);
    const between = { ...NO_FILTERS, periodKind: PeriodKind.Between };
    expect(narrows({ ...between, from: '2026-01-01', to: '2026-02-01' })).toBe(true);
    expect(narrows({ ...between, from: '2026-01-01' })).toBe(false);
  });
});

describe('stationsOf and listFigures', () => {
  it('lists each station once, in order of code, with what a coordinator reads', async () => {
    const answer = await deploymentsApi().call('/field_register/list_deployments', {
      member: '6a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d',
      filter: filterInput(NO_FILTERS),
    });
    const listed = answer.outcome === 'done' ? answer.answer : [];
    // The core lists by start, so the stations arrive as ST16, ST03, ST20, ST04 and ST03 again.
    const rows = [3, 0, 4, 2, 1].flatMap((index) => listed.slice(index, index + 1));
    expect(rows.map((row) => row.place?.code)).toEqual(['ST16', 'ST03', 'ST20', 'ST04', 'ST03']);
    const stations = stationsOf(rows);
    expect(stations.map((station) => station.code)).toEqual(['ST03', 'ST04', 'ST16', 'ST20']);
    expect(stations[0]?.locationName).toBe('Mirador alto');
    expect(stations[0]?.position).toEqual({ latitude: -0.4501, longitude: -78.5502 });
  });

  it('counts the active deployments, the nights and the stations of a list', async () => {
    const answer = await deploymentsApi().call('/field_register/list_deployments', {
      member: '6a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d',
      filter: filterInput(NO_FILTERS),
    });
    const rows = answer.outcome === 'done' ? answer.answer : [];
    expect(listFigures(rows)).toEqual({ active: 2, total: 5, nights: 697, stations: 4 });
    expect(listFigures([])).toEqual({ active: 0, total: 0, nights: 0, stations: 0 });
    // A deployment whose nights the core does not give yet adds none to the figure.
    const [first] = rows;
    expect(first).toBeDefined();
    expect(listFigures(first === undefined ? [] : [{ ...first, trap_nights: null }]).nights).toBe(
      0,
    );
  });
});

describe('computerOffset', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('turns the offset that a Date reports, west positive, into minutes east of UTC', () => {
    vi.spyOn(Date.prototype, 'getTimezoneOffset').mockReturnValue(300);
    expect(computerOffset(new Date('2026-10-19T15:00:00Z'))).toBe(-300);

    vi.spyOn(Date.prototype, 'getTimezoneOffset').mockReturnValue(-330);
    expect(computerOffset(new Date('2026-10-19T15:00:00Z'))).toBe(330);
  });

  it('takes UTC for an offset that the form does not offer', () => {
    vi.spyOn(Date.prototype, 'getTimezoneOffset').mockReturnValue(-125);
    expect(OFFSET_CHOICES).not.toContain(125);

    expect(computerOffset(new Date('2026-10-19T15:00:00Z'))).toBe(0);
  });
});

describe('offsets and moments', () => {
  it('writes an offset as the core reads it, and reads it back, for every choice of the form', () => {
    for (const minutes of OFFSET_CHOICES) {
      expect(parseOffsetMinutes(offsetDuration(minutes))).toBe(minutes);
    }
  });

  it('writes the durations of UC-13 Create', () => {
    expect(offsetDuration(-300)).toBe('-PT5H');
    expect(offsetDuration(330)).toBe('PT5H30M');
    expect(offsetDuration(0)).toBe('PT0S');
    expect(durationSeconds('PT30S')).toBe(30);
    expect(durationSeconds('PT1M30S')).toBe(90);
  });

  it('refuses a text that is no duration, which only a fault of the core can send', () => {
    expect(() => parseOffsetMinutes('five hours')).toThrow(/no ISO 8601 duration/);
  });

  it('reads the days, hours and minutes of a duration', () => {
    expect(parseOffsetMinutes('P1DT1H30M')).toBe(1530);
    expect(parseOffsetMinutes('-PT5H30M')).toBe(-330);
    expect(durationSeconds('P1D')).toBe(86_400);
  });

  it('labels an offset as the form shows it', () => {
    expect(offsetLabel(-300)).toBe('−5');
    expect(offsetLabel(330)).toBe('+5:30');
    expect(offsetLabel(65)).toBe('+1:05');
    expect(offsetLabel(0)).toBe('+0');
  });

  it('places a typed moment at the place of the deployment (QA-7)', () => {
    expect(momentAtOffset('2026-10-19T09:30', -300)).toBe('2026-10-19T09:30:00-05:00');
    expect(momentAtOffset('2026-10-19T09:30:15', 345)).toBe('2026-10-19T09:30:15+05:45');
  });

  it('writes a moment at the deployment offset, whatever the computer reads', () => {
    expect(formatMomentAt('2026-05-15T15:10:00Z', -300)).toBe('15 may 2026, 10:10');
    expect(formatMomentAt('2026-05-15T23:30:00Z', 120)).toBe('16 may 2026, 01:30');
  });

  it('writes a coordinate with a comma and a true minus sign', () => {
    expect(formatDegrees(-0.4766)).toBe('−0,4766');
    expect(formatDegrees(78.1945)).toBe('78,1945');
  });
});

describe('parseNumber and namesOf', () => {
  it('reads a point or a comma as the decimal mark and a true minus sign', () => {
    expect(parseNumber('-0.32')).toBe(-0.32);
    expect(parseNumber(' 78,1945 ')).toBe(78.1945);
    expect(parseNumber('−0,5')).toBe(-0.5);
  });

  it('reads no number from an empty or a wrong text', () => {
    expect(parseNumber('')).toBeUndefined();
    expect(parseNumber('abc')).toBeUndefined();
    expect(parseNumber('Infinity')).toBeUndefined();
  });

  it('splits the names of the field team and drops the empty ones', () => {
    expect(namesOf('Nora Salcedo, Mateo Ibarra,, ')).toEqual(['Nora Salcedo', 'Mateo Ibarra']);
    expect(namesOf('')).toEqual([]);
  });
});

describe('readForm', () => {
  it('builds the deployment for a station from the list', () => {
    const reading = readForm({ ...LISTED, setUpBy: 'Nora Salcedo, Nora Salcedo' });
    expect(reading).toEqual({
      kind: 'ready',
      coordinates: undefined,
      deployment: {
        camera: CAMERA,
        station: STATION.st03,
        new_station: null,
        start: '2026-10-19T09:30:00-05:00',
        utc_offset: '-PT5H',
        surveys: [SURVEY.m26],
        set_up_by: ['Nora Salcedo'],
        camera_settings: { camera_delay: 'PT30S', capture_setting: '3 fotos y video de 15 s' },
        detection_geometry: null,
      },
    });
  });

  it('asks for the code and the name of a new station that she left blank with spaces', () => {
    const reading = readForm({
      ...LISTED,
      station: NEW_STATION,
      stationCode: '   ',
      locationName: '  ',
      latitude: '-0,4291',
      longitude: '78,5302',
    });
    expect(reading).toMatchObject({
      kind: 'problems',
      problems: { stationCode: 'missing', locationName: 'missing' },
    });
  });

  it('builds a new station with the coordinates that the core judges (UC-13 E4)', () => {
    const reading = readForm({
      ...LISTED,
      station: NEW_STATION,
      stationCode: ' ST22 ',
      locationName: 'Mirador del cóndor',
      latitude: '-0,4291',
      longitude: '78.5302',
    });
    expect(reading.kind).toBe('ready');
    if (reading.kind === 'ready') {
      expect(reading.coordinates).toEqual({ latitude: -0.4291, longitude: 78.5302 });
      expect(reading.deployment.station).toBeNull();
      expect(reading.deployment.new_station).toEqual({
        code: 'ST22',
        location_name: 'Mirador del cóndor',
        coordinates: { latitude: -0.4291, longitude: 78.5302 },
      });
    }
  });

  it('names every field that fails its own check and builds nothing', () => {
    const reading = readForm(emptyForm(-300));
    expect(reading).toEqual({
      kind: 'problems',
      problems: {
        camera: 'missing',
        station: 'missing',
        start: 'missing',
        surveys: 'missing',
        delay: 'missing',
        capture: 'missing',
      },
    });
  });

  it('checks the code, the name and the coordinates of a new station only', () => {
    const typed = readForm({ ...LISTED, station: NEW_STATION, latitude: 'abc' });
    expect(typed).toEqual({
      kind: 'problems',
      problems: {
        stationCode: 'missing',
        locationName: 'missing',
        latitude: 'not-a-number',
        longitude: 'missing',
      },
    });
  });

  it('takes a delay of zero, which a camera without a pause has', () => {
    expect(readForm({ ...LISTED, delay: '0' })).toMatchObject({
      kind: 'ready',
      deployment: { camera_settings: { camera_delay: 'PT0S' } },
    });
  });

  it('keeps the coordinates of an earlier new station out of a station from the list', () => {
    const reading = readForm({ ...LISTED, latitude: '-0,43', longitude: '-78,53' });
    expect(reading).toMatchObject({ kind: 'ready', coordinates: undefined });
  });

  it('refuses a negative delay and a delay that is no number', () => {
    expect(readForm({ ...LISTED, delay: '-1' })).toMatchObject({ problems: { delay: 'negative' } });
    expect(readForm({ ...LISTED, delay: 'x' })).toMatchObject({
      problems: { delay: 'not-a-number' },
    });
  });

  it('keeps the geometry whole: four measures or none (FRQ3-3)', () => {
    const none = readForm(LISTED);
    expect(none).toMatchObject({ kind: 'ready', deployment: { detection_geometry: null } });
    const whole = readForm({
      ...LISTED,
      height: '0,45',
      tilt: '10',
      heading: '270',
      distance: '3',
    });
    expect(whole).toMatchObject({
      kind: 'ready',
      deployment: {
        detection_geometry: {
          height: 0.45,
          tilt: 10,
          heading: 270,
          distance: 3,
          angle_of_view_degrees: null,
          marked_area_square_metres: null,
        },
      },
    });
    expect(readForm({ ...LISTED, height: '0,45' })).toMatchObject({
      problems: { geometry: 'incomplete' },
    });
    expect(
      readForm({ ...LISTED, height: '-1', tilt: '1', heading: '1', distance: '1' }),
    ).toMatchObject({
      problems: { geometry: 'incomplete' },
    });
    expect(
      readForm({ ...LISTED, height: '1', tilt: '1', heading: '1', distance: '-1' }),
    ).toMatchObject({
      problems: { geometry: 'incomplete' },
    });
  });
});

describe('historyRows', () => {
  it('orders the visits by time, the placement first', async () => {
    const answer = await deploymentsApi().call('/field_register/get_deployment', {
      deployment: DEPLOYMENT.d0301,
      member: '6a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d',
    });
    if (answer.outcome !== 'done') {
      throw new Error('The fixture must answer the deployment.');
    }
    const rows = historyRows({ ...answer.answer, visits: [...answer.answer.visits].reverse() });
    expect(rows.map((row) => row.action)).toEqual(['placement', 'revision', 'retrieval']);
    expect(rows[1]?.cards).toEqual(['ST03_R1']);
    expect(rows.map((row) => row.camera)).toEqual([CAMERA_207, CAMERA_207, CAMERA_207]);
  });

  it('lists the cards that a visit took out, then those it put in', async () => {
    const answer = await deploymentsApi().call('/field_register/get_deployment', {
      deployment: DEPLOYMENT.d0301,
      member: '6a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d',
    });
    if (answer.outcome !== 'done') {
      throw new Error('The fixture must answer the deployment.');
    }
    const [placement] = answer.answer.visits;
    if (placement === undefined) {
      throw new Error('The fixture holds a placement.');
    }
    const swap = { ...placement, cards_out: ['ST03_R1'], cards_in: ['ST03_R9'] };

    expect(historyRows({ ...answer.answer, visits: [swap] })[0]?.cards).toEqual([
      'ST03_R1',
      'ST03_R9',
    ]);
  });
});
