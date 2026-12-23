/**
 * The consensus rule page of UC-37: a coordinator sets the parameters, sees the effect of the
 * new version before she signs it, and reads the rule in force (frames 793:106668, 793:107601,
 * 795:107171 and 960:182873, D-1117).
 *
 * The page keeps no rule of its own. The core checks the ranges, works out the effect and
 * decides whether a change counts, and the page words what it answers.
 */

import { type ReactNode, useEffect, useEffectEvent, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import { type SignedInPerson, useSignedInPerson } from '../../api/sign-in.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { useCalibrationSection } from '../calibration/use-calibration-section.tsx';
import { failureText, type NameState, readNames, readRule, type RuleData } from './calls.ts';
import { EffectSection } from './EffectSection.tsx';
import { fieldName, ParameterCard, parameterLabel, violationText } from './ParameterCard.tsx';
import {
  type Change,
  changesOf,
  formatNumber,
  rebase,
  type RuleParameters,
  sameParameters,
  scaleOf,
  sendable,
  threatOf,
} from './rule-view.ts';
import { speciesText } from './SpeciesSection.tsx';
import { CATEGORIES, LISTS, PARAMETERS, TEXTS } from './texts.ts';
import { VoteCard } from './VoteCard.tsx';
import './consensus-rule.css';

type Schemas = components['schemas'];
type Version = Schemas['ConsensusRuleVersion'];

/** The preview of one draft, which stops counting once she edits the draft. */
interface Preview {
  readonly of: RuleParameters;
  readonly preview: Schemas['RulePreview'];
  readonly warning: Schemas['FeasibilityWarning'] | null;
}

/** What the page says beside the parameters. */
type Notice =
  | { readonly kind: 'meanwhile'; readonly version: Version }
  | { readonly kind: 'superseded'; readonly version: Version }
  | { readonly kind: 'error'; readonly message: string };

/** Where her change stands. */
type Phase = 'editing' | 'working' | 'sending' | 'waiting' | 'confirmed';

// How long the page waits before it reads again for the store's confirmation (UC-37 main.4).
const RETRY_MS = 5_000;

/**
 * Writes a time of the core as the page shows it, in this computer's time zone.
 *
 * @param iso - The time.
 * @returns The text, such as «02/10/2026 16:20».
 */
export function timeText(iso: string): string {
  return new Intl.DateTimeFormat('es-EC', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  })
    .format(new Date(iso))
    .replace(',', '');
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * @returns The screen.
 */
export function ConsensusRuleScreen(): ReactNode {
  return <ConsensusRule person={useSignedInPerson()} />;
}

/**
 * Draws the consensus rule page.
 *
 * @param props - The person who uses PACHA, or none before she enters, and how long the page
 *   waits before it reads again while the store has not stamped her change.
 * @returns The page.
 */
export function ConsensusRule({
  person,
  retryMs = RETRY_MS,
}: {
  readonly person: SignedInPerson | undefined;
  readonly retryMs?: number;
}): ReactNode {
  const api = useLocalApi();
  const [retries, setRetries] = useState(0);
  const coordinator = person?.roles.includes('coordinator') === true ? person.person : undefined;
  const key = `${coordinator ?? ''}/${String(retries)}`;
  const rule: Loaded<RuleData> = useLoaded(
    async () => (coordinator === undefined ? { kind: 'loading' } : readRule(api, coordinator)),
    key,
  );
  const [named, setNamed] = useState<NameState>({ kind: 'loading' });
  useEffect(() => {
    let current = true;
    if (coordinator !== undefined) {
      void readNames(api, coordinator).then((next) => {
        if (current) {
          setNamed(next);
        }
      });
    }
    return () => {
      current = false;
    };
  }, [api, coordinator, retries]);

  if (person !== undefined && coordinator === undefined) {
    return (
      <div className="rule-page">
        <PageHeader title={TEXTS.title} />
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {TEXTS.noRole}
        </Banner>
      </div>
    );
  }
  if (person === undefined || coordinator === undefined || rule.kind !== 'ready') {
    return (
      <div className="rule-page">
        <PageHeader title={TEXTS.title} />
        {rule.kind === 'failed' ? (
          <>
            <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
              {rule.message}
            </Banner>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrows-clockwise" />}
              onClick={() => {
                setRetries(retries + 1);
              }}
            >
              {TEXTS.retry}
            </Button>
          </>
        ) : (
          <p className="rule-note">{TEXTS.loading}</p>
        )}
      </div>
    );
  }
  return (
    <RuleEditor
      key={coordinator}
      person={person}
      initial={rule.value}
      names={named}
      retryMs={retryMs}
    />
  );
}

function RuleEditor({
  person,
  initial,
  names,
  retryMs,
}: {
  readonly person: SignedInPerson;
  readonly initial: RuleData;
  readonly names: NameState;
  readonly retryMs: number;
}): ReactNode {
  const api = useLocalApi();
  const coordinator = person.person;
  const [base, setBase] = useState<Version>(initial.version);
  const [infos, setInfos] = useState(initial.infos);
  const [draft, setDraft] = useState<RuleParameters>(initial.version.parameters);
  const [proposals, setProposals] = useState(initial.proposals);
  const [broken, setBroken] = useState<ReadonlySet<string>>(new Set());
  const [shown, setShown] = useState<Preview | undefined>(undefined);
  const [phase, setPhase] = useState<Phase>('editing');
  const [notice, setNotice] = useState<Notice | undefined>(undefined);
  // The parameters of the version that her confirmed change replaced (UC-37 main.4).
  const [previous, setPrevious] = useState<RuleParameters>(initial.version.parameters);
  // Counts the reads that found no stamp yet, so that each one schedules the next.
  const [reads, setReads] = useState(0);
  // A new edition remounts the values of the card, so a text that is no number goes with it.
  const [edition, setEdition] = useState(0);
  const page = useRef<HTMLDivElement>(null);
  const changed = !sameParameters(base.parameters, draft);
  // Once the store stamps her change, the page still marks what it replaced until she edits
  // again, as frame 960:182873 draws it (D-1117).
  const compared = phase === 'confirmed' ? previous : base.parameters;
  const changes = changesOf(base.parameters, draft);
  const outgoing = sendable(base.parameters, draft);
  const violations = useLoaded<readonly Schemas['RangeViolation'][]>(
    async () => {
      if (!changed) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/annotation/list_range_violations', {
        coordinator,
        parameters: outgoing.parameters,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    changed ? `${String(base.version)} ${JSON.stringify(outgoing.parameters)}` : '',
  );
  const errors = new Map(
    (violations.kind === 'ready' ? violations.value : []).map((each) => [
      each.parameter,
      violationText(each, names),
    ]),
  );
  for (const field of outgoing.withoutHighest) {
    errors.set(
      `number_field_limits[${field}].range_high`,
      TEXTS.needsHighest(fieldName(names, field)),
    );
  }
  const preview = shown !== undefined && sameParameters(shown.of, draft) ? shown : undefined;

  const edit = (next: RuleParameters): void => {
    // «Volver a todos los recomendados» stays on the page when nothing differs, and a press on
    // it then must not take the new version's card away.
    if (sameParameters(next, draft)) {
      return;
    }
    setDraft(next);
    if (phase === 'confirmed') {
      setPhase('editing');
    }
  };

  const retake = (): void => {
    setBroken(new Set());
    setEdition((each) => each + 1);
  };

  const focusInvalid = (): void => {
    page.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  };

  const computeEffect = async (held: Version, of: RuleParameters): Promise<void> => {
    const { parameters, withoutHighest } = sendable(held.parameters, of);
    if (broken.size > 0 || withoutHighest.length > 0) {
      focusInvalid();
      return;
    }
    setPhase('working');
    const ranges = await api.call('/annotation/list_range_violations', {
      coordinator,
      parameters,
    });
    if (ranges.outcome === CallOutcome.Done && ranges.answer.length > 0) {
      setPhase('editing');
      focusInvalid();
      return;
    }
    const [effect, warning] = await Promise.all([
      api.call('/annotation/get_rule_preview', { coordinator, parameters }),
      api.call('/annotation/get_rule_feasibility_warning', { coordinator, parameters }),
    ]);
    setPhase('editing');
    if (effect.outcome !== CallOutcome.Done) {
      const stays =
        effect.outcome === CallOutcome.Refused &&
        effect.refusal.status === 409 &&
        effect.refusal.body.exception === 'SensitiveSpeciesStaysSensitive';
      setNotice({ kind: 'error', message: stays ? TEXTS.staysRefused : failureText(effect) });
      return;
    }
    if (warning.outcome !== CallOutcome.Done) {
      setNotice({ kind: 'error', message: failureText(warning) });
      return;
    }
    setShown({ of, preview: effect.answer, warning: warning.answer });
  };

  const readInForce = async (): Promise<Version | undefined> => {
    const result = await api.call('/annotation/get_consensus_rule', { coordinator });
    if (result.outcome !== CallOutcome.Done) {
      setNotice({ kind: 'error', message: failureText(result) });
      return undefined;
    }
    return result.answer;
  };

  // Moves her changes over the version now in force, and reads its parameters' ranges.
  const moveOnto = async (next: Version): Promise<RuleParameters> => {
    const moved = rebase(base.parameters, draft, next.parameters);
    const listed = await api.call('/annotation/list_rule_parameters', { coordinator });
    if (listed.outcome === CallOutcome.Done) {
      setInfos(listed.answer);
    }
    const waiting = await api.call('/annotation/list_threat_category_proposals', { coordinator });
    if (waiting.outcome === CallOutcome.Done) {
      setProposals(waiting.answer);
    }
    setBase(next);
    // From her latest draft, so that a value she types while these reads run is not lost.
    setDraft((latest) => rebase(base.parameters, latest, next.parameters));
    retake();
    return moved;
  };

  const settle = (inForce: Version): void => {
    if (inForce.version === base.version) {
      setPhase('waiting');
      return;
    }
    setPhase('editing');
    const counted = sameParameters(
      rebase(base.parameters, draft, inForce.parameters),
      inForce.parameters,
    );
    if (!counted) {
      // The effect was worked out over a version that no longer rules, so it goes.
      setShown(undefined);
      setNotice({ kind: 'superseded', version: inForce });
      return;
    }
    setShown(undefined);
    setNotice(undefined);
    setPrevious(base.parameters);
    void moveOnto(inForce).then(() => {
      setPhase('confirmed');
    });
  };

  // A read that fails in the background says nothing: the waiting banner stays, and the next
  // read tries again.
  const recheck = useEffectEvent((result: OperationResult<'/annotation/get_consensus_rule'>) => {
    if (result.outcome === CallOutcome.Done) {
      settle(result.answer);
    }
    setReads(reads + 1);
  });
  useEffect(() => {
    if (phase !== 'waiting') {
      return undefined;
    }
    let current = true;
    const timer = setTimeout(() => {
      void api.call('/annotation/get_consensus_rule', { coordinator }).then((result) => {
        if (current) {
          recheck(result);
        }
      });
    }, retryMs);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [api, coordinator, phase, reads, retryMs]);

  const confirm = async (): Promise<void> => {
    setNotice(undefined);
    setPhase('sending');
    const result = await api.call('/annotation/update_consensus_rule', {
      coordinator,
      parameters: outgoing.parameters,
      replaces: base.version,
    });
    if (result.outcome === CallOutcome.Done) {
      const inForce = await readInForce();
      if (inForce === undefined) {
        setPhase('waiting');
        return;
      }
      settle(inForce);
      return;
    }
    setPhase('editing');
    if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
      if (result.refusal.body.exception === 'SensitiveSpeciesStaysSensitive') {
        setNotice({ kind: 'error', message: TEXTS.staysRefused });
        return;
      }
      // A refusal of her version or of a range: the page checked both before, so another
      // version arrived since, and the core checks the ranges before the version.
      const inForce = await readInForce();
      if (inForce !== undefined) {
        const moved = await moveOnto(inForce);
        setNotice({ kind: 'meanwhile', version: inForce });
        await computeEffect(inForce, moved);
      }
      return;
    }
    const offline = result.outcome === CallOutcome.Refused && result.refusal.status === 507;
    setNotice({ kind: 'error', message: offline ? TEXTS.cloudNeeded : failureText(result) });
  };

  const keep = (): void => {
    setDraft(base.parameters);
    setShown(undefined);
    setNotice(undefined);
    retake();
  };

  const busy = phase === 'working' || phase === 'sending';
  // Her signed change cannot be withdrawn or edited: the page moves the values that she sent
  // onto the new version, so an edit made before the store stamps them would be lost.
  const signed = phase === 'sending' || phase === 'waiting';
  // A superseded change leaves the page on the version she read, while another one rules.
  const inForce = notice?.kind === 'superseded' ? notice.version : base;
  // The calibration met a later version than the page shows, so the page moves her edits onto
  // the rule in force, and the card and the dialogs take its parameters (UC-47 E3, E7). A change
  // that she signed is followed by its own reads, which compare with the version she replaced.
  const catchUp = async (version: number): Promise<string | undefined> => {
    if (version <= inForce.version || signed) {
      return undefined;
    }
    const result = await api.call('/annotation/get_consensus_rule', { coordinator });
    if (result.outcome !== CallOutcome.Done) {
      return failureText(result);
    }
    setShown(undefined);
    setNotice(undefined);
    setPhase('editing');
    await moveOnto(result.answer);
    return undefined;
  };
  const calibration = useCalibrationSection({
    coordinator,
    expert: person.roles.some((role) => role === 'expert' || role === 'specialist'),
    parameters: inForce.parameters,
    named: names,
    catchUp,
    retryMs,
  });
  // Frame 795:107171 marks every step done while another version rules.
  const step =
    notice?.kind === 'superseded'
      ? TEXTS.steps.length
      : phase === 'confirmed'
        ? 3
        : phase === 'sending' || phase === 'waiting'
          ? 2
          : preview === undefined
            ? 0
            : 1;
  // She can only load the version that counts before she goes on (UC-37 E3).
  const actions =
    notice?.kind === 'superseded' ? null : (
      <div className="rule-actions">
        {preview === undefined ? (
          <>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="eye" />}
              busy={phase === 'working'}
              disabled={!changed}
              onClick={() => {
                setNotice(undefined);
                void computeEffect(base, draft);
              }}
            >
              {TEXTS.seeEffect}
            </Button>
            <Button
              variant={ButtonVariant.Soft}
              disabled={!changed || busy}
              icon={<Glyph name="arrow-counter-clockwise" />}
              onClick={keep}
            >
              {TEXTS.backTo(base.version)}
            </Button>
          </>
        ) : (
          <>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="check-circle" />}
              busy={phase === 'sending'}
              disabled={phase === 'waiting' || broken.size > 0}
              onClick={() => {
                void confirm();
              }}
            >
              {TEXTS.confirm}
            </Button>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="close" />}
              disabled={busy || phase === 'waiting'}
              onClick={keep}
            >
              {TEXTS.keep}
            </Button>
          </>
        )}
      </div>
    );

  if (calibration.page !== null) {
    return <div className="rule-page">{calibration.page}</div>;
  }
  return (
    <div className="rule-page" ref={page}>
      <div className="rule-head">
        <PageHeader
          title={TEXTS.title}
          description={TEXTS.description(person.organisationName)}
          actions={calibration.action}
        />
        <section className="rule-force" aria-label={TEXTS.inForce}>
          <p className="rule-force__label">{TEXTS.inForce}</p>
          <p className="rule-force__version">{TEXTS.version(inForce.version)}</p>
          <p className="rule-note">
            {TEXTS.signed(inForce.signed_by, timeText(inForce.signed_at))}
          </p>
        </section>
      </div>
      <ol className="rule-steps" aria-label={TEXTS.stepsLabel}>
        {TEXTS.steps.map((label, index) => (
          <li
            key={label}
            aria-current={index === step ? 'step' : undefined}
            data-done={index < step || undefined}
          >
            <span className="rule-steps__number">
              {index < step ? <Glyph name="check" /> : index + 1}
            </span>
            {label}
          </li>
        ))}
      </ol>
      {notice === undefined ? null : (
        <NoticeBanner
          notice={notice}
          onReapply={(next) => {
            void moveOnto(next).then(() => {
              setNotice(undefined);
            });
          }}
        />
      )}
      {phase === 'sending' || phase === 'working' ? (
        <p className="rule-note" role="status">
          {phase === 'sending' ? TEXTS.sending : TEXTS.working}
        </p>
      ) : null}
      {phase === 'waiting' ? (
        <div className="rule-warning">
          <Banner tone={BannerTone.Warning} icon={<Glyph name="clock" />} role="alert">
            <strong>{TEXTS.waitingTitle}. </strong>
            {TEXTS.waiting}
          </Banner>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="arrows-clockwise" />}
            onClick={() => {
              void readInForce().then((inForce) => {
                if (inForce !== undefined) {
                  settle(inForce);
                }
              });
            }}
          >
            {TEXTS.readAgain}
          </Button>
        </div>
      ) : null}
      {calibration.notices}
      <div className="rule-columns">
        <div className="rule-column" inert={signed}>
          <ParameterCard
            edition={edition}
            onRetake={retake}
            compared={compared}
            subtitle={(phase === 'confirmed' ? TEXTS.valuesStamped : TEXTS.valuesOf)(base.version)}
            infos={infos}
            names={names}
            coordinator={coordinator}
            base={base.parameters}
            draft={draft}
            onDraft={edit}
            proposals={proposals}
            errors={errors}
            time={timeText}
            onBroken={(name, is) => {
              setBroken((known) => {
                if (known.has(name) === is) {
                  return known;
                }
                const next = new Set(known);
                if (is) {
                  next.add(name);
                } else {
                  next.delete(name);
                }
                return next;
              });
            }}
            onRejected={(id) => {
              setProposals((known) => known.filter((each) => each.proposal !== id));
            }}
            footer={phase === 'confirmed' ? null : actions}
          />
          {violations.kind === 'failed' ? (
            <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
              {violations.message}
            </Banner>
          ) : null}
        </div>
        <aside className="rule-column rule-column--aside">
          {calibration.card}
          <VoteCard version={inForce.version} values={inForce.parameters} />
        </aside>
      </div>
      {preview === undefined ? null : (
        <EffectSection
          coordinator={coordinator}
          isExpert={person.roles.includes('expert')}
          preview={preview.preview}
          warning={preview.warning}
          changes={changes}
          draft={draft}
          names={names}
          onChangeValue={() => {
            // A sensitive species' field fails through either of its two numbers, so the
            // button goes to the one that she changed (UC-37 E4).
            const beside =
              base.parameters.sensitive_species_experts === draft.sensitive_species_experts &&
              base.parameters.annotators_beside_one_expert !== draft.annotators_beside_one_expert;
            const name =
              preview.warning?.kind === 'AnnotatorsCannotFinishFields'
                ? 'minimum_agreeing_people'
                : beside
                  ? 'annotators_beside_one_expert'
                  : 'sensitive_species_experts';
            const label = PARAMETERS[name].label;
            page.current?.querySelector<HTMLElement>(`input[aria-label="${label}"]`)?.focus();
          }}
          footer={actions}
        />
      )}
      {phase === 'confirmed' ? (
        <Confirmed version={base} previous={previous} names={names} />
      ) : null}
      {calibration.dialogs}
    </div>
  );
}

function NoticeBanner({
  notice,
  onReapply,
}: {
  readonly notice: Notice;
  readonly onReapply: (version: Version) => void;
}): ReactNode {
  if (notice.kind === 'error') {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
        {notice.message}
      </Banner>
    );
  }
  const { version } = notice;
  const meanwhile = notice.kind === 'meanwhile';
  return (
    <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
      <span className="rule-notice">
        <span>
          <strong>{meanwhile ? TEXTS.meanwhileTitle : TEXTS.supersededTitle}. </strong>
          {meanwhile
            ? TEXTS.meanwhile(version.version, version.signed_by, timeText(version.signed_at))
            : TEXTS.superseded(version.version, version.signed_by, timeText(version.signed_at))}
        </span>
        {meanwhile ? null : (
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrows-clockwise" />}
            onClick={() => {
              onReapply(version);
            }}
          >
            {TEXTS.reapply(version.version)}
          </Button>
        )}
      </span>
    </Banner>
  );
}

// One value of a setting that the core reports as replaced, in the unit of its input. An
// infinite upper end of a range reaches the window as null, and the switch as 1 or 0.
function writtenValue(parameter: string, value: number | null): string {
  if (parameter === 'individual_needs_expert') {
    return value === 1 ? TEXTS.yes : TEXTS.no;
  }
  return value === null ? TEXTS.noMaximum : formatNumber(value * scaleOf(parameter));
}

// The core lists only the numbers that a version replaced, so the species and the categories
// that it replaced come from the two versions themselves.
function replacedSettings(
  change: Change,
  before: RuleParameters,
  after: RuleParameters,
  names: NameState,
): string[] {
  const named = (id: string): string =>
    speciesText(names.kind === 'ready' ? names.value.species.get(id) : undefined);
  if (change.kind === 'species') {
    return [
      ...change.added.map((id) => TEXTS.speciesAdded(named(id))),
      ...change.removed.map((id) => TEXTS.speciesRemoved(named(id))),
    ];
  }
  if (change.kind !== 'categories') {
    return [];
  }
  const word = (category: keyof typeof CATEGORIES | null): string =>
    category === null ? TEXTS.noCategory : CATEGORIES[category];
  const old = threatOf(before, change.species);
  const now = threatOf(after, change.species);
  return (['iucn', 'national'] as const)
    .filter((list) => old[list] !== now[list])
    .map((list) =>
      TEXTS.replacedLine(
        TEXTS.categoryOf(LISTS[list === 'iucn' ? 'IUCN' : 'national'], named(change.species)),
        word(old[list]),
        word(now[list]),
      ),
    );
}

// The rule in force after her change: its version and the values that it replaced (UC-37
// main.4). It takes the focus, so she reads it where the confirm button was.
function Confirmed({
  version,
  previous,
  names,
}: {
  readonly version: Version;
  /** The parameters of the version that this one replaced. */
  readonly previous: RuleParameters;
  readonly names: NameState;
}): ReactNode {
  const card = useRef<HTMLElement>(null);
  useEffect(() => {
    card.current?.focus();
  }, []);
  const replaced = [
    ...version.replaced.map((change) =>
      TEXTS.replacedLine(
        parameterLabel(change.parameter, names),
        writtenValue(change.parameter, change.before),
        writtenValue(change.parameter, change.after),
      ),
    ),
    ...changesOf(previous, version.parameters).flatMap((change) =>
      replacedSettings(change, previous, version.parameters, names),
    ),
  ];
  return (
    <section className="rule-card" aria-label={TEXTS.confirmedTitle} tabIndex={-1} ref={card}>
      <h2>{TEXTS.confirmedTitle}</h2>
      <Badge tone={BadgeTone.Success} icon={<Glyph name="check" />}>
        {TEXTS.confirmed(version.version, version.signed_by)}
      </Badge>
      {replaced.length === 0 ? null : (
        <>
          <p>{TEXTS.replaced(version.version - 1)}</p>
          <ul className="rule-lines">
            {replaced.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </>
      )}
      <ul className="rule-lines">
        {TEXTS.after.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </section>
  );
}
