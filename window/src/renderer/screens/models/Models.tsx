/**
 * The models screen of UC-27 and UC-28: the organisation's models, ready to select one (frames
 * 60:4739, 249:42604 and 136:13650, D-1117).
 *
 * The screen reads the core through the local API and keeps no model of its own. The card of the
 * current model, the import of a model and the removal of weights are tasks of their own, and
 * each starts from the model that this list selects.
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { failureText, type Loaded, useLoaded } from './calls.ts';
import { ModelList } from './ModelList.tsx';
import type { ModelId, ModelRow } from './model-view.ts';
import { TEXTS } from './texts.ts';
import './models.css';

/** What the screen shows at its start, which the stories set. */
export interface ModelsProps {
  /** The person who uses PACHA, or none before she enters. */
  readonly member: PersonId | undefined;
  /** The identifier of the model that is selected at the start; none by default. */
  readonly selected?: ModelId | undefined;
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * The core's one enforcement point refuses the list to a person who is neither an expert nor an
 * ML practitioner, and the screen words that refusal (D-190).
 *
 * @returns The screen.
 */
export function ModelsScreen(): ReactNode {
  const member = useCurrentPerson();
  return <Models member={member} />;
}

/**
 * Draws the models screen.
 *
 * @param props - The person and the model selected at the start.
 * @returns The screen.
 */
export function Models({ member, selected: firstSelected }: ModelsProps): ReactNode {
  const api = useLocalApi();
  const [selected, setSelected] = useState(firstSelected);
  const [retries, setRetries] = useState(0);
  const models: Loaded<readonly ModelRow[]> = useLoaded(
    async () => {
      if (member === undefined) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/models/list_registered_models', { member });
      if (result.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(result) };
      }
      return { kind: 'ready', value: result.answer };
    },
    `${member ?? ''}/${String(retries)}`,
  );

  let body: ReactNode;
  if (member === undefined) {
    body = (
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {TEXTS.noMember}
      </Banner>
    );
  } else if (models.kind === 'loading') {
    body = <p className="models__loading">{TEXTS.loading}</p>;
  } else if (models.kind === 'failed') {
    body = (
      <div className="models__failure">
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {models.message}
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
      </div>
    );
  } else if (models.value.length === 0) {
    body = <NoModels />;
  } else {
    body = <ModelList models={models.value} selected={selected} onSelect={setSelected} />;
  }
  const description = descriptionOf(member, models);
  return (
    <div className="models">
      <PageHeader
        title={TEXTS.screenTitle}
        {...(description === undefined ? {} : { description })}
      />
      {body}
    </div>
  );
}

// The line under the title: frame 60:4739 writes one while models exist and frame 136:13650
// another while none exists. Nothing shows before the read ends or while nobody has entered.
function descriptionOf(
  member: PersonId | undefined,
  models: Loaded<readonly ModelRow[]>,
): string | undefined {
  if (member === undefined || models.kind !== 'ready') {
    return undefined;
  }
  return models.value.length === 0 ? TEXTS.emptyDescription : TEXTS.screenDescription;
}

/**
 * Draws the card of frame 136:13650, which the organisation sees before it has any model.
 *
 * The frame's button «Importar un modelo» and its two chips belong to the import of a model, a
 * task of its own, so the card draws none of them until that task adds them.
 */
function NoModels(): ReactNode {
  return (
    <section className="models__empty" aria-label={TEXTS.emptyTitle}>
      <EmptyState
        illustration={
          <span className="models__tiles">
            <span className="models__tile models__tile--violet">
              <Glyph name="cpu" />
            </span>
            <span className="models__tile models__tile--info">
              <Glyph name="bounding-box" />
            </span>
            <span className="models__tile models__tile--success">
              <Glyph name="paw" />
            </span>
          </span>
        }
        title={TEXTS.emptyTitle}
        headingLevel={2}
      >
        {TEXTS.emptyText}
      </EmptyState>
    </section>
  );
}
