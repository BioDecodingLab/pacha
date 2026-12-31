/**
 * Where a twin differs from its Spanish text file: in an export, in a key of an object, in a
 * parameter, or in a value that one of the two texts shows and the other leaves out (ADR-0046).
 *
 * The compiler refuses a twin of another type, through `TwinOf`. It accepts an object that lacks
 * a key when the type says any text, a function that ignores a parameter, and an English text
 * that says «3 sequences» where the Spanish one says «3 de 12 secuencias». This file therefore
 * compares the texts themselves.
 */

import ts from 'typescript';

import {
  declarationsOf,
  type ExportedText,
  exportedTexts,
  lineOf,
  type TextDeclaration,
} from './text-files.ts';
import {
  boundNames,
  isTextFunction,
  type TextFunction,
  type TextValue,
  type TextValues,
  usesOf,
  type ValueUse,
} from './text-values.ts';

/** One place of the window that the check of the texts refuses. */
export interface TextFault {
  /** The path of the file, relative to `window/`. */
  readonly file: string;
  /** The line, counted from 1. */
  readonly line: number;
  /** What is wrong and, where the reader could not guess it, what to write. */
  readonly problem: string;
}

/**
 * Words a fault at the line of a node.
 *
 * @param node - The place in a tree that `parse` made.
 * @param problem - What is wrong there.
 * @returns The fault.
 */
export function faultAt(node: ts.Node, problem: string): TextFault {
  return { file: node.getSourceFile().fileName, line: lineOf(node), problem };
}

/** A text of one of the two files, or a part of it. */
export interface TextPart {
  readonly node: ts.Node;
  /** The names that stand for a value of the text at this place. */
  readonly values: TextValues;
  /** The constants and functions of the file, which a text may use by their names. */
  readonly declared: ReadonlyMap<string, TextDeclaration>;
}

/** The same part in both files. */
interface PartPair {
  /** The path of the text for a message, such as `WORK.title`. */
  readonly name: string;
  readonly spanish: TextPart;
  readonly twin: TextPart;
  /** The values that the twin leaves out on purpose, by an underscore. */
  readonly setAside: readonly string[];
}

/**
 * Compares a text file with its twin.
 *
 * @param spanish - The tree of the Spanish text file.
 * @param twin - The tree of its English twin.
 * @returns The differences, each at the line of the twin where someone mends it.
 */
export function twinDifferences(spanish: ts.SourceFile, twin: ts.SourceFile): readonly TextFault[] {
  const spanishTexts = new Map(exportedTexts(spanish).map((text) => [text.name, text]));
  const twinTexts = new Map(exportedTexts(twin).map((text) => [text.name, text]));
  const missing = [...spanishTexts.keys()]
    .filter((name) => !twinTexts.has(name))
    .map((name) => faultAt(twin, `the twin lacks the export «${name}»`));
  const compared = [...twinTexts.values()].flatMap((text) => {
    const pair = spanishTexts.get(text.name);
    if (pair === undefined) {
      return [faultAt(text.node, `the Spanish file has no export «${text.name}»`)];
    }
    // A text that another file declares is compared there, if that file is a text file.
    if (pair.declaration === undefined || text.declaration === undefined) {
      return [];
    }
    return [
      ...typeFaults(text, text.declaration),
      ...differencesOf({
        name: text.name,
        spanish: wholeText(pair.declaration, declarationsOf(spanish)),
        twin: wholeText(text.declaration, declarationsOf(twin)),
        setAside: [],
      }),
    ];
  });
  return [...missing, ...compared];
}

function wholeText(
  declaration: TextDeclaration,
  declared: ReadonlyMap<string, TextDeclaration>,
): TextPart {
  return { node: declaration, values: new Map(), declared };
}

// Without this type, tsc would accept a twin whose function takes a number where the component
// hands it a text, and the page would show the fault only in English.
function typeFaults(text: ExportedText, declaration: TextDeclaration): readonly TextFault[] {
  if (ts.isVariableDeclaration(declaration)) {
    const given = declaration.initializer;
    const types = [
      declaration.type,
      given !== undefined && ts.isSatisfiesExpression(given) ? given.type : undefined,
    ];
    if (types.some((type) => type !== undefined && isTwinType(type, text.name))) {
      return [];
    }
  }
  return [
    faultAt(
      declaration,
      `«${text.name}» does not take the type of its Spanish text; write ` +
        `«export const ${text.name}: TwinOf<typeof Spanish.${text.name}> = …»`,
    ),
  ];
}

function isTwinType(type: ts.TypeNode, name: string): boolean {
  if (!ts.isTypeReferenceNode(type) || type.typeName.getText() !== 'TwinOf') {
    return false;
  }
  const spanish = type.typeArguments?.[0];
  return (
    spanish !== undefined &&
    ts.isTypeQueryNode(spanish) &&
    ts.isQualifiedName(spanish.exprName) &&
    spanish.exprName.right.text === name
  );
}

function differencesOf(pair: PartPair): readonly TextFault[] {
  const spanish = textAt(pair.spanish);
  const twin = textAt(pair.twin);
  const at: PartPair = {
    ...pair,
    spanish: { ...pair.spanish, node: spanish },
    twin: { ...pair.twin, node: twin },
  };
  if (ts.isObjectLiteralExpression(spanish) && ts.isObjectLiteralExpression(twin)) {
    return keyDifferences(at, spanish, twin);
  }
  if (ts.isArrayLiteralExpression(spanish) && ts.isArrayLiteralExpression(twin)) {
    return entryDifferences(at, spanish, twin);
  }
  if (isTextFunction(spanish) && isTextFunction(twin)) {
    return functionDifferences(at, spanish, twin);
  }
  return valueDifferences(at);
}

/**
 * Finds the text behind a type, a pair of parentheses or a name that the file declares.
 *
 * @param part - The place where the text stands.
 * @returns The expression or the function that gives the text.
 */
export function textAt({ node, values, declared }: TextPart): ts.Node {
  const seen = new Set<ts.Node>();
  let text = node;
  while (!seen.has(text)) {
    seen.add(text);
    if (
      ts.isAsExpression(text) ||
      ts.isSatisfiesExpression(text) ||
      ts.isParenthesizedExpression(text)
    ) {
      text = text.expression;
    } else if (ts.isVariableDeclaration(text)) {
      text = text.initializer ?? text;
    } else if (ts.isIdentifier(text) && !values.has(text.text)) {
      text = declared.get(text.text) ?? text;
    }
  }
  return text;
}

function keyDifferences(
  pair: PartPair,
  spanish: ts.ObjectLiteralExpression,
  twin: ts.ObjectLiteralExpression,
): readonly TextFault[] {
  const ours = entriesOf(spanish.properties, pair.spanish);
  const theirs = entriesOf(twin.properties, pair.twin);
  // An object that spreads a value of another file may hold any key, so only tsc can tell which
  // keys the pair lacks.
  const lacking = theirs.isOpen
    ? []
    : [...ours.entries.keys()].filter((key) => !theirs.entries.has(key));
  const added = ours.isOpen ? [] : [...theirs.entries].filter(([key]) => !ours.entries.has(key));
  return [
    ...lacking.map((key) => faultAt(twin, `«${pair.name}» lacks the key «${key}»`)),
    ...added.map(([key, node]) =>
      faultAt(node, `«${pair.name}» has the key «${key}», which the Spanish text lacks`),
    ),
    ...[...ours.entries].flatMap(([key, node]) => {
      const match = theirs.entries.get(key);
      return match === undefined ? [] : differencesOf(partOf(pair, `.${key}`, node, match));
    }),
  ];
}

/** The keys of an object of texts. */
export interface ObjectEntries {
  /** The text at each key. */
  readonly entries: ReadonlyMap<string, ts.Node>;
  /** Whether the object spreads a value whose keys the file does not show. */
  readonly isOpen: boolean;
}

/**
 * Reads the keys that an object writes itself or spreads from a value of its file.
 *
 * @param properties - The properties of the object, or some that stand together in it.
 * @param part - The text that holds the object.
 * @returns The keys, where a later property replaces an earlier one with the same key.
 */
export function entriesOf(
  properties: readonly ts.ObjectLiteralElementLike[],
  part: TextPart,
): ObjectEntries {
  const entries = new Map<string, ts.Node>();
  let isOpen = false;
  for (const property of properties) {
    if (ts.isSpreadAssignment(property)) {
      const spread = textAt({ ...part, node: property.expression });
      const inner = ts.isObjectLiteralExpression(spread)
        ? entriesOf(spread.properties, part)
        : undefined;
      inner?.entries.forEach((node, key) => entries.set(key, node));
      isOpen ||= inner?.isOpen ?? true;
    } else {
      const { name } = property;
      const key = ts.isStringLiteralLike(name) ? name.text : name.getText();
      const isPlain = ts.isPropertyAssignment(property);
      const isShorthand = ts.isShorthandPropertyAssignment(property);
      entries.set(key, isPlain ? property.initializer : isShorthand ? name : property);
    }
  }
  return { entries, isOpen };
}

function entryDifferences(
  pair: PartPair,
  spanish: ts.ArrayLiteralExpression,
  twin: ts.ArrayLiteralExpression,
): readonly TextFault[] {
  // A list that spreads another has no fixed length, so only its values can be compared.
  if ([...spanish.elements, ...twin.elements].some((element) => ts.isSpreadElement(element))) {
    return valueDifferences(pair);
  }
  if (spanish.elements.length !== twin.elements.length) {
    const [ours, theirs] = [spanish.elements.length.toString(), twin.elements.length.toString()];
    return [
      faultAt(
        twin,
        `the length of «${pair.name}» is ${theirs}, and that of the Spanish text is ${ours}`,
      ),
    ];
  }
  return spanish.elements.flatMap((node, index) => {
    const match = twin.elements[index];
    return match === undefined
      ? []
      : differencesOf(partOf(pair, `[${index.toString()}]`, node, match));
  });
}

function partOf(pair: PartPair, step: string, spanish: ts.Node, twin: ts.Node): PartPair {
  return {
    ...pair,
    name: `${pair.name}${step}`,
    spanish: { ...pair.spanish, node: spanish },
    twin: { ...pair.twin, node: twin },
  };
}

function functionDifferences(
  pair: PartPair,
  spanish: TextFunction,
  twin: TextFunction,
): readonly TextFault[] {
  const spanishValues = new Map(pair.spanish.values);
  const twinValues = new Map(pair.twin.values);
  const setAside = [...pair.setAside];
  spanish.parameters.forEach((ours, index) => {
    const received: TextValue = { paths: [valueName(ours)], exact: true };
    boundNames(ours.name, received).forEach(([name, value]) => spanishValues.set(name, value));
    const theirs = twin.parameters[index];
    if (theirs === undefined) {
      // The missing parameter is a fault of its own, so its value is not reported again.
      setAside.push(...received.paths);
      return;
    }
    boundNames(theirs.name, received).forEach(([name, value]) => {
      twinValues.set(name, value);
      setAside.push(...(name.startsWith('_') ? value.paths : []));
    });
  });
  return [
    ...parameterDifferences(pair.name, spanish, twin),
    ...differencesOf({
      name: pair.name,
      spanish: { ...pair.spanish, node: resultOf(spanish), values: spanishValues },
      twin: { ...pair.twin, node: resultOf(twin), values: twinValues },
      setAside,
    }),
  ];
}

// Both files call a value by its Spanish name. A pattern such as «{ done, total }» names only the
// fields of its value.
function valueName(parameter: ts.ParameterDeclaration): string {
  return ts.isIdentifier(parameter.name) ? parameter.name.text : '';
}

function parameterDifferences(
  name: string,
  spanish: TextFunction,
  twin: TextFunction,
): readonly TextFault[] {
  const lacking = spanish.parameters
    .slice(twin.parameters.length)
    .map((ours) => faultAt(twin, `«${name}» lacks the parameter «${ours.name.getText()}»`));
  const others = twin.parameters.flatMap((theirs, index) => {
    const ours = spanish.parameters[index];
    if (ours === undefined) {
      const added = theirs.name.getText();
      return [faultAt(theirs, `«${name}» has the parameter «${added}», which the Spanish lacks`)];
    }
    const [spanishName, twinName] = [valueName(ours), valueName(theirs)];
    // A twin may take a value apart where the Spanish text names it whole, and the other way.
    const isComparable = spanishName !== '' && twinName !== '';
    return isComparable && twinName !== spanishName && twinName !== `_${spanishName}`
      ? [faultAt(theirs, `«${name}» calls the parameter «${spanishName}» «${twinName}»`)]
      : [];
  });
  return [...lacking, ...others];
}

// What a function gives, when its body does nothing else, so that an object that it returns is
// compared key by key.
function resultOf({ body }: TextFunction): ts.Node {
  const first = body !== undefined && ts.isBlock(body) ? body.statements[0] : undefined;
  const result = first !== undefined && ts.isReturnStatement(first) ? first.expression : undefined;
  return result ?? body ?? ts.factory.createBlock([]);
}

function valueDifferences({ name, spanish, twin, setAside }: PartPair): readonly TextFault[] {
  const ours = usesOf(spanish.node, spanish.values, spanish.declared);
  const theirs = usesOf(twin.node, twin.values, twin.declared);
  const [oursShown, theirsShown] = [shownOf(ours), shownOf(theirs)];
  // A value that the Spanish text shows must reach the English words, while one that it only
  // tests, such as a count that chooses the plural, may serve the twin in any way.
  const lost = oursShown.filter((use) => !isUsed(use, theirsShown));
  const ignored = ours.filter((use) => !isUsed(use, theirs));
  const leftOut = [...lost, ...ignored].filter(
    ({ path }) => !setAside.some((each) => path === each || path.startsWith(`${each}.`)),
  );
  const added = theirsShown.filter((use) => !isUsed(use, ours));
  return [
    ...valueNames(leftOut).map((value) =>
      faultAt(
        twin.node,
        `«${name}» leaves out «${value}», which the Spanish text uses; show it, or start its ` +
          'name with an underscore when only Spanish grammar needs it',
      ),
    ),
    ...valueNames(added).map((value) =>
      faultAt(twin.node, `«${name}» shows «${value}», which the Spanish text leaves out`),
    ),
  ];
}

function shownOf(uses: readonly ValueUse[]): readonly ValueUse[] {
  return uses.filter((use) => use.shows);
}

// A field of a parameter without a name, such as «total» of «{ done, total }», starts its path
// with the dot that joins it.
function valueNames(uses: readonly ValueUse[]): readonly string[] {
  return [...new Set(uses.map((use) => use.path.replace(/^\./, '')))];
}

// A text that shows a whole value shows its fields too, since another file may write them.
function isUsed({ path }: ValueUse, uses: readonly ValueUse[]): boolean {
  return uses.some(
    (use) =>
      use.path === path || use.path.startsWith(`${path}.`) || path.startsWith(`${use.path}.`),
  );
}
