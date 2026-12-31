/**
 * Which of its parameters a text uses, and whether it shows them or only tests them.
 *
 * In `(done, total) => total === 0 ? 'nothing' : `${done} of ${total}``, the text shows both
 * values. In `(count) => count === 1 ? 'photo' : 'photos'`, it only tests the count to choose a
 * word. The check of the twins needs the difference: an English text that tests the count where
 * the Spanish one shows it has lost the number (ADR-0046).
 */

import ts from 'typescript';

import type { TextDeclaration } from './text-files.ts';

/** What a name stands for inside a text: the parameters, or their fields, that it carries. */
export interface TextValue {
  /** Each parameter or field, such as `unitsText#0` or `summary#0.total`. */
  readonly paths: readonly string[];
  /**
   * Whether the name is that value itself. A name that holds a sum of two values carries both,
   * and a field of such a name leads to neither.
   */
  readonly exact: boolean;
}

/** The names that stand for a value at one place of a text. */
export type TextValues = ReadonlyMap<string, TextValue>;

/** One use of a value. */
export interface ValueUse {
  /** The parameter or the field that the text uses. */
  readonly path: string;
  /** Whether the value reaches the words of the text; false when it only chooses among them. */
  readonly shows: boolean;
  /** The place that uses it, for a message that names its line. */
  readonly node: ts.Node;
}

/** What a constant or a parameter receives. */
interface ReceivedValue {
  readonly value: TextValue;
  /** The uses that only chose what the name receives, such as `count` in `count === 1`. */
  readonly tested: readonly ValueUse[];
}

/** A function whose body the check can read. */
export type TextFunction =
  ts.ArrowFunction | ts.FunctionExpression | ts.FunctionDeclaration | ts.MethodDeclaration;

// A comparison gives yes or no, so what it compares never reaches the words.
const COMPARISONS: ReadonlySet<ts.SyntaxKind> = new Set([
  ts.SyntaxKind.EqualsEqualsEqualsToken,
  ts.SyntaxKind.ExclamationEqualsEqualsToken,
  ts.SyntaxKind.LessThanToken,
  ts.SyntaxKind.LessThanEqualsToken,
  ts.SyntaxKind.GreaterThanToken,
  ts.SyntaxKind.GreaterThanEqualsToken,
]);
// These methods look a value up, so their argument chooses a word as a comparison does.
const LOOKUPS: ReadonlySet<string> = new Set(['get', 'has', 'includes']);

/**
 * Tells whether a node is a function whose body the check can read.
 *
 * @param node - Any node.
 * @returns Whether it is one.
 */
export function isTextFunction(node: ts.Node): node is TextFunction {
  return (
    ts.isArrowFunction(node) ||
    ts.isFunctionExpression(node) ||
    ts.isFunctionDeclaration(node) ||
    ts.isMethodDeclaration(node)
  );
}

/**
 * Gives the names that a parameter binds, each with the value that it stands for.
 *
 * @param name - The parameter's name or its pattern, such as `{ done, total }`.
 * @param value - What the parameter receives.
 * @returns One entry per name; a name of a pattern stands for that field of the value.
 */
export function boundNames(
  name: ts.BindingName,
  value: TextValue,
): readonly (readonly [string, TextValue])[] {
  if (ts.isIdentifier(name)) {
    return [[name.text, value]];
  }
  return name.elements.flatMap((element, index) => {
    if (ts.isOmittedExpression(element)) {
      return [];
    }
    // «...others» stands for every field that the pattern does not name.
    if (element.dotDotDotToken !== undefined) {
      return boundNames(element.name, value);
    }
    const key = element.propertyName ?? element.name;
    const field = ts.isArrayBindingPattern(name) ? index.toString() : key.getText();
    return boundNames(element.name, fieldOf(value, field));
  });
}

function fieldOf(value: TextValue, field: string): TextValue {
  return value.exact
    ? { exact: true, paths: value.paths.map((path) => `${path}.${field}`) }
    : value;
}

/**
 * Finds the uses of the values in a part of a text.
 *
 * @param part - The body of a function or an expression of it.
 * @param values - The names that stand for a value there.
 * @param declared - The constants and functions of the same file. A call of one of these
 *   functions uses a value only as that function does.
 * @returns The uses, one per place.
 */
export function usesOf(
  part: ts.Node,
  values: TextValues,
  declared: ReadonlyMap<string, TextDeclaration>,
): readonly ValueUse[] {
  return new UseReader(declared, []).read(part, values, true);
}

// The reader follows the helpers of the file, and `running` holds those that it is inside, so a
// helper that calls itself ends.
class UseReader {
  readonly #declared: ReadonlyMap<string, TextDeclaration>;
  readonly #running: readonly TextFunction[];

  constructor(declared: ReadonlyMap<string, TextDeclaration>, running: readonly TextFunction[]) {
    this.#declared = declared;
    this.#running = running;
  }

  read(node: ts.Node, values: TextValues, shows: boolean): readonly ValueUse[] {
    const value = valueOf(node, values);
    if (value !== undefined) {
      const uses = value.paths.map((path) => ({ path, shows, node }));
      return ts.isElementAccessExpression(node)
        ? [...uses, ...this.read(node.argumentExpression, values, false)]
        : uses;
    }
    if (ts.isTypeNode(node)) {
      return [];
    }
    if (ts.isCallExpression(node)) {
      return this.#readCall(node, values, shows);
    }
    if (isTextFunction(node)) {
      return node.body === undefined ? [] : this.read(node.body, without(values, node), shows);
    }
    if (ts.isBlock(node)) {
      return this.#readBlock(node, values, shows);
    }
    const tested = testedPartsOf(node);
    return partsOf(node).flatMap((part) =>
      this.read(part, values, shows && !tested.includes(part)),
    );
  }

  // A constant only hands its names to the statements after it, whether it takes a value apart,
  // as «const { done, total } = progress» does, or computes one. A text that computes the number
  // of days and then only tests it has lost that number.
  #readBlock(block: ts.Block, values: TextValues, shows: boolean): readonly ValueUse[] {
    const known = new Map(values);
    return block.statements.flatMap((statement) => {
      const uses: ValueUse[] = [];
      const declarations = ts.isVariableStatement(statement)
        ? statement.declarationList.declarations
        : [];
      for (const declaration of declarations) {
        const { value, tested } = this.#received(declaration.initializer, known);
        uses.push(...tested);
        boundNames(declaration.name, value).forEach(([bound, held]) => known.set(bound, held));
      }
      return declarations.length > 0 ? uses : this.read(statement, known, shows);
    });
  }

  #readCall(call: ts.CallExpression, values: TextValues, shows: boolean): readonly ValueUse[] {
    const helper = this.#helperOf(call.expression);
    const isPlain = !call.arguments.some((argument) => ts.isSpreadElement(argument));
    if (helper?.body !== undefined && isPlain) {
      return this.#readHelper(helper, helper.body, call.arguments, values, shows);
    }
    const method = ts.isPropertyAccessExpression(call.expression) ? call.expression.name.text : '';
    return [
      ...this.read(call.expression, values, shows),
      ...call.arguments.flatMap((argument) =>
        this.read(argument, values, shows && !LOOKUPS.has(method)),
      ),
    ];
  }

  #helperOf(callee: ts.Expression): TextFunction | undefined {
    if (!ts.isIdentifier(callee)) {
      return undefined;
    }
    const declaration = this.#declared.get(callee.text);
    const helper =
      declaration !== undefined && ts.isVariableDeclaration(declaration)
        ? declaration.initializer
        : declaration;
    return helper !== undefined && isTextFunction(helper) && !this.#running.includes(helper)
      ? helper
      : undefined;
  }

  // The parameters of the helper stand for what the call hands them, so a helper that drops a
  // value drops it from the text that calls the helper.
  #readHelper(
    helper: TextFunction,
    body: ts.Node,
    handed: readonly ts.Expression[],
    values: TextValues,
    shows: boolean,
  ): readonly ValueUse[] {
    const ended: ValueUse[] = [];
    const received = helper.parameters.flatMap((parameter, index) => {
      const { value, tested } =
        parameter.dotDotDotToken === undefined
          ? this.#received(handed[index], values)
          : this.#gathered(handed.slice(index), values);
      ended.push(...tested);
      return boundNames(parameter.name, value);
    });
    const inside = new UseReader(this.#declared, [...this.#running, helper]);
    return [...ended, ...inside.read(body, new Map(received), shows)];
  }

  // What a name holds that receives an expression: the value itself, or what the expression shows.
  #received(part: ts.Expression | undefined, values: TextValues): ReceivedValue {
    const same = part === undefined ? undefined : valueOf(part, values);
    const gathered = this.#gathered(part === undefined ? [] : [part], values);
    return same === undefined ? gathered : { ...gathered, value: same };
  }

  // What a name holds that gathers several expressions: every value that they show. The name
  // carries no value that they only test, so the use of such a value ends here.
  #gathered(parts: readonly ts.Expression[], values: TextValues): ReceivedValue {
    const uses = parts.flatMap((part) => this.read(part, values, true));
    const paths = uses.filter((use) => use.shows).map((use) => use.path);
    return { value: { paths, exact: false }, tested: uses.filter((use) => !use.shows) };
  }
}

/**
 * Tells whether a call runs the function that a node names, as `OURS.photos` in `OURS.photos(3)`.
 *
 * @param node - A node of a tree.
 * @returns Whether it stands before the parentheses of a call.
 */
export function isCalled(node: ts.Node): boolean {
  return ts.isCallExpression(node.parent) && node.parent.expression === node;
}

// The value that an expression is, when it is a name of a value or a field of one. The method of
// a call is no field: «done.toLocaleString('es')» shows «done».
function valueOf(node: ts.Node, values: TextValues): TextValue | undefined {
  if (ts.isIdentifier(node)) {
    return values.get(node.text);
  }
  if (ts.isParenthesizedExpression(node) || ts.isNonNullExpression(node)) {
    return valueOf(node.expression, values);
  }
  if (ts.isPropertyAccessExpression(node)) {
    const owner = valueOf(node.expression, values);
    return owner === undefined || isCalled(node) ? owner : fieldOf(owner, node.name.text);
  }
  if (ts.isElementAccessExpression(node)) {
    const owner = valueOf(node.expression, values);
    const index = node.argumentExpression;
    const isFixed = ts.isStringLiteralLike(index) || ts.isNumericLiteral(index);
    return owner !== undefined && isFixed ? fieldOf(owner, index.text) : owner;
  }
  return undefined;
}

// The parts of an expression or a statement that only choose what comes next.
function testedPartsOf(node: ts.Node): readonly ts.Node[] {
  if (ts.isConditionalExpression(node)) {
    return [node.condition];
  }
  if (ts.isIfStatement(node) || ts.isSwitchStatement(node) || ts.isCaseClause(node)) {
    return [node.expression];
  }
  if (ts.isElementAccessExpression(node)) {
    return [node.argumentExpression];
  }
  if (ts.isPrefixUnaryExpression(node) && node.operator === ts.SyntaxKind.ExclamationToken) {
    return [node.operand];
  }
  if (ts.isBinaryExpression(node)) {
    if (COMPARISONS.has(node.operatorToken.kind)) {
      return [node.left, node.right];
    }
    return node.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken ? [node.left] : [];
  }
  return [];
}

/**
 * Lists the parts of a node that can use a value. The name of a property uses none, although it
 * may spell the name of a parameter or of a constant.
 *
 * @param node - Any node.
 * @returns Its children, without such a name.
 */
export function partsOf(node: ts.Node): readonly ts.Node[] {
  if (ts.isPropertyAccessExpression(node)) {
    return [node.expression];
  }
  if (ts.isPropertyAssignment(node)) {
    return ts.isComputedPropertyName(node.name)
      ? [node.name.expression, node.initializer]
      : [node.initializer];
  }
  const parts: ts.Node[] = [];
  ts.forEachChild(node, (part) => void parts.push(part));
  return parts;
}

// A function inside a text may name its own parameter like one of the text's.
function without(values: TextValues, inner: TextFunction): TextValues {
  const own = new Set(
    inner.parameters.flatMap((parameter) =>
      boundNames(parameter.name, { paths: [], exact: false }).map(([name]) => name),
    ),
  );
  return new Map([...values].filter(([name]) => !own.has(name)));
}
