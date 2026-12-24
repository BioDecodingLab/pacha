/**
 * The states of the cameras screen inside the application frame, with a fake core that answers
 * as UC-12's scenarios do. The journeys of `e2e/cameras.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';

import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { Cameras, type CamerasProps } from './Cameras.tsx';
import { summaryOf } from './CameraHistory.tsx';
import { CameraAccess } from './camera-view.ts';
import {
  type CamerasCore,
  camerasApi,
  conflict,
  done,
  IDS,
  MEMBER,
  PROFILE_205,
  PROFILE_210,
  READER_205,
  TODAY,
} from './fixtures.ts';

interface StoryProps extends Omit<CamerasProps, 'today'> {
  /** The fake core of the story. */
  readonly api: CamerasCore;
}

// The address of the cameras screen in the sidebar's group «Coordinar».
const CAMERAS_ID = screenId('camaras');

// The sidebar's person card shows a person whose role grants the story's access; the names are
// invented (D-1082).
const PERSON_OF_ACCESS: Readonly<Record<CameraAccess, PersonCardProps>> = {
  [CameraAccess.Coordinator]: {
    name: 'Nora Salcedo',
    roles: 'Coordinadora',
    tone: AvatarTone.Amber,
  },
  [CameraAccess.Reader]: { name: 'Clara Benítez', roles: 'Experta', tone: AvatarTone.Amber },
};

function CamerasInFrame({ api, ...props }: StoryProps): ReactNode {
  // The cameras row draws the screen with the story's state, made once so the screen keeps its
  // state across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(CAMERAS_ID).map((route) =>
          route.id === CAMERAS_ID
            ? { ...route, Screen: () => <Cameras {...props} today={TODAY} /> }
            : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={PERSON_OF_ACCESS[props.access]} />;
}

const meta = {
  title: 'Screens/Cameras',
  component: CamerasInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: camerasApi(), member: MEMBER, access: CameraAccess.Coordinator },
  // The frame opens the screen that the address names, so each story addresses the cameras
  // screen and gives the address back when it ends.
  beforeEach: () => {
    window.location.hash = `#/${CAMERAS_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof CamerasInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

const CAMERA_205 = summaryOf(IDS.r205, PROFILE_205);
const CAMERA_210 = summaryOf(IDS.r210, PROFILE_210);

/** The list with the first camera's history, as a coordinator sees it (Listing, Retrieve). */
export const List: Story = {};

/** The list with the deleted cameras, one of which needs a fix to come back (V4). */
export const WithDeleted: Story = { args: { showDeleted: true } };

/** A Faulty camera after a retrieval with a failure, with its two deployments (Retrieve). */
export const Faulty: Story = { args: { selected: IDS.r205 } };

/** The list and history as an expert sees them: no owner, comment or act (D-635). */
export const Expert: Story = {
  args: {
    access: CameraAccess.Reader,
    selected: IDS.r205,
    api: camerasApi().answer('/field_register/get_camera', done(READER_205)),
  },
};

/** The photos of a card propose a make and model for a camera that has none (V6). */
export const Proposal: Story = { args: { selected: IDS.r213 } };

/** The photos of a card name another model than the recorded one (E7). */
export const Mismatch: Story = { args: { selected: IDS.r204 } };

/** No camera registered yet. */
export const Empty: Story = {
  args: { api: camerasApi().answer('/field_register/list_cameras', done([])) },
};

/** The core does not answer. */
export const CoreUnavailable: Story = {
  args: {
    api: camerasApi().answer('/field_register/list_cameras', { outcome: 'core-unavailable' }),
  },
};

/** Nobody has entered yet. */
export const NoMember: Story = { args: { member: undefined } };

/** The form of a new camera (Create, frame 693:94412). */
export const Register: Story = { args: { dialog: { kind: 'register' } } };

/** The form that corrects a camera's details (Update). */
export const Correct: Story = {
  args: {
    selected: IDS.r205,
    dialog: { kind: 'correct', camera: CAMERA_205, profile: PROFILE_205 },
  },
};

/** The event cards of a Faulty camera, with the dates allowed (Update, E2, frame 694:95711). */
export const RecordEvent: Story = {
  args: { selected: IDS.r205, dialog: { kind: 'event', camera: CAMERA_205 } },
};

/** The undo of a retrieval that reopens the deployment (V5, frame 688:93313). */
export const Undo: Story = {
  args: {
    selected: IDS.r205,
    dialog: { kind: 'undo', camera: CAMERA_205, events: PROFILE_205.events },
  },
};

/** The undo that also deletes the newer deployment at the station (V7). */
export const UndoNewer: Story = {
  args: {
    selected: IDS.r210,
    dialog: { kind: 'undo', camera: CAMERA_210, events: PROFILE_210.events },
  },
};

/** The refused undo, since the newer deployment holds photos (E8, frame 693:95465). */
export const UndoRefused: Story = {
  args: {
    selected: IDS.r205,
    dialog: { kind: 'undo', camera: CAMERA_205, events: PROFILE_205.events },
    api: camerasApi().answer(
      '/field_register/get_undo_preview',
      conflict('NewerDeploymentHoldsMedia'),
    ),
  },
};

/** The change of a retrieval's result (V8, frame 691:95092). */
export const ChangeResult: Story = {
  args: { selected: IDS.r210, dialog: { kind: 'change-result', camera: CAMERA_210 } },
};

/** The warning before a delete (E3). */
export const Delete: Story = {
  args: { selected: IDS.r205, dialog: { kind: 'delete', camera: CAMERA_205 } },
};

/** The restore that needs another identifier (V4). */
export const Restore: Story = {
  args: {
    showDeleted: true,
    dialog: {
      kind: 'restore',
      camera: { ...CAMERA_205, camera: IDS.r211, identifier: 'RIV 211', deleted: true },
    },
  },
};

/** The list of rows pasted from a spreadsheet (V3). */
export const Many: Story = { args: { dialog: { kind: 'many' } } };
