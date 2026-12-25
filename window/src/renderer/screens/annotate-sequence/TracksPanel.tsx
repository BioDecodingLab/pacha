/**
 * The tab «Pistas y cajas» of the panel: the animals of the sequence and the box of the marked
 * one on the current frame, in pixels of the medium (UC-02 V7 and V14; Figma frames 47:696,
 * 47:1128, 47:1524 and 292:39204).
 */

import { type ReactNode, useId, useState } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { IconTile, TileSize, TileTone } from '../../components/IconTile.tsx';
import { TRACK_TEXTS } from './track-texts.ts';
import type { Box } from './track-shapes.ts';
import type { TrackEditing } from './use-track-editing.ts';

/**
 * Turns a number typed in pixels into the box with that side changed, kept inside the medium.
 *
 * @param box - The box before the change, in fractions.
 * @param part - The side that she typed.
 * @param fraction - The value as a fraction of the medium's width or height.
 * @returns The box after the change.
 */
export function withPart(box: Box, part: keyof Box, fraction: number): Box {
  const inside = Math.min(1, Math.max(0, fraction));
  const next = { ...box, [part]: inside };
  return {
    bbox_x: Math.min(next.bbox_x, 1 - next.bbox_width),
    bbox_y: Math.min(next.bbox_y, 1 - next.bbox_height),
    bbox_width: next.bbox_width,
    bbox_height: next.bbox_height,
  };
}

function PixelField({
  label,
  value,
  onCommit,
}: {
  readonly label: string;
  readonly value: number;
  readonly onCommit: (value: number) => void;
}): ReactNode {
  const id = useId();
  const [typed, setTyped] = useState<string>();
  const commit = (): void => {
    const next = Number(typed);
    setTyped(undefined);
    if (typed !== undefined && typed.trim() !== '' && Number.isFinite(next) && next !== value) {
      onCommit(next);
    }
  };
  return (
    <div className="tracks-panel__field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="number"
        min={0}
        value={typed ?? String(value)}
        onChange={(event) => {
          setTyped(event.currentTarget.value);
        }}
        onBlur={commit}
        onKeyDown={(event) => {
          if (event.key === 'Enter') {
            commit();
          }
        }}
      />
    </div>
  );
}

// The box of the marked animal on the current frame, with its four numbers.
function BoxCard({ editing }: { readonly editing: TrackEditing }): ReactNode {
  const { active, size } = editing;
  // A suggestion is no box yet, so it has no numbers to type over.
  const view = (editing.boxes.get(active?.track ?? '') ?? []).find(
    (one) => one.at === editing.at && !one.view.suggestion,
  )?.view;
  const sides = [
    ['bbox_x', TRACK_TEXTS.x, 'width'],
    ['bbox_y', TRACK_TEXTS.y, 'height'],
    ['bbox_width', TRACK_TEXTS.width, 'width'],
    ['bbox_height', TRACK_TEXTS.height, 'height'],
  ] as const;
  const frame = editing.frameName(editing.at);
  return (
    <section className="tracks-panel__card">
      <div className="tracks-panel__head">
        <IconTile tone={TileTone.Success} size={TileSize.Small}>
          <Glyph name="bounding-box" />
        </IconTile>
        <div>
          <h2 className="tracks-panel__title">{TRACK_TEXTS.boxTitle}</h2>
          <p className="tracks-panel__hint">
            {view === undefined
              ? TRACK_TEXTS.noBox
              : `${frame.charAt(0).toUpperCase()}${frame.slice(1)} · ${TRACK_TEXTS.origin[view.origin]}`}
          </p>
        </div>
      </div>
      {view === undefined || active === undefined || size === undefined ? null : (
        <div className="tracks-panel__fields">
          {sides.map(([part, label, side]) => (
            <PixelField
              key={`${active.track}/${String(editing.at)}/${part}`}
              label={label}
              value={Math.round(view.box[part] * size[side])}
              onCommit={(pixels) => {
                void editing.move(active.track, withPart(view.box, part, pixels / size[side]));
              }}
            />
          ))}
        </div>
      )}
      <p className="tracks-panel__hint">{TRACK_TEXTS.boxHint}</p>
      <p className="tracks-panel__hint">{TRACK_TEXTS.method}</p>
    </section>
  );
}

/**
 * Draws the tab's two cards.
 *
 * @returns The tab.
 */
export function TracksPanel({ editing }: { readonly editing: TrackEditing }): ReactNode {
  return (
    <div className="tracks-panel">
      <section className="tracks-panel__card">
        <div className="tracks-panel__head">
          <IconTile tone={TileTone.Warning} size={TileSize.Small}>
            <Glyph name="film" />
          </IconTile>
          <div>
            <h2 className="tracks-panel__title">{TRACK_TEXTS.tracksTitle}</h2>
            <p className="tracks-panel__hint">{TRACK_TEXTS.tracksHint}</p>
          </div>
        </div>
        <ul className="tracks-panel__list">
          {editing.tracks.map((track) => {
            const boxes = (editing.boxes.get(track.track) ?? []).filter(
              (one) => !one.view.suggestion,
            );
            const mine = boxes.filter((one) => one.view.origin === 'PlacedByPerson').length;
            return (
              <li key={track.track}>
                <button
                  type="button"
                  className="tracks-panel__animal"
                  aria-pressed={editing.selected.includes(track.track)}
                  onClick={() => {
                    editing.select([track.track]);
                  }}
                >
                  {editing.nameOf(track.track)}
                  <span className="tracks-panel__hint">
                    {TRACK_TEXTS.boxCount(boxes.length, mine)}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        {/* The only pointer control of «Shift + Supr» (WCAG 2.1.1). */}
        <button
          type="button"
          className="tracks-panel__remove"
          aria-keyshortcuts="Shift+Delete"
          disabled={editing.busy || editing.active === undefined}
          onClick={() => void editing.removeAnimal()}
        >
          <Glyph name="trash" />
          {TRACK_TEXTS.removeAnimal}
        </button>
      </section>
      <BoxCard editing={editing} />
    </div>
  );
}
