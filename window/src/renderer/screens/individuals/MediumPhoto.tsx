/**
 * A photo or clip of the catalogue: the file read with get_medium, or the mark that stands in its
 * place (UC-49 main.retrieve.2, V3, E6).
 */

import { type ReactNode, useEffect, useEffectEvent, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { bytesOfBase64 } from '../annotate-sequence/sequence-view.ts';
import { type FileState, type MarkedState, markOf } from './catalogue-view.ts';
import { TEXTS } from './texts.ts';

type Shown =
  | { readonly kind: 'opening' }
  | { readonly kind: 'failed' }
  | { readonly kind: 'ready'; readonly url: string; readonly clip: boolean };

function useMediumFile(member: PersonId, medium: string, attempt: number): Shown {
  const api = useLocalApi();
  const key = `${medium}/${String(attempt)}`;
  const [shown, setShown] = useState<{ readonly key: string; readonly value: Shown }>({
    key,
    value: { kind: 'opening' },
  });
  useEffect(() => {
    let current = true;
    let url: string | undefined;
    void api.call('/media/get_medium', { member, medium }).then((result) => {
      if (!current) {
        return;
      }
      const file = result.outcome === CallOutcome.Done ? result.answer : undefined;
      if (file?.content === null || file?.content === undefined || !file.opens) {
        setShown({ key, value: { kind: 'failed' } });
        return;
      }
      url = URL.createObjectURL(new Blob([bytesOfBase64(file.content)]));
      setShown({ key, value: { kind: 'ready', url, clip: file.kind === 'clip' } });
    });
    return () => {
      current = false;
      // The address holds the file's bytes in memory until the page lets it go.
      if (url !== undefined) {
        URL.revokeObjectURL(url);
      }
    };
  }, [api, member, medium, key]);
  return shown.key === key ? shown.value : { kind: 'opening' };
}

export interface MediumPhotoProps {
  readonly member: PersonId;
  /** Whether she also coordinates, and so opens a file in «Papelera» or marked «retener». */
  readonly coordinator: boolean;
  /** True in a card or a row, whose box holds a mark's icon and word but no sentence. */
  readonly short?: boolean | undefined;
  readonly medium: string;
  readonly state: FileState;
  /** The accessible name of the picture. */
  readonly label: string;
  readonly eraseReason?: string | null | undefined;
  /** Raised to read the file again, as when the connection returns (E6). */
  readonly attempt?: number | undefined;
  /** What stands for a failed read; a sighting draws its own sign for a medium elsewhere. */
  readonly failed?: ReactNode;
  /** Told whether the file could be read, each time a read ends. */
  readonly onRead?: ((opened: boolean) => void) | undefined;
}

/**
 * Draws a file of the catalogue, or the mark that stands in its place. A coordinator who opens a
 * file that others cannot also reads where that file is (UC-49 V3).
 *
 * @param props - The file, its state, who looks and the words that name the file.
 * @returns The picture, the clip or the mark.
 */
export function MediumPhoto(props: MediumPhotoProps): ReactNode {
  const { state, coordinator, short = false, eraseReason } = props;
  const mark = markOf(state, coordinator);
  if (mark !== undefined) {
    return <FileMark mark={mark} short={short} eraseReason={eraseReason} />;
  }
  if (!short && (state === 'in the recycle bin' || state === 'retained')) {
    return (
      <>
        <MediumFile {...props} />
        <span className="individual-note">{TEXTS.keptAside[state]}</span>
      </>
    );
  }
  return <MediumFile {...props} />;
}

const MARK_GLYPHS = { 'in the recycle bin': 'trash', retained: 'lock' } as const satisfies Record<
  Exclude<MarkedState, 'erased'>,
  GlyphName
>;

// The dashed box of frame 960:178619: a red «borrado» with the coordinator's reason, or an icon
// with the word of where the file is.
function FileMark({
  mark,
  short,
  eraseReason,
}: {
  readonly mark: MarkedState;
  readonly short: boolean;
  readonly eraseReason: string | null | undefined;
}): ReactNode {
  if (mark === 'erased') {
    return (
      <span className="individual-mark individual-mark--dashed">
        <Badge tone={BadgeTone.Error}>{TEXTS.marksOfFile.erased}</Badge>
        {!short && typeof eraseReason === 'string' ? (
          <span className="individual-mark__reason">{TEXTS.eraseReason(eraseReason)}</span>
        ) : null}
      </span>
    );
  }
  return (
    <span className="individual-mark individual-mark--dashed">
      <span className="individual-mark__icon" aria-hidden="true">
        <Glyph name={MARK_GLYPHS[mark]} />
      </span>
      <span>{TEXTS.marksOfFile[mark]}</span>
      {short ? null : <span className="individual-note">{TEXTS.markNotes[mark]}</span>}
    </span>
  );
}

function MediumFile({
  member,
  medium,
  state,
  label,
  attempt = 0,
  failed = TEXTS.unopened,
  onRead,
}: MediumPhotoProps): ReactNode {
  const shown = useMediumFile(member, medium, attempt);
  const tell = useEffectEvent((opened: boolean) => onRead?.(opened));
  useEffect(() => {
    if (shown.kind !== 'opening') {
      tell(shown.kind === 'ready');
    }
  }, [shown.kind]);
  if (shown.kind === 'ready' && !shown.clip) {
    return <img className="individual-photo" src={shown.url} alt={label} />;
  }
  if (shown.kind === 'ready') {
    // A camera-trap clip has no speech to caption, so the muted player loses nothing.
    return <video className="individual-photo" src={shown.url} aria-label={label} muted controls />;
  }
  // A lost or unreadable file that the cloud store cannot give again keeps the word of its state.
  const word = state === 'lost' || state === 'unreadable' ? TEXTS.marksOfFile[state] : failed;
  return (
    <span className="individual-mark individual-mark--dashed">
      {shown.kind === 'failed' ? word : TEXTS.opening}
    </span>
  );
}
