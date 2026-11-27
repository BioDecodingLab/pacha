/**
 * The frame that every card of the founding and of the client's replacement shares: the card's
 * section with its heading, the banner of a failed act and the way back (D-1117).
 *
 * Each card draws only what its props hold, so the stories show each state alone.
 */

import { type ReactNode, type Ref, useId } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { StorageKind } from './founding.ts';
import { FOUNDING_TEXTS, STORAGE_LABELS } from './texts.ts';

/** Why the last act of the founding did not go through. */
export type FoundingFailure =
  /** The cloud store does not answer, with the connection state when PACHA could read it (E3). */
  | {
      readonly kind: 'unreachable';
      readonly connection?: {
        readonly network_answers: boolean;
        readonly storage_answers: boolean;
      };
    }
  /** Any other refusal, worded for the founder. */
  | { readonly kind: 'message'; readonly text: string };

/** What a card shows around its content. */
export interface CardProps {
  readonly title: string;
  /** The heading takes the focus when the card appears, so a keyboard user starts there. */
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly lead?: ReactNode;
  readonly failure?: FoundingFailure | undefined;
  readonly storage?: StorageKind | undefined;
  readonly actions?: ReactNode;
  readonly children?: ReactNode;
}

/**
 * Draws a card: its heading, the banner of a failed act, its content and its actions.
 *
 * @param props - The title, the failure, the content and the actions.
 * @returns The card's section.
 */
export function Card({
  title,
  headingRef,
  lead,
  failure,
  storage = 'GoogleDrive',
  actions,
  children,
}: CardProps): ReactNode {
  const headingId = useId();
  return (
    <section className="founding__card" aria-labelledby={headingId}>
      {lead}
      <h1 id={headingId} ref={headingRef} tabIndex={-1} className="founding__title">
        {title}
      </h1>
      {failure === undefined ? null : <FailureBanner failure={failure} storage={storage} />}
      {children}
      {actions === undefined ? null : <div className="founding__actions">{actions}</div>}
    </section>
  );
}

interface FailureBannerProps {
  readonly failure: FoundingFailure;
  readonly storage: StorageKind;
}

function FailureBanner({ failure, storage }: FailureBannerProps): ReactNode {
  const texts = FOUNDING_TEXTS.failure;
  if (failure.kind === 'message') {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
        {failure.text}
      </Banner>
    );
  }
  const label = STORAGE_LABELS[storage];
  const connection = failure.connection;
  return (
    <div className="founding__failure" role="alert">
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />}>
        {texts.unreachable(label)}
      </Banner>
      {connection === undefined ? null : (
        <ul className="founding__connection" aria-label={texts.connectionLabel}>
          <li>{connection.network_answers ? texts.networkAnswers : texts.networkSilent}</li>
          <li>
            {connection.storage_answers ? texts.storageAnswers(label) : texts.storageSilent(label)}
          </li>
        </ul>
      )}
      <p className="founding__quiet">{texts.tryAgain}</p>
    </div>
  );
}

/**
 * Draws «Volver», the way back that every card offers.
 *
 * @param props - The act that goes back.
 * @returns The button.
 */
export function BackButton({ onBack }: { readonly onBack: () => void }): ReactNode {
  return (
    <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />} onClick={onBack}>
      {FOUNDING_TEXTS.back}
    </Button>
  );
}
