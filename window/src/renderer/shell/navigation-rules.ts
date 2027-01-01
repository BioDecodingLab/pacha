/**
 * The sixteen entries of the Figma's navigation rules, frame «Sistema de diseño · Navegación»
 * [73:450], in their five groups and in the frame's order.
 *
 * The frame's stories draw all sixteen with stand-in screens, and a test holds the live route
 * table to them.
 */

import { TEXTS as CONVERSATION } from '../screens/conversation/texts.ts';
import { HOME_LABEL } from '../screens/home/texts.ts';
import { ROUTE_TEXTS as REVIEW_ROUTE } from '../screens/review-field/review-texts.ts';
import { ROUTE_LABEL } from '../screens/take-a-batch/texts.ts';
import { screenId } from './navigation.ts';
import { ScreenGroup, type ScreenRoute } from './routes.tsx';
import { SCREEN_TEXTS } from './shell-texts.ts';

/** An entry as the frame draws it: where it stands and what it says. */
export type NavigationRule = Pick<ScreenRoute, 'id' | 'group' | 'label'>;

function rule(id: string, group: ScreenGroup, label: string): NavigationRule {
  return { id: screenId(id), group, label };
}

/** The entries of frame 73:450, in the frame's order. */
export const NAVIGATION_RULES: readonly NavigationRule[] = [
  rule('inicio', ScreenGroup.MyWork, HOME_LABEL),
  rule('anotar', ScreenGroup.MyWork, ROUTE_LABEL),
  rule('revisar', ScreenGroup.MyWork, REVIEW_ROUTE.label),
  rule('conversaciones', ScreenGroup.MyWork, CONVERSATION.title),
  rule('lotes', ScreenGroup.Coordinate, SCREEN_TEXTS.batches),
  rule('personas', ScreenGroup.Coordinate, SCREEN_TEXTS.people),
  rule('campanas', ScreenGroup.Coordinate, SCREEN_TEXTS.surveys),
  rule('camaras', ScreenGroup.Coordinate, SCREEN_TEXTS.cameras),
  rule('tarjetas', ScreenGroup.Coordinate, SCREEN_TEXTS.cards),
  rule('analisis', ScreenGroup.Analyse, SCREEN_TEXTS.analysis),
  rule('conjuntos', ScreenGroup.Analyse, SCREEN_TEXTS.datasets),
  rule('exportar', ScreenGroup.Analyse, SCREEN_TEXTS.export),
  rule('modelos', ScreenGroup.Models, SCREEN_TEXTS.models),
  rule('entrenar', ScreenGroup.Models, SCREEN_TEXTS.training),
  rule('inferencia', ScreenGroup.Models, SCREEN_TEXTS.inference),
  rule('ajustes', ScreenGroup.Organisation, SCREEN_TEXTS.settings),
];
