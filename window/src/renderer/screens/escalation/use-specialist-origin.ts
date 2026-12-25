/**
 * Who escalated a field to the specialist and until when she has it (UC-16 V9).
 *
 * A coordinator may also name her on a review batch (D-504), which nobody escalated.
 */
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { SPECIALIST_TEXTS } from './texts.ts';

// A time limit is a calendar day, so it is written in UTC and never slides a day.
const DAY = new Intl.DateTimeFormat('es-EC', { dateStyle: 'medium', timeZone: 'UTC' });

/**
 * Reads the lines of «Por qué llegó aquí» that only a specialist gets.
 *
 * @param specialist - The specialist, or nothing for anyone else, who reads nothing.
 * @param assignment - The assignment that gave her the field.
 * @returns The lines, none while the read has no answer.
 */
export function useSpecialistOrigin(
  specialist: string | undefined,
  assignment: string,
): readonly string[] {
  const api = useLocalApi();
  const read = useLoaded<readonly string[]>(
    async () => {
      if (specialist === undefined) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/annotation/list_review_assignments', { specialist });
      // Without the list she would miss her time limit in silence, so the card says so.
      if (result.outcome !== CallOutcome.Done) {
        return { kind: 'ready', value: [SPECIALIST_TEXTS.originUnread] };
      }
      const row = result.answer.find((one) => one.assignment === assignment);
      if (row === undefined) {
        return { kind: 'ready', value: [] };
      }
      return {
        kind: 'ready',
        value: [
          ...(row.batch !== null || row.assigned_by === null
            ? []
            : [SPECIALIST_TEXTS.from(row.assigned_by)]),
          ...(row.time_limit === null
            ? []
            : [SPECIALIST_TEXTS.limit(DAY.format(new Date(row.time_limit)))]),
        ],
      };
    },
    `${specialist ?? ''}/${assignment}`,
  );
  return read.kind === 'ready' ? read.value : [];
}
