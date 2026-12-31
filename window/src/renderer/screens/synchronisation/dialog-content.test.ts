import { describe, expect, it } from 'vitest';

import { type ExchangeFacts, contentOf, pillOf, TileTone } from './dialog-content.ts';
import {
  AFTER_NEW_KEY,
  anAssignment,
  aReport,
  aStampNotice,
  aStatus,
  BATCH,
  COMPUTER_KEY,
  FILE_MISSING,
  FULL,
  FULL_NOTHING_WAITING,
  MIXED,
  NEVER,
  NEVER_UNPLANNED,
  NEW_KEY,
  NOT_FITTED,
  NOTHING_NEW,
  NOW,
  OFFLINE,
  OFFLINE_AN_HOUR,
  OFFLINE_COORDINATOR,
  OTHER_KEY,
  PHOTOS_WAITING,
  REFUSED,
  type Scenario,
  STOPPED,
  SYNCHRONISED,
  UNSTAMPED,
  WAITING,
} from './fixtures.ts';
import { batchCodesOf, type DataRow, PillTone, secondsOf, standingOf } from './sync-view.ts';
import { unstampedFilesOf } from './unstamped-files.ts';

function factsOf(scenario: Scenario): ExchangeFacts {
  return {
    standing: standingOf(true, scenario.status),
    status: scenario.status,
    lastSucceededAt: scenario.last,
    offlineSeconds: scenario.offline === undefined ? undefined : secondsOf(scenario.offline),
    report: scenario.report,
    plan: scenario.plan,
    answersWaiting:
      scenario.offline === undefined ? undefined : (scenario.status?.records_waiting ?? 0),
    unstamped: unstampedFilesOf(scenario.notices ?? []),
    batchCodes: batchCodesOf(scenario.assignments ?? []),
    keyMade: false,
  };
}

describe('pillOf', () => {
  it.each([
    ['Sincronizado', SYNCHRONISED, PillTone.Success, 'cloud-check'],
    ['Por enviar: 4', WAITING, PillTone.Warning, 'cloud-arrow-up'],
    ['Sin conexión · 1 h · 2 por enviar', OFFLINE_AN_HOUR, PillTone.Warning, 'cloud-slash'],
    ['Sin conexión · 4 h · 23 por enviar', OFFLINE, PillTone.Warning, 'cloud-slash'],
    ['Sin conexión · 23 por enviar', OFFLINE_COORDINATOR, PillTone.Warning, 'cloud-slash'],
    ['Nube llena · 4 por enviar', FULL, PillTone.Warning, 'cloud-slash'],
    ['Nube llena', FULL_NOTHING_WAITING, PillTone.Warning, 'cloud-slash'],
    ['Nube no acepta · 4 por enviar', REFUSED, PillTone.Warning, 'cloud-slash'],
    ['Intercambio cortado · 3 por enviar', STOPPED, PillTone.Warning, 'cloud-arrow-up'],
    ['Falta una llave · 3 por enviar', NEW_KEY, PillTone.Warning, 'cloud-slash'],
    ['Sin sincronizar', NEVER, PillTone.Warning, 'cloud-arrow-up'],
  ] as const)(
    'says «%s» with the colour and icon of its standing',
    (text, scenario, tone, glyph) => {
      expect(pillOf(factsOf(scenario), false)).toEqual({ text, tone, glyph, working: false });
    },
  );

  it('leaves out an offline time under a minute', () => {
    const facts = { ...factsOf(OFFLINE), offlineSeconds: 59 };

    expect(pillOf(facts, false).text).toBe('Sin conexión · 23 por enviar');
  });

  it('is neutral and says «Sincronización» before the core answers', () => {
    const unknown = { ...factsOf(SYNCHRONISED), standing: standingOf(false, undefined) };

    expect(pillOf(unknown, false)).toEqual({
      text: 'Sincronización',
      tone: PillTone.Neutral,
      glyph: 'cloud-arrow-up',
      working: false,
    });
  });

  it('says only what waits once the window made the new key (E12)', () => {
    const facts = { ...factsOf(NEW_KEY), keyMade: true };

    expect(pillOf(facts, false)).toEqual({
      text: 'Por enviar: 3',
      tone: PillTone.Warning,
      glyph: 'cloud-arrow-up',
      working: false,
    });
  });

  it('says «Sincronizando…» while an exchange runs, whatever the standing', () => {
    expect(pillOf(factsOf(OFFLINE), true)).toEqual({
      text: 'Sincronizando…',
      tone: PillTone.Neutral,
      glyph: 'cloud-arrow-up',
      working: true,
    });
  });
});

describe('contentOf', () => {
  it('titles a success with the time of the last one and counts what the report says', () => {
    const content = contentOf(factsOf(SYNCHRONISED), NOW);

    expect(content.title).toBe('Sincronizado a las 10:42');
    expect(content.tone).toBe(TileTone.Success);
    expect(content.description).toMatch(
      /cada cinco minutos y envía como mucho un archivo cada 15/u,
    );
    expect(content.rows).toEqual([
      { label: 'Enviado', value: '3 registros' },
      { label: 'Recibido', value: '41 registros de otras personas y 12 fotos' },
      { label: 'Cambió de estado', value: '2 campos llegaron a Final' },
      { label: 'Por enviar', value: 'vacía' },
    ]);
  });

  it('says what a success with nothing new says', () => {
    expect(contentOf(factsOf(NOTHING_NEW), NOW).rows).toEqual([
      { label: 'Enviado', value: 'nada' },
      { label: 'Recibido', value: 'nada nuevo' },
      { label: 'Cambió de estado', value: 'ningún campo' },
      { label: 'Por enviar', value: 'vacía' },
    ]);
  });

  it('counts the records that wait and uses the singular and a second state', () => {
    const rows = contentOf(factsOf({ ...MIXED, status: aStatus('Succeeded', 1) }), NOW).rows;

    expect(rows).toEqual([
      { label: 'Enviado', value: '1 registro y 1 foto' },
      { label: 'Recibido', value: '1 registro de otras personas y 1 foto' },
      { label: 'Cambió de estado', value: '1 campo llegó a Final y 1 campo cambió de estado' },
      { label: 'Por enviar', value: '1 registro' },
    ]);
  });

  it('lists the photos that wait for a better connection, with grouped thousands (V3)', () => {
    const rows = contentOf(factsOf(PHOTOS_WAITING), NOW).rows;

    expect(rows.at(-1)).toEqual({ label: 'Fotos que esperan', value: '2 412 fotos' });
  });

  it('lists one waiting photo in the singular', () => {
    const report = {
      ...PHOTOS_WAITING.report,
      media_waiting: ['00000000-0000-4000-8000-0000000000a1'],
    };
    const rows = contentOf(factsOf({ ...PHOTOS_WAITING, report: aReport(report) }), NOW).rows;

    expect(rows.at(-1)).toEqual({ label: 'Fotos que esperan', value: '1 foto' });
  });

  it.each([
    ['a success', SYNCHRONISED, TileTone.Success, 'cloud-check'],
    ['a success with records waiting', WAITING, TileTone.Success, 'cloud-check'],
    ['a computer never synchronised', NEVER, TileTone.Warning, 'cloud-arrow-up'],
    ['a computer offline', OFFLINE, TileTone.Warning, 'cloud-slash'],
    ['a full store', FULL, TileTone.Danger, 'cloud-slash'],
    ['a refused store', REFUSED, TileTone.Danger, 'cloud-slash'],
    ['a stop halfway', STOPPED, TileTone.Warning, 'cloud-arrow-up'],
    ['a wait for a new key', NEW_KEY, TileTone.Danger, 'warning-circle'],
  ] as const)(
    'colours and draws the tile of %s by its standing',
    (_case, scenario, tone, glyph) => {
      expect(contentOf(factsOf(scenario), NOW)).toMatchObject({ tone, glyph });
    },
  );

  it('shows only the outbox when a success has no report', () => {
    const facts = { ...factsOf(SYNCHRONISED), report: undefined };

    expect(contentOf(facts, NOW).rows).toEqual([{ label: 'Por enviar', value: 'vacía' }]);
  });

  it('titles a success with no time «Sincronizado» alone', () => {
    const facts = { ...factsOf(SYNCHRONISED), lastSucceededAt: undefined };

    expect(contentOf(facts, NOW).title).toBe('Sincronizado');
  });

  it('says «a la» for the first hour of the day and «a las» for the hour before it', () => {
    const first = { ...factsOf(SYNCHRONISED), lastSucceededAt: new Date(2026, 10, 16, 1, 5) };
    const midnight = { ...factsOf(SYNCHRONISED), lastSucceededAt: new Date(2026, 10, 16, 0, 30) };

    expect(contentOf(first, NOW).title).toBe('Sincronizado a la 1:05');
    expect(contentOf(midnight, NOW).title).toBe('Sincronizado a las 0:30');
  });

  it.each([
    ['yesterday', new Date(2026, 10, 15, 18, 5), 'Sincronizado ayer a las 18:05'],
    [
      'an earlier day',
      new Date(2026, 10, 12, 18, 5),
      'Sincronizado el 12 de noviembre a las 18:05',
    ],
  ])(
    'names the day in the title of a success of %s, never as if it were today',
    (_day, at, title) => {
      const facts = { ...factsOf(SYNCHRONISED), lastSucceededAt: at };

      expect(contentOf(facts, NOW).title).toBe(title);
    },
  );

  it('does not read a success of 23:50 as a time of the future after midnight (E1.1, E3.1)', () => {
    const facts = { ...factsOf(SYNCHRONISED), lastSucceededAt: new Date(2026, 10, 16, 23, 50) };
    const afterMidnight = new Date(2026, 10, 17, 0, 10);

    expect(contentOf(facts, afterMidnight).title).toBe('Sincronizado ayer a las 23:50');
  });

  it('shows the plan of a first exchange with its key, size and time (V2)', () => {
    const content = contentOf(factsOf(NEVER), NOW);

    expect(content.title).toBe('Primera sincronización de esta computadora');
    expect(content.rows).toEqual([
      { label: 'Llave de esta computadora', value: COMPUTER_KEY },
      { label: 'Va a recibir', value: '1,2 GB' },
      { label: 'Tardará', value: 'unos 3 minutos' },
    ]);
    expect(content.unread).toBeUndefined();
  });

  it('leaves out the time of the download when it cannot read it, and says so (V2)', () => {
    const plan = { ...NEVER.plan, time_to_receive: 'about three minutes' } as NonNullable<
      typeof NEVER.plan
    >;
    const content = contentOf(factsOf({ ...NEVER, plan }), NOW);

    expect(content.rows.map(({ label }) => label)).toEqual([
      'Llave de esta computadora',
      'Va a recibir',
    ]);
    expect(content.unread).toBe('PACHA aún no sabe cuánto va a tardar.');
  });

  it('says that it does not know the size when the plan cannot be read', () => {
    const content = contentOf(factsOf(NEVER_UNPLANNED), NOW);

    expect(content.rows).toEqual([]);
    expect(content.unread).toBe('PACHA aún no sabe cuánto va a recibir.');
  });

  it('says when the last exchange worked, how long the computer is offline and what waits (E1)', () => {
    const content = contentOf(factsOf(OFFLINE), NOW);

    expect(content.title).toBe('Sin conexión');
    expect(content.tone).toBe(TileTone.Warning);
    expect(content.rows).toEqual([
      { label: 'Último que funcionó', value: 'a las 8:12' },
      { label: 'Sin conexión', value: 'desde hace 4 h' },
      { label: 'Por enviar', value: '23 registros' },
    ]);
  });

  it.each([
    ['yesterday', new Date(2026, 10, 15, 8, 12), 'ayer a las 8:12'],
    ['an earlier day', new Date(2026, 10, 12, 8, 12), 'el 12 de noviembre a las 8:12'],
  ])('names the day of the last success when it was %s (E1.1)', (_day, at, value) => {
    const facts = { ...factsOf(OFFLINE), lastSucceededAt: at };

    expect(contentOf(facts, NOW).rows[0]).toEqual({ label: 'Último que funcionó', value });
  });

  it.each([
    ['the full store, with its seconds', FULL, 'ayer a las 10:35:22'],
    ['a stop halfway', STOPPED, 'ayer a las 10:35'],
  ])(
    'names the day of the last success on the dialog of %s as well (E3.1)',
    (_case, scenario, value) => {
      const facts = { ...factsOf(scenario), lastSucceededAt: new Date(2026, 10, 15, 10, 35, 22) };
      const row = contentOf(facts, NOW).rows.find(({ label }) => label === 'Último que funcionó');

      expect(row?.value).toBe(value);
    },
  );

  it('leaves out the time offline when the outbox summary did not answer (E1)', () => {
    const labels = contentOf(factsOf(OFFLINE_COORDINATOR), NOW).rows.map(({ label }) => label);

    expect(labels).toEqual(['Último que funcionó', 'Por enviar']);
  });

  it('says that no exchange worked yet when the computer was never connected (E1)', () => {
    const facts = { ...factsOf(OFFLINE), lastSucceededAt: undefined };

    expect(contentOf(facts, NOW).rows[0]).toEqual({
      label: 'Último que funcionó',
      value: 'ninguno todavía',
    });
  });

  it('says that the store is full, with the remedy, the rule of D-594 and the last time with seconds (E3)', () => {
    const content = contentOf(factsOf(FULL), NOW);

    expect(content.title).toBe('La nube está llena');
    expect(content.tone).toBe(TileTone.Danger);
    expect(content.description).toBeUndefined();
    expect(content.rows).toEqual([
      {
        label: 'Qué pasó',
        value: 'La nube no acepta más archivos: no le queda espacio.',
        note: 'Una coordinadora libera espacio o amplía el plan. Nada se pierde.',
      },
      {
        label: 'Mientras tanto',
        value:
          'Las respuestas, dudas y mensajes esperan en la bandeja de salida; todo lo demás necesita la nube y no se guarda; leer sigue igual.',
      },
      { label: 'Último que funcionó', value: 'a las 10:35:22' },
      { label: 'Por enviar', value: '4 registros' },
    ]);
  });

  it('says that the store refuses the computer, with its own cause and remedy (E3)', () => {
    const content = contentOf(factsOf(REFUSED), NOW);

    expect(content.title).toBe('La nube no acepta esta computadora');
    expect(content.rows[0]).toEqual({
      label: 'Qué pasó',
      value: 'La nube no acepta los archivos de esta computadora.',
      note: 'Una coordinadora revisa su acceso. Nada se pierde.',
    });
  });

  it('says where the exchange stopped and what still waits in the outbox (E2)', () => {
    const content = contentOf(factsOf(STOPPED), NOW);

    expect(content.title).toBe('El intercambio se cortó a la mitad');
    expect(content.description).toMatch(/^Nada incompleto se aplicó\./u);
    expect(content.rows).toEqual([
      { label: 'Último que funcionó', value: 'a las 10:42' },
      { label: 'Por enviar', value: '3 registros' },
    ]);
  });

  it('takes the outbox of a stop halfway from the outbox summary when the core gave it (E2)', () => {
    const facts = { ...factsOf(STOPPED), answersWaiting: 5 };

    expect(contentOf(facts, NOW).rows.at(-1)).toEqual({
      label: 'Por enviar',
      value: '5 registros',
    });
  });

  it('keeps the outbox of a stop halfway from the status for a coordinator (E2)', () => {
    const facts = { ...factsOf(STOPPED), answersWaiting: undefined };

    expect(contentOf(facts, NOW).rows.at(-1)).toEqual({
      label: 'Por enviar',
      value: '3 registros',
    });
  });

  it('says why nothing is sent and what to do about it until a new key exists (E12)', () => {
    const content = contentOf(factsOf(NEW_KEY), NOW);

    expect(content.title).toBe('Esta computadora parece restaurada o clonada');
    expect(content.glyph).toBe('warning-circle');
    expect(content.description).toMatch(/^Antes de enviar, PACHA comprueba/u);
    expect(content.rows.map(({ label }) => label)).toEqual([
      'Qué vio',
      'Por qué se detiene',
      'Qué hacer',
      'Por enviar',
    ]);
    expect(content.rows.at(-1)?.value).toBe('3 registros');
  });

  it('says only what waits once the window made the key (E12)', () => {
    const content = contentOf({ ...factsOf(NEW_KEY), keyMade: true }, NOW);

    expect(content.description).toMatch(/^La llave nueva ya está creada\./u);
    expect(content.rows).toEqual([{ label: 'Por enviar', value: '3 registros' }]);
  });

  it('says after a new key that what the store held is not sent again, only in that opening (E12)', () => {
    const row = (afterNewKey: boolean): DataRow | undefined =>
      contentOf(factsOf(AFTER_NEW_KEY), NOW, afterNewKey).rows.find(
        ({ label }) => label === 'Quitado de la bandeja',
      );

    expect(row(true)).toMatchObject({
      value: 'Lo que la nube ya tenía no se envía otra vez.',
      note: 'Con la llave nueva, PACHA recibió todo, quitó de la bandeja lo que la nube ya tenía y envió el resto.',
    });
    expect(row(false)).toBeUndefined();
  });

  it.each([
    ['a plain success', SYNCHRONISED, false, false],
    ['photos that wait (V3)', PHOTOS_WAITING, false, false],
    ['a new key (E12)', AFTER_NEW_KEY, true, true],
    ['a missing file (E14)', FILE_MISSING, false, true],
    ['photos that did not fit (E7)', NOT_FITTED, false, true],
    ['a file without stamps (E11)', UNSTAMPED, false, true],
    ['a file without stamps before any report', { ...UNSTAMPED, report: undefined }, false, true],
  ] as const)(
    'tells the button whether %s is an exception',
    (_case, scenario, afterNewKey, reported) => {
      expect(contentOf(factsOf(scenario), NOW, afterNewKey).reportsException).toBe(reported);
    },
  );

  it('names each missing file by its computer, number and folder (E14)', () => {
    const missing = [
      { computer_key: OTHER_KEY, folder: 'shared', number: 3 },
      { computer_key: OTHER_KEY, folder: 'coordinators', number: 12 },
      { computer_key: OTHER_KEY, folder: 'third', number: 1 },
      { computer_key: OTHER_KEY, folder: 'elsewhere', number: 1234 },
    ];
    const facts = factsOf({ ...FILE_MISSING, report: aReport({ files_missing: missing }) });
    const row = contentOf(facts, NOW).rows.find(({ label }) => label === 'Falta');

    expect([row?.value, ...(row?.also ?? [])]).toEqual([
      'El archivo 0003 de la computadora 9c41ab07, en la carpeta compartida',
      'El archivo 0012 de la computadora 9c41ab07, en la carpeta de la coordinación',
      'El archivo 0001 de la computadora 9c41ab07, en la tercera carpeta',
      'El archivo 1234 de la computadora 9c41ab07',
    ]);
    expect(row?.note).toBe(
      'Lo demás se aplicó igual. Una computadora que tenga ese archivo lo vuelve a subir.',
    );
  });

  it('names each batch by its code, with the room needed and free above the reserve (E7)', () => {
    const batch = NOT_FITTED.report?.media_not_fitted[0];
    if (batch === undefined) {
      throw new Error('The fixture holds a batch that did not fit.');
    }
    const uncoded = '00000000-0000-4000-8000-0000000000e2';
    const small = {
      batch: uncoded,
      room_needed: { amount: 512, unit: 'Megabyte' },
      room_free: { amount: 1.5, unit: 'Gigabyte' },
    } as const;
    const facts = factsOf({
      ...NOT_FITTED,
      report: aReport({ media_not_fitted: [batch, small] }),
      assignments: [anAssignment(BATCH, 'RIV25-1002-7f3a'), anAssignment(uncoded, null)],
    });
    const row = contentOf(facts, NOW).rows.find(({ label }) => label === 'No cupieron');

    expect([row?.value, ...(row?.also ?? [])]).toEqual([
      'Las fotos del lote RIV25-1002-7f3a piden 2,3 GB; quedan 0 GB libres además de los 2 GB que PACHA reserva.',
      'Las fotos de un lote piden 512 MB; quedan 1,5 GB libres además de los 2 GB que PACHA reserva.',
    ]);
  });

  it('adds no row for a success that found nothing missing and nothing left out', () => {
    const labels = contentOf(factsOf(SYNCHRONISED), NOW).rows.map(({ label }) => label);

    expect(labels).toEqual(['Enviado', 'Recibido', 'Cambió de estado', 'Por enviar']);
  });

  it('says which file went a day without its stamps and when it reached this computer (E11)', () => {
    const row = contentOf(factsOf(UNSTAMPED), NOW).rows.find(({ label }) => label === 'Sin sellos');

    expect(row?.value).toBe(
      'El archivo 0003 de la computadora 9c41ab07, que llegó ayer a las 10:41, estuvo un día sin sus dos sellos de tiempo.',
    );
  });

  it('lists every file without stamps (E11)', () => {
    const facts = factsOf({ ...UNSTAMPED, notices: [aStampNotice(3), aStampNotice(4)] });
    const row = contentOf(facts, NOW).rows.find(({ label }) => label === 'Sin sellos');

    expect(row?.also).toEqual([expect.stringContaining('El archivo 0004')]);
  });

  it('keeps the files without stamps when no exchange has completed (E11)', () => {
    const facts = { ...factsOf(UNSTAMPED), report: undefined };

    expect(contentOf(facts, NOW).rows.map(({ label }) => label)).toEqual([
      'Sin sellos',
      'Por enviar',
    ]);
  });

  it('shows no rows before the core answers', () => {
    const content = contentOf(
      { ...factsOf(SYNCHRONISED), standing: standingOf(false, undefined) },
      NOW,
    );

    expect(content).toMatchObject({
      title: 'Sincronización',
      tone: TileTone.Warning,
      glyph: 'cloud-arrow-up',
      rows: [],
      description: undefined,
    });
  });
});
