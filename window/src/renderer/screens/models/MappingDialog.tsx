/**
 * The dialog «Emparejamiento de …» of frame 881:114010: what each category of a model stands
 * for, and the practitioner's change to it (UC-28 V4, D-949, D-1117).
 *
 * The change applies to the proposals that the model makes from then on, and the core leaves the
 * earlier ones as they were, so the dialog says so and asks nothing about them (UC-28 V4.2).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useEffect, useRef, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { Loaded } from '../../api/loaded.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Pagination } from '../../components/DataTable.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { foldText } from '../../text/fold-text.ts';
import { ACT_FAILURES, MAPPING_TEXTS } from './act-texts.ts';
import { failureText } from './calls.ts';
import { type CategoryMapping, type JobValue, valueLabel } from './import-model.ts';
import { listOf, type Read, readJobValues, useRead } from './import-reads.ts';
import { RANK_LABELS } from './import-texts.ts';
import { changedLines, choicesFor, fullModelName } from './model-acts.ts';
import { type ModelId, modelId, type ModelRow } from './model-view.ts';
import { ReadFailure } from './ReadFailure.tsx';
import '../../components/dialog.css';
import './model-acts.css';

// A species model maps thousands of categories, and as many selects at once would freeze the
// window, so the dialog shows this many lines and finds the others by a search.
const LINES_PER_PAGE = 8;

/** Whose mapping the dialog changes. */
export interface MappingDialogProps {
  /** The practitioner who changes the mapping. */
  readonly member: PersonId;
  /** The row of the model, which gives the fields that its categories map to. */
  readonly model: ModelRow;
  /** Called when the person leaves the dialog. */
  readonly onClose: () => void;
}

/**
 * Draws the dialog of one model's mapping.
 *
 * @param props - The person, the model and the handler of the close.
 * @returns The dialog.
 */
export function MappingDialog({ member, model, onClose }: MappingDialogProps): ReactNode {
  const api = useLocalApi();
  const opener = useRef<HTMLElement | null>(null);
  const [busy, setBusy] = useState(false);
  const label = fullModelName(model);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !busy) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil model-acts__veil">
          <Dialog.Content
            className="dialog model-acts__mapping"
            // A click on the veil would discard the values that she has chosen.
            onInteractOutside={(event) => {
              event.preventDefault();
            }}
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <div className="dialog__head">
              <span className="dialog__icon" aria-hidden="true">
                <Glyph name="tag" />
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">{MAPPING_TEXTS.title(label)}</Dialog.Title>
                <Dialog.Description className="dialog__description">
                  {MAPPING_TEXTS.subtitle}
                </Dialog.Description>
              </div>
            </div>
            <MappingForm
              api={api}
              member={member}
              model={model}
              busy={busy}
              onBusyChange={setBusy}
              onClose={onClose}
            />
            <Dialog.Close className="dialog__close" aria-label={MAPPING_TEXTS.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

interface MappingFormProps extends MappingDialogProps {
  readonly api: LocalApi;
  readonly busy: boolean;
  readonly onBusyChange: (busy: boolean) => void;
}

// The lines, the notes and the buttons. After a save, the form reads the mapping again and shows
// what the core holds, never what she chose.
function MappingForm({
  api,
  member,
  model,
  busy,
  onBusyChange,
  onClose,
}: MappingFormProps): ReactNode {
  const [chosen, setChosen] = useState<ReadonlyMap<string, string>>(new Map());
  // The values that the categories had before the save, or none while nothing is saved.
  const [before, setBefore] = useState<ReadonlyMap<string, string>>();
  const [retries, setRetries] = useState(0);
  const [message, setMessage] = useState<string>();
  // A save changes the key, so the mapping is read again and shows what the core holds.
  const mappingRead = useRead(`${String(before === undefined)}/${String(retries)}`, () =>
    readMapping(api, member, modelId(model.model)),
  );
  const valuesRead = useRead(`values/${String(retries)}`, () =>
    readValuesOfJobs(api, member, model.jobs),
  );
  const saved = listOf(mappingRead);
  const values = listOf(valuesRead);
  const failure = failedRead(mappingRead, valuesRead);
  const ready = mappingRead.kind === 'ready' && valuesRead.kind === 'ready';

  const save = async (): Promise<void> => {
    const mapping = changedLines(saved, chosen);
    if (mapping.length === 0) {
      setMessage(MAPPING_TEXTS.nothingChanged);
      return;
    }
    setMessage(undefined);
    onBusyChange(true);
    const result = await api.call('/models/update_category_mappings', {
      ml_practitioner: member,
      model: model.model,
      mapping,
    });
    onBusyChange(false);
    if (result.outcome === CallOutcome.Done) {
      setBefore(new Map(saved.map((line) => [line.model_category, line.mapped_value])));
      return;
    }
    setMessage(MAPPING_TEXTS.failed(failureText(result, ACT_FAILURES)));
  };

  return (
    <>
      {failure === undefined ? null : (
        <ReadFailure
          message={failure}
          onRetry={() => {
            setRetries(retries + 1);
          }}
        />
      )}
      {failure === undefined && !ready ? (
        <p className="model-acts__note">{MAPPING_TEXTS.reading}</p>
      ) : null}
      {ready ? (
        <MappingLines
          saved={saved}
          values={values}
          chosen={chosen}
          before={before}
          onChoose={(category, value) => {
            setMessage(undefined);
            setChosen(new Map(chosen).set(category, value));
          }}
        />
      ) : null}
      {before === undefined ? (
        <>
          <p className="model-acts__note">{MAPPING_TEXTS.onlyExisting}</p>
          <p className="model-acts__explanation">{MAPPING_TEXTS.laterOnly}</p>
          <p className="model-acts__explanation">{MAPPING_TEXTS.signed}</p>
        </>
      ) : (
        <SavedNotice />
      )}
      {message === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {message}
        </Banner>
      )}
      <ActionBar placement={ActionBarPlacement.Screen}>
        {before === undefined ? (
          <>
            <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
              {MAPPING_TEXTS.cancel}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="check-circle" />}
              busy={busy}
              disabled={!ready}
              onClick={() => {
                void save();
              }}
            >
              {MAPPING_TEXTS.save}
            </Button>
          </>
        ) : (
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="check" />} onClick={onClose}>
            {MAPPING_TEXTS.understood}
          </Button>
        )}
      </ActionBar>
    </>
  );
}

// The button that had the focus leaves with the save, so the line of the saved change takes it
// (WCAG 2.2, 2.4.3).
function SavedNotice(): ReactNode {
  const line = useRef<HTMLDivElement>(null);
  useEffect(() => {
    line.current?.focus();
  }, []);
  return (
    <div ref={line} tabIndex={-1}>
      <Banner tone={BannerTone.Success} icon={<Glyph name="check-circle" />} role="status">
        {MAPPING_TEXTS.saved}
      </Banner>
    </div>
  );
}

interface MappingLinesProps {
  readonly saved: readonly CategoryMapping[];
  readonly values: readonly JobValue[];
  readonly chosen: ReadonlyMap<string, string>;
  readonly before: ReadonlyMap<string, string> | undefined;
  readonly onChoose: (category: string, value: string) => void;
}

// The two columns of the frame: a select per category while she changes it, its name once saved.
function MappingLines({ saved, values, chosen, before, onChoose }: MappingLinesProps): ReactNode {
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  if (saved.length === 0) {
    return <p className="model-acts__note">{MAPPING_TEXTS.noLines}</p>;
  }
  const nameOf = (value: string): string => {
    const found = values.find((one) => one.value === value);
    if (found === undefined) {
      return MAPPING_TEXTS.unseenValue;
    }
    const name = valueLabel(found, RANK_LABELS);
    return found.status === 'Current' ? name : MAPPING_TEXTS.retired(name);
  };
  const wanted = foldText(search);
  const found = saved.filter((line) =>
    foldText(`${line.model_category} ${nameOf(line.mapped_value)}`).includes(wanted),
  );
  const pageCount = Math.max(1, Math.ceil(found.length / LINES_PER_PAGE));
  // A search starts at its first page, so no page lies past the last one.
  const first = (page - 1) * LINES_PER_PAGE;
  return (
    <div className="model-acts__lines-group">
      {saved.length > LINES_PER_PAGE ? (
        <SearchField
          label={MAPPING_TEXTS.search}
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
        />
      ) : null}
      {found.length === 0 ? (
        <p className="model-acts__note">{MAPPING_TEXTS.noMatch}</p>
      ) : (
        <>
          <p className="model-acts__header" aria-hidden="true">
            <span>{MAPPING_TEXTS.categoryColumn}</span>
            <span>{MAPPING_TEXTS.valueColumn}</span>
          </p>
          <ul className="model-acts__lines">
            {found.slice(first, first + LINES_PER_PAGE).map((line) => {
              const value = chosen.get(line.model_category) ?? line.mapped_value;
              // Before a save, «Antes» names the value that the core holds; after it, the old one.
              const old = before?.get(line.model_category) ?? line.mapped_value;
              const current = before === undefined ? value : line.mapped_value;
              return (
                <li key={line.model_category} className="model-acts__line">
                  <span className="model-acts__category">{line.model_category}</span>
                  <span className="model-acts__arrow" aria-hidden="true">
                    <Glyph name="arrow-right" />
                  </span>
                  <span className="model-acts__value">
                    {before === undefined ? (
                      <SelectField
                        label={MAPPING_TEXTS.selectLabel(line.model_category)}
                        labelHidden
                        options={[
                          ...choicesFor(values, line.mapped_value).map((one) => ({
                            value: one.value,
                            label: nameOf(one.value),
                          })),
                          ...(values.some((one) => one.value === line.mapped_value)
                            ? []
                            : [{ value: line.mapped_value, label: MAPPING_TEXTS.unseenValue }]),
                        ]}
                        value={value}
                        onValueChange={(next) => {
                          onChoose(line.model_category, next);
                        }}
                      />
                    ) : (
                      <span className="model-acts__saved">{nameOf(line.mapped_value)}</span>
                    )}
                    {current === old ? null : (
                      <span className="model-acts__note">{MAPPING_TEXTS.before(nameOf(old))}</span>
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
          {pageCount > 1 ? (
            <Pagination page={page} pageCount={pageCount} onPageChange={setPage} />
          ) : null}
        </>
      )}
    </div>
  );
}

// The reason of the first read that failed, or none.
function failedRead(...reads: readonly Read<unknown>[]): string | undefined {
  for (const read of reads) {
    if (read.kind === 'failed') {
      return read.message;
    }
  }
  return undefined;
}

async function readMapping(
  api: LocalApi,
  member: PersonId,
  model: ModelId,
): Promise<Loaded<readonly CategoryMapping[]>> {
  const result = await api.call('/models/list_category_mappings', {
    ml_practitioner: member,
    model,
  });
  return result.outcome === CallOutcome.Done
    ? { kind: 'ready', value: result.answer }
    : { kind: 'failed', message: failureText(result, ACT_FAILURES) };
}

// A model maps its categories to the values of its fields, one field as a rule (UC-28 V4).
async function readValuesOfJobs(
  api: LocalApi,
  member: PersonId,
  jobs: readonly string[],
): Promise<Loaded<readonly JobValue[]>> {
  const reads = await Promise.all(jobs.map((job) => readJobValues(api, member, job)));
  const values: JobValue[] = [];
  for (const read of reads) {
    if (read.kind !== 'ready') {
      return read;
    }
    values.push(...read.value);
  }
  return { kind: 'ready', value: values };
}
