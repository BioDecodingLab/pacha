/**
 * The characteristics of a species inside the new and edit dialogs: the expert chooses some, adds
 * one to the species' list or corrects its wording (UC-49 V4, D-983). Each act is saved at once
 * and signed, so withdrawing the dialog keeps it (V2).
 */

import { type KeyboardEvent, type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ChoiceChips } from '../../components/ChoiceChips.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import { exceptionOf, failureText } from './calls.ts';
import type { Characteristic } from './catalogue-view.ts';
import { TEXTS } from './texts.ts';

export interface CharacteristicsProps {
  readonly member: PersonId;
  /** The species of the list. Key the component by it, so one species never shows another's. */
  readonly species: string;
  readonly chosen: readonly string[];
  readonly onChoose: (chosen: readonly string[]) => void;
}

// The species' list of characteristics, read again after each change to it.
function useList(member: PersonId, species: string) {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const loaded = useLoaded<readonly Characteristic[]>(
    async () => {
      const result = await api.call('/annotation/list_characteristics', {
        expert: member,
        species,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${species}/${String(revision)}`,
  );
  return {
    loaded,
    reload: () => {
      setRevision((current) => current + 1);
    },
  };
}

type Editor = { readonly kind: 'closed' } | { readonly kind: 'add' } | { readonly kind: 'correct' };

// The chips of a list that was read; a list still being read or refused is never called empty.
function ListChips({
  loaded,
  chosen,
  onChoose,
  onRetry,
}: {
  readonly loaded: Loaded<readonly Characteristic[]>;
  readonly chosen: readonly string[];
  readonly onChoose: (chosen: readonly string[]) => void;
  readonly onRetry: () => void;
}): ReactNode {
  if (loaded.kind === 'loading') {
    return (
      <p className="individual-note" role="status">
        {TEXTS.readingList}
      </p>
    );
  }
  if (loaded.kind === 'failed') {
    return (
      <>
        <p className="photo-chooser__error" role="alert">
          {loaded.message}
        </p>
        <Button variant={ButtonVariant.Soft} onClick={onRetry}>
          {TEXTS.retry}
        </Button>
      </>
    );
  }
  return loaded.value.length === 0 ? (
    <p className="individual-note">{TEXTS.emptyList}</p>
  ) : (
    <ChoiceChips
      label={TEXTS.characteristics}
      options={loaded.value.map((entry) => ({
        value: entry.characteristic,
        label: entry.wording,
      }))}
      value={chosen}
      onValueChange={onChoose}
      tick
    />
  );
}

/**
 * Draws the species' list of characteristics, with the acts that add and correct one.
 *
 * @param props - The species and the characteristics chosen so far.
 * @returns The field set of the dialog.
 */
export function Characteristics(props: CharacteristicsProps): ReactNode {
  const { member, species, chosen, onChoose } = props;
  const api = useLocalApi();
  const { loaded, reload } = useList(member, species);
  const list = loaded.kind === 'ready' ? loaded.value : [];
  const [editor, setEditor] = useState<Editor>({ kind: 'closed' });
  const [corrected, setCorrected] = useState<string>();
  const [wording, setWording] = useState('');
  const [message, setMessage] = useState<string>();
  const [busy, setBusy] = useState(false);

  const close = (): void => {
    setEditor({ kind: 'closed' });
    setCorrected(undefined);
    setWording('');
  };
  const save = async (): Promise<void> => {
    const trimmed = wording.trim();
    if (trimmed === '' || busy) {
      return;
    }
    setBusy(true);
    const result =
      corrected === undefined
        ? await api.call('/annotation/create_characteristic', {
            expert: member,
            species,
            wording: trimmed,
          })
        : await api.call('/annotation/update_characteristic', {
            expert: member,
            characteristic: corrected,
            wording: trimmed,
          });
    setBusy(false);
    if (result.outcome !== CallOutcome.Done) {
      setMessage(
        exceptionOf(result) === 'CharacteristicAlreadyListed'
          ? TEXTS.alreadyListed(trimmed)
          : failureText(result),
      );
      return;
    }
    setMessage(undefined);
    close();
    reload();
  };
  // Enter in this field saves the wording and must not submit the individual's form.
  const handleKey = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'Enter') {
      event.preventDefault();
      void save();
    }
  };

  return (
    <fieldset className="characteristics">
      <legend>{TEXTS.characteristics}</legend>
      <div className="characteristics__acts">
        <ListChips loaded={loaded} chosen={chosen} onChoose={onChoose} onRetry={reload} />
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="plus" />}
          onClick={() => {
            close();
            setEditor({ kind: 'add' });
          }}
        >
          {TEXTS.addCharacteristic}
        </Button>
        {list.length === 0 ? null : (
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="pencil" />}
            onClick={() => {
              close();
              setEditor({ kind: 'correct' });
            }}
          >
            {TEXTS.correctList}
          </Button>
        )}
      </div>
      {editor.kind === 'correct' && corrected === undefined ? (
        <ul className="characteristics__list">
          {list.map((entry) => (
            <li key={entry.characteristic}>
              <Button
                variant={ButtonVariant.Text}
                onClick={() => {
                  setCorrected(entry.characteristic);
                  setWording(entry.wording);
                }}
              >
                {TEXTS.correct(entry.wording)}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      {editor.kind === 'add' || corrected !== undefined ? (
        <div className="characteristics__editor">
          <TextField
            label={
              corrected === undefined
                ? TEXTS.newWording
                : TEXTS.wordingOf(
                    list.find((entry) => entry.characteristic === corrected)?.wording ?? '',
                  )
            }
            optional
            value={wording}
            onKeyDown={handleKey}
            onChange={(event) => {
              setWording(event.target.value);
              setMessage(undefined);
            }}
          />
          <Button variant={ButtonVariant.Soft} busy={busy} onClick={() => void save()}>
            {corrected === undefined ? TEXTS.add : TEXTS.saveWording}
          </Button>
        </div>
      ) : null}
      {message === undefined ? null : (
        <p className="photo-chooser__error" role="alert">
          {message}
        </p>
      )}
      <p className="individual-note">{TEXTS.listNote}</p>
    </fieldset>
  );
}
