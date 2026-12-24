/**
 * «Buscar en PACHA», which Ctrl K opens: actions, matches by name and places (UC-51 V3; frame
 * 136:13303).
 *
 * The input keeps the focus and names the active row, as the combobox pattern of WAI-ARIA does,
 * so the whole search works with the keyboard alone (D-1106).
 */

import { Dialog } from 'radix-ui';
import { type KeyboardEvent, type ReactNode, useEffect, useId, useRef, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { Glyph } from '../../components/icons.tsx';
import '../../components/dialog.css';
import { open } from './Cards.tsx';
import './home.css';
import {
  groupsOf,
  groupStepped,
  type SearchMatch,
  type SearchOption,
  startingRow,
  stepped,
} from './search-view.ts';
import { SEARCH } from './texts.ts';

// The matches with the text that they answer, so a slow answer to a shorter text never shows
// under the longer one.
interface Answered {
  readonly query: string;
  readonly matches: readonly SearchMatch[] | undefined;
}

/**
 * Reads the matches of the typed part of a name.
 *
 * @param person - Who searches; a member without a role finds nothing, so nothing is asked
 *     (UC-51 V5; D-933).
 * @param query - The typed text, without the spaces around it.
 * @returns The matches, `failed` when the core finds none for the person, or undefined while
 *     asking.
 */
function useMatches(
  person: SignedInPerson,
  query: string,
): readonly SearchMatch[] | 'failed' | undefined {
  const api = useLocalApi();
  const asks = query !== '' && person.roles.length > 0;
  const read = useLoaded<Answered>(async () => {
    if (!asks) {
      return { kind: 'ready', value: { query, matches: [] } };
    }
    const result = await api.call('/desktop_shell/list_matches', {
      member: person.person,
      name_part: query,
    });
    const matches = result.outcome === CallOutcome.Done ? result.answer : undefined;
    return { kind: 'ready', value: { query, matches } };
  }, query);
  if (read.kind !== 'ready' || read.value.query !== query) {
    return undefined;
  }
  return read.value.matches ?? 'failed';
}

/** What the search takes. */
export interface SearchDialogProps {
  /** Who searches. */
  readonly person: SignedInPerson;
  /** Closes the dialog. */
  readonly onClose: () => void;
}

/**
 * Draws the search over the screen.
 *
 * @param props - The person and the way to close.
 * @returns The dialog.
 */
export function SearchDialog({ person, onClose }: SearchDialogProps): ReactNode {
  const [text, setText] = useState('');
  // The row that the keys chose; undefined while the person has not moved since the last text.
  const [moved, setActive] = useState<number | undefined>(undefined);
  const listId = useId();
  const query = text.trim();
  const matches = useMatches(person, query);
  const found = matches === undefined || matches === 'failed' ? [] : matches;
  const groups = groupsOf(person.roles, query, found);
  const options = groups.flatMap((group) => group.options);
  const optionId = (option: SearchOption): string => `${listId}-${option.key}`;
  const active = moved ?? startingRow(person.roles, query, found.length);
  const current = options[active];
  const currentId = current === undefined ? undefined : optionId(current);
  // The focus stays on the input, so the list does not follow the active row by itself, and a
  // person could open a row that they cannot see (D-1106).
  useEffect(() => {
    if (currentId !== undefined) {
      document.getElementById(currentId)?.scrollIntoView({ block: 'nearest' });
    }
  }, [currentId]);
  // The dialog opens from the top bar or from Ctrl K, outside Radix's trigger, so it notes the
  // control that held the focus and returns the focus to it.
  const opener = useRef<HTMLElement | null>(null);

  const choose = (option: SearchOption | undefined): void => {
    if (option?.target != null) {
      open(option.target);
      onClose();
    }
  };
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      setActive(stepped(active, event.key === 'ArrowDown' ? 1 : -1, options.length));
    } else if (event.key === 'Tab') {
      setActive(groupStepped(groups, active, event.shiftKey ? -1 : 1));
    } else if (event.key === 'Enter') {
      choose(current);
    } else {
      return;
    }
    event.preventDefault();
  };

  let status = '';
  if (query !== '') {
    if (matches === undefined) {
      status = SEARCH.searching;
    } else if (matches === 'failed') {
      status = SEARCH.unavailable;
    } else if (matches.length === 0) {
      status = SEARCH.none;
    }
  }
  // Without a name the footer counts the rows, as the frame does; with one, the matches, so
  // that it never counts results beside «Nada de lo que puedes ver coincide.».
  let counted = SEARCH.count(options.length);
  if (query !== '') {
    counted = Array.isArray(matches) ? SEARCH.count(matches.length) : '';
  }
  return (
    <Dialog.Root
      open
      onOpenChange={(isOpen) => {
        if (!isOpen) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="search"
            aria-describedby={undefined}
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <Dialog.Title className="search__title">{SEARCH.title}</Dialog.Title>
            <div className="search__field">
              <span className="search__icon" aria-hidden="true">
                <Glyph name="search" />
              </span>
              <input
                type="text"
                role="combobox"
                aria-label={SEARCH.title}
                aria-expanded="true"
                aria-controls={listId}
                aria-activedescendant={currentId}
                placeholder={SEARCH.placeholder}
                autoComplete="off"
                spellCheck={false}
                value={text}
                onChange={(event) => {
                  setText(event.target.value);
                  setActive(undefined);
                }}
                onKeyDown={onKeyDown}
              />
              <kbd>Esc</kbd>
            </div>
            <div className="search__list" role="listbox" id={listId} aria-label={SEARCH.title}>
              {groups.map((group) => (
                <div key={group.label} role="group" aria-label={group.label}>
                  <p className="search__group" aria-hidden="true">
                    {group.label}
                  </p>
                  {group.options.map((option) => (
                    // The keys are handled on the input, which holds the focus, so a row takes
                    // a click only.
                    // eslint-disable-next-line jsx-a11y-x/click-events-have-key-events -- the combobox input handles the keys of every row
                    <div
                      key={option.key}
                      id={optionId(option)}
                      role="option"
                      tabIndex={-1}
                      aria-selected={option === current}
                      aria-disabled={option.target === null}
                      className="search__option"
                      onClick={() => {
                        choose(option);
                      }}
                    >
                      <span className="search__option-icon" aria-hidden="true">
                        <Glyph name={option.icon} />
                      </span>
                      <span className="home-row__texts">
                        <span className="home-row__title">{option.label}</span>
                        <span className="home-row__detail">{option.detail}</span>
                      </span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
            <p className="search__status" role="status">
              {status}
            </p>
            <p className="search__footer">
              <span>{SEARCH.keys}</span>
              <span aria-live="polite">{counted}</span>
            </p>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
