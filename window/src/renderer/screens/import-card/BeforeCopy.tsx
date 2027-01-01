/**
 * The states that stop an import before PACHA copies anything (UC-14 V2, E8, E14, E18).
 *
 * The frames 237:35090, 237:37043, 237:38345 and 887:116368 draw each state (D-1117). Each one
 * offers the single act that its flow leaves her, so nothing on the screen invites an import that
 * cannot happen.
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { lacksRoom, minimumLabel } from './before-copy.ts';
import { sizeLabel } from './format.ts';
import { ReadCard } from './ReviewStep.tsx';
import { BEFORE, PAGE } from './texts.ts';

type Schemas = components['schemas'];

/** The one act that a stopped import offers. */
function OneAct({
  label,
  icon,
  onAct,
}: {
  readonly label: string;
  readonly icon: ReactNode;
  readonly onAct: () => void;
}): ReactNode {
  return (
    <div className="import-actions">
      <Button variant={ButtonVariant.Primary} icon={icon} onClick={onAct}>
        {label}
      </Button>
    </div>
  );
}

/**
 * Shows that every file of the card is already recorded, so she cancels (UC-14 V2).
 *
 * @param props - What PACHA read on the card, and the cancel.
 * @returns The page.
 */
export function AlreadyImported({
  preview,
  onCancel,
}: {
  readonly preview: Schemas['CardImportPreview'];
  readonly onCancel: () => void;
}): ReactNode {
  return (
    <>
      <PageHeader title={PAGE.title} description={PAGE.description} />
      <section className="import-card" aria-labelledby="import-already">
        <h2 id="import-already" className="import-card__title">
          <span
            className="import-card__title-icon import-card__title-icon--info"
            aria-hidden="true"
          >
            <Glyph name="info" />
          </span>
          {BEFORE.alreadyTitle}
        </h2>
        <p className="import-card__subtitle">{BEFORE.already(preview.file_count)}</p>
        <OneAct label={BEFORE.understood} icon={<Glyph name="arrow-right" />} onAct={onCancel} />
      </section>
      <ReadCard preview={preview} />
    </>
  );
}

// One figure of E8: its value, and under it what the value counts. The list keeps the label
// first, as a definition list reads, and the column is reversed on screen.
function SpaceFigure({
  label,
  value,
  alert = false,
}: {
  readonly label: string;
  readonly value: string;
  /** Whether the value is what stops the import, which the banner above also says. */
  readonly alert?: boolean;
}): ReactNode {
  return (
    <div className="import-space-figure">
      <dt>{label}</dt>
      <dd
        className={
          alert ? 'import-figure__value import-figure__value--alert' : 'import-figure__value'
        }
      >
        {value}
      </dd>
    </div>
  );
}

/**
 * Shows the card's size and the free space when the copy would leave too little (UC-14 E8).
 *
 * @param props - The card's name, the sizes and the way back to step 1.
 * @returns The page.
 */
export function NoSpace({
  card,
  check,
  onUnderstood,
}: {
  readonly card: string;
  readonly check: Schemas['FreeSpaceCheck'];
  readonly onUnderstood: () => void;
}): ReactNode {
  const size = sizeLabel(check.card_size);
  const free = sizeLabel(check.free_space);
  const minimum = minimumLabel(check.minimum_free);
  return (
    <>
      <PageHeader title={BEFORE.noSpaceTitle(card)} description={BEFORE.failed} />
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
        {BEFORE.noSpace(card, size, free, minimum)}
      </Banner>
      <section className="import-card" aria-labelledby="import-space">
        <h2 id="import-space" className="import-card__title">
          {BEFORE.space}
        </h2>
        <p className="import-card__subtitle">{BEFORE.spaceWhen(card)}</p>
        <dl className="import-figures">
          <SpaceFigure label={BEFORE.cardSize} value={size} />
          <SpaceFigure label={BEFORE.freeSpace} value={free} alert={lacksRoom(check)} />
          <SpaceFigure label={BEFORE.minimumSpace} value={minimum} />
        </dl>
        <p className="import-card__note">{BEFORE.freeAndRetry}</p>
        <OneAct
          label={BEFORE.understood}
          icon={<Glyph name="arrow-right" />}
          onAct={onUnderstood}
        />
      </section>
    </>
  );
}

/**
 * Says why the storage that holds the folder refuses PACHA (UC-14 E14).
 *
 * @param props - The card's name, the problem and the way back to step 1.
 * @returns The page.
 */
export function StorageRefused({
  card,
  problem,
  onBack,
}: {
  readonly card: string;
  readonly problem: Schemas['StorageProblem'];
  readonly onBack: () => void;
}): ReactNode {
  return (
    <>
      <PageHeader title={BEFORE.unreadableTitle(card)} description={BEFORE.failed} />
      <section className="import-card import-card--attention" aria-labelledby="import-storage">
        <h2 id="import-storage" className="import-card__title">
          <span className="import-card__title-icon" aria-hidden="true">
            <Glyph name="warning" />
          </span>
          {BEFORE.storageTitle[problem]}
        </h2>
        <p className="import-card__subtitle">{BEFORE.storage[problem]}</p>
        <OneAct
          label={BEFORE.backToStart}
          icon={<Glyph name="arrow-counter-clockwise" />}
          onAct={onBack}
        />
      </section>
    </>
  );
}

/**
 * Says that the card cannot be read, and what she does if no reader reads it (UC-14 E18).
 *
 * @param props - The card's name, the reason the core gave and the way back to step 1.
 * @returns The page.
 */
export function Unreadable({
  card,
  reason,
  onUnderstood,
}: {
  readonly card: string;
  readonly reason: Schemas['CardProblem'];
  readonly onUnderstood: () => void;
}): ReactNode {
  return (
    <>
      <PageHeader title={BEFORE.unreadableTitle(card)} description={BEFORE.unreadableSubtitle} />
      <section className="import-card" aria-labelledby="import-unreadable">
        <h2 id="import-unreadable" className="import-card__title">
          {BEFORE.read}
        </h2>
        <p className="import-card__subtitle">{BEFORE.nothingCopied}</p>
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
          {reason === 'lost' ? BEFORE.lost(card) : BEFORE.unreadable(card)}
        </Banner>
        <p className="import-card__note">{BEFORE.endWithoutMedia}</p>
        <p className="import-card__note">{BEFORE.otherCards}</p>
        <OneAct
          label={BEFORE.understood}
          icon={<Glyph name="arrow-right" />}
          onAct={onUnderstood}
        />
      </section>
    </>
  );
}
