/**
 * The page of the observation fields of UC-43: an expert or a coordinator lists the fields,
 * creates one and changes it (frame 53:3441, D-801 and D-1117).
 *
 * The page keeps no rule of its own. The core judges names, dependencies and uses, and the page
 * words what it answers.
 */

import { type ReactNode, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { type SignedInPerson, useSignedInPerson } from '../../api/sign-in.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { ConfirmDialog, DialogTone } from '../../components/ConfirmDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { screenId } from '../../shell/navigation.ts';
import { open } from '../home/Cards.tsx';
import { SPECIES_SCREEN } from './address.ts';
import { type Field, isRestricted } from './calls.ts';
import { FieldDetail } from './FieldDetail.tsx';
import { NewFieldDialog } from './FieldDialogs.tsx';
import { type Changes, countChanges, NO_CHANGES, withoutDeleted } from './fields-view.ts';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';
import { useFields } from './use-fields.ts';
import './observation-fields.css';

/** What the page says after an act, until the next one. */
export interface Notice {
  readonly tone: 'success' | 'error';
  readonly message: string;
}

/** Draws what the last act said. */
export function ActNotice({ notice }: { readonly notice: Notice | undefined }): ReactNode {
  return notice === undefined ? null : (
    <Banner
      tone={notice.tone === 'error' ? BannerTone.Error : BannerTone.Success}
      icon={<Glyph name={notice.tone === 'error' ? 'warning-circle' : 'check-circle'} />}
      role={notice.tone === 'error' ? 'alert' : 'status'}
    >
      {notice.message}
    </Banner>
  );
}

function summaryOf(field: Field): string {
  const { item, view } = field;
  if (view.hidden) {
    return `${TEXTS.restricted} · ${TEXTS.hidden}`;
  }
  const kind = {
    'list of values': TEXTS.list,
    number: TEXTS.number,
    species: TEXTS.species,
    individual: TEXTS.individual,
  }[view.kind ?? 'list of values'];
  const count = item.current_values;
  // A restricted field says so in the place of its count (frame 925:134452).
  const counted = count === null || view.kind === 'number' ? '' : TEXTS.values(count);
  return [
    kind,
    view.fixed ? TEXTS.pacha : isRestricted(field) ? TEXTS.restricted : counted,
    view.retired === true ? TEXTS.retired : '',
    item.retired_values === null || item.retired_values === 0
      ? ''
      : TEXTS.retiredValues(item.retired_values),
  ]
    .filter(Boolean)
    .join(' · ');
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * @returns The screen.
 */
export function ObservationFieldsScreen(): ReactNode {
  return <ObservationFields person={useSignedInPerson()} />;
}

/**
 * Draws the observation fields, with the one that she selects.
 *
 * @param props - The person who uses PACHA, or none before she enters.
 * @returns The page.
 */
export function ObservationFields({
  person,
}: {
  readonly person: SignedInPerson | undefined;
}): ReactNode {
  const { api, member, coordinator, fields, reload } = useFields(person);
  const [selected, setSelected] = useState<string>();
  // The draft names its field, so that it never moves to the field that takes a deleted one's
  // place.
  const [edit, setEdit] = useState<{ readonly field: string; readonly changes: Changes }>();
  // Where she goes once she agrees to drop the draft.
  const [leaving, setLeaving] = useState<() => void>();
  const [creating, setCreating] = useState(false);
  const [notice, setNotice] = useState<Notice>();

  const header = <PageHeader title={TEXTS.title} description={TEXTS.description} />;
  if (person !== undefined && member === undefined) {
    return (
      <div className="fields-page">
        {header}
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {TEXTS.noRole}
        </Banner>
      </div>
    );
  }
  if (member === undefined || fields.kind !== 'ready') {
    return (
      <div className="fields-page">
        {header}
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

  const all = fields.value;
  // A list field that she can change opens first, since the species list has its own page.
  const current =
    all.find((each) => each.item.field === selected) ??
    all.find((each) => each.view.kind !== 'species' && !each.view.fixed) ??
    all.find((each) => each.view.kind !== 'species');
  const done = (message: string): void => {
    setNotice({ tone: 'success', message });
    reload();
  };
  const select = (id: string): void => {
    setSelected(id);
    setEdit(undefined);
    setNotice(undefined);
  };
  const asked = { api, member, fields: all };
  // The new field opens once the core says which one it added (UC-43 main-create.2).
  const showCreated = async (name: string): Promise<void> => {
    const read = await api.call('/annotation/get_observation_field_by_name', { member, name });
    if (read.outcome === CallOutcome.Done) {
      leaveBy(() => {
        setSelected(read.answer.field);
        setEdit(undefined);
      });
    }
  };
  const draft =
    edit !== undefined && edit.field === current?.item.field
      ? withoutDeleted(edit.changes, current.view.values)
      : NO_CHANGES;
  // Every way out of the field on view asks first when it would drop her unsaved draft.
  const leaveBy = (go: () => void): void => {
    if (countChanges(draft) > 0) {
      setLeaving(() => go);
    } else {
      go();
    }
  };

  return (
    <div className="fields-page">
      {header}
      <SegmentedControl
        label={TEXTS.tabsLabel}
        value="fields"
        onValueChange={(tab) => {
          if (tab !== 'fields') {
            leaveBy(() => {
              open(screenId(tab === 'individuals' ? 'individuos' : 'campanas'));
            });
          }
        }}
        options={[
          { value: 'fields', label: TEXTS.tabs.fields },
          { value: 'individuals', label: TEXTS.tabs.individuals },
          { value: 'campaigns', label: TEXTS.tabs.campaigns },
        ]}
      />
      <ActNotice notice={notice} />
      <div className="fields-columns">
        <section className="fields-card" aria-label={TEXTS.fields}>
          <CardHeader
            title={TEXTS.fields}
            subtitle={TEXTS.fieldsNote}
            icon={<Glyph name="list-checks" />}
            iconTone="success"
          />
          <ul className="fields-list">
            {all.map((each) => (
              <li key={each.item.field}>
                <button
                  type="button"
                  aria-current={each === current ? 'true' : undefined}
                  onClick={() => {
                    if (each !== current) {
                      leaveBy(() => {
                        if (each.view.kind === 'species') {
                          open(SPECIES_SCREEN);
                        } else {
                          select(each.item.field);
                        }
                      });
                    }
                  }}
                >
                  <span className="fields-value-name">{each.item.name}</span>{' '}
                  <span className="fields-value-note">{summaryOf(each)}</span>
                  {isRestricted(each) ? <Glyph name="lock" /> : null}
                </button>
              </li>
            ))}
          </ul>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="plus" />}
            onClick={() => {
              setCreating(true);
            }}
          >
            {TEXTS.newField}
          </Button>
        </section>
        {current === undefined ? null : (
          <FieldDetail
            key={current.item.field}
            field={current}
            asked={asked}
            coordinator={coordinator}
            draft={draft}
            onDraft={(changes) => {
              setSelected(current.item.field);
              setEdit({ field: current.item.field, changes });
            }}
            onLeave={leaveBy}
            onDone={done}
            onRefused={(message) => {
              setNotice({ tone: 'error', message });
              reload();
            }}
          />
        )}
      </div>
      {creating ? (
        <NewFieldDialog
          asked={asked}
          onClose={() => {
            setCreating(false);
          }}
          onCreated={(name) => {
            setCreating(false);
            done(TEXTS.created(name));
            void showCreated(name);
          }}
        />
      ) : null}
      <ConfirmDialog
        open={leaving !== undefined}
        onOpenChange={(next) => {
          if (!next) {
            setLeaving(undefined);
          }
        }}
        tone={DialogTone.Plain}
        icon={<Glyph name="warning" />}
        title={TEXTS.discardTitle}
        description={TEXTS.discardText}
        confirmLabel={TEXTS.discard}
        confirmIcon={<Glyph name="trash" />}
        onConfirm={() => {
          leaving?.();
          setLeaving(undefined);
        }}
      />
    </div>
  );
}
