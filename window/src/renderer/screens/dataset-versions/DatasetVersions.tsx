/**
 * The screen «Conjuntos de datos» of UC-38 and UC-08: the versions, the preview of a new one and
 * the saved version (D-1117).
 *
 * The screen reads the core through the local API and keeps only the sentence that the actor
 * builds. Extending, deleting and rebalancing a version (UC-08 V1, V4, E6, E8) are a task of
 * their own.
 */

import { type ReactNode, useState } from 'react';

import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { useSignedInPerson } from '../../api/sign-in.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { BriefNoticeProvider, useBriefNotices } from '../../components/BriefNotices.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { Reader } from './calls.ts';
import { ListPage } from './ListPage.tsx';
import { PreviewPage } from './PreviewPage.tsx';
import { SavedPage } from './SavedPage.tsx';
import { listed, ROLE_TEXTS, TEXTS } from './texts.ts';
import { type Draft, EMPTY_DRAFT } from './version-view.ts';
import './dataset-versions.css';

/**
 * Says what the screen needs to know of who entered PACHA.
 *
 * @param person - Who entered, or nobody yet.
 * @returns The reads that her roles admit, and the words that sign what she saved.
 */
export function viewerOf(person: ReturnType<typeof useSignedInPerson>): {
  readonly coordinator: boolean;
  readonly practitioner: boolean;
  readonly signature: string | undefined;
} {
  if (person === undefined) {
    return { coordinator: false, practitioner: false, signature: undefined };
  }
  const roles = listed(person.roles.map((role) => ROLE_TEXTS[role]));
  return {
    coordinator: person.roles.includes('coordinator'),
    practitioner: person.roles.includes('ML practitioner'),
    signature: `${person.displayName}, ${roles}`,
  };
}

type Page =
  | { readonly kind: 'list' }
  | { readonly kind: 'preview'; readonly surveys: ReadonlyMap<string, string> }
  | { readonly kind: 'saved'; readonly line: string };

const LIST: Page = { kind: 'list' };

function Pages({
  reader,
  signature,
}: {
  readonly reader: Reader;
  readonly signature: string | undefined;
}): ReactNode {
  const notices = useBriefNotices();
  const [page, setPage] = useState<Page>(LIST);
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const restart = (): void => {
    setDraft(EMPTY_DRAFT);
    setPage(LIST);
  };
  switch (page.kind) {
    case 'preview':
      return (
        <PreviewPage
          reader={reader}
          draft={draft}
          surveys={page.surveys}
          onDraftChange={setDraft}
          onAbandon={() => {
            restart();
            notices.show({ text: TEXTS.abandoned });
          }}
          onSaved={(line) => {
            setPage({ kind: 'saved', line });
          }}
        />
      );
    case 'saved':
      return <SavedPage reader={reader} line={page.line} signature={signature} onBack={restart} />;
    case 'list':
      return (
        <ListPage
          reader={reader}
          draft={draft}
          onDraftChange={setDraft}
          onPreview={(surveys) => {
            setPage({ kind: 'preview', surveys });
          }}
        />
      );
  }
}

/** Who looks at the screen. */
export interface DatasetVersionsProps {
  /** The person who uses PACHA, or none before she enters. */
  readonly member: PersonId | undefined;
  /** Whether her roles admit the coordination's reads of fields and deployments. */
  readonly coordinator: boolean;
  /** Whether she is an ML practitioner, who alone reads the registered models. */
  readonly practitioner: boolean;
  /** Her name and roles, as the saved version names its author. */
  readonly signature?: string | undefined;
}

/**
 * Draws the screen of the dataset versions.
 *
 * @param props - The person and her kind of reads.
 * @returns The screen.
 */
export function DatasetVersions({
  member,
  coordinator,
  practitioner,
  signature,
}: DatasetVersionsProps): ReactNode {
  return (
    <BriefNoticeProvider>
      <div className="versions">
        {member === undefined ? (
          <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
            {TEXTS.noMember}
          </Banner>
        ) : (
          <Pages reader={{ member, coordinator, practitioner }} signature={signature} />
        )}
      </div>
    </BriefNoticeProvider>
  );
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * The core's one enforcement point refuses a person who is neither a coordinator nor an ML
 * practitioner, and the screen words that refusal (D-190). Her roles choose which reads name the
 * fields, values and stations.
 *
 * @returns The screen.
 */
export function DatasetVersionsScreen(): ReactNode {
  const member = useCurrentPerson();
  return <DatasetVersions member={member} {...viewerOf(useSignedInPerson())} />;
}
