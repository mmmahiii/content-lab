import type { Metadata } from 'next';

import { SettingsView } from './settings';

export const metadata: Metadata = { title: 'Settings · Content Lab' };

export default function SettingsPage() {
  return <SettingsView />;
}
