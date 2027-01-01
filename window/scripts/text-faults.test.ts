/** Each fault that the check of the texts names, in small files beside ones that pass. */

import { describe, expect, it } from 'vitest';

import { textFaults, type WaitingTexts } from './text-faults.ts';
import { exportedTexts, parse } from './text-files.ts';

const SCREEN = 'src/renderer/screens/home';
const TYPES = "import type * as Spanish from './texts.ts';\n";

function faultsOf(
  files: Readonly<Record<string, string>>,
  waiting: Partial<WaitingTexts> = {},
): readonly string[] {
  const sources = new Map(
    Object.entries(files).map(([name, source]) => [`${SCREEN}/${name}`, source]),
  );
  return textFaults(sources, { twins: [], loose: [], ...waiting }).map(
    ({ file, line, problem }) => `${file.slice(SCREEN.length + 1)}:${line.toString()} ${problem}`,
  );
}

// The faults of one text, `HOME`, whose Spanish and English are given as the code after «=».
function faultsOfPair(spanish: string, english: string): readonly string[] {
  return faultsOf({
    'texts.ts': `export const HOME = ${spanish};\n`,
    'texts.en.ts': `${TYPES}export const HOME: TwinOf<typeof Spanish.HOME> = ${english};\n`,
  });
}

describe('the twin of a text file', () => {
  it('must exist', () => {
    const faults = faultsOf({ 'opening-texts.ts': "\nexport const HOME = 'Inicio';\n" });

    expect(faults).toEqual([
      `opening-texts.ts:2 the texts have no English; write their twin ${SCREEN}/opening-texts.en.ts`,
    ]);
  });

  it('may wait while the list names its Spanish file', () => {
    const files = { 'texts.ts': "export const HOME = 'Inicio';\n" };

    expect(faultsOf(files, { twins: [`${SCREEN}/texts.ts`] })).toEqual([]);
    expect(faultsOf(files, { loose: [`${SCREEN}/texts.ts`] })).toHaveLength(1);
  });

  it('is compared although the list names its Spanish file', () => {
    const files = { 'texts.ts': "export const HOME = 'Inicio';\n", 'texts.en.ts': 'export {};\n' };

    const faults = faultsOf(files, { twins: [`${SCREEN}/texts.ts`] });

    expect(faults).toEqual(['texts.en.ts:1 the twin lacks the export «HOME»']);
  });

  it.each(['texts', 'opening-texts'])('must stand beside a Spanish file: %s.en.ts', (name) => {
    expect(faultsOf({ [`${name}.en.ts`]: "export const HOME = 'Home';\n" })).toEqual([
      `${name}.en.ts:1 ${SCREEN}/${name}.ts does not exist`,
    ]);
  });

  it('exports the names of the Spanish file and no other, whatever their types', () => {
    const faults = faultsOf({
      'texts.ts':
        "export type Kind = 'a';\nexport interface Row {}\nconst HOME = 'Inicio';\nexport { HOME };\n",
      'texts.en.ts': `${TYPES}export const AWAY = 'Away';\n`,
    });

    expect(faults).toEqual([
      'texts.en.ts:1 the twin lacks the export «HOME»',
      'texts.en.ts:2 the Spanish file has no export «AWAY»',
    ]);
  });

  it('exports a function of the Spanish file too', () => {
    const files = { 'texts.ts': 'export function home() {}\n', 'texts.en.ts': 'export {};\n' };

    expect(faultsOf(files)).toEqual(['texts.en.ts:1 the twin lacks the export «home»']);
  });

  it.each(['contexts.ts', 'contexts.en.ts', 'texts.tsx'])(
    'has nothing to do with a file of another name: %s',
    (name) => {
      expect(faultsOf({ [name]: "export const KIND = 'a';\n" })).toEqual([]);
    },
  );

  it.each([
    ["export const HOME = 'Home';", 1],
    ["export const HOME: string = 'Home';", 1],
    ['export function HOME() {}', 1],
    ["export const HOME: TwinOf<typeof Spanish.AWAY> = 'Home';", 1],
    ["export const HOME: TwinOf<typeof Spanish.HOME> = 'Home';", 0],
    ["export const HOME = 'Home' satisfies TwinOf<typeof Spanish.HOME>;", 0],
    ["export const HOME: Partial<typeof Spanish.HOME> = 'Home';", 1],
    ["const TEXT = 'Home';\nexport { TEXT as HOME };", 1],
    ["export { HOME } from '../work/texts.ts';", 0],
  ])('takes the type of its Spanish text: «%s» gives %i faults', (english, count) => {
    const faults = faultsOf({
      'texts.ts': "export const HOME = 'Inicio';\n",
      'texts.en.ts': `${TYPES}${english}\n`,
    });

    expect(faults).toHaveLength(count);
  });
});

describe('a text of the twin', () => {
  it.each([
    ["{ a: 'uno', b: 'dos' }", "{ a: 'one' }", '«HOME» lacks the key «b»'],
    [
      "{ a: 'uno' }",
      "{ a: 'one', b: 'two' }",
      '«HOME» has the key «b», which the Spanish text lacks',
    ],
    ["{ a: { b: 'uno' } }", '{ a: {} }', '«HOME.a» lacks the key «b»'],
    ["[{ a: 'uno' }]", '[{}]', '«HOME[0]» lacks the key «a»'],
    ["['uno', 'dos']", "['one']", 'the length of «HOME» is 1, and that of the Spanish text is 2'],
    ['(n: number) => ({ a: n })', '(n) => ({ b: n })', '«HOME» lacks the key «a»'],
    ['(n: number) => { return { a: n }; }', '(n) => { return {}; }', '«HOME» lacks the key «a»'],
    ["{ ['x y']: 'uno' } as const", '{}', "«HOME» lacks the key «['x y']»"],
    ["{ a: 'uno' } satisfies Texts", '{}', '«HOME» lacks the key «a»'],
  ])('has the keys of its Spanish: %s against %s', (spanish, english, problem) => {
    expect(faultsOfPair(spanish, english)[0]).toBe(`texts.en.ts:2 ${problem}`);
  });

  it('may hold keys and entries that it takes from another file', () => {
    expect(faultsOfPair("{ a: 'uno', b: 'dos' }", '{ ...COMMON }')).toEqual([]);
    expect(faultsOfPair('{ ...COMMON }', "{ a: 'one' }")).toEqual([]);
    expect(faultsOfPair("['uno', 'dos']", '[...COMMON]')).toEqual([]);
  });

  it.each([
    ['(count, feminine) => count + feminine', '(count) => count', 'lacks the parameter «feminine»'],
    ['(count) => count', '(count, more) => count + more', 'has the parameter «more», which'],
    [
      '(done, total) => done + total',
      '(total, done) => done + total',
      'calls the parameter «done» «total»',
    ],
    [
      '(count, feminine) => (feminine ? count : 0)',
      '(count, _count) => count',
      'calls the parameter «feminine» «_count»',
    ],
  ])('has the parameters of its Spanish: %s against %s', (spanish, english, problem) => {
    expect(faultsOfPair(spanish, english)[0]).toContain(`texts.en.ts:2 «HOME» ${problem}`);
  });

  // The value that each English text loses, whichever way the text reaches it.
  it.each([
    ['(done, total) => `${done} de ${total}`', '(done, total) => `${done}`', 'total'],
    ['(run) => `${run.done} de ${run.total}`', '(run) => `${run.done}`', 'run.total'],
    ['({ done, total }) => `${done} de ${total}`', '({ done }) => `${done}`', 'total'],
    ['(count) => `${count} fotos`', "(count) => (count === 1 ? 'photo' : 'photos')", 'count'],
    ['(on) => (on ? 1 : 2)', '(on) => 1', 'on'],
    ['{ a: (n) => `${n}` }', "{ a: (n) => 'n' }", 'n'],
    ['{ a(n) { return n; } }', "{ a(n) { return 'n'; } }", 'n'],
    ['(n, feminine) => `${n} ${feminine}`', "(n, _feminine) => 'more'", 'n'],
    ['(n) => ({ a: `${n}`, b: `${n}` })', "(n) => ({ a: `${n}`, b: 'n' })", 'n'],
    [
      '(days) => { const rounded = Math.round(days); return `al menos ${rounded}`; }',
      "(days) => { const rounded = Math.round(days); return rounded === 1 ? 'a day' : 'days'; }",
      'days',
    ],
  ])('shows the values of its Spanish: %s against %s', (spanish, english, value) => {
    const faults = faultsOfPair(spanish, english);

    expect(faults).toHaveLength(1);
    expect(faults[0]).toContain(`leaves out «${value}», which the Spanish text uses`);
  });

  it('compares the values of a list that takes in another', () => {
    const faults = faultsOfPair("(names) => [...names, 'y más']", "(names) => ['and more']");

    expect(faults).toEqual([expect.stringContaining('leaves out «names»')]);
  });

  it('is named at the line of the part that differs', () => {
    const faults = faultsOfPair(
      "{ a: 'uno', b: (n) => `${n} de 3` }",
      "{\n  a: 'one',\n  b: (n) => 'of 3',\n  c: 'more',\n}",
    );

    expect(faults).toEqual([
      expect.stringMatching(/^texts\.en\.ts:5 .* has the key «c»/) as string,
      expect.stringMatching(/^texts\.en\.ts:4 .* leaves out «n»/) as string,
    ]);
  });

  it('loses the value of a missing parameter only once', () => {
    expect(faultsOfPair('(n, all) => n + all', '(n) => `${n}`')).toHaveLength(1);
  });

  it('shows no value that its Spanish leaves out', () => {
    expect(
      faultsOfPair('(run) => `${run.done}`', '(run) => `${run.done} of ${run.total}`'),
    ).toEqual(['texts.en.ts:2 «HOME» shows «run.total», which the Spanish text leaves out']);
  });

  it.each([
    // Only Spanish grammar needs the value, and the underscore says so.
    ["(n, feminine) => `${n} ${feminine ? 'otras' : 'otros'}`", '(n, _feminine) => `${n} more`'],
    ["({ n, feminine }) => n + (feminine ? 'a' : 'o')", '({ n, feminine: _feminine }) => n'],
    ['(feminine) => ({ a: (n) => (feminine ? n : -n) })', '(_feminine) => ({ a: (n) => n })'],
    // The two languages may reach the same value by other ways.
    ['(run) => `${run.done} de ${run.total}`', '({ total, done }) => `${done} of ${total}`'],
    ['(run) => `${run.done} de ${run.total}`', '(run) => progress(run)'],
    ["(n) => (n === 1 ? 'una' : `${n}`)", "(n) => (n === 0 ? 'none' : `${n}`)"],
    ["(n) => (n === 1 ? 'una' : 'varias')", '(n) => `${n}`'],
    ['(n, run) => `${n} de ${run.total}`', '(n, _run) => `${n}`'],
    ['(run) => ({ total: run.total })', '({ total }) => ({ total })'],
    ['({ total }) => ({ total })', '(run) => ({ total: run.total })'],
  ])('may say it in the way of English: %s against %s', (spanish, english) => {
    expect(faultsOfPair(spanish, english)).toEqual([]);
  });

  // The Spanish text and its twin call a helper of their own file, and `english` is the twin's.
  it.each([
    ['const counted = (n: number, all: number) => `${n} of ${all}`;', []],
    ['const counted = (n: number, _all: number) => `${n}`;', ['total']],
    ['function counted(n: number, all: number) { return all > 1 ? `${n}` : `one`; }', ['total']],
  ])('is read through the helpers of its file: %s', (english, lost) => {
    const text = '(done, total) => counted(done, total)';
    const faults = faultsOf({
      'texts.ts': `const counted = (n, all) => \`\${n} de \${all}\`;\nexport const HOME = ${text};\n`,
      'texts.en.ts': `${english}\nexport const HOME: TwinOf<typeof Spanish.HOME> = ${text};\n`,
    });

    expect(faults).toEqual(
      lost.map((value) => expect.stringContaining(`leaves out «${value}»`) as string),
    );
  });

  // Each file declares the parts of its text above it and names them there.
  it.each([
    ["const CARD = { a: 'uno', b: 'dos' };", 'CARD', "const CARD = { a: 'one' };", 'CARD'],
    [
      "const CARD = { a: 'uno', b: 'dos' };",
      '{ ...CARD }',
      "const CARD = { a: 'one' };",
      '{ ...CARD }',
    ],
    ['function a(n) { return { b: n }; }', '{ a }', 'function a(n) { return {}; }', '{ a }'],
  ])('is compared through the names of its file: %s', (above, spanish, twinAbove, english) => {
    const faults = faultsOf({
      'texts.ts': `${above}\nexport const HOME = ${spanish};\n`,
      'texts.en.ts': `${twinAbove}\nexport const HOME: TwinOf<typeof Spanish.HOME> = ${english};\n`,
    });

    expect(faults).toEqual([expect.stringContaining('lacks the key «b»')]);
  });

  it('is read by its parameter where a function of the file has the same name', () => {
    const above = "const days = (n) => (n === 1 ? 'día' : 'días');\n";
    const faults = faultsOf({
      'texts.ts': `${above}export const HOME = (days) => ({ a: days });\n`,
      'texts.en.ts': `const days = (n, all) => n + all;
        export const HOME: TwinOf<typeof Spanish.HOME> = (days) => ({ a: days });\n`,
    });

    expect(faults).toEqual([]);
  });
});

describe('a value that a twin takes from its Spanish file', () => {
  const HOME = [
    'const counted = (n: number) => `${n} fotos`;',
    'const ofScreen = (n: number) => counted(n);',
    "const LABELS = { a: 'Sin fecha' };",
    'export const HOME = {',
    "  title: 'Sin revisar',",
    "  card: { text: 'Nada', codes: ['a'] satisfies (keyof typeof LABELS)[] },",
    '  photos: (n: number) => ofScreen(n),',
    "  day: (date: Date) => date.toLocaleDateString('es'),",
    '};',
  ].join('\n');
  const ENGLISH = [
    "import { HOME as OURS } from './texts.ts';",
    'const short = (text: string) => text.trim();',
    'const ENGLISH = {',
    "  title: 'Not reviewed',",
    "  card: { text: 'Nothing', codes: ['a'] },",
    '  photos: (n) => `${n} photos`,',
    '  day: (date) => date.toString(),',
    '};',
  ].join('\n');

  // The faults of a twin that writes `home` on its line 10.
  const faultsOfHome = (home: string): readonly string[] =>
    faultsOf({
      'texts.ts': HOME,
      'texts.en.ts': `${TYPES}${ENGLISH}\nexport const HOME: TwinOf<typeof Spanish.HOME> = ${home};\n`,
    });

  it.each([
    ['OURS', 'the Spanish text «Sin revisar»'],
    ["{ ...OURS, title: 'Not reviewed' }", 'the Spanish text «Nada»'],
    ["{ title: 'Not reviewed', ...OURS }", 'the Spanish text «Sin revisar»'],
    ['{ ...ENGLISH, title: OURS.title.trim() }', 'the Spanish text «Sin revisar»'],
    ['{ ...ENGLISH, title: short(OURS.title) }', 'the Spanish text «Sin revisar»'],
    ['{ ...ENGLISH, card: OURS.card }', 'the Spanish text «Nada»'],
    ['{ ...ENGLISH, card: { ...OURS.card } }', 'the Spanish text «Nada»'],
    ['{ ...ENGLISH, photos: OURS.photos }', 'the Spanish text «… fotos»'],
    ['{ ...ENGLISH, photos: (n) => OURS.photos(n) }', 'the Spanish text «… fotos»'],
    ['{ ...ENGLISH, day: OURS.day }', 'the locale «es»'],
  ])('is a fault when it holds Spanish: %s', (home, taken) => {
    expect(faultsOfHome(home)).toEqual([
      `texts.en.ts:10 the twin takes ${taken} from its Spanish file; write it in English`,
    ]);
  });

  it.each([
    ['{ ...ENGLISH, card: { ...ENGLISH.card, codes: OURS.card.codes } }'],
    ["{ ...ENGLISH, card: { ...OURS.card, 'text': 'Nothing' } }"],
    ['{ ...OURS, ...ENGLISH }'],
    ["{ ...ENGLISH, title: OURS.title === 'a' ? 'One' : 'Two' }"],
  ])('is no fault without Spanish: %s', (home) => {
    expect(faultsOfHome(home)).toEqual([]);
  });

  it.each([
    ["export { HOME } from './texts.ts';", 1],
    ["export { AWAY as HOME } from './texts.ts';", 0],
    ["import { HOME } from './texts.ts';\nexport { HOME };", 1],
    ["import * as Ours from './texts.ts';\nexport { Ours };", 1],
    ["import * as Ours from './texts';\nconst home = Ours.HOME;", 1],
    ["import * as Ours from './texts.ts';\nconst home = { ...Ours.HOME };", 1],
    ["import * as Ours from './texts.ts';\nconst away = Ours.AWAY;", 0],
    ["import * as Ours from './texts.ts';\nconst away = Ours.AWAY.trim();", 0],
    // The pair of the other file shows its English there.
    ["import { HOME } from '../work/texts.ts';\nexport { HOME };", 0],
    ["export { HOME } from '../work/texts.ts';", 0],
  ])('is found through each form of import: «%s» gives %i faults', (english, count) => {
    const faults = faultsOf({
      'texts.ts': "export const HOME = 'Sin revisar';\nexport const AWAY = 'a';\n",
      'texts.en.ts': `${english}\n`,
    });

    expect(faults.filter((fault) => fault.includes('the twin takes'))).toHaveLength(count);
  });

  it('is no fault when the Spanish file takes it from another text file', () => {
    const files = {
      'texts.ts': "export { HOME } from '../work/texts.ts';\n",
      'texts.en.ts': "export { HOME } from './texts.ts';\n",
    };

    expect(faultsOf(files)).toEqual([]);
  });
});

describe('Spanish outside a Spanish text file', () => {
  it.each([
    ["const label = 'Cámara';", 'Cámara'],
    ["const label = 'Cerrar';", 'Cerrar'],
    ['const label = `Cerrar`;', 'Cerrar'],
    ["const label = 'Sin fotos';", 'Sin fotos'],
    ['const label = `${day} y ${hour}`;', '… y …'],
    ['const label = `${count} fotos de «${name}»`;', '… fotos de «…»'],
    ['const view = <p title="Ayuda para ti">Help</p>;', 'Ayuda para ti'],
    ['const view = <p>Tu registro</p>;', 'Tu registro'],
    ["const placeholder = 'opcional';", 'opcional'],
    ["const MONTHS = ['ene', 'feb'];", 'ene'],
    ["const MONTHS = ['abr', 'may'];", 'abr'],
    ["const MONTHS = ['nov', 'dic'];", 'dic'],
    ["const label = 'Inicio';", 'Inicio'],
    ['const label = `${count} en ${place}`;', '… en …'],
    ['const label = `${name} se ${act}`;', '… se …'],
  ])('is a fault: %s', (source, text) => {
    expect(faultsOf({ 'Home.tsx': source })).toEqual([
      `Home.tsx:1 the Spanish text «${text}» stands outside a Spanish text file`,
    ]);
  });

  it.each(['á', 'é', 'í', 'ó', 'ú', 'ñ', '¿', '¡', '«', '»', 'Á', 'Ñ'])(
    'is a fault by the mark «%s» alone',
    (mark) => {
      expect(faultsOf({ 'Home.tsx': `const label = 'Ab${mark}';` })).toHaveLength(1);
    },
  );

  it.each([
    ['Home.tsx', '// Dice «Cerrar».\n/** La cámara. */\nconst view = <p>{/* Aquí */}Close</p>;'],
    ['Home.tsx', "const route = '#/lotes'; const language = 'en'; const axis = 'y';"],
    ['Home.tsx', "const HANDLES = ['ne', 'se'];"],
    ['Home.tsx', "const label = 'De-identified copy of the final year'; const key = 'escape';"],
    ['Home.tsx', "const LANGUAGES = ['Español', 'English'];"],
    ['Home.tsx', "const row = 'row-de'; const locales: readonly ('es' | 'es-EC')[] = [];"],
    ['Home.test.tsx', "const label = 'Cámara';"],
    ['testing/founding.ts', "const label = 'Cámara';"],
    ['Home.stories.tsx', "const label = 'Cámara';"],
    ['founding.fixtures.ts', "const label = 'Cámara';"],
  ])('is no fault in %s: %s', (name, source) => {
    expect(faultsOf({ [name]: source })).toEqual([]);
  });

  it('is named at the line of its words', () => {
    expect(faultsOf({ 'Home.tsx': 'const view = <p>\n  Tu\n  registro\n  nuevo\n</p>;' })).toEqual([
      'Home.tsx:2 the Spanish text «Tu registro nuevo» stands outside a Spanish text file',
    ]);
  });

  it('is a fault in a twin', () => {
    expect(faultsOfPair("'Cerrar'", "'Cerrar'")).toEqual([
      'texts.en.ts:2 the Spanish text «Cerrar» stands outside a Spanish text file',
    ]);
  });
});

describe('the texts of the main process', () => {
  it('need no twin, because one file holds both languages', () => {
    const sources = new Map([
      ['src/main/texts.ts', "export const MAIN_TEXTS = { Spanish: 'Abrir', English: 'Open' };\n"],
    ]);

    expect(textFaults(sources, { twins: [], loose: [] })).toEqual([]);
  });

  it('are the only ones of the main process that the check excuses', () => {
    const sources = new Map([['src/main/tray.ts', "export const OPEN = 'Abrir la cámara';\n"]]);

    expect(textFaults(sources, { twins: [], loose: [] })).toEqual([
      expect.objectContaining({ file: 'src/main/tray.ts' }),
    ]);
  });
});

describe('a fixed Spanish locale', () => {
  it.each(['es', 'es-EC', 'es-ES'])('is a fault in a component: %s', (locale) => {
    expect(faultsOf({ 'Home.tsx': `const day = date.toLocaleDateString('${locale}');` })).toEqual([
      `Home.tsx:1 the locale «${locale}» is fixed; write «pageLocale('${locale}')»`,
    ]);
  });

  it('is no fault in a Spanish text file, nor where language.ts turns it into the page’s', () => {
    const files = {
      'texts.ts': "export const HOME = new Intl.ListFormat('es').format(['a']);\n",
      'Home.tsx': "const day = date.toLocaleDateString(pageLocale('es-EC'));",
    };

    expect(faultsOf(files, { twins: [`${SCREEN}/texts.ts`] })).toEqual([]);
  });

  it('is no fault in language.ts, which names the locales that a call may ask for', () => {
    const file = new Map([['src/renderer/language.ts', "const LOCALES = ['es', 'es-EC'];"]]);

    expect(textFaults(file, { twins: [], loose: [] })).toEqual([]);
  });

  it('waits, like a Spanish text, while the list names its file', () => {
    const files = { 'Home.tsx': "const day = date.toLocaleDateString('es', { label: 'Día' });" };

    expect(faultsOf(files, { loose: [`${SCREEN}/Home.tsx`] })).toEqual([]);
    expect(faultsOf(files, { twins: [`${SCREEN}/Home.tsx`] })).toHaveLength(2);
  });
});

describe('exportedTexts', () => {
  it.each([
    "export default 'Inicio';",
    'export default function home() {}',
    "export * from './texts.ts';",
    'export const { HOME } = TEXTS;',
  ])('refuses a text without a name of its own: %s', (source) => {
    const file = parse('texts.ts', `\n${source}`);

    expect(() => exportedTexts(file)).toThrow('texts.ts:2 exports a text without a name');
  });
});
