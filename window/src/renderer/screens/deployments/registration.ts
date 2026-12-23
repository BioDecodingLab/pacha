/**
 * The question that PACHA asks before it saves a placement or a visit typed by hand: whether
 * PACHA holds it already or an entry of Epicollect that waits does (UC-13 E15). The form of a
 * new deployment and the dialog «Añadir una visita» share it, since E15 covers both.
 */

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi, type OperationInput } from '../../api/local-api.ts';
import { formatMomentAt } from './deployment-view.ts';
import { failureText } from './failure.ts';
import { REGISTERED_TEXTS } from './texts.ts';

/** What she typed: the camera, the station, the day at the place and the action. */
export type TypedVisit = Omit<
  OperationInput<'/field_register/get_existing_registration'>,
  'coordinator'
>;

/** What the question found, which says whether the save goes on. */
export type Registration =
  /** Nothing holds it, so PACHA saves it. */
  | { readonly kind: 'clear' }
  /** Epicollect could not be asked, so PACHA saves it and says so (V11, D-665). */
  | { readonly kind: 'unlooked' }
  /** An entry of Epicollect that waits holds it, which PACHA offers instead (E15.1). */
  | { readonly kind: 'waiting' }
  /** PACHA holds it already, or the question failed: nothing is saved, and `message` says why. */
  | { readonly kind: 'stopped'; readonly message: string };

/**
 * Asks whether the placement or the visit is registered already or waits in Epicollect.
 *
 * @param api - The client of the local API.
 * @param coordinator - The coordinator who saves.
 * @param typed - What she typed.
 * @param offset - The place's offset from UTC in minutes, in which the words show a moment.
 * @returns What the question found.
 */
export async function checkRegistration(
  api: LocalApi,
  coordinator: PersonId,
  typed: TypedVisit,
  offset: number,
): Promise<Registration> {
  const found = await api.call('/field_register/get_existing_registration', {
    coordinator,
    ...typed,
  });
  // A core that cannot reach Epicollect does not stop the record by hand (D-665), since the
  // act that follows refuses a registered placement or visit itself.
  if (found.outcome === CallOutcome.Refused && found.refusal.status === 503) {
    return { kind: 'unlooked' };
  }
  if (found.outcome !== CallOutcome.Done) {
    return { kind: 'stopped', message: failureText(found) };
  }
  if (found.answer === null) {
    return { kind: 'clear' };
  }
  const { registered_visit: visit, registered_by: by, registered_at: at } = found.answer;
  if (visit === null) {
    return { kind: found.answer.entry_not_registered === null ? 'clear' : 'waiting' };
  }

  // E15.1 names who registered it and when; a visit typed by hand has neither.
  const words = REGISTERED_TEXTS[typed.action === 'placement' ? 'placement' : 'visit'];
  const stopped = (who: string): Registration => ({
    kind: 'stopped',
    message: `${words.lead} ${who}`,
  });
  if (by === null || at === null) {
    return stopped(words.typedByHand);
  }
  const when = formatMomentAt(at, offset);
  if (by === coordinator) {
    return stopped(words.byYou(when));
  }
  const person = await api.call('/synchronisation/get_person', { coordinator, person: by });
  const name =
    person.outcome === CallOutcome.Done
      ? (person.answer.display_name ?? person.answer.full_name)
      : REGISTERED_TEXTS.otherCoordinator;
  return stopped(words.by(name, when));
}
