/**
 * A fake core that keeps an invented catalogue in memory and answers as the core does for UC-49,
 * for the stories and the component tests. Every person, code and place is invented (D-1082).
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { personId } from '../../api/current-person.tsx';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import type { PhotoTools } from './photo-tools.ts';

type Schemas = components['schemas'];

/** A plain picture of an animal, so that a story draws a photo. */
export const PICTURE =
  'iVBORw0KGgoAAAANSUhEUgAAAEAAAAAoCAIAAADBrGu-AAAAlUlEQVR42u3YwQ3AIAiFYcbpoceO6QwdwCl77RGs6KP5E44m8qkJoN29lQ4DAAAAAAAAAAAA8FvAdR7v8K_0RC7AufFA3nMlNnacs1L_zrApj2EjQw4QNSgCQgYTzD5kEL0BvwGAIEDHkFWJawCqFDVvN1oesN6QMg8UqMQKhvSJTL0b3cXYMxOLTmRrJPxKAAAAoLcHJwNX223vVnAAAAAASUVORK5CYII';

export const EXPERT: SignedInPerson = {
  person: personId('00000000-0000-4000-8000-000000000001'),
  organisation: '00000000-0000-4000-8000-0000000000aa',
  organisationName: 'La organización',
  displayName: 'Beatriz Lozano',
  roles: ['expert'],
  thisComputer: 'computer-of-the-story',
};

/** An expert who also coordinates, and so opens a file that the others cannot. */
export const EXPERT_COORDINATOR: SignedInPerson = { ...EXPERT, roles: ['expert', 'coordinator'] };

export const ANNOTATOR: SignedInPerson = { ...EXPERT, roles: ['annotator'] };

export const BEAR = 'species-bear';
export const TAPIR = 'species-tapir';
const DEER = 'species-deer';

/** The tools of a computer whose files all decode, except those whose name says they are damaged. */
export const FAKE_TOOLS: PhotoTools = {
  pathOf: (file) => `/discos/antiguo/${file.name}`,
  decodes: (file) => Promise.resolve(!file.name.includes('dañada')),
};

type Characteristic = Schemas['CharacteristicView'];
type Sighting = Schemas['SightingView'];
type Photo = Schemas['PhotoView'];
type FileState = Schemas['FileState'];

interface Kept {
  individual: string;
  species: string;
  code: string;
  description: string;
  characteristics: string[];
  /** The reference photos in the order they were added, the oldest first. */
  photos: Photo[];
  version: number;
  sightings: Sighting[];
  pending: number;
  corrected: boolean;
  removed: boolean;
  /** True for one that left the catalogue because an expert merged it into another. */
  merged?: boolean;
}

const photo = (medium: string, flank: 'left' | 'right', best = false): Photo => ({
  medium,
  flank,
  best,
  file_public: true,
  file_state: 'available',
  erase_reason: null,
});

const sighting = (
  track: string,
  station: string,
  seenAt: string,
  media: number,
  here = true,
): Sighting => ({
  track,
  station,
  seen_at: seenAt,
  height_band: { from_metres: 3000, to_metres: 3500 },
  media: Array.from({ length: media }, (_, index) => ({
    medium: `${track}-${String(index)}`,
    file_state: 'available',
    erase_reason: null,
    on_this_computer: here,
  })),
});

const startingLists = (): Map<string, Characteristic[]> =>
  new Map([
    [
      BEAR,
      [
        { characteristic: 'char-spectacles', wording: 'marcas de anteojos pálidas' },
        { characteristic: 'char-ear', wording: 'mancha en la oreja' },
      ],
    ],
    [TAPIR, [{ characteristic: 'char-scar', wording: 'cicatriz en el lomo' }]],
  ]);

function startingCatalogue(): Kept[] {
  const base = { version: 1, pending: 0, corrected: false, removed: false };
  return [
    {
      ...base,
      individual: 'oso-1',
      species: BEAR,
      code: 'Oso andino 1',
      description: 'Marca blanca en V en el pecho.',
      characteristics: ['char-spectacles'],
      photos: [photo('photo-1-left', 'left'), photo('photo-1-right', 'right', true)],
      version: 2,
      pending: 1,
      sightings: [
        sighting('t1', 'EST07', '2026-03-10T20:34:00Z', 3),
        sighting('t2', 'EST13', '2026-02-22T11:12:00Z', 3),
        sighting('t3', 'EST03', '2026-01-03T23:47:00Z', 1),
        sighting('t4', 'EST04', '2025-11-14T10:58:00Z', 3),
      ],
    },
    {
      ...base,
      individual: 'oso-2',
      species: BEAR,
      code: 'Oso andino 2',
      description: 'Mancha partida junto al ojo.',
      characteristics: ['char-ear'],
      photos: [photo('photo-2-left', 'left', true)],
      sightings: [sighting('t5', 'EST07', '2026-04-01T14:00:00Z', 2)],
    },
    {
      ...base,
      individual: 'oso-3',
      species: BEAR,
      code: 'Oso andino 3',
      description: 'Sin marca de pecho visible.',
      characteristics: [],
      photos: [],
      corrected: true,
      sightings: [],
    },
    {
      ...base,
      individual: 'tapir-1',
      species: TAPIR,
      code: 'Tapir 1',
      description: 'Cicatriz larga en el lomo.',
      characteristics: ['char-scar'],
      photos: [photo('photo-t-left', 'left', true)],
      sightings: [sighting('t6', 'EST02', '2026-05-16T15:00:00Z', 2)],
    },
  ];
}

const value = (species: string, name: string, scientificName: string) => ({
  value: species,
  name,
  scientific_name: scientificName,
  earlier_names: [],
  name_translations: [],
  definitions: [],
  camtrap_term: null,
  status: 'Current' as const,
  shown_first: false,
  answers: 0,
  identified_individually: false,
});

const SPECIES_FIELD: Schemas['ObservationFieldView'] = {
  field: 'field-species',
  name: 'Especie',
  hidden: false,
  name_translations: [],
  description: null,
  kind: 'species',
  several_values: false,
  answer_granularity: null,
  unit: null,
  range: null,
  tolerance: null,
  depends_on: [],
  retired: false,
  fixed: true,
  readers: null,
  values: [
    value(BEAR, 'Oso andino', 'Tremarctos ornatus'),
    value(TAPIR, 'Tapir de montaña', 'Tapirus pinchaque'),
    value(DEER, 'Venado', 'Odocoileus virginianus'),
  ],
};

const done = <P extends OperationPath>(answer: unknown): OperationResult<P> =>
  ({ outcome: CallOutcome.Done, answer }) as OperationResult<P>;

const refused = <P extends OperationPath>(status: number, exception?: string) =>
  ({
    outcome: CallOutcome.Refused,
    refusal: { status, body: exception === undefined ? {} : { exception } },
  }) as unknown as OperationResult<P>;

/** The fake core, whose switches stand for what another computer or the network does. */
export class FakeCatalogue extends FakeLocalApi {
  readonly individuals = startingCatalogue();
  readonly lists = startingLists();
  /** The species identified individually, of those that the species field holds. */
  identified: readonly string[] = [BEAR, TAPIR];
  /** Another computer's change reaches the core before the next update. */
  changedMeanwhile = false;
  /** The cloud store cannot be reached, so a medium that is not here cannot be read. */
  offline = false;
  /** The person who looks also coordinates. */
  coordinator = false;
  /** The files that the cloud store no longer gives, whatever the connection. */
  readonly gone = new Set<string>();
  /** The media that are clips rather than photos. */
  readonly clips = new Set<string>();
  /** The core has not built the reads of observation fields yet. */
  notBuilt = false;
  /** The operations that the core refuses, with the contract's exception or, without one, a 503. */
  readonly refusing = new Map<OperationPath, string | undefined>();
  readonly #held = new Map<string, Promise<void>>();

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    void super.call(path, input);
    const answer = (): OperationResult<P> => {
      if (this.refusing.has(path)) {
        const exception = this.refusing.get(path);
        return refused<P>(exception === undefined ? 503 : 409, exception);
      }
      return this.answerOf<P>(path, input);
    };
    const held = this.#held.get(path);
    return held === undefined ? Promise.resolve(answer()) : held.then(answer);
  }

  /** Keeps the answers of an operation back until the returned function releases them. */
  hold(path: OperationPath): () => void {
    let release = (): void => undefined;
    this.#held.set(
      path,
      new Promise((resolve) => {
        release = resolve;
      }),
    );
    return () => {
      this.#held.delete(path);
      release();
    };
  }

  /** The individual of an identifier, which a test reads to see what an act left. */
  kept(individual: string): Kept {
    const found = this.individuals.find((each) => each.individual === individual);
    if (found === undefined) {
      throw new Error(`The fake catalogue holds no individual ${individual}.`);
    }
    return found;
  }

  private answerOf<P extends OperationPath>(
    path: OperationPath,
    sent: Record<string, unknown>,
  ): OperationResult<P> {
    const species = sent['species'] as string;
    switch (path) {
      case '/annotation/list_observation_fields':
        return this.notBuilt
          ? refused<P>(501)
          : done<P>([
              {
                field: SPECIES_FIELD.field,
                name: 'Especie',
                hidden: false,
                current_values: 3,
                retired_values: 0,
              },
            ]);
      case '/annotation/get_observation_field':
        return done<P>({
          ...SPECIES_FIELD,
          values: SPECIES_FIELD.values.map((each) => ({
            ...each,
            identified_individually: this.identified.includes(each.value),
          })),
        });
      case '/annotation/list_characteristics':
        return this.identified.includes(species)
          ? done<P>([...(this.lists.get(species) ?? [])])
          : refused<P>(404);
      case '/annotation/list_individuals':
        return done<P>(this.listed(species, sent['characteristics'] as string[]));
      case '/annotation/get_individual':
        return done<P>(this.viewOf(this.kept(sent['individual'] as string)));
      case '/annotation/get_individual_detail':
        return done<P>(this.detailOf(this.kept(sent['individual'] as string)));
      case '/annotation/get_individual_by_code':
        return done<P>(this.viewOf(this.holder(species, sent['code'] as string)));
      case '/annotation/get_code_proposal': {
        const holder = this.holder(species, sent['code'] as string);
        const gone = holder.merged === true ? 'Merged' : 'Deleted';
        return done<P>({
          taken: sent['code'],
          held_by: holder.removed ? gone : 'Confirmed',
          proposed: this.nextCode(species),
        });
      }
      case '/annotation/create_individual':
        return this.create<P>(sent['draft'] as Schemas['IndividualDraft']);
      case '/annotation/update_individual':
        return this.update<P>(sent['change'] as Schemas['IndividualChange']);
      case '/annotation/get_individual_use': {
        const found = this.kept(sent['individual'] as string);
        return done<P>({ sightings: found.sightings.length, answers_that_count: found.pending });
      }
      case '/annotation/delete_individual':
        this.kept(sent['individual'] as string).removed = true;
        return done<P>(undefined);
      case '/annotation/get_individual_removal': {
        const found = this.kept(sent['individual'] as string);
        return done<P>({ code: found.code, species_corrected: found.corrected });
      }
      case '/annotation/create_characteristic':
        return this.addWording<P>(species, sent['wording'] as string);
      case '/annotation/update_characteristic':
        return this.correct<P>(sent['characteristic'] as string, sent['wording'] as string);
      case '/media/get_medium':
        return this.medium<P>(sent['medium'] as string);
      default:
        return refused<P>(500);
    }
  }

  private listed(species: string, chosen: readonly string[]) {
    return this.individuals
      .filter((each) => each.species === species && !each.removed)
      .filter((each) => chosen.every((id) => each.characteristics.includes(id)))
      .map((each) => ({
        individual: each.individual,
        code: each.code,
        characteristics: each.characteristics,
        best_photo: this.viewOf(each).photos[0] ?? null,
        sightings: each.sightings.length,
      }));
  }

  // As the core does, the view lists the marked photo first and then the newest first.
  private viewOf(found: Kept): Schemas['IndividualView'] {
    const newest = [...found.photos].reverse();
    return {
      individual: found.individual,
      species: found.species,
      code: found.code,
      description: found.description,
      characteristics: [...found.characteristics],
      photos: newest.sort((a, b) => Number(b.best) - Number(a.best)),
      version: found.version,
    };
  }

  // As the core does, the sightings come oldest first, and a flank that never had a photo counts
  // as one without a photo to open.
  private detailOf(found: Kept): Schemas['IndividualDetail'] {
    const openable: readonly FileState[] = this.coordinator
      ? ['available', 'in the recycle bin', 'retained']
      : ['available'];
    const open = (flank: 'left' | 'right'): boolean =>
      found.photos.some((p) => p.flank === flank && openable.includes(p.file_state));
    return {
      view: this.viewOf(found),
      sightings: [...found.sightings].sort((a, b) => a.seen_at.localeCompare(b.seen_at)),
      sequences_with_pending_answers: found.pending,
      flanks_without_photo: (['left', 'right'] as const).filter((flank) => !open(flank)),
    };
  }

  private holder(species: string, code: string): Kept {
    const found = this.individuals.find((each) => each.species === species && each.code === code);
    if (found === undefined) {
      throw new Error(`No individual holds the code ${code}.`);
    }
    return found;
  }

  private nextCode(species: string): string {
    const stem = species === BEAR ? 'Oso andino' : 'Tapir';
    const used = this.individuals.filter((each) => each.species === species).length;
    return `${stem} ${String(used + 1)}`;
  }

  private create<P extends OperationPath>(draft: Schemas['IndividualDraft']): OperationResult<P> {
    if (this.individuals.some((e) => e.species === draft.species && e.code === draft.code)) {
      return refused<P>(409, 'IndividualCodeTaken');
    }
    const individual = `new-${String(this.individuals.length)}`;
    this.individuals.push({
      individual,
      species: draft.species,
      code: draft.code,
      description: draft.description,
      characteristics: [...draft.characteristics],
      photos: draft.photos.map((upload, index) =>
        photo(`${individual}-${String(index)}`, upload.flank),
      ),
      version: 1,
      sightings: [],
      pending: 0,
      corrected: false,
      removed: false,
    });
    return done<P>(undefined);
  }

  private update<P extends OperationPath>(change: Schemas['IndividualChange']): OperationResult<P> {
    const found = this.kept(change.individual);
    if (this.changedMeanwhile) {
      this.changedMeanwhile = false;
      found.characteristics = ['char-ear'];
      found.version += 1;
    }
    if (found.version !== change.based_on_version) {
      return refused<P>(409, 'IndividualChangedMeanwhile');
    }
    found.description = change.description ?? found.description;
    found.characteristics = [...(change.characteristics ?? found.characteristics)];
    found.photos = found.photos.filter((p) => !change.replaced.includes(p.medium));
    for (const upload of change.photos) {
      // A photo of a person is not public, so the page can say so (D-961).
      found.photos.push({
        ...photo(`${found.individual}-${upload.file}`, upload.flank),
        file_public: !upload.file.includes('persona'),
      });
    }
    if (change.best !== null) {
      found.photos = found.photos.map((p) => ({ ...p, best: p.medium === change.best }));
    }
    found.version += 1;
    return done<P>(undefined);
  }

  private addWording<P extends OperationPath>(
    species: string,
    wording: string,
  ): OperationResult<P> {
    const list = this.lists.get(species) ?? [];
    if (list.some((entry) => entry.wording === wording)) {
      return refused<P>(409, 'CharacteristicAlreadyListed');
    }
    this.lists.set(species, [...list, { characteristic: `char-${wording}`, wording }]);
    return done<P>(undefined);
  }

  private correct<P extends OperationPath>(
    characteristic: string,
    wording: string,
  ): OperationResult<P> {
    for (const [species, list] of this.lists) {
      this.lists.set(
        species,
        list.map((entry) =>
          entry.characteristic === characteristic ? { characteristic, wording } : entry,
        ),
      );
    }
    return done<P>(undefined);
  }

  // As the core does, get_medium never refuses a file that it cannot give: it answers with no
  // content and `opens` false, and it withholds an erased file, or one in «Papelera» from a person
  // who does not coordinate.
  private medium<P extends OperationPath>(medium: string): OperationResult<P> {
    const media = this.individuals.flatMap((each) => [
      ...each.photos,
      ...each.sightings.flatMap((s) => s.media),
    ]);
    const found = media.find((each) => each.medium === medium);
    const state = found?.file_state;
    if (state === 'erased' || (state === 'in the recycle bin' && !this.coordinator)) {
      return done<P>({ medium, kind: null, content: null, opens: false });
    }
    const away = found !== undefined && 'on_this_computer' in found && !found.on_this_computer;
    const unreached = this.offline && away;
    const kind = this.clips.has(medium) ? 'clip' : 'still';
    // A file that the cloud store no longer has leaves the local copy that does not open.
    const opens = !unreached && !this.gone.has(medium);
    return done<P>({ medium, kind, content: unreached ? null : PICTURE, opens });
  }
}
