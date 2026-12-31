/**
 * What a text file is, where its English twin stands and which texts it exports.
 *
 * The plugin of `text-twins.ts` and the check of `text-faults.ts` both read these rules here, so
 * the page and the check always speak of the same files and the same names (ADR-0046).
 */

import ts from 'typescript';

// «texts.ts» or a name that ends in it after a dash, such as «opening-texts.ts». The names of a
// twin, «texts.en.ts», and of a test, «texts.test.ts», end otherwise, and «contexts.ts» holds no
// texts. Vite and the check join folders with a slash on Windows too.
const TEXT_FILE = /[/-]texts\.ts$/;
const TWIN = /[/-]texts\.en\.ts$/;

/** One text that a file exports. */
export interface ExportedText {
  /** The name that the other files import. */
  readonly name: string;
  /** Where the export stands, for a message that names its line. */
  readonly node: ts.Node;
  /** The declaration of the text, or nothing when the file hands on a text of another file. */
  readonly declaration: TextDeclaration | undefined;
}

/** A constant or a function that a file declares at its top level. */
export type TextDeclaration = ts.VariableDeclaration | ts.FunctionDeclaration;

/** A text file exports something that has no name of its own, so nothing can pair it. */
export class UnnamedTextError extends Error {
  /**
   * Names the export.
   *
   * @param file - The file that exports it.
   * @param node - The export.
   */
  constructor(file: ts.SourceFile, node: ts.Node) {
    super(
      `${file.fileName}:${lineOf(node).toString()} exports a text without a name of its own; ` +
        'write «export const NAME = …», «export function name(…)» or «export { NAME }».',
    );
    this.name = 'UnnamedTextError';
  }
}

/**
 * Tells whether a file holds the Spanish texts of a screen, by its name.
 *
 * @param path - The file's path, with at least one folder, such as `./texts.ts`.
 * @returns Whether it is a text file; a twin and a test are none.
 */
export function isTextFile(path: string): boolean {
  return TEXT_FILE.test(path);
}

/**
 * Tells whether a file is the English twin of a text file, by its name.
 *
 * @param path - The file's path, with at least one folder.
 * @returns Whether it is a twin.
 */
export function isTwin(path: string): boolean {
  return TWIN.test(path);
}

/**
 * Names the English twin of a text file.
 *
 * @param textFile - The path of the Spanish file, such as `home/texts.ts`.
 * @returns The path beside it, such as `home/texts.en.ts`.
 */
export function twinOf(textFile: string): string {
  return textFile.replace(/\.ts$/, '.en.ts');
}

/**
 * Names the Spanish file of a twin.
 *
 * @param twin - The path of the twin, such as `home/texts.en.ts`.
 * @returns The path beside it, such as `home/texts.ts`.
 */
export function textFileOf(twin: string): string {
  return twin.replace(/\.en\.ts$/, '.ts');
}

/**
 * Reads a file of the window into the compiler's tree.
 *
 * @param path - The path, whose ending says whether the file holds components.
 * @param source - The file's text.
 * @returns The tree, in which each node knows its parent.
 */
export function parse(path: string, source: string): ts.SourceFile {
  return ts.createSourceFile(path, source, ts.ScriptTarget.Latest, true);
}

/**
 * Gives the line of a node, counted from 1 as an editor counts it.
 *
 * @param node - A node of a tree that `parse` made.
 * @returns The line on which the node starts.
 */
export function lineOf(node: ts.Node): number {
  const file = node.getSourceFile();
  return file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1;
}

/**
 * Finds the constants and functions that a file declares at its top level.
 *
 * @param file - The tree of the file.
 * @returns Each declaration by its name.
 */
export function declarationsOf(file: ts.SourceFile): ReadonlyMap<string, TextDeclaration> {
  const declared = new Map<string, TextDeclaration>();
  for (const statement of file.statements) {
    if (ts.isFunctionDeclaration(statement) && statement.name !== undefined) {
      declared.set(statement.name.text, statement);
    } else if (ts.isVariableStatement(statement)) {
      for (const declaration of statement.declarationList.declarations) {
        if (ts.isIdentifier(declaration.name)) {
          declared.set(declaration.name.text, declaration);
        }
      }
    }
  }
  return declared;
}

/**
 * Lists the texts that a file exports, without its types, which exist only for the compiler.
 *
 * @param file - The tree of a text file or of a twin.
 * @returns The exports in the order of the file.
 * @throws {UnnamedTextError} When an export has no name of its own, such as `export default`.
 */
export function exportedTexts(file: ts.SourceFile): readonly ExportedText[] {
  const declared = declarationsOf(file);
  return file.statements.flatMap((statement) => {
    if (ts.isExportDeclaration(statement)) {
      return textsOfList(statement, declared);
    }
    if (ts.isExportAssignment(statement)) {
      throw new UnnamedTextError(file, statement);
    }
    const isType = ts.isTypeAliasDeclaration(statement) || ts.isInterfaceDeclaration(statement);
    return isType || !hasModifier(statement, ts.SyntaxKind.ExportKeyword)
      ? []
      : textsDeclaredBy(statement, file);
  });
}

// The texts of «export { … }», with the declaration of each name that the file itself declares.
function textsOfList(
  list: ts.ExportDeclaration,
  declared: ReadonlyMap<string, TextDeclaration>,
): readonly ExportedText[] {
  if (list.isTypeOnly) {
    return [];
  }
  // «export * from» names nothing, so a reader of the file alone cannot list what it exports.
  if (list.exportClause === undefined || !ts.isNamedExports(list.exportClause)) {
    throw new UnnamedTextError(list.getSourceFile(), list);
  }
  return list.exportClause.elements
    .filter((element) => !element.isTypeOnly)
    .map((element) => ({
      name: element.name.text,
      node: element,
      declaration: declared.get((element.propertyName ?? element.name).text),
    }));
}

function textsDeclaredBy(statement: ts.Statement, file: ts.SourceFile): readonly ExportedText[] {
  if (ts.isVariableStatement(statement)) {
    return statement.declarationList.declarations.map((declaration) => {
      if (!ts.isIdentifier(declaration.name)) {
        throw new UnnamedTextError(file, declaration);
      }
      return { name: declaration.name.text, node: declaration, declaration };
    });
  }
  const isDefault = hasModifier(statement, ts.SyntaxKind.DefaultKeyword);
  if (ts.isFunctionDeclaration(statement) && statement.name !== undefined && !isDefault) {
    return [{ name: statement.name.text, node: statement, declaration: statement }];
  }
  throw new UnnamedTextError(file, statement);
}

function hasModifier(statement: ts.Statement, kind: ts.SyntaxKind): boolean {
  const modifiers = ts.canHaveModifiers(statement) ? ts.getModifiers(statement) : undefined;
  return modifiers?.some((modifier) => modifier.kind === kind) ?? false;
}
