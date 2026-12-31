/**
 * The cards of a card that PACHA already holds and the coordinator gives again (UC-14 V1).
 *
 * Step 2 names the files that PACHA copies again (V1.1), and the result names the sequences that
 * the import changed (V1.4), as frame 237:34873 writes them (D-1117).
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { usePeopleNames } from '../background-work/use-people-names.ts';
import { countLabel } from './format.ts';
import { AGAIN, SET_APART } from './texts.ts';

type Schemas = components['schemas'];

// The names of files that a card shows before it counts the rest, as the set-apart cards do.
const NAMES_SHOWN = 5;

/** What the list of files to copy again needs. */
export interface ToCopyCardProps {
  /** The files whose earlier copy failed its check or never happened. */
  readonly files: readonly Schemas['FileToCopy'][];
  /** The card's name. */
  readonly card: string;
}

/**
 * Draws the files that PACHA copies again, with how each earlier copy ended (UC-14 V1.1).
 *
 * @param props - The files and the card.
 * @returns The card.
 */
export function ToCopyCard({ files, card }: ToCopyCardProps): ReactNode {
  const failed = files.filter((file) => file.problem === 'FailedCheck').length;
  const hidden = files.length - NAMES_SHOWN;
  return (
    <section className="import-card" aria-label={AGAIN.card}>
      <CardHeader
        title={AGAIN.card}
        subtitle={AGAIN.cardSubtitle(card, files.length)}
        icon={<Glyph name="arrows-clockwise" />}
        iconTone={TileTone.Info}
      />
      <dl className="import-facts">
        <dt>{AGAIN.failed}</dt>
        <dd>{countLabel(failed)}</dd>
        <dt>{AGAIN.never}</dt>
        <dd>{countLabel(files.length - failed)}</dd>
      </dl>
      <ul className="import-files__list">
        {files.slice(0, NAMES_SHOWN).map(({ file }) => (
          <li key={file.file}>{file.file_name}</li>
        ))}
        {hidden > 0 ? <li className="import-files__more">{SET_APART.more(hidden)}</li> : null}
      </ul>
    </section>
  );
}

/** What the sequences that a repeated import changed need. */
export interface ChangedSequencesCardProps {
  /** The coordinator, who reads the list and the names of the authors. */
  readonly person: string;
  /** The card's folder, which names the card to the core. */
  readonly folder: string;
  /** What the repeated import created. */
  readonly result: Schemas['CardImportResult'];
}

/**
 * Reads and draws the sequences that the repeated import changed (UC-14 V1.4).
 *
 * @param props - The coordinator, the card's folder and the result of the import.
 * @returns The card, or the reason why PACHA could not read it.
 */
export function ChangedSequencesCard({
  person,
  folder,
  result,
}: ChangedSequencesCardProps): ReactNode {
  const api = useLocalApi();
  const loaded = useLoaded<readonly Schemas['ChangedSequence'][]>(async () => {
    const read = await api.call('/media/list_changed_sequences', {
      coordinator: person,
      card_label: folder,
      visit: result.visit.visit,
    });
    return read.outcome === CallOutcome.Done
      ? { kind: 'ready', value: read.answer }
      : { kind: 'failed', message: AGAIN.unread };
  }, `${result.card}:${result.visit.visit}`);
  const sequences = loaded.kind === 'ready' ? loaded.value : [];
  const authors = [...new Set(sequences.flatMap((sequence) => sequence.authors))];
  const nameOf = usePeopleNames(person, authors);

  if (loaded.kind === 'loading') {
    return null;
  }
  if (loaded.kind === 'failed') {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
        {loaded.message}
      </Banner>
    );
  }
  const made = sequences.filter((sequence) => sequence.is_new).length;
  const answered = sequences.filter((sequence) => sequence.carries_answers).length;
  const names = authors.flatMap((author) => nameOf(author) ?? []);
  // The models run again on the changed sequences (UC-14 V1, D-833), and only where the
  // organisation has a model. The result names the card's latest run, which covers only the new
  // sequences, so the count comes from the changed ones.
  const reruns = result.classification.models.length > 0 && sequences.length > 0;
  return (
    <section className="import-card" aria-label={AGAIN.sequences}>
      <CardHeader
        title={AGAIN.sequences}
        {...(reruns ? { subtitle: AGAIN.modelsAgain(sequences.length) } : {})}
        icon={<Glyph name="film" />}
        iconTone={TileTone.Violet}
      />
      <p className="import-card__text">{AGAIN.counts(sequences.length - made, made)}</p>
      {answered === 0 ? null : (
        <p className="import-card__text">
          {AGAIN.answered(
            answered,
            // A list with a name still to come would read as if it were complete.
            names.length === authors.length && names.length > 0
              ? AGAIN.authors(names)
              : AGAIN.authorsUnknown(authors.length),
          )}
        </p>
      )}
      <ul className="import-sequences">
        {sequences.map((sequence, index) => (
          <li key={sequence.sequence}>
            <a className="import-link" href={`#/secuencias/${sequence.sequence}`}>
              {AGAIN.sequence(index + 1)}
            </a>
            {` · ${sequence.is_new ? AGAIN.made : AGAIN.changed}`}
            {sequence.carries_answers ? ` · ${AGAIN.withAnswers}` : ''}
          </li>
        ))}
      </ul>
    </section>
  );
}
