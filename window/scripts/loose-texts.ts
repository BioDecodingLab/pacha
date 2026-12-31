/**
 * The Spanish texts and the fixed Spanish locales that stand outside the Spanish text files.
 *
 * The page picks a language only for a text file, so a Spanish text that stands in a component
 * stays in Spanish on an English page, and so does a date that a component writes with the
 * locale `es` (ADR-0046).
 */

import ts from 'typescript';

import { parse } from './text-files.ts';
import { faultAt, type TextFault } from './twin-differences.ts';

// English writes none of these letters and marks.
const SPANISH_MARKS = /[áéíóúñ¿¡«»]/i;
// Short Spanish texts often lack them, as «Cerrar» and «3 fotos sin hora» do. A word in lower
// case also matches with a capital. A word with a capital matches only as it stands, because the
// same word in lower case is the address of a screen, such as «#/lotes», or a code of the core.
// The list leaves out the words that an English text of PACHA may need, such as «sep», «solo»
// and «once». When the check passes a Spanish text, add one of its words here.
const SPANISH_WORDS: readonly string[] = [
  ...['al', 'bajo', 'cada', 'con', 'cuando', 'de', 'del', 'desde', 'el', 'esta', 'este', 'fuera'],
  ...['hasta', 'hay', 'la', 'las', 'lo', 'los', 'nada', 'ni', 'ninguna', 'otra', 'otro', 'para'],
  ...['por', 'que', 'sin', 'sobre', 'su', 'sus', 'todas', 'todos', 'tu', 'tus', 'un'],
  ...['una', 'unas', 'unos', 'ya'],
  // Numbers and dates.
  ...['cero', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve', 'diez', 'ayer'],
  ...['hace', 'ene', 'abr', 'dic', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio'],
  ...['julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'],
  // The words of the screens.
  ...['aceptado', 'aceptan', 'activo', 'anotadora', 'anotadoras', 'apartada', 'apartadas'],
  ...['aprende', 'archivo', 'archivos', 'borrado', 'borrados', 'campo', 'campos', 'clasificador'],
  ...['coordenadas', 'copia', 'copias', 'cuadro', 'cuadros', 'curso', 'derecho', 'descargando'],
  ...['despliegue', 'despliegues', 'entrada', 'entradas', 'entrena', 'entrenamiento'],
  ...['entrenamientos', 'escritura', 'escrituras', 'estaciones', 'etiquetas', 'evaluaciones'],
  ...['experta', 'expertas', 'foto', 'fotos', 'grupo', 'insegura', 'interno', 'izquierdo'],
  ...['lote', 'lugar', 'lugares', 'medio', 'medios', 'modelo', 'noche', 'opcional', 'pasa'],
  ...['persona', 'pista', 'pistas', 'prueba', 'quitarla', 'rechazado', 'recorte', 'recortes'],
  ...['recuperar', 'reemplazado', 'registrada', 'registrado', 'registro', 'registros'],
  ...['respuesta', 'respuestas', 'restaurarlo', 'restaurarlos', 'secuencia', 'segura', 'tarjeta'],
  ...['terminado', 'tiene', 'unirla', 'valor', 'valores', 'visita', 'visitas'],
  ...['Abrir', 'Aceptar', 'Ajustes', 'Alcance', 'Analizar', 'Anotar', 'Aviso', 'Avisos'],
  ...['Borrar', 'Buscar', 'Cambiar', 'Cambios', 'Cancelar', 'Cerrar', 'Confirmar', 'Consultar'],
  ...['Conversaciones', 'Coordinadora', 'Coordinar', 'Dato', 'Desbalance', 'Descartar'],
  ...['Deshacer', 'Ejemplos', 'Elegir', 'Entendido', 'Exportar', 'Guardar', 'Identificar'],
  ...['Individuos', 'Inferencia', 'Inicio', 'Lleva', 'Lotes', 'Mi', 'Modelos', 'Ninguno'],
  ...['Periodo', 'Personas', 'Quitar', 'Reintentar', 'Restaurar', 'Revisar', 'Salir'],
  ...['Se', 'Secuencias', 'Seguir', 'Sincronizar', 'Supr', 'Tarjetas', 'Vista', 'Volver'],
];
const WORD_FORMS = SPANISH_WORDS.flatMap((word) => [
  word,
  `${word.charAt(0).toUpperCase()}${word.slice(1)}`,
]);
// A dash joins a word to a code or to an English word, as in «row-de» and «de-identified». «en»,
// «se» and «y» count only between spaces, as in «${day} y ${hour}», because alone each is a code:
// of English, of the south-east handle of a box and of an axis.
const SPANISH_WORD = new RegExp(
  `(?<![\\p{L}-])(?:${WORD_FORMS.join('|')})(?![\\p{L}-])|\\s(?:en|se|y)\\s`,
  'u',
);
const SPANISH_LOCALE = /^es(?:-[A-Z]{2})?$/;
// The switch of the language names each language in that language, on every page (UC-44).
const LANGUAGE_NAME = 'Español';
// This function of language.ts gives the locale of the page for the Spanish one that a call names.
const LOCALE_OF_PAGE = 'pageLocale';

/** A place in a file that holds a Spanish text or fixes a Spanish locale. */
export interface SpanishPlace {
  readonly node: ts.Node;
  /** What stands there, for a message: `the Spanish text «Cerrar»` or `the locale «es»`. */
  readonly named: string;
  /** The locale that the place fixes, or nothing where it holds a text. */
  readonly locale: string | undefined;
}

/**
 * Finds the Spanish texts and the fixed Spanish locales in a part of a file.
 *
 * @param part - The tree of a file, or a node of one.
 * @returns One place per text and per locale; none for a comment or a type.
 */
export function spanishIn(part: ts.Node): readonly SpanishPlace[] {
  const places: SpanishPlace[] = [];
  const read = (node: ts.Node): void => {
    if (ts.isTypeNode(node)) {
      return;
    }
    const text = textOf(node);
    if (text !== undefined && isSpanish(text)) {
      const shown = text.trim().replace(/\s+/g, ' ');
      places.push({ node, named: `the Spanish text «${shown}»`, locale: undefined });
    }
    if (text !== undefined && SPANISH_LOCALE.test(text) && !isHandedToPage(node)) {
      places.push({ node, named: `the locale «${text}»`, locale: text });
    }
    ts.forEachChild(node, read);
  };
  read(part);
  return places;
}

/**
 * Words a fault for each Spanish text and each fixed Spanish locale of a file.
 *
 * @param path - The file's path, relative to `window/`.
 * @param source - The file's text.
 * @returns The faults in the order of the file.
 */
export function looseTexts(path: string, source: string): readonly TextFault[] {
  return spanishIn(parse(path, source)).map(({ node, named, locale }) =>
    faultAt(
      node,
      locale === undefined
        ? `${named} stands outside a Spanish text file`
        : `${named} is fixed; write «${LOCALE_OF_PAGE}('${locale}')»`,
    ),
  );
}

// The words of a node, with «…» in place of each value that a template shows. The pieces of a
// template belong to it, so that one text gives one fault.
function textOf(node: ts.Node): string | undefined {
  if (ts.isTemplateExpression(node)) {
    return [node.head.text, ...node.templateSpans.map((span) => span.literal.text)].join('…');
  }
  return ts.isStringLiteralLike(node) || ts.isJsxText(node) ? node.text : undefined;
}

function isSpanish(text: string): boolean {
  const words = text.replace(LANGUAGE_NAME, '');
  return SPANISH_MARKS.test(words) || SPANISH_WORD.test(words);
}

function isHandedToPage({ parent }: ts.Node): boolean {
  return ts.isCallExpression(parent) && parent.expression.getText() === LOCALE_OF_PAGE;
}
