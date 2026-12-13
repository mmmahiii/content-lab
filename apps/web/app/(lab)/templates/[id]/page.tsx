import type { Metadata } from 'next';

import { TemplateDetail } from './template-detail';

export const metadata: Metadata = { title: 'Template · Content Lab' };

export default async function TemplatePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <TemplateDetail id={id} />;
}
