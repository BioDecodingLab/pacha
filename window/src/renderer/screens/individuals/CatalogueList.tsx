/** The list of the catalogue: one group of cards per species, narrowed by characteristics. */

import type { ReactNode } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ChoiceChips } from '../../components/ChoiceChips.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { hashOf } from '../../shell/screen-route.ts';
import { SPECIES_SCREEN } from '../observation-fields/address.ts';
import { filterWords, type SpeciesGroup, type Summary, wordingsOf } from './catalogue-view.ts';
import { MediumPhoto } from './MediumPhoto.tsx';
import { TEXTS } from './texts.ts';

export interface CatalogueListProps {
  readonly member: PersonId;
  readonly coordinator: boolean;
  readonly groups: readonly SpeciesGroup[];
  readonly words: readonly string[];
  readonly onWords: (words: readonly string[]) => void;
  readonly onNew: () => void;
  readonly onOpen: (individual: string) => void;
}

/**
 * Draws the catalogue's list, a group per species.
 *
 * @param props - The groups, the filter's words and what a card or the new button does.
 * @returns The page of the list.
 */
export function CatalogueList(props: CatalogueListProps): ReactNode {
  const { member, coordinator, groups, words, onWords, onNew, onOpen } = props;
  const options = filterWords(groups);
  const shown = groups.filter((group) => !group.filteredOut);
  const found = shown.some((group) => group.individuals.length > 0);
  return (
    <div className="individuals">
      <PageHeader
        title={TEXTS.title}
        description={TEXTS.lead}
        actions={
          groups.length === 0 ? undefined : (
            <Button variant={ButtonVariant.Primary} icon={<Glyph name="plus" />} onClick={onNew}>
              {TEXTS.create}
            </Button>
          )
        }
      />
      {options.length === 0 ? null : (
        <div className="individuals__filter">
          <span aria-hidden="true">{`${TEXTS.filter}:`}</span>
          <ChoiceChips
            label={TEXTS.filter}
            options={options.map((word) => ({ value: word, label: word }))}
            value={words}
            onValueChange={onWords}
            tick
          />
        </div>
      )}
      {groups.length === 0 ? (
        // The catalogue is the expert's screen, so whoever reads this may list a species (D-284).
        <p className="individual-note">
          {TEXTS.noSpecies}{' '}
          <a className="individuals__link" href={hashOf(SPECIES_SCREEN)}>
            {TEXTS.toSpeciesList}
          </a>
        </p>
      ) : null}
      {words.length > 0 && !found ? <p className="individual-note">{TEXTS.noneMatch}</p> : null}
      {shown.map((group) => (
        <section key={group.species.id} className="individuals__group">
          <h2>
            {TEXTS.groupTitle(group.species.name, group.individuals.length)}
            {group.species.scientificName === null ? null : <em>{group.species.scientificName}</em>}
          </h2>
          {group.individuals.length === 0 ? (
            words.length === 0 ? (
              <p className="individual-note">{TEXTS.emptySpecies}</p>
            ) : null
          ) : (
            <ul className="individuals__cards">
              {group.individuals.map((individual) => (
                <Card
                  key={individual.individual}
                  member={member}
                  coordinator={coordinator}
                  individual={individual}
                  marks={wordingsOf(individual.characteristics, group.characteristics)}
                  onOpen={onOpen}
                />
              ))}
            </ul>
          )}
        </section>
      ))}
    </div>
  );
}

function Card({
  member,
  coordinator,
  individual,
  marks,
  onOpen,
}: {
  readonly member: PersonId;
  readonly coordinator: boolean;
  readonly individual: Summary;
  readonly marks: readonly string[];
  readonly onOpen: (individual: string) => void;
}): ReactNode {
  const photo = individual.best_photo;
  // The whole card opens the individual, through a button stretched over it, so that the card's
  // picture and texts stay outside the button's name.
  return (
    <li className="individual-card">
      <span className="individual-card__picture">
        {photo === null ? (
          <span className="individual-mark">{TEXTS.noPhoto}</span>
        ) : (
          <MediumPhoto
            member={member}
            coordinator={coordinator}
            short
            medium={photo.medium}
            state={photo.file_state}
            eraseReason={photo.erase_reason}
            label={TEXTS.mediumOf(individual.code)}
          />
        )}
      </span>
      <button
        type="button"
        className="individual-card__open"
        onClick={() => {
          onOpen(individual.individual);
        }}
      >
        <Badge tone={BadgeTone.Violet} icon={<Glyph name="fingerprint" />}>
          {individual.code}
        </Badge>
      </button>
      <span className="individual-card__marks">
        {marks.length === 0 ? TEXTS.noCharacteristics : marks.join(', ')}
      </span>
      <span className="individual-card__count">{TEXTS.sightingCount(individual.sightings)}</span>
    </li>
  );
}
