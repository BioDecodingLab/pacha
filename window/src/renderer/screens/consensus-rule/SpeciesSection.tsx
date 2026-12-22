/**
 * The species of the rule page: the sensitive species, the threat categories of each species,
 * the experts' proposals and the accepted rank of each species group (frame 793:106668,
 * UC-37 V2, V3 and E5, D-696, D-946).
 *
 * The names come from the species field's values. While the core cannot give them, the section
 * says so and her parameters keep what the version holds (D-1114).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type SyntheticEvent, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { failureText, type NameState, type RuleData, type SpeciesName } from './calls.ts';
import {
  listedSpecies,
  type RuleParameters,
  type ThreatCategory,
  threatOf,
  withCategories,
  withProposal,
} from './rule-view.ts';
import { CATEGORIES, LISTS, TEXTS } from './texts.ts';
import '../../components/dialog.css';

type Proposal = components['schemas']['ThreatCategoryProposalView'];

/**
 * Names a species by its common name and its scientific name (CODING_RULES, section 3).
 *
 * @param species - The species, or nothing when the core does not name it.
 * @returns The text.
 */
export function speciesText(species: SpeciesName | undefined): string {
  if (species === undefined) {
    return TEXTS.aSpecies;
  }
  return species.scientificName === null
    ? species.name
    : `${species.name} (${species.scientificName})`;
}

/** What the species section shows. */
export interface SpeciesSectionProps {
  readonly coordinator: PersonId;
  readonly names: NameState;
  /** The parameters of the version in force. */
  readonly base: RuleParameters;
  /** Her parameters. */
  readonly draft: RuleParameters;
  readonly onDraft: (draft: RuleParameters) => void;
  readonly proposals: RuleData['proposals'];
  /** Called when a rejection took a proposal off the list. */
  readonly onRejected: (proposal: string) => void;
  /** Writes a time of the core as the page shows it. */
  readonly time: (iso: string) => string;
}

/**
 * Draws the species section.
 *
 * @param props - The names, the parameters, the proposals and the handlers.
 * @returns The section.
 */
export function SpeciesSection(props: SpeciesSectionProps): ReactNode {
  const { names, draft } = props;
  let body: ReactNode;
  if (names.kind === 'loading') {
    body = <p className="rule-note">{TEXTS.namesLoading}</p>;
  } else if (names.kind === 'ready') {
    body = <NamedSpecies {...props} species={names.value.species} />;
  } else {
    body = (
      <>
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {names.kind === 'notBuilt' ? TEXTS.notBuilt : names.message}
        </Banner>
        <p className="rule-note">{TEXTS.keptSpecies(draft.sensitive_species.length)}</p>
      </>
    );
  }
  return (
    <section className="rule-group" aria-labelledby="rule-species">
      <h3 id="rule-species">{TEXTS.species}</h3>
      {body}
      <h4>{TEXTS.ranks}</h4>
      <p className="rule-note">
        {draft.accepted_ranks.length === 0 ? TEXTS.noGroups : TEXTS.notBuilt}
      </p>
    </section>
  );
}

function NamedSpecies({
  coordinator,
  base,
  draft,
  onDraft,
  proposals,
  onRejected,
  time,
  species,
}: SpeciesSectionProps & { readonly species: ReadonlyMap<string, SpeciesName> }): ReactNode {
  const [explained, setExplained] = useState<string | undefined>(undefined);
  const [edited, setEdited] = useState<string | undefined>(undefined);
  const locked = listedSpecies(base, draft);
  const named = (id: string): string => speciesText(species.get(id));
  const byName = (a: string, b: string): number => named(a).localeCompare(named(b), 'es');
  const sensitive = [...draft.sensitive_species].sort(byName);
  const offered = [...species]
    .filter(([, each]) => each.current)
    .map(([id]) => id)
    .sort(byName);
  return (
    <>
      <h4 id="rule-sensitive">{TEXTS.sensitive}</h4>
      {sensitive.length === 0 ? <p className="rule-note">{TEXTS.noSensitive}</p> : null}
      <ul className="rule-chips" aria-labelledby="rule-sensitive">
        {sensitive.map((id) => (
          <li key={id}>
            <button
              type="button"
              className={`rule-chip${locked.has(id) ? ' rule-chip--locked' : ''}`}
              aria-label={locked.has(id) ? TEXTS.locked(named(id)) : TEXTS.remove(named(id))}
              onClick={() => {
                if (locked.has(id)) {
                  setExplained(id);
                  return;
                }
                setExplained(undefined);
                onDraft({
                  ...draft,
                  sensitive_species: draft.sensitive_species.filter((each) => each !== id),
                });
              }}
            >
              {locked.has(id) ? <Glyph name="lock" /> : null}
              <span>{named(id)}</span>
              {locked.has(id) ? null : <Glyph name="close" />}
            </button>
          </li>
        ))}
      </ul>
      {explained === undefined ? null : (
        <div className="rule-stays" role="alert">
          <p>
            <strong>{TEXTS.staysTitle(named(explained))}</strong>
          </p>
          <p>{TEXTS.stays}</p>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="check" />}
            onClick={() => {
              setExplained(undefined);
            }}
          >
            {TEXTS.understood}
          </Button>
        </div>
      )}
      {sensitive
        .filter((id) => listedSpecies(base).has(id) && !listedSpecies(draft).has(id))
        .map((id) => (
          <p key={id} className="rule-note">
            {TEXTS.lowered(named(id))}
          </p>
        ))}
      <SelectField
        label={TEXTS.addSpecies}
        placeholder={TEXTS.choose}
        value={undefined}
        options={offered
          .filter((id) => !draft.sensitive_species.includes(id))
          .map((id) => ({ value: id, label: named(id) }))}
        onValueChange={(id) => {
          onDraft({ ...draft, sensitive_species: [...draft.sensitive_species, id] });
        }}
      />
      <p className="rule-note">{TEXTS.sensitiveNote}</p>

      <h4>{TEXTS.categories}</h4>
      <p className="rule-note">{TEXTS.categoriesNote}</p>
      <SelectField
        label={TEXTS.editCategories}
        placeholder={TEXTS.choose}
        value={edited}
        options={offered.map((id) => ({ value: id, label: named(id) }))}
        onValueChange={setEdited}
      />
      {edited === undefined ? null : (
        <div className="rule-pair">
          <CurrentCategories key={edited} coordinator={coordinator} species={edited} />
          {(['iucn', 'national'] as const).map((list) => (
            <SelectField<ThreatCategory | 'none'>
              key={list}
              label={`${LISTS[list === 'iucn' ? 'IUCN' : 'national']}: ${named(edited)}`}
              value={threatOf(draft, edited)[list] ?? 'none'}
              options={[
                { value: 'none', label: TEXTS.noCategory },
                ...Object.entries(CATEGORIES).map(([value, label]) => ({
                  value: value as ThreatCategory,
                  label,
                })),
              ]}
              onValueChange={(category) => {
                onDraft(
                  withCategories(draft, {
                    ...threatOf(draft, edited),
                    [list]: category === 'none' ? null : category,
                  }),
                );
              }}
            />
          ))}
        </div>
      )}
      {proposals.length === 0 ? (
        <p className="rule-note">{TEXTS.noProposals}</p>
      ) : (
        <>
          <h4 id="rule-proposals">{TEXTS.proposals}</h4>
          <ul className="rule-proposals" aria-labelledby="rule-proposals">
            {proposals.map((proposal) => (
              <ProposalItem
                key={proposal.proposal}
                coordinator={coordinator}
                proposal={proposal}
                name={named(proposal.species)}
                by={proposal.proposed_by}
                when={time(proposal.proposed_at)}
                accepted={draft.accepted_proposals.includes(proposal.proposal)}
                onAccept={() => {
                  onDraft({
                    ...withProposal(draft, proposal),
                    accepted_proposals: [...draft.accepted_proposals, proposal.proposal],
                  });
                }}
                onUndo={() => {
                  // The categories and the sensitive species go back to what the version
                  // holds for this species, whatever she entered since. The other proposals
                  // that she accepted for it enter again.
                  const held = base.threat_categories.filter(
                    (each) => each.species === proposal.species,
                  );
                  const sensitiveSpecies = draft.sensitive_species.filter(
                    (each) => each !== proposal.species || base.sensitive_species.includes(each),
                  );
                  const accepted = draft.accepted_proposals.filter(
                    (each) => each !== proposal.proposal,
                  );
                  const restored: RuleParameters = {
                    ...draft,
                    threat_categories: [
                      ...draft.threat_categories.filter(
                        (each) => each.species !== proposal.species,
                      ),
                      ...held,
                    ],
                    sensitive_species: sensitiveSpecies,
                    accepted_proposals: accepted,
                  };
                  onDraft(
                    proposals
                      .filter(
                        (each) =>
                          each.species === proposal.species && accepted.includes(each.proposal),
                      )
                      .reduce(withProposal, restored),
                  );
                }}
                onRejected={() => {
                  onRejected(proposal.proposal);
                }}
              />
            ))}
          </ul>
        </>
      )}
    </>
  );
}

// The categories that the version in force gives one species, beside which she changes them or
// accepts a proposal (UC-37 V2).
function CurrentCategories({
  coordinator,
  species,
}: {
  readonly coordinator: PersonId;
  readonly species: string;
}): ReactNode {
  const api = useLocalApi();
  const threat = useLoaded<components['schemas']['SpeciesThreat']>(async () => {
    const result = await api.call('/annotation/get_species_threat', { coordinator, species });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, species);
  if (threat.kind !== 'ready') {
    return threat.kind === 'failed' ? <p className="rule-note">{threat.message}</p> : null;
  }
  const { iucn, national } = threat.value;
  const word = (category: ThreatCategory | null): string =>
    category === null ? TEXTS.noCategory : CATEGORIES[category];
  return <p className="rule-note">{TEXTS.today(word(iucn), word(national))}</p>;
}

interface ProposalItemProps {
  readonly coordinator: PersonId;
  readonly proposal: Proposal;
  readonly name: string;
  readonly by: string;
  readonly when: string;
  readonly accepted: boolean;
  readonly onAccept: () => void;
  readonly onUndo: () => void;
  readonly onRejected: () => void;
}

function ProposalItem({
  coordinator,
  proposal,
  name,
  by,
  when,
  accepted,
  onAccept,
  onUndo,
  onRejected,
}: ProposalItemProps): ReactNode {
  const api = useLocalApi();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [sending, setSending] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const reject = async (event: SyntheticEvent<HTMLFormElement, SubmitEvent>): Promise<void> => {
    event.preventDefault();
    setSending(true);
    const result = await api.call('/annotation/reject_threat_category_proposal', {
      coordinator,
      threat_category_proposal: proposal.proposal,
      reason: reason.trim(),
    });
    setSending(false);
    if (result.outcome === CallOutcome.Done) {
      setOpen(false);
      onRejected();
    } else {
      setFailure(
        result.outcome === CallOutcome.Refused && result.refusal.status === 409
          ? TEXTS.alreadyDecided
          : failureText(result),
      );
    }
  };
  return (
    <li className="rule-proposal">
      <p>
        <strong>
          {TEXTS.proposal(name, LISTS[proposal.threat_list], CATEGORIES[proposal.category])}
        </strong>
      </p>
      <p className="rule-note">{TEXTS.proposedBy(by, when)}</p>
      <CurrentCategories coordinator={coordinator} species={proposal.species} />
      {accepted ? (
        <div className="rule-param__marks">
          <span>{TEXTS.accepted}</span>
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="arrow-u-up-left" />}
            onClick={onUndo}
          >
            {TEXTS.undo}
          </Button>
        </div>
      ) : (
        <div className="rule-param__marks">
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="check" />}
            aria-label={TEXTS.accept(name)}
            onClick={onAccept}
          >
            {TEXTS.acceptShort}
          </Button>
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="close" />}
            aria-label={TEXTS.reject(name)}
            onClick={() => {
              setReason('');
              setFailure(undefined);
              setOpen(true);
            }}
          >
            {TEXTS.rejectShort}
          </Button>
        </div>
      )}
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="dialog-veil">
            <Dialog.Content className="dialog">
              <form
                className="dialog__form"
                onSubmit={(event) => {
                  void reject(event);
                }}
              >
                <div className="dialog__texts">
                  <Dialog.Title className="dialog__title">{TEXTS.rejectTitle}</Dialog.Title>
                  <Dialog.Description className="dialog__description">
                    {TEXTS.rejectDescription}
                  </Dialog.Description>
                </div>
                <TextField
                  label={TEXTS.reason}
                  value={reason}
                  onChange={(event) => {
                    setReason(event.target.value);
                  }}
                />
                {failure === undefined ? null : (
                  <Banner
                    tone={BannerTone.Error}
                    icon={<Glyph name="warning-circle" />}
                    role="alert"
                  >
                    {failure}
                  </Banner>
                )}
                <div className="rule-actions">
                  <Dialog.Close asChild>
                    <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
                      {TEXTS.cancel}
                    </Button>
                  </Dialog.Close>
                  <Button
                    type="submit"
                    variant={ButtonVariant.Primary}
                    icon={<Glyph name="check" />}
                    busy={sending}
                    disabled={reason.trim() === ''}
                  >
                    {TEXTS.rejectShort}
                  </Button>
                </div>
              </form>
            </Dialog.Content>
          </Dialog.Overlay>
        </Dialog.Portal>
      </Dialog.Root>
    </li>
  );
}
