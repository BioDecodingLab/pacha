/**
 * The filters of the list (frame 975:186454). The four the frame names have their own chips; the
 * rest of the partition's filters and the others of UC-52 step 1 sit under «Más filtros».
 */

import { type ReactNode, useState } from 'react';

import { FilterFace, FilterMenu, type FilterOption } from '../../components/FilterMenu.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { SearchField, TextField } from '../../components/TextField.tsx';
import { DIFFICULTIES } from '../batches/partition-view.ts';
import { FILTER_CHOICES } from '../batches/texts.ts';
import type { Names } from './calls.ts';
import { BANDS, FILTERS, WHERE } from './texts.ts';
import type { Query, Schemas } from './view.ts';
import { ofSurvey, periodWords, withDeployments, withoutFilter, withStations } from './view.ts';

const ANY = 'any';

function Choice({
  label,
  options,
  value,
  onChange,
}: {
  readonly label: string;
  readonly options: readonly FilterOption<string>[];
  readonly value: string | undefined;
  readonly onChange: (value: string | undefined) => void;
}): ReactNode {
  return (
    <SelectField
      label={label}
      options={[{ value: ANY, label: FILTERS.any }, ...options]}
      value={value ?? ANY}
      onValueChange={(chosen) => {
        onChange(chosen === ANY ? undefined : chosen);
      }}
    />
  );
}

function pairs(choices: readonly (readonly [string, string])[]): FilterOption<string>[] {
  return choices.map(([value, label]) => ({ value, label }));
}

// The code has its own box, and the frame draws a menu of its own for the confidence and the batch.
const MENU_FILTERS: ReadonlySet<string> = new Set(['code', 'confidence_band', 'batch']);

const CONFIDENCE = pairs(FILTER_CHOICES.confidence_band);
const DIFFICULTY = DIFFICULTIES.map((each) => ({ value: String(each.share), label: each.name }));

/** A filter that is set, by the core's name for it, with the words of its chip. */
export interface Applied {
  readonly name: string;
  readonly label: string;
}

/** A chip that opens more of the filters below the row, drawn as the chips that hold a menu. */
function Disclosure({
  label,
  icon,
  open,
  set = false,
  onToggle,
}: {
  readonly label: string;
  readonly icon: 'funnel' | 'sliders';
  readonly open: boolean;
  /** Whether the label names a filter that is set, which takes the dark fill. */
  readonly set?: boolean | undefined;
  readonly onToggle: (open: boolean) => void;
}): ReactNode {
  return (
    <button
      type="button"
      className="filter-button"
      data-set={set ? true : undefined}
      aria-expanded={open}
      onClick={() => {
        onToggle(!open);
      }}
    >
      <FilterFace icon={icon}>{label}</FilterFace>
    </button>
  );
}

// A set filter without a chip of its own shows as a chip that takes it off.
function SetChip({
  label,
  onRemove,
}: {
  readonly label: string;
  readonly onRemove: () => void;
}): ReactNode {
  return (
    <button
      type="button"
      className="filter-button"
      data-set
      aria-label={FILTERS.remove(label)}
      onClick={onRemove}
    >
      <FilterFace end="close">{label}</FilterFace>
    </button>
  );
}

/**
 * Words each filter that is set, so that each shows as a chip and E1 can name it.
 *
 * @param query - What the list asks for.
 * @param names - The names of people, cameras and cards.
 * @param batches - The code of each batch that the list read.
 * @param cards - The code of each card of the survey.
 * @returns One entry for each filter that is set.
 */
export function appliedFilters(
  query: Query,
  names: Names,
  batches: ReadonlyMap<string, Schemas['BatchSummary']>,
  cards: ReadonlyMap<string, string>,
): readonly Applied[] {
  const { narrow } = query;
  const found: Applied[] = [];
  const add = (name: string, title: string, value: string | undefined | null): void => {
    if (value !== undefined && value !== null && value !== '') {
      found.push({ name, label: `${title}: ${value}` });
    }
  };
  const word = (choices: readonly (readonly [string, string])[], value: unknown): string | null =>
    choices.find(([each]) => each === String(value))?.[1] ?? null;
  add('code', FILTERS.code, query.code.trim());
  add('camera', FILTERS.camera, narrow.camera === null ? null : names.cameras.get(narrow.camera));
  add(
    'confidence_band',
    FILTERS.confidence,
    narrow.confidence_band === null ? null : BANDS_ALL[narrow.confidence_band],
  );
  add('day_or_night', FILTERS.dayOrNight, word(FILTER_CHOICES.day_or_night, narrow.day_or_night));
  add(
    'difficulty',
    FILTERS.difficulty,
    DIFFICULTIES.find((each) => each.share === narrow.difficulty)?.name,
  );
  add('field_state', FILTERS.fieldState, word(FILTER_CHOICES.field_state, narrow.field_state));
  add(
    'observation_type',
    FILTERS.observationType,
    word(FILTER_CHOICES.observation_type, narrow.observation_type),
  );
  add(
    'individually_identified',
    FILTERS.individuals,
    word(FILTER_CHOICES.individually_identified, narrow.individually_identified),
  );
  add('card', FILTERS.card, query.card === undefined ? null : cards.get(query.card));
  add('batch', FILTERS.batch, query.batch === undefined ? null : batches.get(query.batch)?.code);
  add('where', FILTERS.where, query.where === undefined ? null : WHERE[query.where]);
  add(
    'answered_by',
    FILTERS.answeredBy,
    query.answeredBy === undefined ? null : names.people.get(query.answeredBy)?.full_name,
  );
  return found;
}

const BANDS_ALL: Readonly<Record<Schemas['ConfidenceBand'], string>> = {
  ...BANDS,
  WithoutProposal: 'Sin propuesta',
};

/** The one value that a menu of several ticks keeps: the latest ticked. */
function latest(selected: readonly string[], current: string | undefined): string | undefined {
  return selected.find((each) => each !== current);
}

/**
 * Draws the filters of the list.
 *
 * @param props - What the list asks for, the names, the batches, cards and deployments to choose
 *   from and what to do when she changes a filter.
 * @returns The row of filters.
 */
export function Filters({
  query,
  names,
  batches,
  cards,
  deployments,
  onChange,
}: {
  readonly query: Query;
  readonly names: Names;
  readonly batches: ReadonlyMap<string, Schemas['BatchSummary']>;
  readonly cards: ReadonlyMap<string, string>;
  /** The code of each deployment of the survey that a card came from. */
  readonly deployments: ReadonlyMap<string, string>;
  readonly onChange: (query: Query) => void;
}): ReactNode {
  const [period, setPeriod] = useState(false);
  const [more, setMore] = useState(false);
  const { narrow } = query;
  const narrowBy = (changed: Partial<Schemas['PartitionFilters']>): void => {
    onChange({ ...query, narrow: { ...narrow, ...changed } });
  };
  const stationOptions = [...names.stations].map(([value, label]) => ({ value, label }));
  const batchOptions = [...batches.values()].map((each) => ({
    value: each.batch,
    label: each.code,
  }));
  const band = narrow.confidence_band ?? undefined;
  const applied = appliedFilters(query, names, batches, cards).filter(
    (each) => !MENU_FILTERS.has(each.name),
  );
  const titled = (title: string, value: string | undefined): string =>
    value === undefined || value === '' ? title : `${title}: ${value}`;
  const days = periodWords(query.from, query.to);
  const chosenDeployments = titled(
    FILTERS.deployments,
    query.deployments.map((each) => names.deployments.get(each) ?? '').join(', '),
  );
  return (
    <div className="seq-filters">
      <div className="seq-filters__row">
        <SearchField
          label={FILTERS.code}
          value={query.code}
          onChange={(event) => {
            onChange({ ...query, code: event.target.value });
          }}
        />
        <FilterMenu
          label={titled(
            FILTERS.stations,
            query.stations.map((station) => names.stations.get(station) ?? '').join(', '),
          )}
          namesChoice
          options={stationOptions}
          selected={query.stations}
          onSelectedChange={(stations) => {
            onChange(withStations(query, stations));
          }}
        />
        <Disclosure
          label={titled(FILTERS.period, days)}
          icon="funnel"
          open={period}
          set={days !== ''}
          onToggle={setPeriod}
        />
        <FilterMenu
          label={titled(FILTERS.confidence, band === undefined ? undefined : BANDS_ALL[band])}
          namesChoice
          options={CONFIDENCE}
          selected={band === undefined ? [] : [band]}
          onSelectedChange={(selected) => {
            narrowBy({
              confidence_band: (latest(selected, band) ?? null) as Schemas['ConfidenceBand'] | null,
            });
          }}
        />
        <FilterMenu
          label={titled(FILTERS.batch, batches.get(query.batch ?? '')?.code)}
          namesChoice
          options={batchOptions}
          selected={query.batch === undefined ? [] : [query.batch]}
          onSelectedChange={(selected) => {
            onChange({ ...query, batch: latest(selected, query.batch) });
          }}
        />
        {query.deployments.length === 0 ? null : (
          <SetChip
            label={chosenDeployments}
            onRemove={() => {
              onChange(withDeployments(query, []));
            }}
          />
        )}
        {applied.map((each) => (
          <SetChip
            key={each.name}
            label={each.label}
            onRemove={() => {
              onChange(withoutFilter(query, each.name));
            }}
          />
        ))}
        <Disclosure label={FILTERS.more} icon="sliders" open={more} onToggle={setMore} />
      </div>
      {period ? (
        <div className="seq-filters__row">
          <TextField
            label={FILTERS.from}
            type="date"
            value={query.from}
            onChange={(event) => {
              onChange({ ...query, from: event.target.value });
            }}
          />
          <TextField
            label={FILTERS.to}
            type="date"
            value={query.to}
            onChange={(event) => {
              onChange({ ...query, to: event.target.value });
            }}
          />
        </div>
      ) : null}
      {more ? (
        <div className="seq-filters__more">
          <SelectField
            label={FILTERS.survey}
            options={names.surveys.map((each) => ({ value: each.survey, label: each.name }))}
            value={query.survey}
            onValueChange={(survey) => {
              onChange(ofSurvey(query, survey));
            }}
          />
          <FilterMenu
            label={FILTERS.deployments}
            options={[...deployments].map(([value, label]) => ({ value, label }))}
            selected={query.deployments}
            onSelectedChange={(chosen) => {
              onChange(withDeployments(query, chosen));
            }}
          />
          <Choice
            label={FILTERS.camera}
            options={[...names.cameras].map(([value, label]) => ({ value, label }))}
            value={narrow.camera ?? undefined}
            onChange={(camera) => {
              narrowBy({ camera: camera ?? null });
            }}
          />
          <Choice
            label={FILTERS.dayOrNight}
            options={pairs(FILTER_CHOICES.day_or_night)}
            value={narrow.day_or_night ?? undefined}
            onChange={(value) => {
              narrowBy({ day_or_night: (value ?? null) as Schemas['DayOrNight'] | null });
            }}
          />
          <Choice
            label={FILTERS.difficulty}
            options={DIFFICULTY}
            value={narrow.difficulty === null ? undefined : String(narrow.difficulty)}
            onChange={(value) => {
              narrowBy({ difficulty: value === undefined ? null : Number(value) });
            }}
          />
          <Choice
            label={FILTERS.fieldState}
            options={pairs(FILTER_CHOICES.field_state)}
            value={narrow.field_state ?? undefined}
            onChange={(value) => {
              narrowBy({ field_state: (value ?? null) as Schemas['FieldStateFilter'] | null });
            }}
          />
          <Choice
            label={FILTERS.observationType}
            options={pairs(FILTER_CHOICES.observation_type)}
            value={narrow.observation_type ?? undefined}
            onChange={(value) => {
              narrowBy({ observation_type: (value ?? null) as Schemas['TrackKind'] | null });
            }}
          />
          <Choice
            label={FILTERS.individuals}
            options={pairs(FILTER_CHOICES.individually_identified)}
            value={
              narrow.individually_identified === null
                ? undefined
                : String(narrow.individually_identified)
            }
            onChange={(value) => {
              narrowBy({ individually_identified: value === undefined ? null : value === 'true' });
            }}
          />
          <Choice
            label={FILTERS.where}
            options={Object.entries(WHERE).map(([value, label]) => ({ value, label }))}
            value={query.where}
            onChange={(where) => {
              onChange({ ...query, where: where as Schemas['SequenceWhere'] | undefined });
            }}
          />
          <Choice
            label={FILTERS.card}
            options={[...cards].map(([value, label]) => ({ value, label }))}
            value={query.card}
            onChange={(card) => {
              onChange({ ...query, card });
            }}
          />
          <Choice
            label={FILTERS.answeredBy}
            options={[...names.people].map(([value, each]) => ({ value, label: each.full_name }))}
            value={query.answeredBy}
            onChange={(answeredBy) => {
              onChange({ ...query, answeredBy });
            }}
          />
        </div>
      ) : null}
    </div>
  );
}
