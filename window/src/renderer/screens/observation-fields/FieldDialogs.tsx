/**
 * The dialogs of one field or one of its values: a new field, a new value, a value's change, a
 * table of values, a split or a merge (UC-43 create, update, V2 and V3; frame 925:144851).
 */

import { type ReactNode, type SubmitEvent, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { PAGE_LANGUAGE } from '../../language.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ChoiceChips } from '../../components/ChoiceChips.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { Switch } from '../../components/Switch.tsx';
import { TextField } from '../../components/TextField.tsx';
import { type Asked, explain, type Field } from './calls.ts';
import { DialogFooter, Failure, Radios } from './dialog-parts.tsx';
import {
  type Changes,
  nameIn,
  namesOfDraft,
  numberIn,
  originalLanguage,
  OTHER_LANGUAGE,
  rangeIn,
  repeatedName,
  tableOf,
  textOfBytes,
  type Value,
  valueDraft,
} from './fields-view.ts';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';

type Schemas = components['schemas'];

function submitting(send: () => Promise<void> | void): (event: SubmitEvent) => void {
  return (event) => {
    event.preventDefault();
    void send();
  };
}

const linesOf = (text: string): string[] =>
  text
    .split('\n')
    .map((line) => line.trim())
    .filter((line) => line !== '');

// A line of a new field's values may give the value's one-line definition after a semicolon.
function definedDraft(line: string): Schemas['ValueDraft'] {
  const [name = '', ...definition] = line.split(';');
  return valueDraft({ name, definition: definition.join(';') });
}

/**
 * Creates a field with its kind, its values or its number, and what it depends on.
 *
 * @param props - What the refusals need, and what to do when the field exists or she leaves.
 * @returns The dialog of frame 925:144851.
 */
export function NewFieldDialog({
  asked,
  onClose,
  onCreated,
}: {
  readonly asked: Asked;
  readonly onClose: () => void;
  /** Called with the name of the field that the core added. */
  readonly onCreated: (name: string) => void;
}): ReactNode {
  const [name, setName] = useState('');
  const [other, setOther] = useState('');
  const [description, setDescription] = useState('');
  const [kind, setKind] = useState<'list of values' | 'number'>('list of values');
  const [several, setSeveral] = useState<'one' | 'several'>('one');
  const [granularity, setGranularity] =
    useState<Schemas['AnswerGranularity']>('one answer per animal');
  const [values, setValues] = useState('');
  const [unit, setUnit] = useState('');
  const [range, setRange] = useState('');
  const [tolerance, setTolerance] = useState('');
  const [dependsOn, setDependsOn] = useState<readonly string[]>([]);
  const [failure, setFailure] = useState<string>();
  const [busy, setBusy] = useState(false);
  const number = kind === 'number';

  const send = async (): Promise<void> => {
    const bounds = rangeIn(range);
    const apart = numberIn(tolerance);
    if (name.trim() === '') {
      setFailure(TEXTS.needsName);
      return;
    }
    if (description.trim() === '') {
      setFailure(TEXTS.needsDescription);
      return;
    }
    if (number && (unit.trim() === '' || bounds === null || apart === null || apart < 0)) {
      setFailure(TEXTS.needsNumber);
      return;
    }
    const listed = number ? [] : linesOf(values).map(definedDraft);
    if (!number && listed.length === 0) {
      setFailure(TEXTS.needsValues);
      return;
    }
    const repeated = repeatedName(listed.map((each) => each.name));
    if (repeated !== null) {
      setFailure(TEXTS.repeatedValue(repeated));
      return;
    }
    setBusy(true);
    const draft: Schemas['ObservationFieldDraft'] = {
      name: name.trim(),
      description: description.trim(),
      kind,
      original_language: PAGE_LANGUAGE,
      name_translations:
        other.trim() === '' ? [] : [{ language: OTHER_LANGUAGE, text: other.trim() }],
      answer_granularity: number ? 'one answer per animal' : granularity,
      depends_on: [...dependsOn],
      values: listed,
      values_per_answer: number ? null : several === 'several',
      unit: number ? unit.trim() : null,
      range: number ? bounds : null,
      tolerance: number ? apart : null,
    };
    const result = await asked.api.call('/annotation/create_observation_field', {
      member: asked.member,
      field: draft,
    });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      onCreated(draft.name);
      return;
    }
    const names = [
      draft.name,
      ...draft.name_translations.map((each) => each.text),
      ...draft.values.flatMap(namesOfDraft),
    ];
    setFailure(await explain({ ...asked, names }, result));
  };

  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.createTitle}
      description={TEXTS.createDescription}
      icon={<Glyph name="plus" />}
      iconTone="blue"
      width="form"
    >
      <form className="fields-form" onSubmit={submitting(send)}>
        <TextField
          required={false}
          label={TEXTS.name}
          value={name}
          onChange={(event) => {
            setName(event.target.value);
          }}
        />
        <TextField
          label={TEXTS.otherName}
          optional
          hint={name.trim() === '' ? undefined : TEXTS.otherNote(name.trim())}
          value={other}
          onChange={(event) => {
            setOther(event.target.value);
          }}
        />
        <TextField
          required={false}
          label={TEXTS.whatItRecords}
          value={description}
          onChange={(event) => {
            setDescription(event.target.value);
          }}
        />
        <Radios
          legend={TEXTS.kind}
          value={kind}
          onValueChange={setKind}
          options={[
            { value: 'list of values', label: TEXTS.listKind },
            { value: 'number', label: TEXTS.numberOption, note: TEXTS.numberNote },
          ]}
        />
        {number ? (
          <>
            <div className="fields-row">
              <TextField
                required={false}
                label={TEXTS.unit}
                value={unit}
                onChange={(event) => {
                  setUnit(event.target.value);
                }}
              />
              <TextField
                required={false}
                label={TEXTS.range}
                value={range}
                onChange={(event) => {
                  setRange(event.target.value);
                }}
              />
              <TextField
                required={false}
                label={TEXTS.tolerance}
                value={tolerance}
                onChange={(event) => {
                  setTolerance(event.target.value);
                }}
              />
            </div>
          </>
        ) : (
          <>
            <label className="fields-area">
              <span>{TEXTS.listValues}</span>
              <textarea
                rows={5}
                value={values}
                onChange={(event) => {
                  setValues(event.target.value);
                }}
              />
            </label>
            <SegmentedControl
              label={TEXTS.perAnswer}
              value={several}
              onValueChange={setSeveral}
              options={[
                { value: 'one', label: TEXTS.oneValue },
                { value: 'several', label: TEXTS.severalValues },
              ]}
            />
          </>
        )}
        <Radios
          legend={TEXTS.granularity}
          value={number ? 'one answer per animal' : granularity}
          onValueChange={setGranularity}
          options={[
            { value: 'one answer per animal', label: TEXTS.perAnimal },
            { value: 'time ranges along the track', label: TEXTS.perTime, disabled: number },
          ]}
        />
        {number ? <p className="fields-note">{TEXTS.numberOnce}</p> : null}
        <div className="fields-group">
          <span className="fields-label">{TEXTS.dependsOn}</span>
          <ChoiceChips
            label={TEXTS.dependsOn}
            value={dependsOn}
            onValueChange={setDependsOn}
            tick
            options={asked.fields.map(({ item }) => ({ value: item.field, label: item.name }))}
          />
          <p className="fields-note">{TEXTS.dependsHint}</p>
        </div>
        {number ? <p className="fields-note">{TEXTS.firstSetting}</p> : null}
        <Failure message={failure} />
        <DialogFooter onClose={onClose} confirm={TEXTS.create} busy={busy} />
      </form>
    </FrameDialog>
  );
}

/**
 * Adds one value to a field, or one species to the list.
 *
 * @param props - Whether the field is the species list or its values name Camtrap DP terms,
 *     and what commits the draft, which answers with the reason when it is refused.
 * @returns The dialog.
 */
export function AddValueDialog({
  species,
  terms,
  onClose,
  onCommit,
}: {
  readonly species: boolean;
  readonly terms: boolean;
  readonly onClose: () => void;
  readonly onCommit: (draft: Schemas['ValueDraft']) => Promise<string | undefined>;
}): ReactNode {
  const [name, setName] = useState('');
  const [otherName, setOtherName] = useState('');
  const [scientificName, setScientificName] = useState('');
  const [definition, setDefinition] = useState('');
  const [otherDefinition, setOtherDefinition] = useState('');
  const [camtrapTerm, setCamtrapTerm] = useState('');
  const [failure, setFailure] = useState<string>();
  const send = async (): Promise<void> => {
    if (name.trim() === '') {
      setFailure(TEXTS.needsName);
    } else if (species && scientificName.trim() === '') {
      setFailure(TEXTS.needsScientific);
    } else {
      const draft = {
        name,
        otherName,
        otherDefinition,
        scientificName,
        definition,
        camtrapTerm,
      };
      setFailure(await onCommit(valueDraft(draft)));
    }
  };
  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.addValueTitle}
      description={TEXTS.valueDescription}
      icon={<Glyph name="plus" />}
      iconTone="blue"
      width="form"
    >
      <form className="fields-form" onSubmit={submitting(send)}>
        <TextField
          required={false}
          label={TEXTS.name}
          value={name}
          onChange={(event) => {
            setName(event.target.value);
          }}
        />
        <TextField
          label={TEXTS.otherName}
          optional
          value={otherName}
          onChange={(event) => {
            setOtherName(event.target.value);
          }}
        />
        {species ? (
          <TextField
            required={false}
            label={TEXTS.scientificName}
            value={scientificName}
            onChange={(event) => {
              setScientificName(event.target.value);
            }}
          />
        ) : null}
        <TextField
          label={TEXTS.definition}
          optional
          value={definition}
          onChange={(event) => {
            setDefinition(event.target.value);
          }}
        />
        <TextField
          label={TEXTS.otherDefinition}
          optional
          value={otherDefinition}
          onChange={(event) => {
            setOtherDefinition(event.target.value);
          }}
        />
        {terms ? (
          <TextField
            label={TEXTS.camtrapTerm}
            optional
            value={camtrapTerm}
            onChange={(event) => {
              setCamtrapTerm(event.target.value);
            }}
          />
        ) : null}
        <Failure message={failure} />
        <DialogFooter onClose={onClose} confirm={TEXTS.addValue} />
      </form>
    </FrameDialog>
  );
}

/**
 * Shows one value with its earlier names and answers, and renames, defines, retires or deletes
 * it.
 *
 * @param props - The value, and what each act does; a commit answers with the reason when it
 *     is refused.
 * @returns The dialog.
 */
export function ValueDialog({
  value,
  staged,
  retiring,
  onClose,
  onCommit,
  onRetire,
  onRestore,
  onDelete,
  identified,
}: {
  readonly value: Value;
  /** The texts that the draft already rewrites, which the inputs show. */
  readonly staged: Changes['text_changes'];
  /** Whether the draft already retires the value. */
  readonly retiring: boolean;
  readonly onClose: () => void;
  readonly onCommit: (changes: Changes['text_changes']) => Promise<string | undefined>;
  readonly onRetire: () => void;
  readonly onRestore: () => void;
  readonly onDelete: () => void;
  /**
   * Saves whether the species is identified individually, together with the texts that she
   * changed, since the dialog closes once saved, and answers with the core's refusal. A value of
   * a list field has none, since only species are identified individually (D-284).
   */
  readonly identified?:
    | {
        readonly disabled: boolean;
        readonly onChange: (
          on: boolean,
          texts: Changes['text_changes'],
        ) => Promise<string | undefined>;
      }
    | undefined;
}): ReactNode {
  // The name and the definition, each in the page's language and in the other one (D-807).
  const original = originalLanguage(value.name_translations);
  const definedIn = value.definitions[0]?.language;
  const texts = [
    { purpose: 'name', language: PAGE_LANGUAGE, label: TEXTS.name },
    { purpose: 'name', language: OTHER_LANGUAGE, label: TEXTS.otherName },
    { purpose: 'definition', language: PAGE_LANGUAGE, label: TEXTS.definition },
    { purpose: 'definition', language: OTHER_LANGUAGE, label: TEXTS.otherDefinition },
  ].map((each) => ({
    ...each,
    now:
      each.purpose === 'name'
        ? nameIn(value.name, value.name_translations, each.language)
        : (value.definitions.find((d) => d.language === each.language)?.text ?? ''),
    // The core never empties a text in the language in which it was first written.
    needed: each.language === (each.purpose === 'name' ? original : definedIn),
    key: `${each.purpose}/${each.language}`,
  }));
  const [written, setWritten] = useState<Readonly<Record<string, string>>>(() =>
    Object.fromEntries(
      texts.map((each) => [
        each.key,
        staged.find(
          (change) =>
            change.value === value.value &&
            change.purpose === each.purpose &&
            change.language === each.language,
        )?.text ?? each.now,
      ]),
    ),
  );
  const [failure, setFailure] = useState<string>();
  // Saves the texts that she changed, once none that the core needs is empty.
  const save = async (
    commit: (changes: Changes['text_changes']) => Promise<string | undefined>,
  ): Promise<void> => {
    const typed = texts.map((each) => ({ ...each, text: (written[each.key] ?? '').trim() }));
    const emptied = typed.find((each) => each.needed && each.text === '');
    if (emptied !== undefined) {
      setFailure(emptied.purpose === 'name' ? TEXTS.needsName : TEXTS.needsDefinition);
      return;
    }
    setFailure(
      await commit(
        typed
          .filter((each) => each.text !== each.now)
          .map(({ language, purpose, text }) => ({
            language,
            purpose,
            text,
            value: value.value,
          })),
      ),
    );
  };
  const send = (): Promise<void> => save(onCommit);
  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.valueTitle(value.name)}
      description={TEXTS.valueDescription}
      icon={<Glyph name="pencil" />}
      width="form"
    >
      <form className="fields-form" onSubmit={submitting(send)}>
        <p className="fields-note">
          {[
            value.scientific_name,
            TEXTS.answers(value.answers),
            value.earlier_names.length === 0 ? null : TEXTS.earlier(value.earlier_names.join(', ')),
            value.status === 'Retired' ? TEXTS.retired : null,
          ]
            .filter(Boolean)
            .join(' · ')}
        </p>
        {identified === undefined ? null : (
          <Switch
            label={TEXTS.identified}
            checked={value.identified_individually}
            disabled={identified.disabled}
            onCheckedChange={(on) => {
              void save((changed) => identified.onChange(on, changed));
            }}
          />
        )}
        {texts.map((each) => (
          <TextField
            key={each.key}
            required={false}
            label={each.label}
            value={written[each.key] ?? ''}
            onChange={(event) => {
              setWritten((before) => ({ ...before, [each.key]: event.target.value }));
            }}
          />
        ))}
        <div className="fields-actions">
          {value.status === 'Retired' ? null : retiring ? (
            <Button variant={ButtonVariant.Text} onClick={onRestore}>
              {TEXTS.restoreValue}
            </Button>
          ) : (
            <Button variant={ButtonVariant.Text} onClick={onRetire}>
              {TEXTS.retireValue}
            </Button>
          )}
          <Button variant={ButtonVariant.Text} icon={<Glyph name="trash" />} onClick={onDelete}>
            {TEXTS.deleteValue}
          </Button>
        </div>
        <Failure message={failure} />
        <DialogFooter onClose={onClose} confirm={TEXTS.keepValue} />
      </form>
    </FrameDialog>
  );
}

/** The text of a file that she chose, or undefined when the browser cannot read it. */
async function textOf(file: File): Promise<string | undefined> {
  try {
    return textOfBytes(await file.arrayBuffer());
  } catch {
    return undefined;
  }
}

/**
 * Takes a table of values from a CSV file or a paste, and reports what it added and refused
 * (V2, E1, E7).
 *
 * @param props - The field that takes the values, what the refusals need, and what to do when
 *     she closes the dialog.
 * @returns The dialog.
 */
export function TableDialog({
  field,
  asked,
  onClose,
}: {
  readonly field: Field;
  readonly asked: Asked;
  readonly onClose: (added: boolean) => void;
}): ReactNode {
  const species = field.view.kind === 'species';
  const [pasted, setPasted] = useState('');
  const [failure, setFailure] = useState<string>();
  const [busy, setBusy] = useState(false);
  // Whether the core took the table, so the page reads again even when the result is lost.
  const [written, setWritten] = useState(false);
  const [result, setResult] = useState<{
    readonly outcome: Schemas['ValueImportResult'];
    readonly rows: number;
    readonly incomplete: number;
  }>();

  const send = async (): Promise<void> => {
    const table = tableOf(pasted, !species);
    if (table === null) {
      setFailure(TEXTS.unreadable);
      return;
    }
    setBusy(true);
    const input = { member: asked.member, field: field.item.field };
    const added = await asked.api.call('/annotation/add_field_values', { ...input, table });
    if (added.outcome !== CallOutcome.Done) {
      setBusy(false);
      setFailure(
        await explain(
          { ...asked, field: input.field, columns: table.column_names, species },
          added,
        ),
      );
      return;
    }
    setWritten(true);
    const read = await asked.api.call('/annotation/get_value_import_result', input);
    setBusy(false);
    if (read.outcome !== CallOutcome.Done) {
      setFailure(await explain(asked, read));
      return;
    }
    const outcome = read.answer;
    // The result names the rows added and those refused for a name in use; the rest lacked a
    // cell that the field needs (V2.1).
    const incomplete = table.rows.length - outcome.added.length - outcome.refused.length;
    setFailure(undefined);
    setResult({ outcome, rows: table.rows.length, incomplete });
  };

  return (
    <FrameDialog
      onClose={() => {
        onClose(written);
      }}
      title={
        result === undefined
          ? TEXTS.tableTitle
          : TEXTS.importDone(result.outcome.added.length, result.rows, species)
      }
      description={
        result === undefined ? TEXTS.tableDescription : TEXTS.importInField(field.item.name)
      }
      icon={<Glyph name={result === undefined ? 'upload' : 'check-circle'} />}
      iconTone="green"
      width="form"
    >
      {result === undefined ? (
        <form className="fields-form" onSubmit={submitting(send)}>
          <p className="fields-note">{TEXTS.tableColumns}</p>
          <label className="fields-area">
            <span>{TEXTS.file}</span>
            <input
              type="file"
              accept=".csv,.tsv,.txt,text/csv"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file !== undefined) {
                  void textOf(file).then((text) => {
                    setFailure(text === undefined ? TEXTS.unreadable : undefined);
                    setPasted(text ?? '');
                  });
                }
              }}
            />
          </label>
          <label className="fields-area">
            <span>{TEXTS.pasted}</span>
            <textarea
              rows={6}
              value={pasted}
              onChange={(event) => {
                setPasted(event.target.value);
              }}
            />
          </label>
          <Failure message={failure} />
          <DialogFooter
            onClose={() => {
              onClose(written);
            }}
            confirm={TEXTS.importRows}
            busy={busy}
          />
        </form>
      ) : (
        <div className="fields-form" role="status">
          <ul>
            {result.outcome.added.map((name) => (
              <li key={name}>{name}</li>
            ))}
          </ul>
          {result.outcome.refused.length === 0 ? null : (
            <>
              <p>{TEXTS.importRefused}</p>
              <ul>
                {result.outcome.refused.map((name) => (
                  <li key={name}>{name}</li>
                ))}
              </ul>
            </>
          )}
          {result.incomplete > 0 ? <p>{TEXTS.importIncomplete(result.incomplete)}</p> : null}
          {result.outcome.threat_proposals.length === 0 ? null : (
            <>
              <p>{TEXTS.importThreats}</p>
              <ul>
                {result.outcome.threat_proposals.map((proposal) => (
                  <li key={proposal.scientific_name}>
                    {[
                      proposal.scientific_name,
                      proposal.iucn_category === null
                        ? null
                        : TEXTS.threat(TEXTS.lists.IUCN, TEXTS.categories[proposal.iucn_category]),
                      proposal.national_category === null
                        ? null
                        : TEXTS.threat(
                            TEXTS.lists.national,
                            TEXTS.categories[proposal.national_category],
                          ),
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </li>
                ))}
              </ul>
            </>
          )}
          <ActionBar placement={ActionBarPlacement.Dialog}>
            <Button
              variant={ButtonVariant.Primary}
              onClick={() => {
                onClose(true);
              }}
            >
              {TEXTS.close}
            </Button>
          </ActionBar>
        </div>
      )}
    </FrameDialog>
  );
}

// A new species line names the species and its scientific name, split by a semicolon.
function speciesDraft(line: string): Schemas['ValueDraft'] {
  const [name = '', scientificName = ''] = line.split(';');
  return valueDraft({ name, scientificName });
}

/**
 * Splits one value into several, or merges several into one (V3).
 *
 * @param props - The field, what the refusals need, the mode that opens first, and what to do
 *     when the change is made or she leaves.
 * @returns The dialog.
 */
export function RegroupDialog({
  field,
  asked,
  onClose,
  onDone,
}: {
  readonly field: Field;
  readonly asked: Asked;
  readonly onClose: () => void;
  readonly onDone: (message: string) => void;
}): ReactNode {
  const species = field.view.kind === 'species';
  const current = field.view.values.filter((each) => each.status === 'Current');
  const [mode, setMode] = useState<'split' | 'merge'>('split');
  const [one, setOne] = useState<string>();
  const [several, setSeveral] = useState<readonly string[]>([]);
  const [names, setNames] = useState('');
  const [failure, setFailure] = useState<string>();
  const [busy, setBusy] = useState(false);

  const send = async (): Promise<void> => {
    const drafts = linesOf(names).map(species ? speciesDraft : definedDraft);
    const ready =
      mode === 'split'
        ? one !== undefined && drafts.length >= 2
        : several.length >= 2 && drafts.length === 1;
    if (!ready) {
      setFailure(mode === 'split' ? TEXTS.needsSplit : TEXTS.needsMerge);
      return;
    }
    if (species && drafts.some((draft) => draft.scientific_name === null)) {
      setFailure(TEXTS.needsScientific);
      return;
    }
    const repeated = repeatedName(drafts.map((draft) => draft.name));
    if (repeated !== null) {
      setFailure(TEXTS.repeatedValue(repeated));
      return;
    }
    setBusy(true);
    const input = { member: asked.member, field: field.item.field };
    const [first] = drafts;
    const changed =
      mode === 'split'
        ? await asked.api.call('/annotation/split_value', {
            ...input,
            replaced_value: one ?? '',
            new_values: drafts,
          })
        : await asked.api.call('/annotation/merge_values', {
            ...input,
            replaced_values: [...several],
            new_value: first ?? valueDraft({ name: '' }),
          });
    if (changed.outcome !== CallOutcome.Done) {
      setBusy(false);
      setFailure(
        await explain(
          { ...asked, field: input.field, names: drafts.flatMap(namesOfDraft) },
          changed,
        ),
      );
      return;
    }
    const read = await asked.api.call('/annotation/get_value_change_result', input);
    const named = (values: readonly Value[]): string => values.map((v) => v.name).join(', ');
    onDone(
      read.outcome === CallOutcome.Done
        ? TEXTS.regrouped(named(read.answer.old_values), named(read.answer.new_values))
        : TEXTS.saved(field.item.name),
    );
  };

  const options = current.map((each) => ({ value: each.value, label: each.name }));
  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.splitTitle}
      // Only a species has a threat category, which the new values take over (V3.2).
      description={
        species ? `${TEXTS.splitDescription} ${TEXTS.splitThreats[mode]}` : TEXTS.splitDescription
      }
      icon={<Glyph name="merge" />}
      iconTone="blue"
      width="form"
    >
      <form className="fields-form" onSubmit={submitting(send)}>
        <SegmentedControl
          label={TEXTS.splitTitle}
          value={mode}
          onValueChange={setMode}
          options={[
            { value: 'split', label: TEXTS.split },
            { value: 'merge', label: TEXTS.merge },
          ]}
        />
        {mode === 'split' ? (
          <SelectField
            label={TEXTS.splitWhich}
            options={options}
            value={one}
            onValueChange={setOne}
          />
        ) : (
          <div className="fields-group">
            <span className="fields-label">{TEXTS.mergeWhich}</span>
            <ChoiceChips
              label={TEXTS.mergeWhich}
              value={several}
              onValueChange={setSeveral}
              tick
              options={options}
            />
          </div>
        )}
        <label className="fields-area">
          <span>
            {species ? TEXTS.newSpecies : mode === 'split' ? TEXTS.newNames : TEXTS.mergedName}
          </span>
          <textarea
            rows={mode === 'split' ? 3 : 1}
            value={names}
            onChange={(event) => {
              setNames(event.target.value);
            }}
          />
        </label>
        <Failure message={failure} />
        <DialogFooter onClose={onClose} confirm={TEXTS.confirm} busy={busy} />
      </form>
    </FrameDialog>
  );
}
