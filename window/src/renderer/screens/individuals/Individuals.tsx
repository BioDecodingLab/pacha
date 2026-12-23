/**
 * The screen «Catálogo de individuos»: experts keep the known individuals, with their photos,
 * characteristics and sightings (UC-49). Its frames are [53:4013], [959:168063] and [959:171354].
 */

import { type ReactNode, useMemo, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type SignedInPerson, useSignedInPerson } from '../../api/sign-in.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ConfirmDialog } from '../../components/ConfirmDialog.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { exceptionOf, failureText, readCatalogue } from './calls.ts';
import { CatalogueList } from './CatalogueList.tsx';
import {
  type Characteristic,
  type Detail,
  idsOfWords,
  type IndividualView,
  type SpeciesGroup,
  wordsOfChosen,
} from './catalogue-view.ts';
import { IndividualDetail } from './IndividualDetail.tsx';
import { EditIndividualDialog, NewIndividualDialog } from './IndividualDialogs.tsx';
import { type PhotoTools, WINDOW_PHOTO_TOOLS } from './photo-tools.ts';
import { TEXTS } from './texts.ts';
import './individuals.css';

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * @returns The screen.
 */
export function IndividualsScreen(): ReactNode {
  return <Individuals person={useSignedInPerson()} tools={WINDOW_PHOTO_TOOLS} />;
}

export interface IndividualsProps {
  readonly person: SignedInPerson | undefined;
  readonly tools: PhotoTools;
  /** The individual to open at the start, so a story can show the detail page. */
  readonly initial?: string | undefined;
}

/**
 * Draws the catalogue for an expert, the only actor of UC-49.
 *
 * @param props - The person, the computer's photo tools and the individual to open.
 * @returns The page.
 */
export function Individuals({ person, tools, initial }: IndividualsProps): ReactNode {
  if (person?.roles.includes('expert') !== true) {
    return (
      <div className="individuals">
        <h1 className="individuals__title">{TEXTS.title}</h1>
        <p>{TEXTS.expertOnly}</p>
      </div>
    );
  }
  return (
    <Catalogue
      member={person.person}
      coordinator={person.roles.includes('coordinator')}
      tools={tools}
      initial={initial}
    />
  );
}

type OpenDialog =
  | { readonly kind: 'new' }
  | { readonly kind: 'edit'; readonly view: IndividualView }
  | { readonly kind: 'confirm'; readonly view: IndividualView }
  | {
      readonly kind: 'refused';
      readonly code: string;
      readonly sightings: number;
      readonly answers: number;
    };

interface Message {
  readonly tone: BannerTone;
  readonly text: string;
}

interface OpenPage {
  readonly detail: Detail;
  readonly list: readonly Characteristic[];
}

function Catalogue({
  member,
  coordinator,
  tools,
  initial,
}: {
  readonly member: PersonId;
  /** Whether she also coordinates, and so opens a file in «Papelera» or marked «retener». */
  readonly coordinator: boolean;
  readonly tools: PhotoTools;
  readonly initial: string | undefined;
}): ReactNode {
  const api = useLocalApi();
  const [chosen, setChosen] = useState<readonly string[]>([]);
  const [open, setOpen] = useState(initial);
  const [dialog, setDialog] = useState<OpenDialog>();
  const [message, setMessage] = useState<Message>();
  const [revision, setRevision] = useState(0);
  const catalogue = useLoaded<readonly SpeciesGroup[]>(
    () => readCatalogue(api, member, chosen),
    `${member}/${String(revision)}/${chosen.join('|')}`,
  );
  const page = useLoaded<OpenPage | undefined>(
    async () => {
      if (open === undefined) {
        return { kind: 'ready', value: undefined };
      }
      const detail = await api.call('/annotation/get_individual_detail', {
        expert: member,
        individual: open,
      });
      if (detail.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(detail) };
      }
      const list = await api.call('/annotation/list_characteristics', {
        expert: member,
        species: detail.answer.view.species,
      });
      if (list.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(list) };
      }
      return { kind: 'ready', value: { detail: detail.answer, list: list.answer } };
    },
    `${open ?? ''}/${String(revision)}`,
  );
  const groups = catalogue.kind === 'ready' ? catalogue.value : [];
  const lists = groups.map((group) => group.characteristics);
  // The page of another individual stays in the hook while the next one loads.
  const shown =
    page.kind === 'ready' && page.value?.detail.view.individual === open ? page.value : undefined;

  const reload = (): void => {
    setRevision((current) => current + 1);
  };
  const show = (individual: string | undefined): void => {
    setOpen(individual);
    setMessage(undefined);
  };
  // Leaves a page that no longer exists and says why.
  const leave = (next: Message): void => {
    setOpen(undefined);
    setDialog(undefined);
    setMessage(next);
    reload();
  };

  const startEdit = async (individual: string): Promise<void> => {
    // The dialog edits the newest version, so another change made since the page was read is not
    // refused at once (E3).
    const view = await api.call('/annotation/get_individual', { expert: member, individual });
    if (view.outcome === CallOutcome.Done) {
      setDialog({ kind: 'edit', view: view.answer });
    } else {
      setMessage({ tone: BannerTone.Error, text: failureText(view) });
    }
  };

  const askDelete = async (view: IndividualView): Promise<void> => {
    const use = await api.call('/annotation/get_individual_use', {
      expert: member,
      individual: view.individual,
    });
    if (use.outcome !== CallOutcome.Done) {
      setMessage({ tone: BannerTone.Error, text: failureText(use) });
    } else if (use.answer.sightings > 0 || use.answer.answers_that_count > 0) {
      setDialog({
        kind: 'refused',
        code: view.code,
        sightings: use.answer.sightings,
        answers: use.answer.answers_that_count,
      });
    } else {
      setDialog({ kind: 'confirm', view });
    }
  };

  const removeIndividual = async (view: IndividualView): Promise<void> => {
    setDialog(undefined);
    const result = await api.call('/annotation/delete_individual', {
      expert: member,
      individual: view.individual,
    });
    if (result.outcome !== CallOutcome.Done) {
      const exception = exceptionOf(result);
      if (exception === 'IndividualStillCounted') {
        // An answer or a sighting arrived between the check and the act (E2).
        await askDelete(view);
      } else if (exception === 'IndividualMergedOrDeleted') {
        leave({ tone: BannerTone.Warning, text: TEXTS.goneMeanwhile(view.code) });
      } else {
        setMessage({ tone: BannerTone.Error, text: failureText(result) });
      }
      return;
    }
    const removal = await api.call('/annotation/get_individual_removal', {
      expert: member,
      individual: view.individual,
    });
    const corrected = removal.outcome === CallOutcome.Done && removal.answer.species_corrected;
    leave({ tone: BannerTone.Success, text: TEXTS.removed(view.code, corrected) });
  };

  // The frame appends these to the route's «Organización › Ajustes › Individuos».
  const openCode = shown?.detail.view.code;
  const bar = useMemo(
    () => (openCode === undefined ? undefined : { crumbs: [{ label: openCode }] }),
    [openCode],
  );
  useScreenBar(bar);

  return (
    <>
      {message === undefined ? null : (
        <div className="individuals__message">
          <Banner tone={message.tone} icon={<Glyph name="info" />} role="status">
            <p>{message.text}</p>
          </Banner>
        </div>
      )}
      <Page
        open={open}
        catalogue={catalogue}
        page={page}
        shown={shown}
        onRetry={reload}
        onBack={() => {
          show(undefined);
        }}
        list={
          <CatalogueList
            member={member}
            coordinator={coordinator}
            groups={groups}
            words={wordsOfChosen(lists, chosen)}
            onWords={(words) => {
              setChosen(idsOfWords(lists, words));
            }}
            onNew={() => {
              setMessage(undefined);
              setDialog({ kind: 'new' });
            }}
            onOpen={show}
          />
        }
        detail={
          shown === undefined ? null : (
            <IndividualDetail
              member={member}
              coordinator={coordinator}
              detail={shown.detail}
              species={groups.find((g) => g.species.id === shown.detail.view.species)?.species}
              list={shown.list}
              onBack={() => {
                show(undefined);
              }}
              onEdit={() => void startEdit(shown.detail.view.individual)}
              onDelete={() => void askDelete(shown.detail.view)}
            />
          )
        }
      />
      {dialog?.kind === 'new' ? (
        <NewIndividualDialog
          member={member}
          groups={groups}
          tools={tools}
          onClose={() => {
            setDialog(undefined);
            // A characteristic added before she withdrew stays on the species' list (V2).
            reload();
          }}
          onCreated={(individual, code) => {
            setDialog(undefined);
            // Undefined when the saved individual could not be read back, so the list stays.
            setOpen(individual);
            setMessage({ tone: BannerTone.Success, text: TEXTS.created(code) });
            reload();
          }}
        />
      ) : null}
      {dialog?.kind === 'edit' ? (
        <EditIndividualDialog
          member={member}
          coordinator={coordinator}
          view={dialog.view}
          tools={tools}
          onClose={() => {
            setDialog(undefined);
            reload();
          }}
          onSaved={() => {
            setDialog(undefined);
            setMessage({ tone: BannerTone.Success, text: TEXTS.saved(dialog.view.code) });
            reload();
          }}
          onStale={() => {
            setDialog(undefined);
            setMessage({
              tone: BannerTone.Warning,
              text: TEXTS.changedMeanwhile(dialog.view.code),
            });
            reload();
          }}
          onGone={() => {
            leave({ tone: BannerTone.Warning, text: TEXTS.goneMeanwhile(dialog.view.code) });
          }}
        />
      ) : null}
      <ConfirmDialog
        open={dialog?.kind === 'confirm'}
        onOpenChange={(next) => {
          if (!next) {
            setDialog(undefined);
          }
        }}
        tone="danger"
        icon={<Glyph name="trash" />}
        title={dialog?.kind === 'confirm' ? TEXTS.confirmTitle(dialog.view.code) : ''}
        description={TEXTS.confirmBody}
        confirmLabel={TEXTS.confirmDelete}
        confirmIcon={<Glyph name="trash" />}
        onConfirm={() => {
          if (dialog?.kind === 'confirm') {
            void removeIndividual(dialog.view);
          }
        }}
      />
      {dialog?.kind === 'refused' ? (
        <FrameDialog
          onClose={() => {
            setDialog(undefined);
          }}
          title={TEXTS.refusedTitle(dialog.code)}
          description={TEXTS.refusedBody(dialog.sightings, dialog.answers)}
          icon={<Glyph name="warning" />}
        >
          <div className="individual-form__actions">
            <Button
              variant={ButtonVariant.Primary}
              onClick={() => {
                setDialog(undefined);
              }}
            >
              {TEXTS.understood}
            </Button>
          </div>
        </FrameDialog>
      ) : null}
    </>
  );
}

function Page({
  open,
  catalogue,
  page,
  shown,
  list,
  detail,
  onRetry,
  onBack,
}: {
  readonly open: string | undefined;
  readonly catalogue: Loaded<unknown>;
  readonly page: Loaded<unknown>;
  readonly shown: unknown;
  readonly list: ReactNode;
  readonly detail: ReactNode;
  readonly onRetry: () => void;
  readonly onBack: () => void;
}): ReactNode {
  const failed = open === undefined ? catalogue : page;
  if (failed.kind === 'failed') {
    return (
      <div className="individuals">
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          <p>{failed.message}</p>
        </Banner>
        <Button variant={ButtonVariant.Soft} onClick={onRetry}>
          {TEXTS.retry}
        </Button>
        {open === undefined ? null : (
          <Button variant={ButtonVariant.Text} onClick={onBack}>
            {TEXTS.back}
          </Button>
        )}
      </div>
    );
  }
  const waiting = open === undefined ? catalogue.kind === 'loading' : shown === undefined;
  if (waiting) {
    return (
      <p className="individuals" role="status">
        {TEXTS.loading}
      </p>
    );
  }
  return open === undefined ? list : detail;
}
