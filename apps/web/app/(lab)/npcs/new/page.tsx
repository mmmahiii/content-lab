import type { Metadata } from 'next';

import { NpcSetup } from './npc-setup';

export const metadata: Metadata = { title: 'New NPC · Content Lab' };

export default function NewNpcPage() {
  return <NpcSetup />;
}
