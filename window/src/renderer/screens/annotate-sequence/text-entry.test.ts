import { describe, expect, it } from 'vitest';

import { isTextEntry } from './text-entry.ts';

function made(html: string): HTMLElement {
  const host = document.createElement('div');
  host.innerHTML = html;
  const element = host.firstElementChild;
  if (!(element instanceof HTMLElement)) {
    throw new Error('The test html holds no element.');
  }
  return element;
}

describe('a control in which she types text', () => {
  it.each([
    '<input type="text">',
    '<input type="search">',
    '<input type="number">',
    '<input>',
    '<textarea></textarea>',
    '<select></select>',
  ])('is text entry: %s', (html) => {
    expect(isTextEntry(made(html))).toBe(true);
  });

  it.each([
    '<input type="checkbox">',
    '<input type="radio">',
    '<input type="button">',
    '<input type="range">',
    '<button type="button">A</button>',
    '<div></div>',
  ])('takes no text: %s', (html) => {
    expect(isTextEntry(made(html))).toBe(false);
  });

  it('takes no text from a missing target or from a node that is no element', () => {
    expect(isTextEntry(null)).toBe(false);
    expect(isTextEntry(document.createTextNode('a'))).toBe(false);
  });
});
