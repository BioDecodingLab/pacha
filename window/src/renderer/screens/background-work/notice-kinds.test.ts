import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

import { aKindNotice, KEY, NOW } from './fixtures.ts';
import {
  FALSE_SIGNATURE_REASONS,
  KEPT_CAUSES,
  noticeWords,
  UNREGISTERED_KEY_REASON,
  type WordsContext,
} from './notice-kinds.ts';
import {
  accessPhrase,
  awaitingRoleText,
  copiesLostText,
  momentText,
  silentCoordinatorsText,
} from './texts.ts';
import { CalendarDay } from '../../text/calendar-day.ts';

const CONTEXT: WordsContext = { now: NOW, nameOf: () => 'Tania Rosero', onDrive: false };

/** A module of the core, whose strings the window matches word for word. */
function core(module: string): string {
  return readFileSync(resolve(process.cwd(), `../src/pacha/synchronisation/${module}`), 'utf8');
}

function accessNotice(accesses: readonly object[], off: readonly string[] = []) {
  return aKindNotice('450', 'FolderAccess', { accesses, sharing_turned_off: off });
}

const access = {
  folder: 'ThirdFolder',
  audience: 'Account',
  holder: null,
  account: 'alguien@ejemplo.org',
  removed: false,
};

describe('the words of the access check (UC-10 E10)', () => {
  it('says what PACHA could not remove, and claims no removal', () => {
    const words = noticeWords(accessNotice([access]), CONTEXT);

    expect(words?.title).toBe('Alguien que no debería puede abrir una carpeta');
    expect(words?.detail).toBe(
      'No pudo quitar el acceso de alguien@ejemplo.org a la tercera carpeta. Lo que no puede quitar, quítalo en la nube: el aviso se repite.',
    );
  });

  it('claims no removal for an access that no removal is told of', () => {
    const words = noticeWords(accessNotice([{ ...access, removed: undefined }]), CONTEXT);

    expect(words?.detail).toMatch(/^No pudo quitar /u);
  });

  it('names a group, and a folder that it turned sharing off in', () => {
    const group = { ...access, audience: 'Group', account: 'equipo@ejemplo.org', removed: true };

    const words = noticeWords(accessNotice([group], ['CoordinatorsFolder']), CONTEXT);

    expect(words?.title).toBe('PACHA quitó un acceso que no debería existir');
    expect(words?.detail).toContain(
      'Quitó el acceso del grupo equipo@ejemplo.org a la tercera carpeta. Apagó «los editores pueden compartir» en la carpeta de la coordinación.',
    );
  });

  it('asks her to look first at an account that may be a coordinator', () => {
    const unknown = { ...access, account: null, granter: 'x' };
    const shared = { ...unknown, folder: 'SharedFolder' };

    const words = noticeWords(accessNotice([unknown, unknown, shared]), CONTEXT);

    expect(words?.title).toBe('Una cuenta que PACHA no reconoce puede abrir una carpeta');
    expect(words?.detail).toBe(
      'PACHA no sabe de quién son algunas cuentas con acceso a la tercera carpeta y la carpeta compartida, así que no las quitó. Antes de quitar una, comprueba en la nube de quién es.',
    );
    expect(words?.more).toContain(
      'El acceso de una cuenta desconocida a la carpeta compartida: lo dio Tania Rosero.',
    );
  });

  it('warns of an unknown account in a folder of a kind without words', () => {
    const unknown = { ...access, folder: 'ANewFolder', account: null };

    const words = noticeWords(accessNotice([unknown]), CONTEXT);

    expect(words?.detail).toContain(
      'algunas cuentas con acceso a una carpeta, así que no las quitó.',
    );
  });

  it('tells a removed link apart from an account that it does not know', () => {
    const link = { ...access, audience: 'Anyone', account: null, removed: true };

    const words = noticeWords(accessNotice([link, { ...access, account: null }]), CONTEXT);

    expect(words?.title).toBe('PACHA quitó un acceso que no debería existir');
    expect(words?.detail).toMatch(
      /^Quitó el enlace de la tercera carpeta abierto a cualquiera\. Lo que no puede quitar, quítalo en la nube: el aviso se repite\. PACHA no sabe de quién son/u,
    );
    expect(words?.detail).not.toContain('No pudo quitar');
  });

  it('speaks of permissions on a network drive, which has no link and no cloud (D-812)', () => {
    const everyone = { folder: 'SharedFolder', audience: 'Anyone', holder: null, account: null };

    const words = noticeWords(accessNotice([{ ...everyone, removed: false }]), {
      ...CONTEXT,
      onDrive: true,
    });

    expect(words?.detail).toBe(
      'No pudo quitar el permiso de la carpeta compartida para los demás usuarios de la unidad. Lo que no puede quitar, quítalo en los permisos de la unidad: el aviso se repite.',
    );
  });

  it('asks her to share each folder that the storage refused, and names each person once', () => {
    const names: Readonly<Record<string, string>> = { b: 'Bruno Salas', t: 'Tania Rosero' };
    const refused = {
      accesses: [],
      sharing_turned_off: ['SharedFolder'],
      not_shared: [
        { folder: 'SharedFolder', person: 'b' },
        { folder: 'ThirdFolder', person: 'b' },
        { folder: 'SharedFolder', person: 't' },
      ],
    };

    const words = noticeWords(aKindNotice('450', 'FolderAccess', refused), {
      ...CONTEXT,
      nameOf: (person) => names[person],
    });

    expect(words?.title).toBe('PACHA no pudo compartir una carpeta');
    expect(words?.detail).toBe(
      'Apagó «los editores pueden compartir» en la carpeta compartida. No pudo compartir la carpeta compartida y la tercera carpeta con Bruno Salas. No pudo compartir la carpeta compartida con Tania Rosero. Lo que no pudo compartir, compártelo en la nube: el aviso se repite.',
    );
  });

  it('asks her to add a new coordinator to the shared drive, and names no folder (D-878)', () => {
    const refused = { accesses: [], not_shared: [{ folder: null, person: 'b' }] };

    const words = noticeWords(aKindNotice('450', 'FolderAccess', refused), CONTEXT);

    expect(words?.detail).toBe(
      'No pudo agregar a Tania Rosero a la unidad compartida con el acceso «Administrador». Lo que no pudo hacer, hazlo en la nube: el aviso se repite.',
    );
  });

  it('keeps an open access first in the title when a folder is not shared either', () => {
    const both = {
      accesses: [access],
      sharing_turned_off: [],
      not_shared: [{ folder: 'SharedFolder', person: 'b' }],
    };

    const words = noticeWords(aKindNotice('450', 'FolderAccess', both), CONTEXT);

    expect(words?.title).toBe('Alguien que no debería puede abrir una carpeta');
    expect(words?.detail).toContain('No pudo compartir la carpeta compartida con Tania Rosero.');
  });

  it('claims no removed access when it only turned a setting off', () => {
    const words = noticeWords(accessNotice([], ['SharedFolder']), CONTEXT);

    expect(words?.title).toBe('PACHA apagó «los editores pueden compartir»');
    expect(words?.detail).toBe('Apagó «los editores pueden compartir» en la carpeta compartida.');
  });

  it.each([
    ['annotator', 'anotador'],
    ['coordinator', 'coordinador'],
    ['ML practitioner', 'especialista en aprendizaje automático'],
  ])('words the role %s that left as the end of that role', (role, word) => {
    const removedRole = aKindNotice('451', 'FolderAccess', { role });

    const words = noticeWords(removedRole, CONTEXT);

    expect(words?.title).toBe(`Tu rol de ${word} terminó`);
    expect(words?.detail).toBe(`Una coordinadora quitó tu rol de ${word}.`);
    expect(words?.act).toBe('MarkRead');
    expect(words?.card).toBe(false);
  });

  it.each(['volunteer', 'toString', 7])(
    'keeps the plain row for a role that the window does not know: %j',
    (role) => {
      expect(noticeWords(aKindNotice('451', 'FolderAccess', { role }), CONTEXT)).toBeUndefined();
    },
  );
});

describe('who granted an access and when (UC-10 E10.1)', () => {
  const PREFIX = 'El acceso de alguien@ejemplo.org a la tercera carpeta:';
  const day = new Date(2026, 10, 15, 18, 5).toISOString();

  it.each([
    ['a member', { granter: 'x', granted_by: null }, `${PREFIX} lo dio Tania Rosero.`],
    ['an account', { granted_by: 'otra@ejemplo.org' }, `${PREFIX} lo dio otra@ejemplo.org.`],
    [
      'a member on a day',
      { granter: 'x', granted_at: day },
      `${PREFIX} lo dio Tania Rosero ayer a las 18:05.`,
    ],
    ['nobody, on a day', { granted_at: day }, `${PREFIX} se dio ayer a las 18:05.`],
    ['nothing reported', { granter: null, granted_by: null, granted_at: null }, undefined],
  ])('tells the card of %s', (_, grant, sentence) => {
    const words = noticeWords(accessNotice([{ ...access, ...grant }]), CONTEXT);

    expect(words?.more).toBe(sentence);
  });

  it('names a group that has no address', () => {
    expect(accessPhrase('SharedFolder', 'Group', null, null, false)).toBe(
      'el acceso de un grupo a la carpeta compartida',
    );
  });
});

describe('the files that E15.1 rejects', () => {
  const NOT_HERS =
    'Un archivo nombra la computadora con la llave 56b11927…, pero su firma no es la de esa computadora. No se aplicó nada de él; sigue en la nube tal como está.';
  const NOBODYS =
    'Un archivo nombra la computadora con la llave 56b11927…, pero esa llave no está registrada a nombre de nadie: en un día no llegó su registro. No se aplicó nada de él; sigue en la nube, y PACHA lo vuelve a revisar si llega el registro.';

  it.each([
    ["the file's first line names another key than the one that signed it", NOT_HERS],
    ['the signature of the file does not check', NOT_HERS],
    ["no registration of the file's key reached this computer within a day", NOBODYS],
  ])('draws a card for the reason «%s»', (reason, detail) => {
    const notice = aKindNotice('454', 'RecordFileRejected', { computer_key: KEY, reason });

    const words = noticeWords(notice, CONTEXT);

    expect(words?.card).toBe(true);
    expect(words?.detail).toBe(detail);
  });
});

describe('why the kept acts arrived too late (UC-10 E9.1)', () => {
  const LATE = 'Tania Rosero envió un acto que llegó después de que terminara';
  const COUNTABLE = 'Se guarda sin contar, y la coordinación puede contarlo.';

  it.each([
    ["its author's access had ended when it arrived", 'su acceso'],
    ["its author's role that allows it had ended when it arrived", 'el rol que lo permitía'],
    ['a cause of a later version', 'su acceso o el rol que lo permitía'],
  ])('words the cause «%s» of one act', (cause, ended) => {
    const notice = aKindNotice('455', 'RecordsKeptNotCounted', { author: 'x', acts: 1, cause });

    expect(noticeWords(notice, CONTEXT)).toMatchObject({
      title: 'Acto guardado que no cuenta',
      detail: `${LATE} ${ended}. ${COUNTABLE}`,
    });
  });

  it.each([
    ["its author's role that allows it had ended when it arrived", 'el rol que los permitía'],
    ['a cause of a later version', 'su acceso o el rol que los permitía'],
  ])('words the cause «%s» of several acts', (cause, ended) => {
    const notice = aKindNotice('456', 'RecordsKeptNotCounted', { author: 'x', acts: 2, cause });

    expect(noticeWords(notice, CONTEXT)?.detail).toBe(
      `Tania Rosero envió 2 actos que llegaron después de que terminara ${ended}. Se guardan sin contar, y la coordinación puede contarlos.`,
    );
  });
});

describe('the kinds without words of their own', () => {
  it.each([
    ['ComputerAdded', { person: 'x', act: 'sign_up' }],
    ['ComputerAdded', { act: 'register_computer_key' }],
    ['RecordFileRejected', { reason: 'the signature of the file does not check' }],
    ['ItemsRemaining', 'muchos'],
    ['ItemsRemaining', { deployments: 'dos' }],
    ['NoCoordinatorSynchronised', {}],
    ['RecordsKeptNotCounted', { author: 'x' }],
    ['MemberAwaitingRole', { members: [] }],
    ['RevokedKeyFile', { computer_key: KEY }],
  ] as const)('keeps the plain row for a %s notice with the text %j', (kind, text) => {
    expect(noticeWords(aKindNotice('452', kind, text), CONTEXT)).toBeUndefined();
  });

  it('keeps the plain row for a notice without text', () => {
    expect(noticeWords(aKindNotice('453', 'ItemsRemaining', null), CONTEXT)).toBeUndefined();
  });
});

describe('the strings that the window matches in the core', () => {
  it.each([
    ['arrival_check.py', [...FALSE_SIGNATURE_REASONS]],
    ['file_findings.py', [UNREGISTERED_KEY_REASON]],
    ['act_check.py', Object.keys(KEPT_CAUSES)],
  ])('matches what %s writes', (module, strings) => {
    const source = core(module);

    expect(strings.length).toBeGreaterThan(0);
    for (const written of strings) {
      expect(source).toContain(`"${written}"`);
    }
  });

  it('has words for every check that stops without a coordinator (UC-10 E28.1)', () => {
    const source = core('coordinator_days.py');
    const enumeration = source
      .slice(source.indexOf('class StoppedCheck(StrEnum):'))
      .split('\n\n\n')[0];
    const names = [...String(enumeration).matchAll(/= "(\w+)"/gu)].map((match) => String(match[1]));

    expect(names).toHaveLength(6);
    for (const name of names) {
      expect(silentCoordinatorsText([name]).detail).toMatch(/^Están detenidos: /u);
    }
  });
});

describe('the sentences with one and with many', () => {
  it('speaks of two members who wait for a role (UC-10 E10.1)', () => {
    expect(awaitingRoleText(['Tania Rosero', 'Bruno Salas'])).toEqual({
      title: 'Personas sin invitación esperan un rol',
      detail:
        'Tania Rosero y Bruno Salas esperan un rol, y ninguna coordinadora envió esa invitación. Revisa en «Personas» antes de dar el rol.',
    });
  });

  it('speaks of two deployments that need a new copy (UC-15 V6.2)', () => {
    expect(copiesLostText(2).detail).toBe(
      'Desde que se registró la pérdida, 2 despliegues necesitan una copia verificada nueva.',
    );
  });

  it.each([
    [['AccessCheck', 'ALaterCheck'], 'Están detenidos: la revisión de accesos. '],
    [['ALaterCheck'], ''],
  ])('leaves a check without words out of %j (UC-10 E28.1)', (stopped, list) => {
    expect(silentCoordinatorsText(stopped).detail).toBe(
      `${list}Se pide a la coordinación que deje una computadora en línea.`,
    );
  });
});

describe('when something happened', () => {
  it.each([
    [new Date(2026, 10, 16, 1, 5), CalendarDay.Today, 'a la 1:05'],
    [new Date(2026, 10, 15, 18, 5), CalendarDay.Yesterday, 'ayer a las 18:05'],
    [new Date(2026, 10, 10, 9, 30), CalendarDay.Earlier, 'el 10 de noviembre a las 9:30'],
    [new Date(2025, 10, 10, 9, 30), CalendarDay.Earlier, 'el 10 de noviembre de 2025 a las 9:30'],
  ])('says %s as «%s»', (moment, day, words) => {
    expect(momentText(moment, day, NOW)).toBe(words);
  });
});
