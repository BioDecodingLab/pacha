/**
 * The card «Cómo vota la regla»: the version in force in plain words, so that the page names the
 * method that makes a field Final (frame 793:106668; CODING_RULES, section 1).
 */

import type { ReactNode } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { formatNumber, percentDown, pointsOf, type RuleParameters } from './rule-view.ts';
import { TEXTS } from './texts.ts';

/**
 * Draws how one version votes.
 *
 * @param props - The version's number and parameters.
 * @returns The card.
 */
export function VoteCard({
  version,
  values,
}: {
  readonly version: number;
  readonly values: RuleParameters;
}): ReactNode {
  const answer = (reliability: number): string =>
    TEXTS.voteAnswer(formatNumber(reliability, 2), pointsOf(reliability) ?? '');
  const rows: readonly (readonly [string, string])[] = [
    [TEXTS.voteRows.annotator, answer(values.annotator_starting_reliability)],
    [TEXTS.voteRows.expert, `${answer(values.expert_starting_reliability)}.${TEXTS.voteExpert}`],
    [TEXTS.voteRows.specialist, answer(values.expert_starting_reliability)],
    [
      TEXTS.voteRows.final,
      TEXTS.voteFinal(
        pointsOf(values.ordinary_target) ?? '',
        percentDown(values.ordinary_target),
        pointsOf(values.sensitive_target) ?? '',
        percentDown(values.sensitive_target),
        values.minimum_agreeing_people,
      ),
    ],
    [
      TEXTS.voteRows.blank,
      TEXTS.voteBlank(
        formatNumber(values.blank_answer_weight, 2),
        values.blank_minimum_annotators,
        formatNumber(values.detector_blank_weight, 2),
      ),
    ],
    [
      TEXTS.voteRows.sensitive,
      TEXTS.voteSensitive(values.sensitive_species_experts, values.annotators_beside_one_expert),
    ],
    [
      TEXTS.voteRows.individual,
      values.individual_needs_expert ? TEXTS.voteIndividual : TEXTS.voteNoIndividual,
    ],
    [TEXTS.voteRows.unknown, TEXTS.voteUnknown],
    [TEXTS.voteRows.notVisible, TEXTS.voteNotVisible],
  ];
  return (
    <section className="rule-card" aria-label={TEXTS.voteTitle}>
      <CardHeader title={TEXTS.voteTitle} icon={<Glyph name="stack" />} />
      <Badge tone={BadgeTone.Neutral}>{TEXTS.version(version)}</Badge>
      <dl className="rule-vote">
        {rows.map(([term, text]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{text}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
