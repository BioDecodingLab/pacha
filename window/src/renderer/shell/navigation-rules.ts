/**
 * The sixteen entries of the Figma's navigation rules, frame «Sistema de diseño · Navegación»
 * [73:450], in their five groups and in the frame's order.
 *
 * The frame's stories draw all sixteen with stand-in screens, and a test holds the live route
 * table to them.
 */

import { screenId } from './navigation.ts';
import { ScreenGroup, type ScreenRoute } from './routes.tsx';

/** An entry as the frame draws it: where it stands and what it says. */
export type NavigationRule = Pick<ScreenRoute, 'id' | 'group' | 'label'>;

function rule(id: string, group: ScreenGroup, label: string): NavigationRule {
  return { id: screenId(id), group, label };
}

/** The entries of frame 73:450, in the frame's order. */
export const NAVIGATION_RULES: readonly NavigationRule[] = [
  rule('inicio', ScreenGroup.MyWork, 'Inicio'),
  rule('anotar', ScreenGroup.MyWork, 'Anotar'),
  rule('revisar', ScreenGroup.MyWork, 'Revisar'),
  rule('conversaciones', ScreenGroup.MyWork, 'Conversaciones'),
  rule('lotes', ScreenGroup.Coordinate, 'Lotes'),
  rule('personas', ScreenGroup.Coordinate, 'Personas'),
  rule('campanas', ScreenGroup.Coordinate, 'Campañas y despliegues'),
  rule('camaras', ScreenGroup.Coordinate, 'Cámaras'),
  rule('tarjetas', ScreenGroup.Coordinate, 'Tarjetas y medios'),
  rule('analisis', ScreenGroup.Analyse, 'Análisis'),
  rule('conjuntos', ScreenGroup.Analyse, 'Conjuntos de datos'),
  rule('exportar', ScreenGroup.Analyse, 'Exportar'),
  rule('modelos', ScreenGroup.Models, 'Modelos'),
  rule('entrenar', ScreenGroup.Models, 'Entrenar y evaluar'),
  rule('inferencia', ScreenGroup.Models, 'Inferencia'),
  rule('ajustes', ScreenGroup.Organisation, 'Ajustes'),
];
