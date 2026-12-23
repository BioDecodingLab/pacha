/**
 * PACHA's lists of cameras, stations and cards for the form's search questions, and the
 * questions on the clock that it proposes (UC-13 V15, D-657). PACHA only reads Epicollect, so
 * the project's manager copies them into the form.
 */

import { type ReactNode, useId, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { failureText } from './calls.ts';
import { MEANING_LABELS, TEXTS } from './texts.ts';

type Lists = components['schemas']['FormLists'];

function ListBox({
  label,
  lines,
}: {
  readonly label: string;
  readonly lines: readonly string[];
}): ReactNode {
  const id = useId();
  return (
    <div className="register-list">
      <label htmlFor={id}>{`${label} · ${String(lines.length)}`}</label>
      <textarea id={id} readOnly rows={6} value={lines.join('\n')} />
    </div>
  );
}

/**
 * Draws the card that prepares the lists, and the lists once prepared.
 *
 * @param props - The coordinator.
 * @returns The card.
 */
export function FormLists({ member }: { readonly member: PersonId }): ReactNode {
  const api = useLocalApi();
  const [lists, setLists] = useState<Lists>();
  const [failure, setFailure] = useState<string>();
  const [busy, setBusy] = useState(false);
  const prepare = async (): Promise<void> => {
    setBusy(true);
    setFailure(undefined);
    const result = await api.call('/field_register/get_form_lists', { coordinator: member });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      setLists(result.answer);
    } else {
      setFailure(failureText(result));
    }
  };
  return (
    <section className="register-card" aria-labelledby="register-lists-title">
      <h2 id="register-lists-title">{TEXTS.lists.title}</h2>
      <p>{TEXTS.lists.description}</p>
      {failure === undefined ? null : <p role="alert">{failure}</p>}
      <Button
        variant={ButtonVariant.Soft}
        icon={<Glyph name="list-checks" />}
        busy={busy}
        onClick={() => {
          void prepare();
        }}
      >
        {TEXTS.lists.prepare}
      </Button>
      {lists === undefined ? null : (
        <FrameDialog
          width="table"
          onClose={() => {
            setLists(undefined);
          }}
          title={TEXTS.lists.title}
          description={TEXTS.lists.description}
          icon={<Glyph name="list-checks" />}
        >
          <ListBox label={TEXTS.lists.cameras} lines={lists.cameras} />
          <ListBox label={TEXTS.lists.stations} lines={lists.stations} />
          <ListBox label={TEXTS.lists.cards} lines={lists.cards} />
          <h3>{TEXTS.lists.others(String(lists.other_card_spellings.length))}</h3>
          <p>{lists.other_card_spellings.join(', ')}</p>
          <h3>{TEXTS.lists.proposed}</h3>
          <ul>
            {lists.proposed_questions.map((meaning) => (
              <li key={meaning}>{MEANING_LABELS[meaning]}</li>
            ))}
          </ul>
        </FrameDialog>
      )}
    </section>
  );
}
