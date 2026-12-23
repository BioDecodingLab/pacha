/**
 * The connection to the Epicollect project: connect it, replace its client app, disconnect it
 * and read new entries of a period (UC-13 V8, V9, V13, E9, frame 789:106371).
 */

import { type ReactNode, type SyntheticEvent, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { type FailedCall, type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ConfirmDialog, DialogTone } from '../../components/ConfirmDialog.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import { isoDay } from '../surveys/survey-view.ts';
import { failureText, isUnreachable } from './calls.ts';
import { DeletedEntries } from './DeletedEntries.tsx';
import { type Choices, ImportChoices, startingChoices } from './ImportChoices.tsx';
import { CONNECTION_FAILURES, TEXTS } from './texts.ts';
import { momentHere } from './view.ts';

type Connection = components['schemas']['EpicollectConnectionView'];
type Period = components['schemas']['Period'];

export interface ProjectCardProps {
  readonly member: PersonId;
  /** The day of an entry to register, which opens the search from that day (UC-13 E15). */
  readonly entryDay?: string | undefined;
  /** Raised when the card must read the connection again. */
  readonly revision: number;
  /** Starts the matching of the questions of a project just connected (V8). */
  readonly onConnected: () => void;
  /** Starts the reading of a period's entries (V9). */
  readonly onSearch: (period: Period, choices: Choices) => void;
}

interface Client {
  readonly clientId: string;
  readonly secret: string;
}

const EMPTY_CLIENT: Client = { clientId: '', secret: '' };

const complete = (client: Client): boolean =>
  client.clientId.trim() !== '' && client.secret.trim() !== '';

function ClientFields({
  value,
  onChange,
}: {
  readonly value: Client;
  readonly onChange: (value: Client) => void;
}): ReactNode {
  return (
    <>
      <TextField
        label={TEXTS.project.clientId}
        hint={TEXTS.project.clientHint}
        value={value.clientId}
        onChange={(event) => {
          onChange({ ...value, clientId: event.target.value });
        }}
      />
      <TextField
        type="password"
        autoComplete="off"
        label={TEXTS.project.clientSecret}
        value={value.secret}
        onChange={(event) => {
          onChange({ ...value, secret: event.target.value });
        }}
      />
    </>
  );
}

/** One act on the connection, which answers nothing when it succeeds. */
type Act = () => Promise<{ readonly outcome: typeof CallOutcome.Done } | FailedCall>;

type Open = 'none' | 'search' | 'replace' | 'disconnect';

/**
 * Draws the project's state and its acts.
 *
 * @param props - The coordinator and what the connection and the search start.
 * @returns The card.
 */
export function ProjectCard({
  member,
  entryDay,
  revision,
  onConnected,
  onSearch,
}: ProjectCardProps): ReactNode {
  const api = useLocalApi();
  const [acts, setActs] = useState(0);
  const [open, setOpen] = useState<Open>(entryDay === undefined ? 'none' : 'search');
  const [name, setName] = useState('');
  const [client, setClient] = useState(EMPTY_CLIENT);
  // The period counts the day the phone created an entry, which may come after the visit.
  const [period, setPeriod] = useState<Period>(() => ({
    start: entryDay ?? '',
    end: entryDay === undefined ? '' : isoDay(new Date()),
  }));
  const [choices, setChoices] = useState(startingChoices);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();
  const [notice, setNotice] = useState<string>();
  const connection: Loaded<Connection> = useLoaded(
    async () => {
      const result = await api.call('/field_register/get_epicollect_connection', {
        coordinator: member,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${member}/${String(revision)}/${String(acts)}`,
  );

  const close = (): void => {
    setOpen('none');
    setClient(EMPTY_CLIENT);
    setFailure(undefined);
  };
  // Runs one act on the connection and reads its state again, keeping the refusal otherwise.
  const act = async (call: Act, done: () => void): Promise<void> => {
    setBusy(true);
    setFailure(undefined);
    setNotice(undefined);
    const result = await call();
    setBusy(false);
    if (result.outcome !== CallOutcome.Done) {
      setFailure(isUnreachable(result) ? TEXTS.project.refused : failureText(result));
      return;
    }
    close();
    setActs((current) => current + 1);
    done();
  };
  const connect = (event: SyntheticEvent): void => {
    event.preventDefault();
    void act(
      () =>
        api.call('/field_register/connect_epicollect_project', {
          coordinator: member,
          project_name: name.trim(),
          client_id: client.clientId.trim(),
          client_secret: client.secret.trim(),
        }),
      onConnected,
    );
  };
  const replace = (event: SyntheticEvent): void => {
    event.preventDefault();
    void act(
      () =>
        api.call('/field_register/replace_epicollect_client_app', {
          coordinator: member,
          client_id: client.clientId.trim(),
          client_secret: client.secret.trim(),
        }),
      () => {
        setNotice(TEXTS.project.replaced);
      },
    );
  };
  const disconnect = (): void => {
    void act(
      () => api.call('/field_register/disconnect_epicollect_project', { coordinator: member }),
      () => {
        setNotice(TEXTS.project.disconnected);
      },
    );
  };

  const view = connection.kind === 'ready' ? connection.value : undefined;
  const connected = view?.state === 'Connected';
  const lastRead =
    view === undefined || view.last_read_at === null
      ? TEXTS.project.neverRead
      : TEXTS.project.lastRead(momentHere(view.last_read_at));
  return (
    <section className="register-card" aria-labelledby="register-project-title">
      <div className="register-card__head">
        <h2 id="register-project-title">{TEXTS.project.title}</h2>
        {connected ? (
          <Badge tone={BadgeTone.Success} icon={<Glyph name="check-circle" />}>
            {TEXTS.project.connected}
          </Badge>
        ) : null}
      </div>
      <p>
        {view?.project_name === null || view === undefined ? '' : `${view.project_name} · `}
        {TEXTS.project.readOnly}
      </p>
      {notice === undefined ? null : <p role="status">{notice}</p>}
      {failure === undefined || open !== 'none' ? null : <p role="alert">{failure}</p>}
      {connection.kind === 'loading' ? <p role="status">{TEXTS.project.reading}</p> : null}
      {connection.kind === 'failed' ? <p role="alert">{connection.message}</p> : null}
      {view !== undefined && !connected ? (
        <form className="register-form" onSubmit={connect}>
          <TextField
            label={TEXTS.project.name}
            value={name}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
          <ClientFields value={client} onChange={setClient} />
          <Button
            type="submit"
            variant={ButtonVariant.Primary}
            icon={<Glyph name="check" />}
            busy={busy}
            disabled={name.trim() === '' || !complete(client)}
          >
            {TEXTS.project.connect}
          </Button>
        </form>
      ) : null}
      {view !== undefined && connected ? (
        <>
          <p>
            {/* The failure's banner states the last read, so the line does not repeat it (E9). */}
            {view.failure === null ? `${lastRead} ` : null}
            {TEXTS.project.secret}
          </p>
          {view.failure === null ? null : (
            <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
              {CONNECTION_FAILURES[view.failure]} {lastRead}
            </Banner>
          )}
          <DeletedEntries member={member} />
          <div className="register-actions register-actions--start">
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrows-clockwise" />}
              onClick={() => {
                // The zone of the last import, which a file may have set since the card
                // mounted (UC-13 V9.1).
                const { offset } = startingChoices();
                setChoices((current) => ({ ...current, offset }));
                setOpen('search');
              }}
            >
              {TEXTS.project.search}
            </Button>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="key" />}
              onClick={() => {
                setOpen('replace');
              }}
            >
              {TEXTS.project.replace}
            </Button>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="x-circle" />}
              onClick={() => {
                setOpen('disconnect');
              }}
            >
              {TEXTS.project.disconnect}
            </Button>
          </div>
        </>
      ) : null}
      {open === 'replace' ? (
        <FrameDialog
          onClose={close}
          title={TEXTS.project.replaceTitle}
          description={TEXTS.project.replaceText}
        >
          <form className="register-form" onSubmit={replace}>
            <ClientFields value={client} onChange={setClient} />
            {failure === undefined ? null : <p role="alert">{failure}</p>}
            <Button
              type="submit"
              variant={ButtonVariant.Primary}
              busy={busy}
              disabled={!complete(client)}
            >
              {TEXTS.project.save}
            </Button>
          </form>
        </FrameDialog>
      ) : null}
      <ConfirmDialog
        open={open === 'disconnect'}
        onOpenChange={(next) => {
          if (!next) {
            close();
          }
        }}
        tone={DialogTone.Danger}
        icon={<Glyph name="x-circle" />}
        title={TEXTS.project.disconnectTitle}
        description={failure ?? TEXTS.project.disconnectText}
        confirmLabel={TEXTS.project.disconnect}
        confirmIcon={<Glyph name="x-circle" />}
        onConfirm={disconnect}
        busy={busy}
      />
      {open === 'search' && connected ? (
        <FrameDialog
          onClose={close}
          title={TEXTS.choices.title}
          description={TEXTS.choices.description}
          icon={<Glyph name="arrows-clockwise" />}
        >
          <form
            className="register-form"
            onSubmit={(event) => {
              event.preventDefault();
              close();
              onSearch(period, choices);
            }}
          >
            {(['start', 'end'] as const).map((side) => (
              <TextField
                key={side}
                type="date"
                label={side === 'start' ? TEXTS.choices.from : TEXTS.choices.to}
                value={period[side]}
                onChange={(event) => {
                  setPeriod({ ...period, [side]: event.target.value });
                }}
              />
            ))}
            <ImportChoices member={member} value={choices} onChange={setChoices} />
            <Button
              type="submit"
              variant={ButtonVariant.Primary}
              disabled={period.start === '' || period.end === '' || period.end < period.start}
            >
              {TEXTS.choices.read}
            </Button>
          </form>
        </FrameDialog>
      ) : null}
    </section>
  );
}
