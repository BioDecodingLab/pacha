/**
 * The page of the species list of UC-43: the tree of genera and species, the entries shown
 * first, and the import of the organisation's table (frame 70:6159, V2, V3, V4, E2).
 *
 * A species changes at once, since each act on it is a signed change of its own, while a list
 * field keeps a draft.
 */

import { type ReactNode, useMemo, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { type SignedInPerson, useSignedInPerson } from '../../api/sign-in.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { type Asked, exceptionOf, explain, type Field } from './calls.ts';
import { AddValueDialog, RegroupDialog, TableDialog, ValueDialog } from './FieldDialogs.tsx';
import {
  type Changes,
  generaOf,
  namesOfDraft,
  NO_CHANGES,
  rankOf,
  type Value,
} from './fields-view.ts';
import { ActNotice, type Notice } from './ObservationFields.tsx';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';
import { useFields } from './use-fields.ts';
import { useRemovals } from './use-removals.tsx';
import './observation-fields.css';

type Dialog =
  | { readonly kind: 'value'; readonly value: Value }
  | { readonly kind: 'add' | 'table' | 'regroup' };

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * @returns The screen.
 */
export function SpeciesListScreen(): ReactNode {
  return <SpeciesList person={useSignedInPerson()} />;
}

/**
 * Draws the organisation's species list.
 *
 * @param props - The person who uses PACHA, or none before she enters.
 * @returns The page.
 */
export function SpeciesList({
  person,
}: {
  readonly person: SignedInPerson | undefined;
}): ReactNode {
  const { api, member, fields, reload } = useFields(person);
  const [notice, setNotice] = useState<Notice>();
  // The frame appends this to the route's «Organización › Ajustes › Campos de observación».
  const bar = useMemo(() => ({ crumbs: [{ label: TEXTS.speciesCrumb }] }), []);
  useScreenBar(bar);

  if (person !== undefined && member === undefined) {
    return (
      <div className="fields-page">
        <PageHeader title={TEXTS.speciesTitle} />
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {TEXTS.noRole}
        </Banner>
      </div>
    );
  }
  const all = fields.kind === 'ready' ? fields.value : [];
  const species = all.find((each) => each.view.kind === 'species');
  if (member === undefined || species === undefined) {
    return (
      <div className="fields-page">
        <PageHeader title={TEXTS.speciesTitle} />
        {fields.kind === 'failed' ? (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
            {fields.message}
          </Banner>
        ) : (
          <p role="status">{TEXTS.loading}</p>
        )}
      </div>
    );
  }
  return (
    <Species
      species={species}
      asked={{ api, member, fields: all, field: species.item.field }}
      notice={notice}
      onDone={(message) => {
        setNotice({ tone: 'success', message });
        reload();
      }}
      onRefused={(message) => {
        setNotice({ tone: 'error', message });
        reload();
      }}
    />
  );
}

// One line of the tree. A retired entry says how many answers still read it, and has no star,
// since no annotator is offered it (D-241; frame 70:6159).
function SpeciesEntry({
  value,
  editable,
  onOpen,
  onStar,
}: {
  readonly value: Value;
  readonly editable: boolean;
  readonly onOpen: () => void;
  readonly onStar: () => void;
}): ReactNode {
  const scientific = value.scientific_name ?? value.name;
  const retired = value.status === 'Retired';
  return (
    <li data-first={value.shown_first && !retired}>
      <button type="button" className="fields-entry" onClick={onOpen}>
        <span className="fields-value-name">{scientific}</span>
        <span className="fields-value-note">
          {[
            value.name,
            value.earlier_names.length === 0 ? '' : TEXTS.earlier(value.earlier_names.join(', ')),
            retired ? TEXTS.retiredAnswers(value.answers) : TEXTS.answers(value.answers),
          ]
            .filter(Boolean)
            .join(' · ')}
        </span>
      </button>
      {retired ? (
        <Badge tone={BadgeTone.Neutral}>{TEXTS.retired}</Badge>
      ) : (
        <>
          <RankBadge name={scientific} />
          <button
            type="button"
            className="fields-star"
            aria-pressed={value.shown_first}
            aria-label={TEXTS.showFirst(value.name)}
            disabled={!editable}
            onClick={onStar}
          >
            <Glyph name="star" />
          </button>
        </>
      )}
    </li>
  );
}

// The rank that the name shows, since no read gives the rank of a species list entry.
function RankBadge({ name }: { readonly name: string }): ReactNode {
  const rank = rankOf(name);
  return rank === null ? null : (
    <Badge tone={rank === 'species' ? BadgeTone.Success : BadgeTone.Violet}>
      {TEXTS.ranks[rank]}
    </Badge>
  );
}

function Species({
  species,
  asked,
  notice,
  onDone,
  onRefused,
}: {
  readonly species: Field;
  readonly asked: Asked;
  readonly notice: Notice | undefined;
  readonly onDone: (message: string) => void;
  readonly onRefused: (message: string) => void;
}): ReactNode {
  const [query, setQuery] = useState('');
  const [dialog, setDialog] = useState<Dialog>();
  const removals = useRemovals(asked, onDone, onRefused);
  const { values, fixed, hidden } = species.view;
  // Annotators are offered no retired species, so none shows among those seen first (D-241).
  const first = values.filter((value) => value.shown_first && value.status !== 'Retired');
  const genera = generaOf(values, query);
  const editable = !fixed && !hidden;
  const answerTakes = species.view.several_values === true ? TEXTS.severalValues : TEXTS.oneValue;

  const close = (): void => {
    setDialog(undefined);
  };

  // A species act is saved at once; the dialog shows why the core refused it.
  const commit = async (
    changes: Partial<Changes>,
    names: readonly string[],
  ): Promise<string | undefined> => {
    const result = await asked.api.call('/annotation/update_observation_field', {
      member: asked.member,
      field: species.item.field,
      changes: { ...NO_CHANGES, ...changes },
    });
    if (result.outcome !== CallOutcome.Done) {
      const refusal = await explain({ ...asked, names }, result);
      if (exceptionOf(result) !== 'FieldChangedMeanwhile') {
        return refusal;
      }
      // Her form holds the list as it was, so it closes and the list is read again (E4).
      close();
      onRefused(refusal);
      return undefined;
    }
    close();
    onDone(TEXTS.saved(species.item.name));
    return undefined;
  };

  const markFirst = async (value: Value): Promise<void> => {
    const marked = values
      .filter((each) => (each.value === value.value ? !each.shown_first : each.shown_first))
      .map((each) => each.value);
    const result = await asked.api.call('/annotation/mark_values_shown_first', {
      member: asked.member,
      field: species.item.field,
      values: marked,
    });
    if (result.outcome === CallOutcome.Done) {
      onDone(TEXTS.saved(species.item.name));
    } else {
      onRefused(await explain(asked, result));
    }
  };

  return (
    <div className="fields-page">
      <PageHeader
        title={TEXTS.speciesTitle}
        description={TEXTS.speciesDescription}
        actions={
          editable ? (
            <>
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="upload" />}
                onClick={() => {
                  setDialog({ kind: 'table' });
                }}
              >
                {TEXTS.importButton}
              </Button>
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name="plus" />}
                onClick={() => {
                  setDialog({ kind: 'add' });
                }}
              >
                {TEXTS.newValue}
              </Button>
            </>
          ) : undefined
        }
      />
      <ActNotice notice={notice} />
      {hidden ? (
        <Banner tone={BannerTone.Info} icon={<Glyph name="lock" />}>
          {TEXTS.hiddenField}
        </Banner>
      ) : (
        <div className="fields-columns fields-columns--species">
          <section className="fields-card" aria-label={TEXTS.taxonomy}>
            <CardHeader
              title={TEXTS.taxonomy}
              subtitle={TEXTS.taxonomyNote(values.length)}
              icon={<Glyph name="merge" />}
              iconTone="success"
            />
            <p className="fields-note">
              {species.view.description === null
                ? answerTakes
                : TEXTS.fieldRecords(species.view.description, answerTakes)}
            </p>
            <div className="fields-search">
              <SearchField
                label={TEXTS.search}
                value={query}
                onChange={(event) => {
                  setQuery(event.target.value);
                }}
              />
            </div>
            {values.length === 0 ? <p className="fields-note">{TEXTS.noValues}</p> : null}
            {values.length > 0 && genera.length === 0 ? (
              <p className="fields-note">{TEXTS.noMatch}</p>
            ) : null}
            <ul className="fields-tree">
              {genera.map(({ genus, species: entries, isGenus }) => (
                <li key={genus}>
                  <span className="fields-genus">
                    {genus}
                    {isGenus ? <Badge tone={BadgeTone.Info}>{TEXTS.ranks.genus}</Badge> : null}
                  </span>
                  <ul>
                    {entries.map((value) => (
                      <SpeciesEntry
                        key={value.value}
                        value={value}
                        editable={editable}
                        onOpen={() => {
                          setDialog({ kind: 'value', value });
                        }}
                        onStar={() => void markFirst(value)}
                      />
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </section>
          <div className="fields-detail">
            <section className="fields-card" aria-label={TEXTS.first}>
              <CardHeader
                title={TEXTS.first}
                subtitle={TEXTS.firstNote}
                icon={<Glyph name="star" />}
                iconTone="warning"
              />
              {first.length === 0 ? <p className="fields-note">{TEXTS.noneFirst}</p> : null}
              <ol className="fields-first">
                {first.map((value, place) => (
                  <li key={value.value}>
                    <span className="fields-number">{place + 1}</span>
                    <span className="fields-names">
                      <span className="fields-value-name">{value.name}</span>
                      <span className="fields-value-note">{value.scientific_name}</span>
                    </span>
                    <RankBadge name={value.scientific_name ?? value.name} />
                  </li>
                ))}
              </ol>
            </section>
            <section className="fields-card" aria-label={TEXTS.changes}>
              <CardHeader
                title={TEXTS.changes}
                subtitle={TEXTS.changesNote}
                icon={<Glyph name="merge" />}
                iconTone="violet"
              />
              <p className="fields-note">{TEXTS.changesText}</p>
              {editable ? (
                <Button
                  variant={ButtonVariant.Text}
                  icon={<Glyph name="scissors" />}
                  onClick={() => {
                    setDialog({ kind: 'regroup' });
                  }}
                >
                  {TEXTS.split}
                </Button>
              ) : null}
            </section>
          </div>
        </div>
      )}
      {removals.dialog}
      {dialog?.kind === 'value' ? (
        <ValueDialog
          value={dialog.value}
          staged={[]}
          retiring={false}
          onClose={close}
          onCommit={(texts) => {
            // A species that she leaves as it is gets no signed change.
            if (texts.length === 0) {
              close();
              return Promise.resolve(undefined);
            }
            return commit(
              { text_changes: texts },
              texts.filter((each) => each.purpose === 'name').map((each) => each.text),
            );
          }}
          onRetire={() => {
            const { value } = dialog;
            close();
            removals.askRetire(value.value, value.name, () => {
              void commit({ retired_values: [value.value] }, []).then((refusal) => {
                if (refusal !== undefined) {
                  onRefused(refusal);
                }
              });
            });
          }}
          onRestore={close}
          onDelete={() => {
            const { value } = dialog;
            close();
            removals.askDelete(value.value, value.name);
          }}
        />
      ) : null}
      {dialog?.kind === 'add' ? (
        <AddValueDialog
          species
          terms={false}
          onClose={close}
          onCommit={(value) => commit({ added_values: [value] }, namesOfDraft(value))}
        />
      ) : null}
      {dialog?.kind === 'table' ? (
        <TableDialog
          field={species}
          asked={asked}
          onClose={(added) => {
            close();
            if (added) {
              onDone(TEXTS.saved(species.item.name));
            }
          }}
        />
      ) : null}
      {dialog?.kind === 'regroup' ? (
        <RegroupDialog
          field={species}
          asked={asked}
          onClose={close}
          onDone={(message) => {
            close();
            onDone(message);
          }}
        />
      ) : null}
    </div>
  );
}
