/**
 * The guide of a first sequence: asked once for her assignment, closed for good with
 * close_guide, and shown again from «Atajos» (UC-02 V18).
 *
 * This screen asks list_guide_parts only for the guide of a first sequence, which gives no part
 * once she has closed it. A later showing therefore takes every part of the screen, without the
 * proposals in a blind batch. The operation also gives each part a line and a key, which the
 * screen leaves out: the texts of the Figma frames are the ones she reads.
 */

import { useEffect, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { GuidePartName } from './proposal-texts.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

const EVERY_PART: readonly GuidePartName[] = [
  'Media',
  'Tracks',
  'ModelProposals',
  'Timeline',
  'Answer',
];

/** What the hook gives. */
export interface GuideState {
  /** The parts to show, or undefined while no guide shows. */
  readonly parts: readonly GuidePartName[] | undefined;
  /** Ends the guide. */
  readonly close: () => void;
  /** Shows the guide again. */
  readonly replay: () => void;
}

/**
 * Follows the guide of her first sequence.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param sequence - The sequence on the canvas, or null while none shows.
 * @returns The parts on screen and the acts that end and reopen the guide.
 */
export function useGuide(
  annotator: string,
  assignment: string,
  sequence: SequenceToAnswer | null,
): GuideState {
  const api = useLocalApi();
  const [open, setOpen] = useState<{
    readonly parts: readonly GuidePartName[];
    readonly first: boolean;
  }>();
  const asked = useRef<string | undefined>(undefined);
  const showing = sequence !== null;
  useEffect(() => {
    if (!showing || asked.current === assignment) {
      return;
    }
    asked.current = assignment;
    // The question of a first sequence, which PACHA asks by itself: once she has closed the guide,
    // the core gives no part unless she asks for the guide from the help.
    void api
      .call('/annotation/list_guide_parts', { annotator, assignment, from_help: false })
      .then((result) => {
        if (result.outcome === CallOutcome.Done && result.answer.length > 0) {
          setOpen({ parts: result.answer.map((each) => each.part), first: true });
        }
      });
  }, [api, annotator, assignment, showing]);
  return {
    parts: open?.parts,
    close: () => {
      // After a call that fails, the core holds no record, so her next session shows the guide.
      if (open?.first === true) {
        void api.call('/annotation/close_guide', { annotator });
      }
      setOpen(undefined);
    },
    replay: () => {
      const blind = sequence?.blind === true;
      setOpen({
        parts: EVERY_PART.filter((part) => !(blind && part === 'ModelProposals')),
        first: false,
      });
    },
  };
}
