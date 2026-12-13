import type { Metadata } from 'next';

import { PageList } from './page-list';

export const metadata: Metadata = { title: 'Pages · Content Lab' };

export default function PagesPage() {
  return <PageList />;
}
