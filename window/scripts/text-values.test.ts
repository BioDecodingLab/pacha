/** What the check of the twins reads in a text: which values it shows, and which it only tests. */

import ts from 'typescript';
import { describe, expect, it } from 'vitest';

import { declarationsOf, parse } from './text-files.ts';
import { boundNames, isTextFunction, usesOf } from './text-values.ts';

/**
 * The uses in a function, one after the other: `n` where the text shows the value, `n?` where it
 * only tests it. A field of a parameter without a name, as in `{ done }`, reads `it.done`.
 */
function usesIn(text: string, helpers = ''): readonly string[] {
  const declared = declarationsOf(parse('texts.ts', `${helpers}\nconst TEXT = ${text};`));
  const declaration = declared.get('TEXT');
  const written =
    declaration !== undefined && ts.isVariableDeclaration(declaration)
      ? declaration.initializer
      : undefined;
  if (written === undefined || !isTextFunction(written)) {
    throw new Error(`«${text}» is no function`);
  }
  const values = new Map(
    written.parameters.flatMap(({ name }) =>
      boundNames(name, { paths: [ts.isIdentifier(name) ? name.text : 'it'], exact: true }),
    ),
  );
  return usesOf(written.body, values, declared).map(({ path, shows }) =>
    shows ? path : `${path}?`,
  );
}

describe('usesOf', () => {
  it.each([
    ['(n) => `${n} fotos`', ['n']],
    ['function (n) { return n; }', ['n']],
    ['(run) => run.done + run.total', ['run.done', 'run.total']],
    ["(run) => run['done']", ['run.done']],
    ['(names) => names[0]', ['names.0']],
    ['(run) => (run).done', ['run.done']],
    ['(run) => run!.done', ['run.done']],
    ['(run) => DAY.format(run.done)', ['run.done']],
    ['(n) => `${-n}`', ['n']],
    ["(n) => String(n).padStart(2, '0')", ['n']],
    ['(rows, unit) => rows.map((row) => `${row} ${unit}`)', ['rows', 'unit']],
    ["(day) => day.toLocaleString('es')", ['day']],
    ['(day) => DAY.format(day)', ['day']],
    ['({ done, total: all }) => `${done} de ${all}`', ['it.done', 'it.total']],
    ['([first, , third]) => first + third', ['it.0', 'it.2']],
    ['({ done, ...rest }) => rest.total', ['it.total']],
    ['(run) => run.units.done', ['run.units.done']],
    ['(run) => { const { done } = run; return `${done}`; }', ['run.done']],
    ['(n) => { const next = n + 1; return `${next}`; }', ['n']],
    ['(a, b) => { const all = a + b, half = all / 2; return `${half}`; }', ['a', 'b']],
    ['(key, n) => ({ [key]: n })', ['key', 'n']],
    ['(a, b) => a || b', ['a', 'b']],
  ])('finds the values that a text shows: %s', (text, uses) => {
    expect(usesIn(text)).toEqual(uses);
  });

  it.each([
    ["(n) => (n ? 'una' : 'varias')", ['n?']],
    ["(n) => (n % 10 === 1 ? 'una' : 'varias')", ['n?']],
    ["(n) => (isOne(n) ? 'una' : 'varias')", ['n?']],
    ['(done, total) => ({ isDone: done === total })', ['done?', 'total?']],
    ['(n) => ({ isOne: n === 1 })', ['n?']],
    ['(n) => ({ isMany: n !== 1 })', ['n?']],
    ['(n) => ({ isMany: n > 1 })', ['n?']],
    ['(n) => ({ isMany: n >= 2 })', ['n?']],
    ['(n) => ({ isOne: n < 2 })', ['n?']],
    ['(n) => ({ isOne: n <= 1 })', ['n?']],
    ['(n) => ({ isNone: !n })', ['n?']],
    ["(n) => [n && 'Quedan fotos']", ['n?']],
    ['(n) => [n && `Quedan ${n}`]', ['n?', 'n']],
    ["(n) => { if (n) { return 'una'; } return 'varias'; }", ['n?']],
    ["(n) => { switch (n) { case 1: return 'una'; default: return 'varias'; } }", ['n?']],
    ["(n, one) => { switch (n) { case one: return 'una'; } }", ['n?', 'one?']],
    ["(n) => { const next = n + 1; return next > 1 ? 'varias' : 'una'; }", ['n?']],
    ["(n) => { const word = n > 1 ? 'varias' : 'una'; return word; }", ['n?']],
    ['(run, key) => { const found = run[key]; return found; }', ['key?', 'run']],
    ['(code) => WORDS[code]', ['code?']],
    ['(run, key) => run[key]', ['run', 'key?']],
    ['(code) => WORDS.get(code)', ['code?']],
    ['(code) => ({ isKnown: WORDS.has(code) })', ['code?']],
    ['(code) => ({ isKnown: CODES.includes(code) })', ['code?']],
  ])('tells a value that only chooses the words: %s', (text, uses) => {
    expect(usesIn(text)).toEqual(uses);
  });

  it.each([
    ['another name', '(n) => names.map((n) => n)'],
    ['the parameter of a method', '(n) => ({ text(n) { return n; } })'],
    ['a field of another value', '(run) => NAMES.run'],
    ['a key', '(n) => ({ n: 1 })'],
    ['a type', '(n) => ROWS as Row<typeof n>'],
    ['a constant that nothing shows', "(run) => { const { done } = run; return 'Listo'; }"],
  ])('finds no use in %s', (_place, text) => {
    expect(usesIn(text)).toEqual([]);
  });

  it.each([
    ['(run) => run.done', '(run) => helper(run)', ['run.done']],
    ['(text, all) => text', '(n, all) => helper(n + 1, all)', ['n']],
    ['(...parts) => parts.join()', '(a, b) => helper(a, b)', ['a', 'b']],
    ['(first, ...rest) => rest.join()', '(a, b) => helper(a, b)', ['b']],
    ["(first) => 'uno'", '(rows) => helper(...rows)', ['rows']],
    ['(text) => text.length', '(a, b) => helper(a + b)', ['a', 'b']],
    ['(word) => word', "(n) => helper(n === 1 ? 'una' : 'varias')", ['n?']],
    ['(n) => (n > 9 ? helper(n - 10) : `${n}`)', '(n) => helper(n)', ['n?', 'n', 'n']],
    ['(n) => other(n), other = (n) => (n > 9 ? helper(n) : 0)', '(n) => helper(n)', ['n?', 'n']],
  ])('follows a helper of the file: %s, called by %s', (helper, text, uses) => {
    expect(usesIn(text, `const helper = ${helper};`)).toEqual(uses);
  });
});
