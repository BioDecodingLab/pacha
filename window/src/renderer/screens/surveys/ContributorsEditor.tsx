/**
 * The contributors of a survey as a coordinator changes them: a chip for each, and the fields
 * that add one (UC-35 Create and Update, step 1, D-607).
 *
 * The form of a new survey and the card «Colaboradores» of a survey's page share this editor, so
 * the rules of a contributor stay in one place.
 */

import { type ReactNode, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl, SegmentSize } from '../../components/SegmentedControl.tsx';
import { TextField } from '../../components/TextField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { MemberNameField } from './MemberNameField.tsx';
import { ReadFailure } from './SurveyDialogs.tsx';
import { type ChosenContributor, suggestedMembers } from './survey-view.ts';
import { TEXTS } from './texts.ts';
import { type PersonListItem, useMembers } from './use-members.ts';

type ContributorKind = components['schemas']['ContributorKind'];

/** What the editor of contributors shows. */
export interface ContributorsEditorProps {
  /** The coordinator who changes the list, on whose behalf the members are read. */
  readonly member: PersonId;
  /** The contributors of the survey so far. */
  readonly contributors: readonly ChosenContributor[];
  /**
   * Receives the contributor that she adds. The owner calls `accept` once it keeps her, and only
   * then do the fields clear, so a save that fails leaves what she typed. The owner calls
   * `refocus` instead when the list changes under her without her act, as after UC-35 E5.
   */
  readonly onAdd: (added: ChosenContributor, accept: () => void, refocus: () => void) => void;
  /** Receives the contributor that she takes off; the owner answers as for `onAdd`. */
  readonly onRemove: (removed: ChosenContributor, accept: () => void, refocus: () => void) => void;
  /** Whether a save is under way, so that no second act starts from the list on show. */
  readonly busy?: boolean;
  /** What stands in place of the chips while the survey credits nobody. */
  readonly emptyText?: string;
  /** Whether «Colaboradores» only names the group, because the card already writes it. */
  readonly legendHidden?: boolean;
  /**
   * Whether the name reads «opcional», which is true of the form of a new survey: a survey may
   * credit nobody. On the card, these fields only add, and «Añadir» waits for a name.
   */
  readonly nameOptional?: boolean;
}

/**
 * Draws the contributors of a survey, each with a role, and the fields that add one.
 *
 * The form of a new survey keeps the list until it saves the survey, and the survey's page saves
 * each change at once, so the list itself belongs to the caller.
 *
 * A contributor is a member, picked from the suggestions while she types, or a name typed by
 * hand and marked as a person or an institution, never both (I-83). A name left as «Persona»
 * counts as a person's, as UC-35 step 1 says (D-607, D-762, D-928).
 *
 * @param props - The coordinator, the list and its handlers.
 * @returns The group of fields.
 */
export function ContributorsEditor({
  member,
  contributors,
  onAdd,
  onRemove,
  busy = false,
  emptyText,
  legendHidden = false,
  nameOptional = false,
}: ContributorsEditorProps): ReactNode {
  const { listing, retry } = useMembers(member);
  const [typedName, setTypedName] = useState('');
  const [picked, setPicked] = useState<PersonListItem | undefined>(undefined);
  const [kind, setKind] = useState<ContributorKind>('person');
  const [role, setRole] = useState('');
  const nameBox = useRef<HTMLDivElement>(null);
  const suggestions = suggestedMembers(
    listing.kind === 'ready' ? listing.value : [],
    typedName,
    contributors.map((chosen) => chosen.entry.member),
  );
  // A button that adds or removes a contributor goes off or away, and so may a button when the
  // list changes under her, so the focus returns to the name, where the next contributor starts
  // (WCAG 2.2, criterion 2.4.3).
  const focusName = (): void => {
    nameBox.current?.querySelector('input')?.focus();
  };
  // After UC-35 E5 the member that she picked may stand among the contributors already, and one
  // account is credited once.
  const creditedAlready =
    picked !== undefined && contributors.some((chosen) => chosen.entry.member === picked.person);
  const complete = typedName.trim() !== '' && role.trim() !== '' && !creditedAlready;
  const add = (): void => {
    if (busy || !complete) {
      return;
    }
    const trimmed = role.trim();
    const chosen: ChosenContributor =
      picked === undefined
        ? {
            name: typedName.trim(),
            entry: { member: null, typed_name: typedName.trim(), typed_kind: kind, role: trimmed },
          }
        : {
            name: picked.full_name,
            entry: { member: picked.person, typed_name: null, typed_kind: null, role: trimmed },
          };
    onAdd(
      chosen,
      () => {
        setTypedName('');
        setPicked(undefined);
        setKind('person');
        setRole('');
        focusName();
      },
      focusName,
    );
  };
  return (
    <fieldset className="survey-contributors">
      <legend className={legendHidden ? 'visually-hidden' : 'survey-contributors__legend'}>
        {TEXTS.contributorsLegend}
      </legend>
      {contributors.length > 0 ? (
        <ContributorChips
          contributors={contributors}
          busy={busy}
          onRemove={(removed) => {
            onRemove(removed, focusName, focusName);
          }}
        />
      ) : (
        emptyText !== undefined && <p className="surveys__text">{emptyText}</p>
      )}
      <div className="survey-fields survey-fields--contributor">
        <MemberNameField
          ref={nameBox}
          value={typedName}
          readOnly={busy}
          optional={nameOptional}
          suggestions={suggestions}
          picked={picked !== undefined}
          onType={(text) => {
            setTypedName(text);
            setPicked(undefined);
          }}
          onPick={(chosen) => {
            setTypedName(chosen.full_name);
            setPicked(chosen);
          }}
        />
        {picked === undefined ? (
          <SegmentedControl<ContributorKind>
            label={TEXTS.contributorKind}
            options={[
              { value: 'person', label: TEXTS.kindPerson },
              { value: 'institution', label: TEXTS.kindInstitution },
            ]}
            value={kind}
            onValueChange={setKind}
            size={SegmentSize.Compact}
          />
        ) : (
          <p className="survey-contributors__picked">
            <span className="surveys__chip-icon" aria-hidden="true">
              <Glyph name="user" />
            </span>
            {TEXTS.accountMark}
          </p>
        )}
        <TextField
          label={TEXTS.contributorRole}
          value={role}
          // A contributor has a role (D-762), so the field never reads «opcional», and its hint
          // says why «Añadir» waits for one. The input is not required, because the browser
          // refuses to create a survey over an empty required input.
          required={false}
          readOnly={busy}
          hint={TEXTS.contributorRoleHint}
          onChange={(event) => {
            setRole(event.target.value);
          }}
          // In the form of a new survey, Enter would create the survey without the contributor
          // that these fields still hold, so Enter here adds it instead.
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              add();
            }
          }}
        />
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="plus" />}
          disabled={!complete}
          busy={busy && complete}
          onClick={add}
        >
          {TEXTS.addContributor}
        </Button>
      </div>
      {/* A live region that stays on the page, so a screen reader hears why «Añadir» is off. */}
      <p role="status" className={creditedAlready ? 'surveys__text' : 'visually-hidden'}>
        {creditedAlready ? TEXTS.alreadyContributor(picked.full_name) : ''}
      </p>
      <p className="surveys__legend">
        <span className="surveys__chip-icon" aria-hidden="true">
          <Glyph name="user" />
        </span>
        {TEXTS.contributorsLegendNote}
      </p>
      {listing.kind === 'failed' ? (
        <ReadFailure
          message={TEXTS.membersUnread(listing.message)}
          onRetry={() => {
            retry();
            // The button leaves the page once the read succeeds, and would take the focus
            // with it (WCAG 2.2, criterion 2.4.3).
            focusName();
          }}
        />
      ) : null}
    </fieldset>
  );
}

// A chip keeps its key while others come and go before it, so its «Quitar» keeps the focus. A
// number tells apart two entries with the same contributor and role.
function chipKeys(contributors: readonly ChosenContributor[]): readonly string[] {
  const seen = new Map<string, number>();
  return contributors.map(({ name, entry }) => {
    const contributor = `${entry.member ?? name}/${entry.role}`;
    const earlier = seen.get(contributor) ?? 0;
    seen.set(contributor, earlier + 1);
    return `${contributor}/${String(earlier)}`;
  });
}

/** What the chips of the contributors show. */
interface ContributorChipsProps {
  /** The contributors of the survey so far. */
  readonly contributors: readonly ChosenContributor[];
  /** Whether a save is under way, so that no chip can be taken off. */
  readonly busy: boolean;
  /** Receives the contributor that she takes off. */
  readonly onRemove: (contributor: ChosenContributor) => void;
}

/**
 * Draws one chip per contributor, as the card «Colaboradores» of frame 699:96285 does.
 *
 * The icon marks a member's account and hidden words say the same, so the mark never rests on
 * the picture alone (D-1106). A typed name says whether it is a person's or an institution's,
 * because that mark decides who may see the name (D-928).
 *
 * @param props - The contributors and the handler that takes one off.
 * @returns The list of chips.
 */
function ContributorChips({ contributors, busy, onRemove }: ContributorChipsProps): ReactNode {
  const keys = chipKeys(contributors);
  return (
    <ul className="surveys__chips">
      {contributors.map((chosen, index) => (
        <li key={keys[index]} className="surveys__chip">
          {chosen.entry.member === null ? null : (
            <span className="surveys__chip-icon" aria-hidden="true">
              <Glyph name="user" />
            </span>
          )}
          <span>
            {chosen.name} · {chosen.entry.role}
            {chosen.entry.typed_kind === null ? (
              <span className="surveys__hidden"> ({TEXTS.accountMark})</span>
            ) : (
              ` · ${chosen.entry.typed_kind === 'institution' ? TEXTS.kindInstitution : TEXTS.kindPerson}`
            )}
          </span>
          <button
            type="button"
            className="survey-contributors__remove"
            // Two accounts without a name differ by their role alone.
            aria-label={TEXTS.removeContributorNamed(
              chosen.name === TEXTS.unnamedAccount
                ? `${chosen.name}, ${chosen.entry.role}`
                : chosen.name,
            )}
            // The button keeps the focus while a save is under way, and ignores the press.
            aria-disabled={busy || undefined}
            onClick={() => {
              if (!busy) {
                onRemove(chosen);
              }
            }}
          >
            <Glyph name="close" />
          </button>
        </li>
      ))}
    </ul>
  );
}
