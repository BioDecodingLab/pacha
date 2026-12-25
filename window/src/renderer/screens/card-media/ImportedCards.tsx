/**
 * The imports done, by campaign, from which the coordinator opens the media of one card (UC-14
 * V3, Figma frame 791:106769's list behind the dialog).
 */

import { type ReactNode, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { DataTable } from '../../components/DataTable.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { countLabel, dayLabel, momentLabel } from '../import-card/format.ts';
import { type Deployments, failureText } from './calls.ts';
import { deploymentName, localMoment, stationName } from './card-view.ts';
import { DONE_TEXTS, FAILURE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type ImportedCard = Schemas['ImportedCard'];

/** What the list needs. */
export interface ImportedCardsProps {
  /** The coordinator. */
  readonly person: string;
  /** Every deployment, so each row names its station and period. */
  readonly deployments: Deployments;
  /** Called when she opens the media of a card. */
  readonly onOpen: (card: ImportedCard) => void;
}

/**
 * Draws the imports of one campaign.
 *
 * @param props - Who looks and what opens.
 * @returns The list.
 */
export function ImportedCards({ person, deployments, onOpen }: ImportedCardsProps): ReactNode {
  const api = useLocalApi();
  const [picked, setPicked] = useState<string>();
  const surveys = useLoaded(async (): Promise<Loaded<readonly Schemas['SurveyListItem'][]>> => {
    const result = await api.call('/field_register/list_surveys', { member: person });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, person);
  const survey = picked ?? (surveys.kind === 'ready' ? surveys.value[0]?.survey : undefined);
  const cards = useLoaded(
    async (): Promise<Loaded<{ survey: string; cards: readonly ImportedCard[] }>> => {
      if (survey === undefined) {
        return { kind: 'loading' };
      }
      const result = await api.call('/media/list_imports', { coordinator: person, survey });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: { survey, cards: result.answer } }
        : { kind: 'failed', message: failureText(result) };
    },
    survey ?? '',
  );

  if (surveys.kind === 'ready' && surveys.value.length === 0) {
    return (
      <EmptyState icon={<Glyph name="stack" />} title={DONE_TEXTS.noSurveys} headingLevel={2}>
        {DONE_TEXTS.noSurveysText}
      </EmptyState>
    );
  }
  const failed =
    surveys.kind === 'failed' ? surveys.message : cards.kind === 'failed' ? cards.message : null;
  if (failed !== null) {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
        {failed}
      </Banner>
    );
  }
  if (surveys.kind !== 'ready' || cards.kind !== 'ready' || cards.value.survey !== survey) {
    return <p role="status">{FAILURE_TEXTS.loading}</p>;
  }
  // PACHA stamps the import in UTC, and she reads it on the clock of this computer.
  const importedAt = (card: ImportedCard): string =>
    momentLabel(localMoment(new Date(card.imported_at)));
  // The card's dates are plain ones, which the format helper reads with a time of day.
  const day = (date: string): string => dayLabel(`${date}T00:00:00`);
  const open = (card: ImportedCard): ReactNode => (
    <Button
      variant={ButtonVariant.Soft}
      aria-label={DONE_TEXTS.openName(
        stationName(deployments.get(card.deployment)),
        importedAt(card),
      )}
      onClick={() => {
        onOpen(card);
      }}
    >
      {DONE_TEXTS.open}
    </Button>
  );
  return (
    <div className="imported-cards">
      <SelectField
        label={DONE_TEXTS.survey}
        value={survey}
        onValueChange={setPicked}
        options={surveys.value.map((each) => ({
          value: each.survey,
          label: `${each.code} · ${each.name}`,
        }))}
      />
      <DataTable<ImportedCard>
        title={DONE_TEXTS.title}
        description={DONE_TEXTS.description}
        rows={cards.value.cards}
        rowKey={(card) => card.card}
        empty={<p>{DONE_TEXTS.empty}</p>}
        columns={[
          {
            key: 'deployment',
            header: DONE_TEXTS.deployment,
            width: 260,
            render: (card) => deploymentName(deployments.get(card.deployment)),
          },
          {
            key: 'imported',
            header: DONE_TEXTS.imported,
            width: 160,
            render: importedAt,
          },
          {
            key: 'period',
            header: DONE_TEXTS.period,
            width: 220,
            render: (card) => DONE_TEXTS.periodLabel(day(card.period_start), day(card.period_end)),
          },
          {
            key: 'sequences',
            header: DONE_TEXTS.sequences,
            width: 100,
            render: (card) => countLabel(card.sequences),
          },
          {
            key: 'unverified',
            header: DONE_TEXTS.unverified,
            width: 100,
            render: (card) => countLabel(card.media_unverified),
          },
          { key: 'actions', header: DONE_TEXTS.actions, width: 140, render: open },
        ]}
      />
    </div>
  );
}
