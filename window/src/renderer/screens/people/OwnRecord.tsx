/**
 * «Tu registro»: what any person does on her own record, which is to disconnect one of her
 * computers (UC-36 V6, E11) and to choose her language (V8).
 */

import { type ReactNode, useState } from 'react';

import { useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { useBriefNotices } from '../../components/BriefNotices.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { ConfirmDialog, DialogTone } from '../../components/ConfirmDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { act, read } from './calls.ts';
import {
  agoText,
  computerName,
  type ConnectedDevice,
  hasSpecialty,
  type Role,
} from './people-view.ts';
import { SpecialtyText } from './SpecialtyText.tsx';
import { TEXTS } from './texts.ts';
import { useTaxonomicGroups } from './use-taxonomic-groups.ts';
import type { components } from '../../../shared/api/schema.ts';

type Language = components['schemas']['InterfaceLanguage'];

const LANGUAGES: readonly Language[] = ['Spanish', 'English'];

/** Whose record shows, on which computer, and the way back when there is one. */
export interface OwnRecordProps {
  readonly person: string;
  /** Her roles in force, which decide whether her specialty can show. */
  readonly roles: readonly Role[];
  readonly thisComputer: string;
  readonly now: Date;
  /** The way back to the listing, which only a coordinator has. */
  readonly onBack?: (() => void) | undefined;
}

/**
 * Draws the person's own record.
 *
 * @param props - The person, the computer she uses and the way back.
 * @returns The page.
 */
export function OwnRecord({ person, roles, thisComputer, now, onBack }: OwnRecordProps): ReactNode {
  const api = useLocalApi();
  const notices = useBriefNotices();
  const [revision, setRevision] = useState(0);
  const [leaving, setLeaving] = useState<ConnectedDevice>();
  const [failure, setFailure] = useState<string | null>(null);
  const devices = useLoaded(
    () =>
      read(api, '/synchronisation/list_connected_devices', {
        person,
        this_computer: thisComputer,
      }),
    `${person} ${String(revision)}`,
  );
  const language = useLoaded(
    () => read(api, '/synchronisation/get_language', { person }),
    `${person} ${String(revision)}`,
  );

  const change = async (chosen: Language): Promise<void> => {
    const end = await act(api, '/synchronisation/change_language', { person, language: chosen });
    setFailure(end.failure);
    if (end.failure === null) {
      notices.show({ text: TEXTS.languageSaved });
      setRevision((current) => current + 1);
    }
  };

  const disconnect = async (computer: string): Promise<void> => {
    const end = await act(api, '/synchronisation/disconnect_computer', {
      person,
      computer,
      this_computer: thisComputer,
    });
    setLeaving(undefined);
    setFailure(end.failure);
    if (end.failure === null) {
      notices.show({ text: TEXTS.disconnected });
      setRevision((current) => current + 1);
    }
  };

  return (
    <>
      <PageHeader
        title={TEXTS.ownTitle}
        description={TEXTS.ownLead}
        actions={
          onBack && (
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-left" />}
              onClick={onBack}
            >
              {TEXTS.backToPeople}
            </Button>
          )
        }
      />
      {failure === null ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {failure}
        </Banner>
      )}
      <div className="people__columns">
        <section className="people__card" aria-label={TEXTS.devicesTitle}>
          <CardHeader
            title={TEXTS.devicesTitle}
            subtitle={TEXTS.devicesSubtitle}
            icon={<Glyph name="key" />}
          />
          {devices.kind === 'loading' && <p role="status">{TEXTS.reading}</p>}
          {devices.kind === 'failed' && <p role="alert">{devices.message}</p>}
          <ul className="people__items">
            {(devices.kind === 'ready' ? devices.value : []).map((device) => (
              <li key={device.computer}>
                <Glyph name="cpu" />
                <div>
                  <p className="people__role-name">{computerName(device, now)}</p>
                  <p className="people__sub">
                    {!device.revoked
                      ? TEXTS.lastSync(agoText(device.last_synchronised, now))
                      : device.revoked_at === null
                        ? TEXTS.revokedWaiting('')
                        : TEXTS.revoked(agoText(device.revoked_at, now), '')}
                  </p>
                  {device.in_use && <p className="people__sub">{TEXTS.inUse}</p>}
                </div>
                {!device.revoked && !device.in_use && (
                  <Button
                    variant={ButtonVariant.Text}
                    icon={<Glyph name="prohibit" />}
                    aria-label={TEXTS.disconnectNamed(computerName(device, now))}
                    onClick={() => {
                      setLeaving(device);
                    }}
                  >
                    {TEXTS.disconnect}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
        <section className="people__card" aria-label={TEXTS.language}>
          {language.kind === 'failed' && <p role="alert">{language.message}</p>}
          {language.kind === 'ready' && (
            <SelectField
              label={TEXTS.language}
              options={LANGUAGES.map((one) => ({ value: one, label: TEXTS.languages[one] }))}
              value={language.value}
              onValueChange={(chosen) => {
                void change(chosen);
              }}
            />
          )}
        </section>
        {/* get_person is the coordinators' read, and no other read gives her specialty (D-190). */}
        {roles.includes('coordinator') && hasSpecialty(roles) && <OwnSpecialty person={person} />}
      </div>
      <ConfirmDialog
        open={leaving !== undefined}
        onOpenChange={(open) => {
          if (!open) {
            setLeaving(undefined);
          }
        }}
        tone={DialogTone.Danger}
        icon={<Glyph name="key" />}
        title={TEXTS.disconnectTitle(leaving ? computerName(leaving, now) : '')}
        description={TEXTS.disconnectText}
        confirmLabel={TEXTS.disconnect}
        confirmIcon={<Glyph name="prohibit" />}
        onConfirm={() => {
          void disconnect(leaving?.computer ?? '');
        }}
      />
    </>
  );
}

// The specialty that a coordinator who judges species reads of herself (D-768).
function OwnSpecialty({ person }: { readonly person: string }): ReactNode {
  const api = useLocalApi();
  const detail = useLoaded(
    () => read(api, '/synchronisation/get_person', { coordinator: person, person }),
    `specialty ${person}`,
  );
  const { groups } = useTaxonomicGroups(person);
  return (
    <section className="people__card" aria-label={TEXTS.ownSpecialty}>
      <CardHeader
        title={TEXTS.ownSpecialty}
        subtitle={TEXTS.ownSpecialtySubtitle}
        icon={<Glyph name="paw" />}
      />
      {detail.kind === 'loading' && <p role="status">{TEXTS.reading}</p>}
      {detail.kind === 'failed' && <p role="alert">{detail.message}</p>}
      {groups.kind === 'failed' && <p role="alert">{groups.message}</p>}
      {detail.kind === 'ready' && <SpecialtyText groups={groups} held={detail.value.specialty} />}
    </section>
  );
}
