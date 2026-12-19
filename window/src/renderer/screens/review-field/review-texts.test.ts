import { describe, expect, it } from 'vitest';

import { END_REVIEW_TEXTS } from './review-texts.ts';

describe('the sentence of the end question (frame 237:41351)', () => {
  it('counts the fields that she answered or escalated, with the batch code', () => {
    expect(END_REVIEW_TEXTS.summary(62, 'MPC25-1003-5b02')).toBe(
      'Respondiste o escalaste los 62 campos del lote MPC25-1003-5b02.',
    );
  });

  it('says «el único campo» for one field and «ningún campo» for none', () => {
    expect(END_REVIEW_TEXTS.summary(1, 'MPC25-1003-5b02')).toBe(
      'Respondiste o escalaste el único campo del lote MPC25-1003-5b02.',
    );
    expect(END_REVIEW_TEXTS.summary(0, 'MPC25-1003-5b02')).toBe(
      'No respondiste ni escalaste ningún campo del lote MPC25-1003-5b02.',
    );
  });

  it('leaves the code out when the core did not give it', () => {
    expect(END_REVIEW_TEXTS.summary(4, null)).toBe(
      'Respondiste o escalaste los 4 campos de tu lote de revisión.',
    );
  });
});
