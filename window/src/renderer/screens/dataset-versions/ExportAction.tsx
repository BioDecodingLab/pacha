/**
 * The export of one version (UC-08 V5): the button, and what the export wrote.
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { failureText, readFields, type Reader } from './calls.ts';
import { counted, listed, PART_TEXTS, TEXTS } from './texts.ts';

type Exported =
  | {
      readonly kind: 'done';
      readonly folder: components['schemas']['ExportedFolder'];
      /** The names of the restricted fields that the export dropped. */
      readonly dropped: readonly string[];
    }
  | { readonly kind: 'failed'; readonly message: string };

/**
 * Draws the export button of one version and, after it, the folder and its parts.
 *
 * The export says how many media it left out and names each restricted field that it dropped, so
 * the actor sees what the copy lacks before she hands it on (UC-08 V5.2, D-883, D-1007).
 *
 * @param props - The person and the version.
 * @returns The button and the result.
 */
export function ExportAction({
  reader,
  version,
}: {
  readonly reader: Reader;
  readonly version: string;
}): ReactNode {
  const api = useLocalApi();
  const [busy, setBusy] = useState(false);
  const [exported, setExported] = useState<Exported>();
  const run = async (): Promise<void> => {
    setBusy(true);
    const result = await api.call('/models/get_dataset_export', {
      member: reader.member,
      dataset_version: version,
      for_publication: false,
    });
    if (result.outcome !== CallOutcome.Done) {
      setExported({ kind: 'failed', message: failureText(result) });
    } else {
      const { dropped_fields: dropped } = result.answer;
      const known =
        dropped.length === 0 ? { fields: [], problem: undefined } : await readFields(api, reader);
      const names = new Map(known.fields.map((found) => [found.field, found.name]));
      // A read that failed hides the name for now, so her role is not the reason to give (D-955).
      const unnamed = known.problem === undefined ? TEXTS.unnamedField : TEXTS.unreadName;
      setExported({
        kind: 'done',
        folder: result.answer,
        dropped: dropped.map((field) => names.get(field) ?? unnamed),
      });
    }
    setBusy(false);
  };
  return (
    <div className="versions-export">
      <Button
        variant={ButtonVariant.Soft}
        icon={<Glyph name="upload" />}
        busy={busy}
        onClick={() => {
          void run();
        }}
      >
        {TEXTS.exportButton}
      </Button>
      {exported?.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {exported.message}
        </Banner>
      ) : null}
      {exported?.kind === 'done' ? (
        <Banner tone={BannerTone.Success} icon={<Glyph name="check-circle" />} role="status">
          <strong>{TEXTS.exportTitle}</strong>: {exported.folder.folder}. Lleva{' '}
          {listed(exported.folder.parts.map((part) => PART_TEXTS[part]))}.{' '}
          {counted(exported.folder.media_left_out, 'medio queda', 'medios quedan')} fuera.{' '}
          {exported.dropped.length === 0
            ? TEXTS.noRestrictedDropped
            : `${counted(
                exported.dropped.length,
                'campo restringido no sale',
                'campos restringidos no salen',
              )}: ${listed(exported.dropped)}.`}
        </Banner>
      ) : null}
    </div>
  );
}
