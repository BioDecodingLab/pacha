/**
 * The tab «Registro de campo» of «Campañas y despliegues»: the Epicollect project, the import
 * of an exported file and the lists for the form (UC-13, frame 789:106371).
 *
 * Only a coordinator sees it, because the register holds coordinates and team names (QA-5,
 * D-672).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import { FormLists } from './FormLists.tsx';
import { ImportChoices, startingChoices } from './ImportChoices.tsx';
import { ImportFlow, type ImportSource } from './ImportFlow.tsx';
import { ProjectCard } from './ProjectCard.tsx';
import { TEXTS } from './texts.ts';
import './field-register.css';

export interface FieldRegisterProps {
  readonly member: PersonId;
  /** The day of an entry to register, which opens the search from that day (UC-13 E15). */
  readonly entryDay?: string | undefined;
  /** Says whether the import shows a page of its own, so the tabs give way to it. */
  readonly onPage: (shown: boolean) => void;
}

/**
 * Draws the tab.
 *
 * @param props - The coordinator and what a page of its own changes around the tab.
 * @returns The tab.
 */
export function FieldRegister({ member, entryDay, onPage }: FieldRegisterProps): ReactNode {
  const [source, setSource] = useState<ImportSource>();
  // Each start has a number, which keys its flow: a second search never reuses the steps, the
  // failure or the late answers of the first.
  const [run, setRun] = useState(0);
  const [done, setDone] = useState<string>();
  const [page, setPage] = useState(false);
  // An import that ends may have changed the last read, so the project's card reads again.
  const [closed, setClosed] = useState(0);
  const [path, setPath] = useState('');
  const [choices, setChoices] = useState(startingChoices);
  // The flow calls this from an effect, so its identity must not change between renders.
  const [showPage] = useState(() => (shown: boolean) => {
    setPage(shown);
    onPage(shown);
  });
  const start = (next: ImportSource): void => {
    setDone(undefined);
    setSource(next);
    setRun((count) => count + 1);
    // The next import starts from the zone of this one (UC-13 V6.1, V9.1).
    if (next.kind !== 'connect') {
      setChoices((current) => ({ ...current, offset: next.choices.offset }));
    }
  };
  return (
    <div className="field-register">
      {done === undefined ? null : (
        <Banner tone={BannerTone.Success} icon={<Glyph name="check-circle" />} role="status">
          {done}
        </Banner>
      )}
      {source === undefined ? null : (
        <ImportFlow
          key={run}
          member={member}
          source={source}
          onPage={showPage}
          onClose={(message) => {
            setSource(undefined);
            setDone(message);
            setClosed((count) => count + 1);
          }}
        />
      )}
      {/* The cards stay mounted under the page, so what she typed is kept when she goes back. */}
      <div className="field-register__home" hidden={page}>
        <ProjectCard
          member={member}
          revision={closed}
          entryDay={entryDay}
          onConnected={() => {
            start({ kind: 'connect' });
          }}
          onSearch={(period, chosen) => {
            start({ kind: 'project', period, choices: chosen });
          }}
        />
        <section className="register-card" aria-labelledby="register-file-title">
          <h2 id="register-file-title">{TEXTS.file.title}</h2>
          <p>{TEXTS.file.description}</p>
          <form
            className="register-form"
            onSubmit={(event) => {
              event.preventDefault();
              start({ kind: 'file', path: path.trim(), choices });
            }}
          >
            <TextField
              label={TEXTS.file.path}
              hint={TEXTS.file.pathHint}
              value={path}
              onChange={(event) => {
                setPath(event.target.value);
              }}
            />
            <ImportChoices member={member} value={choices} onChange={setChoices} />
            <Button
              type="submit"
              variant={ButtonVariant.Soft}
              icon={<Glyph name="upload" />}
              disabled={path.trim() === '' || source !== undefined}
            >
              {TEXTS.file.read}
            </Button>
          </form>
          <p className="register-card__foot">
            <Glyph name="folder-open" />
            {TEXTS.file.kept}
          </p>
        </section>
        <FormLists member={member} />
      </div>
    </div>
  );
}
