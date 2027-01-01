/**
 * The detail of one field: its name, kind and values, the draft of its changes with their
 * preview, and the acts on it (UC-43 main-update, main-delete, main-retrieve, V1, V4, V5, V7,
 * E2, E4, E9 and E11; frame 53:3441).
 */

import { type ReactNode, useState } from 'react';

import { useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { type Language, PAGE_LANGUAGE, pageLocale } from '../../language.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { ChoiceChips } from '../../components/ChoiceChips.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import { LaterPart, useIsLater } from '../../shell/later-parts.ts';
import { screenId } from '../../shell/navigation.ts';
import { open } from '../home/Cards.tsx';
import { type Asked, exceptionOf, explain, type Field, isRestricted } from './calls.ts';
import { AddValueDialog, RegroupDialog, TableDialog, ValueDialog } from './FieldDialogs.tsx';
import {
  type Changes,
  countChanges,
  nameIn,
  NO_CHANGES,
  namesGiven,
  originalLanguage,
  OTHER_LANGUAGE,
  type Value,
} from './fields-view.ts';
import { ReadersDialog, RestrictDialog } from './RestrictDialogs.tsx';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';
import { useRemovals } from './use-removals.tsx';

/** The dialog that is open over the detail. */
type Dialog =
  | { readonly kind: 'value'; readonly value: Value }
  | { readonly kind: 'add' | 'table' | 'regroup' | 'restrict' | 'readers' };

interface Preview {
  readonly values: readonly { readonly name: string; readonly definition: string | null }[];
}

/** What the page gives the detail of one field. */
export interface FieldDetailProps {
  readonly field: Field;
  readonly asked: Asked;
  readonly coordinator: boolean;
  readonly draft: Changes;
  readonly onDraft: (next: Changes) => void;
  /** Goes elsewhere, after asking her when a draft would be dropped. */
  readonly onLeave: (go: () => void) => void;
  /** Says what happened and reads the fields again. */
  readonly onDone: (message: string) => void;
  readonly onRefused: (message: string) => void;
}

// A rewritten field text replaces the earlier draft of the same text in that language, and
// writing the saved text back takes the change away.
function rewritten(
  draft: Changes,
  purpose: 'name' | 'description',
  language: Language,
  text: string,
  current: string,
): Changes {
  const others = draft.text_changes.filter(
    (each) => !(each.value === null && each.purpose === purpose && each.language === language),
  );
  return {
    ...draft,
    text_changes: text === current ? others : [...others, { language, purpose, text, value: null }],
  };
}

function textOf(draft: Changes, purpose: string, language: Language, current: string): string {
  return (
    draft.text_changes.find(
      (each) => each.value === null && each.purpose === purpose && each.language === language,
    )?.text ?? current
  );
}

// The name that the draft gives a value in its original language, or else its saved name.
function shownName(draft: Changes, value: Value): string {
  const renamed = draft.text_changes.find(
    (each) =>
      each.value === value.value &&
      each.purpose === 'name' &&
      each.language === originalLanguage(value.name_translations),
  );
  return renamed?.text ?? value.name;
}

// The definition that the page shows for a value: its own language's, or else the original.
function definitionOf(value: Value): string | null {
  return (
    value.definitions.find((each) => each.language === PAGE_LANGUAGE)?.text ??
    value.definitions[0]?.text ??
    null
  );
}

// What the row of a value that the draft adds says: its other name and its definition.
function addedNote(value: Changes['added_values'][number]): string {
  return [
    TEXTS.added,
    ...value.name_translations.map((each) => TEXTS.inOther(each.text)),
    ...value.definitions.map((each) => TEXTS.quoted(each.text)),
  ].join(' · ');
}

/**
 * Draws one field, with its draft.
 *
 * @param props - The field, the draft that the page keeps and what the acts report.
 * @returns The card of the field, its preview and the bar of unsaved changes.
 */
export function FieldDetail({
  field,
  asked,
  coordinator,
  draft,
  onDraft,
  onLeave,
  onDone,
  onRefused,
}: FieldDetailProps): ReactNode {
  const { view, item } = field;
  const context: Asked = { ...asked, field: item.field };
  const [dialog, setDialog] = useState<Dialog>();
  // Nobody can restrict a field until the core builds the acts of the mark (D-1114).
  const marksLater = useIsLater(LaterPart.FieldRestriction);
  const removals = useRemovals(context, onDone, onRefused);
  const fixed = view.fixed;
  const editable = !fixed && !view.hidden && view.retired !== true;
  const takesValues = view.kind === 'list of values';
  const changes = countChanges(draft);
  // The language of the field's name and of what it records (D-807).
  const original = originalLanguage(view.name_translations);
  const name = textOf(draft, 'name', original, view.name);
  const recorded = view.description ?? '';
  const description = textOf(draft, 'description', original, recorded);
  const draftContext: Asked = {
    ...context,
    names: namesGiven(draft),
    dependsOn: draft.depends_on ?? view.depends_on,
  };

  // The preview of a draft is the core's view of it, which also finds what would refuse a save.
  const drafted = useLoaded<Preview>(
    async () => {
      if (changes === 0) {
        return { kind: 'loading' };
      }
      // The core words no refusal of a text emptied in its first language, so the screen says it
      // before it asks. A value's dialog checks the value's own texts.
      const emptied = draft.text_changes.find(
        (each) => each.value === null && each.language === original && each.text.trim() === '',
      );
      if (emptied !== undefined) {
        const message = emptied.purpose === 'name' ? TEXTS.needsName : TEXTS.needsDescription;
        return { kind: 'failed', message };
      }
      const result = await asked.api.call('/annotation/get_field_as_asked', {
        member: asked.member,
        field: item.field,
        changes: draft,
      });
      if (result.outcome === CallOutcome.Done) {
        return { kind: 'ready', value: result.answer };
      }
      if (exceptionOf(result) === 'FieldChangedMeanwhile') {
        onDraft(NO_CHANGES);
        onRefused(TEXTS.changedMeanwhile);
        // The field is read again, so the preview of the dropped draft says nothing.
        return { kind: 'loading' };
      }
      return { kind: 'failed', message: await explain(draftContext, result) };
    },
    `${item.field}/${JSON.stringify(draft)}`,
  );

  // Without a draft the preview is the field as read, so a save or another act shows at once.
  const preview: typeof drafted =
    changes === 0
      ? {
          kind: 'ready',
          value: {
            // The order of the core's preview: the values seen first, then the list's order (V4).
            values: view.values
              .filter((value) => value.status === 'Current')
              .toSorted((a, b) => Number(b.shown_first) - Number(a.shown_first))
              .map((value) => ({ name: value.name, definition: definitionOf(value) })),
          },
        }
      : drafted;

  const save = async (): Promise<void> => {
    const result = await asked.api.call('/annotation/update_observation_field', {
      member: asked.member,
      field: item.field,
      changes: draft,
    });
    if (result.outcome === CallOutcome.Done) {
      onDraft(NO_CHANGES);
      onDone(TEXTS.saved(name));
      return;
    }
    if (exceptionOf(result) === 'FieldChangedMeanwhile') {
      onDraft(NO_CHANGES);
    }
    onRefused(await explain(draftContext, result));
  };

  const markFirst = async (value: Value): Promise<void> => {
    const marked = view.values
      .filter((each) => (each.value === value.value ? !each.shown_first : each.shown_first))
      .map((each) => each.value);
    const result = await asked.api.call('/annotation/mark_values_shown_first', {
      member: asked.member,
      field: item.field,
      values: marked,
    });
    if (result.outcome === CallOutcome.Done) {
      onDone(TEXTS.saved(view.name));
    } else {
      onRefused(await explain(context, result));
    }
  };

  const retireValue = (value: Value): void => {
    setDialog(undefined);
    removals.askRetire(value.value, value.name, () => {
      onDraft({ ...draft, retired_values: [...draft.retired_values, value.value] });
    });
  };

  const noteOf = (value: Value): string => {
    if (draft.retired_values.includes(value.value)) {
      return value.answers > 0 ? TEXTS.toRetireUsed(TEXTS.answers(value.answers)) : TEXTS.toRetire;
    }
    return [
      value.status === 'Retired' ? TEXTS.retired : '',
      value.answers > 0 ? TEXTS.answers(value.answers) : '',
      value.earlier_names.length > 0 ? TEXTS.earlier(value.earlier_names.join(', ')) : '',
    ]
      .filter(Boolean)
      .join(' · ');
  };

  const close = (): void => {
    setDialog(undefined);
  };
  const refusal =
    preview.kind === 'failed' ? (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
        {preview.message}
      </Banner>
    ) : null;
  const done = (message: string): void => {
    close();
    onDone(message);
  };
  // The card names the kind of the field; every other kind reads as a list of values.
  const [kindWord, kindName] = new Map<string, readonly [string, string]>([
    ['number', [TEXTS.number, TEXTS.numberKind]],
    ['individual', [TEXTS.individual, TEXTS.individual]],
  ]).get(view.kind ?? '') ?? [TEXTS.list, TEXTS.listKind];

  // The preview and the bar of unsaved changes run under both columns of the page (53:3441).
  return (
    <>
      <div className="fields-detail">
        <section className="fields-card" aria-label={view.name}>
          <CardHeader
            title={view.name}
            subtitle={
              view.hidden
                ? TEXTS.hidden
                : TEXTS.kindOf(kindWord, TEXTS.seenBy[view.readers ?? 'every member'])
            }
            icon={<Glyph name="pencil" />}
            iconTone="warning"
          />
          {view.hidden ? (
            <Banner tone={BannerTone.Info} icon={<Glyph name="lock" />}>
              {TEXTS.hiddenField}
            </Banner>
          ) : (
            <>
              {fixed ? (
                <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
                  {TEXTS.fixedField}
                </Banner>
              ) : null}
              {view.retired === true ? (
                <Badge tone={BadgeTone.Neutral}>{TEXTS.retired}</Badge>
              ) : null}
              <div className="fields-row">
                <TextField
                  required={false}
                  label={TEXTS.name}
                  value={textOf(
                    draft,
                    'name',
                    PAGE_LANGUAGE,
                    nameIn(view.name, view.name_translations, PAGE_LANGUAGE),
                  )}
                  readOnly={!editable}
                  onChange={(event) => {
                    onDraft(
                      rewritten(
                        draft,
                        'name',
                        PAGE_LANGUAGE,
                        event.target.value,
                        nameIn(view.name, view.name_translations, PAGE_LANGUAGE),
                      ),
                    );
                  }}
                />
                <TextField required={false} label={TEXTS.kind} value={kindName} readOnly />
              </div>
              <TextField
                required={false}
                label={TEXTS.otherName}
                value={textOf(
                  draft,
                  'name',
                  OTHER_LANGUAGE,
                  nameIn(view.name, view.name_translations, OTHER_LANGUAGE),
                )}
                readOnly={!editable}
                onChange={(event) => {
                  onDraft(
                    rewritten(
                      draft,
                      'name',
                      OTHER_LANGUAGE,
                      event.target.value,
                      nameIn(view.name, view.name_translations, OTHER_LANGUAGE),
                    ),
                  );
                }}
              />
              <TextField
                required={false}
                label={TEXTS.whatItRecords}
                value={description}
                readOnly={!editable}
                onChange={(event) => {
                  onDraft(rewritten(draft, 'description', original, event.target.value, recorded));
                }}
              />
              {view.kind === 'number' ? (
                <>
                  <div className="fields-row">
                    <TextField
                      required={false}
                      label={TEXTS.unit}
                      value={view.unit ?? ''}
                      readOnly
                    />
                    <TextField
                      required={false}
                      label={TEXTS.range}
                      value={
                        view.range === null
                          ? ''
                          : TEXTS.rangeValue(
                              view.range.lowest.toLocaleString(pageLocale('es')),
                              view.range.highest.toLocaleString(pageLocale('es')),
                            )
                      }
                      readOnly
                    />
                    <TextField
                      required={false}
                      label={TEXTS.tolerance}
                      value={view.tolerance?.toLocaleString(pageLocale('es')) ?? ''}
                      readOnly
                    />
                  </div>
                  <p className="fields-note">{TEXTS.rangeInRule}</p>
                  {coordinator ? (
                    <Button
                      variant={ButtonVariant.Text}
                      onClick={() => {
                        onLeave(() => {
                          open(screenId('regla'));
                        });
                      }}
                    >
                      {TEXTS.openRule}
                    </Button>
                  ) : null}
                </>
              ) : (
                <>
                  <h3 className="fields-label">{TEXTS.valuesHeading(view.values.length)}</h3>
                  <ul className="fields-values">
                    {view.values.map((value) => (
                      <li key={value.value}>
                        <button
                          type="button"
                          className="fields-star"
                          aria-pressed={value.shown_first}
                          aria-label={TEXTS.showFirst(shownName(draft, value))}
                          disabled={!editable || value.status === 'Retired'}
                          onClick={() => void markFirst(value)}
                        >
                          {value.shown_first ? (
                            <Glyph name="star" />
                          ) : (
                            <span aria-hidden="true">—</span>
                          )}
                        </button>
                        <span className="fields-value-name">{shownName(draft, value)}</span>
                        <span
                          className={
                            draft.retired_values.includes(value.value)
                              ? 'fields-value-note fields-value-note--retiring'
                              : 'fields-value-note'
                          }
                        >
                          {noteOf(value)}
                        </span>
                        {editable ? (
                          <button
                            type="button"
                            className="fields-edit"
                            aria-label={TEXTS.editValue(shownName(draft, value))}
                            onClick={() => {
                              setDialog({ kind: 'value', value });
                            }}
                          >
                            <Glyph name="pencil" />
                          </button>
                        ) : null}
                      </li>
                    ))}
                    {draft.added_values.map((value) => (
                      <li key={value.name}>
                        <span className="fields-star fields-star--none" aria-hidden="true">
                          —
                        </span>
                        <span className="fields-value-name">{value.name}</span>
                        <span className="fields-value-note">{addedNote(value)}</span>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {!editable ? (
                <TextField
                  required={false}
                  label={TEXTS.dependsOn}
                  value={asked.fields
                    .filter((each) => view.depends_on.includes(each.item.field))
                    .map((each) => each.item.name)
                    .join(', ')}
                  readOnly
                />
              ) : (
                <div className="fields-group">
                  <span className="fields-label">{TEXTS.dependsOn}</span>
                  <ChoiceChips
                    label={TEXTS.dependsOn}
                    value={draft.depends_on ?? view.depends_on}
                    onValueChange={(next) => {
                      const same =
                        next.length === view.depends_on.length &&
                        next.every((each) => view.depends_on.includes(each));
                      onDraft({ ...draft, depends_on: same ? null : [...next] });
                    }}
                    tick
                    options={asked.fields
                      .filter((each) => each.item.field !== item.field)
                      .map((each) => ({ value: each.item.field, label: each.item.name }))}
                  />
                  <p className="fields-note">{TEXTS.dependsHint}</p>
                </div>
              )}
              <div className="fields-actions">
                {editable && takesValues ? (
                  <>
                    <Button
                      variant={ButtonVariant.Text}
                      icon={<Glyph name="plus" />}
                      onClick={() => {
                        setDialog({ kind: 'add' });
                      }}
                    >
                      {TEXTS.addValue}
                    </Button>
                    <Button
                      variant={ButtonVariant.Text}
                      icon={<Glyph name="copy" />}
                      onClick={() => {
                        setDialog({ kind: 'table' });
                      }}
                    >
                      {TEXTS.pasteList}
                    </Button>
                    <Button
                      variant={ButtonVariant.Text}
                      icon={<Glyph name="merge" />}
                      onClick={() => {
                        setDialog({ kind: 'regroup' });
                      }}
                    >
                      {TEXTS.regroup}
                    </Button>
                  </>
                ) : null}
                {coordinator && !fixed && view.retired !== true && !marksLater ? (
                  <Button
                    variant={ButtonVariant.Text}
                    icon={<Glyph name="lock" />}
                    onClick={() => {
                      setDialog({ kind: isRestricted(field) ? 'readers' : 'restrict' });
                    }}
                  >
                    {isRestricted(field) ? TEXTS.changeReaders : TEXTS.restrict}
                  </Button>
                ) : null}
                {editable ? (
                  <>
                    <Button
                      variant={ButtonVariant.Text}
                      onClick={() => {
                        if (draft.field_retired) {
                          onDraft({ ...draft, field_retired: false });
                        } else {
                          removals.askRetire(null, view.name, () => {
                            onDraft({ ...draft, field_retired: true });
                          });
                        }
                      }}
                    >
                      {draft.field_retired ? TEXTS.keepField : TEXTS.retireField}
                    </Button>
                  </>
                ) : null}
                {!fixed ? (
                  <Button
                    variant={ButtonVariant.Text}
                    icon={<Glyph name="trash" />}
                    onClick={() => {
                      removals.askDelete(null, view.name);
                    }}
                  >
                    {TEXTS.deleteField}
                  </Button>
                ) : null}
              </div>
              {!coordinator && !fixed && !marksLater ? (
                <p className="fields-note">{TEXTS.onlyCoordinator}</p>
              ) : null}
            </>
          )}
        </section>
      </div>
      {!view.hidden && view.kind !== 'number' ? (
        <section className="fields-card fields-wide" aria-label={TEXTS.preview}>
          <CardHeader title={TEXTS.preview} icon={<Glyph name="eye" />} />
          <h3 className="fields-label">{name}</h3>
          {view.several_values === true ? <p className="fields-note">{TEXTS.previewMany}</p> : null}
          {preview.kind === 'ready' ? (
            <>
              <ul className="fields-chips">
                {preview.value.values.map((value) => (
                  <li key={value.name}>{value.name}</li>
                ))}
              </ul>
              {preview.value.values.map((value) =>
                value.definition === null ? null : (
                  <p className="fields-note" key={value.name}>
                    {TEXTS.definitionOf(value.name, value.definition)}
                  </p>
                ),
              )}
            </>
          ) : null}
          {refusal}
        </section>
      ) : null}
      {changes === 0 ? null : (
        <div className="fields-unsaved fields-wide">
          <Glyph name="warning" />
          <p role="status">{TEXTS.unsaved(changes, view.name)}</p>
          {/* A number field has no preview card, which would say why it cannot be saved. */}
          {view.kind === 'number' ? refusal : null}
          <Button
            variant={ButtonVariant.Soft}
            onClick={() => {
              onDraft(NO_CHANGES);
            }}
          >
            {TEXTS.discard}
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            disabled={preview.kind === 'failed'}
            onClick={() => void save()}
          >
            {TEXTS.save}
          </Button>
        </div>
      )}
      {removals.dialog}
      {dialog?.kind === 'value' ? (
        <ValueDialog
          value={dialog.value}
          staged={draft.text_changes}
          retiring={draft.retired_values.includes(dialog.value.value)}
          onClose={close}
          onCommit={(texts) => {
            const others = draft.text_changes.filter((each) => each.value !== dialog.value.value);
            onDraft({ ...draft, text_changes: [...others, ...texts] });
            close();
            return Promise.resolve(undefined);
          }}
          onRetire={() => {
            retireValue(dialog.value);
          }}
          onRestore={() => {
            onDraft({
              ...draft,
              retired_values: draft.retired_values.filter((each) => each !== dialog.value.value),
            });
            close();
          }}
          onDelete={() => {
            close();
            removals.askDelete(dialog.value.value, dialog.value.name);
          }}
        />
      ) : null}
      {dialog?.kind === 'add' ? (
        <AddValueDialog
          species={false}
          terms={view.values.some((value) => value.camtrap_term !== null)}
          onClose={close}
          onCommit={(value) => {
            onDraft({ ...draft, added_values: [...draft.added_values, value] });
            close();
            return Promise.resolve(undefined);
          }}
        />
      ) : null}
      {dialog?.kind === 'table' ? (
        <TableDialog
          field={field}
          asked={context}
          onClose={(added) => {
            close();
            if (added) {
              onDone(TEXTS.saved(view.name));
            }
          }}
        />
      ) : null}
      {dialog?.kind === 'regroup' ? (
        <RegroupDialog field={field} asked={context} onClose={close} onDone={done} />
      ) : null}
      {dialog?.kind === 'restrict' ? (
        <RestrictDialog field={field} asked={context} onClose={close} onDone={done} />
      ) : null}
      {dialog?.kind === 'readers' ? (
        <ReadersDialog field={field} asked={context} onClose={close} onDone={done} />
      ) : null}
    </>
  );
}
