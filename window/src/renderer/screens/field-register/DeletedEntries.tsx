/**
 * The registered visits whose entries no longer exist in Epicollect, with PACHA's suggestion
 * for each and her decision (UC-13 V16, frame 789:106371, D-678).
 */

import { type ReactNode, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import {
  computerOffset,
  formatMomentAt,
  parseOffsetMinutes,
} from '../deployments/deployment-view.ts';
import { EVERY_DEPLOYMENT, failureText } from './calls.ts';
import { Choice } from './Choice.tsx';
import { RebuildReview } from './RebuildReview.tsx';
import { ACTION_LABELS, TEXTS } from './texts.ts';

type Suggestion = components['schemas']['DeletedEntrySuggestion'];

/** Her decision on one visit. */
type Decision = 'delete' | 'keep';

/** Where one registered visit belongs, which the row names (frame 789:106371). */
interface Place {
  readonly code: string;
  readonly station: string;
  readonly location: string | null;
  /** The offset of the deployment's place, in minutes. */
  readonly offset: number;
  /** The hour of the visit that repeats it, such as «10:05». */
  readonly repeatingHour: string | undefined;
}

interface Read {
  readonly suggestions: readonly Suggestion[];
  readonly cameras: ReadonlyMap<string, string>;
  /** The place of each visit whose deployment the register gives, by visit. */
  readonly places: ReadonlyMap<string, Place>;
}

// No operation names a visit's deployment, so it is the one of its camera and time whose
// detail holds the visit.
async function placesOf(
  api: LocalApi,
  member: PersonId,
  suggestions: readonly Suggestion[],
): Promise<ReadonlyMap<string, Place>> {
  const listed = await api.call('/field_register/list_deployments', {
    member,
    filter: EVERY_DEPLOYMENT,
  });
  const deployments = listed.outcome === CallOutcome.Done ? listed.answer : [];
  const found = await Promise.all(
    suggestions.map(async ({ visit, repeating_visit }) => {
      const at = Date.parse(visit.moment);
      const candidates = deployments.filter(
        (d) =>
          d.camera === visit.camera &&
          Date.parse(d.start) <= at &&
          (d.end === null || at <= Date.parse(d.end)),
      );
      for (const { deployment } of candidates) {
        const read = await api.call('/field_register/get_deployment', { deployment, member });
        if (
          read.outcome === CallOutcome.Done &&
          read.answer.visits.some((one) => one.visit === visit.visit)
        ) {
          const { code, place, utc_offset, visits } = read.answer;
          const offset = parseOffsetMinutes(utc_offset);
          const repeating = visits.find((one) => one.visit === repeating_visit);
          const described: Place = {
            code,
            station: place.code,
            location: place.location_name,
            offset,
            repeatingHour:
              repeating === undefined
                ? undefined
                : formatMomentAt(repeating.moment, offset).split(', ')[1],
          };
          return [[visit.visit, described] as const];
        }
      }
      return [];
    }),
  );
  return new Map(found.flat());
}

export interface DeletedEntriesProps {
  readonly member: PersonId;
}

// One suggestion with her decision on it.
function Row({
  suggestion: { visit, suggestion, reason, card_to_move },
  camera,
  place,
  decision,
  onDecide,
}: {
  readonly suggestion: Suggestion;
  readonly camera: string;
  readonly place: Place | undefined;
  readonly decision: Decision | undefined;
  readonly onDecide: (decision: Decision) => void;
}): ReactNode {
  const erase = suggestion === 'DeleteVisit';
  const offset = place?.offset ?? computerOffset(new Date(visit.moment));
  const moment = formatMomentAt(visit.moment, offset);
  const name = `${ACTION_LABELS[visit.action]} del ${moment}`;
  const cards = [...visit.cards_out, ...visit.cards_in].join(', ');
  const hour = place?.repeatingHour;
  // The day of the repeating visit is the deleted one's, since the rule compares the day.
  const repeated = hour === undefined ? undefined : `${moment.split(', ')[0] ?? ''}, ${hour}`;
  const button = (chosen: Decision, suggested: boolean): ReactNode => (
    <Button
      variant={suggested ? ButtonVariant.Primary : ButtonVariant.Soft}
      aria-pressed={decision === chosen}
      icon={<Glyph name={chosen === 'delete' ? 'trash' : 'check'} />}
      onClick={() => {
        onDecide(chosen);
      }}
    >
      {chosen === 'delete'
        ? suggested
          ? TEXTS.deleted.acceptDelete
          : TEXTS.deleted.changeDelete
        : suggested
          ? TEXTS.deleted.acceptKeep
          : TEXTS.deleted.changeKeep}
    </Button>
  );
  return (
    <tr>
      <th scope="row">
        {name}
        <small>
          {[
            place?.code,
            place?.station,
            place?.location,
            TEXTS.deleted.camera(camera),
            cards === '' ? null : TEXTS.deleted.cards(cards),
          ]
            .filter((part) => part !== null && part !== undefined)
            .join(' · ')}
        </small>
      </th>
      <td data-label={TEXTS.deleted.suggestion}>
        <Badge
          tone={erase ? BadgeTone.Warning : BadgeTone.Success}
          icon={<Glyph name={erase ? 'trash' : 'check'} />}
        >
          {erase ? TEXTS.deleted.suggestDelete : TEXTS.deleted.suggestKeep}
        </Badge>
        {reason === 'RepeatedByRegisteredVisit' ? (
          <p>{TEXTS.deleted.repeated(repeated)}</p>
        ) : (
          <>
            <p>
              {TEXTS.deleted.alone}{' '}
              {TEXTS.deleted.loses(place?.code ?? TEXTS.deleted.deployment, cards)}
            </p>
            <p>{TEXTS.deleted.kept}</p>
          </>
        )}
        {card_to_move === null ? null : (
          <>
            <p>{TEXTS.deleted.card(card_to_move, TEXTS.deleted.repeating(hour))}</p>
            <Choice
              label={`${name}: ${card_to_move}`}
              options={[
                { value: 'delete', label: TEXTS.deleted.move(card_to_move, hour) },
                { value: 'keep', label: TEXTS.deleted.noMove },
              ]}
              value={decision}
              onChange={(value) => {
                onDecide(value as Decision);
              }}
            />
          </>
        )}
      </td>
      <td data-label={TEXTS.deleted.decide}>
        {button(erase ? 'delete' : 'keep', true)}
        {button(erase ? 'keep' : 'delete', false)}
      </td>
    </tr>
  );
}

/**
 * Draws the suggestions and, once she decided each, what the deployments become.
 *
 * @param props - The coordinator.
 * @returns The panel, or nothing while no entry is missing.
 */
export function DeletedEntries({ member }: DeletedEntriesProps): ReactNode {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const [decisions, setDecisions] = useState<ReadonlyMap<string, Decision>>(new Map());
  const loaded: Loaded<Read> = useLoaded(
    async () => {
      const found = await api.call('/field_register/list_visits_deleted_in_epicollect', {
        coordinator: member,
      });
      if (found.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(found) };
      }
      const cameras = await api.call('/field_register/list_cameras', {
        member,
        owner: null,
        state: null,
      });
      const names = cameras.outcome === CallOutcome.Done ? cameras.answer : [];
      return {
        kind: 'ready',
        value: {
          suggestions: found.answer,
          cameras: new Map(names.map((c) => [c.camera, c.identifier])),
          places: found.answer.length === 0 ? new Map() : await placesOf(api, member, found.answer),
        },
      };
    },
    `${member}/${String(revision)}`,
  );
  if (loaded.kind === 'failed') {
    return <p role="alert">{loaded.message}</p>;
  }
  if (loaded.kind === 'loading' || loaded.value.suggestions.length === 0) {
    return null;
  }
  const { suggestions, cameras, places } = loaded.value;
  const decide = (visit: string, decision: Decision): void => {
    setDecisions(new Map(decisions).set(visit, decision));
  };
  const deletions = suggestions.flatMap(({ visit, card_to_move, repeating_visit }) => {
    const decision = decisions.get(visit.visit);
    if (decision === undefined) {
      return [];
    }
    const deleted = decision === 'delete';
    return [
      {
        visit: visit.visit,
        delete: deleted,
        move_card_to: deleted && card_to_move !== null ? repeating_visit : null,
      },
    ];
  });
  return (
    <section className="register-deleted" aria-labelledby="register-deleted-title">
      <h3 id="register-deleted-title">{TEXTS.deleted.title}</h3>
      <p>{TEXTS.deleted.description}</p>
      <table className="register-table">
        <thead>
          <tr>
            <th scope="col">{TEXTS.deleted.visit}</th>
            <th scope="col">{TEXTS.deleted.suggestion}</th>
            <th scope="col">{TEXTS.deleted.decide}</th>
          </tr>
        </thead>
        <tbody>
          {suggestions.map((suggestion) => {
            const { visit } = suggestion.visit;
            return (
              <Row
                key={visit}
                suggestion={suggestion}
                camera={cameras.get(suggestion.visit.camera) ?? '—'}
                place={places.get(visit)}
                decision={decisions.get(visit)}
                onDecide={(decision) => {
                  decide(visit, decision);
                }}
              />
            );
          })}
        </tbody>
      </table>
      {deletions.length === suggestions.length ? (
        <RebuildReview
          member={member}
          changes={{
            answer_choices: [],
            visit_corrections: [],
            visit_deletions: deletions,
            doubt_resolutions: [],
          }}
          refusal={TEXTS.deleted.refused}
          onDone={() => {
            setDecisions(new Map());
            setRevision((current) => current + 1);
          }}
        />
      ) : null}
    </section>
  );
}
