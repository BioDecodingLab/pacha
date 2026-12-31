/**
 * The type that a twin takes from its Spanish file, so that the compiler refuses a twin whose
 * texts no component could use.
 *
 * The components compile against the Spanish file alone, because the choice of the language
 * happens when the page loads. A function of the twin that expected other parameters would
 * therefore fail only on an English page, in front of a person (ADR-0046).
 */

/**
 * The shape of a Spanish text without its words: any string stands where a string stood, a
 * function keeps its parameters, and an object keeps its keys.
 *
 * @example
 * export const HOME: TwinOf<typeof Spanish.HOME> = { title: 'Home' };
 */
export type TwinOf<Text> = Text extends string
  ? string
  : Text extends (...values: infer Values) => infer Result
    ? (...values: Values) => TwinOf<Result>
    : Text extends object
      ? { readonly [Key in keyof Text]: TwinOf<Text[Key]> }
      : Text;
