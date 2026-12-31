/**
 * The Spanish that a twin takes over from its own Spanish file.
 *
 * A twin may take from there a value that has no language, such as a list of codes. A text that
 * it takes would stay in Spanish on an English page, and the compiler sees no fault in it, since
 * the type of the twin accepts any text (ADR-0046).
 */

import { posix } from 'node:path';

import ts from 'typescript';

import { spanishIn, type SpanishPlace } from './loose-texts.ts';
import { declarationsOf, exportedTexts, type TextDeclaration, textFileOf } from './text-files.ts';
import { isCalled, partsOf, type TextValue, usesOf, type ValueUse } from './text-values.ts';
import { entriesOf, faultAt, textAt, type TextFault } from './twin-differences.ts';

type Declarations = ReadonlyMap<string, TextDeclaration>;

/** The constants and functions that each file of a pair declares. */
interface PairDeclarations {
  readonly spanish: Declarations;
  readonly twin: Declarations;
}

/** What a twin takes from its Spanish file at one place. */
interface Taking {
  /** Where the twin takes it, for a message that names its line. */
  readonly node: ts.Node;
  /** The way to it: the export and then the keys, or nothing for the whole file. */
  readonly steps: readonly string[];
}

/**
 * Finds the places where a twin takes Spanish from its own Spanish file.
 *
 * @param spanish - The tree of the Spanish text file.
 * @param twin - The tree of its English twin.
 * @returns One fault per place, which quotes the first Spanish that the place takes.
 */
export function spanishTaken(spanish: ts.SourceFile, twin: ts.SourceFile): readonly TextFault[] {
  const files = { spanish: declarationsOf(spanish), twin: declarationsOf(twin) };
  const exported = new Map(
    exportedTexts(spanish).flatMap(({ name, declaration }) =>
      // A text that another file declares shows its English there, through the pair of that file.
      declaration === undefined ? [] : [[name, declaration] as const],
    ),
  );
  return takingsOf(twin).flatMap((taking) => {
    const [first] = partsTaken(taking, exported, files).flatMap((part) =>
      spanishBehind(part, files.spanish),
    );
    return first === undefined
      ? []
      : [
          faultAt(
            taking.node,
            `the twin takes ${first.named} from its Spanish file; write it in English`,
          ),
        ];
  });
}

function takingsOf(twin: ts.SourceFile): readonly Taking[] {
  const imported = new Map<string, TextValue>();
  const handedOn: Taking[] = [];
  const others: ts.Statement[] = [];
  for (const statement of twin.statements) {
    if (ts.isImportDeclaration(statement)) {
      namesFrom(statement, twin).forEach(([name, path]) =>
        imported.set(name, { paths: [path], exact: true }),
      );
    } else if (ts.isExportDeclaration(statement) && statement.moduleSpecifier !== undefined) {
      handedOn.push(...exportsFrom(statement, twin));
    } else {
      others.push(statement);
    }
  }
  // Without the functions of the twin, each use stands where the twin names the Spanish file, and
  // not inside a function that it hands the text to.
  const uses = others.flatMap((statement) => usesOf(statement, imported, new Map()));
  return [...handedOn, ...uses.filter((use) => use.shows).map(takingBy)];
}

// The names that an import binds, each with the path of what it stands for. The path of the whole
// file, as in «import * as Spanish», is empty.
function namesFrom(
  { importClause, moduleSpecifier }: ts.ImportDeclaration,
  twin: ts.SourceFile,
): readonly (readonly [string, string])[] {
  const bindings = importClause?.namedBindings;
  if (bindings === undefined || !isOwnSpanishFile(moduleSpecifier, twin)) {
    return [];
  }
  return ts.isNamespaceImport(bindings)
    ? [[bindings.name.text, '']]
    : bindings.elements.map(({ name, propertyName }) => [name.text, (propertyName ?? name).text]);
}

// The texts of «export { … } from './texts.ts'», which the twin hands on without binding a name.
function exportsFrom(list: ts.ExportDeclaration, twin: ts.SourceFile): readonly Taking[] {
  const { exportClause, moduleSpecifier } = list;
  return exportClause !== undefined &&
    ts.isNamedExports(exportClause) &&
    isOwnSpanishFile(moduleSpecifier, twin)
    ? exportClause.elements.map((element) => ({
        node: element,
        steps: [(element.propertyName ?? element.name).text],
      }))
    : [];
}

function isOwnSpanishFile(module: ts.Expression | undefined, twin: ts.SourceFile): boolean {
  if (module === undefined || !ts.isStringLiteral(module)) {
    return false;
  }
  // An import may leave out the ending of the file, as the plugin of the twins allows.
  const named = module.text.replace(/\.ts$/, '');
  return `${posix.join(posix.dirname(twin.fileName), named)}.ts` === textFileOf(twin.fileName);
}

// The use of «OURS.photos(3)» has the path of «OURS», because a call may also run a method of a
// text, such as «trim». The name of the function is the last step here, so that the check reads
// that function and not the rest of the object.
function takingBy({ path, node }: ValueUse): Taking {
  const steps = path.split('.').filter((step) => step !== '');
  const called = ts.isPropertyAccessExpression(node) && isCalled(node) ? [node.name.text] : [];
  return { node, steps: [...steps, ...called] };
}

// The parts of the Spanish file that a place takes.
function partsTaken(
  { node, steps }: Taking,
  exported: Declarations,
  files: PairDeclarations,
): readonly ts.Node[] {
  const [name, ...keys] = steps;
  if (name === undefined) {
    return [...exported.values()];
  }
  const text = exported.get(name);
  if (text === undefined) {
    return [];
  }
  const part = partAt(text, keys, files.spanish);
  return ts.isSpreadAssignment(node.parent) ? entriesKept(part, node.parent, files) : [part];
}

// An object that spreads a value, as «{ ...OURS, title: 'Home' }» does, takes only the keys that
// it does not write itself after the spread.
function entriesKept(
  part: ts.Node,
  spread: ts.SpreadAssignment,
  { spanish, twin }: PairDeclarations,
): readonly ts.Node[] {
  const entries = entriesAt(part, spanish);
  if (entries === undefined) {
    return [part];
  }
  const { properties } = spread.parent;
  const later = properties.slice(properties.indexOf(spread) + 1);
  const replaced = entriesOf(later, { node: spread, values: new Map(), declared: twin }).entries;
  return [...entries].filter(([key]) => !replaced.has(key)).map(([, entry]) => entry);
}

// Follows the keys as far as the file shows them. A value whose key it hides counts whole, so that
// the check names a place too many rather than none.
function partAt(text: ts.Node, keys: readonly string[], declared: Declarations): ts.Node {
  const [key, ...others] = keys;
  const entry = key === undefined ? undefined : entriesAt(text, declared)?.get(key);
  return entry === undefined ? text : partAt(entry, others, declared);
}

function entriesAt(
  node: ts.Node,
  declared: Declarations,
): ReadonlyMap<string, ts.Node> | undefined {
  const part = { node, values: new Map(), declared };
  const text = textAt(part);
  return ts.isObjectLiteralExpression(text) ? entriesOf(text.properties, part).entries : undefined;
}

// The Spanish in a part and in each constant and function of the file that the part names.
function spanishBehind(part: ts.Node, declared: Declarations): readonly SpanishPlace[] {
  const behind = new Set([part]);
  const read = (node: ts.Node): void => {
    // A list of codes may take its type from the names of the codes, which the twin leaves alone.
    if (ts.isTypeNode(node)) {
      return;
    }
    const named = ts.isIdentifier(node) ? declared.get(node.text) : undefined;
    if (named !== undefined && !behind.has(named)) {
      behind.add(named);
      read(named);
    }
    partsOf(node).forEach(read);
  };
  read(part);
  return [...behind].flatMap(spanishIn);
}
