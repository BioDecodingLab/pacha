/**
 * The address that opens the canvas on the batch that the person already holds, apart from the
 * row «Anotar», which shows the dialog of UC-01 E1. `#/seguir/<sequence>` opens it on that
 * sequence in the view of her earlier answers (UC-02 V10, UC-51 V3).
 */

import { screenId } from '../../shell/navigation.ts';

/** `#/seguir`, which «Seguir anotando» of the home opens (UC-51 V1, V3). */
export const RESUME_SCREEN = screenId('seguir');
